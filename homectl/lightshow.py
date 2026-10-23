"""A light show on demand: the room performs for a while, then goes back.

Chris, 2026-09-01: "add a function for Jarvis to do a wave with the lights,
or put on a really cool light show." Until now every animation in the room
was Jarvis's own (a breathe while he listens, a pulse when a text lands), and
none of it was something Chris could ask for.

A show is a small pure function: light index, light count, seconds elapsed,
in; colour and brightness, out. The runner gives a LAN light the picture
once a second (LAN_EACH_S: Govee flags more), and a cloud light a fresh
colour every few seconds, because per-frame cloud calls would eat the day's
quota. When the show ends, or Chris says stop, the room goes back to how it
looked before the first frame.

Ground rules, inherited from express.py, attention.py and voicelight.py:

- The previous look is snapshotted before the first frame and restored after
  the last, colour-temperature mode included.
- A light Chris changes mid-show is his. It stops taking frames on the spot
  and is never "restored" over what he asked for. lights.claimed_at() is the
  signal, and the show stamps its own claim so the voice lights let go of
  the TV lights while it runs.
- A show has an end. Thirty seconds unless he says how long, ten minutes at
  most. A show that runs until someone stops it is a show he has to remember
  to stop.
- Nothing here flashes fast. The quickest change is one colour hop every
  half second, which is well under the rate that bothers anyone.

The runner lives in the room server (server.py). The live session and the
brain reach it over HTTP, so "stop the light show" finds the thread no
matter which door started it.
"""
from __future__ import annotations

import colorsys
import math
import threading
import time

from . import config, devmode, express, lan, lights

FRAME_S = 0.1            # the show's clock: it looks for a light he took back this often
# A light on the local network takes a change at most once a second, the
# same as in wallshow.py (BULB_S). Every frame used to send it a level and a
# colour, 20 packets a second, and Govee emailed "abnormal requests" and
# then "connection exception" for the bedroom's bars and bulb when a show
# sent them 10 a second (2026-10-18 to 10-20). A change is sent only when
# it differs from the last one, and the whole look again every LAN_RESEND_S,
# because a UDP packet can be lost.
LAN_EACH_S = 1.0
LAN_RESEND_S = 10.0
CLOUD_KEY_S = 6.0        # a cloud light gets a fresh colour this often
FLAG_REFRESH_S = 1.0     # how often the "a show is on" flag is re-stamped
DEFAULT_S = 30.0
MIN_S, MAX_S = 3.0, 600.0
DEFAULT = "medley"

# The order a wave travels: across the TV, then to the bedside.
ROOM_ORDER = ("Chris Light Bars", "RGBIC TV Backlight", "Bedroom bulb")

# Cross-process "a show is running", for the voice lights in the watcher.
# Same pattern as speaking_until: a timestamp, refreshed while the show
# runs, so a crashed server cannot leave the flag stuck on.
SHOW_FLAG = config.APP_DIR / "var" / "lightshow_until"


# ------------------------------------------------------------------ shows
# Each takes (i, n, t): this light's index in ROOM_ORDER, how many lights are
# in the show, and seconds since it began. Returns ((r, g, b), brightness).

