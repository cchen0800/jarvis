"""The room's lights wear the screensaver theme on the TV.

Chris, 2026-10-14: "build 10 beautiful thoughtful themes for both the living
room and bedroom that incorporate the lights so they match or complement
what is on the screen". So a theme names a row of colours in
design/screensavers/themes.js (`lights`, top of the room first, and
`lights_night` when the scene changes at night), and while the theme is on
the screen the room plays that row as a light show: the same soft gradient,
the same strips at 37 frames a second and the same programs inside the lamp
bulbs as the shows on the phone (homectl/wallshow.py).

How it runs:

- The bedroom TV says what its screensaver shows (tvos/os.js, `POST
  /tvos/api/standby/state`), when it comes, when the theme changes, when it
  goes, and once a minute while it shows. Each word calls follow().
- A theme's show plays for KEEP_S past the last word. So a TV that is turned
  off, or a page that stops talking, gives the room back by itself.
- The screensaver goes away (he picks up the remote): the show ends and the
  room goes back to how it looked.
- A show he started himself is his. A theme never replaces it, and never
  ends it.
- Whether a theme may take the lights at all is may_take().
- The living room's remote is the master (Chris, 2026-11-20: "whatever we
  set on the remote is the master"). There a theme takes the lights only
  when it was picked on the remote after the last light set by hand, and a
  light set by hand holds until the next pick: no clock gives the room back
  to the theme. The bedroom keeps HAND_GRACE_S.

The strip behind the TV wears the screen itself (Chris, 2026-10-15, "yes
build 1 and 2": the strip copies the moving picture, the lamps loop the
theme's colours). The screensaver reads its own picture where each piece of
the strip sits (design/screensavers/frame.js, `edge`):

- Bedroom: the TV page sends those colours to the Mini (`POST
  /tvos/api/standby/strip`), and the theme's show puts them on the strip in
  place of its own (wallshow.screen_frame).
- Living room: the PC there says what its screensaver shows through the
  lights bridge (livingroom/bridge/lights_bridge.py, action "standby"). It
  drives the strip itself, from its own screen, through its light sync
  helper, so the theme's show leaves the strip out (`screen_strip`). Its
  lamps play the theme's row as programs inside the bulbs, as any show.

The lamps never follow the picture frame by frame: a bulb fed live colours
changes in steps Chris called jagged (design/LAMPS.md).

A theme plays only while someone can see it (Chris, 2026-10-20: "stop theme
shows when the TV is off or nobody is home"). The Mini's own page reports
its screensaver whether the panel is lit or not, so the bedroom played one
show for three days with the TV off and nobody home. Govee read the
colours sent to the bulb and the bars as "abnormal requests" and threatened
to cut them off. unseen() says why a room has no one to see it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
import threading
import time

from . import config, firetv, lights, livingtv, newyear, strip, wallshow

THEMES_FILE = config.APP_DIR / "design" / "screensavers" / "themes.js"
THEME_ID = re.compile(r"^\d\d-[a-z0-9-]{1,56}$")
KEEP_S = 180.0          # a theme's show plays this long past the TV's last word
NIGHT_HOURS = (19, 6)   # from this hour to that one, a theme wears `lights_night` when it has one
HAND_GRACE_S = 15 * 60  # after he sets a light by hand, a theme leaves the room alone this long
SEEN_EVERY_S = 30.0     # one answer to "can anyone see the TV" is kept this long
CAM_STATUS = Path(config.ENV.get("GUARD_ROOT", str(config.APP_DIR / "var" / "cam"))) / "status.json"
CAM_FRESH_S = 300.0     # a camera status older than this says nothing about who is home

_lock = threading.Lock()
_following = threading.Lock()   # one word from the TV at a time, or two could start the same show
_cache: dict = {"mtime": None, "themes": {}}
_seen: dict[str, tuple[float, str | None]] = {}


def themes() -> dict[str, dict]:
    """themes.js as {id: entry}, read again when the file changes."""
    try:
        mtime = THEMES_FILE.stat().st_mtime
    except OSError:
        return {}
    with _lock:
        if _cache["mtime"] != mtime:
            text = THEMES_FILE.read_text()
            start, end = text.find("["), text.rfind("]")
            try:
                rows = json.loads(text[start:end + 1]) if start >= 0 else []
            except ValueError:
                rows = []
            _cache.update(mtime=mtime, themes={r["id"]: r for r in rows if isinstance(r, dict) and r.get("id")})
        return _cache["themes"]


def night(hour: int | None = None) -> bool:
    hour = time.localtime().tm_hour if hour is None else hour
    start, end = NIGHT_HOURS
    return hour >= start or hour < end


def palette(theme_id: str | None, at_night: bool | None = None) -> list[str] | None:
    """The row of colours a theme names for the room, or None when it names
    none (the first fifty themes, the drawn scenes, the Smiski clips)."""
    if not theme_id or not THEME_ID.match(theme_id):
        return None
    entry = themes().get(theme_id) or {}
    at_night = night() if at_night is None else at_night
    row = (at_night and entry.get("lights_night")) or entry.get("lights")
    return list(row) if isinstance(row, list) and row else None


def may_take(playing: str | None, lit: int, since_hand_s: float,
             picked_after_hand: bool | None = None) -> bool:
    """May a theme put its colours on the room's lights now?

    playing       the show on the room now: None, a theme's show (its name
                  starts with wallshow.THEME_PREFIX), or one he started
    lit           how many of the room's lights are on
    since_hand_s  seconds since he last set a light by hand (anywhere)
    picked_after_hand  the living room: was the theme picked on the remote
                  after the room's last light set by hand? None elsewhere.
    """
    if playing:
        # A theme's show gives way to the next theme. His own show stays.
        return playing.startswith(wallshow.THEME_PREFIX)
    if lit == 0:
        return False    # a dark room is asleep or empty: a theme never turns a light on
    if picked_after_hand is not None:
        return picked_after_hand
    return since_hand_s >= HAND_GRACE_S


def remote_rules(room: str) -> bool:
    """The rooms where the remote is the master over the theme."""
    return config.resolve_room(room) == config.resolve_room(config.LIVING_ROOM)


def picked_after_hand(room: str) -> bool:
    """Was a theme picked on this room's remote after its last light set by
    hand? Never picked is no."""
    state, where = config.read_state(), config.resolve_room(room)
    picked = float((state.get("theme_picked_at") or {}).get(where) or 0.0)
    hand = float((state.get("hand_at") or {}).get(where) or 0.0)
    return picked > hand


def away() -> bool:
    """True when the camera's guess says nobody is home (guard.py writes it
    to var/cam/status.json). A missing or stale file proves nothing, so it
    answers False."""
    try:
        if time.time() - CAM_STATUS.stat().st_mtime > CAM_FRESH_S:
            return False
        return json.loads(CAM_STATUS.read_text()).get("home") is False
    except (OSError, ValueError, AttributeError):
        return False


def _why_unseen(room: str) -> str | None:
    if room == config.resolve_room(config.DEFAULT_ROOM):
        if away():
            return "nobody is home"
        # A TV asleep for hours drops off the network, so no answer is off too.
        if firetv.awake() is not True:
            return "the TV is off"
    elif room == config.resolve_room(config.LIVING_ROOM):
        # The guess of who is home is Chris's phones, and Aaron lives here
        # too, so only the TV decides.
        got = livingtv.status()
        if got.get("on") is False or got.get("reachable") is False:
            return "the TV is off"
    return None


def unseen(room: str) -> str | None:
    """Why nobody can see the room's screensaver now, or None when someone
    may. Asked at most once in SEEN_EVERY_S: each asks the TV over adb."""
    room = config.resolve_room(room)
    at, why = _seen.get(room, (0.0, None))
    if time.time() - at < SEEN_EVERY_S:
        return why
    try:
        why = _why_unseen(room)
    except Exception:
        why = None      # a check that broke is not a reason to go dark
    _seen[room] = (time.time(), why)
    return why


def follow(room: str, on: bool, view: str | None, screen_strip: bool = False) -> dict:
    """The TV said what its screensaver shows. Put the room in step.
    `screen_strip`: the TV drives the room's strip from its own screen, so a
    show started here leaves the strip out."""
    with _following:
        return _follow(room, on, view, screen_strip)


def lit(room: str) -> int:
    """How many of the room's lights are on. The lamps' plug is not a light:
    it stays on so the bulbs stay on the Wi-Fi (lights.feeds_lamps)."""
    plugs = {d["name"] for d in lights.inventory(room=room) if lights.feeds_lamps(d)}
    return sum(1 for light in lights.snapshot(room=room)
               if light.get("on") and light.get("name") not in plugs)


def strips(room: str) -> list[str]:
    """The strips behind the room's TV (data/strips.json)."""
    return [name for name, lay in strip.layouts().items()
            if isinstance(lay, dict) and lay.get("room")
            and config.resolve_room(lay["room"]) == config.resolve_room(room)]


