"""A timeout must end the work, not just stop waiting for it.

An `ssh mac-mini burse ...` started by a voice question was found still
running **thirty minutes** later, under a sixty second cap, with the room
blocked on its output the whole time. Two things were wrong and both are
fixed here:

  * ssh had no ConnectTimeout and no keepalive, so a half-open route (this
    house advertises IPv6 with no route to it) parks it forever rather than
    failing.
  * `subprocess.run` kills only the process it started. Anything that process
    forked keeps the pipe open, and the read the timeout was supposed to
    interrupt goes on waiting on a grandchild nobody is watching.

So the room starts every outside command in its own process group and kills
the group. Chris waiting half an hour for a light is the same as Chris getting
no answer, except it also blocks the next question.
"""
import subprocess
import time
import unittest
from pathlib import Path

import server


class TheGroupDiesWithTheCapTests(unittest.TestCase):

    def test_a_normal_command_still_just_works(self):
        out = server._run_capped(["/bin/echo", "hello"], 10)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout.strip(), "hello")

    def test_stderr_and_the_return_code_survive(self):
        out = server._run_capped(
            ["/bin/sh", "-c", "echo bad >&2; exit 3"], 10)
        self.assertEqual(out.returncode, 3)
        self.assertIn("bad", out.stderr)

    def test_a_forked_grandchild_does_not_outlive_the_cap(self):
        """The exact shape that leaked: a wrapper that forks, and a child that
        holds the pipe open long after the parent is gone."""
        stamp = Path("/tmp") / f"jarvis-cap-{int(time.time() * 1000)}"
        started = time.perf_counter()
        with self.assertRaises(subprocess.TimeoutExpired):
            server._run_capped(
                ["/bin/sh", "-c",
                 f"(sleep 30; touch {stamp}) & wait"], 1.0)
        self.assertLess(time.perf_counter() - started, 8,
                        "the cap did not end the wait")
        time.sleep(0.4)
        self.assertFalse(stamp.exists(), "the grandchild was still running")

    def test_the_cap_is_measured_in_seconds_not_hope(self):
        started = time.perf_counter()
        with self.assertRaises(subprocess.TimeoutExpired):
            server._run_capped(["/bin/sleep", "30"], 0.5)
        self.assertLess(time.perf_counter() - started, 5)


class TheWrapperGivesUpOnAStalledLinkTests(unittest.TestCase):
    """The other half. Without these, ssh itself never returns."""

    def setUp(self):
        self.text = (Path(__file__).resolve().parent.parent
                     / "tools" / "burse").read_text()

    def test_it_bounds_the_handshake(self):
        self.assertIn("ConnectTimeout", self.text)

    def test_it_bounds_a_session_that_goes_quiet(self):
        self.assertIn("ServerAliveInterval", self.text)
        self.assertIn("ServerAliveCountMax", self.text)

    def test_every_way_in_uses_them(self):
        """Four exec lines. One left bare is one that can still hang."""
        self.assertNotIn("exec ssh ", self.text)
        self.assertEqual(self.text.count('exec "${SSH[@]}"'), 4)


if __name__ == "__main__":
    unittest.main()
