"""The room's lights, playing along with an effect on the TV (homectl/fx.py).

Chris, 2026-10-03: "For the fun features, consider using the room lights too
for more interactive effects."

Each effect has a short pattern: a list of hits. A hit is every light in the
room snapping to one colour at one brightness, then falling away to a glow,
the same drum hit homectl/echo.py plays. The times are the same ones
tvos/fx.js draws and sounds on, so a firework on the screen and its flash on
the wall land together. Change a time here and change it there.

The rules every borrower of the lights keeps:

- The room is remembered first and put back after (express._snapshot and
  _restore), and a light Chris set by hand in the middle stays his.
- Only lights the Mini reaches directly play. A cloud light takes a second
  per change, and Govee stops answering a light that gets many changes in a
  minute (the living room lamp did, 2026-10-03). Such a light is never
  touched here.
- A floor lamp bulb plays over Matter (homectl/matter.py), and it is slow:
  one change takes it about 0.4 seconds, and a bulb sent the next change
  before it answered stops answering at all. So a bulb has a feeder of its
  own that sends one change and waits. Hits too close for a bulb are made
  one hit, fast patterns are dealt out lamp by lamp, and a bulb that falls
  behind skips to the newest hit. The bulb fades itself after a hit.
- A light that does not answer in half a second is left out: a light that
  cannot be read cannot be put back.
- One pattern per room at a time, and none while a light show or light sync
  owns the lights.
- A pattern can be stopped in the middle (stop). The room is put back at
  once, the same way as when the pattern ends by itself.
"""
from __future__ import annotations

import threading
import time

from . import config, devmode, express, lan, lights, lightshow, matter, wallshow

ROOM = {"bedroom": config.DEFAULT_ROOM, "living": config.LIVING_ROOM}
FLOOR = 14             # where a hit falls to, in percent
FALL_STEPS = 5
SNAPSHOT_WAIT_S = 0.5
ASK_WAIT_S = 2.0       # a lamp bulb's own answer for its look is waited for this long (matter.LIVE_WAIT_S and more)
BULB_STEP_S = 0.45     # a lamp bulb answers one change in about 0.4 s
BULB_MERGE_S = 0.3     # hits closer than this are one hit to a bulb
BULB_SPLIT_S = 0.7     # hits closer than this are dealt out lamp by lamp
BULB_LEAD_S = 0.15     # a bulb is sent its hit this much early
BULB_MISSES = 2        # unanswered changes before a bulb is left alone
BULB_REST_S = 3.0      # how long the end waits for the bulbs' last answers

LOUD = ("ff2d55", "ffd60a", "1a8ed2", "30d158", "bf5af2", "ff9f0a", "64d2ff", "ff375f")
BALLOONS = ("ff5f6d", "ffc371", "47c9af", "5b8def", "c86dd7")


def _hits(times, colours, level, fall):
    return [(t, colours[i % len(colours)], level, fall) for i, t in enumerate(times)]


# name -> [(seconds from the start, colour, brightness, seconds to fall)].
PATTERNS: dict[str, list[tuple[float, str, int, float]]] = {
    # The intercom's two-note chime, and a typed message's.
    "chime": [(0.0, "6f9dff", 70, 0.42), (0.45, "b38cff", 88, 0.9)],
    "confetti": _hits([i * 0.22 for i in range(11)], LOUD, 100, 0.2),
    # Four rockets; each bursts white, then its own colour falls away.
    "fireworks": [hit for i, at in enumerate((0.9, 1.7, 2.5, 3.3))
                  for hit in ((at, "ffffff", 100, 0.08), (at + 0.09, LOUD[i * 2], 96, 0.65))],
    # Three heartbeats: a strong beat and a soft one.
    "hearts": [hit for at in (0.0, 1.1, 2.2)
               for hit in ((at, "ff2d55", 92, 0.2), (at + 0.26, "ff2d55", 62, 0.6))],
    "balloons": _hits([i * 0.7 for i in range(5)], BALLOONS, 66, 0.66),
    # Two short blasts and a long one.
    "airhorn": [(0.0, "ffd60a", 100, 0.2), (0.28, "ffd60a", 100, 0.2), (0.56, "ffffff", 100, 0.9)],
    # Ba, dum, tss.
    "rimshot": [(0.0, "ffffff", 46, 0.12), (0.18, "ffffff", 46, 0.12), (0.5, "ffd60a", 100, 0.6)],
    # Four notes going down, each one dimmer.
    "trombone": [(0.0, "ff9f0a", 82, 0.36), (0.42, "ff9f0a", 62, 0.36),
                 (0.84, "ff9f0a", 44, 0.36), (1.26, "ff7a0a", 30, 1.3)],
    "applause": _hits([i * 0.25 for i in range(12)], ("ffe6c4", "ffd60a"), 84, 0.2),
    # The room goes dim and green, and stays there a moment.
    "crickets": [(0.0, "30d158", 20, 2.4)],
    # The living room's echo: eight takes on a steady beat. The bedroom's
    # echo is homectl/echo.py's, which plays the voice and the lights itself.
    "echo": _hits([i * 0.62 for i in range(8)], LOUD, 100, 0.5),
}

