"""TV glow: the backlight wears the colour of the picture on the screen.

Chris picked this on 2026-09-02: "the TV backlight matches whatever is on the
stage." The obvious way, photographing the screen and sampling it, is ruled
out by an earlier lesson: a periodic screen capture is what made the TV lag.
So the page does the looking. It already draws the picture; it downscales
the same image onto a tiny canvas, works out one vivid colour, and sends it
with the ack it posts after every change (ui/src/stage.jsx, sampleGlow). This
module paints that colour onto the lights behind the TV.

Rules, mostly inherited from the other borrowers:

- A setting, not a mood. `glow` in settings.py, off by default, flipped from
  the gear on the TV, the phone panel, a spoken "match the TV", the live
  tool or the brain. Off puts the light back the way it was.
- It tints, it never wakes. A backlight that is off stays off. Movie night
  and sleep are somebody's decision and a photograph does not outrank it.
- A light Chris set himself in the last ten minutes is his. Glow waits.
- A look Chris picks is law (2026-09-10). A key on the laptop, a tile on the
  phone, or a look said out loud switches the glow off, and the TV light
  stays where the look put it. The clock's mood is not Chris, so the glow
  stays on top of that. Asking for the glow again turns it back on.
- It yields to everything that is already animating the room: a light show,
  the voice lights, the attention breathe. The colour is held and painted
  when they are done.
- It paints with lights.apply, not set_light, so it stamps no claim and does
  not pause the clock's mood. When the clock changes the room, the mood is
  the new baseline and the glow goes back on top (ambient.mood_tick calls
  after_clock_scene).
"""
from __future__ import annotations

import re
import threading
import time

from . import attention, config, express, lights, lightshow, settings

LIGHTS = config.ENV.get("GLOW_LIGHTS", "RGBIC TV Backlight")
BRIGHT = max(1, min(100, int(config.ENV.get("GLOW_BRIGHTNESS", "35") or 35)))
YIELD_S = 600.0            # after Chris set the light himself

_lock = threading.Lock()
_state: dict = {"painting": False, "saved": {}, "colour": None, "held": None,
                "at": 0.0, "lights": []}
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def enabled() -> bool:
    return bool(settings.get("glow"))


def clean(colour) -> str | None:
    m = _HEX.match(str(colour or "").strip())
    return m.group(1).lower() if m else None


def _targets() -> list[dict]:
    want = {lights._norm(n) for n in LIGHTS.split(",") if n.strip()}
    return [t for t in lights.inventory() if lights._norm(t["name"]) in want]


def _busy() -> str | None:
    """Who has the lights right now, if anyone. Glow waits for them."""
    if lightshow.showing():
        return "light show"
    if express._voice_flag_fresh():
        return "voice lights"
    try:
        if attention.status().get("asking"):
            return "attention"
    except Exception:
        pass
    return None


def _paint_locked(colour: str, force: bool = False) -> dict:
    now = time.time()
    rgb = lights.parse_colour(colour)
    painted, skipped = [], {}
    for t in _targets():
        name = t["name"]
        if not force and lights.claimed_at(name) > now - YIELD_S:
            skipped[name] = "Chris set it"
            continue
        saved = _state["saved"].get(name)
        # The baseline to give back later. Re-read when we have none, and
        # when the one we have says off: he may have turned it on since.
        if saved is None or not saved.get("on"):
            fresh = express._snapshot([name]).get(name)
            if fresh is None:
                skipped[name] = "unreachable"
                continue
            _state["saved"][name] = fresh
            saved = fresh
        if not saved.get("on"):
            skipped[name] = "off"
            continue
        try:
            lights.apply(t, on=True, brightness=BRIGHT,
                         color=f"{rgb[0]},{rgb[1]},{rgb[2]}")
            painted.append(name)
        except Exception as e:
            skipped[name] = str(e)
    if painted:
        _state.update(painting=True, colour=colour, held=None, at=now,
                      lights=painted)
    else:
        _state["held"] = colour
    return {"ok": True, "glow": "painted" if painted else "nothing to tint",
            "colour": colour, "lights": painted, "skipped": skipped}


def _release_locked() -> dict:
    """Stop painting and give back the look from before the glow.

    Except on a light Chris set after the glow last painted it. That light
    is wearing his choice, and the look from before the glow is older than
    his choice, so putting it back would undo what he just asked for. On
    2026-09-10 a key press put on a look and the glow, switched off, would
    have painted its saved colour straight over it. Claims live on disk, so
    this holds when the look was put on from another process as well.
    """
    saved = _state["saved"]
    since = _state["at"]
    give_back = {n: s for n, s in saved.items() if lights.claimed_at(n) <= since}
    kept = sorted(set(saved) - set(give_back))
    if give_back:
        express._restore(give_back)
    was = list(_state["lights"])
    _state.update(painting=False, saved={}, colour=None, held=None, lights=[])
    return {"ok": True, "glow": "off",
            "restored": [n for n in was if n in give_back], "kept": kept}


def stand_down(why: str = "a look") -> dict:
    """Chris picked a look, and a look is law over the glow.

    The setting goes off, so the gear and the phone show it off rather than
    showing a glow that is on and never paints. The light he just set keeps
    his look (see _release_locked). "Match the TV" turns the glow on again.
    """
    with _lock:
        was_on = enabled()
        if was_on:
            settings.update({"glow": False})
        out = (_release_locked() if _state["painting"]
               else {"ok": True, "glow": "off"})
        _state["held"] = None
    out.update(was_on=was_on, because=why)
    return out


def on_ack(colour) -> dict:
    """The page said what colour the picture is. Called on every ack."""
    with _lock:
        if not enabled():
            if _state["painting"]:
                return _release_locked()
            return {"ok": True, "glow": "off"}
        c = clean(colour)
        if not c:
            return {"ok": True, "glow": "waiting"}       # a card, the circle
        if _state["painting"] and c == _state["colour"]:
            return {"ok": True, "glow": "held", "colour": c}
        busy = _busy()
        if busy:
            _state["held"] = c
            return {"ok": True, "glow": "deferred", "colour": c, "because": busy}
        return _paint_locked(c)


def refresh() -> dict:
    """The setting changed, or something that was holding the lights let go.
    Paint the last known colour, or put the light back."""
    with _lock:
        if not enabled():
            return _release_locked() if _state["painting"] else {"ok": True, "glow": "off"}
        c = _state["colour"] if _state["painting"] else _state["held"]
        if not c:
            return {"ok": True, "glow": "waiting"}
        if _busy():
            _state["held"] = c
            return {"ok": True, "glow": "deferred", "colour": c, "because": _busy()}
        return _paint_locked(c, force=True)


def after_clock_scene() -> dict:
    """The clock just moved the room. That look is the new thing to give
    back, and the glow goes on top of it again."""
    with _lock:
        if not (enabled() and _state["painting"]):
            return {"ok": True, "glow": "idle"}
        _state["saved"] = express._snapshot([t["name"] for t in _targets()])
        return _paint_locked(_state["colour"], force=True)


def status() -> dict:
    with _lock:
        return {"enabled": enabled(), "painting": _state["painting"],
                "colour": _state["colour"], "held": _state["held"],
                "lights": list(_state["lights"]), "at": _state["at"],
                "targets": LIGHTS, "brightness": BRIGHT}


def reset() -> None:
    """For the tests: forget everything without touching a light."""
    with _lock:
        _state.update(painting=False, saved={}, colour=None, held=None,
                      at=0.0, lights=[])
