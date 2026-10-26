"""A meal that does not drop is said, on the TJ tab and on Telegram.

The audit of 2026-10-25 found no meal on record from Wed 21 Oct 18:49 for
four days, while the TJ tab said "Feeder online" and nobody was told. The
drop record was copied only when someone opened the tab.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import feeder
import server
import watchdog

EVERY_DAY = 0x7F
MEALS = [{"time": "06:30", "portions": 2, "days": EVERY_DAY, "on": True},
         {"time": "18:30", "portions": 2, "days": EVERY_DAY, "on": True}]


def at(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


class TheMissedMealRule(unittest.TestCase):
    def test_a_meal_with_no_drop_is_missed_fifteen_minutes_on(self) -> None:
        drops = [{"at": at("2026-10-25T18:30:05")}]
        now = at("2026-10-26T06:40")
        self.assertIsNone(feeder.missed(MEALS, drops, now), "not yet 15 minutes late")
        late = feeder.missed(MEALS, drops, at("2026-10-26T06:46"))
        self.assertEqual(late["time"], "06:30")

    def test_a_meal_that_dropped_or_a_later_drop_is_not_missed(self) -> None:
        self.assertIsNone(feeder.missed(MEALS, [{"at": at("2026-10-26T06:29")}], at("2026-10-26T07:00")))
        # Breakfast missed, then dinner dropped: TJ ate, so no warning.
        self.assertIsNone(feeder.missed(MEALS, [{"at": at("2026-10-26T18:31")}], at("2026-10-26T19:00")))

    def test_the_newest_missed_meal_is_named_and_a_day_back_at_most(self) -> None:
        drops = [{"at": at("2026-10-21T18:49")}]
        late = feeder.missed(MEALS, drops, at("2026-10-25T20:00"))
        self.assertEqual((late["time"], late["due"]), ("18:30", at("2026-10-25T18:30")))

    def test_a_meal_off_today_or_switched_off_is_not_due(self) -> None:
        sunday = at("2026-10-25T08:00")                     # a Sunday: bit 6
        weekdays = [{"time": "06:30", "portions": 1, "days": 0x1F, "on": True}]
        self.assertIsNone(feeder.missed(weekdays, [], sunday))
        off = [{"time": "06:30", "portions": 1, "days": EVERY_DAY, "on": False}]
        self.assertIsNone(feeder.missed(off, [], sunday))


class TheCopyClock(unittest.TestCase):
    def test_a_copy_is_due_ten_minutes_after_a_meal_and_every_three_hours(self) -> None:
        synced = at("2026-10-26T06:00")
        self.assertFalse(server._feeder_sync_due(MEALS, synced, at("2026-10-26T06:35")))
        self.assertTrue(server._feeder_sync_due(MEALS, synced, at("2026-10-26T06:41")))
        self.assertFalse(server._feeder_sync_due(MEALS, at("2026-10-26T06:41"), at("2026-10-26T08:00")))
        self.assertTrue(server._feeder_sync_due(MEALS, at("2026-10-26T06:41"), at("2026-10-26T09:42")))


class TheWatchdogSaysIt(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(tempfile.mkdtemp()) / "feeder_watch.json"
        patcher = patch.object(watchdog, "FEEDER_FILE", self.file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, **row) -> None:
        self.file.write_text(json.dumps(row))

    def test_a_missed_meal_and_a_long_silence_are_faults(self) -> None:
        now = time.time()
        self.write(at=now, missed={"time": "06:30", "due": now - 1200}, offline_since=now - 3 * 3600)
        faults = watchdog.check_feeder(now)
        self.assertEqual([watchdog.fault_key(f) for f in faults],
                         ["TJ's meal did not drop", "TJ's feeder is off the Wi-Fi"])

    def test_a_short_silence_or_a_stale_file_says_nothing(self) -> None:
        now = time.time()
        self.write(at=now, missed=None, offline_since=now - 600)
        self.assertEqual(watchdog.check_feeder(now), [])
        self.write(at=now - 2 * 3600, missed={"time": "06:30", "due": now})
        self.assertEqual(watchdog.check_feeder(now), [])
        self.file.unlink()
        self.assertEqual(watchdog.check_feeder(now), [])

    def test_the_phone_hears_a_missed_meal(self) -> None:
        with patch.object(server, "FEEDER_WATCH_FILE", self.file):
            self.write(at=time.time(), missed={"time": "06:30", "due": time.time()})
            self.assertEqual(server._tj_missed(), {"tj_missed": "06:30"})
            self.write(at=time.time(), missed=None)
            self.assertEqual(server._tj_missed(), {})


if __name__ == "__main__":
    unittest.main()
