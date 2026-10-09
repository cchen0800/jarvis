#!/usr/bin/env python3
"""What the Mini's town costs, and a limit on it.

The Mini runs short of memory (load 14 on 2026-10-02), and while any web
page watches the island it runs one more program: `node
design/village/town_sim.mjs` (homectl/island_town.py starts it). This check
runs that town for 30 seconds the way the Mini does: the island's message
every 5 seconds, and a player's Smiski walked by reports 8 times a second.
It prints three numbers and fails when one is over its limit:

- **cpu**: the share of one core the town used, start included (0.25 is a
  quarter of one core).
- **memory**: the most memory the town held at once, in MB.
- **bytes**: what the town wrote a second, in KB (each watching page gets
  this much).

    .venv/bin/python tools/island_town_cost.py              30 s, the limits below
    .venv/bin/python tools/island_town_cost.py --seconds 5  a short run
    .venv/bin/python tools/island_town_cost.py --cpu 0.01   a limit of your own

The limits are this laptop's first run plus a margin (HOW.md "What the
Mini's town costs"). The Mini is slower, so its share of a core is higher.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from homectl import island, island_live, island_town  # noqa: E402

TOWN = ROOT / "design" / "village" / "town_sim.mjs"
SECONDS = 30.0
REPORT = 0.12              # a page reports where its Smiski stands this often (app.js)
# First runs on this laptop, 2026-10-08: cpu 0.057 and 0.041, memory 73 MB,
# bytes 11.9 and 12.1 KB a second. The limits are about twice the cpu, and a
# third more of the rest.
LIMITS = {"cpu": 0.12, "memory": 100.0, "bytes": 16.0}
UNITS = {"cpu": "of one core", "memory": "MB", "bytes": "KB a second"}


def message() -> tuple[dict, str]:
    """The island's message with two players, and the first player's id."""
    now = dt.datetime(2026, 10, 8, 19, 0, tzinfo=dt.timezone.utc)
    isl = island.new(7, now)
    for player, name in (("chris", "Pip"), ("aaron", "Bo")):
        isl = island.act(isl, player, {"action": "start", "name": name, "house": island.free_houses(isl)[0]}, now)
    return island.tv(isl, now), "chris"


def measure(seconds: float = SECONDS) -> dict:
    """Run the town for `seconds` and answer what it cost."""
    tv, player = message()
    me = next(s for s in tv["smiskis"] if s["id"] == player)
    proc = subprocess.Popen([island_town.node() or "node", str(TOWN), "--seed", "7"], cwd=str(TOWN.parent),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out = {"bytes": 0, "lines": 0}

    def read() -> None:
        for raw in proc.stdout:
            out["bytes"] += len(raw)
            out["lines"] += 1

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    say = lambda what: (proc.stdin.write(json.dumps(what, separators=(",", ":")).encode() + b"\n"), proc.stdin.flush())
    start = time.monotonic()
    told = -1e9
    island_live.forget()
    try:
        while (t := time.monotonic() - start) < seconds:
            if t - told >= island_town.TELL:
                say({"island": tv})
                told = t
            # The Smiski walks a slow circle, as a stick would walk it.
            a = t / 4
            island_live.put(player, {"x": round(12 * math.cos(a), 3), "z": round(12 * math.sin(a), 3), "aim": round(a, 3),
                                     "vx": round(-3 * math.sin(a), 2), "vz": round(3 * math.cos(a), 2), "go": True,
                                     "p": 0, "c": "cost", "state": me["state"], "to": me["to"]})
            say({"at": island_live.wait(-1)["at"]})
            time.sleep(REPORT)
    finally:
        wall = time.monotonic() - start
        proc.stdin.close()
        _, status, use = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        reader.join(2)
        proc.stdout.close()
        island_live.forget()
    rss = use.ru_maxrss / (1 if sys.platform == "darwin" else 1 / 1024)   # bytes on a Mac, KB on Linux
    return {"cpu": round((use.ru_utime + use.ru_stime) / wall, 3), "memory": round(rss / 1e6, 1),
            "bytes": round(out["bytes"] / wall / 1000, 2), "lines": out["lines"], "seconds": round(wall, 1),
            "code": proc.returncode}


def judge(cost: dict, limits: dict) -> list[str]:
    """A line for each number over its limit, and for a town that wrote nothing."""
    faults = [f"{k} {cost[k]} {UNITS[k]} is over the limit of {limits[k]}" for k in LIMITS if cost[k] > limits[k]]
    if cost["lines"] == 0:
        faults.append("the town wrote nothing")
    return faults


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seconds", type=float, default=SECONDS)
    for k, v in LIMITS.items():
        ap.add_argument(f"--{k}", type=float, default=v, help=f"the limit, in {UNITS[k]} (default {v})")
    args = ap.parse_args(argv)
    limits = {k: getattr(args, k) for k in LIMITS}
    cost = measure(args.seconds)
    print(f"The town ran {cost['seconds']} s and wrote {cost['lines']} lines.")
    for k in LIMITS:
        print(f"  {k}: {cost[k]} {UNITS[k]} (limit {limits[k]})")
    faults = judge(cost, limits)
    for f in faults:
        print("FAIL:", f)
    if not faults:
        print("All clear.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
