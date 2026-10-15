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

The living room PC does not tell the Mini what its screensaver shows yet, so
the living room does not follow a theme. That needs a step on the PC.
"""
from __future__ import annotations

import json
import re
import threading
import time

from . import config, lights, wallshow

THEMES_FILE = config.APP_DIR / "design" / "screensavers" / "themes.js"
THEME_ID = re.compile(r"^\d\d-[a-z0-9-]{1,56}$")
KEEP_S = 180.0          # a theme's show plays this long past the TV's last word
NIGHT_HOURS = (19, 6)   # from this hour to that one, a theme wears `lights_night` when it has one
HAND_GRACE_S = 15 * 60  # after he sets a light by hand, a theme leaves the room alone this long

_lock = threading.Lock()
_following = threading.Lock()   # one word from the TV at a time, or two could start the same show
_cache: dict = {"mtime": None, "themes": {}}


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


def may_take(playing: str | None, lit: int, since_hand_s: float) -> bool:
    """May a theme put its colours on the room's lights now?

    playing       the show on the room now: None, a theme's show (its name
                  starts with wallshow.THEME_PREFIX), or one he started
    lit           how many of the room's lights are on
    since_hand_s  seconds since he last set a light by hand (anywhere)
    """
    if playing:
        # A theme's show gives way to the next theme. His own show stays.
        return playing.startswith(wallshow.THEME_PREFIX)
    if lit == 0:
        return False    # a dark room is asleep or empty: a theme never turns a light on
    return since_hand_s >= HAND_GRACE_S


def follow(room: str, on: bool, view: str | None) -> dict:
    """The TV said what its screensaver shows. Put the room in step."""
    with _following:
        return _follow(room, on, view)


def _follow(room: str, on: bool, view: str | None) -> dict:
    playing = wallshow.playing(room)
    ours = bool(playing and playing.startswith(wallshow.THEME_PREFIX))
    row = palette(view) if on else None
    if row is None:
        if ours:
            wallshow.stop(room)
        return {"ok": True, "following": None}
    name = wallshow.THEME_PREFIX + view
    if playing == name:
        wallshow.extend(room, name, KEEP_S)
        return {"ok": True, "following": view}
    lit = sum(1 for light in lights.snapshot(room=room) if light.get("on"))
    since = time.time() - float(config.read_state().get("last_manual_at") or 0.0)
    if not may_take(playing, lit, since):
        if ours:
            wallshow.stop(room)     # the theme that played may not go on as another
        return {"ok": True, "following": None}
    label = (themes().get(view) or {}).get("name") or view
    wallshow.theme_show(view, label, row)
    wallshow.start(name, room=room, minutes=KEEP_S / 60)
    return {"ok": True, "following": view}
