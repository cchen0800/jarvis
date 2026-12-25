"""The bedroom's alarms: a list, each with its own days, like the iPhone's.

Chris, 2026-12-25: "allow me to set like a schedule similar to how Apple
does it in the app", and "make it so that the lights off in the morning is
like master". Before this there was one alarm, on weekdays or every day.

A row is {id, time, days, label, on, sunrise, tv, music, date, rang, skip,
why, force}:
- `time` is "HH:MM". `days` are weekday numbers, Monday 0 to Sunday 6. No
  days is an alarm that rings once: `date` says which day, and it switches
  itself off after.
- `sunrise` is how many minutes before the alarm the lights start to rise,
  or 0 for no lights. `tv` puts the morning on the TV, `music` plays on it.
- `rang` is the last day it was dealt with, so a restart never rings a day
  twice. `skip` is one day it stays quiet, and `why` says who chose that:
  "you" (the Skip button) or "lights" (lights off, below). `force` is a day
  the lights may not skip, because he pressed Undo.
- `off_days` are dates further ahead it stays quiet, such as a holiday. They
  are kept apart from `skip`, which holds one day and is written over.

Lights off is the master. Every bedroom light turned off by hand between
HOLD_S before the sunrise and the alarm skips that alarm. On 2026-12-25 he
pressed All off at 8:12 and the sunrise lit the room at 8:15.

homectl/wake.py rings them. This file only keeps the list and answers when.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import date, datetime, timedelta

from . import config

FILE = config.APP_DIR / "var" / "alarms.json"
SUNRISES = (0, 10, 20, 30)      # minutes of rising light, 0 for none
HOLD_S = 60 * 60.0              # lights off this long before a sunrise skips it
LATE_S = 15 * 60.0              # a server back this late after an alarm lets it go
MAX_ROWS = 20
AHEAD_DAYS = 15                 # far enough to see past a skipped week

_lock = threading.RLock()


# ---------------------------------------------------------------- the list

def _first() -> list[dict]:
    """Before the first save: the one alarm there was, as Settings had it."""
    from . import settings
    kept = settings._stored()
    days = {"every": list(range(7)), "weekends": [5, 6]}.get(
        kept.get("alarm_days"), [0, 1, 2, 3, 4])
    at = str(kept.get("alarm_time") or "08:35")
    return [{**clean({"time": at, "days": days,
                      "on": kept.get("alarm", True) is not False
                      and kept.get("alarm_days") != "never"}),
             "id": "first", "rang": str(config.read_state().get("wake_rang_on") or "")}]


def rows() -> list[dict]:
    """Every alarm, earliest in the day first."""
    try:
        got = json.loads(FILE.read_text())["rows"]
    except (OSError, ValueError, KeyError, TypeError):
        got = _first()
    return sorted(got, key=lambda r: r["time"])


def _save(got: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=FILE.parent, prefix=".alarms.")
    with os.fdopen(fd, "w") as f:
        json.dump({"rows": got}, f, indent=1)
    os.replace(tmp, FILE)


def clean(body: dict) -> dict:
    """An alarm from the phone, checked. Raises ValueError with a plain reason."""
    if not isinstance(body, dict):
        raise ValueError("Send an alarm.")
    at = str(body.get("time") or "")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
        raise ValueError("The time is HH:MM, 24-hour.")
    days = body.get("days", [])
    if not isinstance(days, list) or any(type(d) is not int or not 0 <= d <= 6 for d in days):
        raise ValueError("Days are numbers, Monday 0 to Sunday 6.")
    sunrise = body.get("sunrise", 20)
    if type(sunrise) is not int or sunrise not in SUNRISES:
        raise ValueError("The sunrise is 0, 10, 20 or 30 minutes.")
    tv = body.get("tv", True) is not False
    if not sunrise and not tv:
        raise ValueError("Turn on the sunrise or the TV.")
    return {"id": uuid.uuid4().hex[:8], "time": at, "days": sorted(set(days)),
            "label": str(body.get("label") or "").strip()[:30],
            "on": body.get("on", True) is not False, "sunrise": sunrise, "tv": tv,
            # The music comes out of the TV, so it needs the TV.
            "music": tv and body.get("music", True) is not False,
            "date": "", "rang": "", "skip": "", "why": "", "force": ""}


# ---------------------------------------------------------------- when

def _times(row: dict, now: float):
    """The moments a row is set for, from today on, rung or not."""
    hour, minute = map(int, row["time"].split(":"))
    today = datetime.fromtimestamp(now).date()
    for ahead in range(AHEAD_DAYS):
        day = today + timedelta(days=ahead)
        if (day.weekday() in row["days"]) if row["days"] else (day.isoformat() == row["date"]):
            yield datetime(day.year, day.month, day.day, hour, minute).astimezone()


def _rise(row: dict, at: datetime) -> float:
    return at.timestamp() - row["sunrise"] * 60


def _quiet(row: dict, at: datetime, dark: float) -> str:
    """Why a row does not ring at `at`: "rang", "you", "lights" or "". `dark`
    is when he last turned the whole bedroom off by hand, 0 if it is not off."""
    day = at.date().isoformat()
    if row["skip"] == day:
        return row["why"] or "you"
    if day in row.get("off_days", ()):
        return "you"
    if row["rang"] == day:
        return "rang"
    if (dark and row["force"] != day
            and _rise(row, at) - HOLD_S <= dark <= at.timestamp()):
        return "lights"
    return ""


def _look(row: dict, now: float, dark: float) -> tuple[datetime | None, dict | None]:
    """A row's next ring, and the first skipped one before it."""
    skipped = None
    if row["on"]:
        for at in _times(row, now):
            if at.timestamp() <= now:
                continue
            why = _quiet(row, at, dark)
            if not why:
                return at, skipped
            if why != "rang" and skipped is None:
                skipped = {"id": row["id"], "at": at.isoformat(), "why": why}
    return None, skipped


