"""Jarvis's power switch.

One fact, one place: is Jarvis on duty? Everything that can make noise on its
own reads this before it opens its mouth. The phone panel, the OS screen and
the voice all write it through the same two functions.

OFF is hard. The wake word is not scored, announcements are dropped rather
than held, the morning alarm does not fire, and a live session in flight is
closed. The only way back is the app, because the point of an off switch you
can shout at is that it does not work.

That is deliberately different from the quiet that follows "exit". Saying
"exit" ends the conversation; the wake word still works and "Jarvis" brings
him straight back. Off is the switch, exit is the door.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time

from . import config

FILE = config.APP_DIR / "var" / "power.json"

_cache: dict | None = None
_mtime = -1.0
_lock = threading.Lock()

DEFAULT = {"on": True, "at": 0.0, "by": "default"}


def state() -> dict:
    """The switch as it stands, re-read whenever the file changes on disk.

    Four daemons hold this state and only one of them writes it, so the mtime
    check is what keeps the ears, the watcher and the server agreeing without
    a restart or a message bus.
    """
    global _cache, _mtime
    with _lock:
        try:
            mtime = FILE.stat().st_mtime
        except OSError:
            _cache, _mtime = dict(DEFAULT), -1.0
            return dict(_cache)
        if mtime != _mtime or _cache is None:
            try:
                row = json.loads(FILE.read_text())
                _cache = {"on": bool(row.get("on", True)),
                          "at": float(row.get("at", 0.0)),
                          "by": str(row.get("by", "unknown"))[:32]}
                _mtime = mtime
            except Exception:
                # A truncated write must never read as "off": a corrupt file
                # would otherwise leave the room permanently deaf with no way
                # to say so out loud.
                _cache = dict(DEFAULT)
        return dict(_cache)


def is_on() -> bool:
    return bool(state()["on"])


def is_off() -> bool:
    return not is_on()


def set_power(on: bool, by: str = "app") -> dict:
    """Flip the switch. Returns the new state.

    Written through a temp file for the same reason settings.json is: the
    ears read this several times a second and a half-written file read as a
    parse failure used to fall back to the default, which is ON.
    """
    row = {"on": bool(on), "at": time.time(), "by": str(by)[:32]}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(FILE.parent), suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump(row, fh)
    os.replace(tmp, FILE)
    global _mtime
    _mtime = -1.0
    return state()


def toggle(by: str = "app") -> dict:
    return set_power(not is_on(), by=by)
