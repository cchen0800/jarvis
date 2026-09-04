#!/usr/bin/env python3
"""One timeline of a bad evening: what Chris said, what Jarvis said, what the
panel did, and which turns went wrong.

    .venv/bin/python tools/audit.py                      # var/, last 3 hours
    .venv/bin/python tools/audit.py --since 8h --dir night/logs/mini

The sources are `conversation.jsonl` (one row per turn, homectl/convo.py) and
`BurseStage/stage.log` (what the panel loaded, read and clicked). Since
2026-09-04 every stage line carries the clock, so the panel's lines land
between the turns they fell between; an older log without a clock prints as
its own ordered list after the turns. The findings at the
end are the failures of 2026-09-04 turned into rules, so the next evening's
review leads with them instead of reading everything:

  spoken-payload    tool text reached the speech path
  click-unlanded    words claim a click and no landing was recorded
  click-elsewhere   the panel landed somewhere the words do not mention
  long-interrupted  a long answer Chris cut off (show it, do not read it)
  unreadable        a look_up he said he could not read
  walker-failed     the page reader threw (stage.log)
  tool-failed, no-reply, claimed-screen, mismatch  from the turn's own flags

Exit code is the number of flagged turns, so a harness can gate on it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Text that is a payload, not a sentence. One pattern, shared with the live
# session that cuts a turn on it; this flags the one that got through.
sys.path.insert(0, str(ROOT))
from homectl.style import PAYLOAD  # noqa: E402
# Words that say a click happened.
CLAIMS_CLICK = re.compile(
    r"\b(clicked|clicking|pressed|pressing|hit enter|hit it|tapped)\b", re.I)
# Words that say the tool's answer could not be used.
# The speech layer leaves double spaces in the log ("can't  read"), so every
# gap here is \s+.
UNREADABLE = re.compile(r"\bcan(no|')t\s+(read|make\s+out|parse)\b", re.I)
CLICK_ACTIONS = frozenset(("stage_click", "click", "choose", "press"))
LONG_WORDS = 30                      # spoken; more than two short sentences

# A stage.log line, with the clock BurseStage writes since 2026-09-04
# ("2026-09-04 01:37:12.345 BurseStage: panel ...") or without it (older
# logs, which then print as their own ordered list).
PANEL_LINE = re.compile(
    r"^(?:(?P<stamp>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?) )?"
    r"(?:\S+: )?panel (?P<what>read failed|clicked|loaded|hidden|full|half"
    r"|frame|mute refused)(?P<rest>.*)$")
STAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_since(text: str) -> float:
    """'3h', '90m', '2d' to seconds."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([hmd]?)", text.strip())
    if not m:
        raise ValueError(f"bad --since {text!r}; use 3h, 90m or 2d")
    n, unit = float(m.group(1)), m.group(2) or "h"
    return n * {"m": 60, "h": 3600, "d": 86400}[unit]


def load_turns(path: Path, since_s: float | None = None,
               now: float | None = None) -> list[dict]:
    rows = []
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return rows
    cutoff = ((now or time.time()) - since_s) if since_s else 0.0
    for raw in lines:
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if row.get("t", 0) >= cutoff:
            rows.append(row)
    return rows


def load_stage(path: Path) -> list[dict]:
    """Panel events from stage.log. No clock: the order is all we have."""
    out = []
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return out
    for n, line in enumerate(lines, 1):
        m = PANEL_LINE.match(line.strip())
        if not m:
            continue
        what, rest = m.group("what"), m.group("rest").strip()
        ev = {"line": n, "what": what, "text": rest}
        if m.group("stamp"):
            ev["t"] = _stamp_to_t(m.group("stamp"))
        if what == "clicked":
            hit = re.match(r'(?:(ref_\d+)|at ([\d,%]+))\s+"(.*)"$', rest)
            if hit:
                ev["ref"] = hit.group(1) or f"at {hit.group(2)}"
                ev["label"] = hit.group(3)
        elif what == "read failed":
            ev["error"] = rest.lstrip(": ").strip()
        out.append(ev)
    return out


def _stamp_to_t(stamp: str) -> float:
    """'2026-09-04 01:37:12.345' (local time, as the Mini writes it) to epoch
    seconds on the turn log's clock."""
    whole, _, frac = stamp.partition(".")
    t = time.mktime(time.strptime(whole, STAMP_FORMAT))
    return t + (float("0." + frac) if frac else 0.0)


def _clicks(row: dict) -> list[dict]:
    return [t for t in row.get("tools") or []
            if t.get("name") == "browse"
            and (t.get("args") or {}).get("action") in CLICK_ACTIONS]


