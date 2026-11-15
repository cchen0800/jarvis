#!/usr/bin/env python3
"""What the TV-off rule would have saved, from var/savings.jsonl.

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/savings_report.py'
    ... --since 3d       only the last three days (h, d)
    ... --events         every time a TV would have gone off, and why

Nothing in it turns a TV off: homectl/savings.py only watches.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homectl import savings  # noqa: E402

NAMES = {"living": "Living room", "bedroom": "Bedroom"}


def since(text: str) -> float:
    n, unit = float(text[:-1]), text[-1]
    return time.time() - n * {"h": 3600, "d": 86400}[unit]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="30d")
    ap.add_argument("--events", action="store_true")
    ap.add_argument("--file", default=str(savings.LOG))
    a = ap.parse_args()
    start = since(a.since)
    try:
        rows = [json.loads(line) for line in Path(a.file).read_text().splitlines() if line.strip()]
    except OSError:
        sys.exit(f"No record yet at {a.file}.")
    rows = [r for r in rows if r.get("t", 0) >= start]
    if not rows:
        sys.exit("No rows in that time.")
    first = datetime.fromtimestamp(rows[0]["t"]).strftime("%m-%d %H:%M")
    print(f"Watching since {first}. Nothing was turned off: this only counts.\n")
    for room, t in savings.summarise(rows, time.time()).items():
        print(f"{NAMES[room]} ({savings.WATTS[room]} W, {savings.PRICE_KWH * 100:.0f} cents a kWh)")
        print(f"  seen {t['seen_h']} h: lit {t['lit_h']} h ({t['lit_h_per_day']} h a day), "
              f"screensaver or idle {t['unused_h']} h")
        print(f"  would have been off {t['off_h']} h "
              f"(nobody home {t['away_h']} h, night {t['night_h']} h)")
        month = f", about ${t['saved_usd_month']} a month" if t["saved_usd_month"] is not None else ""
        print(f"  saved ${t['saved_usd']}{month}\n")
    if a.events:
        print("When a TV would have gone off:")
        was: dict[str, bool] = {}
        for r in rows:
            room, off = r["room"], bool(r.get("would_off"))
            if off and not was.get(room):
                when = datetime.fromtimestamp(r["t"]).strftime("%m-%d %H:%M")
                print(f"  {when}  {NAMES[room]:<12} {r.get('because')}: {r.get('why')}")
            was[room] = off


if __name__ == "__main__":
    main()
