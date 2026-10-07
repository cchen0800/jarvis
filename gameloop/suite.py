#!/usr/bin/env python3
"""Run the unit tests of one checkout and say which of them failed.

    suite.py <worktree> <log>                    the first run: what fails today
    suite.py <worktree> <log> --baseline FILE    a later run, held against the first
    suite.py ... --pattern 'test_island*.py'     only the test files that match

It prints one line of JSON: {"ran": N, "failed": [...]}. With --baseline it
adds "new" (tests that fail now and passed in the first run, after each had
one more try alone) and "flaky" (tests that failed, then passed alone).

Exit 0 when the run finished and, against a baseline, nothing new fails and
no test went missing. Exit 1 otherwise.

The main branch has a test or two that fail on an untouched checkout, and a
worktree with no .env fails two more. So "all green" cannot be the rule. The
rule is: nothing fails that passed when the loop started.
"""
import json
import os
import re
import subprocess
import sys

HEAD = re.compile(r"^(FAIL|ERROR): (\S+) \(([^)]+)\)", re.M)


def test_id(name, where):
    """The dotted name that `python -m unittest` takes for one failed test."""
    if where.startswith("unittest.loader._FailedTest"):
        return name  # a module that did not load: its own dotted name
    return where if where.endswith("." + name) else f"{where}.{name}"


def run(work, args, log, seconds):
    env = dict(os.environ, JARVIS_PROFILE="dev")
    env.pop("HOMECTL_TOKEN", None)
    try:
        done = subprocess.run([os.path.join(work, ".venv/bin/python"), "-m", "unittest", *args],
                              cwd=work, env=env, capture_output=True, text=True, timeout=seconds)
        text = done.stdout + done.stderr
    except subprocess.TimeoutExpired as late:
        text = (late.stdout or b"").decode(errors="replace") + (late.stderr or b"").decode(errors="replace") \
            + f"\nTIMED OUT after {seconds} s\n"
    with open(log, "a") as out:
        out.write(text)
    ran = re.search(r"^Ran (\d+) tests?", text, re.M)
    failed = sorted({test_id(n, w) for _, n, w in HEAD.findall(text)})
    return (int(ran.group(1)) if ran else None), failed


def main():
    work, log = sys.argv[1], sys.argv[2]
    base = None
    if "--baseline" in sys.argv:
        base = json.load(open(sys.argv[sys.argv.index("--baseline") + 1]))
    pattern = sys.argv[sys.argv.index("--pattern") + 1] if "--pattern" in sys.argv else None
    open(log, "w").close()
    ran, failed = run(work, ["discover", "-s", "tests", "-t", ".", *(["-p", pattern] if pattern else [])], log, 1500)
    if ran is None:
        print(json.dumps({"ran": 0, "failed": ["the test run did not finish"]}))
        return 1
    out = {"ran": ran, "failed": failed}
    if base is None:
        print(json.dumps(out))
        return 0
    new, flaky = [], []
    for t in failed:
        if t in base["failed"]:
            continue
        again, still = run(work, [t], log, 300)
        (new if (again is None or still) else flaky).append(t)
    out.update(new=new, flaky=flaky)
    # Part of the tests cannot be held to the whole count.
    short = pattern is None and ran < base["ran"]
    if short:
        out["missing"] = base["ran"] - ran
    print(json.dumps(out))
    return 1 if (new or short) else 0


if __name__ == "__main__":
    sys.exit(main())
