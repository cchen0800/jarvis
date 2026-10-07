"""How a Smiski grows on Smiski Island: confidence steps, mood and trust over many days."""
from __future__ import annotations

import datetime as dt
import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import LA, started
from homectl import island

MONTH_STEPS = {28: 2, 56: 4, 84: 5, 112: 7, 140: 8}     # gameloop/BAR.md part 1


def on(n: int, hour: int) -> dt.datetime:
    """Hour `hour` of the n-th calendar day from 2026-10-09 (n = 0)."""
    return dt.datetime(2026, 10, 9, hour, tzinfo=LA) + dt.timedelta(days=n)


def play_daily(days: int, seed: int = 7, answer: bool = True) -> tuple[dict, dict]:
    """A Daily player who picks the fitting tone. Answers the island and the step after each story day."""
    isl, seen = started(seed), {}
    for n in range(days):
        day = isl["players"]["owner"]["day"]
        isl = island.act(isl, "owner", {"action": "read"}, on(n, 9))
        isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(day)["fits"]}, on(n, 9))
        if answer:
            isl = island.act(isl, "owner", {"action": "answer", "pick": island.ANSWERS[n % 3]}, on(n, 18))
            isl = island.act(isl, "owner", {"action": "sleep"}, on(n, 18))
        island.catch_up(isl, on(n + 1, 4))
        seen[day] = isl["players"]["owner"]["confidence"]
    return isl, seen


class Confidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.isl, cls.seen = play_daily(185)

    def test_a_new_smiski_hides(self):
        p = started()["players"]["owner"]
        self.assertEqual((p["confidence"], island.step_name(p)), (1, "Hides"))

    def test_the_steps_at_the_end_of_each_month(self):
        for day, step in MONTH_STEPS.items():
            self.assertLessEqual(abs(self.seen[day] - step), 1, (day, self.seen[day]))

    def test_step_ten_only_after_the_feast(self):
        self.assertTrue(all(step < 10 for day, step in self.seen.items() if day < 180))
        self.assertEqual(self.seen[180], 10)
        self.assertEqual(island.step_name(self.isl["players"]["owner"]), "Heart of the island")

    def test_no_step_ten_before_day_150(self):
        self.assertTrue(all(step < 10 for day, step in self.seen.items() if day < 150))

    def test_it_never_falls(self):
        steps = [self.seen[d] for d in sorted(self.seen)]
        self.assertEqual(steps, sorted(steps))
        self.assertEqual(steps[0], 1)

    def test_traits_hold_a_step_back(self):
        isl, seen = play_daily(60, answer=False)
        self.assertLess(seen[56], MONTH_STEPS[56])
        self.assertGreaterEqual(seen[56], 1)

    def test_a_missed_day_does_not_move_it(self):
        isl = self.isl
        p = isl["players"]["owner"]
        before = p["confidence"]
        island.catch_up(isl, on(190, 4))
        self.assertEqual(p["confidence"], before)
        self.assertGreater(p["away"], 0)


class MoodAndTrust(unittest.TestCase):
    def test_mood_runs_from_minus_two_to_two(self):
        for value, mood in ((0, -2), (19, -2), (20, -1), (39, -1), (40, 0), (59, 0), (60, 1), (79, 1), (80, 2), (100, 2)):
            self.assertEqual(island.mood_of({n: value for n in island.NEEDS_START}), mood, value)

    def test_trust_rises_with_each_day_played_and_never_falls_below_zero(self):
        isl, _ = play_daily(10)
        p = isl["players"]["owner"]
        self.assertEqual(p["trust"], 10 * island.TRUST_UP)
        island.catch_up(isl, on(40, 4))
        self.assertEqual(p["trust"], 0)


if __name__ == "__main__":
    unittest.main()
