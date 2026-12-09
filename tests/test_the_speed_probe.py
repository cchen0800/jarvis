"""The speed probe times the real press code against a pretend TV that waits.

Chris, 2026-12-08: "i want apps and webpages to load with almost no time
needed." Each speed fix names its time before and after, and both come from
tools/speed_probe.py, so every fix is measured the same way.

These tests hold what would make its numbers lie:

- a pretend TV that answers at once reads 0 ms for every press, so the TV
  off must take at least as long as the panel takes to go dark;
- the probe must run the real press code, so a TV that never goes dark
  still ends as "did not turn off";
- it must never reach a real TV: no adb is started.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tools import speed_probe

# The pretend TV's waits shrink 50 times, and the probe scales the times back.
SCALE = 0.02


class TheSpeedProbe(unittest.TestCase):
    def test_tv_off_takes_as_long_as_the_panel_takes_to_go_dark(self):
        with patch("subprocess.run", side_effect=AssertionError("a real adb")):
            rows = {r["press"]: r for r in speed_probe.probe(runs=5, scale=SCALE)}
        off, inp = rows["tv:off"], rows["tv:input"]
        self.assertEqual((off["room"], off["n"], off["ok"]), ("living", 5, 5))
        self.assertGreaterEqual(off["median"], speed_probe.DARK_AFTER_S[0] * 1000)
        self.assertEqual((inp["n"], inp["ok"]), (5, 5))
        self.assertGreaterEqual(inp["median"], speed_probe.MOVE_S[0] * 1000)

    def test_a_tv_that_never_goes_dark_says_it_did_not_turn_off(self):
        stays_lit = lambda self, names: True  # the sleep key goes nowhere
        with patch.object(speed_probe.TimedTv, "key", stays_lit):
            rows = {r["press"]: r for r in speed_probe.probe(runs=1, scale=SCALE)}
        self.assertEqual(rows["tv:off"]["ok"], 0)


if __name__ == "__main__":
    unittest.main()
