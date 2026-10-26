"""Explicit deadlines and conditions, plus one useful morning planning prompt."""
import json
import fcntl
import re
import sqlite3
import time
import uuid
import threading
from functools import wraps
from datetime import datetime
import urllib.parse
import urllib.request

from . import config, devmode, messaging, settings

_LOCK = threading.RLock()


def serialized(fn):
    @wraps(fn)
    def run(*a, **kw):
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, FILE.with_suffix(".lock").open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                return fn(*a, **kw)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return run


FILE = config.APP_DIR / "var/watches.sqlite3"


def _db():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(FILE, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS watches (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    return db


def rows():
    with _db() as db:
        return [json.loads(r[0]) for r in db.execute("SELECT data FROM watches ORDER BY id")]


def _save(row):
    with _db() as db:
        db.execute("INSERT OR REPLACE INTO watches VALUES (?,?)", (row["id"], json.dumps(row)))


@serialized
def action(action="list", text="", due_at="", url="", contains="", watch_id="", minutes=60):
    if action == "list":
        return {"ok": True, "enabled": bool(settings.get("proactive")), "watches": rows()}
    if action == "add":
        if not str(text).strip():
            raise ValueError("say what the reminder or watch is for")
        due = datetime.fromisoformat(due_at).timestamp() if due_at else None
        if due is not None and due <= time.time():
            raise ValueError("the deadline must be in the future")
        if due is not None and url:
            raise ValueError("choose a deadline or a page condition for each watch")
        if url:
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username:
                raise ValueError("use a public HTTPS page without embedded credentials")
            if not contains.strip():
                raise ValueError("say the exact text that should appear on the watched page")
        if due is None and not url:
            raise ValueError("give a deadline or a page and the condition to watch")
        row = {"id": uuid.uuid4().hex[:12], "text": text[:1000], "due": due,
               "url": url[:2000], "contains": contains[:300], "state": "active",
               "last_check": 0, "generation": 0, "created": time.time()}
        _save(row)
        return {"ok": True, "watch": row}
    found = next((r for r in rows() if r["id"] == watch_id), None)
    if found is None:
        raise ValueError("choose an existing watch id")
    if action not in ("dismiss", "snooze", "complete"):
        raise ValueError("use add, list, dismiss, complete or snooze")
    messaging.cancel(f"watch:{found['id']}:{found['generation']}")
    found["generation"] += 1
    if action == "dismiss":
        found["state"] = "dismissed"
    elif action == "complete":
        found.update(state="completed", completed_at=time.time())
    else:
        resume = time.time() + max(1, min(10080, int(minutes))) * 60
        found.update(state="active", snoozed_until=resume)
        if not found.get("url"):
            found["due"] = resume
    _save(found)
    return {"ok": True, "watch": found}


def _page(url):
    if devmode.ACTIVE:
        raise RuntimeError("external watches are simulated in dev")
    with urllib.request.urlopen(url, timeout=4) as r:
        data = r.read(512 * 1024).decode("utf-8", errors="replace")
    # Compare a stated condition, not byte hashes that change with every ad.
    return " ".join(re.sub(r"<[^>]+>", " ", data).split()).casefold()


@serialized
def tick(now=None):
    now = time.time() if now is None else now
    if not settings.get("proactive"):
        return []
    from . import ambient, initiative, standby
    # Its own switch ("proactive" above) since 2026-10-25, not the old voice switch.
    if initiative.ceiling() < 1:
        return []
    out = []
    checks = 0
    active = [r for r in rows() if r["state"] == "active"]
    for row in sorted(active, key=lambda r: r.get("last_check", 0)):
        if now < row.get("snoozed_until", 0):
            continue
        ready = row["due"] is not None and row["due"] <= now
        if row["url"] and now - row["last_check"] >= 300 and checks < 3:
            checks += 1
            try:
                ready = row["contains"].casefold() in _page(row["url"])
                row.pop("error", None)
            except Exception as e:
                row["error"] = type(e).__name__
            row["last_check"] = now
            _save(row)
        if not ready:
            continue
        if len(out) >= 2:
            break
        body = row["text"] + ("\n" + row["url"] if row["url"] else "")
        key = f"watch:{row['id']}:{row['generation']}"
        msg = messaging.send("chris", body, key, kind="proactive",
                             expires_at=now + 86400)
        row.update(state="notified", delivery=msg["state"], event_key=key)
        _save(row)
        initiative.log({"rung": 1, "asked": 3, "text": body[:400], "watching": row["text"][:80],
                        "did": "watch result saved; phone " + msg["state"], "event_key": key})
        out.append(msg)
    # A room-visible list item is not a commitment to do it today. In
    # particular, groceries must not become daily phone reminders forever.
    # Only a plan explicitly dated for today belongs in this automatic slot;
    # other tasks get reminders through the explicit watch flow above.
    stamp = datetime.fromtimestamp(now)
    key = "plan:" + stamp.date().isoformat()
    if 9 <= stamp.hour < 12 and messaging.lookup(key) is None and not ambient.is_quiet(now):
        from . import health
        day = stamp.date().isoformat()
        facts = health.today(day)
        plan = facts.get("plan") or {}
        workout = facts.get("workout") or {}
        finished = workout.get("today") and workout.get("finished")
        next_step = (plan.get("what") if facts.get("day") == day
                     and plan.get("found") and not finished else None)
        if next_step:
            out.append(messaging.send("chris", "Today's recorded training plan: " + str(next_step), key,
                                      kind="proactive", expires_at=now + 10800))
    return out