_busy: dict[str, threading.Thread] = {}
_halt: dict[str, threading.Event] = {}      # set to end this room's pattern now
_stopped_at: dict[str, float] = {}          # the last stop, for a pattern read but not started
_lock = threading.Lock()
STOP_WAIT_S = 4.0      # how long a stop waits for the lights to be put back


def targets(room: str) -> list[dict]:
    """The lights of this room that can keep up: on the local network,
    paired over Matter, or any light at all in the simulator."""
    fake = devmode.faking("lights")
    return [t for t in lights.inventory(room=ROOM[room])
            if t.get("driver") != "kasa"
            and (fake or t.get("transport") == "lan" or _bulb(t, fake))]


def _bulb(target: dict, fake: bool) -> bool:
    """A light the Mini reaches over Matter only: a floor lamp bulb."""
    node = target.get("matter")
    return bool(node) and not fake and target.get("transport") != "lan" and node.get("available", True)


# A lamp bulb, and the thread that asks the bulb itself for its look (_ask).
_asking: dict[str, threading.Thread] = {}


def _snapshot(names: list[str]) -> dict:
    """Each light's look, read side by side. One that has not answered when
    the wait ends is left out, so it is never changed.

    A lamp bulb's look comes from the Matter server's copy, which answers
    at once and can be two minutes old (design/LAMPS.md): the room was put
    back on colours from before (2026-10-21 audit). So each lamp bulb is
    also asked itself, in the background. Its answer wins, and the bulb's
    first hit waits for it (_follow): one question to a bulb at a time."""
    saved: dict = {}

    def read(name: str) -> None:
        got = express._snapshot([name])
        if got.get(name, {}).get("reachable", True):
            saved.update(got)

    threads = [threading.Thread(target=read, args=(n,), daemon=True) for n in names]
    for t in threads:
        t.start()
    end = time.time() + SNAPSHOT_WAIT_S
    for t in threads:
        t.join(max(0.0, end - time.time()))
    out = dict(saved)
    for name, look in out.items():
        if look.get("transport") == "matter" and not devmode.faking("lights"):
            ask = threading.Thread(target=_ask, args=(name, out), daemon=True, name="fx-ask")
            _asking[name] = ask
            ask.start()
    return out


def _ask(name: str, saved: dict) -> None:
    """The bulb's own answer for its look, over the copy's."""
    try:
        light = lights.resolve(name, room=config.EVERYWHERE)
        live = matter.state(light["matter"], live=True) if light.get("matter") else None
    except Exception:
        live = None
    if live and name in saved:
        look = dict(saved[name])
        for key in ("color", "colorTemInKelvin"):
            look.pop(key, None)
        look.update(live)
        saved[name] = look


def _paint(target: dict, colour: str | None, level: int, fake: bool) -> None:
    try:
        if target.get("transport") == "lan" and not fake:
            if colour:
                r, g, b = lights.parse_colour(colour)
                lan.color(target["ip"], r, g, b, repeat=1)
            lan.brightness(target["ip"], level, repeat=1)
        else:
            lights.apply(target, on=True, brightness=level,
                         color=",".join(map(str, lights.parse_colour(colour))) if colour else None)
    except Exception:
        pass


def _his(target: dict, saved: dict) -> bool:
    """Chris set this light by hand after the room was read."""
    return lights.claimed_at(target["name"]) > saved[target["name"]].get("_claimed_at", 0.0)


def _give_back(target: dict) -> None:
    """Send once more what Chris asked of a light he set during a pattern.

    lights.set_light changes the light first and writes the claim after, so
    one step of the pattern can land on top of his command in between. With
    nothing sent again, the light would stay on the pattern's colour: the
    pattern stops and _restore leaves a claimed light alone. The voice lights
    do the same (homectl/voicelight.py)."""
    look = lights.claimed_look(target["name"])
    if look:
        try:
            lights.apply(target, **look)
        except Exception:
            pass


