"""Live news on the phone: TV news channels that stream all day.

Chris, 2026-12-04: "can we put news on here as well like local news as well
as global", then "No, I mean live news." The phone's Home has a Live news
row with two tabs, Local (Los Angeles) and World. A tap plays the channel's
live stream on the room's TV.

Most channels stream on YouTube. A YouTube live stream gets a new video
each time it starts again, so the list keeps each channel's handle and
asks YouTube which video `/@handle/live` lands on now. A channel that is
not live there is left off the list, unless it has its own website with a
live page (`site`): then the TV opens that page.

Checked 2026-12-04 from the laptop: every channel below with a handle was
live, NBC4 and CBS LA were not live on YouTube (their sites play live), and
KTLA has no YouTube handle that answers and its site refused us (403).
"""
from __future__ import annotations

import html
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from homectl import devmode

# id, name, handle on YouTube (or ""), its own live page (or "").
CHANNELS = {
    "local": (
        ("abc7", "ABC7", "ABC7", ""),
        ("fox11", "FOX 11", "FOXLA", ""),
        ("nbc4", "NBC4", "NBCLA", "https://www.nbclosangeles.com/watch/"),
        ("cbsla", "CBS LA", "", "https://www.cbsnews.com/losangeles/live/"),
    ),
    "world": (
        ("bbc", "BBC News", "BBCNews", ""),
        ("aljazeera", "Al Jazeera", "aljazeeraenglish", ""),
        ("sky", "Sky News", "SkyNews", ""),
        ("dw", "DW News", "dwnews", ""),
        ("france24", "France 24", "France24_en", ""),
        ("euronews", "Euronews", "euronews", ""),
        ("abcnews", "ABC News Live", "ABCNews", ""),
        ("nbcnews", "NBC News NOW", "NBCNews", ""),
        ("cbsnews", "CBS News 24/7", "CBSNews", ""),
        ("livenow", "LiveNOW", "LiveNOWFOX", ""),
        ("bloomberg", "Bloomberg", "markets", ""),
    ),
}
FRESH_S = 10 * 60
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
_ID = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"')
_TITLE = re.compile(r'<meta name="title" content="([^"]*)"')
_LOCK = threading.Lock()
_CACHE: dict = {}      # handle -> {"at": time, "id": str | None, "title": str}


def _read(handle: str) -> dict:
    """The video YouTube's /@handle/live lands on now, if it is live."""
    req = urllib.request.Request(f"https://www.youtube.com/@{handle}/live",
                                 headers={"User-Agent": UA, "Accept-Language": "en-US",
                                          "Cookie": "CONSENT=YES+1"})
    with urllib.request.urlopen(req, timeout=8) as r:
        page = r.read().decode("utf-8", "replace")
    m = _ID.search(page)
    live = m and ('"isLiveNow":true' in page or '"isLive":true' in page)
    t = _TITLE.search(page)
    return {"id": m.group(1) if live else None,
            "title": html.unescape(t.group(1)).strip()[:120] if live and t else ""}


# The dev profile reads no network: every channel is live on one real video
# id (Al Jazeera's stream of 2026-12-04), so its picture still loads.
FAKE_VIDEO = "gCNeDWCI0vo"


def _fake(handle: str) -> dict:
    return {"id": FAKE_VIDEO, "title": "Live news from " + handle}


def _stream(handle: str, fresh: bool) -> dict:
    now = time.time()
    with _LOCK:
        got = _CACHE.get(handle)
        if got and not fresh and now - got["at"] < FRESH_S:
            return got
    try:
        out = _fake(handle) if devmode.faking("livenews") else _read(handle)
    except Exception:
        # A failed read keeps the last answer for a minute more, not ten.
        out = dict(got or {"id": None, "title": ""})
        out["at"] = now - FRESH_S + 60
        with _LOCK:
            _CACHE[handle] = out
        return out
    out["at"] = now
    with _LOCK:
        _CACHE[handle] = out
    return out


def channels(fresh: bool = False) -> dict:
    """Both tabs, each a list of channels that can play now: {id, name,
    url, live, video, title}. `video` is the YouTube id (for its picture),
    or None for a channel that opens its own website."""
    handles = [c[2] for tab in CHANNELS.values() for c in tab if c[2]]
    with ThreadPoolExecutor(max_workers=8) as pool:
        got = dict(zip(handles, pool.map(lambda h: _stream(h, fresh), handles)))
    out = {}
    for tab, rows in CHANNELS.items():
        out[tab] = []
        for cid, name, handle, site in rows:
            s = got.get(handle) or {}
            if s.get("id"):
                out[tab].append({"id": cid, "name": name, "live": True, "video": s["id"],
                                 "title": s.get("title") or "",
                                 "url": "https://www.youtube.com/watch?v=" + s["id"]})
            elif site:
                out[tab].append({"id": cid, "name": name, "live": False, "video": None,
                                 "title": "", "url": site})
    return {"ok": True, **out}
