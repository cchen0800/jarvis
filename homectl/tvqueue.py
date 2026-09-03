"""The TV queue: things to watch later, kept until they are watched.

Chris collects videos all day and wants them on the television at night
without searching for each one again. Until now a video existed only while
it played: the panel opened a search, clicked a result, and forgot the URL
the moment the page changed. Nothing survived a deploy, let alone a day.

This is one list in `var/tvqueue.json`. Every item records what it is (a
URL, or a search to run when its turn comes), where it came from, a title,
and when it was added. Playing moves it to `now`; finishing or skipping
moves it to `history` with the last position the screen reported, so
"resume what I was watching" has something to resume. Duplicates are
refused by URL. The list lives in `var/`, not the life OS: it is room state,
the same on the phone, by voice and on the screen because all three read
this file through the server.

Titles come from YouTube's oEmbed endpoint, which needs no key, or from the
page's own <title>. Both are best effort with a short timeout; a queue that
cannot name a video still keeps it.

The playing is not here. `server._queue_play` puts the item on the stage
panel and reads back where it landed; this module only decides what is
next and remembers what happened.
"""
from __future__ import annotations

import html
import json
import os
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid

from . import config

FILE = config.APP_DIR / "var" / "tvqueue.json"
HISTORY_KEEP = 60
TITLE_TIMEOUT_S = 4.0
# A video this close to its end counts as watched when it is left.
DONE_WITHIN_S = 90.0

_LOCK = threading.RLock()

_YT_ID = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/)"
                    r"|youtu\.be/)([A-Za-z0-9_-]{6,})")
_URL = re.compile(r"^https?://\S+$", re.I)


def _read() -> dict:
    try:
        data = json.loads(FILE.read_text())
    except Exception:
        data = {}
    data.setdefault("items", [])
    data.setdefault("history", [])
    data.setdefault("now", None)
    return data


