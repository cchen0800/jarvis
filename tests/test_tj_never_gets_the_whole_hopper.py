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
from datetime import datetime, timedelta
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
                  mock.patch.object(feeder, "HISTORY_FILE",
                                    Path(self.dir.name) / "history.jsonl"),
                  mock.patch.object(feeder, "_history_read_at", 0.0),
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

    @staticmethod
    def _device(**kw):
        """A feeder that takes the command whole, as tinytuya marks it."""
        dev = mock.Mock(**kw)

        def sent(*a, **k):
            dev.raw_sent = b"header"
        dev.set_value.side_effect = sent
        return dev

    def _feed_with(self, dev, **kw):
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev), \
             mock.patch.object(feeder.time, "sleep"):
            return feeder.feed(**kw)

    def test_it_sends_data_point_three_and_reads_back_done(self):
        dev = self._device()
        dev.status.return_value = {"dps": {"4": "done"}}
        out = self._feed_with(dev, portions=2)
        # Once, and without waiting: a wait let tinytuya send it again.
        dev.set_value.assert_called_once_with(3, 2, nowait=True)
        self.assertTrue(out["confirmed"])
        self.assertEqual(out["observed"], "done")

    def test_silence_from_the_feeder_is_said_plainly(self):
        dev = self._device()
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

    def test_an_offline_feeder_is_not_counted_as_fed(self):
        # tinytuya answers an unreachable feeder with an error dict and does
        # not raise. That read as fed, and six taps used up the day.
        dev = mock.Mock()
        dev.set_value.return_value = {"Error": "Network Error: Device Unreachable", "Err": "905"}
        with mock.patch.object(feeder, "_forget_ip") as forget:
            out = self._feed_with(dev, portions=2)
        self.assertFalse(out["ok"])
        self.assertIn("not answering", out["said"])
        forget.assert_called_once()
        self.assertEqual(feeder.given_today(), 0)

    def test_a_send_that_left_still_counts_whatever_came_back(self):
        # Food may have fallen, so the cap errs towards less.
        dev = self._device()
        dev.status.return_value = {"Error": "timeout"}
        out = self._feed_with(dev, portions=2)
        self.assertTrue(out["ok"])
        self.assertFalse(out["confirmed"])
        self.assertEqual(feeder.given_today(), 2)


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


def _ms(day: datetime, clock: str) -> int:
    hour, minute, second = (int(x) for x in clock.split(":"))
    return int(day.replace(hour=hour, minute=minute, second=second,
                           microsecond=0).timestamp() * 1000)


def _cloud_lines(day: datetime) -> list[dict]:
    """One day of TJ's feeder as the Tuya cloud returned it on 2026-10-03,
    newest first: a button feed of 1 at 14:44 and the 19:08 meal of 3."""
    return [{"event_time": _ms(day, at), "code": code, "value": value}
            for at, code, value in (
                ("19:08:24", "feed_state", "standby"),
                ("19:08:21", "feed_state", "done"),
                ("19:08:21", "feed_report", 3),
                ("19:07:58", "feed_state", "feeding"),
                ("14:44:29", "feed_state", "standby"),
                ("14:44:26", "feed_state", "done"),
                ("14:44:26", "feed_report", 1),
                ("14:44:25", "feed_state", "feeding"),
                ("12:43:15", "meal_plan", "fwYeAwF/EwgDAQ=="))]


