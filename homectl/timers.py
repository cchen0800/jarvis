"""Spoken timers and reminders.

"Jarvis, twenty minutes on the pasta" should survive a daemon restart, so
timers live in var/timers.json and a background thread in the server checks
them every couple of seconds. A firing timer speaks through ambient.announce
with urgent=True: a timer Chris set is a thing he asked for, so it speaks at
any hour. Quiet hours gate the unprompted, not the requested.
"""
from __future__ import annotations

import json
import threading
import time
import uuid

from . import config

FILE = config.APP_DIR / "var" / "timers.json"
_LOCK = threading.Lock()


def _read() -> list[dict]:
    try:
        return json.loads(FILE.read_text())
    except Exception:
        return []


def _write(rows: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1))
    tmp.replace(FILE)


def set_timer(minutes: float | None = None, at: str | None = None,
              label: str = "") -> dict:
    """minutes for a countdown, or at='HH:MM' (24h) for a clock time. A clock
    time already past today means tomorrow."""
    now = time.time()
    if minutes is not None and float(minutes) > 0:
        due = now + float(minutes) * 60
    elif at:
        hour, minute = (int(x) for x in at.strip().split(":"))
        lt = time.localtime(now)
        due = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hour, minute,
                           0, 0, 0, -1))
        if due <= now:
            due += 86400
    else:
        raise ValueError("Give minutes or a clock time.")
    row = {"id": uuid.uuid4().hex[:8], "due": due,
           "label": (label or "").strip()[:120], "set_at": now}
    with _LOCK:
        rows = _read()
        rows.append(row)
        _write(rows)
    return {"ok": True, "id": row["id"], "label": row["label"],
            "fires": time.strftime("%H:%M", time.localtime(due)),
            "in_minutes": round((due - now) / 60, 1)}


def list_timers() -> list[dict]:
    now = time.time()
    return [{"id": r["id"], "label": r["label"],
             "fires": time.strftime("%H:%M", time.localtime(r["due"])),
             "in_minutes": round((r["due"] - now) / 60, 1)}
            for r in sorted(_read(), key=lambda r: r["due"])]


def cancel(which: str = "all") -> dict:
    want = (which or "all").strip().lower()
    with _LOCK:
        rows = _read()
        if want in ("all", "everything", ""):
            _write([])
            return {"ok": True, "cancelled": len(rows)}
        keep = [r for r in rows
                if r["id"] != want and want not in (r["label"] or "").lower()]
        _write(keep)
        dropped = len(rows) - len(keep)
    if not dropped:
        raise ValueError(f"No timer matching {which!r}")
    return {"ok": True, "cancelled": dropped}


def _fire(row: dict) -> None:
    from . import ambient
    label = row["label"] or "your timer"
    minutes = round((time.time() - row["set_at"]) / 60)
    text = (f"That's {label}." if row["label"]
            else f"Your {minutes} minute timer is up.")
    ambient.announce(text, signal="alert", urgent=True)


def tick() -> int:
    """Fire everything due. Returns how many fired."""
    now = time.time()
    with _LOCK:
        rows = _read()
        due = [r for r in rows if r["due"] <= now]
        if due:
            _write([r for r in rows if r["due"] > now])
    for row in due:
        try:
            _fire(row)
        except Exception:
            pass
    return len(due)


def start_watcher() -> None:
    """Run inside the server process; survives nothing, so timers persist on
    disk and the next start resumes them."""
    def loop() -> None:
        while True:
            try:
                tick()
            except Exception:
                pass
            time.sleep(2)
    threading.Thread(target=loop, daemon=True, name="timers").start()