def timeline(pattern: list[tuple[float, str, int, float]]) -> list[tuple[float, str | None, int]]:
    """A pattern as single steps in time order: (when, colour or None,
    brightness). A hit is its colour at full, then the fall. A fall stops
    where the next hit begins."""
    steps: list[tuple[float, str | None, int]] = []
    hits = sorted(pattern)
    for i, (at, colour, level, fall) in enumerate(hits):
        until = hits[i + 1][0] if i + 1 < len(hits) else at + fall
        steps.append((at, colour, level))
        low = min(level, FLOOR)
        for k in range(1, FALL_STEPS + 1):
            t = at + fall * k / FALL_STEPS
            if t >= until and i + 1 < len(hits):
                break
            steps.append((t, None, round(level - (level - low) * k / FALL_STEPS)))
    return steps


def bulb_hits(pattern: list[tuple[float, str, int, float]]) -> list[tuple[float, str, int, float]]:
    """A pattern as a lamp bulb can play it. Hits closer than a bulb can
    take become one hit: it keeps the first one's time, the last one's
    colour and fall, and the brightest level. A firework's white flash and
    its colour 0.09 seconds later are one hit, in the colour."""
    out: list[tuple[float, str, int, float]] = []
    for at, colour, level, fall in sorted(pattern):
        if out and at - out[-1][0] < BULB_MERGE_S:
            out[-1] = (out[-1][0], colour, max(out[-1][2], level), fall)
        else:
            out.append((at, colour, level, fall))
    return out


def deal(hits: list, lamps: list[str]) -> dict[str, list]:
    """Which hits each lamp plays. A slow pattern goes to every lamp whole.
    A fast one is dealt out, one hit to each lamp in turn, so the room
    flashes on every beat and each bulb has time to fade between its own."""
    gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
    if len(lamps) < 2 or not gaps or min(gaps) >= BULB_SPLIT_S:
        return {lamp: list(hits) for lamp in lamps}
    return {lamp: hits[i::len(lamps)] for i, lamp in enumerate(lamps)}


def _follow(target: dict, hits: list, t0: float, saved: dict, halt: threading.Event) -> None:
    """Feed one lamp bulb its hits: one change, then its answer, then the
    next. The bulb sets the pace, so it is never sent more than it can take."""
    node, misses, i = target["matter"], 0, 0
    ask = _asking.pop(target["name"], None)
    if ask is not None:
        ask.join(ASK_WAIT_S)        # the bulb answers its look before its first hit
    try:
        while i < len(hits):
            # A bulb that fell behind plays the newest hit that is due.
            while i + 1 < len(hits) and t0 + hits[i + 1][0] - BULB_LEAD_S <= time.time():
                i += 1
            at, colour, level, fall = hits[i]
            if halt.wait(max(0.0, t0 + at - BULB_LEAD_S - time.time())):
                return
            if _his(target, saved):
                return
            # Colour first, then the level: the hit shows in its own colour.
            answered = matter.both(node, lights.parse_colour(colour), level, colour_first=True)
            i += 1
            # The fall: one change, and the bulb fades by itself. Only when
            # there is time for its answer before the bulb's next hit.
            free = (t0 + hits[i][0] - BULB_LEAD_S - time.time()) if i < len(hits) else fall + BULB_STEP_S
            if answered and free >= BULB_STEP_S and not halt.is_set():
                answered = matter.brightness(node, max(1, min(level, FLOOR)),
                                             fade_s=max(0.1, min(fall, free - BULB_STEP_S + 0.1)))
                if i >= len(hits):
                    halt.wait(max(0.0, t0 + at + fall - time.time()))     # the last fade plays out
            misses = 0 if answered else misses + 1
            if misses >= BULB_MISSES:
                return       # it stopped answering: more changes would only pile up
    except Exception:
        pass
    finally:
        # A light he set by hand in the middle is his: send his look once more.
        if _his(target, saved):
            _give_back(target)


def _put_back(saved: dict) -> None:
    """Each light back to its look, side by side: a lamp bulb takes half a
    second, and six of them one after another is a slow wave down the room."""
    jobs = [threading.Thread(target=express._restore, args=({name: look},), daemon=True)
            for name, look in saved.items()]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join(10)


