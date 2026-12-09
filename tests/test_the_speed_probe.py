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

    def test_the_video_keys_show_the_shape_of_the_minis_table(self):
        # Night 2026-12-09, PROBE-01: the video keys run the real
        # tvos/media.js and the living room's own loop. A key that names what
        # the page will show answers soon after a page that lands in 50 ms; a
        # key that names nothing waits the flat 0.35 s beat, as every video
        # key did on the Mini (near 400 ms) before SP-02.
        import shutil
        if not shutil.which("node"):
            self.skipTest("no node on this machine")
        rows = {r["press"]: r for r in speed_probe.probe_media(runs=3)}
        for key in ("media:comments", "media:save", "media:back", "media:forward", "media:toggle",
                    "media:forward music"):
            row = rows[key]
            self.assertEqual((row["room"], row["n"], row["ok"]), ("living", 3, 3), key)
            self.assertTrue(row["want"], f"{key}: the real press names what to wait for")
            self.assertGreaterEqual(row["median"], 50, f"{key}: not before the page lands")
            self.assertLess(row["median"], 200, f"{key}: answered when the page shows it")
        # A Play on a song that already plays names nothing to wait for.
        beat = rows["media:play music"]
        self.assertIsNone(beat["want"])
        self.assertGreaterEqual(beat["median"], 350, "no want keeps the old beat")


if __name__ == "__main__":
    unittest.main()
