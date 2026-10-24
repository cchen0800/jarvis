"""The strip behind the TV copies the video on the screen.

Chris, 2026-10-24: "Is it possible to have a similar effect as like the
Govee strips that mimic the color on the screen?", then "yes build the first
one": read the video inside the TV app, with no new hardware. The strips
already wore what Jarvis draws itself (light sync, the theme screensavers).
This is a video on any site.

How it runs:

- "Video sync" on the phone's Lights tab is a switch for each room. It is
  off until he turns it on (var/videosync.json).
- The bedroom TV app asks page() every few seconds while an app is open.
  While the answer says on, the app runs tvos/videosync.js inside the page
  about 20 times a second, in a script world of its own, and posts what it
  gives back to frame() (BurseStage/Sources/BurseStage/VideoSync.swift).
  The script shrinks the video's picture and averages it near each piece of
  the strip.
- frame() puts those colours on the strip. With a light show playing, the
  show keeps the lamps and the bars, and the strip wears the video
  (wallshow.screen_frame). With none, the colours go straight to the strip
  (strip.SYNC). Only one sender ever drives the strip.
- The video stops or closes, and the frames stop. The strip has its own
  look back within two seconds (strip.IDLE_S).

What it never does:

- Turn the strip on for a video. A strip that is off stays off: a video
  playing is nobody asking for the light. The switch turns the strip on,
  because that is him.
- Play to a screen nobody sees. The bedroom TV must be on and on the
  Mini's input.
- Read Netflix, HBO Max, Disney+ or Apple TV. They lock their picture
  (DRM), and a page reads it as black. The phone says so, and the strip
  keeps its look.

The living room is not built yet: its PC runs the apps in Chrome, so the
same script needs a sender there (livingroom/browser.mjs) and the strip is
streamed from that PC (livingroom/lightsync.mjs).
"""
from __future__ import annotations

import hashlib
import json
import threading
import time

from . import config, devmode, firetv, lights, strip, wallshow

FILE = config.APP_DIR / "var" / ("videosync.dev.json" if devmode.ACTIVE else "videosync.json")
SCRIPT = config.APP_DIR / "tvos" / "videosync.js"
ROOMS = (config.DEFAULT_ROOM,)  # the rooms whose TV can read its video now
EVERY_S = 0.05          # the TV app reads the video this often
SEEN_EVERY_S = 30.0     # "can anyone see the TV" is asked at most this often: it asks the TV over adb
DARK_WAIT_S = 10.0      # a strip found off is not read again for this long
SAID_FRESH_S = 15.0     # what the TV app last said about the video is news for this long
NAMES_KEEP_S = 10.0     # which strips the room has is read again after this long

_lock = threading.Lock()
_seen: dict[str, tuple[float, str | None]] = {}
_dark_until: dict[str, float] = {}
_said: dict[str, dict] = {}         # room -> {"state", "at"}: what the TV app last found
_fed: dict[str, float] = {}         # room -> when a frame last went straight to the strip
_names: dict[str, tuple[float, list[str]]] = {}
_script: dict = {"mtime": None, "text": "", "version": ""}

# Words for the phone, under the switch. Only for something he can act on
# or would wonder about; a strip that copies the video needs no words.
NOTES = {
    "protected": "This app locks its picture, so the strip can't copy it.",
    "locked": "This site doesn't let its video be read.",
    "dark": "The strip is off.",
}


def _room(room: str | None) -> str:
    where = config.resolve_room(room)
    if where not in ROOMS:
        raise ValueError(f"Video sync is not built for the {where} yet.")
    return where


def _kept() -> dict:
    try:
        kept = json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def is_on(room: str | None = None) -> bool:
    try:
        return _kept().get(_room(room)) is True
    except ValueError:
        return False


def set_on(room: str | None, on: bool) -> dict:
    """He flips the switch. On turns the room's strips on if they are off:
    he asked for the strip to follow the video. Off hands the strip back at
    once instead of after the next silence."""
    where = _room(room)
    with _lock:
        kept = _kept()
        kept[where] = bool(on)
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(kept))
        tmp.replace(FILE)
        _dark_until.pop(where, None)
    names = _strips(where)
    if on:
        for name in names:
            try:
                if lights.get_state(name).get("on") is False:
                    lights.set_light(name, on=True)
            except Exception:
                pass
    elif time.time() - _fed.get(where, 0.0) <= strip.IDLE_S + 1:
        if set(strip.SYNC.status()["strips"]) & set(names):
            strip.SYNC.stop()
    return status(where)


def _strips(room: str) -> list[str]:
    """The strips behind this room's TV that can take frames (LAN). Kept
    for NAMES_KEEP_S: a frame comes 20 times a second."""
    at, names = _names.get(room, (0.0, []))
    if time.time() - at < NAMES_KEEP_S:
        return names
    names = [s["name"] for s in strip.page_layout(room)["strips"] if s.get("live")]
    _names[room] = (time.time(), names)
    return names