def _hsv(h: float, s: float = 1.0, v: float = 1.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return round(r * 255), round(g * 255), round(b * 255)


def _swell(x: float) -> float:
    """A sine mapped to 0..1, so brightness eases rather than snaps."""
    return (math.sin(x * 2 * math.pi) + 1) / 2


def wave(i: int, n: int, t: float):
    """A bright band travels across the room while the colour drifts.

    The phase offset per light is what makes it a wave and not a blink:
    the crest reaches the bars, then the TV, then the lamp."""
    phase = t / 1.6 - i / max(n, 1)
    bright = round(12 + 88 * _swell(phase))
    hue = t / 9 + i / max(n, 1) * 0.12
    return _hsv(hue), bright


def rainbow(i: int, n: int, t: float):
    """Every light walks the whole spectrum, each a step behind the last."""
    return _hsv(t / 8 + i / max(n, 1)), 85


def party(i: int, n: int, t: float):
    """A colour hop every half second, lights alternating loud and soft."""
    step = int(t // 0.5)
    hue = step * 0.37 + i * 0.5             # 0.37 keeps successive hops apart
    bright = 100 if (step + i) % 2 == 0 else 45
    return _hsv(hue), bright


def fire(i: int, n: int, t: float):
    """Warm flicker: three sines at unrelated rates read as flame."""
    flick = (0.5 * math.sin(t * 7.3 + i * 2.1)
             + 0.3 * math.sin(t * 13.7 + i)
             + 0.2 * math.sin(t * 3.1 + i * 4.0))       # -1 .. 1
    hue = 0.03 + 0.05 * (flick + 1) / 2                 # red-orange to amber
    bright = round(45 + 35 * (flick + 1) / 2)
    return _hsv(hue, 1.0, 1.0), bright


def ocean(i: int, n: int, t: float):
    """Slow blues and teals rolling through the room."""
    roll = _swell(t / 7 - i / max(n, 1) * 0.5)
    hue = 0.50 + 0.15 * roll
    bright = round(30 + 45 * _swell(t / 5 - i / max(n, 1) * 0.3))
    return _hsv(hue, 0.9, 1.0), bright


SEGMENT_S = 8.0
SEGMENTS = ("wave", "party", "rainbow", "fire", "ocean")


def medley(i: int, n: int, t: float):
    """The whole thing: eight seconds of each show, in turn."""
    name = SEGMENTS[int(t // SEGMENT_S) % len(SEGMENTS)]
    return SHOWS[name](i, n, t)


SHOWS = {
    "medley": medley, "wave": wave, "rainbow": rainbow,
    "party": party, "fire": fire, "ocean": ocean,
}

# What Chris says for each one. Only words that mean exactly one show.
SYNONYMS = {
    "show": "medley", "lightshow": "medley", "light show": "medley",
    "everything": "medley", "the works": "medley",
    "waves": "wave", "wavy": "wave",
    "rainbows": "rainbow", "spectrum": "rainbow",
    "dance": "party", "dancing": "party", "disco": "party", "rave": "party",
    "club": "party", "strobe": "party",
    "fireplace": "fire", "flame": "fire", "flames": "fire", "candle": "fire",
    "sea": "ocean", "water": "ocean", "waves of blue": "ocean",
    "underwater": "ocean", "aurora": "ocean",
}


def pick(said: str | None) -> str:
    """The show he means. Nothing, or a word for the whole thing, is the
    medley. A word for no show raises, naming the ones that exist."""
    text = " ".join(str(said or "").strip().lower().split())
    if not text:
        return DEFAULT
    if text in SHOWS:
        return text
    if text in SYNONYMS:
        return SYNONYMS[text]
    words = set(text.split())
    for name in SHOWS:
        if name in words:
            return name
    for word, name in SYNONYMS.items():
        if word in words:
            return name
    raise ValueError(f"No show called {said!r}. Shows: " + ", ".join(SHOWS) + ".")


def _seconds(value) -> float:
    try:
        secs = float(value) if value not in (None, "") else DEFAULT_S
    except (TypeError, ValueError):
        secs = DEFAULT_S
    return max(MIN_S, min(MAX_S, secs))


# ----------------------------------------------------------------- runner

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_state: dict = {}


def _targets() -> list[dict]:
    order = {lights._norm(n): i for i, n in enumerate(ROOM_ORDER)}
    inv = lights.inventory()
    return sorted(inv, key=lambda d: order.get(lights._norm(d["name"]),
                                                len(order)))


def _flag(until: float | None) -> None:
    try:
        if until is None:
            SHOW_FLAG.unlink(missing_ok=True)
        else:
            SHOW_FLAG.parent.mkdir(parents=True, exist_ok=True)
            SHOW_FLAG.write_text(str(until))
    except OSError:
        pass


def _flag_fresh() -> bool:
    try:
        return time.time() < float(SHOW_FLAG.read_text().strip())
    except Exception:
        return False


def showing() -> bool:
    """True while a show runs, in this process or any other."""
    with _lock:
        if _thread and _thread.is_alive():
            return True
    return _flag_fresh()


def _paint(target: dict, rgb, bright: int, fake: bool, last: tuple | None = None) -> None:
    """One frame to one light. A light on the local network is sent only
    what differs from `last` (the colour and level it was sent before).
    The simulator takes every frame."""
    try:
        if target.get("transport") == "lan" and not fake:
            if last is None or bright != last[1]:
                lan.brightness(target["ip"], bright, repeat=1)
            if last is None or tuple(rgb) != tuple(last[0]):
                lan.color(target["ip"], *rgb, repeat=1)
        else:
            lights.apply(target, on=True, brightness=bright,
                         color=f"{rgb[0]},{rgb[1]},{rgb[2]}")
    except Exception:
        pass


def _run(name: str, targets: list[dict], seconds: float,
         saved: dict | None) -> None:
    fn = SHOWS[name]
    names = [t["name"] for t in targets]
    fake = devmode.faking("lights")

    # The look to put back. Read in here, not in start(), so a spoken "light
    # show" is acknowledged before three state reads over the network.
    if saved is None:
        saved = express._snapshot(names)
        # The show is a room command, so stamp it. That is what makes the
        # voice lights let go of the TV lights while it runs. Our own stamp
        # must not block our own restore, so the snapshot carries it.
        lights.claim(names)
        for n in names:
            if n in saved:
                saved[n]["_claimed_at"] = lights.claimed_at(n)
        config.update_state(last_manual_at=time.time())
    _state["saved"] = saved

    live = [t for t in targets]
    lan_like = [t for t in live if t.get("transport") == "lan" or fake]
    cloud = [t for t in live if t not in lan_like]
    for t in lan_like:
        if not fake:
            try:
                lan.turn(t["ip"], True)
            except Exception:
                pass

    began = time.time()
    _state.update(since=began, until=began + seconds)
    last_flag = 0.0
    last_cloud = -CLOUD_KEY_S
    frames = 0
    sent: dict[str, tuple] = {}     # a LAN light -> (colour, level, when sent, when sent whole)
    try:
        while not _stop.is_set():
            now = time.time()
            t = now - began
            if t >= seconds:
                break
            if now - last_flag >= FLAG_REFRESH_S:
                _flag(now + FLAG_REFRESH_S * 3)
                last_flag = now

            # A light Chris took back is his: stop painting it.
            taken = [x for x in live
                     if lights.claimed_at(x["name"])
                     > saved.get(x["name"], {}).get("_claimed_at", 0.0)]
            if taken:
                gone = {x["name"] for x in taken}
                live = [x for x in live if x["name"] not in gone]
                lan_like = [x for x in lan_like if x["name"] not in gone]
                cloud = [x for x in cloud if x["name"] not in gone]
                _state["yielded"] = sorted(gone | set(_state.get("yielded", [])))
                if not live:
                    break

            n = len(targets)
            for t_ in lan_like:
                if fake:
                    rgb, bright = fn(targets.index(t_), n, t)
                    _paint(t_, rgb, bright, fake)
                    continue
                was = sent.get(t_["name"])
                if was is not None and now - was[2] < LAN_EACH_S:
                    continue
                rgb, bright = fn(targets.index(t_), n, t)
                whole = was is None or now - was[3] >= LAN_RESEND_S
                if not whole and (tuple(rgb), bright) == (tuple(was[0]), was[1]):
                    continue
                _paint(t_, rgb, bright, fake, None if whole else was)
                sent[t_["name"]] = (tuple(rgb), bright, now, now if whole else was[3])
            if cloud and t - last_cloud >= CLOUD_KEY_S:
                last_cloud = t
                for t_ in cloud:
                    rgb, bright = fn(targets.index(t_), n, t)
                    # Off the frame clock: a cloud round trip is a second, and
                    # the LAN lights must not stall for it.
                    threading.Thread(target=_paint, args=(t_, rgb, bright, fake),
                                     daemon=True).start()
            frames += 1
            _state["frames"] = frames
            time.sleep(FRAME_S)
    finally:
        _flag(None)
        # A light claimed since the snapshot is skipped by _restore itself.
        express._restore(saved)
        _state.update(running=False, ended=time.time(), frames=frames)


def _halt() -> None:
    """Stop the running thread without restoring. Caller holds nothing."""
    global _thread
    with _lock:
        thread = _thread
    if thread and thread.is_alive():
        _stop.set()
        thread.join(timeout=5)
    with _lock:
        _thread = None


def start(show: str | None = None, seconds=None) -> dict:
    """Put on a show. A show already running is replaced, and the room still
    goes back to how it looked before the FIRST one began."""
    global _thread
    name = pick(show)
    secs = _seconds(seconds)
    with _lock:
        switching = bool(_thread and _thread.is_alive())
    saved, previous = None, None
    if switching:
        # Keep the pre-show look across the switch. Restoring in between
        # would flash the old room for a frame and then start again.
        previous = _state.get("show")
        _stop.set()
        thread = _thread
        if thread:
            thread.join(timeout=5)
        saved = _state.get("saved")
    with _lock:
        targets = _targets()
        if not targets:
            return {"ok": False, "error": "no lights available"}
        _stop.clear()
        _state.clear()
        _state.update(running=True, show=name, seconds=secs,
                      lights=[t["name"] for t in targets],
                      animated=[t["name"] for t in targets
                                if t["transport"] != "cloud"],
                      frames=0, saved=saved)
        _thread = threading.Thread(target=_run, args=(name, targets, secs, saved),
                                   daemon=True, name="lightshow")
        _thread.start()
    label = "Show" if name == "medley" else name.capitalize()
    out = {"ok": True, "started": True, "show": name, "seconds": secs,
           "lights": _state["lights"], "animated": _state["animated"],
           "said": f"{label}'s on."}
    if previous:
        out["switched_from"] = previous
    return out


def stop() -> dict:
    """Chris has seen enough. Stop and put the room back."""
    with _lock:
        running = bool(_thread and _thread.is_alive())
    if not running:
        return {"ok": True, "was_running": False, "said": "No show on."}
    ran = time.time() - _state.get("since", time.time())
    _halt()
    return {"ok": True, "was_running": True, "ran_seconds": round(ran, 1),
            "frames": _state.get("frames", 0), "said": "Show's over."}


def status() -> dict:
    with _lock:
        running = bool(_thread and _thread.is_alive())
    out = {k: v for k, v in _state.items() if k != "saved"}
    out["running"] = running
    out["shows"] = list(SHOWS)
    if running and _state.get("until"):
        out["remaining"] = round(max(0.0, _state["until"] - time.time()), 1)
    return out
