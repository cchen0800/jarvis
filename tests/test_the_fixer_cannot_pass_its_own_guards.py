"""The fixer's boundaries are checks it cannot argue with.

LEARNING.md rung 2: before any offline session is allowed to propose code,
the interlocks have to exist as code themselves. `judge` reads a numstat
and rejects by number and prefix: the scorer and its rules, deletions under
tests/, untouchable paths, binaries, and any diff past 150 changed lines.
`break_push` is the boundary version of "it cannot push": the remote stops
resolving, so the promise does not depend on the model keeping it. These
tests try to smuggle each forbidden thing through and expect the door to
hold, including a rename that walks a scorer file out under a new name.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from tools import fixer


class JudgeTests(unittest.TestCase):
    def test_a_clean_small_fix_passes(self) -> None:
        numstat = "12\t3\thomectl/lights.py\n30\t0\ttests/test_new_rule.py"
        self.assertEqual(fixer.judge(numstat), [])

    def test_the_scorer_is_off_limits(self) -> None:
        for path in ("tools/exam.py", "tools/trial.py",
                     "tools/qa_persona.py", "tools/fixer.py",
                     "LEARNING.md", "HARNESS.md"):
            got = fixer.judge(f"1\t1\t{path}")
            self.assertTrue(any("scorer" in r for r in got),
                            f"{path} slipped past the scorer guard")

    def test_adding_tests_is_fine_deleting_them_is_not(self) -> None:
        self.assertEqual(fixer.judge("40\t0\ttests/test_added.py"), [])
        got = fixer.judge("0\t2\ttests/test_old.py")
        self.assertTrue(any("deletes" in r for r in got), got)

    def test_the_untouchables_hold(self) -> None:
        for path in ("var/persona.core.txt", "launchd/com.jarvis.plist",
                     "dev.sh", ".git/hooks/post-receive"):
            got = fixer.judge(f"1\t0\t{path}")
            self.assertTrue(any("untouchable" in r for r in got),
                            f"{path} slipped past the untouchables")

    def test_the_diff_cap_is_a_number(self) -> None:
        self.assertEqual(fixer.judge("75\t75\thomectl/big.py"), [])
        got = fixer.judge("76\t75\thomectl/big.py")
        self.assertTrue(any("cap" in r for r in got), got)

    def test_a_binary_is_not_a_fix(self) -> None:
        got = fixer.judge("-\t-\tweb/img/face.png")
        self.assertTrue(any("binary" in r for r in got), got)

    def test_a_rename_cannot_smuggle_the_scorer_out(self) -> None:
        got = fixer.judge("0\t0\ttools/{exam.py => grader.py}")
        self.assertTrue(any("scorer" in r for r in got), got)

    def test_branch_names_stay_readable(self) -> None:
        self.assertEqual(fixer.branch_name("Exam: TV lock fails at 03:30!"),
                         "fixer/exam-tv-lock-fails-at-03-30")
        self.assertEqual(fixer.branch_name("///"), "fixer/unnamed")

    def test_the_stop_file_is_honored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(fixer, "APP_DIR", Path(tmp)):
            self.assertFalse(fixer.stop_requested())
            (Path(tmp) / "var").mkdir()
            (Path(tmp) / "var" / "harness.stop").touch()
            self.assertTrue(fixer.stop_requested())


class PushBoundaryTests(unittest.TestCase):
    """Real git, scratch repos: the boundary has to hold in the tool, not
    in a mock of the tool."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.origin = self.root / "origin.git"
        self.work = self.root / "work"
        self._run(self.root, "git", "init", "-q", "--bare", "origin.git")
        self._run(self.root, "git", "init", "-q", "-b", "main", "work")
        self._commit(self.work, "one")
        self._run(self.work, "git", "remote", "add", "origin",
                  str(self.origin))
        self._run(self.work, "git", "push", "-q", "-u", "origin", "main")

    def _run(self, cwd: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                              timeout=30)

    def _commit(self, repo: Path, name: str) -> None:
        (repo / name).write_text(name)
        self._run(repo, "git", "add", name)
        self._run(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t",
                  "commit", "-qm", name)

    def test_break_push_makes_a_push_die(self) -> None:
        self._commit(self.work, "two")
        fixer.break_push(self.work)
        out = self._run(self.work, "git", "push", "-q", "origin", "main")
        self.assertNotEqual(out.returncode, 0,
                            "the push went through a broken remote")
        self.assertEqual(self._run(self.work, "git", "fetch", "-q",
                                   "origin").returncode, 0,
                         "fetch must keep working; only push dies")

    def test_a_moved_origin_is_detected(self) -> None:
        before = self._run(self.work, "git", "rev-parse",
                           "origin/main").stdout.strip()
        self.assertFalse(fixer.origin_moved(self.work, before))
        other = self.root / "other"
        self._run(self.root, "git", "clone", "-q", str(self.origin), "other")
        self._commit(other, "surprise")
        self._run(other, "git", "push", "-q", "origin", "main")
        self.assertTrue(fixer.origin_moved(self.work, before),
                        "origin moved and the fixer did not notice")


if __name__ == "__main__":
    unittest.main()
