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

`related` asks the same API what plays after a video ("up next",
youtubei/v1/next). The phone reads up next off the TV's own page first,
which is signed in; this is for a page that has none to read, such as a
Short. Signed out, YouTube's home is empty ("Try searching to get started",
2026-10-25), so there is no home feed to ask for here.
"""
from __future__ import annotations

import gzip
import http.client
import itertools
import json
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

HOST = "www.youtube.com"
PATH = "/youtubei/v1/search?prettyPrint=false"
NEXT_PATH = "/youtubei/v1/next?prettyPrint=false"
# The web client youtube.com itself sends. YouTube accepts versions months
# old; if it ever stops, the answer has no results and the phone says so.
CLIENT = {"clientName": "WEB", "clientVersion": "2.20261201.01.00", "hl": "en", "gl": "US"}
TIMEOUT_S = 6.0
KEEP_S = 20 * 60.0         # how long an answer is kept
KEEP_EMPTY_S = 30.0        # empty results expire fast so a hiccup never poisons search
KEEP_MAX = 300             # answers kept at once
PICKS_FROM = 6             # the videos watched last that `picks` starts from
PICKS_MAX = 40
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


def related(video) -> dict:
    """The videos YouTube plays after this one, best first, in the same
    shape as `search`. Shorts are left out."""
    t0 = time.monotonic()
    vid = str(video or "")
    if not re.fullmatch(r"[\w-]{11}", vid):
        return {"ok": False, "error": "That is not a YouTube video."}
    items, cached, error = _get("next:" + vid)
    out = {"ok": items is not None, "video": vid, "cached": cached,
           "ms": round((time.monotonic() - t0) * 1000)}
    if items is None:
        out["error"] = error or "YouTube did not answer."
        return out
    out["results"] = [v for v in items if not v["short"]]
    return out


def picks(watched: list) -> dict:
    """Videos to pick from, by what was watched last: what YouTube plays
    after each of the newest PICKS_FROM, one from each in turn, so one video
    does not fill the list. Nothing already watched, and no Shorts."""
    from_ = list(watched)[:PICKS_FROM]
    if not from_:
        return {"ok": True, "results": []}
    with ThreadPoolExecutor(max_workers=len(from_)) as pool:
        answers = list(pool.map(related, from_))
    rows = [a["results"] for a in answers if a.get("ok")]
    if not rows:
        return {"ok": False, "error": answers[0].get("error") or "YouTube did not answer.", "results": []}
    seen, out = set(watched), []
    for turn in itertools.zip_longest(*rows):
        for v in turn:
            if v and v["id"] not in seen:
                seen.add(v["id"])
                out.append(v)
    return {"ok": True, "results": out[:PICKS_MAX]}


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
        _get(q, background=True)
    finally:
        _warm_slots.release()


def _key(q: str) -> str:
    # Words are the same words in any case. A video's id is not.
    return q if q.startswith("next:") else q.lower()


def _have(q: str) -> bool:
    key = _key(q)
    with _lock:
        hit = _cache.get(key)
        if not hit:
            return key in _flying
        ttl = KEEP_S if hit[1] else KEEP_EMPTY_S
        return time.monotonic() - hit[0] < ttl


def _get(q: str, background: bool = False) -> tuple[list | None, bool, str]:
    """(items, came from the cache, error). `background` is a warm: it gives
    way to the search somebody is waiting for when connections are short."""
    key = _key(q)
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < (KEEP_S if hit[1] else KEEP_EMPTY_S):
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
        trip.items = (parse_next(_ask_next(q[5:], background)) if q.startswith("next:")
                      else parse(_ask(q, background)))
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


def _take(background: bool = False) -> tuple[http.client.HTTPSConnection, bool]:
    """A connection, and whether it was used before (so may be stale).

    A warm leaves the last open connection alone. Chris types a word and the
    phone asks for three suggestions ahead of it, so three warms could take
    every open connection and leave the search he is waiting for to make a
    new one, which costs it a round trip or two (2026-11-13)."""
    with _lock:
        while _idle and not (background and len(_idle) == 1):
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


def _ask(q: str, background: bool = False) -> dict:
    return _post(PATH, {"query": q}, background)


def _ask_next(vid: str, background: bool = False) -> dict:
    return _post(NEXT_PATH, {"videoId": vid}, background)


def _post(path: str, ask: dict, background: bool = False) -> dict:
    body = json.dumps({"context": {"client": CLIENT}, **ask})
    headers = {"Content-Type": "application/json", "Accept-Encoding": "gzip",
               "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"}
    for attempt in range(2):
        conn, used = _take(background)
        try:
            conn.request("POST", path, body, headers)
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
            elif "lockupViewModel" in item:
                v = _lockup(item["lockupViewModel"])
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
    def _is_live(r: dict) -> bool:
        if r.get("lengthText"):
            return False
        for b in r.get("badges") or []:
            meta = b.get("metadataBadgeRenderer") or {}
            if meta.get("style") == "BADGE_STYLE_TYPE_LIVE_NOW" or str(meta.get("label") or "").upper() == "LIVE":
                return True
        for o in r.get("thumbnailOverlays") or []:
            ts = o.get("thumbnailOverlayTimeStatusRenderer") or {}
            if ts.get("style") == "LIVE" or _text(ts.get("text")).upper() == "LIVE":
                return True
        return False
    live = _is_live(r)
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


def parse_next(answer: dict) -> list:
    """The videos in YouTube's "up next", in its order. Since 2025 each is a
    "lockup"; the older compact card is read too."""
    try:
        rows = (answer["contents"]["twoColumnWatchNextResults"]["secondaryResults"]
                ["secondaryResults"]["results"])
    except (KeyError, TypeError):
        raise ValueError("no up next in the answer")
    out, seen = [], set()
    for row in rows:
        v = _lockup(row.get("lockupViewModel")) if "lockupViewModel" in row \
            else _video(row["compactVideoRenderer"]) if "compactVideoRenderer" in row else None
        if v and v["id"] not in seen:
            seen.add(v["id"])
            out.append(v)
    return out


def _lockup(r) -> dict | None:
    if not isinstance(r, dict) or r.get("contentType") != "LOCKUP_CONTENT_TYPE_VIDEO":
        return None
    vid = r.get("contentId")
    if not isinstance(vid, str) or not re.fullmatch(r"[\w-]{11}", vid):
        return None
    md = ((r.get("metadata") or {}).get("lockupMetadataViewModel") or {})
    rows = (((md.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or [])
    parts = [[str(((p.get("text") or {}).get("content")) or "") for p in (row.get("metadataParts") or [])]
             for row in rows if isinstance(row, dict)]
    badge = ""
    for o in ((r.get("contentImage") or {}).get("thumbnailViewModel") or {}).get("overlays") or []:
        for b in (o.get("thumbnailBottomOverlayViewModel") or {}).get("badges") or []:
            badge = badge or str((b.get("thumbnailBadgeViewModel") or {}).get("text") or "")
    views = (parts[1][0] if len(parts) > 1 and parts[1] else "")
    if re.fullmatch(r"[\d.,]+[KMB]?", views):
        views += " views"
    return {"id": vid, "title": str((md.get("title") or {}).get("content") or ""),
            "channel": parts[0][0] if parts and parts[0] else "",
            "length": badge if re.fullmatch(r"\d+(:\d\d){1,2}", badge) else "",
            "views": views, "age": parts[1][1] if len(parts) > 1 and len(parts[1]) > 1 else "",
            "live": badge.upper() == "LIVE", "short": False}
