"""Hands off the television.

Distinct from `standby`, which turns the whole room off. This says only: do not
change the physical TV. Burse keeps every other faculty, and the Mini's HDMI
output keeps rendering, so the stage still updates behind whatever Chris is
watching. When he switches back to the Mini, the room is where he left it.

**What it blocks is the hardware, not the screen.** Waking the panel, switching
the input, powering it off, navigating Fire TV. Those are the actions that take
the television away from whoever is using it. Pushing a card to the stage takes
nothing from anyone, so it stays allowed.

This exists because the rule kept living in a conversation. "Don't use the TV,
we're watching it" was said three separate times in one day, and each time it
survived only as long as the context window holding it. A switch is a fact that
outlives the sentence.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time

from . import config

FILE = config.APP_DIR / "var" / "tv-lock.json"

_cache: dict | None = None
_mtime = -1.0
_lock = threading.Lock()

DEFAULT = {"locked": False, "at": 0.0, "by": "default", "until": None, "why": ""}


def state() -> dict:
    """The switch as it stands, re-read whenever the file changes on disk.

    Several daemons read this and only one writes it, so the mtime check is
    what keeps the server, the watcher and the ears agreeing without a restart.
    Same pattern as standby, for the same reason.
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
                _cache = {"locked": bool(row.get("locked", False)),
                          "at": float(row.get("at", 0.0)),
                          "by": str(row.get("by", "unknown"))[:32],
                          "until": row.get("until"),
                          "why": str(row.get("why", ""))[:120]}
                _mtime = mtime
            except Exception:
                # A truncated write must not read as locked. A stuck lock is a
                # television Chris cannot get back without a terminal, and the
                # failure is silent from the couch.
                _cache = dict(DEFAULT)
                _mtime = -1.0
        return dict(_cache)


def locked() -> bool:
    """True while the television is off limits. Honours an expiry."""
    row = state()
    if not row["locked"]:
        return False
    until = row.get("until")
    if until and time.time() >= float(until):
        return False
    return True


def _write(row: dict) -> dict:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(FILE.parent))
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(row, fh)
        os.replace(tmp, FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return row


def lock(why: str = "", hours: float | None = None, by: str = "") -> dict:
    """Hands off until further notice, or for a set number of hours.

    Open-ended is the default on purpose. "We are watching TV" has no natural
    end, and a lock that quietly lifts itself mid-film is worse than one Chris
    has to remember to release: the first is a surprise, the second is a
    question he can answer.
    """
    until = (time.time() + float(hours) * 3600.0) if hours else None
    return _write({"locked": True, "at": time.time(), "by": by or "chris",
                   "until": until, "why": (why or "")[:120]})


def unlock(by: str = "") -> dict:
    """Give the television back."""
    return _write({"locked": False, "at": time.time(), "by": by or "chris",
                   "until": None, "why": ""})


def refuse(action: str) -> dict:
    """The answer every blocked hardware call returns.

    Says what was refused and how to lift it, because a bare failure reads as
    a broken television rather than a deliberate one.
    """
    row = state()
    out = {"ok": False, "locked": True, "action": action,
           "why": "the television is locked; someone is watching it",
           "unlock": "ask Chris, or call tv_lock(on=False)"}
    if row.get("why"):
        out["reason"] = row["why"]
    if row.get("until"):
        out["until"] = row["until"]
    return out


def no_screen(action: str, what: str = "") -> dict:
    """There is no television here to put anything on.

    Different from locked, and it needed its own answer. On the MacBook there
    is no kiosk browser at all, so this reached for one, waited two minutes
    and threw a connection error. Burse said "damn it" out loud and tried
    again, while a browser panel sat on the screen in front of Chris, able to
    do exactly what was asked. A refusal that does not name the thing that
    works is barely better than a hang.
    """
    return {"ok": False, "no_screen": True, "action": action, "retry": False,
            "say": "Tell Chris there is no television on this machine, and "
                   "use the panel instead. Do not call this again for the "
                   "same request.",
            "instead": (f"browse with action show puts {what or 'it'} on the "
                        "stage, which is the screen he is actually looking "
                        "at. For a video, show the watch URL and then use "
                        "stage_media to play or pause it.")}


def refuse_screen(action: str, what: str = "") -> dict:
    """A refusal that also ends the conversation about it.

    A plain "no" is not enough for a model with a retry in it. Asked for a
    video with the television locked, Burse called the same tool five times in
    ninety seconds, twice inside one second and once with an empty query, and
    the room said no five times without ever saying stop. So this says stop,
    and names the thing that would have worked.
    """
    out = refuse(action)
    out["retry"] = False
    out["say"] = ("Tell Chris the television is off limits right now and stop. "
                  "Do not call this again for the same request: the answer "
                  "will not change until he unlocks it.")
    if what:
        out["instead"] = (f"browse with action show puts {what} on the stage "
                          "instead, which reaches him wherever he is and does "
                          "not touch the television.")
    return out