def findings(row: dict) -> list[str]:
    """Why this turn deserves a look. Empty means it does not."""
    if row.get("kind") != "turn":
        return []
    out = list(row.get("flags") or [])
    said = row.get("said") or ""
    tools = row.get("tools") or []
    if PAYLOAD.search(said):
        out.append("spoken-payload")
    if "interrupted" in out and len(said.split()) > LONG_WORDS:
        out.append("long-interrupted")
    if UNREADABLE.search(said) and any(t.get("name") == "look_up"
                                       for t in tools):
        out.append("unreadable")
    for t in _clicks(row):
        if not t.get("ok"):
            continue
        title = t.get("landed_title") or ""
        landed = t.get("landed") or ""
        if not landed and not title:
            # "Clicked it and hit enter" with nothing under it (00:21:55).
            if CLAIMS_CLICK.search(said):
                out.append("click-unlanded")
        elif title and not _mentions(said, title, t.get("clicked") or ""):
            # The page went somewhere the words never name (01:37: a nav
            # link, announced as the first video).
            out.append("click-elsewhere")
    return list(dict.fromkeys(out))


def _mentions(said: str, title: str, clicked: str) -> bool:
    """The spoken line names where it went or what it hit, loosely: any two
    words of the title, or the clicked label itself."""
    low = said.lower()
    if clicked and clicked.lower() in low:
        return True
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 2]
    return sum(w in low for w in words) >= min(2, len(words)) and bool(words)


def _panel_line(ev: dict) -> str:
    return f"{ev['what']} {ev['text']}"[:160]


def render(rows: list[dict], stage: list[dict]) -> str:
    # Stamped panel events take their place between the turns they fell
    # between; unstamped ones (older logs) are listed after, in order.
    clocked = sorted((ev for ev in stage if "t" in ev
                      and ev["what"] not in ("frame", "mute refused")),
                     key=lambda ev: ev["t"])
    unclocked = [ev for ev in stage if "t" not in ev]
    out = []
    for r in rows:
        while clocked and clocked[0]["t"] <= r.get("t", 0):
            ev = clocked.pop(0)
            stamp = time.strftime("%H:%M:%S", time.localtime(ev["t"]))
            out.append(f"{stamp}  panel: {_panel_line(ev)}")
        stamp = time.strftime("%H:%M:%S", time.localtime(r.get("t", 0)))
        if r.get("kind") != "turn":
            out.append(f"{stamp}  -- {r.get('kind')} "
                       f"{r.get('reason') or r.get('model') or ''}".rstrip())
            continue
        found = findings(r)
        mark = (" [" + ", ".join(found) + "]") if found else ""
        out.append(f"{stamp}  chris: {r.get('heard') or '(nothing heard)'}{mark}")
        for t in r.get("tools") or []:
            state = "ok" if t.get("ok") else "FAILED"
            args = json.dumps(t.get("args") or {})[:90]
            out.append(f"           -> {t['name']}{args} {state} {t.get('ms')}ms")
            panel = " ".join(f"{k}={t[k]!r}" for k in
                             ("ref", "clicked", "chose", "landed_title",
                              "landed", "why") if t.get(k))
            if panel:
                out.append(f"              panel: {panel[:200]}")
        out.append(f"           jarvis: {r.get('said') or '(said nothing)'}")
        for e in r.get("errors") or []:
            out.append(f"           !! {e}")
    for ev in clocked:                 # after the last turn
        stamp = time.strftime("%H:%M:%S", time.localtime(ev["t"]))
        out.append(f"{stamp}  panel: {_panel_line(ev)}")
    if unclocked:
        out.append("")
        out.append("panel (stage.log, no clock; in order):")
        for ev in unclocked:
            if ev["what"] in ("frame", "mute refused"):
                continue
            out.append(f"  {ev['line']:>5}  {_panel_line(ev)}")
    return "\n".join(out)


def summary(rows: list[dict], stage: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in rows:
        for f in findings(r):
            counts[f] = counts.get(f, 0) + 1
    walker = sum(1 for ev in stage if ev["what"] == "read failed")
    if walker:
        counts["walker-failed"] = walker
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--since", default="3h", help="3h, 90m, 2d (default 3h)")
    ap.add_argument("--dir", default=None,
                    help="folder holding conversation.jsonl and stage.log "
                         "(default: var/ and BurseStage/)")
    ap.add_argument("--all", action="store_true", help="ignore --since")
    a = ap.parse_args(argv)
    if a.dir:
        base = Path(a.dir)
        convo_path, stage_path = base / "conversation.jsonl", base / "stage.log"
    else:
        convo_path = ROOT / "var" / "conversation.jsonl"
        stage_path = ROOT / "BurseStage" / "stage.log"
    since = None if a.all else parse_since(a.since)
    rows = load_turns(convo_path, since)
    stage = load_stage(stage_path)
    print(render(rows, stage))
    counts = summary(rows, stage)
    print()
    if not counts:
        print("nothing flagged")
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {v:>3}  {k}")
    return sum(1 for r in rows if findings(r))


if __name__ == "__main__":
    sys.exit(main())
