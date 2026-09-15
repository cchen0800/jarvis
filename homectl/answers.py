"""Bounded, persistent visual answers; the renderer owns their layout."""
import json
import sqlite3
import time
import uuid
from urllib.parse import urlparse
from . import config

FILE = config.APP_DIR / "var/answers.sqlite3"
LAYOUTS = ("text", "comparison", "checklist", "timeline", "chart", "progress")


def _db():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(FILE, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS answers (id TEXT PRIMARY KEY, at REAL, data TEXT)")
    return db


def history():
    with _db() as db:
        return [json.loads(r[0]) for r in db.execute("SELECT data FROM answers ORDER BY at DESC LIMIT 20")]


def save(body):
    layout = body.get("layout", "text")
    if layout not in LAYOUTS:
        raise ValueError("choose text, comparison, checklist, timeline, chart or progress")
    title = str(body.get("title") or "Answer")[:120]
    summary = str(body.get("summary") or body.get("body") or "")[:4000]
    items = []
    for raw in (body.get("items") or [])[:8]:
        if not isinstance(raw, dict):
            raise ValueError("each answer item needs a label and detail")
        item = {"label": str(raw.get("label") or "")[:120],
                "detail": str(raw.get("detail") or "")[:600],
                "done": bool(raw.get("done", False))}
        value = raw.get("value")
        if isinstance(value, (int, float)) and abs(value) < 1e12:
            item["value"] = value
        items.append(item)
    sources = []
    for source in (body.get("sources") or [])[:6]:
        if isinstance(source, dict) and urlparse(str(source.get("url", ""))).scheme in ("http", "https"):
            sources.append({"label": str(source.get("label") or "Source")[:100],
                            "url": str(source["url"])[:2000]})
    row = {"answer_id": uuid.uuid4().hex, "layout": layout, "title": title,
           "summary": summary, "items": items, "sources": sources,
           "at": time.time(), "status": str(body.get("status") or "complete")[:60]}
    with _db() as db:
        db.execute("INSERT INTO answers VALUES (?,?,?)", (row["answer_id"], row["at"], json.dumps(row)))
        db.execute("DELETE FROM answers WHERE id NOT IN (SELECT id FROM answers ORDER BY at DESC LIMIT 20)")
    return row


def written(row):
    lines = [row["title"], row["summary"]]
    for item in row["items"]:
        lines.append(f"{item['label']}: {item['detail']}" +
                     (f" ({item['value']})" if "value" in item else ""))
    lines.extend(f"{s['label']}: {s['url']}" for s in row["sources"])
    return "\n".join(l for l in lines if l)