def _write(data: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    data["history"] = data.get("history", [])[-HISTORY_KEEP:]
    fd, tmp = tempfile.mkstemp(dir=FILE.parent, prefix=".tvqueue-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# --------------------------------------------------------------------------
# naming things


def youtube_id(url: str) -> str:
    m = _YT_ID.search(url or "")
    return m.group(1) if m else ""


def canonical(url: str) -> str:
    """One URL per video, so a share link and a watch link are the same
    item. Non-YouTube URLs lose only their fragment."""
    url = (url or "").strip()
    vid = youtube_id(url)
    if vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return url.split("#", 1)[0]


def _fetch(url: str, timeout: float = TITLE_TIMEOUT_S) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 jarvis"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(200_000).decode("utf-8", "replace")


def title_for(url: str) -> dict:
    """The title of a page or video, keyless. `{title, author}` and both
    may be empty; the caller falls back to the host name."""
    url = canonical(url)
    try:
        if youtube_id(url):
            q = urllib.parse.urlencode({"url": url, "format": "json"})
            data = json.loads(_fetch(f"https://www.youtube.com/oembed?{q}"))
            return {"title": str(data.get("title") or ""),
                    "author": str(data.get("author_name") or "")}
        page = _fetch(url)
        m = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = html.unescape(" ".join((m.group(1) if m else "").split()))
        return {"title": title[:160], "author": ""}
    except Exception:
        return {"title": "", "author": ""}


def _host(url: str) -> str:
    try:
        return urllib.parse.urlsplit(url).hostname or url
    except Exception:
        return url


def label(item: dict) -> str:
    return item.get("title") or item.get("query") or _host(item.get("url", ""))


# --------------------------------------------------------------------------
# the list


def items() -> list[dict]:
    with _LOCK:
        return list(_read()["items"])


def state() -> dict:
    """The whole thing, for the phone and the screen."""
    with _LOCK:
        data = _read()
    return {"items": data["items"], "now": data["now"],
            "history": data["history"][-10:][::-1],
            "count": len(data["items"])}


def add(what: str, *, position: str = "end", source: str = "voice",
        title: str = "", name: bool = True) -> dict:
    """Queue a URL or a search. `position` is "end" or "next". A URL already
    queued is refused, and the answer says where it sits."""
    what = " ".join(str(what or "").split())
    if not what:
        return {"ok": False, "why": "say what to queue"}
    if _URL.match(what):
        url = canonical(what)
        item = {"id": uuid.uuid4().hex[:8], "kind": "youtube" if youtube_id(url)
                else "page", "url": url, "title": title, "author": "",
                "source": source, "added_at": time.time()}
        if not item["title"] and name:
            got = title_for(url)
            item["title"] = got["title"]
            item["author"] = got["author"]
    else:
        item = {"id": uuid.uuid4().hex[:8], "kind": "search", "query": what,
                "url": "", "title": title, "author": "", "source": source,
                "added_at": time.time()}
    with _LOCK:
        data = _read()
        for i, row in enumerate(data["items"], 1):
            same = (item["url"] and row.get("url") == item["url"]) or \
                   (item["kind"] == "search" and row.get("kind") == "search"
                    and row.get("query", "").lower() == item["query"].lower())
            if same:
                return {"ok": False, "duplicate": True, "position": i,
                        "item": row,
                        "say": f"{label(row)} is already number {i} in the queue."}
        if position == "next":
            data["items"].insert(0, item)
            at = 1
        else:
            data["items"].append(item)
            at = len(data["items"])
        _write(data)
    return {"ok": True, "item": item, "position": at, "count": at if position != "next" else len(data["items"]),
            "say": f"Queued {label(item)}, number {at}."}


def _find(data: dict, which: str) -> int | None:
    """By id, by number, or by words of the title. None when nothing fits."""
    which = (which or "").strip().lower()
    if not which:
        return None
    rows = data["items"]
    for i, row in enumerate(rows):
        if row.get("id") == which:
            return i
    if which.isdigit() and 1 <= int(which) <= len(rows):
        return int(which) - 1
    if which in ("first", "top"):
        return 0 if rows else None
    if which in ("last", "bottom"):
        return len(rows) - 1 if rows else None
    words = set(re.findall(r"[a-z0-9]+", which))
    best, best_n = None, 0
    for i, row in enumerate(rows):
        have = set(re.findall(r"[a-z0-9]+", label(row).lower()))
        n = len(words & have)
        if n > best_n:
            best, best_n = i, n
    return best


def remove(which: str) -> dict:
    with _LOCK:
        data = _read()
        i = _find(data, which)
        if i is None:
            return {"ok": False, "why": f"nothing in the queue matches {which!r}",
                    "items": [label(r) for r in data["items"]]}
        row = data["items"].pop(i)
        _write(data)
    return {"ok": True, "removed": row, "say": f"Removed {label(row)}."}


def move(which: str, to: str) -> dict:
    """`to` is a number, "next"/"first"/"top", or "last"."""
    with _LOCK:
        data = _read()
        i = _find(data, which)
        if i is None:
            return {"ok": False, "why": f"nothing in the queue matches {which!r}"}
        row = data["items"].pop(i)
        to = (to or "").strip().lower()
        if to in ("next", "first", "top", "1"):
            j = 0
        elif to in ("last", "bottom", "end", ""):
            j = len(data["items"])
        elif to.isdigit():
            j = max(0, min(len(data["items"]), int(to) - 1))
        else:
            data["items"].insert(i, row)
            return {"ok": False, "why": f"where is {to!r}? say a number, next or last"}
        data["items"].insert(j, row)
        _write(data)
    return {"ok": True, "moved": row, "position": j + 1,
            "say": f"{label(row)} is now number {j + 1}."}


def clear(confirm: bool = False) -> dict:
    """Empties the list. Needs a spoken yes first: it is the one thing here
    that cannot be undone."""
    with _LOCK:
        data = _read()
        n = len(data["items"])
        if not n:
            return {"ok": True, "cleared": 0, "say": "The queue is already empty."}
        if not confirm:
            return {"ok": False, "needs_confirm": True, "count": n,
                    "say": f"That clears {n} item{'s' if n != 1 else ''}. "
                           "Ask Chris to say yes, then call clear with confirm."}
        data["items"] = []
        _write(data)
    return {"ok": True, "cleared": n, "say": f"Cleared {n}."}


def take(which: str = "") -> dict | None:
    """Pull the next item (or a named one) off the list to play it. The
    item that was playing, if any, goes to history first."""
    with _LOCK:
        data = _read()
        if which:
            i = _find(data, which)
            if i is None:
                return None
        else:
            i = 0 if data["items"] else None
        if i is None:
            return None
        row = data["items"].pop(i)
        _retire(data, data.get("now"))
        row["started_at"] = time.time()
        data["now"] = row
        _write(data)
    return row


def _retire(data: dict, row: dict | None) -> None:
    if not row:
        return
    row = dict(row)
    row["left_at"] = time.time()
    at, length = row.get("position_s"), row.get("length_s")
    row["watched"] = bool(length and at is not None
                          and float(length) - float(at) <= DONE_WITHIN_S)
    data["history"].append(row)
    data["now"] = None


def now() -> dict | None:
    with _LOCK:
        return _read().get("now")


def landed(url: str = "", title: str = "") -> dict | None:
    """What the screen says is actually playing, written onto the current
    item. A search item becomes a real URL here, so next time it is a URL."""
    with _LOCK:
        data = _read()
        row = data.get("now")
        if not row:
            return None
        if url:
            row["url"] = canonical(url)
            if row.get("kind") == "search" and youtube_id(url):
                row["kind"] = "youtube"
        if title and not row.get("title"):
            row["title"] = title[:160]
        data["now"] = row
        _write(data)
    return row


def note_position(at: float | None, length: float | None = None) -> dict | None:
    """Where the video is, as the screen reported it. Called whenever a
    media action answers, which is the only time the screen tells us."""
    if at is None:
        return None
    with _LOCK:
        data = _read()
        row = data.get("now")
        if not row:
            return None
        row["position_s"] = float(at)
        if length:
            row["length_s"] = float(length)
        row["seen_at"] = time.time()
        data["now"] = row
        _write(data)
    return row


def finish(watched: bool | None = None) -> dict | None:
    """Stop tracking the current item. It goes to history, marked watched
    when the screen last saw it near the end (or as told)."""
    with _LOCK:
        data = _read()
        row = data.get("now")
        if not row:
            return None
        _retire(data, row)
        if watched is not None:
            data["history"][-1]["watched"] = bool(watched)
        _write(data)
    return data["history"][-1]


def resumable() -> dict | None:
    """The most recent unfinished thing, current item first."""
    with _LOCK:
        data = _read()
    if data.get("now"):
        return data["now"]
    for row in reversed(data["history"]):
        if not row.get("watched") and row.get("url"):
            return row
    return None


def requeue(row: dict, position: str = "next") -> dict:
    """Put a history item back on the list, for resume."""
    item = {k: row.get(k) for k in ("id", "kind", "url", "title", "author",
                                    "source", "added_at", "position_s",
                                    "length_s", "query")}
    item["id"] = item.get("id") or uuid.uuid4().hex[:8]
    with _LOCK:
        data = _read()
        data["history"] = [h for h in data["history"] if h.get("id") != item["id"]]
        if position == "next":
            data["items"].insert(0, item)
        else:
            data["items"].append(item)
        _write(data)
    return item


def mark(which: str, watched: bool = True) -> dict:
    """Mark a queued or historic item watched or unwatched by hand."""
    with _LOCK:
        data = _read()
        i = _find(data, which)
        if i is not None:
            row = data["items"].pop(i)
            if watched:
                row["watched"] = True
                row["left_at"] = time.time()
                data["history"].append(row)
                _write(data)
                return {"ok": True, "say": f"Marked {label(row)} watched."}
            data["items"].insert(i, row)
            return {"ok": True, "say": f"{label(row)} is already unwatched."}
        for row in reversed(data["history"]):
            if row.get("id") == which or (which and which.lower() in label(row).lower()):
                row["watched"] = bool(watched)
                if not watched:
                    data["history"].remove(row)
                    data["items"].insert(0, row)
                _write(data)
                word = "watched" if watched else "unwatched, back at the top"
                return {"ok": True, "say": f"Marked {label(row)} {word}."}
    return {"ok": False, "why": f"nothing matches {which!r}"}


def play_url(item: dict) -> str:
    """The URL to open for an item, resuming a YouTube video where it was."""
    url = item.get("url") or ""
    at = item.get("position_s")
    if url and youtube_id(url) and at and float(at) > 15:
        return f"{canonical(url)}&t={int(float(at))}s"
    return url


def spoken_list(limit: int = 5) -> str:
    rows = items()
    if not rows:
        return "The queue is empty."
    head = [f"{i}. {label(r)}" for i, r in enumerate(rows[:limit], 1)]
    more = len(rows) - limit
    return f"{len(rows)} in the queue: " + "; ".join(head) + \
        (f"; and {more} more." if more > 0 else ".")


def spoken_next() -> str:
    rows = items()
    if not rows:
        return "Nothing is queued."
    rest = len(rows) - 1
    return f"Next is {label(rows[0])}" + \
        (f", then {rest} more." if rest > 0 else ", and that is the last one.")


def screen() -> dict:
    """A text card of the queue for the TV."""
    rows = items()
    cur = now()
    lines = []
    if cur:
        lines.append(f"Now: {label(cur)}")
    for i, r in enumerate(rows[:8], 1):
        line = f"{i}. {label(r)}"
        if r.get("author"):
            line += f"  ·  {r['author']}"
        lines.append(line)
    if len(rows) > 8:
        lines.append(f"and {len(rows) - 8} more")
    if not lines:
        lines.append("Nothing queued. Say \"queue this\" on any page.")
    return {"title": f"TV queue ({len(rows)})", "body": "\n".join(lines)}


def card() -> dict | None:
    """One deck card when something is waiting."""
    rows = items()
    if not rows:
        return None
    n = len(rows)
    card = {"eyebrow": "up next", "headline": label(rows[0])[:180],
            "meta": f"{n} in the queue" if n > 1 else "1 in the queue"}
    if rows[0].get("author"):
        card["body"] = rows[0]["author"]
    return card
