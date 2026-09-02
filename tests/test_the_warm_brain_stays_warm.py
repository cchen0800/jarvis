"""The warm brain was only warm if Chris had spoken in the last half hour.

Two things kept throwing its session away, and the session is the entire
reason the daemon exists: it holds one live Claude connection so a spoken
question skips the CLI boot and the MCP spawn.

**A push killed it.** The hook restarted the brain on any change under
`homectl/`. Measured 2026-09-02 over the last 60 commits: 37 of them
restarted the brain, and 28 of those touched only `homectl/` -- library code
this daemon never imports. What does run it is the `mcp_server.py` child the
session spawns, and rebuilding the SESSION respawns that child with the new
code. So the hook asks for a rebuild now and the process lives.

**And an idle spell was paid for by whoever asked next.** `_ensure` recycled
lazily, so the cost landed on the first question after a long quiet -- which
in a bedroom is nearly every question. A keeper rebuilds a stale session
while nobody is waiting on one.

The guard that matters is `turns > 0` on the idle rule. Without it a quiet
night would spawn a `claude` every half hour for ever, because a freshly
built session is instantly idle again. A session that has answered nothing is
already what a rebuild would produce.
"""
from __future__ import annotations

import asyncio
import time
import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
import brain


class _Handler(brain.Handler):
    """The POST router with no socket under it. Only /recycle is reachable
    without one, which is the point: it must answer without touching the
    session or the event loop."""

    def __init__(self, path: str) -> None:      # noqa: D107  (no super().__init__)
        self.path = path
        self.sent: tuple | None = None

    def _send(self, code: int, payload: dict) -> None:
        self.sent = (code, payload)


class WhenASessionShouldBeThrownAwayTests(unittest.TestCase):

    def setUp(self) -> None:
        self.b = brain.Brain()
        self.b.client = object()
        self.b.last_used = time.time()
        self.b.turns = 1

    def test_no_session_is_stale(self) -> None:
        self.b.client = None
        self.assertTrue(self.b.stale())

    def test_a_fresh_used_session_is_not(self) -> None:
        self.assertFalse(self.b.stale())

    def test_a_long_thread_is(self) -> None:
        self.b.turns = brain.MAX_TURNS
        self.assertTrue(self.b.stale())

    def test_an_idle_one_is(self) -> None:
        self.b.last_used = time.time() - brain.IDLE_RESET_S - 1
        self.assertTrue(self.b.stale())

    def test_an_idle_one_that_answered_nothing_is_not(self) -> None:
        """The guard that stops a quiet night rebuilding twice an hour for
        ever: a session nobody has used IS what a rebuild would produce."""
        self.b.turns = 0
        self.b.last_used = time.time() - brain.IDLE_RESET_S * 10
        self.assertFalse(self.b.stale())

    def test_being_asked_makes_it_stale(self) -> None:
        self.b.recycle_wanted = True
        self.assertTrue(self.b.stale())


class TheDeployAsksInsteadOfKillingTests(unittest.TestCase):

    def setUp(self) -> None:
        self.before = brain.BRAIN.recycle_wanted
        self.addCleanup(setattr, brain.BRAIN, "recycle_wanted", self.before)

    def test_recycle_marks_the_session_and_answers_at_once(self) -> None:
        """The push must not wait on a Claude connect. Marked here, rebuilt
        by the keeper."""
        brain.BRAIN.recycle_wanted = False
        h = _Handler("/recycle")
        h.do_POST()
        self.assertEqual(h.sent[0], 200)
        self.assertTrue(h.sent[1].get("recycling"))
        self.assertTrue(brain.BRAIN.recycle_wanted)

    def test_an_unknown_path_is_still_a_404(self) -> None:
        h = _Handler("/nonsense")
        h.do_POST()
        self.assertEqual(h.sent[0], 404)


