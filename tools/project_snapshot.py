#!/usr/bin/env python3
"""Write down what this checkout is doing, for "where was I?".

Runs as a Claude Code Stop hook on the laptop (see README, "Where he left
off"): Claude Code hands the hook a JSON line on stdin with `cwd`, and this
records the branch, the uncommitted files, the recent commits and the open
session's title into `~/context/jarvis/projects/<slug>/snapshot.<host>.json`,
which Syncthing carries to the Mini. Seconds later the bedroom can answer.

It must never get in the way: no output on success, exit 0 on any failure,
under a second. A hook that can fail a turn is a hook Chris will remove.

Install (once, on the laptop), in ~/.claude/settings.json:

    "hooks": {"Stop": [{"hooks": [{"type": "command",
              "command": "python3 ~/dev/by-domain/personal/jarvis/tools/project_snapshot.py"}]}]}

By hand: `python3 tools/project_snapshot.py [path]`.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main() -> int:
    here = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(here))
    cwd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not cwd and not sys.stdin.isatty():
        try:
            data = json.loads(sys.stdin.read() or "{}")
            cwd = data.get("cwd") or ""
        except Exception:
            cwd = ""
    cwd = cwd or os.getcwd()
    try:
        from homectl import projects
        projects.scan()
        projects.snapshot(cwd)
    except Exception as e:
        # Say why in the hook log, never on the user's screen.
        print(f"project_snapshot: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
