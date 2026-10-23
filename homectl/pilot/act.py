"""The hands, as the pilot holds them.

One function per physical act, each a thin call on the room's route, each
returning the room's own answer. What is added here is only what a loop
needs and a route does not give: an `open` that waits for the page to be
readable, and a `photo` that fetches the bytes the shot route kept.

Nothing here decides anything. The gate (`needs_confirm`, a refused
password field, a missing panel) comes back in the answer and the loop
reads it.
"""
from __future__ import annotations

import time

from . import room


def _settle(before: str, seconds: float = 10.0) -> dict:
    """The read of the page that ARRIVED, not the one that was leaving.

    The panel's read is a cache the appliance pushes after a load. Straight
    after a navigation it still holds the old page, and `wait` for quiet is
    satisfied at once by that old page. So: hold until the address differs
    from the one before, or the read is newer than the request, then wait
    for the new page to go quiet.
    """
    asked = time.time()
    deadline = asked + seconds
    row = {}
    while time.time() < deadline:
        row = read(full=False)
        url = row.get("url") or ""
        fresh = (row.get("age_s") is not None
                 and time.time() - float(row["age_s"]) >= asked)
        if url and url != before and fresh:
            break
        time.sleep(0.4)
    wait(seconds=6)
    return read(full=False)


def open(url: str, size: str = "half", at: str = "center") -> dict:
    """Put a page on the stage and wait until it is readable."""
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    before = read(full=False).get("url") or ""
    out = room.post("/tv/show", {"kind": "panel", "src": url, "size": size,
                                 "at": at, "because": "the pilot"})
    if out.get("kind") != "panel" and not out.get("ok"):
        return {"ok": False, "why": out.get("why") or out.get("error")
                or "the stage did not take the page"}
    if before.rstrip("/") == url.rstrip("/"):
        # Already there. The panel does not reload a page it is showing, so
        # there is nothing to wait for and the read in hand is the page.
        return dict(read(full=False), opened=url, note="that page was already open")
    return dict(_settle(before), opened=url)


def search(site: str, what: str) -> dict:
    """Search a named site. The room builds the address, never the model."""
    before = read(full=False).get("url") or ""
    out = room.post("/stage/search", {"site": site, "what": what,
                                      "source": "pilot"})
    if out.get("ok", True) and not out.get("error"):
        landed = _settle(before)
        out = dict(out, landed=landed.get("url", ""), title=landed.get("title", ""))
    return out


def read(full: bool = True) -> dict:
    return room.get("/stage/panel-text" + ("?full=1" if full else ""))


def photo(width: int = 1280) -> tuple[dict, bytes]:
    """Ask for a fresh photograph and fetch it. (meta, jpeg bytes)."""
    meta = room.post("/stage/shot", {"width": width}, timeout=15)
    if not meta.get("ok"):
        return meta, b""
    return meta, room.get_bytes("/stage/panel-shot")


def click(ref: str, confirm: bool = False, permission: dict | None = None) -> dict:
    body = {"ref": ref, "confirm": confirm, "source": "pilot"}
    if permission:
        body["permission"] = permission
    return room.post("/stage/click", body)


def click_at(x: float, y: float, confirm: bool = False) -> dict:
    return room.post("/stage/click-at", {"x": x, "y": y, "confirm": confirm,
                                         "source": "pilot"})


def type(ref: str, text: str, enter: bool = False, confirm: bool = False) -> dict:
    return room.post("/stage/type", {"ref": ref, "text": text, "enter": enter,
                                     "confirm": confirm, "source": "pilot"})


def key(keys: str = "", text: str = "", quick: bool = False,
        confirm: bool = False) -> dict:
    return room.post("/stage/key", {"keys": keys, "text": text, "quick": quick,
                                    "confirm": confirm, "source": "pilot"})


def scroll(to: str = "down") -> dict:
    return room.post("/stage/scroll", {"to": to, "source": "pilot"})


def scroll_to(text: str = "", ref: str = "") -> dict:
    return room.post("/stage/scroll-to", {"text": text, "ref": ref,
                                           "source": "pilot"})


def scroll_run(action: str = "stop", rate: str = "normal") -> dict:
    return room.post("/stage/scroll-run", {"action": action, "rate": rate,
                                            "source": "pilot"})


def find(text: str) -> dict:
    return room.post("/stage/find", {"text": text})


def wait(text: str = "", url: str = "", seconds: float = 8) -> dict:
    return room.post("/stage/wait", {"text": text, "url": url,
                                     "seconds": seconds}, timeout=seconds + 8)


def back() -> dict:
    out = room.post("/stage/nav", {"how": "back", "source": "pilot"})
    time.sleep(0.8)
    return out


def select(ref: str, option: str) -> dict:
    return room.post("/stage/select", {"ref": ref, "option": option,
                                        "source": "pilot"})


def dom(selector: str) -> dict:
    """Read site-specific structure. Selectors are chosen by policy code."""
    return room.post("/stage/dom", {"selector": selector})


def silence(on: bool) -> dict:
    """Suspend every kind of page audio while Chris answers a question."""
    return room.post("/stage/silence", {"on": bool(on), "source": "pilot"})


def zoom(level: str = "bigger") -> dict:
    return room.post("/stage/zoom", {"level": level, "source": "pilot"})


def close() -> dict:
    return room.post("/stage/close", {})


def note(text: str) -> dict:
    """The pilot's line on the panel bar. Nothing waits on it."""
    return room.post("/stage/note", {"text": text}, timeout=5)


def say(text: str, asked: bool = False) -> dict:
    """One spoken line in the room. The pilot's own voice, used sparingly.

    Narration is speech nobody asked for, so quiet hours hold it back and
    off is off (server.py `_say`). `asked` is for the lines of a question
    the pilot put to Chris and its outcome: the question needs his answer
    in seconds, so it speaks at any hour while Jarvis is on."""
    return room.post("/say", {"text": text, "asked": bool(asked)}, timeout=20)
