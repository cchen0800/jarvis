"""Jarvis's hands on Basis, the health coach that shares the Mini with him.

Basis owns Chris's body data: sleep, drinks, knee scores, lifts, the A/B/C
rotation. It lives in `~/apps/basis`, keeps everything in one SQLite file in
WAL mode, and serves a small HTTP API on 127.0.0.1:8791. The weekly training
plan is different: it is a markdown table Chris and his coach write by hand
in `~/health/training/week-<monday>.md`, synced to the Mini by Syncthing.

Reads come straight from the database, opened read-only, so the numbers
Jarvis speaks are the numbers the card on Chris's phone shows. Writes go
through Basis's own endpoints so its bookkeeping and its safety checks (an
impossible weight, a knee score of 14) run. This module never INSERTs.

Every read is guarded on its own. A missing database, a missing plan file or
a week with no row for today shortens the answer; it never breaks it. The dev
profile points both the database and the plan folder at a sandbox under
`var/`, because the laptop has Chris's real files and a test must never read
or write them.
"""
from __future__ import annotations

import glob
import json
import re
import sqlite3
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config, devmode

DRINKS_PER_WEEK = 5          # Basis's cap; "the single highest-leverage fact"
ROTATION = ("A", "B", "C")
TIMEOUT_S = 8


def _db() -> Path:
    if config.ENV.get("BASIS_DB"):
        return Path(config.ENV["BASIS_DB"]).expanduser()
    if devmode.ACTIVE:
        return config.APP_DIR / "var" / "dev-context" / "basis.db"
    return Path.home() / "apps" / "basis" / "data" / "basis.db"


def _plan_dir() -> Path:
    if config.ENV.get("HEALTH_DIR"):
        return Path(config.ENV["HEALTH_DIR"]).expanduser() / "training"
    if devmode.ACTIVE:
        return config.APP_DIR / "var" / "dev-context" / "health" / "training"
    return Path.home() / "health" / "training"


def _base() -> str:
    return config.ENV.get("BASIS_URL", "http://127.0.0.1:8791").rstrip("/")


def available() -> bool:
    return _db().exists()


def _ro() -> sqlite3.Connection:
    path = _db()
    if not path.exists():
        raise FileNotFoundError(f"no Basis database at {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _today(day: str | None) -> str:
    return day or date.today().isoformat()


# ------------------------------------------------------------------ reads

def sleep(day: str | None = None) -> dict:
    """Last night, and the week behind it. `day` is the morning he woke up."""
    day = _today(day)
    conn = _ro()
    try:
        row = conn.execute("SELECT hours, score FROM sleep WHERE day = ?",
                           (day,)).fetchone()
        week = conn.execute(
            "SELECT AVG(hours) AS avg, COUNT(*) AS n FROM sleep "
            "WHERE day < ? AND day >= ?",
            (day, (date.fromisoformat(day) - timedelta(days=7)).isoformat()),
        ).fetchone()
    finally:
        conn.close()
    out: dict = {"day": day, "hours": None, "logged": False}
    if row:
        out.update(hours=round(float(row["hours"]), 1), logged=True,
                   score=row["score"])
    if week and week["n"]:
        out["week_avg"] = round(float(week["avg"]), 1)
        out["week_nights"] = int(week["n"])
    return out


def drinks(day: str | None = None) -> dict:
    """Drinks this week, Monday to Sunday, against the cap."""
    day = _today(day)
    today = date.fromisoformat(day)
    monday = today - timedelta(days=today.weekday())
    conn = _ro()
    try:
        row = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM drinks "
            "WHERE day >= ? AND day <= ?", (monday.isoformat(), day)).fetchone()
        today_row = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM drinks WHERE day = ?",
            (day,)).fetchone()
    finally:
        conn.close()
    used = int(row["n"])
    return {"used": used, "cap": DRINKS_PER_WEEK,
            "left": max(0, DRINKS_PER_WEEK - used), "today": int(today_row["n"]),
            "week_of": monday.isoformat()}


def knee(day: str | None = None) -> dict:
    """The latest knee entry, and whether the morning-after score is owed."""
    day = _today(day)
    conn = _ro()
    try:
        row = conn.execute(
            "SELECT day, during, next_am, note FROM knee "
            "ORDER BY day DESC LIMIT 1").fetchone()
    finally:
        conn.close()
    if not row:
        return {"logged": False}
    out = {"logged": True, "day": row["day"], "during": row["during"],
           "next_am": row["next_am"], "note": row["note"] or ""}
    # The next-morning number is the one that decides the next dose. It is
    # owed from the morning after a session until it is written down.
    out["pending"] = row["next_am"] is None and row["day"] < day
    return out


