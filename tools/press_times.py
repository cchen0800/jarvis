"""How long each kind of press takes on the Mini, from var/activity.jsonl.

    .venv/bin/python tools/press_times.py [--since 7d] [--file var/activity.jsonl] [--min 4]

One row per room, door and press (bedroom, wifi, home:), with the count, the
median and the slowest tenth. The night shift reads this to pick what to make
faster, and the morning compares it with the night before. Read only.

Runs on the Mini as it is, or from the laptop before a push reaches it:
    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python - --since 7d' < tools/press_times.py
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path


def _since(text: str) -> float:
    m = re.fullmatch(r"(\d+)([hd])", text.strip())
    if not m:
        raise SystemExit("--since takes a number and h or d, like 3h or 7d")
    return time.time() - int(m.group(1)) * (3600 if m.group(2) == "h" else 86400)


def table(rows, cut: float, least: int) -> list[dict]:
    times = defaultdict(list)
    for r in rows:
        if r.get("kind") != "press" or r.get("t", 0) < cut or r.get("ms") is None:
            continue
        first = (r.get("press") or ["?"])[0]
        verb, _, what = first.partition(":")
        times[(r.get("room"), r.get("via"), f"{verb}:{what}")].append(r["ms"])
    out = []
    for (room, via, press), ms in times.items():
        if len(ms) < least:
            continue
        ms.sort()
        out.append({"room": room, "via": via, "press": press, "n": len(ms),
                    "median": round(statistics.median(ms)), "p90": ms[int(len(ms) * 0.9)]})
    return sorted(out, key=lambda row: -row["median"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="7d")
    ap.add_argument("--file", default="var/activity.jsonl")
    ap.add_argument("--min", type=int, default=4)
    args = ap.parse_args(argv)
    rows = []
    for line in Path(args.file).read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    out = table(rows, _since(args.since), args.min)
    print(f"{'room':8} {'door':5} {'press':28} {'n':>5} {'median ms':>10} {'p90 ms':>8}")
    for row in out:
        print(f"{row['room'] or '?':8} {row['via'] or '?':5} {row['press'][:28]:28} "
              f"{row['n']:5} {row['median']:10} {row['p90']:8}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
