"""The room-safe data behind Jarvis Home.

Home is visible to roommates and guests. It therefore gets its own explicit
task list instead of scraping Chris's private context, messages, calendar, or
finances. A task only reaches the TV when Chris specifically asks Jarvis to put
it on the home screen.

News is public, cached, and intentionally narrow: AI/technology, markets, and
Los Angeles. One slow feed cannot hold the room server because the feeds are
fetched in parallel and the last successful result remains available.
"""
from __future__ import annotations

import email.utils
import html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from . import config


FILE = config.APP_DIR / "var" / "home.json"
_LOCK = threading.Lock()
_NEWS_LOCK = threading.Lock()
_NEWS_AT = 0.0
_NEWS_ITEMS: list[dict] = []
NEWS_TTL_S = 15 * 60

# Publisher feeds, not a Google News search, and the reason is pictures.
# Google News RSS carries no image at all, and its links are opaque tokens
# that do not redirect, so an article's own picture cannot be reached from
# one (checked 2026-09-02: the link serves a consent page, the guid decodes
# to a protobuf blob). GDELT has images but took 39 seconds. These four
# publish `media:content` or `media:thumbnail` with the story, and answer in
# under a second. Chris's three topics are unchanged.
NEWS_FEEDS = (
    ("AI + technology", "Ars Technica",
     "https://feeds.arstechnica.com/arstechnica/index"),
    ("AI + technology", "Engadget",
     "https://www.engadget.com/rss.xml"),
    ("Markets", "MarketWatch",
     "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("Los Angeles", "Los Angeles Times",
     "https://www.latimes.com/local/rss2.0.xml"),
)
# A picture on the television is wasted under about 480 wide. A feed that
# states a smaller size is skipped; a feed that states no size is trusted,
# because the page caps the picture anyway.
NEWS_IMAGE_MIN_W = 480
NEWS_KEEP = 12
# The TV's screensaver turns its stories over one at a time, so it takes a
# longer list: every story the four feeds gave (six each).
NEWS_POOL = 24
MRSS = {"media": "http://search.yahoo.com/mrss/"}
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")


def _read() -> list[dict]:
    try:
        rows = json.loads(FILE.read_text())
        return rows if isinstance(rows, list) else []
    except Exception:
        return []


def _write(rows: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=2))
    tmp.replace(FILE)


def tasks(include_done: bool = False) -> list[dict]:
    rows = sorted(_read(), key=lambda row: row.get("created_at", 0))
    if not include_done:
        rows = [row for row in rows if not row.get("done")]
    return rows[-6:]


def add_task(text: str) -> dict:
    """Add one item Chris explicitly chose to make visible in the room."""
    text = " ".join(str(text or "").split()).strip()
    if not text:
        raise ValueError("Give me something to put on the home screen.")
    if len(text) > 120:
        text = text[:117].rstrip() + "..."
    row = {"id": uuid.uuid4().hex[:8], "text": text, "done": False,
           "created_at": time.time()}
    with _LOCK:
        rows = _read()
        rows.append(row)
        _write(rows[-80:])
    return {"ok": True, "task": row,
            "note": "Visible on Jarvis Home to anyone in the room."}


def complete_task(which: str) -> dict:
    want = " ".join(str(which or "").split()).strip().lower()
    if not want:
        raise ValueError("Say which home-screen task is done.")
    with _LOCK:
        rows = _read()
        active = [row for row in rows if not row.get("done")]
        match = next((row for row in active if row.get("id") == want), None)
        if match is None and want.isdigit():
            index = int(want) - 1
            match = active[index] if 0 <= index < len(active) else None
        if match is None:
            matches = [row for row in active if want in row.get("text", "").lower()]
            match = matches[0] if len(matches) == 1 else None
        if match is None:
            raise ValueError(f"No single home-screen task matches {which!r}.")
        match["done"] = True
        match["done_at"] = time.time()
        _write(rows)
    return {"ok": True, "completed": match["text"]}


def _clean_title(title: str, source: str) -> str:
    title = html.unescape(re.sub(r"\s+", " ", title or "")).strip()
    suffix = f" - {source}"
    return title[:-len(suffix)].strip() if source and title.endswith(suffix) else title


def _item_image(item: ET.Element) -> str:
    """The story's own picture, biggest first.

    Three tags say the same thing in three feeds, so all three are read:
    `media:content`, `media:thumbnail`, and an image `enclosure`. A stated
    width under NEWS_IMAGE_MIN_W is thrown away, because a 240-pixel
    thumbnail stretched over a television is worse than no picture at all."""
    best, best_w = "", -1
    nodes = (item.findall("media:content", MRSS)
             + item.findall("media:thumbnail", MRSS)
             + item.findall("enclosure"))
    for node in nodes:
        url = (node.get("url") or "").strip()
        kind = (node.get("type") or "").lower()
        if not url.startswith("https://"):
            continue
        if kind and not kind.startswith("image"):
            continue
        if node.tag == "enclosure" and not kind:
            continue
        try:
            width = int(node.get("width") or 0)
        except ValueError:
            width = 0
        if width and width < NEWS_IMAGE_MIN_W:
            continue
        if width > best_w:
            best, best_w = url, width
    return best


