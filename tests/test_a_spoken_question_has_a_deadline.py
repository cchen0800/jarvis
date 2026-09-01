"""A spoken question gets one budget, not one per thing it tries.

The silent exam measured a single `/ask` taking **eleven minutes**. No stage
was broken: Burse answers in 8 seconds, the cold CLI in 7. Every stage simply
carried its own timeout and nothing added them up, so the worst case was
Burse 120 + the warm brain 75 + the cold CLI 75, and each of those is only the
cap on ONE call inside a stage that can make several.

An answer that arrives after a minute has already failed. Chris asked, waited,
and moved on. So the stages share one clock, and the last of the budget is
spent saying so out loud instead of arriving at nothing.

Observed 2026-09-01 in var/dev-server.log:

    00:22:41  POST /ask begins
    burse: rc=1 'GatewayClientRequestError: ... empty response'
    00:33:47  POST /ask HTTP/1.1" 200
"""
import time
import unittest
from unittest import mock

import server


class TheClockTests(unittest.TestCase):

    def test_a_stage_gets_the_smaller_of_what_it_wants_and_what_is_left(self):
        c = server._Clock(10.0)
        self.assertAlmostEqual(c.give(4.0), 4.0, places=1)
        self.assertAlmostEqual(c.give(30.0), 10.0, places=0)

    def test_a_stage_with_no_room_is_not_started(self):
        """The whole point. Two seconds cannot answer, and spending them only
        makes the honest reply later."""
        c = server._Clock(0.5)
        self.assertIsNone(c.give(75.0, floor=8.0))

    def test_the_floor_is_what_the_stage_needs_not_what_is_asked(self):
        c = server._Clock(10.0)
        self.assertIsNotNone(c.give(75.0, floor=8.0))
        self.assertIsNone(server._Clock(6.0).give(75.0, floor=8.0))

    def test_time_actually_runs_out(self):
        c = server._Clock(0.05)
        time.sleep(0.08)
        self.assertLess(c.left(), 0)
        self.assertIsNone(c.give(1.0))

    def test_the_trail_names_every_stage_and_its_share(self):
        """When an answer is slow this line is the diagnosis. Without it every
        investigation starts by guessing which stage ate the time."""
        c = server._Clock(10.0)
        c.mark("burse")
        c.mark("warm-brain")
        trail = c.trail()
        self.assertIn("burse", trail)
        self.assertIn("warm-brain", trail)
        self.assertEqual(trail.count("->"), 1)

    def test_a_route_that_tried_nothing_still_says_so(self):
        self.assertEqual(server._Clock(1.0).trail(), "nothing")


class TheWholeRouteIsCappedTests(unittest.TestCase):

    def test_the_stages_can_no_longer_outlast_the_deadline_together(self):
        """Burse alone was allowed 120s and the deadline is 60s."""
        self.assertLess(server.ASK_DEADLINE, server.BURSE_TIMEOUT
                        + server.ASK_STAGE_TIMEOUT * 2)

    def test_burse_is_handed_a_cap_rather_than_taking_its_own(self):
        import inspect
        sig = inspect.signature(server._ask_burse)
        self.assertIn("cap", sig.parameters)

    def _cap_given(self, **kwargs) -> float | None:
        """The suite runs in the dev profile, which refuses to reach the Mini
        at all. Turn that off here: this is about the cap, not the seal."""
        seen = {}

        def fake(cmd, timeout, cwd=None):
            seen["timeout"] = timeout
            raise RuntimeError("stop here")

        with mock.patch.object(server.devmode, "faking", return_value=False), \
             mock.patch.object(server.Path, "exists", return_value=True), \
             mock.patch.object(server, "_run_capped", side_effect=fake):
            server._ask_burse("hello", **kwargs)
        return seen.get("timeout")

    def test_a_cap_of_none_leaves_the_old_behaviour_alone(self):
        """Anything else calling _ask_burse keeps its own timeout."""
        self.assertEqual(self._cap_given(), server.BURSE_TIMEOUT)

    def test_a_cap_is_used_when_it_is_given(self):
        self.assertEqual(self._cap_given(cap=3.0), 3.0)

    def test_running_out_says_something_true_rather_than_nothing(self):
        self.assertIn("could not work that out", server.OUT_OF_TIME.lower())


if __name__ == "__main__":
    unittest.main()