def _layout(room: str) -> dict:
    lay = strip.page_layout(room)
    return {"strips": [{"name": s["name"], "points": s["points"]}
                       for s in lay["strips"] if s.get("live")],
            "lead_s": lay["lead_s"]}


def script() -> tuple[str, str]:
    """tvos/videosync.js and a short name for this copy of it, read again
    when the file changes. The TV app keeps the script it has until the
    name changes, so a push reaches the screen with no rebuild."""
    try:
        mtime = SCRIPT.stat().st_mtime
    except OSError:
        return "", ""
    with _lock:
        if _script["mtime"] != mtime:
            text = SCRIPT.read_text()
            _script.update(mtime=mtime, text=text,
                           version=hashlib.sha1(text.encode()).hexdigest()[:12])
        return _script["text"], _script["version"]


def unseen(room: str) -> str | None:
    """Why nobody can see the room's TV, or None when someone may. Kept for
    SEEN_EVERY_S: each answer asks the TV over adb. A check that breaks is
    not a reason to go dark."""
    at, why = _seen.get(room, (0.0, None))
    if time.time() - at < SEEN_EVERY_S:
        return why
    try:
        why = _why_unseen(room)
    except Exception:
        why = None
    _seen[room] = (time.time(), why)
    return why


def _why_unseen(room: str) -> str | None:
    if room == config.DEFAULT_ROOM:
        # A TV asleep for hours drops off the network, so no answer is off too.
        if firetv.awake() is not True:
            return "The TV is off."
        if firetv.current_input() != firetv.MINI_HW:
            return "The TV shows something else."
    return None


def page(room: str | None = None) -> dict:
    """What the TV app needs: whether to read the video now, the script
    that reads it, and where the strip's pieces sit."""
    try:
        where = _room(room)
    except ValueError as e:
        return {"ok": True, "on": False, "why": str(e)}
    if not is_on(where):
        return {"ok": True, "on": False, "why": "off"}
    why = unseen(where)
    layout = _layout(where)
    if not why and not layout["strips"]:
        why = "no strip here can take frames"
    text, version = script()
    if not why and not text:
        why = "tvos/videosync.js is missing"
    if why:
        return {"ok": True, "on": False, "why": why}
    return {"ok": True, "on": True, "script": text, "version": version,
            "layout": layout, "every_s": EVERY_S}


def frame(room: str | None, body: dict) -> dict:
    """What the TV app read off the video: {state, strips: {name: colours}}.
    `take` False: these colours did not reach the strip, and `why` says why."""
    where = _room(room)
    body = body or {}
    now = time.time()
    state = body.get("state")
    if state in ("playing", "none", "protected", "locked", "error"):
        _said[where] = {"state": state, "at": now}
    names = _strips(where)
    sent = body.get("strips")
    if not isinstance(sent, dict) or not sent:
        return {"ok": True, "take": False}
    # Only this room's strips, whatever the page said.
    frames = {n: c for n, c in sent.items() if n in names}
    if not frames:
        return {"ok": True, "take": False, "why": "none of those strips is here"}
    if not is_on(where):
        return {"ok": True, "take": False, "why": "off"}
    why = unseen(where)
    if why:
        return {"ok": True, "take": False, "why": why}
    if wallshow.playing(where):
        # A show plays: it drives the strip, and wears the video there. A
        # stream of ours from before the show began ends quietly, or two
        # senders would fight over the strip.
        strip.SYNC.let_go(list(frames))
        out = wallshow.screen_frame(where, frames, theme_only=False)
        return {"ok": True, "take": bool(out.get("take")), "via": "show"}
    if now < _dark_until.get(where, 0.0):
        return {"ok": True, "take": False, "why": NOTES["dark"]}
    try:
        out = strip.SYNC.frame({"strips": frames}, wake=False)
    except strip.Dark:
        _dark_until[where] = now + DARK_WAIT_S
        return {"ok": True, "take": False, "why": NOTES["dark"]}
    _fed[where] = now
    return {"ok": True, "take": True, "sent": out.get("sent", [])}


def status(room: str | None = None) -> dict:
    """What the phone shows: the switch, and a line when the strip cannot
    copy the video he is watching."""
    try:
        where = _room(room)
    except ValueError:
        return {"ok": True, "room": config.resolve_room(room), "built": False, "on": False}
    on = is_on(where)
    out = {"ok": True, "room": where, "built": True, "on": on, "note": None}
    if not on:
        return out
    now = time.time()
    said = _said.get(where)
    state = said["state"] if said and now - said["at"] <= SAID_FRESH_S else None
    out["state"] = state
    if now < _dark_until.get(where, 0.0):
        out["note"] = NOTES["dark"]
    elif state in NOTES:
        out["note"] = NOTES[state]
    return out