def _fetch_feed(topic: str, source: str, url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=6) as response:
        root = ET.fromstring(response.read())
    out = []
    for item in root.findall(".//item")[:6]:
        title = _clean_title(item.findtext("title", ""), source)
        if not title:
            continue
        published = item.findtext("pubDate", "")
        try:
            published_at = email.utils.parsedate_to_datetime(published).timestamp()
        except Exception:
            published_at = 0
        link = (item.findtext("link") or "").strip()
        out.append({"title": title[:180], "source": source[:50],
                    "topic": topic, "published_at": published_at,
                    # The real article address, so "pull that up" can open it.
                    "link": link if link.startswith("https://") else "",
                    "image": _item_image(item)})
    return out


def news(force: bool = False, keep: int = NEWS_KEEP) -> dict:
    """The briefing's stories: the first `keep` of the list."""
    global _NEWS_AT, _NEWS_ITEMS
    now = time.time()
    with _NEWS_LOCK:
        if _NEWS_ITEMS and not force and now - _NEWS_AT < NEWS_TTL_S:
            return {"items": list(_NEWS_ITEMS[:keep]), "updated_at": _NEWS_AT}

    batches: list[list[dict]] = []
    with ThreadPoolExecutor(max_workers=len(NEWS_FEEDS)) as pool:
        jobs = [pool.submit(_fetch_feed, topic, source, url)
                for topic, source, url in NEWS_FEEDS]
        for job in jobs:
            try:
                batches.append(job.result())
            except Exception:
                batches.append([])

    # Round-robin keeps one topic from swallowing the entire briefing.
    items, seen = [], set()
    for index in range(6):
        for batch in batches:
            if index >= len(batch):
                continue
            row = batch[index]
            key = re.sub(r"\W+", "", row["title"].lower())
            if key in seen:
                continue
            seen.add(key)
            items.append(row)
            if len(items) == NEWS_POOL:
                break
        if len(items) == NEWS_POOL:
            break

    with _NEWS_LOCK:
        if items:
            _NEWS_ITEMS, _NEWS_AT = items, now
        return {"items": list(_NEWS_ITEMS[:keep]), "updated_at": _NEWS_AT,
                "stale": not bool(items)}


# ------------------------------------------------------------- the Onion
# A gag Chris asked for on 2026-10-01: the TV screensaver slips an Onion
# story in among the real headlines, under a serious paper's name. It lives
# apart from NEWS_FEEDS on purpose, so the briefing, the deck and the brain
# never read satire as news. Only tvos.standby_headlines mixes it in.
ONION_FEED = "https://theonion.com/feed/"
ONION_TTL_S = 30 * 60
# Satire on a shared TV: a guest reads it too. Skip the crude ones.
ONION_SKIP = re.compile(r"\b(sex\w*|porn\w*|jerk\w* off|masturbat\w*|rape\w*|fuck\w*|shit\w*|cum\w*|"
                        r"penis\w*|vagina\w*|nude\w*|naked|horny|pervs?|orgasm\w*|genital\w*)\b", re.I)
_ONION_LOCK = threading.Lock()
_ONION: dict = {"at": 0.0, "items": []}


def _page_image(url: str) -> str:
    """A story page's own preview picture (its og:image), or ''."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=6) as response:
        head = response.read(200_000).decode("utf-8", "replace")
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', head)
    src = html.unescape(m.group(1)).strip() if m else ""
    return src if src.startswith("https://") else ""


def onion(force: bool = False) -> list[dict]:
    """The newest clean Onion stories, each with its picture. Cached for half
    an hour; a failed fetch keeps the last good list."""
    now = time.time()
    with _ONION_LOCK:
        if _ONION["items"] and not force and now - _ONION["at"] < ONION_TTL_S:
            return list(_ONION["items"])
    try:
        rows = [r for r in _fetch_feed("Satire", "The Onion", ONION_FEED)
                if not ONION_SKIP.search(r["title"])][:4]
        with ThreadPoolExecutor(max_workers=4) as pool:
            pics = list(pool.map(lambda r: _safe(_page_image, r["link"]) if r["link"] else "", rows))
        items = [dict(r, image=r["image"] or pic) for r, pic in zip(rows, pics)]
    except Exception:
        items = []
    with _ONION_LOCK:
        if items:
            _ONION.update(at=now, items=items)
        return list(_ONION["items"])


def _safe(fn, *args) -> str:
    try:
        return fn(*args)
    except Exception:
        return ""


def snapshot() -> dict:
    feed = news()
    return {"ok": True, "tasks": tasks(), "news": feed["items"],
            "news_updated_at": feed["updated_at"],
            "news_stale": feed.get("stale", False),
            "privacy": "room-safe"}
