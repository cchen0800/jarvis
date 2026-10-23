"""Jarvis's contribution to the second brain, and his own continuity.

Chris runs a file-compulsively life OS: anything said twice belongs on disk.
Jarvis hears things all day ("Aaron owes me sixty", "knee felt good today",
"remind me the lease ends in March") and until now every word of it evaporated
when the session closed. The conversation log had the raw material; nothing
distilled it.

Two mechanisms, matching how the OS already works:

- **The inbox** (`~/context/jarvis/inbox.md`): instant, append-only. The
  `remember` tool and the nightly distiller drop dated facts here. Jarvis
  never edits hub files himself: filing judgment (one fact, one place) belongs
  to Chris's /checkin and audit flows, which fold the inbox in. Append-only is
  what makes it safe to let a voice model write at all.

- **The journal** (`~/context/jarvis/journal/YYYY-MM-DD.md`): the nightly
  distill. At 03:30 the warm brain reads the day's turns and writes what
  happened, what should be filed, what is unresolved, and one line of
  Jarvis's own running state (the current bit, what he has noticed). That
  last section is what gives him a life: yesterday's thread is in his head
  when he wakes up.

The same pass runs the lessons step (LEARNING.md rung 1): it reads the day's
evidence from the log, asks the brain what today actually taught, and lands
the proposals through `lessons.observe`, which enforces the caps. Report-only
for now: the journal's `## Lessons` section shows Chris what landed, and
nothing injects it into the live room until `LESSONS_INJECT` exists.

The same pass rewrites `var/persona.txt` (static core + what is live right
now), so the brief he carries into every session stops being a snapshot from
the night he was built.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import config, devmode

# Jarvis's corner of the context OS. Dev runs write to a sandbox: the laptop
# has Chris's real ~/context, and a test must never file fake facts into it.
def _root() -> Path:
    if devmode.ACTIVE:
        return config.APP_DIR / "var" / "dev-context" / "jarvis"
    return Path.home() / "context" / "jarvis"


INBOX_HEADER = """# Jarvis inbox — facts awaiting filing

Appended by the room agent (the `remember` tool and the nightly distill).
Fold these into the right hub file via /checkin or /audit, then delete the
filed lines. One fact per line, stamped when heard.

