"""A spoken command that missed the lanes runs once, not once per brain.

server.py asks Burse and the warm brain at the same time and speaks only
one answer (tests/test_the_two_brains_think_at_the_same_time.py). The words
were held back; the room commands were not. Both have the room's tools, so
"skip this song" or "feed TJ" ran twice: two skips, two feeds (2026-10-21
audit).

Now the brain holds every room command until server.py says which of the
two answers. Burse out: it runs. Burse answered: it is refused. No word in
time: refused, because twice is the worse fault. Reading files and the web
is not held: it changes nothing in the room.
"""
from __future__ import annotations

import asyncio
import io
import json
import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import brain
import server
from tests.test_the_two_brains_think_at_the_same_time import (FakeResponse,
                                                              FakeSpeaker)


def _hold(b: brain.Brain, tool: str = "mcp__home__music"):
    return b._hold_room_tools({"tool_name": tool}, "tool-1", None)


def _denied(out: dict) -> bool:
    return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"


class TheBrainHoldsItsCommandsTests(unittest.IsolatedAsyncioTestCase):

    async def test_an_unhedged_round_is_not_held(self) -> None:
        """The phone's own question, the morning brief: nobody else is
        answering them, so nothing waits."""
        b = brain.Brain()
        self.assertEqual(await _hold(b), {})

    async def test_burse_out_lets_it_run(self) -> None:
        b = brain.Brain()
        b.hedge = h = brain.Hedge()
        task = asyncio.create_task(_hold(b))
        await asyncio.sleep(0.05)
        self.assertFalse(task.done(), "the command ran before the word")
        h.decide(True)
        self.assertEqual(await asyncio.wait_for(task, 1), {})

    async def test_burse_answered_refuses_it(self) -> None:
        b = brain.Brain()
        b.hedge = h = brain.Hedge()
        task = asyncio.create_task(_hold(b))
        await asyncio.sleep(0.05)
        h.decide(False)
        out = await asyncio.wait_for(task, 1)
        self.assertTrue(_denied(out))
        self.assertIn("Burse", out["hookSpecificOutput"]["permissionDecisionReason"])

    async def test_no_word_in_time_refuses_it(self) -> None:
        b = brain.Brain()
        b.hedge = brain.Hedge()
        with mock.patch.object(brain, "HEDGE_HOLD_S", 0.05):
            out = await asyncio.wait_for(_hold(b), 1)
        self.assertTrue(_denied(out))

    async def test_the_first_word_stands(self) -> None:
        h = brain.Hedge()
        h.decide(False)
        h.decide(True)
        self.assertIs(h.go, False)

    async def test_a_word_before_the_question_is_kept(self) -> None:
        """Burse is out at once when he is not installed, so the word can
        reach the brain before the question does."""
        brain.decide("early", True)
        self.addCleanup(brain.HEDGES.pop, "early", None)
        self.assertIs(brain.open_hedge("early").go, True)

    async def test_the_round_carries_its_hedge_and_lets_go_of_it(self) -> None:
        b = brain.Brain()
        seen = []

        class Client:
            async def query(self, text):
                seen.append(b.hedge)

            async def receive_response(self):
                return
                yield

        async def ensure() -> None:
            b.client = Client()

        b._ensure = ensure
        h = brain.Hedge()
        await b.ask("skip this song", hedge=h)
        self.assertIs(seen[0], h)
        self.assertIsNone(b.hedge)

    async def test_the_hedges_do_not_pile_up(self) -> None:
        for i in range(brain.HEDGES_KEEP + 10):
            brain.open_hedge(f"pile-{i}")
        self.addCleanup(lambda: [brain.HEDGES.pop(k) for k in list(brain.HEDGES)
                                 if k.startswith("pile-")])
        self.assertLessEqual(len(brain.HEDGES), brain.HEDGES_KEEP)


class OnlyTheRoomsToolsWaitTests(unittest.TestCase):

    def test_the_voice_session_holds_the_home_tools(self) -> None:
        opts = brain.Brain()._options()
        (matcher,) = opts.hooks["PreToolUse"]
        self.assertEqual(matcher.matcher, "mcp__home__.*")
        self.assertGreater(matcher.timeout, brain.HEDGE_HOLD_S,
                           "a hook the CLI times out is skipped, and the "
                           "command would run after all")

    def test_background_work_is_never_held(self) -> None:
        """A voice round's word must not hold the brief's file reads."""
        self.assertFalse(getattr(brain._options(), "hooks", None))
        self.assertFalse(getattr(brain._options(tools=False, hold=lambda *a: {}),
                                 "hooks", None))


class TheWordReachesTheBrainTests(unittest.TestCase):

    class _Handler(brain.Handler):
        def __init__(self, body: dict) -> None:   # noqa: D107
            raw = json.dumps(body).encode()
            self.path = "/hedge"
            self.headers = {"Content-Length": str(len(raw))}
            self.rfile = io.BytesIO(raw)
            self.sent: tuple | None = None

        def _send(self, code: int, payload: dict) -> None:
            self.sent = (code, payload)

    def test_the_word_is_filed_under_its_id(self) -> None:
        self.addCleanup(brain.HEDGES.pop, "q1", None)
        with mock.patch.object(brain, "LOOP", None):
            h = self._Handler({"id": "q1", "go": True})
            h.do_POST()
        self.assertEqual(h.sent[0], 200)
        self.assertIs(brain.HEDGES["q1"].go, True)

    def test_a_word_with_no_id_is_refused(self) -> None:
        h = self._Handler({"go": True})
        h.do_POST()
        self.assertEqual(h.sent[0], 400)


class TheServerGivesTheWordTests(unittest.TestCase):

    def setUp(self) -> None:
        FakeSpeaker.made = []
        self.words: list[tuple[str, bool]] = []
        self.bodies: list[dict] = []
        for target, kw in ((server, "_schedule_room_snapshot_refresh"),
                           (server, "_room_snapshot"),
                           (server, "_screen_line")):
            p = mock.patch.object(target, kw, return_value="")
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(server.speech, "SentenceSpeaker", FakeSpeaker),
                  mock.patch.object(server.speech, "say", return_value={"ok": True}),
                  mock.patch.object(server, "_brain_word",
                                    side_effect=lambda hid, go: self.words.append((hid, go)))):
            p.start()
            self.addCleanup(p.stop)

    def _route(self, burse: str | None) -> dict:
        response = FakeResponse(["Skipped."], final="Skipped.", per_line_s=0.02)

        def urlopen(req, timeout=None):
            self.bodies.append(json.loads(req.data))
            return response

        def ask_burse(question, cap=None):
            time.sleep(0.1)
            return burse

        with mock.patch.object(server, "_ask_burse", side_effect=ask_burse), \
             mock.patch.object(server.urllib.request, "urlopen", side_effect=urlopen):
            return server._ask_route("make it feel like a rainy evening in here", speak=True)

    def test_burse_answered_so_the_brain_may_not_act(self) -> None:
        out = self._route("Skipped it.")
        self.assertEqual(out["source"], "burse")
        self.assertEqual(self.words, [(self.bodies[0]["hedge"], False)])

    def test_burse_out_so_the_brain_acts_once(self) -> None:
        out = self._route(None)
        self.assertEqual(out["source"], "warm-brain")
        self.assertEqual(self.words, [(self.bodies[0]["hedge"], True)],
                         "one word, and closing the stream sends no second one")

    def test_every_question_has_its_own_hedge(self) -> None:
        self._route(None)
        self._route(None)
        self.assertNotEqual(self.bodies[0]["hedge"], self.bodies[1]["hedge"])


if __name__ == "__main__":
    unittest.main()