def _run(room: str, chosen: list[dict], saved: dict, steps: list, fake: bool,
         halt: threading.Event | None = None, pattern: list | None = None) -> None:
    halt = halt or threading.Event()
    bulbs = [t for t in chosen if _bulb(t, fake)] if pattern else []
    chosen = [t for t in chosen if not any(t is b for b in bulbs)]
    feeders: list[threading.Thread] = []
    try:
        for t in chosen:
            if t.get("transport") == "lan" and not fake:
                try:
                    lan.turn(t["ip"], True)
                except Exception:
                    pass
        t0 = time.time()
        if bulbs:
            lamp = lambda t: t.get("group") or t["name"]     # noqa: E731
            dealt = deal(bulb_hits(pattern), sorted({lamp(t) for t in bulbs}))
            feeders = [threading.Thread(target=_follow, args=(t, dealt[lamp(t)], t0, saved, halt),
                                        daemon=True, name=f"fx-bulb-{t['name']}") for t in bulbs]
            for f in feeders:
                f.start()
        mine = list(chosen)
        for at, colour, level in steps:
            wait = t0 + at - time.time()
            # A stop ends the wait and the pattern; `finally` puts the room back.
            if (halt.wait(wait) if wait > 0 else halt.is_set()):
                break
            # A light he set by hand since the room was read is his now: it
            # takes no more of the pattern, and _restore leaves it alone too.
            for t in [t for t in mine if _his(t, saved)]:
                mine.remove(t)
                _give_back(t)
            for t in mine:
                _paint(t, colour, level, fake)
        halt.wait(0.15)
        # One he set during the last step is seen only here.
        for t in [t for t in mine if _his(t, saved)]:
            _give_back(t)
        # The bulbs' last fade ends a little after the fast lights' last step.
        for f in feeders:
            f.join(max(0.0, t0 + (steps[-1][0] if steps else 0.0) + BULB_STEP_S - time.time()))
    finally:
        if feeders:
            # No change of the pattern may land on top of the look put back:
            # wait for each bulb's answer first.
            halt.set()
            end = time.time() + BULB_REST_S
            for f in feeders:
                f.join(max(0.0, end - time.time()))
            _put_back(saved)
        else:
            express._restore(saved)
        with _lock:
            if _busy.get(room) is threading.current_thread():
                _busy.pop(room, None)
                _halt.pop(room, None)


def prepare(room: str, name: str):
    """Read the room now, and return the function that starts the pattern.

    Two steps on purpose. Reading the lights takes up to half a second, and
    the screen must not start before the lights are ready, so server.py reads
    first, sends the effect to the TV, and calls the starter when the TV has
    answered. The starter returns {"ok", "lights"}; `why` says why none play.
    """
    def no(why: str):
        skip = lambda: {"ok": False, "why": why}     # noqa: E731
        skip.cancel = lambda: None
        return skip

    pattern = PATTERNS.get(name)
    if room not in ROOM or not pattern:
        return no("no light pattern")
    if lightshow.showing() or wallshow.showing(ROOM[room]):
        return no("a light show or light sync has the lights")
    with _lock:
        if room in _busy:
            return no("the lights are still playing the last one")
        _busy[room] = threading.current_thread()     # held while the room is read
    try:
        fake = devmode.faking("lights")
        found = targets(room)
        saved = _snapshot([t["name"] for t in found])
        chosen = [t for t in found if t["name"] in saved]
    except Exception:
        chosen, saved = [], {}
    if not chosen:
        with _lock:
            _busy.pop(room, None)
        return no("no light in this room answers the Mini directly")
    steps = timeline(pattern)
    read_at = time.time()

    def start() -> dict:
        halt = threading.Event()
        thread = threading.Thread(target=_run, args=(room, chosen, saved, steps, fake, halt, pattern),
                                  daemon=True, name=f"fx-lights-{room}")
        with _lock:
            # Stop was pressed after the room was read and before this: the
            # lights were never changed, so there is nothing to play or put back.
            if _stopped_at.get(room, 0.0) >= read_at:
                _busy.pop(room, None)
                return {"ok": False, "why": "stopped"}
            _busy[room] = thread
            _halt[room] = halt
        thread.start()
        return {"ok": True, "lights": [t["name"] for t in chosen]}

    def cancel() -> None:
        with _lock:
            _busy.pop(room, None)

    start.cancel = cancel
    return start


def stop(room: str, timeout: float = STOP_WAIT_S) -> dict:
    """End this room's pattern now and put its lights back.

    Answers when the lights are back as they were (or `timeout` has passed):
    {"ok", "stopped": a pattern was playing, "restored": the room is back}.
    A light Chris set by hand during the pattern stays his, as always."""
    with _lock:
        _stopped_at[room] = time.time()
        halt, thread = _halt.get(room), _busy.get(room)
        if halt:
            halt.set()
    if not halt or thread is None or thread is threading.current_thread():
        return {"ok": True, "stopped": False, "restored": True}
    thread.join(timeout)
    return {"ok": True, "stopped": True, "restored": not thread.is_alive()}


def wait(room: str, timeout: float = 10.0) -> None:
    """For the tests: block until this room's pattern has ended."""
    with _lock:
        thread = _busy.get(room)
    if thread and thread is not threading.current_thread():
        thread.join(timeout)
