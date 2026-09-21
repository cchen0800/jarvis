#!/usr/bin/env python3
"""How the guess is doing. Reads var/jev.jsonl and prints the pilot's numbers.

Every sentence the regex lanes missed since Jev went in is one row: what
Jev thought it was, how sure it was, whether the room acted on it, and how
long the guess took. This turns that into the three questions that decide
whether the pilot stays:

  1. How often was the guess sure enough to act, and on what?
  2. How long did it take (it must stay far under the brain)?
  3. Did it ever fail, and how?

    .venv/bin/python tools/jev_report.py            # everything
    .venv/bin/python tools/jev_report.py --days 7   # the last week
    .venv/bin/python tools/jev_report.py --tail 20  # the last 20 sentences

Reads only. Nothing here touches the room.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "var" / "jev.jsonl"


def rows(days: float | None) -> list[dict]:
    if not LOG.exists():
        return []
    since = time.time() - days * 86400 if days else 0
    out = []
    for line in LOG.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("t", 0) >= since:
            out.append(row)
    return out


def pct(n: int, of: int) -> str:
    return f"{n} ({100 * n // of}%)" if of else "0"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=float, default=None)
    ap.add_argument("--tail", type=int, default=10)
    args = ap.parse_args()

    data = rows(args.days)
    if not data:
        print(f"No guesses logged yet ({LOG}).")
        print("Either no sentence has missed the regex lanes, or Jev is off: "
              "check TYPESAFE_API_KEY in .env and the panel toggle.")
        return 0

    errors = [r for r in data if r.get("error")]
    guesses = [r for r in data if not r.get("error")]
    acted = [r for r in guesses if r.get("acted")]
    sure = [r for r in guesses if r.get("sure")]

    print(f"Sentences the lanes missed: {len(data)}"
          + (f" (last {args.days:g} days)" if args.days else ""))
    print(f"  Jev answered:            {pct(len(guesses), len(data))}")
    print(f"  Jev failed:              {pct(len(errors), len(data))}")
    print(f"  Sure enough to act:      {pct(len(sure), len(guesses))}")
    print(f"  Room acted:              {pct(len(acted), len(guesses))}")

    ms = [r["ms"] for r in guesses if isinstance(r.get("ms"), (int, float))]
    if ms:
        ms.sort()
        p95 = ms[min(len(ms) - 1, int(len(ms) * 0.95))]
        print(f"  Guess time:              median {statistics.median(ms):.0f} ms, "
              f"p95 {p95} ms, worst {ms[-1]} ms")
    models = Counter(r.get("model") for r in guesses if r.get("model"))
    if models:
        print("  Model that answered:     " + ", ".join(
            f"{m} x{n}" for m, n in models.most_common()))

    print("\nBy lane (what Jev thought each sentence was):")
    lanes = Counter(r.get("lane") for r in guesses)
    for lane, n in lanes.most_common():
        acted_here = sum(1 for r in acted if r.get("lane") == lane)
        confs = [r.get("confidence", 0) for r in guesses if r.get("lane") == lane]
        mean = statistics.mean(confs) if confs else 0
        print(f"  {lane:12} {n:4}   acted {acted_here:3}   mean confidence {mean:.2f}")

    actions = Counter((r.get("lane"), r.get("action")) for r in acted)
    if actions:
        print("\nWhat the room did on a guess:")
        for (lane, action), n in actions.most_common():
            print(f"  {lane}/{action:10} x{n}")

    unsure = [r for r in guesses if r.get("lane") in ("lights", "music", "tv")
              and not r.get("sure")]
    if unsure:
        print(f"\nRoom commands Jev saw but was not sure enough to run: {len(unsure)}")
        print("  (lower 'How sure the guess must be' in the panel if these look right)")
        for r in unsure[-5:]:
            print(f"  {r.get('confidence', 0):.2f}/{r.get('action_confidence', 0):.2f}"
                  f"  {r.get('lane')}/{r.get('action')}  {r.get('heard', '')!r}")

    overheard = [r for r in guesses if r.get("for_jarvis") is not None
                 and r["for_jarvis"] < 0.5]
    print(f"\nSentences Jev thought were not for him: {len(overheard)} "
          "(logged only; every one still went to the brain)")

    if errors:
        print("\nFailures:")
        for e, n in Counter(r.get("error") for r in errors).most_common(5):
            print(f"  x{n}  {e}")

    if args.tail and guesses:
        print(f"\nLast {min(args.tail, len(guesses))}:")
        for r in guesses[-args.tail:]:
            when = time.strftime("%m-%d %H:%M", time.localtime(r.get("t", 0)))
            did = "ran " + str(r.get("said")) if r.get("acted") else "brain"
            print(f"  {when}  {r.get('lane', '?'):11} {str(r.get('action') or ''):9}"
                  f" {r.get('confidence', 0):.2f}  {did:22} {r.get('heard', '')!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
