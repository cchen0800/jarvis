"""A false wake must never empty TJ's feeder.

"Feed TJ" drops real food into a real bowl. The wake word fires on room
noise several times a day, and the model can mishear a number. So the limits
are code in homectl/feeder, under every door: a few portions per command, a
daily total read from the log so a restart does not reset it, and a send
the feeder never confirmed still counts against the day.

All of this runs in the dev profile, where no command reaches the feeder.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  (dev profile before homectl)
from homectl import devmode, feeder, live


class _Base(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        log = Path(self.dir.name) / "feeder.jsonl"
        for p in (mock.patch.object(feeder, "LOG_FILE", log),
                  mock.patch.object(feeder, "DAILY_CAP", 6),
                  mock.patch.object(feeder, "MAX_PER_FEED", 3)):
            p.start()
            self.addCleanup(p.stop)
        self.log = log


class TheCapsHoldTests(_Base):

    def test_the_dev_profile_never_reaches_the_feeder(self):
        self.assertTrue(devmode.faking("feeder"))
        with mock.patch.object(feeder, "_device",
                               side_effect=AssertionError("real feeder")):
            out = feeder.feed(1)
        self.assertTrue(out["ok"])
        self.assertTrue(out["faked"])

    def test_one_feed_is_logged_and_counted(self):
        out = feeder.feed(2)
        self.assertEqual(out["today"], 2)
        self.assertEqual(feeder.given_today(), 2)
        rec = json.loads(self.log.read_text().splitlines()[0])
        self.assertEqual(rec["portions"], 2)

    def test_too_many_at_once_is_refused_and_nothing_is_sent(self):
        out = feeder.feed(4)
        self.assertFalse(out["ok"])
        self.assertEqual(out["refused"], "per_feed")
        self.assertFalse(self.log.exists())

    def test_the_daily_cap_stops_the_next_feed(self):
        feeder.feed(3)
        feeder.feed(3)
        out = feeder.feed(1)
        self.assertFalse(out["ok"])
        self.assertEqual(out["refused"], "daily_cap")
        self.assertEqual(feeder.given_today(), 6)

    def test_the_cap_offers_what_is_left(self):
        feeder.feed(3)
        feeder.feed(2)
        out = feeder.feed(3)
        self.assertFalse(out["ok"])
        self.assertEqual(out["left"], 1)
        self.assertTrue(feeder.feed(1)["ok"])

    def test_yesterday_does_not_count_today(self):
        self.log.write_text(json.dumps(
            {"at": time.time() - 86400, "day": "2000-01-01",
             "portions": 6, "sent": True}) + "\n")
        self.assertEqual(feeder.given_today(), 0)
        self.assertTrue(feeder.feed(1)["ok"])

    def test_an_unconfirmed_send_still_counts(self):
        self.log.write_text(json.dumps(
            {"at": time.time(), "day": feeder._today(), "portions": 3,
             "sent": True, "state": None}) + "\n")
        self.assertEqual(feeder.given_today(), 3)

    def test_a_failed_send_does_not_count(self):
        self.log.write_text(json.dumps(
            {"at": time.time(), "day": feeder._today(), "portions": 3,
             "sent": False, "error": "timeout"}) + "\n")
        self.assertEqual(feeder.given_today(), 0)

    def test_nonsense_portions_feed_nothing(self):
        for bad in (0, -2, "lots", None):
            self.assertFalse(feeder.feed(bad)["ok"])
        self.assertFalse(self.log.exists())


class TheRealPathReportsTheFeederTests(_Base):
    """The non-dev branch, with a fake device standing in for the feeder."""

    def _feed_with(self, dev, **kw):
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev), \
             mock.patch.object(feeder.time, "sleep"):
            return feeder.feed(**kw)

    def test_it_sends_data_point_three_and_reads_back_done(self):
        dev = mock.Mock()
        dev.status.return_value = {"dps": {"4": "done"}}
        out = self._feed_with(dev, portions=2)
        dev.set_value.assert_called_once_with(3, 2)
        self.assertTrue(out["confirmed"])
        self.assertEqual(out["observed"], "done")

    def test_silence_from_the_feeder_is_said_plainly(self):
        dev = mock.Mock()
        dev.status.return_value = {"dps": {"4": "standby"}}
        out = self._feed_with(dev, portions=1)
        self.assertFalse(out["confirmed"])
        self.assertIn("did not confirm", out["said"])
        self.assertEqual(feeder.given_today(), 1)

    def test_an_unreachable_feeder_is_not_counted(self):
        dev = mock.Mock()
        dev.set_value.side_effect = OSError("no route")
        with mock.patch.object(feeder, "_forget_ip") as forget:
            out = self._feed_with(dev, portions=1)
        self.assertFalse(out["ok"])
        forget.assert_called_once()
        self.assertEqual(feeder.given_today(), 0)


class TheVoiceReachesTheRouteTests(unittest.TestCase):

    def test_the_tool_is_offered_and_is_a_command(self):
        names = [f["name"] for t in live.TOOLS
                 for f in t.get("function_declarations", [])]
        self.assertIn("feed_tj", names)
        self.assertIn("feed_tj", live.COMMAND_TOOLS)

    def test_both_live_doors_post_to_the_room(self):
        with mock.patch.object(live.Tools, "_server_post",
                               return_value={"ok": True}) as post:
            live.Tools().run("feed_tj", {"portions": 2})
        post.assert_called_once()
        self.assertEqual(post.call_args[0][0], "/feeder")
        self.assertEqual(post.call_args[0][1]["portions"], 2)
        self.assertTrue(hasattr(live.HTTPTools, "_feed_tj"))



class TheScheduleIsTheFeedersOwnTests(_Base):
    """The meal plan lives on the feeder (data point 1), five bytes a meal."""

    RAW = "fwYeBgF/EwgEAQ=="   # read off TJ's feeder on 2026-10-01

    def setUp(self):
        super().setUp()
        p = mock.patch.object(feeder, "SCHEDULE_FILE",
                              Path(self.dir.name) / "schedule.json")
        p.start()
        self.addCleanup(p.stop)

    def test_the_real_plan_decodes_to_two_meals(self):
        self.assertEqual(feeder.decode_plan(self.RAW), [
            {"time": "06:30", "portions": 6, "days": 0x7F, "on": True},
            {"time": "19:08", "portions": 4, "days": 0x7F, "on": True}])

    def test_encoding_gives_back_the_same_bytes(self):
        self.assertEqual(feeder.encode_plan(feeder.decode_plan(self.RAW)),
                         self.RAW)

    def test_a_bad_plan_is_refused_with_a_reason(self):
        good = {"time": "07:00", "portions": 2, "days": 0x7F, "on": True}
        for meals in ([dict(good, time="25:00")],
                      [dict(good, portions=0)],
                      [dict(good, portions=feeder.MAX_MEAL_PORTIONS + 1)],
                      [dict(good, days=0)],
                      [good] * (feeder.MAX_MEALS + 1),
                      [dict(good, portions=12)] * 3,
                      "every day"):
            clean, why = feeder.check_plan(meals)
            self.assertTrue(why, meals)

    def test_meals_are_kept_in_time_order(self):
        clean, why = feeder.check_plan([
            {"time": "19:00", "portions": 2}, {"time": "7:05", "portions": 1}])
        self.assertIsNone(why)
        self.assertEqual([m["time"] for m in clean], ["07:05", "19:00"])

    def test_saving_in_dev_never_reaches_the_feeder(self):
        with mock.patch.object(feeder, "_device",
                               side_effect=AssertionError("real feeder")):
            out = feeder.set_schedule([{"time": "08:00", "portions": 3}])
        self.assertTrue(out["ok"])
        self.assertEqual(feeder.schedule()["daily_total"], 3)

    def test_a_refused_plan_changes_nothing(self):
        feeder.set_schedule([{"time": "08:00", "portions": 3}])
        out = feeder.set_schedule([{"time": "08:00", "portions": 99}])
        self.assertFalse(out["ok"])
        self.assertEqual(feeder.schedule()["meals"][0]["portions"], 3)

    def test_the_real_path_checks_the_feeders_echo(self):
        meals = feeder.decode_plan(self.RAW)
        dev = mock.Mock()
        dev.set_value.return_value = {"dps": {"1": self.RAW}}
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev):
            out = feeder.set_schedule(meals)
        dev.set_value.assert_called_once_with(1, self.RAW)
        self.assertTrue(out["confirmed"])

    def test_no_echo_is_reported_as_unconfirmed(self):
        dev = mock.Mock()
        dev.set_value.return_value = {}
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev), \
             mock.patch.object(feeder, "_cloud_plan", return_value=None):
            out = feeder.set_schedule([{"time": "08:00", "portions": 1}])
        self.assertFalse(out["confirmed"])
        self.assertIn("did not confirm", out["said"])


class BothRemotesGetTheTabTests(unittest.TestCase):
    """Since 2026-10-01 TJ is a panel of the one phone remote (web/remote.html),
    which this Mini serves for both rooms, so nothing is added on the way
    through the living room's door any more."""

    def test_the_remote_has_a_tj_panel_and_tab(self):
        from homectl import config
        html = (config.APP_DIR / "web" / "remote.html").read_text()
        self.assertIn('data-panel="tj"', html)
        self.assertIn('data-tab="tj"', html)
        self.assertIn('id="tj-feed"', html)

    def test_the_panel_feeds_one_portion_through_the_capped_route(self):
        from homectl import config
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("action: 'feed', portions: 1, by: 'remote'", js)
        self.assertIn("action: 'set_schedule'", js)

    def test_the_old_tab_files_are_gone(self):
        import server
        from homectl import livingroom_gateway as gw
        for path in ("/tvos/tj.js", "/tvos/tj.css"):
            self.assertNotIn(path, server.TVOS_ASSETS)
        self.assertFalse(hasattr(gw, "with_tj_tab"))


if __name__ == "__main__":
    unittest.main()
