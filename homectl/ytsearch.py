"""YouTube search for the phone remote: the results come back to the phone.

Before this, the phone sent the words, the TV opened YouTube's results page,
and Chris picked a video with one tap at the middle of the TV screen. He
played whatever sat there, often a Short (the press log, 2026-10-06 to
2026-10-20). Now the Mini asks YouTube, the phone shows the list, and a tap
opens that one video on the TV.

Speed is the whole point ("latency is critical here as in i don't want to see
any", Chris, 2026-10-21). YouTube itself takes 0.4 to 0.8 s to answer, so:

- One kept-open connection to YouTube, with gzip. A new TLS connection
  costs a round trip or two, and the full answer is 700 KB unzipped.
- Every answer is kept for 20 minutes. The phone asks for the words while
  they are still being typed, and for the top suggestions before he taps
  one (warm), so the list is usually here before he asks for it.
- Two asks for the same words share one trip to YouTube.

It asks YouTube's own web API (youtubei/v1/search), the call youtube.com
makes from a browser. No key, no account, no sign-in: the results are the
ones a signed-out browser sees.
"""
from __future__ import annotations

import gzip
import http.client
import json
import threading
import time
from collections import OrderedDict

HOST = "www.youtube.com"
PATH = "/youtubei/v1/search?prettyPrint=false"
# The web client youtube.com itself sends. YouTube accepts versions months
# old; if it ever stops, the answer has no results and the phone says so.
CLIENT = {"clientName": "WEB", "clientVersion": "2.20251015.01.00", "hl": "en", "gl": "US"}
TIMEOUT_S = 6.0
KEEP_S = 20 * 60.0         # how long an answer is kept
KEEP_MAX = 300             # answers kept at once
WARM_MAX = 3               # suggestions fetched ahead at once
FRESH_S = 50.0             # a connection idle longer than this may be closed by YouTube
MAX_WORDS = 200

_lock = threading.Lock()
_cache: "OrderedDict[str, tuple[float, list]]" = OrderedDict()
_flying: dict[str, "_Trip"] = {}
_idle: list[tuple[float, http.client.HTTPSConnection]] = []
_warm_slots = threading.BoundedSemaphore(WARM_MAX)


