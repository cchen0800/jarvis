"""The TV lights wear Jarvis's colours while he listens and speaks.

The orb on the OS runs a fixed ramp: azure at the crown, pale in the middle,
coral at the foot. This paints the same identity onto the lights around the
TV: a slow azure breathe while a conversation is open, and while he talks the
whole ramp flows through the TV backlight, phase-offset per light so the
colour travels across the TV instead of blinking on it.

It keys off the same two files the OS face keys off: var/listening_until and
var/speaking_until. Whoever stamps those (a live session, an announcement, a
timer firing) gets the light treatment for free, and a crashed daemon expires
them, so the takeover cannot strand the room in coral.

Ground rules, all inherited from attention.py and express.py:

- Only LAN lights animate. A cloud light gets one colour at the start and its
  exact look back at the end; per-frame cloud calls would eat the daily quota
  in minutes.
- The previous look is snapshotted before the first frame and restored after
  the last, colour-temperature mode included.
- A light Chris changes mid-conversation is dropped on the spot: it stops
  taking frames and never gets the snapshot back. Holding it would mean
  "make the lights yellow" flicks yellow and then reverts, because the
  hand-back is older than the command. lights.claimed_at() is the signal.
- attention.py outranks this. If the room is escalating "I need you", a
  conversation does not repaint it.

VOICE_LIGHTS names the lights that take part. The default is the TV
backlight alone: Chris asked for it on 2026-09-03, because the light bars
moving while Jarvis talked read as fidgeting in the corner of his eye. The
backlight sits behind the screen he is already looking at, so the same ramp
there is ambient instead of distracting. Add names back to VOICE_LIGHTS to
widen it again. VOICE_LIGHTS=off disables the whole thing.
"""
from __future__ import annotations

import math
import threading
import time

from . import attention, config, devmode, express, lan, lights, lightshow

# The orb's own ramp, sampled from the OS stylesheet (ui/src/os.css).
RAMP = [(0x17, 0x82, 0xc6), (0x3f, 0x9e, 0xd9), (0xf2, 0xe3, 0xe4),
        (0xf0, 0x7a, 0x52), (0xe6, 0x4a, 0x22)]
AZURE = RAMP[1]

SPEAK_FLAG = config.APP_DIR / "var" / "speaking_until"
LISTEN_FLAG = config.APP_DIR / "var" / "listening_until"

DEFAULT_LIGHTS = "RGBIC TV Backlight"
POLL_S = 0.15            # how often the flags are read
GRACE_S = 1.2            # both flags stale this long before the lights restore
FRAME_S = 0.1            # 10 fps over LAN; free, and well under lan.py's rate
SWEEP_S = 2.6            # one full ramp pass while speaking
BREATHE_S = 3.4          # one listening breath
SPEAK_BRIGHT = 55
BREATHE_LO, BREATHE_HI = 22, 48

_stop = threading.Event()
_thread: threading.Thread | None = None


def _flag_fresh(path) -> bool:
    try:
        return time.time() < float(path.read_text().strip())
    except Exception:
        return False


def _enabled() -> bool:
    return (config.ENV.get("VOICE_LIGHTS") or "").strip().lower() != "off"


def _targets() -> list[dict]:
    names = [n.strip() for n in
             (config.ENV.get("VOICE_LIGHTS") or DEFAULT_LIGHTS).split(",")
             if n.strip()]
    want = {config._norm_light(n) for n in names}
    return [d for d in lights.inventory()
            if config._norm_light(d["name"]) in want]


def _ramp_at(t: float) -> tuple[int, int, int]:
    """The ramp as a closed loop: down the orb and back up, so the flow never
    jumps from coral to azure in one frame."""
    loop = RAMP + RAMP[-2:0:-1]
    pos = (t % 1.0) * len(loop)
    i = int(pos)
    frac = pos - i
    a, b = loop[i % len(loop)], loop[(i + 1) % len(loop)]
    return tuple(round(a[c] + (b[c] - a[c]) * frac) for c in range(3))