def status(now: float, dark: float = 0.0) -> dict:
    """Every alarm with its next ring, the first of those, and the first
    skipped one when it comes before them."""
    out, first, skipped = [], None, None
    for row in rows():
        at, missed = _look(row, now, dark)
        out.append({**{k: row[k] for k in ("id", "time", "days", "label", "on", "sunrise", "tv", "music")},
                    "next": at.isoformat() if at else None, "skipped": missed})
        if at and (first is None or at < first[0]):
            first = (at, row)
        if missed and (skipped is None or missed["at"] < skipped["at"]):
            skipped = missed
    if skipped and first and first[0].isoformat() < skipped["at"]:
        skipped = None
    return {"on": any(r["on"] for r in out), "alarms": out,
            "next": first[0].isoformat() if first else None,
            "next_id": first[1]["id"] if first else None,
            "sunrise": first[1]["sunrise"] if first else 0, "skipped": skipped}


def _done(row: dict, day: str, why: str = "") -> None:
    """This day is dealt with. An alarm with no days switches itself off."""
    row["rang"] = day
    if why:
        row.update(skip=day, why=why)
    if not row["days"]:
        row.update(on=False, date="")


def due(now: float, dark: float = 0.0) -> list[tuple[dict, float, str]]:
    """The alarms whose sunrise starts now, as (row, ring time, why not).
    Each is stamped before it is answered, so it is answered once."""
    out = []
    with _lock:
        got = rows()
        for row in got:
            if not row["on"]:
                continue
            for at in list(_times(row, now))[:2]:     # tomorrow's sunrise can start today
                ring = at.timestamp()
                if now < _rise(row, at) or row["rang"] == at.date().isoformat():
                    continue
                why = _quiet(row, at, dark)
                if not why and now > ring + LATE_S:
                    why = "late"
                _done(row, at.date().isoformat(), "lights" if why == "lights" else "")
                out.append((dict(row), ring, why))
                break
        if out:
            _save(got)
    return out


