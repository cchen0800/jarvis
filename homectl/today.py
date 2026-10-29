"""The shape of Chris's day, in a few plain lines.

Every turn already carries the room: the lights, the screen, the clock, who
is talking. Nothing carried the person. Asked "what am I doing today" Jarvis
had the weekday and nothing else, and the deep brain was told to go and read
INDEX.md, which is slow and skips the files that change every day.

This module reads the sources that do change daily and writes them as
sentences a model can simply say: last night's sleep and today's training
row (Basis, ~/health), the weather (cached), who owes him and what is unpaid
(FinHub), the open home tasks, and the calendar facts that need no calendar
(payday, rent day, the weekend). Each source is guarded on its own and is
silent when it has nothing, so a missing app shortens the block instead of
breaking the turn.

Three places speak from it, and only from it, so they cannot disagree: the
live persona context (TODAY), the router's per-question context, and the
morning brief. The deck gets two cards from the same facts.

Cached for a few minutes. Nothing in here changes faster than that, and the
router attaches it to every question.
"""
from __future__ import annotations

import calendar
import time
import threading
from datetime import date, datetime

from . import config

CACHE_S = float(config.ENV.get("TODAY_CACHE_S", "300"))
_CACHE: dict = {"at": 0.0, "facts": None}
_REFRESH_LOCK = threading.Lock()


def cached_block(now: float | None = None) -> str:
    """Open voice with cached context while source I/O runs in the background."""
    t = now or time.time()
    snapshot = _CACHE.copy()
    f, at = snapshot.get("facts"), snapshot.get("at", 0)
    if (f is None or t - at >= CACHE_S) and _REFRESH_LOCK.acquire(blocking=False):
        def refresh():
            try:
                facts()
            finally:
                _REFRESH_LOCK.release()
        threading.Thread(target=refresh, daemon=True, name="voice-context").start()
    # Never call yesterday's facts today, or carry an old outage snapshot
    # indefinitely. Tools can still fetch current details when asked.
    if not f or t - at > 1800 or f.get("day") != _stamp(t).strftime("%Y-%m-%d"):
        return ""
    block = _block(f)
    return (f"Snapshot collected at {_stamp(at).strftime('%H:%M')} local; "
            "check current facts with tools when needed.\n" + block) if block else ""


def _stamp(now: float | None) -> datetime:
    return datetime.fromtimestamp(now or time.time())


# --------------------------------------------------------------- sources

def _health() -> dict:
    from . import health
    if not health.available() and not health.plan().get("found"):
        return {}
    return health.today()


def _weather() -> str:
    from . import weather
    data = weather.forecast()
    if not data.get("days"):
        return ""
    return weather.spoken(data)


def _money() -> dict:
    from . import finhub
    return finhub.summary()


def _tasks() -> list[str]:
    from . import dashboard
    return [str(t.get("text") or "") for t in dashboard.tasks() if t.get("text")]


def _calendar(stamp: datetime) -> list[str]:
    """The dates that matter without a calendar. His meetings are in
    agenda.py and stay out of this block on purpose: suggest.py reads these
    facts for the TV's "For you", a guest can see a TV, and a meeting title
    can name a client. These are the facts a roommate
    would know: pay lands on the 15th and the last day of the month, the
    Bilt rent day is the 1st and planned purchases wait for it, and Megan is
    usually over at the weekend, when the TV is hers."""
    out = []
    last = calendar.monthrange(stamp.year, stamp.month)[1]
    if stamp.day in (15, last):
        out.append("Payday: Sherwood pays on the 15th and the last day of the month.")
    if stamp.day == 1:
        out.append("Rent day on Bilt: the planned purchases he batched for the "
                   "1st are due to go through today.")
    elif stamp.day >= last - 2:
        out.append(f"The 1st is in {last - stamp.day + 1} days; purchases he "
                   "is holding for rent day go then.")
    if stamp.weekday() >= 4:
        out.append("It is the weekend: Megan is usually over. When she is, "
                   "the TV is hers and you stay off the screen.")
    return out


# ----------------------------------------------------------------- facts

def facts(now: float | None = None, force: bool = False) -> dict:
    """Everything, each source guarded, cached for CACHE_S."""
    t = now or time.time()
    if (not force and _CACHE["facts"] is not None
            and t - _CACHE["at"] < CACHE_S):
        return _CACHE["facts"]
    stamp = _stamp(t)
    out: dict = {"day": stamp.strftime("%Y-%m-%d"),
                 "weekday": stamp.strftime("%A"), "at": t}
    for key, fn in (("health", _health), ("weather", _weather),
                    ("money", _money), ("tasks", _tasks)):
        try:
            out[key] = fn()
        except Exception as e:
            out[key] = None
            out.setdefault("errors", {})[key] = str(e)[:120]
    out["calendar"] = _calendar(stamp)
    out["lines"] = lines(out)
    _CACHE.update(at=t, facts=out)
    return out


def lines(f: dict) -> list[str]:
    out: list[str] = []
    h = f.get("health") or {}
    out.extend(h.get("lines") or [])
    if f.get("weather"):
        out.append(f"Weather: {f['weather']}")
    m = f.get("money") or {}
    if m:
        bits = []
        owed = float(m.get("owed_to_chris") or 0)
        if owed:
            bits.append(f"he is owed ${owed:,.0f}")
        unpaid = m.get("unpaid_bills") or []
        if unpaid:
            names = ", ".join(str(b.get("name")) for b in unpaid[:3])
            more = f" and {len(unpaid) - 3} more" if len(unpaid) > 3 else ""
            bits.append(f"{len(unpaid)} bills unpaid this month "
                        f"({names}{more}, ${float(m.get('unpaid_total') or 0):,.0f})")
        chris_owes = float(m.get("chris_owes") or 0)
        if chris_owes:
            bits.append(f"he owes ${chris_owes:,.0f}")
        if bits:
            out.append("Money: " + "; ".join(bits) + ".")
    tasks = f.get("tasks") or []
    if tasks:
        out.append("Open on the home list: " + "; ".join(tasks[:4]) + ".")
    out.extend(f.get("calendar") or [])
    return out


def block(now: float | None = None) -> str:
    """The TODAY block for a system prompt. Empty string when there is
    nothing to say, so the caller can skip it without a check."""
    return _block(facts(now))


def _block(f: dict) -> str:
    if not f["lines"]:
        return ""
    head = (f"TODAY ({f['weekday']} {f['day']}), what you know about Chris's "
            "day. Say these when they answer him; never recite the list.")
    return head + "\n" + "\n".join(f["lines"])


def inline(now: float | None = None) -> str:
    """The same facts in one line, for the router's parenthesis."""
    f = facts(now)
    return " ".join(f["lines"])


# ----------------------------------------------------------------- cards

def cards(now: float | None = None) -> list[dict]:
    """Two deck cards, both fit for a screen a guest can see: the day's
    training row, and last night's sleep. Drinks and the knee stay spoken."""
    f = facts(now)
    out: list[dict] = []
    h = f.get("health") or {}
    p = h.get("plan") or {}
    if p.get("found"):
        card = {"eyebrow": f"today, {f['weekday'].lower()}",
                "headline": str(p["what"])[:80]}
        if p.get("extra"):
            card["body"] = str(p["extra"])[:180]
        out.append(card)
    s = h.get("sleep") or {}
    if s.get("logged") and s.get("hours") is not None:
        card = {"eyebrow": "sleep", "headline": f"{s['hours']} hours"}
        if s.get("week_avg"):
            card["body"] = f"week averages {s['week_avg']}"
        out.append(card)
    return out
