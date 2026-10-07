#!/usr/bin/env python3
"""The story check: part 2 of gameloop/BAR.md, run by the gate.

Checks the cast, the places (each node is in NODES of design/village/plan.js)
and every written week in design/village/story/. Prints each fault on a line
of its own and exits 1, or prints what it checked and exits 0. The rules of
a good line live in homectl/island_story.py.

    .venv/bin/python tools/island_story_check.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homectl import island_story  # noqa: E402


def main() -> int:
    result = island_story.check()
    for f in result["faults"]:
        print(f)
    if result["faults"]:
        print(f"story check: {len(result['faults'])} faults")
        return 1
    if not result["weeks"]:
        print("story check: no week is written yet; the cast, the places and the plan pass")
    else:
        weeks = ", ".join(str(w) for w in result["weeks"])
        print(f"story check: weeks {weeks} pass ({result['days']} days)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
