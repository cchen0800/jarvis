"""The TV stage: one shared screen state, whatever Jarvis wants shown.

server.py owns this state in memory. The kiosk page (web/tv.html) long-polls
GET /tv/state and repaints when the version moves. Other processes (the MCP
server, fast lanes) change it through POST /tv/show or show() directly.

Kinds: idle (clock), text (title + body card), html (raw fragment in a
sandboxed iframe, scripts run), image (full-bleed src), url (embedded src).
"""
from __future__ import annotations

import threading
import time

from . import config

_FLAG = config.APP_DIR / "var" / "speaking_until"
# ears.py stamps this while a conversation is open, so the TV can show that
# Jarvis is listening rather than leaving Chris guessing whether he woke.
_EARS = config.APP_DIR / "var" / "listening_until"

_COND = threading.Condition()
_STATE: dict = {"version": 1, "kind": "idle", "payload": {}, "at": time.time()}


def _snap() -> dict:
    out = dict(_STATE)
    try:
        out["speaking"] = time.time() < float(_FLAG.read_text())
    except Exception:
        out["speaking"] = False
    try:
        out["listening"] = time.time() < float(_EARS.read_text())
    except Exception:
        out["listening"] = False
    # The power switch rides the same poll as speaking and listening, and for
    # the same reason: the version-gated long-poll would otherwise show a
    # screen that is still awake up to 25 seconds after Chris switched him off.
    try:
        from . import standby
        out["power_on"] = standby.is_on()
    except Exception:
        out["power_on"] = True
    return out


def show(kind: str, payload: dict | None = None) -> dict:
    with _COND:
        _STATE.update(version=_STATE["version"] + 1, kind=kind,
                      payload=payload or {}, at=time.time())
        _COND.notify_all()
        return _snap()


def state() -> dict:
    with _COND:
        return _snap()


def wait(since: int, timeout: float = 0.0) -> dict:
    """Return the state, holding up to timeout seconds for a version > since.
    This is the long-poll the TV page sits on."""
    deadline = time.time() + max(0.0, min(timeout, 30.0))
    with _COND:
        while _STATE["version"] <= since:
            left = deadline - time.time()
            if left <= 0:
                break
            _COND.wait(left)
        return _snap()