class _Trip:
    """One ask of YouTube that later askers for the same words wait on."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.items: list | None = None
        self.error: str = ""


def clean(words) -> str:
    """The words as YouTube gets them: one space between, at most 200 letters."""
    if not isinstance(words, str):
        return ""
    return " ".join(words.split())[:MAX_WORDS]


def search(words, shorts: bool = False) -> dict:
    """The videos YouTube finds for these words, best first.

    Each is {id, title, channel, length, views, age, live, short}. Shorts
    are left out unless `shorts`. `cached` says the answer was already here,
    `ms` is how long this call took.
    """
    t0 = time.monotonic()
    q = clean(words)
    if not q:
        return {"ok": False, "error": "Type something to search for."}
    items, cached, error = _get(q)
    out = {"ok": items is not None, "q": q, "cached": cached,
           "ms": round((time.monotonic() - t0) * 1000)}
    if items is None:
        out["error"] = error or "YouTube did not answer."
        return out
    out["results"] = [v for v in items if shorts or not v["short"]]
    return out


def warm(queries) -> int:
    """Fetches answers before they are asked for, in the background.

    The phone sends its top suggestions while Chris is still typing, so a tap
    on one finds its list here. Returns how many trips it started."""
    started = 0
    for words in list(queries or [])[:WARM_MAX]:
        q = clean(words)
        if not q or _have(q):
            continue
        if not _warm_slots.acquire(blocking=False):
            break
        started += 1
        threading.Thread(target=_warm_one, args=(q,), daemon=True, name="yt-warm").start()
    return started


def prime() -> None:
    """Opens a connection to YouTube now, so the first search does not wait
    for one. The phone asks when the search box takes the focus."""
    with _lock:
        if any(time.monotonic() - at < FRESH_S for at, _ in _idle):
            return
    threading.Thread(target=_prime_one, daemon=True, name="yt-prime").start()


def _prime_one() -> None:
    conn = http.client.HTTPSConnection(HOST, timeout=TIMEOUT_S)
    try:
        conn.connect()
    except OSError:
        conn.close()
        return
    _give_back(conn)


def _warm_one(q: str) -> None:
    try:
        _get(q)
    finally:
        _warm_slots.release()


def _have(q: str) -> bool:
    key = q.lower()
    with _lock:
        hit = _cache.get(key)
        return bool(hit and time.monotonic() - hit[0] < KEEP_S) or key in _flying


def _get(q: str) -> tuple[list | None, bool, str]:
    """(items, came from the cache, error)."""
    key = q.lower()
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < KEEP_S:
            _cache.move_to_end(key)
            return hit[1], True, ""
        trip = _flying.get(key)
        mine = trip is None
        if mine:
            trip = _flying[key] = _Trip()
    if not mine:
        trip.done.wait(TIMEOUT_S * 2 + 1)
        return trip.items, False, trip.error
    try:
        trip.items = parse(_ask(q))
        with _lock:
            _cache[key] = (time.monotonic(), trip.items)
            _cache.move_to_end(key)
            while len(_cache) > KEEP_MAX:
                _cache.popitem(last=False)
    except Exception as e:  # a failure is an answer too, not a crash
        trip.error = _plain(e)
    finally:
        with _lock:
            _flying.pop(key, None)
        trip.done.set()
    return trip.items, False, trip.error


def _plain(e: Exception) -> str:
    if isinstance(e, (TimeoutError, OSError)):
        return "YouTube did not answer in time."
    return "YouTube's answer could not be read."


def _take() -> tuple[http.client.HTTPSConnection, bool]:
    """A connection, and whether it was used before (so may be stale)."""
    with _lock:
        while _idle:
            at, conn = _idle.pop()
            if time.monotonic() - at < FRESH_S * 2:
                return conn, True
            conn.close()
    return http.client.HTTPSConnection(HOST, timeout=TIMEOUT_S), False


def _give_back(conn: http.client.HTTPSConnection) -> None:
    with _lock:
        _idle.append((time.monotonic(), conn))
        while len(_idle) > 4:
            _idle.pop(0)[1].close()


def _ask(q: str) -> dict:
    body = json.dumps({"context": {"client": CLIENT}, "query": q})
    headers = {"Content-Type": "application/json", "Accept-Encoding": "gzip",
               "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"}
    for attempt in range(2):
        conn, used = _take()
        try:
            conn.request("POST", PATH, body, headers)
            r = conn.getresponse()
            data = r.read()
        except (OSError, http.client.HTTPException):
            conn.close()
            # A kept connection YouTube had closed: once more on a new one.
            if used and attempt == 0:
                continue
            raise
        if r.getheader("Connection", "").lower() == "close":
            conn.close()
        else:
            _give_back(conn)
        if r.status != 200:
            raise ValueError(f"YouTube answered {r.status}")
        if r.getheader("Content-Encoding", "") == "gzip":
            data = gzip.decompress(data)
        return json.loads(data)
    raise OSError("no connection")


# ------------------------------------------------------------ the answer
def _text(node) -> str:
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return str(node["simpleText"])
    return "".join(str(r.get("text", "")) for r in node.get("runs") or [] if isinstance(r, dict))


def parse(answer: dict) -> list:
    """The videos in YouTube's answer, in its order, Shorts marked."""
    out, seen = [], set()
    try:
        sections = (answer["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]
                    ["sectionListRenderer"]["contents"])
    except (KeyError, TypeError):
        raise ValueError("no results in the answer")
    for section in sections:
        for item in (section.get("itemSectionRenderer") or {}).get("contents") or []:
            if "videoRenderer" in item:
                v = _video(item["videoRenderer"])
                if v and v["id"] not in seen:
                    seen.add(v["id"])
                    out.append(v)
            elif "gridShelfViewModel" in item or "reelShelfRenderer" in item:
                shelf = item.get("gridShelfViewModel") or item.get("reelShelfRenderer") or {}
                for s in shelf.get("contents") or shelf.get("items") or []:
                    v = _short(s)
                    if v and v["id"] not in seen:
                        seen.add(v["id"])
                        out.append(v)
    return out


def _video(r: dict) -> dict | None:
    vid = r.get("videoId")
    if not isinstance(vid, str) or not vid:
        return None
    nav = r.get("navigationEndpoint") or {}
    url = ((nav.get("commandMetadata") or {}).get("webCommandMetadata") or {}).get("url", "")
    badges = json.dumps(r.get("badges") or []) + json.dumps(r.get("thumbnailOverlays") or [])
    live = "LIVE" in badges and not r.get("lengthText")
    return {
        "id": vid,
        "title": _text(r.get("title")),
        "channel": _text(r.get("ownerText") or r.get("longBylineText")),
        "length": _text(r.get("lengthText")),
        "views": _text(r.get("shortViewCountText")) or _text(r.get("viewCountText")),
        "age": _text(r.get("publishedTimeText")),
        "live": live,
        "short": "reelWatchEndpoint" in nav or url.startswith("/shorts/"),
    }


def _short(item: dict) -> dict | None:
    s = item.get("shortsLockupViewModel") or (item.get("reelItemRenderer") and item)
    if not isinstance(s, dict):
        return None
    if "reelItemRenderer" in item:
        r = item["reelItemRenderer"]
        vid, title = r.get("videoId"), _text(r.get("headline"))
        views = _text(r.get("viewCountText"))
    else:
        cmd = ((s.get("onTap") or {}).get("innertubeCommand") or {})
        vid = (cmd.get("reelWatchEndpoint") or {}).get("videoId")
        meta = s.get("overlayMetadata") or {}
        title = (meta.get("primaryText") or {}).get("content", "")
        views = (meta.get("secondaryText") or {}).get("content", "")
        if not title:
            title = str(s.get("accessibilityText", "")).rsplit(", ", 1)[0]
    if not isinstance(vid, str) or not vid:
        return None
    return {"id": vid, "title": title, "channel": "", "length": "", "views": views,
            "age": "", "live": False, "short": True}
