"""Where each player's Smiski stands now, so every screen shows it in one place.

Chris, 2026-10-08, with the island open on his phone and his computer: "When
I load it up on my computer and my phone and I move [on] my phone, it's two
different states. They need to be the same state." Each page runs the town
itself (design/village/life.js), so two pages drew two towns. Now the page
whose stick walks a Smiski sends where it stands (POST /island/at) a few
times a second, and every page waits for news (GET /island/live) and walks
that Smiski to the same spot.

Kept in memory only. A restart forgets it, and each page places the Smiskis
by their orders again until a stick moves one. A report names the order it
was made under (`state` and `to` from GET /island/tv), so a page drops it
once the game gives that Smiski a new order.
"""
from __future__ import annotations

import math
import re
import threading
import time

LIMIT = 400.0     # the island is well inside 400 units of its middle, each way
FAST = 20.0       # no Smiski runs faster than this, in units a second
WAIT = 25.0       # the longest a page waits for news, in seconds
_WORD = re.compile(r"^[A-Za-z0-9_-]{1,24}$")

_COND = threading.Condition()
_SEQ = 0
_AT: dict[str, dict] = {}


def _number(body: dict, key: str, low: float, high: float, default: float | None = None) -> float:
    v = body.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{key} is not a number.")
    if not low <= v <= high:
        raise ValueError(f"{key} is off the island.")
    return round(float(v), 3)


def _word(body: dict, key: str) -> str | None:
    v = body.get(key)
    if v is None:
        return None
    if not isinstance(v, str) or not _WORD.match(v):
        raise ValueError(f"{key} is not a word.")
    return v


def _count(body: dict, key: str) -> int:
    v = body.get(key, 0)
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < 2 ** 31:
        raise ValueError(f"{key} is not a count.")
    return v


def put(player: str, body) -> dict:
    """POST /island/at: where `player`'s Smiski stands now, as one page shows it.

    `x`, `z` on the ground; `aim` the way it faces, in radians; `vx`, `vz` how
    fast it goes; `go` true while it moves; `p` how many times Do was pressed
    on that page; `c` the page that sent it; `state` and `to` the order it
    was under. The server names the player, never the
    page, so a page moves only its own player's Smiski."""
    global _SEQ
    if not isinstance(body, dict):
        raise ValueError("That is not a place.")
    at = {
        "x": _number(body, "x", -LIMIT, LIMIT),
        "z": _number(body, "z", -LIMIT, LIMIT),
        "aim": _number(body, "aim", -100.0, 100.0, 0.0),
        "vx": _number(body, "vx", -FAST, FAST, 0.0),
        "vz": _number(body, "vz", -FAST, FAST, 0.0),
        "go": body.get("go") is True,
        "p": _count(body, "p"),
        "c": _word(body, "c"),
        "state": _word(body, "state"),
        "to": _word(body, "to"),
    }
    with _COND:
        _SEQ += 1
        _AT[player] = {**at, "seq": _SEQ, "t": time.monotonic()}
        _COND.notify_all()
        return {"ok": True, "seq": _SEQ}


def wait(after: int, timeout: float = 0.0) -> dict:
    """GET /island/live: every player's Smiski, once there is news after `after`.

    Waits up to `timeout` seconds (at most WAIT) while nothing new has come.
    A count that does not match the server's (a restart started it again)
    answers at once. `age` is how many seconds old each report is."""
    deadline = time.monotonic() + max(0.0, min(timeout, WAIT))
    with _COND:
        while _SEQ == after:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            _COND.wait(left)
        now = time.monotonic()
        return {"seq": _SEQ, "at": {p: {**{k: v for k, v in a.items() if k != "t"}, "age": round(now - a["t"], 3)}
                                    for p, a in _AT.items()}}


def forget() -> None:
    """For a test: no Smiski stands anywhere."""
    global _SEQ
    with _COND:
        _AT.clear()
        _SEQ += 1
        _COND.notify_all()
