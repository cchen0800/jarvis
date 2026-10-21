"""What Jarvis would tell Chris unasked, as a few lines on the TV.

Chris, 2026-10-12: "There should also be smart AI suggestions, you know, what
a proactive agent would be able to send to me on my TV." The screensaver has
a panel for them now (tvos/standby.js, "For you"), and this module fills it.

Three kinds of line go on it, in this order:

1. What the agent sent on purpose: a notice at rung 1 ("the screen") in
   homectl/initiative.py, and a reminder that is due soon. These always
   show. They never wait for a model.
2. What a model makes of his day: the forecast, the training plan, last
   night's sleep, the open tasks, what he saved to watch. The brain on the
   Mini writes these (the same one that writes the morning brief).
3. The same facts read by plain rules, with no model. This is the floor: a
   brain that is down, slow or wrong leaves these on the screen, so the
   panel is never empty for that reason.

The rules that are not left to the model are in code (`_clean`): at most
three lines, short ones, no amounts of money, no dashes. Drinks and the knee
score never reach the model at all. A TV is a screen a guest can see
(homectl/today.py, `cards`, keeps the same line).

Nothing here blocks the TV page. `current()` hands back what is kept and
starts the next read in the background. The model is asked only while the
screensaver is up, only when the facts or the part of the day changed
(`signature`), and never more often than MIN_GAP_S: each ask starts a
`claude` process on a Mini that is short of memory.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
import time
import urllib.request
from datetime import datetime

from . import config, devmode, style

MAX = 3                  # lines on the panel
CHECK_S = 300.0          # the facts are read again this often
MIN_GAP_S = 1200.0       # the model is asked at most this often
ASK_TIMEOUT_S = 280.0     # the brain gives a background job up to 270 s
TITLE_MAX, BODY_MAX = 56, 110
SOON_S = 24 * 3600.0     # a reminder due inside this goes on the panel

CACHE = config.APP_DIR / "var" / ("suggestions.dev.json" if devmode.ACTIVE else "suggestions.json")

_LOCK = threading.Lock()
_WORK = threading.Lock()
_STATE: dict | None = None
_EMPTY = {"floor": [], "floor_sig": "", "model": [], "model_sig": "",
          "model_at": 0.0, "asked_at": 0.0, "checked": 0.0}


# ------------------------------------------------------------------ facts

def _part(hour: int) -> str:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def _guard(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"suggest: {getattr(fn, '__name__', 'a source')} failed "
              f"({type(e).__name__}: {e})", file=sys.stderr)
        return default


def _forecast() -> dict:
    from . import weather
    got = weather.forecast(5)
    if not got.get("days"):
        return {}
    return {"now": got.get("now") or {}, "days": got["days"][:5]}


def _day() -> dict:
    """The parts of today.facts() fit for a screen: the plan, the sleep,
    the gym, the tasks, the names of the unpaid bills, pay and rent days."""
    from . import today
    f = today.facts()
    h = f.get("health") or {}
    plan, sleep, gym = h.get("plan") or {}, h.get("sleep") or {}, h.get("workout") or {}
    out: dict = {}
    if plan.get("found"):
        out["plan"] = {"what": str(plan.get("what") or "")[:120],
                       "extra": str(plan.get("extra") or "")[:160]}
    if sleep.get("logged") and sleep.get("hours") is not None:
        out["sleep"] = {"hours": sleep["hours"], "week_avg": sleep.get("week_avg")}
    if gym.get("today"):
        out["gym"] = "finished" if gym.get("finished") else "started"
    out["tasks"] = [str(t)[:120] for t in (f.get("tasks") or [])][:4]
    bills = (f.get("money") or {}).get("unpaid_bills") or []
    out["bills"] = [str(b.get("name"))[:40] for b in bills if b.get("name")][:4]
    # The weekend line in today.py is an instruction to the voice, not a fact.
    out["dates"] = [c for c in (f.get("calendar") or [])
                    if c.startswith(("Payday", "Rent day", "The 1st"))]
    return out


def _watching() -> dict:
    from . import tvqueue
    out: dict = {"queue": [tvqueue.label(i)[:90] for i in tvqueue.items()][:4]}
    row = tvqueue.resumable()
    if row:
        # tvqueue keeps the place as position_s; "at" was never written, so
        # the line always said "You did not finish it." with no place.
        out["resume"] = {"title": tvqueue.label(row)[:90],
                         "at": row.get("position_s", row.get("at"))}
    return out


def _reminders(now: float) -> list[dict]:
    from . import watches
    out = []
    for r in watches.rows():
        due = r.get("due")
        if r.get("state") != "active" or not due or not r.get("text"):
            continue
        if now - 3600 <= float(due) <= now + SOON_S and not private(r["text"]):
            out.append({"text": str(r["text"])[:160], "due": float(due)})
    return sorted(out, key=lambda r: r["due"])[:2]


def _notices() -> list[str]:
    # Dropped here, not only in _clean: a notice also goes into the model's
    # prompt, and drinks and the knee never reach the model.
    from . import initiative
    return [str(r["text"])[:240] for r in initiative.noticing()
            if not r.get("kind") and not private(r.get("text"))][:2]   # a drawing is logged there too


def facts(now: float | None = None) -> dict:
    """Everything the panel may speak from. Each source fails on its own."""
    t = now or time.time()
    stamp = datetime.fromtimestamp(t)
    out = {"day": stamp.strftime("%Y-%m-%d"), "weekday": stamp.strftime("%A"),
           "time": stamp.strftime("%-I:%M %p"), "part": _part(stamp.hour),
           "weather": _guard(_forecast, {}),
           "reminders": _guard(lambda: _reminders(t), []),
           "notices": _guard(_notices, [])}
    out.update(_guard(_day, {}))
    out.update(_guard(_watching, {}))
    return out


def signature(f: dict) -> str:
    """Changes when the model should be asked again. The clock and a
    degree of temperature do not count; the part of the day does."""
    w = f.get("weather") or {}
    days = [(d.get("sky"), round(float(d.get("high") or 0) / 5), int(d.get("rain") or 0) // 20)
            for d in w.get("days") or []]
    key = [f.get("day"), f.get("part"), days, f.get("plan"), f.get("gym"),
           (f.get("sleep") or {}).get("hours"), f.get("tasks"), f.get("bills"),
           f.get("dates"), f.get("queue"), (f.get("resume") or {}).get("title"),
           [r["text"] for r in f.get("reminders") or []], f.get("notices")]
    return hashlib.sha256(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ rules

def _weekday(day: str) -> str:
    try:
        return datetime.strptime(day, "%Y-%m-%d").strftime("%A")
    except (TypeError, ValueError):
        return "later"


def _clock(at) -> str:
    try:
        s = int(float(at))
    except (TypeError, ValueError):
        return ""
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _split(text: str) -> tuple[str, str]:
    """A notice as a title and the rest: its first sentence, then the others."""
    text = " ".join(str(text).split())
    m = re.match(r"(.{12,%d}?[.!?])\s+(.+)" % TITLE_MAX, text)
    if m:
        return m.group(1).rstrip("."), m.group(2)
    return text, ""


def _weather_rows(f: dict) -> list[dict]:
    w = f.get("weather") or {}
    days, now = w.get("days") or [], w.get("now") or {}
    if not days:
        return []
    out = []
    today, rest = days[0], days[1:]
    rain = int(today.get("rain") or 0)
    wet = next((d for d in rest if int(d.get("rain") or 0) >= 50), None)
    if rain >= 40:
        out.append({"title": "Rain today", "kind": "weather",
                    "body": f"{rain}% chance, high of {today.get('high')}°."})
    elif wet:
        when = "tomorrow" if wet is rest[0] else "on " + _weekday(wet.get("date"))
        dry = "Today is dry." if wet is rest[0] else f"Dry until {_weekday(wet.get('date'))}."
        out.append({"title": f"Rain {when}", "kind": "weather",
                    "body": f"{int(wet['rain'])}% chance. {dry}"})
    if rest and today.get("high") is not None and rest[0].get("high") is not None:
        gap = int(rest[0]["high"]) - int(today["high"])
        if abs(gap) >= 8:
            out.append({"title": f"Tomorrow is {abs(gap)}° {'warmer' if gap > 0 else 'cooler'}",
                        "kind": "weather",
                        "body": f"High of {rest[0]['high']}°, after {today['high']}° today."})
    hot = next((d for d in rest if int(d.get("high") or 0) >= 88), None)
    if hot and int(today.get("high") or 0) < 84:
        when = "tomorrow" if hot is rest[0] else "on " + _weekday(hot.get("date"))
        out.append({"title": f"{hot['high']}° {when}", "kind": "weather",
                    "body": f"Today tops out at {today.get('high')}°."})
    if not out and now.get("temp") is not None:
        out.append({"title": f"{str(now.get('sky') or 'Clear').capitalize()}, {now['temp']}°",
                    "kind": "weather", "plain": True,
                    "body": f"High of {today.get('high')}°, low of {today.get('low')}°."})
    return out


def rules(f: dict) -> list[dict]:
    """The floor: the same facts as lines, with no model. What the agent
    sent on purpose comes first and is `pinned`: it shows whatever the
    model writes."""
    out: list[dict] = []
    for text in f.get("notices") or []:
        title, body = _split(text)
        out.append({"title": title, "body": body, "kind": "notice", "pinned": True})
    for r in f.get("reminders") or []:
        due = datetime.fromtimestamp(r["due"])
        day = "" if due.strftime("%Y-%m-%d") == f.get("day") else due.strftime("%A ")
        out.append({"title": r["text"], "body": f"Due {day}{due.strftime('%-I:%M %p')}.",
                    "kind": "reminder", "pinned": True})
    weather = _weather_rows(f)
    out.extend(r for r in weather if not r.get("plain"))
    plan = f.get("plan")
    if plan and f.get("gym") != "finished" and f.get("part") != "night":
        out.append({"title": plan["what"], "body": plan.get("extra") or "Today's training.",
                    "kind": "health"})
    sleep = f.get("sleep")
    if sleep and float(sleep["hours"]) < 6.5 and f.get("part") in ("evening", "night"):
        avg = f" Your week averages {sleep['week_avg']}." if sleep.get("week_avg") else ""
        out.append({"title": f"{sleep['hours']} hours of sleep last night",
                    "body": ("An early night helps." + avg).strip(), "kind": "health"})
    resume = f.get("resume")
    if resume and f.get("part") in ("evening", "night"):
        at = _clock(resume.get("at"))
        out.append({"title": resume["title"], "kind": "watch",
                    "body": f"You stopped at {at}." if at else "You did not finish it."})
    queue = f.get("queue") or []
    if queue and not resume:
        more = f" {len(queue) - 1} more saved." if len(queue) > 1 else ""
        out.append({"title": queue[0], "body": ("Saved to watch." + more), "kind": "watch"})
    tasks = f.get("tasks") or []
    if tasks:
        more = f"{len(tasks) - 1} more on the list." if len(tasks) > 1 else "On your list."
        out.append({"title": tasks[0], "body": more, "kind": "task"})
    bills = f.get("bills") or []
    if bills:
        out.append({"title": f"{len(bills)} unpaid bill{'s' if len(bills) > 1 else ''}",
                    "body": ", ".join(bills) + ".", "kind": "money"})
    for line in f.get("dates") or []:
        soon = re.match(r"The 1st is in (\d+) days", line)
        if line.startswith("Payday"):
            out.append({"title": "Payday", "body": "Sherwood pays today.", "kind": "date"})
        elif line.startswith("Rent day"):
            out.append({"title": "Rent day", "kind": "date",
                        "body": "The purchases you held for the 1st go through today."})
        elif soon:
            out.append({"title": f"Rent day in {soon.group(1)} days", "kind": "date",
                        "body": "The purchases you are holding go through then."})
    # With little else to say, the plain weather line fills the panel.
    out.extend(r for r in weather if r.get("plain"))
    return _clean(out, limit=8)


# ------------------------------------------------------------------ the model

def _prompt(f: dict, floor: list[dict]) -> str:
    seen = {k: v for k, v in f.items() if v not in (None, "", [], {})}
    drafts = [{"title": r["title"], "body": r.get("body", "")} for r in floor if not r.get("pinned")]
    return (
        "Write the suggestions panel on Chris's bedroom TV. It shows while the "
        "screensaver is up, and he reads it at a glance from across the room.\n\n"
        f"It is {f.get('weekday')} {f.get('time')}. These are the facts you may use, and the "
        "only ones. Do not open a file or a tool, and do not invent a fact that is not here:\n"
        f"{json.dumps(seen, indent=1, default=str)}\n"
        "What they mean: `rain` is the chance of rain that day in percent. "
        "`plan` is today's row of his training plan and `gym` says he went. "
        "`sleep.hours` is last night and `sleep.week_avg` is his average this "
        "week, not a target. `tasks` is his open list, `bills` are unpaid, "
        "`queue` is what he saved to watch and `resume` is what he stopped in "
        "the middle of. `notices` and `reminders` are already on the panel: "
        "do not repeat them.\n\n"
        "A plain program wrote these drafts from the same facts. Do better than "
        "them: join facts that belong together (rain on Thursday and the skate "
        "session planned for it), pick what matters at this hour, and say what "
        "to do about it:\n"
        f"{json.dumps(drafts, indent=1)}\n\n"
        f"Answer with a JSON array of at most {MAX} objects and nothing else. Each "
        'object is {"title": "...", "body": "..."}.\n'
        "- title: 3 to 7 words, the point itself. No full stop.\n"
        "- body: one sentence of at most 14 words that adds the reason or the next step.\n"
        "- Plain words, your own dry voice, no hype. No questions and no offers: "
        "a TV cannot answer him.\n"
        "- Never an amount of money, never drinks, never a pain score. A guest "
        "can see this screen.\n"
        "- No dashes. Fewer lines is fine when little matters; an empty array is "
        "fine when nothing does."
    )


def _ask(prompt: str) -> str:
    """The brain on the Mini, on a session of its own (brain.py,
    `ask_background`). The `personal` profile is the one with no room in
    it: it cannot switch a light, speak or touch the TV, whatever it reads.
    A dev run asks nobody."""
    if devmode.ACTIVE:
        return ""
    req = urllib.request.Request(
        "http://127.0.0.1:18134/ask",
        data=json.dumps({"text": prompt, "background": True, "profile": "personal"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=ASK_TIMEOUT_S) as r:
        return str(json.load(r).get("answer") or "").strip()


def _parse(text: str) -> list[dict]:
    """The model's answer as rows. A model wraps JSON in words and fences
    often enough that the array is cut out of whatever came back."""
    return _rows(text) or []


def _rows(text: str) -> list | None:
    """The rows, or None when no array came back at all. Prose and a broken
    array are not "nothing matters": read as [], they emptied the panel
    until the facts changed, which could be the whole night."""
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        rows = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return rows if isinstance(rows, list) else None


def _short(text, limit: int) -> str:
    text = style.plain(" ".join(str(text or "").split()))
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…"


# A TV is a screen a guest can see: no amount of money, no drinks and no
# knee score. A line that looks like one is dropped whole, and the test runs
# on the full text, before it is cut short (a cut once turned "1,200
# dollars" into "1,200…", which passed). Wrong both ways is not equal: a
# lost line costs nothing, a leaked one is the bug (2026-10-21 audit).
_NUM = r"(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand|million)"
_MONEY = re.compile(
    r"[$€£¥₹₩₽¢₿]"                                         # any currency sign
    rf"|\b{_NUM}\s?(?:k|m|bn)?\s?(?:dollars?|bucks|grand|usd|eur|euros?|gbp|quid)\b"
    r"|\b(?:usd|eur|gbp)\s?\d"
    r"|\b\d[\d,.]*\s?k\b(?!\s*(?:run|race|walk|jog|steps))"  # 1.2k, not a 5k run
    r"|\bowe[sd]?\b[^.]*\d|\d[^.]*\bowe[sd]?\b"            # owes you 340
    r"|\bnet worth\b[^.]*\d|\d[^.]*\bnet worth\b"
    # A market's move in points or percent is not his money, and a Kalshi
    # notice is meant to show (tests: "down 12 points since noon").
    # A bill or a payment with a sum that has no sign: "Pay rent, 2,450".
    # One or two digits stay ("Rent day in 3 days", "due at 9:30").
    r"|\b(?:pay|paid|pays|rent|bill|bills|costs?|spent|spend|transfer|venmo|zelle|bilt)\b"
    r"[^.]*(?:\b\d{1,3}(?:,\d{3})+\b|\b\d{3,}\b|\b\d+\.\d{2}\b)",
    re.I)
_BODY = re.compile(
    r"\b(?:drinks?|drank|beers?|wine|alcohol|booze|cocktails?|hangover|sober)\b"
    # A knee score, not a knee exercise: "knee was 5", "knee pain 4", "5/10".
    r"|\bknee\b[^.]{0,40}?\b(?:was|is|at|scored?|rated|pain|feels?|felt)\b[^.]{0,20}?\d"
    r"|\bknee\b[^.]*\b\d+\s*(?:/|out of)\s*10\b|\b\d+\s*(?:/|out of)\s*10\b[^.]*\bknee\b",
    re.I)


def private(text) -> bool:
    """True for a line that must not reach the TV or the model."""
    text = str(text or "")
    return bool(_MONEY.search(text) or _BODY.search(text))


def _clean(rows, limit: int = MAX) -> list[dict]:
    """The rules that are not left to a prompt."""
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("title"), str):
            continue
        whole = row["title"] + " " + (row.get("body") if isinstance(row.get("body"), str) else "")
        if private(whole):
            continue
        title = _short(row["title"], TITLE_MAX).rstrip(".")
        body = _short(row.get("body") if isinstance(row.get("body"), str) else "", BODY_MAX)
        if not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        clean = {"title": title, "body": body,
                 "kind": row.get("kind") if isinstance(row.get("kind"), str) else "idea"}
        if row.get("pinned") is True:
            clean["pinned"] = True
        if row.get("plain") is True:
            clean["plain"] = True
        out.append(clean)
        if len(out) >= limit:
            break
    return out


# ------------------------------------------------------------------ the state

def _load() -> dict:
    global _STATE
    if _STATE is None:
        try:
            kept = json.loads(CACHE.read_text())
            _STATE = {**_EMPTY, **kept} if isinstance(kept, dict) else dict(_EMPTY)
        except Exception:
            _STATE = dict(_EMPTY)
    return _STATE


def _save(state: dict) -> None:
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(CACHE)
    except OSError:
        pass


def _wants_model(state: dict, t: float) -> bool:
    """The model's lines are about other facts than the ones that stand,
    and it has not been asked for a while."""
    return (state["model_sig"] != state["floor_sig"]
            and t - float(state["asked_at"]) >= MIN_GAP_S)


def shown(state: dict) -> dict:
    """What goes on the panel: what the agent sent, then the model's lines
    while they are about the facts as they stand, else the rules' lines."""
    pinned = [r for r in state["floor"] if r.get("pinned")]
    fresh = bool(state["floor_sig"]) and state["model_sig"] == state["floor_sig"]
    rest = state["model"] if fresh else [r for r in state["floor"] if not r.get("pinned")]
    rows = [{k: r[k] for k in ("title", "body", "kind")} for r in (pinned + rest)[:MAX]]
    return {"ok": True, "suggestions": rows, "by": "model" if fresh else "rules",
            "at": state["model_at"] if fresh else state["checked"]}