class EveryDropIsInTheHistoryTests(_Base):
    """The feeder reports each drop to the Tuya cloud, whoever asked for it.
    The history is those reports, kept in a file past the cloud's 7 days."""

    MEALS = [{"time": "06:30", "portions": 3, "days": 0x7F, "on": True},
             {"time": "19:08", "portions": 3, "days": 0x7F, "on": True}]

    def setUp(self):
        super().setUp()
        p = mock.patch.object(feeder, "SCHEDULE_FILE",
                              Path(self.dir.name) / "schedule.json")
        p.start()
        self.addCleanup(p.stop)
        feeder._save_copy(self.MEALS, feeder.encode_plan(self.MEALS), True,
                          "test")
        self.day = datetime.now() - timedelta(days=1)

    def _history(self, lines, **kw):
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_cloud_events",
                               return_value=lines) as cloud:
            out = feeder.history(**kw)
        return out, cloud

    def test_a_meal_and_a_button_feed_are_told_apart(self):
        drops = feeder.read_drops(_cloud_lines(self.day), [], self.MEALS)
        self.assertEqual([(d["portions"], d["by"]) for d in drops],
                         [(1, "manual"), (3, "schedule")])

    def test_the_time_is_when_the_food_started_to_fall(self):
        meal = feeder.read_drops(_cloud_lines(self.day), [], self.MEALS)[1]
        self.assertEqual(meal["at"] * 1000, _ms(self.day, "19:07:58"))
        self.assertEqual(meal["id"], _ms(self.day, "19:08:21"))

    def test_a_feed_jarvis_sent_carries_who_asked(self):
        own = [{"at": _ms(self.day, "14:44:24") / 1000, "portions": 1,
                "by": "remote", "sent": True}]
        drops = feeder.read_drops(_cloud_lines(self.day), own, self.MEALS)
        self.assertEqual(drops[0]["by"], "remote")
        self.assertEqual(drops[1]["by"], "schedule")

    def test_a_meal_of_an_older_plan_is_still_a_meal(self):
        lines = _cloud_lines(self.day)
        drops = feeder.read_drops(lines, [], [])   # the plan is in the lines
        self.assertEqual(drops[1]["by"], "schedule")
        drops = feeder.read_drops(lines[:-1], [], [])
        self.assertEqual(drops[1]["by"], "manual")

    def test_a_report_with_no_start_line_keeps_its_own_time(self):
        lines = [x for x in _cloud_lines(self.day)
                 if x["value"] != "feeding"]
        drops = feeder.read_drops(lines, [], self.MEALS)
        self.assertEqual(drops[1]["at"] * 1000, _ms(self.day, "19:08:21"))
        self.assertEqual(drops[1]["by"], "schedule")

    def test_the_history_is_a_day_at_a_time_newest_first(self):
        out, _ = self._history(_cloud_lines(self.day))
        self.assertTrue(out["complete"])
        day = out["days"][0]
        self.assertEqual(day["day"], self.day.strftime("%Y-%m-%d"))
        self.assertEqual(day["portions"], 4)
        self.assertEqual([(f["at"][11:], f["portions"], f["by"])
                          for f in day["feeds"]],
                         [("19:08", 3, "schedule"), ("14:44", 1, "manual")])

    def test_reading_twice_never_doubles_a_drop(self):
        lines = _cloud_lines(self.day)
        self._history(lines, refresh=True)
        out, _ = self._history(lines, refresh=True)
        self.assertEqual(out["days"][0]["portions"], 4)
        self.assertEqual(len(feeder.HISTORY_FILE.read_text().splitlines()), 2)

    def test_the_file_keeps_what_the_cloud_forgot(self):
        self._history(_cloud_lines(self.day), refresh=True)
        out, _ = self._history([], refresh=True)
        self.assertEqual(out["days"][0]["portions"], 4)

    def test_the_cloud_is_asked_from_the_last_drop_on(self):
        self._history(_cloud_lines(self.day), refresh=True)
        _, cloud = self._history([], refresh=True)
        since = cloud.call_args[0][0]
        self.assertEqual(since * 1000,
                         _ms(self.day, "19:08:21") - feeder.OVERLAP_S * 1000)

    def test_the_cloud_is_not_asked_on_every_read(self):
        self._history(_cloud_lines(self.day))
        _, cloud = self._history(_cloud_lines(self.day))
        cloud.assert_not_called()
        _, cloud = self._history(_cloud_lines(self.day), refresh=True)
        cloud.assert_called_once()

    def test_a_cloud_that_fails_shows_the_file_and_says_so(self):
        self._history(_cloud_lines(self.day), refresh=True)
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_cloud_events",
                               side_effect=RuntimeError("quota")):
            out = feeder.history(refresh=True)
        self.assertEqual(out["days"][0]["portions"], 4)
        self.assertEqual(out["error"], "quota")

    def test_without_cloud_keys_it_shows_only_what_jarvis_sent(self):
        feeder.feed(2, by="remote")
        out, _ = self._history(None)
        self.assertFalse(out["complete"])
        self.assertEqual(out["days"][0]["feeds"][0]["by"], "remote")
        self.assertEqual(out["days"][0]["portions"], 2)

    def test_the_dev_profile_never_asks_the_cloud(self):
        feeder.feed(1, by="remote")
        with mock.patch.object(feeder, "_cloud_events",
                               side_effect=AssertionError("real cloud")):
            out = feeder.history()
        self.assertEqual(out["days"][0]["portions"], 1)

    def test_status_counts_the_meals_too(self):
        dev = mock.Mock()
        dev.status.return_value = {"dps": {"4": "standby"}}
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev), \
             mock.patch.object(feeder, "_today",
                               return_value=self.day.strftime("%Y-%m-%d")), \
             mock.patch.object(feeder, "_cloud_events",
                               return_value=_cloud_lines(self.day)):
            out = feeder.status()
        self.assertEqual(out["dropped_today"], 4)
        self.assertEqual(out["last_drop"]["by"], "schedule")
        self.assertEqual(out["today"], 0)   # the cap counts Jarvis's share

    def test_a_feed_makes_the_next_read_ask_the_cloud(self):
        self._history(_cloud_lines(self.day))
        dev = TheRealPathReportsTheFeederTests._device()
        dev.status.return_value = {"dps": {"4": "done"}}
        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(feeder, "_device", return_value=dev), \
             mock.patch.object(feeder.time, "sleep"):
            feeder.feed(1)
        _, cloud = self._history(_cloud_lines(self.day))
        cloud.assert_called_once()


class ReadingTheHistoryNeverFeedsTests(unittest.TestCase):
    """A room that predates the history took any action it did not know as
    "feed". So the history is a GET on a path of its own, which that room
    answers with 404, and an unknown action now feeds nothing."""

    def test_an_unknown_action_drops_no_food(self):
        import server
        with mock.patch.object(feeder, "feed") as feed:
            for action in ("history", "log", "half"):
                out = server._feeder_action({"action": action})
                self.assertFalse(out["ok"], action)
        feed.assert_not_called()

    def test_no_action_is_still_a_feed(self):
        import server
        with mock.patch.object(feeder, "feed", return_value={"ok": True}) as feed:
            server._feeder_action({"portions": 2})
        feed.assert_called_once_with(2, by="voice")

    def test_the_voice_reads_it_with_a_get(self):
        with mock.patch.object(live.Tools, "_server_post") as post, \
             mock.patch.object(live.Tools, "_server_get",
                               return_value={"days": []}) as get:
            live.Tools().run("feed_tj", {"action": "history"})
        post.assert_not_called()
        self.assertEqual(get.call_args[0][0], "/feeder/history")

    def test_the_phone_reads_it_with_a_get(self):
        from homectl import config
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("call('/feeder/history'", js)
        self.assertNotIn("action: 'history'", js)
        self.assertIn('id="tj-log"',
                      (config.APP_DIR / "web" / "remote.html").read_text())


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