def workout(day: str | None = None) -> dict:
    """Which lift day is up, from the rotation, and whether today is done."""
    day = _today(day)
    conn = _ro()
    try:
        today_row = conn.execute(
            "SELECT workout, finished_at FROM sessions WHERE day = ? "
            "AND workout IN ('A','B','C') ORDER BY id DESC LIMIT 1",
            (day,)).fetchone()
        last = conn.execute(
            "SELECT day, workout FROM sessions WHERE day < ? "
            "AND workout IN ('A','B','C') ORDER BY day DESC, id DESC LIMIT 1",
            (day,)).fetchone()
    finally:
        conn.close()
    out: dict = {"day": day}
    if today_row:
        out.update(letter=today_row["workout"], today=True,
                   finished=bool(today_row["finished_at"]))
        return out
    if last:
        nxt = ROTATION[(ROTATION.index(last["workout"]) + 1) % 3]
        out.update(letter=nxt, today=False, last_day=last["day"],
                   last_letter=last["workout"])
    else:
        out.update(letter="A", today=False)
    return out


def weight(day: str | None = None) -> dict:
    """Latest weigh-in and the two-week drift, so a number has a direction."""
    day = _today(day)
    conn = _ro()
    try:
        latest = conn.execute(
            "SELECT day, weight_lb FROM weights WHERE day <= ? "
            "ORDER BY measured_at DESC LIMIT 1", (day,)).fetchone()
        since = (date.fromisoformat(day) - timedelta(days=14)).isoformat()
        older = conn.execute(
            "SELECT AVG(weight_lb) AS avg FROM weights "
            "WHERE day < ? AND day >= ?", (since, (date.fromisoformat(since)
                                                   - timedelta(days=7)).isoformat()),
        ).fetchone()
    finally:
        conn.close()
    if not latest:
        return {"logged": False}
    out = {"logged": True, "day": latest["day"],
           "lb": round(float(latest["weight_lb"]), 1)}
    if older and older["avg"]:
        out["change_2w"] = round(out["lb"] - float(older["avg"]), 1)
    return out


# ------------------------------------------------------------- the plan

_ROW = re.compile(r"^\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.*?)\s*\|\s*$")


def _clean(cell: str) -> str:
    return re.sub(r"\*\*|`", "", cell).strip()


def plan(day: str | None = None) -> dict:
    """Today's row from the newest weekly plan, or why there is none.

    The table's first cell reads like "Wed Sep 2" (day, month, date). The
    match is on that cell, not on the row's position, so a plan that starts
    on a Tuesday or skips a day still lands on the right line.
    """
    day = _today(day)
    files = sorted(glob.glob(str(_plan_dir() / "week-*.md")))
    if not files:
        return {"found": False, "why": "no weekly plan file"}
    path = files[-1]
    when = date.fromisoformat(day)
    wanted = {when.strftime("%a %b %-d").lower(),
              when.strftime("%A %b %-d").lower(),
              when.strftime("%a %B %-d").lower(),
              when.strftime("%A %B %-d").lower()}
    try:
        lines = Path(path).read_text().splitlines()
    except Exception as e:
        return {"found": False, "why": f"plan unreadable: {e}", "file": path}
    for line in lines:
        m = _ROW.match(line)
        if not m:
            continue
        first = _clean(m.group(1)).lower()
        if first in wanted or any(first.startswith(w) for w in wanted):
            return {"found": True, "file": Path(path).name,
                    "day": _clean(m.group(1)), "what": _clean(m.group(2)),
                    "extra": _clean(m.group(3))}
    return {"found": False, "why": "the plan has no row for today",
            "file": Path(path).name}


# ---------------------------------------------------------------- today

def today(day: str | None = None) -> dict:
    """Everything above, each source guarded, plus one spoken line each."""
    day = _today(day)
    out: dict = {"day": day, "weekday": date.fromisoformat(day).strftime("%A")}
    for name, fn in (("sleep", sleep), ("drinks", drinks), ("knee", knee),
                     ("workout", workout), ("weight", weight)):
        try:
            out[name] = fn(day)
        except Exception as e:
            out[name] = {"error": str(e)[:120]}
    try:
        out["plan"] = plan(day)
    except Exception as e:
        out["plan"] = {"found": False, "why": str(e)[:120]}
    out["lines"] = lines(out)
    return out


def lines(data: dict) -> list[str]:
    """The day's health facts as short spoken sentences, nothing sensitive
    left implicit and nothing invented for a source that did not answer."""
    out: list[str] = []
    p = data.get("plan") or {}
    if p.get("found"):
        line = f"Training plan for today: {p['what']}."
        if p.get("extra"):
            line += f" {p['extra']}"
        out.append(line)
    s = data.get("sleep") or {}
    if s.get("logged"):
        line = f"He slept {s['hours']} hours last night"
        if s.get("week_avg"):
            line += f" (his week averages {s['week_avg']})"
        out.append(line + ".")
    elif "error" not in s and s:
        out.append("Last night's sleep is not logged yet.")
    d = data.get("drinks") or {}
    if d and "error" not in d:
        out.append(f"Drinks this week: {d['used']} of {d['cap']}, "
                   f"{d['left']} left.")
    k = data.get("knee") or {}
    if k.get("pending"):
        out.append(f"The knee score for the morning after {k['day']} is still "
                   "owed; ask for a number out of ten if he brings it up.")
    elif k.get("logged") and k.get("next_am") is not None:
        out.append(f"Last knee score: {k['during']} during, {k['next_am']} the "
                   f"next morning ({k['day']}).")
    w = data.get("workout") or {}
    if w.get("today"):
        out.append(f"He {'finished' if w.get('finished') else 'started'} "
                   f"Day {w['letter']} at the gym today.")
    return out


