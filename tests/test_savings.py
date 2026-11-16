"""When would a TV go off to save power? Watching only.

Chris, 2026-11-14: TVs on only when people are home. The rule writes down
when it would turn a TV off, and never does.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import savings

SAVER = {"idle": False, "why": "the screensaver is up"}
PLAYING = {"idle": False, "why": "a video plays"}
DARK = {"idle": False, "why": "the TV is off"}
ON_JARVIS = {"stray": False, "why": "on Jarvis"}


def at(hour: int, minute: int = 0) -> float:
    return datetime(2026, 11, 14, hour, minute).timestamp()


class Room:
    def __init__(self):
        self.living, self.bedroom, self.saver, self.home = DARK, DARK, False, True
        self.home_quiet = None


class Watch(unittest.TestCase):
    def setUp(self):
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        self.room = Room()
        self.now = at(15)
        self.w = savings.Watch(living=lambda: self.room.living, bedroom=lambda: self.room.bedroom,
                               bedroom_saver=lambda: self.room.saver, home=lambda: self.room.home,
                               bedroom_home_quiet=lambda: self.room.home_quiet,
                               clock=lambda: self.now, log=Path(self.files.name) / "s.jsonl")
        self.w.started -= savings.WARMUP_S

    def run_for(self, minutes: int) -> dict:
        out = {}
        for _ in range(minutes):
            out = self.w.tick()
            self.now += 60
        return out

    def test_away_and_screensaver_for_15_min_would_go_off(self):
        self.room.living, self.room.home = SAVER, False
        self.assertFalse(self.run_for(15)["living"]["would_off"])
        got = self.run_for(1)["living"]
        self.assertTrue(got["would_off"])
        self.assertEqual(got["because"], "nobody is home")

    def test_home_in_the_day_stays_on(self):
        self.room.living, self.room.home = SAVER, True
        self.assertFalse(self.run_for(60)["living"]["would_off"])

    def test_a_playing_video_is_never_off_even_away(self):
        self.room.living, self.room.home = PLAYING, False
        self.assertFalse(self.run_for(60)["living"]["would_off"])

    def test_living_room_goes_off_at_night_when_home(self):
        self.now = at(1, 0)
        self.w.started = self.now - savings.WARMUP_S
        self.room.living, self.room.home = SAVER, True
        got = self.run_for(16)["living"]
        self.assertTrue(got["would_off"])
        self.assertEqual(got["because"], "night")

    def test_bedroom_has_no_night_window(self):
        self.now = at(2, 0)
        self.w.started = self.now - savings.WARMUP_S
        self.room.bedroom, self.room.saver, self.room.home = ON_JARVIS, True, True
        self.assertFalse(self.run_for(60)["bedroom"]["would_off"])

    def test_bedroom_screensaver_away_would_go_off(self):
        self.room.bedroom, self.room.saver, self.room.home = ON_JARVIS, True, False
        self.assertTrue(self.run_for(16)["bedroom"]["would_off"])

    def test_bedroom_in_use_on_jarvis_is_not_unused(self):
        self.room.bedroom, self.room.saver, self.room.home = ON_JARVIS, False, False
        got = self.run_for(30)["bedroom"]
        self.assertFalse(got["unused"])
        self.assertFalse(got["would_off"])

    def test_bedroom_home_with_no_press_is_unused(self):
        self.room.bedroom, self.room.home = ON_JARVIS, False
        self.room.home_quiet = savings.HOME_IDLE_S
        got = self.run_for(16)["bedroom"]
        self.assertTrue(got["unused"])
        self.assertTrue(got["would_off"])

    def test_bedroom_home_just_pressed_is_in_use(self):
        self.room.bedroom, self.room.home = ON_JARVIS, False
        self.room.home_quiet = 60
        got = self.run_for(30)["bedroom"]
        self.assertFalse(got["unused"])

    def test_a_press_resets_the_clock(self):
        self.room.living, self.room.home = SAVER, False
        self.run_for(10)
        self.room.living = PLAYING
        self.run_for(1)
        self.room.living = SAVER
        self.assertFalse(self.run_for(10)["living"]["would_off"])

    def test_unknown_home_is_not_away(self):
        self.room.living, self.room.home = SAVER, None
        self.assertFalse(self.run_for(60)["living"]["would_off"])

    def test_rows_only_on_change(self):
        self.room.living, self.room.home = SAVER, False
        self.run_for(20)
        rows = [json.loads(r) for r in self.w.log.read_text().splitlines()]
        living = [r for r in rows if r["room"] == "living"]
        self.assertEqual([r["would_off"] for r in living], [False, True])

    def test_summary_counts_hours_and_money(self):
        t0 = at(10)
        rows = [{"t": t0, "room": "living", "lit": True, "unused": True, "would_off": True,
                 "because": "nobody is home"},
                {"t": t0 + 1800, "room": "living", "lit": True, "unused": True, "would_off": True,
                 "because": "nobody is home"},
                {"t": t0 + 3600, "room": "living", "lit": False, "unused": False, "would_off": False}]
        got = savings.summarise(rows, t0 + 3600)["living"]
        self.assertEqual(got["off_h"], 1.0)
        self.assertEqual(got["away_h"], 1.0)
        self.assertEqual(got["saved_usd"], round(0.150 * savings.PRICE_KWH, 2))

    def test_the_first_reads_after_a_start_are_not_counted(self):
        self.w.started = self.now
        self.room.living = SAVER
        got = self.w.tick()["living"]
        self.assertIsNone(got["lit"])
        self.now += savings.WARMUP_S
        self.assertTrue(self.w.tick()["living"]["lit"])

    def test_a_long_gap_is_not_counted(self):
        t0 = at(10)
        rows = [{"t": t0, "room": "living", "lit": True, "unused": True, "would_off": True,
                 "because": "night"}]
        got = savings.summarise(rows, t0 + 10 * 3600)["living"]
        self.assertLessEqual(got["off_h"], 0.6)



class HomeQuiet(unittest.TestCase):
    def test_counts_from_the_last_press_on_home_only(self):
        from homectl import activity
        now = [1000.0]
        rec = activity.Recorder(path=Path(tempfile.mkdtemp()) / "a.jsonl", clock=lambda: now[0])
        self.assertIsNone(rec.home_quiet_s("bedroom"))
        rec._room("bedroom").screen = {"app": None, "title": "Home"}
        now[0] = 1600.0
        self.assertEqual(rec.home_quiet_s("bedroom"), 600.0)
        rec.press("bedroom", names=["home"])
        now[0] = 1660.0
        self.assertEqual(rec.home_quiet_s("bedroom"), 60.0)
        rec._room("bedroom").screen = {"app": "hulu"}
        self.assertIsNone(rec.home_quiet_s("bedroom"))


if __name__ == "__main__":
    unittest.main()