def _follow(room: str, on: bool, view: str | None, screen_strip: bool = False) -> dict:
    playing = wallshow.playing(room)
    ours = bool(playing and playing.startswith(wallshow.THEME_PREFIX))
    row = palette(view) if on else None
    if row is None:
        if ours:
            wallshow.stop(room)
        return {"ok": True, "following": None}
    why = unseen(room)
    if why:
        if ours:
            wallshow.stop(room)
        return {"ok": True, "following": None, "why": why}
    name = wallshow.THEME_PREFIX + view
    master = picked_after_hand(room) if remote_rules(room) else None
    if master is False and ours:
        # A light set on the remote since the pick: the remote holds the room.
        wallshow.stop(room)
        return {"ok": True, "following": None}
    if playing == name:
        wallshow.extend(room, name, KEEP_S)
        return {"ok": True, "following": view}
    since = time.time() - float(config.read_state().get("last_manual_at") or 0.0)
    lit_now = max(1, lit(room)) if newyear.dark_ok(view) else lit(room)
    if not may_take(playing, lit_now, since, master):
        if ours:
            wallshow.stop(room)     # the theme that played may not go on as another
        return {"ok": True, "following": None}
    label = (themes().get(view) or {}).get("name") or view
    wallshow.theme_show(view, label, row)
    wallshow.start(name, room=room, minutes=KEEP_S / 60,
                   leave_out=strips(room) if screen_strip else ())
    return {"ok": True, "following": view}