"""

CORE = config.APP_DIR / "var" / "persona.core.txt"      # the stable bio
PERSONA = config.APP_DIR / "var" / "persona.txt"        # what sessions load
STATE = config.APP_DIR / "var" / "journal.state.json"   # last runs, his bit


DEDUPE_DAYS = 7
_STOP = {"the", "a", "an", "is", "are", "in", "on", "of", "to", "at", "and",
         "his", "chris", "chriss", "he", "it", "its", "that", "this", "for",
         "with", "be", "was", "has", "have", "located", "kept", "keeps"}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(text).lower())
            if w not in _STOP and len(w) > 1}


def _same_fact(a: str, b: str) -> bool:
    """The same thing said twice, allowing for the model rephrasing it.

    "Spare skateboard bearings are in the closet on the top shelf" landed in
    the inbox nine times in two days under four different word orders. Word
    overlap catches that; a changed number or a new place does not overlap
    and lands as new, which is right.
    """
    wa, wb = _words(a), _words(b)
    if len(wa) < 3 or len(wb) < 3:
        return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())
    return len(wa & wb) / min(len(wa), len(wb)) >= 0.8


def _recent_lines(days: float) -> list[tuple[str, str]]:
    """(stamp, text) for every inbox line newer than `days`."""
    out = []
    try:
        lines = (_root() / "inbox.md").read_text().splitlines()
    except Exception:
        return out
    floor = time.time() - days * 86400
    for line in lines:
        m = re.match(r"- \[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})\] (.*)", line)
        if not m:
            continue
        try:
            at = time.mktime(time.strptime(f"{m.group(1)} {m.group(2)}",
                                           "%Y-%m-%d %H:%M"))
        except Exception:
            continue
        if at >= floor:
            out.append((f"{m.group(1)} {m.group(2)}", m.group(3)))
    return out


def remember(text: str, source: str = "voice") -> dict:
    """One fact into the inbox, stamped. Append-only, so instant and safe.

    Said twice within a week, it is acknowledged and not filed again. The
    voice model files by reflex, which is what Chris asked for, and the cost
    of that reflex was the same fact nine times in two days.
    """
    text = " ".join(str(text).split())
    if not text:
        return {"error": "nothing to remember"}
    if len(text) > 500:
        text = text[:500]
    for stamp, old in reversed(_recent_lines(DEDUPE_DAYS)):
        if _same_fact(old, text):
            return {"ok": True, "already": True, "filed": old, "since": stamp,
                    "note": "already in the inbox; not filed twice"}
    inbox = _root() / "inbox.md"
    inbox.parent.mkdir(parents=True, exist_ok=True)
    if not inbox.exists():
        inbox.write_text(INBOX_HEADER)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    with inbox.open("a") as f:
        f.write(f"- [{stamp}] {text}\n")
    return {"ok": True, "filed": text,
            "note": "in the inbox; the nightly pass and /checkin fold it in"}


def recall(query: str, limit: int = 6) -> dict:
    """Get a fact back out, without a model.

    "Where did I put the bearings" used to be a brain round trip that read
    files. The inbox and the journals are small and local, so this scores
    every line by the query words it carries and hands back the best few,
    newest first on a tie, in well under a millisecond. The model turns the
    hit into a sentence; it does not have to find it.
    """
    want = _words(query)
    if not want:
        return {"query": query, "hits": [], "note": "ask with a noun or two"}
    rows: list[tuple[int, str, str, str]] = []
    for stamp, text in _recent_lines(365 * 5):
        score = len(want & _words(text))
        if score:
            rows.append((score, stamp, text, "inbox"))
    journal_dir = _root() / "journal"
    try:
        files = sorted(journal_dir.glob("*.md"))
    except Exception:
        files = []
    for path in files[-60:]:
        try:
            lines = path.read_text().splitlines()
        except Exception:
            continue
        for line in lines:
            if not line.startswith("- "):
                continue
            score = len(want & _words(line))
            if score:
                rows.append((score, path.stem, line[2:].strip(), "journal"))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    hits = [{"when": r[1], "text": r[2][:300], "from": r[3]}
            for r in rows[:limit]]
    return {"query": query, "hits": hits,
            "note": "" if hits else "nothing filed about that; say so, and "
                                    "try ask_brain if it might be in his "
                                    "wider files"}


def inbox_tail(limit: int = 8) -> list[str]:
    try:
        lines = [l for l in (_root() / "inbox.md").read_text().splitlines()
                 if l.startswith("- [")]
        return lines[-limit:]
    except Exception:
        return []


def _state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def _save_state(**changes) -> None:
    s = _state()
    s.update(changes)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=2))
    tmp.replace(STATE)


def _day_turns(day: str) -> list[str]:
    """The day's conversation, as plain lines the brain can read."""
    from . import convo
    out = []
    for row in convo.read(600, since_hours=30):
        if row.get("kind") != "turn":
            continue
        if time.strftime("%Y-%m-%d", time.localtime(row.get("t", 0))) != day:
            continue
        stamp = time.strftime("%H:%M", time.localtime(row["t"]))
        if row.get("heard"):
            out.append(f"{stamp} chris: {row['heard']}")
        tools = ", ".join(t["name"] for t in row.get("tools") or [])
        if tools:
            out.append(f"{stamp} (did: {tools})")
        if row.get("said"):
            out.append(f"{stamp} jarvis: {row['said']}")
    return out


DISTILL_PROMPT = """Read this transcript of what Chris said to Jarvis (his
room agent) today and what Jarvis did. Answer from the transcript ONLY; do
not open files or use tools.

Write exactly these four markdown sections:

## Summary
Two or three sentences on the day as heard from the bedroom.

## Facts to file
Bullet list of concrete facts worth keeping: decisions, numbers, plans,
people facts, corrections, deadlines. Convert relative dates to absolute
(today is {day}). Suggest the hub in brackets: [finances], [health],
[relationships], [work], [ventures], [personal], [trading]. If nothing
qualifies, write "- none".

## Open threads
Things said but unresolved: intentions, half-plans, questions Jarvis could
not answer. "- none" if empty.

## Jarvis state
One or two lines of Jarvis's own continuity, first person: what you noticed,
a running joke worth keeping alive, something to follow up on tomorrow.
Deadpan, no fluff.

TRANSCRIPT
{transcript}"""