class TheHookKeepsTheProcessTests(unittest.TestCase):
    """The other half of the fix lives in the deploy hook, which is shell and
    runs on the Mini, so this reads it rather than executing it."""

    def _hook(self) -> str:
        return (Path(brain.__file__).parent / "tools" / "post-receive").read_text()

    def test_a_library_change_no_longer_restarts_the_brain(self) -> None:
        hook = self._hook()
        line = next(l for l in hook.splitlines()
                    if l.startswith("needs '^homectl/'"))
        self.assertNotIn("jarvis-brain", line,
                         "a homectl change still SIGTERMs the warm session")

    def test_it_asks_for_a_recycle_instead(self) -> None:
        self.assertIn("/recycle", self._hook())

    def test_its_own_code_still_restarts_it(self) -> None:
        hook = self._hook()
        self.assertIn("needs '^brain\\.py'", hook)
        self.assertRegex(hook, r"needs '\^brain\\\.py'\s+&& restart\+=\("
                               r"com\.chris\.jarvis-brain\)")

    def test_new_packages_still_restart_it(self) -> None:
        """A recycle cannot import a wheel that was not there at boot."""
        line = next(l for l in self._hook().splitlines()
                    if l.startswith("needs '^requirements"))
        self.assertIn("jarvis-brain", line)

    def test_a_brain_that_does_not_answer_is_restarted(self) -> None:
        """Stale tools that look healthy are worse than a cold start."""
        hook = self._hook()
        self.assertIn("did not answer /recycle; restarting it instead", hook)


class TheKeeperTests(unittest.IsolatedAsyncioTestCase):

    def _brain(self) -> tuple:
        """A brain whose rebuild is counted, installed as the module's own,
        with the keeper's tick turned down to test speed."""
        b = brain.Brain()
        b.client = object()
        rebuilt: list[bool] = []

        async def ensure() -> None:
            rebuilt.append(True)
            b.recycle_wanted = False
            b.turns = 0
            b.last_used = time.time()

        b._ensure = ensure
        real_brain, brain.BRAIN = brain.BRAIN, b
        self.addCleanup(setattr, brain, "BRAIN", real_brain)
        real_tick, brain.KEEPER_TICK_S = brain.KEEPER_TICK_S, 0.01
        self.addCleanup(setattr, brain, "KEEPER_TICK_S", real_tick)
        return b, rebuilt

    async def _run_keeper(self, seconds: float, until=None) -> None:
        task = asyncio.create_task(brain.keeper())
        self.addCleanup(task.cancel)
        waited = 0.0
        while waited < seconds:
            if until and until():
                break
            await asyncio.sleep(0.02)
            waited += 0.02
        task.cancel()

    async def test_it_rebuilds_a_stale_session(self) -> None:
        b, rebuilt = self._brain()
        b.recycle_wanted = True
        await self._run_keeper(1.0, until=lambda: bool(rebuilt))
        self.assertTrue(rebuilt, "the keeper never re-warmed a stale session")
        self.assertFalse(b.lock.locked(), "the keeper kept the lock")

    async def test_it_leaves_a_session_that_is_answering_alone(self) -> None:
        """Never rebuild under a question in flight, however stale."""
        b, rebuilt = self._brain()
        b.recycle_wanted = True
        async with b.lock:
            await self._run_keeper(0.3)
        self.assertEqual(rebuilt, [],
                         "the keeper rebuilt a session mid-answer")

    async def test_it_leaves_a_warm_one_alone(self) -> None:
        b, rebuilt = self._brain()
        b.turns, b.last_used = 3, time.time()
        await self._run_keeper(0.3)
        self.assertEqual(rebuilt, [])

    async def test_a_quiet_night_rebuilds_once_not_for_ever(self) -> None:
        """The whole reason `stale` asks about turns. An idle session is
        rebuilt, and the rebuilt one has answered nothing, so it stays."""
        b, rebuilt = self._brain()
        b.turns, b.last_used = 5, time.time() - brain.IDLE_RESET_S - 1
        await self._run_keeper(0.4)
        self.assertEqual(len(rebuilt), 1, f"rebuilt {len(rebuilt)} times")


if __name__ == "__main__":
    unittest.main()