def skipped_now(row_id: str, day: date, why: str) -> None:
    """He ended this alarm's sunrise: lights off, or the Skip button."""
    with _lock:
        got = rows()
        for row in got:
            if row["id"] == row_id:
                _done(row, day.isoformat(), why)
        _save(got)


# ---------------------------------------------------------------- the phone

def _skip_date(row: dict, day, now: float) -> None:
    """Leave out one named date, YYYY-MM-DD, from tomorrow to a year ahead.
    Today is the plain skip, which also ends a sunrise that runs."""
    today = datetime.fromtimestamp(now).date()
    try:
        when = date.fromisoformat(day)
    except (TypeError, ValueError):
        raise ValueError("The date is YYYY-MM-DD.") from None
    if not today < when <= today + timedelta(days=366):
        raise ValueError("The date is from tomorrow to a year ahead.")
    if when.weekday() not in row["days"]:
        raise ValueError("That alarm does not ring on that day.")
    kept = {d for d in row.get("off_days", ()) if d >= today.isoformat()}
    row["off_days"] = sorted(kept | {when.isoformat()})


def _set_from(row: dict, now: float) -> None:
    """A row that is new, moved or switched on. Today's time, when it has
    passed, waits for its next day, and never rings at once."""
    row.update(rang="", skip="", why="", force="")
    hour, minute = map(int, row["time"].split(":"))
    today = datetime.fromtimestamp(now)
    past = (today.hour, today.minute) >= (hour, minute)
    if past:
        row["rang"] = today.date().isoformat()
    row["date"] = "" if row["days"] else (today.date() + timedelta(days=int(past))).isoformat()


def change(body: dict, now: float, dark: float = 0.0) -> dict:
    """POST /wake: {action: "add", alarm}, {action: "edit", id, alarm},
    {action: "set", id, on}, {action: "delete" | "skip" | "undo", id}.
    A skip with a `date` leaves out that day, not the next ring.
    Answers the row, and whether its next ring moved or went."""
    body = body if isinstance(body, dict) else {}
    action = body.get("action")
    with _lock:
        got = rows()
        if action == "add":
            if len(got) >= MAX_ROWS:
                raise ValueError("That is the most alarms there can be.")
            row = clean(body.get("alarm"))
            _set_from(row, now)
            got.append(row)
            _save(got)
            return {"row": row, "moved": False}
        row = next((r for r in got if r["id"] == body.get("id")), None)
        if row is None:
            raise ValueError("That alarm is gone.")
        moved = True
        if action == "edit":
            new = clean(body.get("alarm"))
            moved = any(new[k] != row[k] for k in ("time", "days", "on"))
            row.update({k: new[k] for k in ("time", "days", "label", "on", "sunrise", "tv", "music")})
            if moved:
                _set_from(row, now)
        elif action == "set":
            row["on"] = bool(body.get("on"))
            if row["on"]:
                _set_from(row, now)
        elif action == "delete":
            got.remove(row)
        elif action == "skip" and body.get("date") is not None:
            _skip_date(row, body["date"], now)
        elif action == "skip":
            at, _ = _look(row, now, dark)
            if at is None:
                raise ValueError("That alarm has no next ring to skip.")
            row.update(skip=at.date().isoformat(), why="you")
            if not row["days"]:
                row.update(on=False, date="")
        elif action == "undo":
            _, missed = _look(row, now, dark)
            day = missed["at"][:10] if missed else ""
            row.update(skip="", why="", force=day)
            row["off_days"] = [d for d in row.get("off_days", ()) if d != day]
            if row["rang"] == day:
                row["rang"] = ""
        else:
            raise ValueError("Send add, edit, set, delete, skip or undo.")
        _save(got)
        return {"row": row, "moved": moved}
