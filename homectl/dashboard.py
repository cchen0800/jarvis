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

NEWS_FEEDS = (
    ("AI + technology", '(AI OR robotics OR "software engineering") when:2d'),
    ("Markets", '(markets OR economy OR startups) when:1d'),
    ("Los Angeles", '"Los Angeles" when:1d'),
)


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


def _feed_url(query: str) -> str:
    return ("https://news.google.com/rss/search?q="
            + urllib.parse.quote_plus(query)
            + "&hl=en-US&gl=US&ceid=US:en")


def _clean_title(title: str, source: str) -> str:
    title = html.unescape(re.sub(r"\s+", " ", title or "")).strip()
    suffix = f" - {source}"
    return title[:-len(suffix)].strip() if source and title.endswith(suffix) else title


def _fetch_feed(topic: str, query: str) -> list[dict]:
    req = urllib.request.Request(
        _feed_url(query), headers={"User-Agent": "JarvisHome/1.0"})
    with urllib.request.urlopen(req, timeout=4) as response:
        root = ET.fromstring(response.read())
    out = []
    for item in root.findall(".//item")[:5]:
        source_node = item.find("source")
        source = (source_node.text or "News").strip() if source_node is not None else "News"
        title = _clean_title(item.findtext("title", ""), source)
        if not title:
            continue
        published = item.findtext("pubDate", "")
        try:
            published_at = email.utils.parsedate_to_datetime(published).timestamp()
        except Exception:
            published_at = 0
        out.append({"title": title[:180], "source": source[:50],
                    "topic": topic, "published_at": published_at})
    return out


def news(force: bool = False) -> dict:
    global _NEWS_AT, _NEWS_ITEMS
    now = time.time()
    with _NEWS_LOCK:
        if _NEWS_ITEMS and not force and now - _NEWS_AT < NEWS_TTL_S:
            return {"items": list(_NEWS_ITEMS), "updated_at": _NEWS_AT}

    batches: list[list[dict]] = []
    with ThreadPoolExecutor(max_workers=len(NEWS_FEEDS)) as pool:
        jobs = [pool.submit(_fetch_feed, topic, query) for topic, query in NEWS_FEEDS]
        for job in jobs:
            try:
                batches.append(job.result())
            except Exception:
                batches.append([])

    # Round-robin keeps one topic from swallowing the entire briefing.
    items, seen = [], set()
    for index in range(5):
        for batch in batches:
            if index >= len(batch):
                continue
            row = batch[index]
            key = re.sub(r"\W+", "", row["title"].lower())
            if key in seen:
                continue
            seen.add(key)
            items.append(row)
            if len(items) == 6:
                break
        if len(items) == 6:
            break

    with _NEWS_LOCK:
        if items:
            _NEWS_ITEMS, _NEWS_AT = items, now
        return {"items": list(_NEWS_ITEMS), "updated_at": _NEWS_AT,
                "stale": not bool(items)}


def snapshot() -> dict:
    feed = news()
    return {"ok": True, "tasks": tasks(), "news": feed["items"],
            "news_updated_at": feed["updated_at"],
            "news_stale": feed.get("stale", False),
            "privacy": "room-safe"}
