"""Timed lights: a look, a lamp theme, a light show or lights off, at a time.

Chris, 2026-12-08: "nice custom features such as lights on at a certain
time". It sits behind the Labs switch `timed_lights`, off by default, so no
room changes until he turns it on.

A row is {id, name, at, offset, days, room, what, name_of, until, on}:
- `at` is "HH:MM" or "sunset", and `offset` moves a sunset row by minutes
  (-30 is half an hour before).
- `days` are weekday numbers, Monday 0 to Sunday 6.
- `room` is "bedroom" or "living".
- `what` is "look", "lamp_theme", "show" or "off", and `name_of` names the
  look, the theme or the show.
- `until` is "HH:MM" or "", for a show only (FT-04): the show stops then.
  An end at or before the start is the next morning. The stop happens only
  if the start really ran that day, and server.py stops only the show the
  row started, so a show Chris picked himself plays on.

How it runs, like homectl/wake.py:
- One thread looks every TICK_S. A row fires once at its minute. Its day is
  stamped in the same file, so a restart never fires it twice.
- A row more than LATE_S past its minute is stamped and skipped, never
  fired late (a server that was down at 18:00 does not light the room at
  21:00).
- It acts through the same functions the phone's presses call. server.py
  hands them in (start(doers=...)), so there is no second path to a light.
- It never touches a TV. A show moves lights only.

Sunset is computed here with the NOAA formula for West LA, with no network.
"""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import time
import uuid
from datetime import date, datetime, timedelta

from . import config, devmode

FILE = config.APP_DIR / "var" / "routines.json"
SWITCH = "timed_lights"              # the Labs switch in homectl/settings.py
TICK_S = 20.0
LATE_S = 10 * 60.0                   # later than this, the day is skipped
LAT, LON = 34.05, -118.44            # West LA, 90025
ROOMS = ("bedroom", "living")
WHATS = ("look", "lamp_theme", "show", "off")
MAX_ROWS = 40

_lock = threading.Lock()
_doers: dict = {}
_started = False
# What the Labs switch read at the last tick: None before the first. A
# switch seen off and then on skips every row already past today, the way
# a row switched back on does. A restart (None) still runs a row that came
# due in the last LATE_S.
_was_on: bool | None = None


# ---------------------------------------------------------------- sunset

def sunset(day: date) -> datetime:
    """Local sunset in West LA on `day`, as an aware datetime (NOAA's
    general solar position formula, good to a minute or two)."""
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1 + 0.5)       # the year as an angle, at noon
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                   - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    lat = math.radians(LAT)
    cos_h = (math.cos(math.radians(90.833)) / (math.cos(lat) * math.cos(decl))
             - math.tan(lat) * math.tan(decl))
    hour_angle = math.degrees(math.acos(max(-1.0, min(1.0, cos_h))))
    utc_min = 720 - 4 * (LON - hour_angle) - eq
    midnight = datetime(day.year, day.month, day.day, tzinfo=_utc())
    return (midnight + timedelta(minutes=utc_min)).astimezone()


def _utc():
    from datetime import timezone
    return timezone.utc


# ---------------------------------------------------------------- the rows

def _load() -> dict:
    try:
        data = json.loads(FILE.read_text())
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("rows", [])
    data.setdefault("fired", {})
    return data


def _save(data: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=FILE.parent, prefix=".routines.")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, FILE)