def _state() -> str:
    if _flag_fresh(SPEAK_FLAG):
        return "speaking"
    if _flag_fresh(LISTEN_FLAG):
        return "listening"
    return "idle"


def _paint(targets: list[dict], rgb: tuple[int, int, int], bright: int,
           full: bool) -> None:
    """One frame. LAN lights get every frame, and so does the dev simulator
    (its lights are an in-memory dict, so frames are free). A real cloud
    light only gets the frames marked full, which arrive on state changes,
    not per sweep: per-frame cloud calls would eat the day's quota."""
    fake = devmode.faking("lights")
    for t in targets:
        try:
            if t.get("transport") == "lan" and not fake:
                lan.brightness(t["ip"], bright, repeat=1)
                lan.color(t["ip"], *rgb, repeat=1)
            elif fake or full:
                lights.apply(t, on=True, brightness=bright,
                             color=f"{rgb[0]},{rgb[1]},{rgb[2]}")
        except Exception:
            pass


def _run() -> None:
    taken = False
    saved: dict = {}
    targets: list[dict] = []
    began = 0.0
    idle_since: float | None = None
    last_state = ""

    while not _stop.is_set():
        time.sleep(POLL_S if not taken else FRAME_S)
        state = _state()

        if state == "idle":
            if not taken:
                continue
            idle_since = idle_since or time.time()
            if time.time() - idle_since < GRACE_S:
                continue
            express._restore(saved)
            express.release_beneath()
            taken, saved, targets, last_state = False, {}, [], ""
            continue

        idle_since = None
        if attention.status().get("asking"):
            continue

        if not taken:
            # A show Chris asked for owns the lights. Painting the ramp over
            # it for the length of "show's on" is two animations fighting.
            if lightshow.showing():
                continue
            targets = _targets()
            if not targets:
                continue
            saved = express._snapshot([t["name"] for t in targets])
            # Publish what is underneath, so a borrower that snapshots the
            # room mid-conversation puts THIS back, not the azure.
            express.hold_beneath(saved)
            for t in targets:
                try:
                    if t.get("transport") == "lan" and not devmode.faking("lights"):
                        lan.turn(t["ip"], True)
                except Exception:
                    pass
            began = time.time()
            taken = True

        # Chris took a light back. Let him have it: stop painting it, and drop
        # it from the snapshot so the hand-back never undoes what he asked for.
        claimed = [t for t in targets
                   if lights.claimed_at(t["name"])
                   > saved.get(t["name"], {}).get("_claimed_at", 0.0)]
        if claimed:
            names = {t["name"] for t in claimed}
            targets = [t for t in targets if t["name"] not in names]
            for t in claimed:
                saved.pop(t["name"], None)
                # A sweep frame can land on top of his command in the 100 ms
                # before we notice, which would strand the light mid-ramp with
                # nothing left to restore it. Re-assert what he asked for.
                look = lights.claimed_look(t["name"])
                if look:
                    try:
                        lights.apply(t, **look)
                    except Exception:
                        pass
            express.hold_beneath(saved)

        now = time.time() - began
        if state == "speaking":
            # phase-offset per light, so the colour travels across the TV
            for i, t in enumerate(targets):
                rgb = _ramp_at(now / SWEEP_S + i / max(len(targets), 1) * 0.4)
                _paint([t], rgb, SPEAK_BRIGHT, full=(state != last_state))
        else:
            # a slow azure breathe: colour holds, brightness swells
            swell = (math.sin(now / BREATHE_S * 2 * math.pi) + 1) / 2
            bright = round(BREATHE_LO + (BREATHE_HI - BREATHE_LO) * swell)
            _paint(targets, AZURE, bright, full=(state != last_state))
        last_state = state

    if taken:
        express._restore(saved)
        express.release_beneath()


def start() -> None:
    """Called once by the watcher. A second call is a no-op."""
    global _thread
    if not _enabled() or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_run, daemon=True, name="voicelight")
    _thread.start()


def stop() -> None:
    _stop.set()
