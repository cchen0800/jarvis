#!/usr/bin/env python3
"""What the remote and the two TVs did. Reads var/activity.jsonl.

Every press of the remote is one row, with what the TV showed when the press
arrived. Every change of a screen is another (homectl/activity.py). This
prints the presses that look like a fault first, then the counts.

    .venv/bin/python tools/activity_report.py                  # the last 24 hours
    .venv/bin/python tools/activity_report.py --since 3h       # 30m, 3h, 2d
    .venv/bin/python tools/activity_report.py --room bedroom   # or living
    .venv/bin/python tools/activity_report.py --timeline       # every row, in order
    .venv/bin/python tools/activity_report.py --file copy.jsonl

The file is on the Mini, so from the laptop:

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/activity_report.py'

A fault is one of five things:

  refused   the TV said no
  nothing   the press had nothing to work on, or the screen did not do it
  mashed    one button, three times or more, and the page stayed the same
  slow      the Mini took 1.5 s or more over one press
  alone     an app closed with no press from the remote behind it

Reads only. Nothing here touches a room. The exit code is the number of
faults, so a script can stop on it.
"""
from __future__ import annotations

import argparse
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from homectl import activity  # noqa: E402


def seconds(text: str) -> float:
    """"30m", "3h", "2d" as seconds."""
    got = re.fullmatch(r"(\d+(?:\.\d+)?)([mhd])", text.strip().lower())
    if not got:
        raise argparse.ArgumentTypeError("write 30m, 3h or 2d")
    return float(got.group(1)) * {"m": 60, "h": 3600, "d": 86400}[got.group(2)]


def when(t: float, day: bool) -> str:
    return time.strftime("%a %d %b %H:%M:%S" if day else "%H:%M:%S", time.localtime(t))


def ago(s: float) -> str:
    if s < 90:
        return f"{int(s)} seconds ago"
    if s < 5400:
        return f"{int(s / 60)} minutes ago"
    if s < 172800:
        return f"{s / 3600:.0f} hours ago"
    return f"{s / 86400:.0f} days ago"


def room_name(room) -> str:
    return activity.ROOMS.get(room, str(room or ""))


def top(counts: Counter, n: int = 8) -> str:
    return " · ".join(f"{name} {count}" for name, count in counts.most_common(n)) or "none"


def timeline(rows: list[dict], day: bool) -> list[str]:
    out = []
    for row in rows:
        head = f"{when(row['t'], day)}  {room_name(row.get('room')):<12}"
        kind = row.get("kind")
        if kind == "press":
            names = " + ".join(row.get("press") or [])
            how = ", ".join(x for x in (row.get("via"), f"{row.get('ms', 0)} ms") if x)
            said = row.get("said") or ""
            mark = "" if row.get("ok", True) else "REFUSED  "
            line = f"{head}press   {names} ({how})  {mark}{said}".rstrip()
            if row.get("screen") is None:
                line += "  [screen not seen yet]"
            out.append(line)
        elif kind == "screen":
            changed = row.get("changed") or []
            why = "same" if not changed else "start" if changed == ["first"] else ", ".join(changed)
            gap = f"  [nobody looked for {row['unseen'] // 60} min]" if row.get("unseen", 0) >= 60 else ""
            out.append(f"{head}screen  {activity.describe(row.get('screen'))}  ({why}){gap}")
        elif kind == "start":
            out.append(f"{when(row['t'], day)}  the Mini's server started")
    return out


def report(rows: list[dict], now: float, span: float) -> tuple[list[str], int]:
    presses = [r for r in rows if r.get("kind") == "press"]
    screens = [r for r in rows if r.get("kind") == "screen"]
    day = span > 86400 or (rows and time.localtime(rows[0]["t"]).tm_yday != time.localtime(now).tm_yday)
    out = [f"Activity, {when(now - span, True)[:-3]} to {when(now, True)[:-3]}"]
    if not rows:
        out.append("  No rows. Either nobody pressed anything, or the log is not being written.")
        return out, 0
    per_room = Counter(room_name(r.get("room")) for r in presses)
    changes = sum(1 for r in screens if r.get("changed") and r["changed"] != ["first"])
    out.append(f"  {len(presses)} presses ({top(per_room)}). {changes} screen changes.")
    out.append(f"  Last row: {ago(now - rows[-1]['t'])}.")
    starts = [r for r in rows if r.get("kind") == "start"]
    if starts:
        out.append(f"  The Mini's server started {len(starts)} time{'s' if len(starts) != 1 else ''}"
                   f", last at {when(starts[-1]['t'], day)}.")

    faults = activity.problems(rows)
    out.append("")
    out.append(f"Problems ({len(faults)})" if faults else "Problems: none found")
    for kind, count in Counter(f["kind"] for f in faults).most_common():
        out.append(f"  {kind} {count}")
    for f in faults:
        out.append(f"  {when(f['t'], day)}  {room_name(f['room']):<12}{f['what']}")

    if presses:
        out.append("")
        out.append("Where the presses went")
        out.append("  " + top(Counter(activity.app_name((p.get("screen") or {}).get("app")) for p in presses)))
        out.append("Most pressed")
        out.append("  " + top(Counter(n for p in presses for n in p.get("press") or []), 12))
        out.append("How the presses arrived")
        out.append("  " + top(Counter(p.get("via") or "unknown" for p in presses)))
        took = sorted(p.get("ms", 0) for p in presses)
        out.append("How long the Mini took over a press")
        out.append(f"  half under {int(statistics.median(took))} ms, 9 in 10 under "
                   f"{took[min(len(took) - 1, len(took) * 9 // 10)]} ms, slowest {took[-1] / 1000:.1f} s")
    return out, len(faults)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", type=seconds, default=86400.0, help="30m, 3h, 2d (default 24h)")
    ap.add_argument("--room", choices=sorted(activity.ROOMS))
    ap.add_argument("--timeline", action="store_true", help="every row, in order")
    ap.add_argument("--file", type=Path, default=activity.LOG)
    args = ap.parse_args()

    now = time.time()
    rows = activity.read(args.file, now - args.since)
    if args.room:
        rows = [r for r in rows if r.get("room") in (args.room, None)]
    lines, faults = report(rows, now, args.since)
    print("\n".join(lines))
    if args.timeline and rows:
        day = args.since > 86400
        print("\nEvery row")
        print("\n".join("  " + line for line in timeline(rows, day)))
    return min(faults, 100)


if __name__ == "__main__":
    sys.exit(main())