LESSONS_PROMPT = """You are the nightly reviewer for Jarvis, the voice agent
in Chris's bedroom. Below: today's evidence (tool errors, corrections and
re-asks pulled from the log) and what he has already learned. Decide what
today actually taught. Answer from this text ONLY; no files, no tools.

Rules:
- A lesson is a durable rule of thumb, not a diary line. Most evidence
  teaches nothing; zero proposals is a normal answer.
- One line each, under 120 characters, concrete, imperative.
- File a tool lesson under that tool's name (music, set_light, tv, ...).
- The name `chris` is the phrasebook: what his words mean ("the lamp" is
  the bedroom bulb). Only his own correction justifies a phrasebook line.
- If today re-confirmed a line under ALREADY LEARNED, repeat it with LEARN
  to refresh its date. If today contradicted one, RETIRE it.

Answer with one directive per line and nothing else, or the single word
NOTHING if today teaches nothing:
LEARN <name>: <one-line lesson>
RETIRE <name>: <the existing line to remove>

TODAY'S EVIDENCE ({day})
{evidence}

ALREADY LEARNED
{catalog}"""

_DIRECTIVE = re.compile(r"^(LEARN|RETIRE)\s+([\w./-]{1,60})\s*:\s*(.+)$", re.I)

# Directives honored per night. The brain proposes, this file bounds it: a
# hallucinating night lands a few lines, not fifty new files.
LESSON_CAP = 8


def _lessons_pass(day: str) -> tuple[str, int]:
    """The learning half of the night (LEARNING.md rung 1), report-only.

    Reads the day's evidence from the log (channels the model does not
    author), asks the brain what it teaches, and lands the proposals through
    `lessons.observe`/`retire`, which enforce every cap. Returns the
    journal's `## Lessons` section and the count honored. Nothing reads the
    lessons store into the live room yet; Chris reviews the section first.
    A quiet day or a downed brain skips without noise."""
    from . import ambient, lessons
    seen = lessons.evidence(day)
    if not seen:
        return "", 0
    known = lessons.catalog(day)
    known_text = "\n".join(f"{name}: {line}"
                           for name, got in sorted(known.items())
                           for line in got) or "(nothing yet)"
    # No tools, as the prompt says. The evidence quotes the room, and the
    # room is anyone in it; a prompt line is not a lock (2026-10-21 audit).
    body = ambient.brain(
        LESSONS_PROMPT.format(day=day, evidence="\n".join(seen)[-6000:],
                              catalog=known_text[-3000:]),
        timeout=300, background=True, tools=False)
    if not body.strip():
        return "", 0
    report: list[str] = []
    taught = 0
    for raw in body.splitlines():
        m = _DIRECTIVE.match(raw.strip().strip("-*• ").strip())
        if not m:
            continue
        if taught >= LESSON_CAP:
            report.append(f"- (further proposals dropped: the nightly cap "
                          f"is {LESSON_CAP})")
            break
        verb, name, line = m.group(1).lower(), m.group(2), m.group(3)
        if verb == "learn":
            out = lessons.observe(name, line, day=day)
            if out.get("refreshed"):
                report.append(f"- refreshed {out['name']}: {out['refreshed']}")
                taught += 1
            elif out.get("ok"):
                clean = " ".join(line.split())[:lessons.MAX_CHARS]
                report.append(f"- learned {out['name']}: {clean}")
                taught += 1
        else:
            out = lessons.retire(name, line)
            if out.get("ok"):
                report.append(f"- retired {out['name']}: {line}")
                taught += 1
    if not report:
        report = ["- nothing durable today"]
    section = (f"## Lessons\n{len(seen)} lines of evidence today (errors, "
               "corrections, re-asks).\n" + "\n".join(report))
    return section, taught


