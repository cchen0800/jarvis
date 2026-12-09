"""A timing test steps aside when this machine cannot keep time, and only then.

The night of 2026-12-09: the laptop woke a 10 ms sleep about 70 ms late, so
every lamp test that times a bulb's wake read red on code that had not
changed, and the gate threw away every session's work. support.py now asks
the clock first. These tests hold both halves: a stretched clock skips, an
honest one runs the test as before.
"""
from __future__ import annotations

import unittest
from unittest import mock

from . import support


class TheClockCheckTests(unittest.TestCase):

    def test_a_late_clock_skips_and_says_how_late(self) -> None:
        with mock.patch.object(support, "sleep_lateness", return_value=0.07):
            with self.assertRaises(unittest.SkipTest) as caught:
                support.skip_if_the_clock_stretches(self)
        self.assertIn("70 ms late", str(caught.exception))

    def test_an_honest_clock_runs_the_test(self) -> None:
        with mock.patch.object(support, "sleep_lateness", return_value=0.001):
            support.skip_if_the_clock_stretches(self)  # no SkipTest

    def test_the_bar_is_wider_than_a_busy_moment(self) -> None:
        """A healthy Mac wakes a 10 ms sleep within a millisecond or two.
        The bar sits well above that, and well under what tonight measured."""
        self.assertGreater(support.STRETCHED_IF_LATE_S, 0.004)
        self.assertLess(support.STRETCHED_IF_LATE_S, 0.05)

    def test_the_lateness_is_measured_not_guessed(self) -> None:
        late = support.sleep_lateness()
        self.assertGreater(late, -0.002)
        self.assertLess(late, 5.0)


if __name__ == "__main__":
    unittest.main()