def clean(body: dict) -> dict:
    """A row from the phone, checked. Raises ValueError with a plain reason."""
    if not isinstance(body, dict):
        raise ValueError("Send a row.")
    at = str(body.get("at") or "").strip().lower()
    if at != "sunset" and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
        raise ValueError("The time is HH:MM or sunset.")
    offset = body.get("offset", 0)
    if type(offset) is not int or not -180 <= offset <= 180:
        raise ValueError("Sunset can move up to 180 minutes either way.")
    days = body.get("days", list(range(7)))
    if (not isinstance(days, list) or not days
            or any(type(d) is not int or not 0 <= d <= 6 for d in days)):
        raise ValueError("Pick at least one day.")
    room = body.get("room")
    if room not in ROOMS:
        raise ValueError("The room is bedroom or living.")
    what = body.get("what")
    if what not in WHATS:
        raise ValueError("Pick a look, a lamp theme, a show or off.")
    name_of = str(body.get("name_of") or "").strip()[:60]
    if what != "off" and not name_of:
        raise ValueError("Name the look, the theme or the show.")
    if what == "lamp_theme" and room != "living":
        raise ValueError("The lamps are in the living room.")
    until = str(body.get("until") or "").strip() if what == "show" else ""
    if until and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", until):
        raise ValueError("The end is HH:MM.")
    if until and until == at:
        raise ValueError("The end is the start.")
    return {"id": str(body.get("id") or uuid.uuid4().hex[:8]),
            "name": str(body.get("name") or "").strip()[:40],
            "at": at, "offset": offset if at == "sunset" else 0,
            "days": sorted(set(days)), "room": room, "what": what,
            "name_of": name_of if what != "off" else "", "until": until,
            "on": body.get("on", True) is not False}


def due_at(row: dict, day: date) -> datetime:
    """The minute a row fires on `day`, local time."""
    if row["at"] == "sunset":
        at = sunset(day) + timedelta(minutes=row.get("offset", 0))
        return at.replace(second=0, microsecond=0)
    hour, minute = (int(x) for x in row["at"].split(":"))
    return datetime(day.year, day.month, day.day, hour, minute).astimezone()


def ends_at(row: dict, day: date) -> datetime | None:
    """The minute a show started on `day` stops, or None with no end."""
    if not row.get("until"):
        return None
    hour, minute = (int(x) for x in row["until"].split(":"))
    end = datetime(day.year, day.month, day.day, hour, minute).astimezone()
    if end <= due_at(row, day):
        end = (datetime(day.year, day.month, day.day, hour, minute)
               + timedelta(days=1)).astimezone()
    return end


# ---------------------------------------------------------------- the clock

def _switched_on() -> bool:
    from . import settings
    return bool(settings.get(SWITCH))


def _act(row: dict) -> dict:
    doer = _doers.get(row["what"])
    if doer is None:
        return {"ok": False, "error": "nothing can do that here"}
    return doer(row) or {}


def _nobody_in(row: dict) -> bool:
    """A bedroom row that lights the room waits while Chris is away. Leave
    home (homectl/leavehome.py) turns his room off when he goes and nothing
    turns it back on when he comes home (Chris, 2026-12-02); a sunset row
    would light an empty room all evening. The living room is shared, so
    its rows run, and an "off" or a show's end always runs. No phone set up
    yet is not the same as away."""
    if row.get("room") == "living" or row.get("what") == "off" or row.get("stop"):
        return False
    try:
        from . import presence
        return presence.status().get("anyone_home") is False
    except Exception:
        return False


