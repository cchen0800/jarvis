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
- Only lights on the local network play. A cloud light takes a second per
  change, and Govee stops answering a light that gets many changes in a
  minute (the living room lamp did, 2026-10-03). Such a light is never
  touched here.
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

from . import config, devmode, express, lan, lights, lightshow, wallshow

ROOM = {"bedroom": config.DEFAULT_ROOM, "living": config.LIVING_ROOM}
FLOOR = 14             # where a hit falls to, in percent
FALL_STEPS = 5
SNAPSHOT_WAIT_S = 0.5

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
    """The lights of this room that can keep up: on the local network, or
    any light at all in the simulator."""
    fake = devmode.faking("lights")
    return [t for t in lights.inventory(room=ROOM[room])
            if t.get("driver") != "kasa" and (fake or t.get("transport") == "lan")]


def _snapshot(names: list[str]) -> dict:
    """Each light's look, read side by side. One that has not answered when
    the wait ends is left out, so it is never changed."""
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
    return dict(saved)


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


def _run(room: str, chosen: list[dict], saved: dict, steps: list, fake: bool,
         halt: threading.Event | None = None) -> None:
    halt = halt or threading.Event()
    try:
        for t in chosen:
            if t.get("transport") == "lan" and not fake:
                try:
                    lan.turn(t["ip"], True)
                except Exception:
                    pass
        t0 = time.time()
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
    finally:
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
        return no("no light in this room is on the local network")
    steps = timeline(pattern)
    read_at = time.time()

    def start() -> dict:
        halt = threading.Event()
        thread = threading.Thread(target=_run, args=(room, chosen, saved, steps, fake, halt),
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
