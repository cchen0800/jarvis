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

The living room is the same picture read a different way. Its PC plays the
apps in Chrome, and it reads the video and streams the strip itself
(livingroom/videosync.mjs, livingroom/lightsync.mjs). The colours never
come here. This side holds the switch and tells the PC, every PC_EVERY_S
through the gateway, whether to read the video and whether it may send
(_pc_plan). The PC answers what it found, so the phone hears it too. A
light show the Mini plays keeps the strip there: the PC stops first, and
its stop goes out before the show's stream begins (wallshow.before_strip).

What it never does:

- Turn the strip on for a video. A strip that is off stays off: a video
  playing is nobody asking for the light. The switch turns the strip on,
  because that is him.
- Play to a screen nobody sees. The bedroom TV must be on and on the
  Mini's input. The living room TV must answer, be on, and show the PC.
- Read Netflix, HBO Max, Disney+ or Apple TV. They lock their picture
  (DRM), and a page reads it as black. The phone says so, and the strip
  keeps its look.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.parse

from . import config, devmode, firetv, lights, livingtv, strip, wallshow
from .livingroom_gateway import Gateway

FILE = config.APP_DIR / "var" / ("videosync.dev.json" if devmode.ACTIVE else "videosync.json")
SCRIPT = config.APP_DIR / "tvos" / "videosync.js"
ROOMS = (config.DEFAULT_ROOM, config.LIVING_ROOM)   # the rooms whose TV can read its video
LIVING = config.LIVING_ROOM     # its PC reads the video and streams the strip itself
EVERY_S = 0.05          # the TV app reads the video this often
SEEN_EVERY_S = 30.0     # "can anyone see the TV" is asked at most this often: it asks the TV over adb
DARK_WAIT_S = 10.0      # a strip found off is not read again for this long
SAID_FRESH_S = 15.0     # what the TV app last said about the video is news for this long
NAMES_KEEP_S = 10.0     # which strips the room has is read again after this long
PC_EVERY_S = 2.0        # the living room PC hears the plan this often (it drops a plan after 20 s)
PC_WATCH_S = 0.5        # a show or his hand on the strip is seen this fast
PC_AWAY_S = 30.0        # a PC that did not answer is asked again after this long
STRIP_EVERY_S = 10.0    # whether the living room strip is on is read this often, while an app is open

_lock = threading.Lock()
_seen: dict[str, tuple[float, str | None]] = {}
_dark_until: dict[str, float] = {}
_said: dict[str, dict] = {}         # room -> {"state", "at"}: what the TV app last found
_fed: dict[str, float] = {}         # room -> when a frame last went straight to the strip
_names: dict[str, tuple[float, list[str]]] = {}
_script: dict = {"mtime": None, "text": "", "version": ""}

# The living room PC: what it was last told, and what it last answered.
_pc_lock = threading.RLock()
_pc: dict = {"thread": None, "kick": threading.Event(), "plan": None, "why": None,
             "pushed_at": 0.0, "code": None, "answer": None, "answered_at": 0.0,
             "since": 0.0, "taken": False, "dark": (0.0, False)}