def refresh(now: float | None = None, watching: bool = True, force: bool = False) -> dict:
    """Read the facts, write the floor, and ask the model when it is due."""
    t = now or time.time()
    with _WORK:
        f = facts(t)
        floor, sig = rules(f), signature(f)
        with _LOCK:
            state = _load()
            state.update(floor=floor, floor_sig=sig, checked=t)
            due = force or (watching and _wants_model(state, t))
            if due:
                state["asked_at"] = t
            _save(state)
        if due:
            answer = _guard(lambda: _ask(_prompt(f, floor)), "")
            got = _rows(answer or "")
            rows = _clean(got or [])
            # An empty array is an answer too: nothing matters now. Prose,
            # a broken array, or lines that were all dropped are not: the
            # rules' lines stay.
            usable = got is not None and (rows or not got)
            print(f"suggest: the model wrote {len(rows)} line(s)" if usable
                  else "suggest: no usable answer from the model, the rules' lines stay", file=sys.stderr)
            with _LOCK:
                state = _load()
                if usable:
                    state.update(model=rows, model_sig=sig, model_at=t)
                _save(state)
        with _LOCK:
            return shown(_load())


def current(watching: bool = False, now: float | None = None) -> dict:
    """What is kept, at once. The next read starts in the background.
    `watching` says the screensaver is up, so a model's lines would be seen."""
    t = now or time.time()
    with _LOCK:
        state = _load()
        out = shown(state)
        # The screensaver has just come up on lines about an older hour: the
        # model is asked now, not at the next read of the facts.
        due = t - float(state["checked"]) >= CHECK_S or (
            watching and bool(state["floor_sig"]) and _wants_model(state, t))
    if due and not _WORK.locked():
        threading.Thread(target=lambda: _guard(lambda: refresh(watching=watching), None),
                         daemon=True, name="suggestions").start()
    return out
