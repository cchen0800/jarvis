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
# Marks have their own counter so the page can tell "a new doodle" from "the
# same doodle, seen again on the next poll".
_MARKS = {"id": 0}
# Same idea for anything done TO the page rather than shown on it. Scrolling
# is an event, not a state: "scrolled down" is not a thing the screen is, and
# publishing it as one would re-scroll on every reconnect.
_ACTS = {"id": 0}
_STATE: dict = {"version": 1, "kind": "idle", "payload": {}, "at": time.time(),
                "expires_at": None}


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


def act(payload: dict | None = None) -> dict:
    """Do something to the page the panel is showing, without changing what
    it shows.

    Rides beside `kind` for the same reason `mark` does: scrolling a page must
    not replace the page, and the long-poll returns the whole snapshot every
    time, so the id is what stops one scroll firing on every wake.
    """
    with _COND:
        _ACTS["id"] += 1
        _STATE["act"] = dict(payload or {}, id=_ACTS["id"])
        _STATE["version"] += 1
        _COND.notify_all()
        return _snap()


def mark(payload: dict | None = None) -> dict:
    """Draw on top of the screen without changing what the screen is showing.

    A doodle is an event, not a state. Circling a link must not replace the
    page the link is on, so this rides alongside `kind` rather than becoming
    one. The id is what the page dedupes on: the long-poll returns the whole
    snapshot every time, and a mark must fire once, not on every wake.
    """
    with _COND:
        _MARKS["id"] += 1
        _STATE["mark"] = dict(payload or {}, id=_MARKS["id"])
        _STATE["version"] += 1
        _COND.notify_all()
        return _snap()


# How long each kind holds the screen before the room goes home, in seconds.
# Nothing Burse puts up is permanent: he can open a page and never think about
# it again, and without a lease that page is still there at three in the
# morning. None means it holds until something replaces it, which is only
# right for states that ARE home, and for a black screen Chris asked for.
LEASE = {
    "text": 120.0, "image": 180.0, "html": 180.0, "dashboard": 180.0,
    "url": 300.0, "cards": 600.0, "panel": 900.0, "symbol": 60.0,
    "idle": None, "os": None, "face": None, "black": None,
}


def _plain(payload: dict | None) -> dict | None:
    """Apply the house style to every string the screen will render.

    Walks the payload rather than naming fields, because the kinds carry text
    under different keys (title, text, headline, body, label) and a new kind
    would otherwise quietly opt out of the rule. Skips anything that looks like
    a URL or markup, where a dash is structural rather than punctuation.
    """
    from . import style

    def walk(node):
        if isinstance(node, str):
            if node.startswith(("http://", "https://", "<", "data:")):
                return node
            return style.plain(node)
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(payload) if payload else payload


def show(kind: str, payload: dict | None = None,
         ttl: float | None = -1.0) -> dict:
    """Put something on the screen, with a lease on it.

    ttl of -1 means "use the default for this kind". None means it holds until
    something replaces it. Anything else is seconds.
    """
    if ttl == -1.0:
        ttl = LEASE.get(kind, 300.0)
    payload = _plain(payload)
    # A deck the room painted itself IS home, so it never expires into home.
    if kind == "cards" and (payload or {}).get("ambient"):
        ttl = None
    with _COND:
        _STATE.update(version=_STATE["version"] + 1, kind=kind,
                      payload=payload or {}, at=time.time(),
                      expires_at=(time.time() + ttl) if ttl else None)
        _COND.notify_all()
        return _snap()


def expired(now: float | None = None) -> bool:
    """True when the current screen has outlived its lease."""
    with _COND:
        due = _STATE.get("expires_at")
        return bool(due) and (now or time.time()) >= due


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
