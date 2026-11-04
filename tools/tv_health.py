#!/usr/bin/env python3
"""Is a Fire TV short of memory, or leaving its input by itself?

Run it first when a TV jumps off the PS5 or another input with no press:

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/tv_health.py'

For each TV: the copies of the fast keys program (one at most is right),
free memory and swap, and from the TV's own log how often it stopped its
HDMI player, took the screen back from an input, and killed apps for
memory. On 2026-10-28, 33 leftover copies starved the living room TV, and
it dropped the PS5 every half minute (homectl/keysend.py).

With --link it reads no TV. It prints the living room TV's link log
(var/tvlink.jsonl, homectl/livingtv.py) and the idle rule's log
(var/living_idle.jsonl): when the link went and came back, each Turn on and
how it ended, each time the TV went back to its screensaver by itself.
`--since 48` looks back that many hours (24 when left out).

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/tv_health.py --link'

Reads only. Nothing here changes a TV.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homectl import firetv, keysend, livingidle, livingtv  # noqa: E402

TVS = (("Bedroom", firetv.ADB, firetv.TV), ("Living room", livingtv.ADB, livingtv.ADDR))

# What each count looks for in the TV's log.
SIGNS = {"player": "inputpreference.service .*has died: fg +TOP",   # killed while on screen
         "self": "Active Source> 0F",
         "killed": "lowmemorykiller.*Kill "}
READ = ("echo copies=$(ps -A -o NAME,ARGS | grep -c '^app_process .*" + keysend.LEFTOVER + "');"
        " grep -E '^(MemAvailable|SwapFree):' /proc/meminfo;"
        # The player and the HDMI lines are in the system log. The crash log
        # holds lines weeks old, so it is left out.
        " echo since=$(logcat -d -b system -v time 2>/dev/null | grep -m1 '^[0-9]' | cut -c1-14);"
        " logcat -d -b main,system -v time 2>/dev/null | grep -E '" + "|".join(SIGNS.values()) + "'; true")


def read(adb: str, addr: str) -> dict | None:
    try:
        p = subprocess.run([adb, "-s", addr, "shell", READ], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    got = {k: 0 for k in SIGNS}
    for line in p.stdout.splitlines():
        if line.startswith(("copies=", "since=")):
            k, v = line.split("=", 1)
            got[k] = v.strip()
        elif line.startswith(("MemAvailable:", "SwapFree:")):
            k, v = line.split(":", 1)
            got[k] = int(v.split()[0]) // 1024
        else:
            for k, sign in SIGNS.items():
                if re.search(sign, line):
                    got[k] += 1
                    got["last_" + k] = line[:14]
    return got


def _rows(path: Path, since: float) -> list[dict]:
    import json
    out = []
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("t", 0) >= since:
            out.append(row)
    return out


def link(hours: float) -> int:
    """The living room TV's link and idle logs, in plain lines."""
    import time
    since = time.time() - hours * 3600
    rows = _rows(livingtv.LINK_LOG, since)
    idle = _rows(livingidle.LOG, since)
    at = lambda r: time.strftime("%a %H:%M:%S", time.localtime(r["t"]))  # noqa: E731
    lit_drops = [r for r in rows if r["event"] == "down" and not r.get("dark")]
    wakes = [r for r in rows if r["event"] == "wake"]
    failed = [r for r in wakes if not r.get("ok")]
    print(f"Living room TV, last {hours:g} hours ({livingtv.LINK_LOG})")
    print(f"  {len(lit_drops)} drops while lit (the fault worth reading), "
          f"{sum(1 for r in rows if r['event'] == 'down') - len(lit_drops)} while dark (normal: "
          f"it wakes for its own jobs every 70 min)")
    print(f"  {len(wakes)} Turn on, {len(failed)} failed"
          + (f"; slowest {max(r.get('s', 0) for r in wakes):.1f} s" if wakes else ""))
    for r in rows:
        if r["event"] == "down" and r.get("dark"):
            continue
        if r["event"] == "up" and not r.get("gone_s"):
            continue
        bits = {k: v for k, v in r.items() if k not in ("t", "room", "event", "addr") and v not in (None, "")}
        print(f"  {at(r)}  {r['event']:<12} " + " ".join(f"{k}={v}" for k, v in bits.items()))
    print(f"  went back to its screensaver by itself: {len(idle)} times")
    for r in idle:
        print(f"  {at(r)}  {r.get('shows')}: {r.get('why')} -> {r.get('did')}")
    return 1 if failed or lit_drops else 0


def main() -> int:
    if "--link" in sys.argv:
        i = sys.argv.index("--since") if "--since" in sys.argv else -1
        return link(float(sys.argv[i + 1]) if i >= 0 else 24.0)
    bad = False
    for name, adb, addr in TVS:
        got = read(adb, addr)
        print(f"{name} TV ({addr})")
        if got is None:
            print("  did not answer (asleep off the Wi-Fi, or adb is not connected)\n")
            continue
        copies = int(got.get("copies") or 0)
        swap = got.get("SwapFree", 0)
        print(f"  fast keys programs: {copies}" + ("   TOO MANY, a leak is back" if copies > 1 else ""))
        # Low swap alone is common: a Fire TV keeps old apps in it. The TV
        # kills apps when swap is low AND it is busy, so the log decides.
        print(f"  free memory {got.get('MemAvailable', '?')} MB, swap free {swap} MB"
              + (f" (low: under {keysend.SWAP_LOW_MB} MB the TV kills apps when it is busy)"
                 if swap < keysend.SWAP_LOW_MB else ""))
        print(f"  since {got.get('since') or '?'} in the TV's log:"
              f" HDMI player stopped {got.get('player', '?')} times,"
              f" the TV took the screen from an input {got.get('self', '?')} times,"
              f" {got.get('killed', '?')} apps killed for memory"
              + (f"   THE TV DROPPED ITS INPUT, last at {got['last_player']}" if got.get("player") else "")
              + "\n")
        bad = bad or copies > 1 or bool(got.get("player"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
