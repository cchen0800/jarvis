"""Escalating "I need you" breathing across every light at once.

All lights move together rather than joining in stages: urgency is expressed as
intensity, so a glance tells you how long I have been waiting. The breathe runs
in a background thread and is cancelled the moment Chris responds, which restores
whatever the lights looked like beforehand.

Only LAN lights can actually breathe. Cloud lights would need one API call per
frame, which is both too slow to animate and would exhaust the daily quota in
minutes, so they get a single colour change and hold it.
"""
from __future__ import annotations

import threading
import time

from . import config, express, lan, lights

# (elapsed seconds, colour, peak brightness, seconds per breath)
STAGES = [
    (0,   "ffa000", 45, 3.2),    # polite: slow amber swell
    (30,  "ff7000", 70, 2.0),    # noticed but unanswered: brighter, quicker
    (90,  "ff3000", 100, 1.1),   # insistent: fast and hot
]
GIVE_UP_AFTER = 600      # stop after 10 minutes rather than breathing all night
FRAME_SECONDS = 0.05     # 20 fps, free over LAN

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_started_at = 0.0
_reason = ""


def _stage_for(elapsed: float) -> tuple[str, int, float]:
    chosen = STAGES[0]
    for start, colour, peak, period in STAGES:
        if elapsed >= start:
            chosen = (start, colour, peak, period)
    return chosen[1], chosen[2], chosen[3]


def _breathe(targets: list[dict], saved: dict) -> None:
    lan_targets = [t for t in targets if t["transport"] == "lan"]
    cloud_targets = [t for t in targets if t["transport"] != "lan"]
    last_colour = None
    began = time.time()

    for t in cloud_targets:
        try:
            lights.apply(t, on=True, brightness=70, color=STAGES[0][1])
        except Exception:
            pass

    for t in lan_targets:
        lan.turn(t["ip"], True)

    while not _stop.is_set():
        elapsed = time.time() - began
        if elapsed > GIVE_UP_AFTER:
            break
        colour, peak, period = _stage_for(elapsed)

        if colour != last_colour:
            rgb = lights.parse_colour(colour)
            for t in lan_targets:
                lan.color(t["ip"], *rgb, repeat=1)
            last_colour = colour

        # One full breath: swell up, ease back down.
        steps = max(4, int((period / 2) / FRAME_SECONDS))
        floor = max(3, peak // 8)
        for direction in (1, -1):
            levels = range(floor, peak, max(1, (peak - floor) // steps))
            for level in (levels if direction == 1 else reversed(list(levels))):
                if _stop.is_set():
                    break
                for t in lan_targets:
                    lan.brightness(t["ip"], level, repeat=1)
                time.sleep(FRAME_SECONDS)
            if _stop.is_set():
                break

    express._restore(saved)
    with _lock:
        st = config.read_state()
        st.pop("attention", None)
        config.write_state(st)


def start(reason: str = "") -> dict:
    """Begin asking for attention. Calling it again just keeps the current run."""
    global _thread, _started_at, _reason
    with _lock:
        if _thread and _thread.is_alive():
            return {"ok": True, "already": True, "reason": _reason,
                    "waiting_for": round(time.time() - _started_at, 1)}

        targets = express._ambient_targets()
        if not targets:
            return {"ok": False, "error": "no lights available"}

        saved = express._snapshot([t["name"] for t in targets])
        _stop.clear()
        _started_at = time.time()
        _reason = reason
        _thread = threading.Thread(target=_breathe, args=(targets, saved), daemon=True)
        _thread.start()

        st = config.read_state()
        st["attention"] = {"reason": reason, "since": _started_at}
        config.write_state(st)
        return {"ok": True, "started": True, "reason": reason,
                "lights": [t["name"] for t in targets],
                "animated": [t["name"] for t in targets if t["transport"] == "lan"]}


def stop() -> dict:
    """Chris responded. Stop breathing and put the lights back."""
    global _thread
    with _lock:
        thread, waited = _thread, time.time() - _started_at if _started_at else 0
        if not (thread and thread.is_alive()):
            return {"ok": True, "was_running": False}
    _stop.set()
    thread.join(timeout=5)
    with _lock:
        _thread = None
    return {"ok": True, "was_running": True, "waited_seconds": round(waited, 1)}


def status() -> dict:
    with _lock:
        running = bool(_thread and _thread.is_alive())
        return {"asking": running, "reason": _reason if running else None,
                "waiting_for": round(time.time() - _started_at, 1) if running else 0}