def tick(now: float | None = None) -> list[dict]:
    """One look at the clock. Returns what each due row did."""
    global _was_on
    if not _switched_on():
        _was_on = False
        return []
    now = now or time.time()
    stamp = datetime.fromtimestamp(now).astimezone()
    today = stamp.date()
    did: list[dict] = []
    with _lock:
        data = _load()
        if _was_on is False:              # the switch just went on
            for row in data["rows"]:
                _skip_today_if_past(data, row, now)
            _save(data)
        _was_on = True
        due = []
        for row in data["rows"]:
            if not row.get("on", True) or today.weekday() not in row["days"]:
                continue
            if data["fired"].get(row["id"]) == today.isoformat():
                continue
            at = due_at(row, today).timestamp()
            if now < at:
                continue
            data["fired"][row["id"]] = today.isoformat()
            if now - at > LATE_S:
                did.append({"id": row["id"], "fired": False, "why": "too late"})
                continue
            if row.get("until"):
                data["fired"][row["id"] + ":ran"] = today.isoformat()
            due.append(row)
        for row in data["rows"]:          # the ends of timed shows (FT-04)
            for day in (today, today - timedelta(days=1)):
                end = ends_at(row, day)
                if (end is None or now < end.timestamp()
                        or data["fired"].get(row["id"] + ":ran") != day.isoformat()
                        or data["fired"].get(row["id"] + ":end") == day.isoformat()):
                    continue
                data["fired"][row["id"] + ":end"] = day.isoformat()
                if now - end.timestamp() > LATE_S:
                    did.append({"id": row["id"], "stopped": False, "why": "too late"})
                    continue
                due.append({**row, "stop": True})
        if did or due:
            _save(data)
    for row in due:                       # outside the lock: a light is slow
        if _nobody_in(row):
            did.append({"id": row["id"], "fired": False, "why": "nobody home"})
            continue
        try:
            out = _act(row)
            did.append({"id": row["id"], "stopped" if row.get("stop") else "fired": True,
                        "ok": out.get("ok", True) is not False})
        except Exception as e:
            did.append({"id": row["id"], "stopped" if row.get("stop") else "fired": True, "ok": False,
                        "error": f"{type(e).__name__}: {e}"[:120]})
    return did


# ---------------------------------------------------------------- the routes

def status(now: float | None = None) -> dict:
    now = now or time.time()
    today = datetime.fromtimestamp(now).astimezone().date()
    rows = _load()["rows"]
    out = []
    for row in rows:
        nxt = None
        for ahead in range(8):
            day = today + timedelta(days=ahead)
            if day.weekday() in row["days"] and due_at(row, day).timestamp() > now:
                nxt = due_at(row, day).isoformat()
                break
        out.append({**row, "next": nxt})
    return {"ok": True, "on": _switched_on(), "rows": out,
            "sunset": sunset(today).strftime("%H:%M")}


def _skip_today_if_past(data: dict, row: dict, now: float) -> None:
    """A row added (or switched back on) after today's minute waits for its
    next day. Without this, "18:00" added at 18:05 lit the room at once."""
    today = datetime.fromtimestamp(now).astimezone().date()
    if due_at(row, today).timestamp() <= now:
        # Today's stamp, not setdefault: a row that fired yesterday kept
        # yesterday's stamp and fired at once when switched back on.
        data["fired"][row["id"]] = today.isoformat()


def change(body: dict, now: float | None = None) -> dict:
    """POST /routines: {action: "add", row}, {action: "delete", id} or
    {action: "set", id, on}."""
    now = now or time.time()
    body = body if isinstance(body, dict) else {}
    action = body.get("action")
    with _lock:
        data = _load()
        rows = data["rows"]
        if action == "add":
            if len(rows) >= MAX_ROWS:
                raise ValueError("That is the most timed lights there can be.")
            row = clean({k: v for k, v in (body.get("row") or {}).items() if k != "id"})
            rows.append(row)
            _skip_today_if_past(data, row, now)
        elif action == "delete":
            data["rows"] = [r for r in rows if r["id"] != body.get("id")]
            for end in ("", ":ran", ":end"):
                data["fired"].pop(str(body.get("id")) + end, None)
        elif action == "set":
            row = next((r for r in rows if r["id"] == body.get("id")), None)
            if row is None:
                raise ValueError("No such timed light.")
            row["on"] = bool(body.get("on"))
            if row["on"]:
                _skip_today_if_past(data, row, now)
        else:
            raise ValueError("Send add, delete or set.")
        _save(data)
    return status(now)


def start(doers: dict) -> threading.Thread | None:
    """Look every TICK_S on its own thread. A dev run never does."""
    global _started
    _doers.clear()
    _doers.update(doers)
    if devmode.ACTIVE or _started:
        return None
    _started = True

    def loop() -> None:
        while True:
            try:
                for did in tick():
                    print(f"routines: {did}")
            except Exception as e:
                print(f"routines: the tick failed: {type(e).__name__}: {e}")
            time.sleep(TICK_S)
    t = threading.Thread(target=loop, daemon=True, name="routines")
    t.start()
    return t
