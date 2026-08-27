#!/usr/bin/env python3
"""Run Jarvis's safe component contracts; real-room acceptance lives in QA.md."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pattern", default="test_*.py",
                        help="unittest discovery pattern (default: test_*.py)")
    args = parser.parse_args()

    env = dict(os.environ)
    env["JARVIS_PROFILE"] = "dev"
    print("Jarvis QA: simulated room only; real lights, TV, and music are blocked.")
    return subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests",
         "-p", args.pattern, "-v"], cwd=ROOT, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