# Words for the phone, under the switch. Only for something he can act on
# or would wonder about; a strip that copies the video needs no words.
NOTES = {
    "protected": "This app locks its picture, so the strip can't copy it.",
    "locked": "This site doesn't let its video be read.",
    "dark": "The strip is off.",
    "show": "A light show has the strip.",
    "old": "The living room PC needs its new files.",
    "helper": "The living room PC has no light sync helper.",
    "away": "The living room PC is not answering.",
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
    if where == LIVING:
        # The PC hears it now: on, so the phone has its answer at once; off,
        # so the strip has its own look back before this returns.
        with _pc_lock:
            _pc.update(taken=False, dark=(0.0, False))
        _pc_tick()
        if on:
            _pc_start()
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
    if room == LIVING:
        # The same for the living room TV: it must answer, be lit, and show
        # the PC (its own apps, Netflix on the Fire TV, are not the PC).
        tv = livingtv.status()
        if not tv.get("reachable") or tv.get("on") is not True:
            return "The TV is off."
        if tv.get("pc_input") and tv.get("input") != tv.get("pc_input"):
            return "The TV shows something else."
    return None


def page(room: str | None = None) -> dict:
    """What the TV app needs: whether to read the video now, the script
    that reads it, and where the strip's pieces sit. The bedroom's TV app
    asks; the living room PC is told (_pc_plan)."""
    try:
        where = _room(room)
    except ValueError as e:
        return {"ok": True, "on": False, "why": str(e)}
    if where == LIVING:
        return {"ok": True, "on": False, "why": "the living room PC reads its own video"}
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
    if where == LIVING:
        # Its PC streams the strip itself. Taken here too, a second sender
        # would drive the one strip.
        return {"ok": True, "take": False, "why": "the living room PC streams its own strip"}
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
    if where == LIVING:
        return _pc_status(out)
    now = time.time()
    said = _said.get(where)
    state = said["state"] if said and now - said["at"] <= SAID_FRESH_S else None
    out["state"] = state
    if now < _dark_until.get(where, 0.0):
        out["note"] = NOTES["dark"]
    elif state in NOTES:
        out["note"] = NOTES[state]
    return out


# ------------------------------------------------------- the living room PC

def _gateway() -> Gateway | None:
    """The way to the living room PC. A dev run reaches only a pretend PC on
    this machine (tools, tests): the real one shares the Wi-Fi and the strip."""
    gw = Gateway.from_file()
    if gw is None or not devmode.faking("lights"):
        return gw
    targets = getattr(gw, "targets", None)
    if targets is None:
        return gw                       # a pretend PC in this process (tools/remote_preview.py)
    local = all(urllib.parse.urlsplit(t).hostname in ("127.0.0.1", "localhost") for t in targets)
    return gw if local else None


def _fresh_answer() -> dict:
    """What the PC said, if it said it lately."""
    if time.time() - _pc["answered_at"] > SAID_FRESH_S:
        return {}
    return _pc["answer"] or {}


def _pc_plan() -> tuple[bool, bool, str | None]:
    """What the living room PC may do now: (read the video, send it to the
    strip, why not send). It reads once a second while it may not send, so
    a film that begins is seen; the strip waits for the checks below."""
    if not is_on(LIVING):
        return False, False, "off"
    if wallshow.playing(LIVING):
        return True, False, "show"      # the show keeps the strip; one sender
    said = _fresh_answer()
    if not said.get("app"):
        _pc.update(taken=False, since=0.0)     # the film he took the strip back from is gone
        return True, False, None        # Home or nothing open: nothing to copy
    names = _strips(LIVING)
    if not names:
        return True, False, "no strip here can take frames"
    if _pc_taken(names, said):
        return True, False, "his"
    if _pc_dark(names):
        return True, False, "dark"
    why = unseen(LIVING)
    if why:
        return True, False, why
    return True, True, None


def _pc_taken(names: list[str], said: dict) -> bool:
    """He set the strip by hand after it began to copy the video: it is his
    until the film is gone, as the bedroom's strip.SYNC does."""
    if _pc["taken"] and said.get("state") not in ("playing", None):
        _pc.update(taken=False, since=0.0)     # his hand counts for that film only
    if not _pc["taken"] and _pc["since"] and any(lights.claimed_at(n) > _pc["since"] for n in names):
        _pc["taken"] = True
    return _pc["taken"]


def _pc_dark(names: list[str]) -> bool:
    """Every strip there is off. A video never turns one on. Read over the
    LAN at most every STRIP_EVERY_S."""
    at, dark = _pc["dark"]
    if time.time() - at < STRIP_EVERY_S:
        return dark
    try:
        dark = all(lights.get_state(n).get("on") is False for n in names)
    except Exception:
        dark = False
    _pc["dark"] = (time.time(), dark)
    return dark


def _pc_push(read: bool, send: bool) -> None:
    """Tell the PC. It answers after a send that turned false has stopped
    the stream, so what follows (a show) never meets its stop packet."""
    gw = _gateway()
    _pc["pushed_at"] = time.time()
    if gw is None:
        _pc["code"] = None
        return
    code, data = gw.videosync(json.dumps({"read": read, "send": send}).encode())
    _pc["code"] = code
    if code == 200:
        try:
            got = json.loads(data)
        except ValueError:
            got = None
        if isinstance(got, dict):
            _pc.update(answer=got, answered_at=time.time())


def _pc_tick() -> tuple[bool, bool]:
    """One look: the plan, sent when it changes and every PC_EVERY_S (every
    PC_AWAY_S to a PC that did not answer). An answer that changes the plan
    (a film just opened) is acted on at once, not two seconds later."""
    with _pc_lock:
        for _ in range(2):
            read, send, why = _pc_plan()
            _pc["why"] = why
            now = time.time()
            every = PC_AWAY_S if _pc["code"] == 503 else PC_EVERY_S
            if (read, send) == _pc["plan"] and now - _pc["pushed_at"] < every:
                break
            # His hand counts from the moment the strip began to copy, not
            # before: a show's own claim on the strip is not his.
            if not send:
                _pc["since"] = 0.0
            elif not (_pc["plan"] and _pc["plan"][1]):
                _pc["since"] = now
            _pc_push(read, send)
            _pc["plan"] = (read, send)
        return read, send


def _pc_loop() -> None:
    while True:
        read, _ = _pc_tick()
        if not read:
            with _lock:
                if not _kept().get(LIVING):     # off and told: this loop ends
                    _pc["thread"] = None
                    return
        _pc["kick"].wait(PC_WATCH_S)
        _pc["kick"].clear()


def _pc_start() -> None:
    with _lock:
        th = _pc["thread"]
        if th is None or not th.is_alive():
            th = threading.Thread(target=_pc_loop, daemon=True, name="videosync-living")
            _pc["thread"] = th
            th.start()
    _pc["kick"].set()


def start() -> None:
    """At the server's start: the living room PC hears again a switch left on."""
    if is_on(LIVING):
        _pc_start()


def _show_takes(room: str, name: str) -> None:
    """A light show is about to stream a strip (wallshow.before_strip). In
    the living room the PC may be streaming it: it stops first, and its stop
    packet goes out before the show's stream begins."""
    if config.resolve_room(room) != LIVING:
        return
    with _pc_lock:
        if not (_pc["plan"] and _pc["plan"][1]):
            return                      # the PC was not told it may send
        _pc_push(True, False)
        _pc["plan"] = (True, False)
        _pc["why"] = "show"


wallshow.before_strip(_show_takes)


def _pc_status(out: dict) -> dict:
    """The phone's line for the living room, from what the PC last said."""
    said = _fresh_answer()
    out["state"] = said.get("state") if said else None
    code, why = _pc["code"], _pc["why"]
    note = None
    if code == 404:
        note = NOTES["old"]             # a PC without livingroom/videosync.mjs
    elif code == 409:
        note = NOTES["helper"]
    elif code == 503:
        note = NOTES["away"]
    elif why in ("show", "dark"):
        note = NOTES[why]
    elif out["state"] in NOTES:
        note = NOTES[out["state"]]
    out["note"] = note
    return out