# --------------------------------------------------------------- writes

def _post(path: str, form: dict) -> dict:
    data = urllib.parse.urlencode({k: v for k, v in form.items()
                                   if v is not None and v != ""}).encode()
    req = urllib.request.Request(_base() + path, data=data, method="POST",
                                 headers={"Content-Type":
                                          "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error") or body
        except Exception:
            detail = body
        raise RuntimeError(f"Basis refused ({e.code}): {detail[:200]}")
    try:
        return json.loads(body) if body else {}
    except Exception:
        return {"raw": body[:200]}


def log_sleep(hours: float, day: str | None = None) -> dict:
    """Last night's hours. Basis discards implausible values itself."""
    hours = float(hours)
    if not 0 < hours < 20:
        raise ValueError(f"{hours} hours of sleep is not a night")
    _post("/api/sleep", {"hours": hours, "day": day})
    return {"ok": True, "logged": {"hours": hours, "day": _today(day)},
            "now": sleep(day)}


def log_drinks(count: int = 1) -> dict:
    count = int(count)
    if not 0 < count <= 20:
        raise ValueError(f"{count} drinks is not a log entry")
    _post("/api/drinks", {"count": count})
    return {"ok": True, "logged": {"drinks": count}, "now": drinks()}


def log_knee(during: int | None = None, next_am: int | None = None,
             note: str = "") -> dict:
    if during is None and next_am is None:
        raise ValueError("a knee entry needs a number out of ten")
    for v in (during, next_am):
        if v is not None and not 0 <= int(v) <= 10:
            raise ValueError(f"{v} is not a score out of ten")
    _post("/api/knee", {"during": during, "next_am": next_am, "note": note})
    return {"ok": True, "logged": {"during": during, "next_am": next_am,
                                   "note": note}, "now": knee()}


def log_set(exercise: str, weight_lb: float | None = None,
            reps: int | None = None, rir: int | None = None,
            letter: str | None = None) -> dict:
    if not str(exercise).strip():
        raise ValueError("a set needs an exercise")
    sheet = _post("/api/sets", {"exercise": exercise, "weight_lb": weight_lb,
                                "reps": reps, "rir": rir, "letter": letter})
    return {"ok": True, "logged": {"exercise": exercise, "weight_lb": weight_lb,
                                   "reps": reps, "rir": rir},
            "session": {k: sheet.get(k) for k in ("letter", "name")
                        if isinstance(sheet, dict) and k in sheet}}


def finish_session(note: str = "") -> dict:
    _post("/api/session/finish", {"note": note})
    return {"ok": True, "now": workout()}


# ------------------------------------------------------------ one door

WRITES = ("log_sleep", "log_drinks", "log_knee", "log_set", "finish_session")
READS = ("today", "plan", "workout")


def run(a: dict) -> dict:
    """The health tool, whichever door it came through.

    live.Tools, the HTTP route and the MCP tool all end here, so the three
    copies cannot drift on what "log a drink" does. A drink is not money, so
    there is no confirm step: he says it, it lands, and the fresh read in the
    answer is what he hears back. The number checks are in the log_* functions,
    in code, so a misheard "fourteen" on the knee never reaches Basis.
    """
    action = str(a.get("action") or "today")
    try:
        if action == "today":
            return today()
        if action == "plan":
            return plan()
        if action == "workout":
            return workout()
        if action == "log_sleep":
            return log_sleep(float(a.get("hours") or 0))
        if action == "log_drinks":
            return log_drinks(int(a.get("count") or 1))
        if action == "log_knee":
            return log_knee(during=a.get("during"), next_am=a.get("next_am"),
                            note=str(a.get("note") or ""))
        if action == "log_set":
            return log_set(str(a.get("exercise") or ""),
                           weight_lb=a.get("weight_lb"), reps=a.get("reps"),
                           rir=a.get("rir"), letter=a.get("letter"))
        if action == "finish_session":
            return finish_session(str(a.get("note") or ""))
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        # Said back, not hidden: "Basis refused" beats a silent nothing, and
        # a missing database is a fact about the room, not a crash.
        return {"error": str(e)[:200]}
    return {"error": f"no such action {action!r}",
            "actions": list(READS + WRITES)}