def distill(day: str | None = None) -> dict:
    """Write the day's journal entry with its lessons, file its facts,
    refresh the persona."""
    from . import ambient
    day = day or time.strftime("%Y-%m-%d", time.localtime(time.time() - 6 * 3600))
    turns = _day_turns(day)
    root = _root()
    journal = root / "journal" / f"{day}.md"
    if not turns:
        _save_state(last_distill=day)
        refresh_persona()
        return {"ok": True, "day": day, "turns": 0, "note": "quiet day"}

    text = "\n".join(turns)[-12000:]
    # Two tries with a long leash. At 03:30 the brain's session is always
    # cold, and a cold first ask pays the full CLI-and-MCP boot, which blew a
    # 120s timeout on the very first real run. Nobody is waiting at this hour;
    # patience is free.
    # No tools, as the prompt says: the transcript is whatever anyone in the
    # room said, and the session that reads it must not be able to act on it.
    prompt = DISTILL_PROMPT.format(day=day, transcript=text)
    body = ambient.brain(prompt, timeout=300, background=True, tools=False)
    if not body.strip():
        body = ambient.brain(prompt, timeout=300, background=True, tools=False)
    if not body.strip():
        # The deep brain is down. Keep the raw material rather than nothing:
        # a journal of plain turns still beats a day that evaporated.
        body = ("## Summary\n(the deep brain was down; raw transcript kept)\n\n"
                "## Transcript\n" + text)
    lessons_md, taught = _lessons_pass(day)
    entry = f"# Jarvis journal — {day}\n\n{body.strip()}\n"
    if lessons_md:
        entry += f"\n{lessons_md}\n"
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(entry)

    # Facts land in the inbox too, so /checkin sees one queue, not two places.
    filed = 0
    in_facts = False
    for line in body.splitlines():
        low = line.strip().lower()
        if low.startswith("## "):
            in_facts = low.lstrip("# ").startswith("facts to file")
            continue
        if in_facts and line.strip().startswith("- ") and "none" != low[2:].strip():
            remember(line.strip()[2:], source="distill")
            filed += 1

    _save_state(last_distill=day)
    refresh_persona()
    return {"ok": True, "day": day, "turns": len(turns), "filed": filed,
            "lessons": taught, "journal": str(journal)}


def _yesterday_state() -> str:
    """The Jarvis-state and open-threads sections of the latest journal."""
    root = _root() / "journal"
    try:
        latest = sorted(root.glob("20*.md"))[-1]
    except (IndexError, OSError):
        return ""
    keep, out = False, []
    for line in latest.read_text().splitlines():
        low = line.strip().lower()
        if low.startswith("## "):
            keep = low.lstrip("# ").startswith(("open threads", "jarvis state"))
            if keep:
                out.append(line.strip())
            continue
        if keep and line.strip():
            out.append(line.strip())
    return "\n".join(out)


def refresh_persona() -> dict:
    """persona.txt = the stable core + what is live right now.

    The core is edited by hand (or by Chris asking for a change) and never
    regenerated: it is who he is. The live half is cheap and always current:
    yesterday's threads, Jarvis's own carried state, the unfiled inbox."""
    parts = []
    if not CORE.exists() and PERSONA.exists():
        # First run: adopt the hand-written persona.txt as the stable core,
        # ONCE, into its own file. Reading persona.txt on every refresh would
        # fold this function's own output back in as "core" and the file
        # would compound its LIVE sections forever.
        CORE.parent.mkdir(parents=True, exist_ok=True)
        CORE.write_text(PERSONA.read_text())
    try:
        parts.append(CORE.read_text().strip())
    except Exception:
        pass
    carried = _yesterday_state()
    if carried:
        parts.append("CARRIED FROM YESTERDAY (your own journal; use it like "
                     "a roommate's memory, not a report)\n" + carried)
    tail = inbox_tail(6)
    if tail:
        parts.append("RECENTLY FILED, NOT YET FOLDED IN\n" + "\n".join(tail))
    PERSONA.parent.mkdir(parents=True, exist_ok=True)
    tmp = PERSONA.with_suffix(".tmp")
    tmp.write_text("\n\n".join(p for p in parts if p) + "\n")
    tmp.replace(PERSONA)
    return {"ok": True, "bytes": PERSONA.stat().st_size}


DISTILL_HOUR = int(config.ENV.get("JOURNAL_HOUR", "3"))


def tick(now: float | None = None) -> dict | None:
    """Run the nightly distill once per day, after DISTILL_HOUR. Called from
    the watcher's existing loop, so there is still one timer in the house."""
    now = now or time.time()
    lt = time.localtime(now)
    if lt.tm_hour < DISTILL_HOUR:
        return None
    yesterday = time.strftime("%Y-%m-%d", time.localtime(now - 86400))
    if _state().get("last_distill", "") >= yesterday:
        return None
    return distill(yesterday)
