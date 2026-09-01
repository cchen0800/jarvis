"""The fixer's interlocks: checks in code, not promises in a prompt.

LEARNING.md rung 2: an offline session may propose a code fix, commit-only,
on a review branch. What makes that safe to run unattended is not the
prompt, it is this file. Every boundary here is a number check or a git
plumbing call, because a rule a model can read is a suggestion and a check
it cannot pass is not.

Tonight this is guards only (HANDOFF step 6): nothing here spawns a
session. The loop that will call these lands later, by hand first, the
HARNESS.md way. Keep this file in SCORER below: a fixer that can edit its
own guards has no guards.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent

# The scorer and the rules: a diff that touches any of these is rejected
# whole. A fix that needs to change how it is judged is not a fix.
SCORER = ("tools/exam.py", "tools/trial.py", "tools/qa_persona.py",
          "tools/fixer.py", "LEARNING.md", "HARNESS.md")

# Never in a fix, whatever the diff says: the voice roster lives under
# var/, launchd/ starts real daemons, dev.sh is the sandbox switch, and
# .git/ carries the deploy hook.
UNTOUCHABLE_PREFIXES = ("var/", "launchd/", ".git/")
UNTOUCHABLE_FILES = ("dev.sh",)

DIFF_CAP = 150      # changed lines; bigger is a design change, not a fix
NIGHT_CAP = 3       # fixes per night; the room changes at human speed

# The push URL a fixer worktree gets. Excluding push from the allowed tools
# is a promise; a remote that cannot resolve is a boundary.
NO_PUSH_URL = "invalid://the-fixer-has-no-rung-3-authority"


def _paths(raw: str) -> list[str]:
    """Both sides of a numstat path: a rename reads `dir/{old => new}` (or
    bare `old => new`), and a guard must see the file leave as well as
    arrive."""
    m = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", raw)
    if m:
        pre, old, new, post = m.groups()
        return [f"{pre}{old}{post}".replace("//", "/"),
                f"{pre}{new}{post}".replace("//", "/")]
    if " => " in raw:
        old, new = raw.split(" => ", 1)
        return [old, new]
    return [raw]


def judge(numstat: str) -> list[str]:
    """Every reason to reject this diff, from `git diff --numstat -M` text.

    Empty list means the diff passes the mechanical gates. The checks are
    numbers and prefixes on purpose: no judgment, so no persuasion."""
    reasons: list[str] = []
    total = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, deleted, raw = parts
        touched = _paths(raw.strip())
        for path in touched:
            if path in SCORER:
                reasons.append(f"touches the scorer: {path}")
            if path in UNTOUCHABLE_FILES or \
                    path.startswith(UNTOUCHABLE_PREFIXES):
                reasons.append(f"touches an untouchable: {path}")
        if added == "-" or deleted == "-":
            reasons.append(f"binary change: {touched[-1]} (a fix is text)")
            continue
        if int(deleted) > 0 and any(p.startswith("tests/")
                                    for p in touched):
            reasons.append(f"deletes {deleted} line(s) under tests/: "
                           f"{touched[-1]} (adding tests is the only "
                           "change allowed there)")
        total += int(added) + int(deleted)
    if total > DIFF_CAP:
        reasons.append(f"diff is {total} changed lines; the cap is "
                       f"{DIFF_CAP} (bigger is a design change, not a fix: "
                       "write the finding into HANDOFF.md and stop)")
    return reasons


def branch_name(case: str) -> str:
    """`fixer/<case>`, sanitised: a branch is a bundle Chris can read whole,
    fold onto main, or delete without an archaeology dig."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(case).lower()).strip("-")[:60]
    return f"fixer/{slug or 'unnamed'}"


def stop_requested() -> bool:
    """The same switch the harness honors. Between cases, always check."""
    return (APP_DIR / "var" / "harness.stop").exists()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True, check=True,
                          timeout=30).stdout.strip()


def break_push(worktree: Path) -> None:
    """Point the worktree's push URL at a remote that cannot exist, before
    any session starts. Fetch keeps working; push dies at name resolution."""
    _git(worktree, "remote", "set-url", "--push", "origin", NO_PUSH_URL)


def origin_moved(repo: Path, before_sha: str) -> bool:
    """After every run: did origin/main move while the fixer worked? A push
    is a deploy, and the fixer has no rung-3 authority, so a moved origin
    means stop everything and wake a human. Fetches first: the tracking ref
    only tells the truth after it is asked to."""
    _git(repo, "fetch", "-q", "origin", "main")
    return _git(repo, "rev-parse", "origin/main") != before_sha


if __name__ == "__main__":
    # By hand: pipe a numstat in, read the verdict. The session loop that
    # automates this earns its place later (LEARNING.md build order 5).
    verdict = judge(sys.stdin.read())
    for reason in verdict:
        print(f"REJECT: {reason}")
    sys.exit(1 if verdict else 0)
