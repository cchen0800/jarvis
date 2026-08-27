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

The same pass rewrites `var/persona.txt` (static core + what is live right
now), so the brief he carries into every session stops being a snapshot from
the night he was built.
"""
from __future__ import annotations

import json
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


def remember(text: str, source: str = "voice") -> dict:
    """One fact into the inbox, stamped. Append-only, so instant and safe."""
    text = " ".join(str(text).split())
    if not text:
        return {"error": "nothing to remember"}
    if len(text) > 500:
        text = text[:500]
    inbox = _root() / "inbox.md"
    inbox.parent.mkdir(parents=True, exist_ok=True)
    if not inbox.exists():
        inbox.write_text(INBOX_HEADER)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    with inbox.open("a") as f:
        f.write(f"- [{stamp}] {text}\n")
    return {"ok": True, "filed": text,
            "note": "in the inbox; the nightly pass and /checkin fold it in"}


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


def distill(day: str | None = None) -> dict:
    """Write the day's journal entry, file its facts, refresh the persona."""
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
    prompt = DISTILL_PROMPT.format(day=day, transcript=text)
    body = ambient.brain(prompt, timeout=300)
    if not body.strip():
        body = ambient.brain(prompt, timeout=300)
    if not body.strip():
        # The deep brain is down. Keep the raw material rather than nothing:
        # a journal of plain turns still beats a day that evaporated.
        body = ("## Summary\n(the deep brain was down; raw transcript kept)\n\n"
                "## Transcript\n" + text)
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(f"# Jarvis journal — {day}\n\n{body.strip()}\n")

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
            "journal": str(journal)}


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
