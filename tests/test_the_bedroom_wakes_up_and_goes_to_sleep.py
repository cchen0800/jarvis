"""The bedroom's wake up and Night (homectl/wake.py, design/WAKE_AND_SLEEP.md).

Chris, 2026-10-28: 8:35 on weekdays, a sunrise from twenty minutes before,
the morning on the TV with music, and any press stops it without doing
anything else. Night puts the whole room out at once.

Chris, 2026-12-25: "make it so that the lights off in the morning is like
master", and a list of alarms with days of their own (homectl/alarms.py).
"""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import alarms, config, fade, finhub, lan, lights, settings, stage, tvos, wake

MONDAY_8_15 = datetime(2026, 11, 2, 8, 15).timestamp()
MONDAY_8_35 = datetime(2026, 11, 2, 8, 35).timestamp()
FRIDAY_NIGHT = datetime(2026, 10, 30, 23, 30).timestamp()
SATURDAY_8_15 = datetime(2026, 10, 31, 8, 15).timestamp()


SUNRISE = wake._sunrise          # the real one: Room puts a stand-in there
LAMPS = ("Bedroom bulb", "Chris Light Bars", "RGBIC TV Backlight")


class Room(unittest.TestCase):
    def setUp(self) -> None:
        wake._end()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock.patch.object(alarms, "FILE", Path(tmp.name) / "alarms.json").start()
        # The one alarm there was before the list: 8:35 on weekdays.
        self.values = {"alarm": True, "alarm_time": "08:35", "alarm_days": "weekdays"}
        mock.patch.object(settings, "_stored", lambda: self.values).start()
        mock.patch.object(wake, "_bedroom_lights", lambda: [{"name": n} for n in LAMPS]).start()
        mock.patch.object(lights, "claimed_look", lambda n: dict(self.told.get(n, ({}, 0))[0])).start()
        mock.patch.object(lights, "claimed_at", lambda n: self.told.get(n, ({}, 0))[1]).start()
        mock.patch.object(lights, "claim", self.tell).start()
        self.applied = mock.patch.object(lights, "apply", return_value={"ok": True}).start()
        self.told, self.clock = {}, 0.0
        config.update_state(wake_rang_on=None, scene="night",
                            room_scenes={config.DEFAULT_ROOM: "night"}, last_manual_at=0)
        self.sunrise = mock.patch.object(wake, "_sunrise").start()
        self.pick = mock.patch.object(wake, "_pick_music").start()
        self.shown = mock.patch.object(stage, "show").start()
        self.stage_kind = "black"
        mock.patch.object(stage, "state", lambda: {"kind": self.stage_kind}).start()
        mock.patch.object(wake, "payload", lambda ringing, now=None: {"ringing": ringing}).start()
        # Threads run at once, so a test reads what they did.
        mock.patch.object(wake.threading, "Thread", side_effect=lambda target, args=(), **k:
                          mock.Mock(start=lambda: target(*args))).start()
        self.music_on = mock.patch.object(wake, "_music_on").start()
        self.watch = mock.patch.object(wake, "_watch_remote").start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(wake._end)
        self.addCleanup(setattr, wake, "on_tv", None)
        self.addCleanup(setattr, wake, "on_ring", None)

    def tell(self, names, look=None) -> None:
        for name in names:
            self.told[name] = (dict(look or {}), self.clock)

    def off_at(self, at: float) -> None:
        """He turns every bedroom light off, from the phone or by voice."""
        self.clock = at
        self.tell(LAMPS, {"on": False})


class TheAlarmRingsOnWeekdays(Room):
    def test_friday_night_the_next_alarm_is_monday(self) -> None:
        nxt = wake.next_alarm(FRIDAY_NIGHT)
        self.assertEqual((nxt.weekday(), nxt.hour, nxt.minute), (0, 8, 35))

    def test_an_alarm_that_rang_today_waits_for_tomorrow(self) -> None:
        config.update_state(wake_rang_on="2026-11-02")
        nxt = wake.next_alarm(datetime(2026, 11, 2, 7, 0).timestamp())
        self.assertEqual(nxt.day, 3)

    def test_the_sunrise_starts_twenty_minutes_early(self) -> None:
        self.assertIsNone(wake.tick(MONDAY_8_15 - 60))
        out = wake.tick(MONDAY_8_15)
        self.assertEqual(out["message"], "Good morning")
        self.assertEqual(wake.status(MONDAY_8_15)["state"], "sunrise")
        self.sunrise.assert_called_once()
        start, end = self.sunrise.call_args.args[1:]
        self.assertEqual(end - start, 20 * 60)

    def test_the_weekend_sleeps_in(self) -> None:
        self.assertIsNone(wake.tick(SATURDAY_8_15))
        self.sunrise.assert_not_called()

    def test_the_switch_off_rings_nothing(self) -> None:
        self.values["alarm"] = False
        self.assertIsNone(wake.tick(MONDAY_8_15))
        self.assertIsNone(wake.next_alarm(FRIDAY_NIGHT))

    def test_a_lit_room_without_night_means_he_is_up(self) -> None:
        config.update_state(scene="deep_work", room_scenes={config.DEFAULT_ROOM: "deep_work"})
        self.stage_kind = "idle"
        with mock.patch("homectl.ambient._room_is_lit", return_value=True):
            out = wake.tick(MONDAY_8_15)
        self.assertFalse(out["woke"])
        self.assertIsNone(wake.tick(MONDAY_8_15 + 60))     # stamped: once a day
        self.sunrise.assert_not_called()

    def test_a_server_back_late_never_rings_late(self) -> None:
        out = wake.tick(MONDAY_8_35 + alarms.LATE_S + 60)
        self.assertFalse(out["woke"])
        self.sunrise.assert_not_called()

    def test_a_restart_never_rings_the_day_twice(self) -> None:
        wake.tick(MONDAY_8_15)
        wake._end()
        self.assertIsNone(wake.tick(MONDAY_8_15 + 30))


class TheMorningRings(Room):
    def ring(self, theirs: bool = False) -> None:
        self.on_tv = mock.Mock()
        self.on_ring = mock.Mock()
        wake.on_tv, wake.on_ring = self.on_tv, self.on_ring
        with mock.patch("homectl.firetv.his_screen", return_value=theirs):
            wake.tick(MONDAY_8_15)
            wake.tick(MONDAY_8_35)
        if self.shown.called:
            self.stage_kind = "morning"

    def test_the_alarm_puts_the_morning_on_the_tv(self) -> None:
        self.ring()
        self.assertEqual(wake.status()["state"], "ringing")
        kind, payload = self.shown.call_args.args
        self.assertEqual(kind, "morning")
        self.assertTrue(payload["ringing"])
        self.assertLessEqual(self.shown.call_args.kwargs["ttl"], wake.SCREEN_MAX_S)
        self.on_ring.assert_called_once()
        state = config.read_state()
        self.assertEqual(state["room_scenes"][config.DEFAULT_ROOM], "morning")

    def test_a_tv_he_is_watching_keeps_its_programme(self) -> None:
        self.ring(theirs=True)
        self.assertEqual(wake.status()["state"], "showing")
        self.assertFalse(wake.press())          # his press, not the alarm's

    def test_the_tv_lock_leaves_the_lights_alone_to_wake_him(self) -> None:
        with mock.patch("homectl.tvlock.locked", return_value=True):
            self.ring()
        self.shown.assert_not_called()
        self.pick.assert_not_called()
        self.assertEqual(wake.status()["state"], "idle")
        self.sunrise.assert_called_once()


class APressStopsIt(TheMorningRings):
    def test_the_first_press_stops_the_music_and_nothing_else(self) -> None:
        self.ring()
        with mock.patch("homectl.spotify.pause") as pause, \
                mock.patch.object(wake, "_freeze_lights") as freeze:
            wake._run["music"] = "Bossa Nova Coffee"
            self.assertTrue(wake.press())
        pause.assert_called_once()
        freeze.assert_called_once()
        self.assertEqual(wake.status()["state"], "showing")
        self.assertFalse(self.shown.call_args.args[1]["ringing"])
        self.assertFalse(wake.press())          # the next press is an ordinary press

    def test_a_volume_press_only_stops_the_rise(self) -> None:
        self.ring()
        self.assertFalse(wake.press(volume=True))
        self.assertTrue(wake._run["ramp_stop"])
        self.assertEqual(wake.status()["state"], "ringing")

    def test_a_press_in_the_sunrise_brings_the_morning_up_now(self) -> None:
        with mock.patch.object(wake, "_freeze_lights"), \
                mock.patch("homectl.firetv.his_screen", return_value=False):
            wake.tick(MONDAY_8_15)
            self.assertTrue(wake.press())
        self.assertEqual(wake.status()["state"], "showing")
        self.assertEqual(self.shown.call_args.args[0], "morning")

    def test_the_press_after_lifts_the_morning(self) -> None:
        self.ring()
        self.stage_kind = "morning"
        self.assertTrue(wake.lift())
        self.assertEqual(wake.status()["state"], "idle")

    def test_the_screen_changing_ends_the_morning(self) -> None:
        self.ring()
        with mock.patch("homectl.spotify.pause"), mock.patch.object(wake, "_freeze_lights"):
            self.stage_kind = "panel"
            self.assertEqual(wake.tick(MONDAY_8_35 + 30), {"ended": True})
        self.assertEqual(wake.status()["state"], "idle")

    def test_an_hour_of_music_stops_itself(self) -> None:
        self.ring()
        self.stage_kind = "morning"
        with mock.patch("homectl.spotify.pause"), mock.patch.object(wake, "_freeze_lights"):
            wake._run["music"] = "x"
            out = wake.tick(MONDAY_8_35 + wake.RING_MAX_S + 30)
        self.assertEqual(out["stopped"], "an hour of music")

    def test_the_remote_press_runs_nothing_while_it_rings(self) -> None:
        ran = []
        hands = tvos.Hands(**{f: mock.Mock() for f in tvos.Hands.__dataclass_fields__
                              if f not in ("alarm_off", "lift_black", "reopen_after_black",
                                           "selected", "place_now", "game", "island",
                                           "ultra", "ultra_key", "ultra_do", "standby")})
        hands.alarm_off = lambda volume: True
        remote = tvos.Remote(hands)
        with mock.patch.object(remote, "run", side_effect=lambda a: ran.append(a)):
            out = remote.run_all([{"type": "key", "key": "enter"}])
        self.assertEqual(out["message"], "Alarm off")
        self.assertEqual(ran, [])


class TheMorningScreenSays(unittest.TestCase):
    def setUp(self) -> None:
        wake._end()
        self.addCleanup(mock.patch.stopall)

    def test_money_shows_on_weekdays_only(self) -> None:
        got = {"ok": True, "accounts": [{"name": "Schwab", "value": 41230.4}],
               "total": 41230.4, "change": -412.2, "pct": -1.04}
        with mock.patch.object(finhub, "brokerages", return_value=got), \
                mock.patch.object(wake, "_sleep_line", return_value=None), \
                mock.patch.object(wake, "_weather", return_value=None), \
                mock.patch.object(wake, "_meetings", return_value=None):
            monday = wake.payload(False, MONDAY_8_35)
            saturday = wake.payload(False, SATURDAY_8_15)
        self.assertEqual(monday["money"]["rows"], [{"name": "Schwab", "amount": "$41,230"}])
        self.assertEqual((monday["money"]["change"], monday["money"]["pct"]), ("−$412", "−1.0%"))
        self.assertFalse(monday["money"]["up"])
        self.assertIsNone(saturday["money"])
        self.assertEqual(monday["greeting"], "Good morning, Chris")
        self.assertEqual(monday["date"], "Monday, November 2")

    def test_a_part_that_fails_is_left_out(self) -> None:
        with mock.patch.object(wake, "_sleep_line", side_effect=OSError("no Basis")), \
                mock.patch.object(wake, "_weather", return_value={"now": 64}), \
                mock.patch.object(wake, "_meetings", return_value=None), \
                mock.patch.object(wake, "_money", return_value=None):
            out = wake.payload(True, MONDAY_8_35)
        self.assertIsNone(out["sleep"])
        self.assertEqual(out["weather"], {"now": 64})

    def test_sleep_reads_as_hours_and_minutes(self) -> None:
        with mock.patch("homectl.health.sleep", return_value={"logged": True, "hours": 7.2}):
            self.assertEqual(wake._sleep_line(), "Slept 7 h 12 m")
        with mock.patch("homectl.health.sleep", return_value={"logged": False, "hours": None}):
            self.assertIsNone(wake._sleep_line())

    def test_meetings_read_as_times(self) -> None:
        got = {"calendars": [{"name": "sherwood"}], "stale": False,
               "today": {"meetings": [
                   {"start": "2026-11-02T08:00:00-08:00", "end": "2026-11-02T08:30:00-08:00",
                    "title": "Early", "all_day": False, "video": None},
                   {"start": "2026-11-02T14:00:00-08:00", "end": "2026-11-02T15:00:00-08:00",
                    "title": "Case review", "all_day": False, "video": "teams"}]}}
        with mock.patch("homectl.agenda.agenda", return_value=got):
            out = wake._meetings(MONDAY_8_35)
        self.assertEqual([(r["time"], r["title"], r["past"]) for r in out["rows"]],
                         [("8:00", "Early", True), ("2:00", "Case review", False)])
        with mock.patch("homectl.agenda.agenda", return_value={"calendars": []}):
            self.assertIsNone(wake._meetings(MONDAY_8_35))


class NightPutsTheRoomOut(Room):
    def test_night_is_the_look_and_silence(self) -> None:
        with mock.patch("homectl.presets.apply", return_value={"ok": True}) as look, \
                mock.patch("homectl.spotify.pause") as pause, \
                mock.patch.object(wake.time, "time", return_value=datetime(2026, 11, 1, 23, 0).timestamp()):
            out = wake.night()
        look.assert_called_once_with("night")
        pause.assert_called_once()
        self.assertEqual((out["message"], out["alarm"]), ("Good night", "8:35"))

    def test_friday_night_promises_no_alarm(self) -> None:
        with mock.patch("homectl.presets.apply", return_value={"ok": True}), \
                mock.patch("homectl.spotify.pause"), \
                mock.patch.object(wake.time, "time", return_value=FRIDAY_NIGHT):
            self.assertIsNone(wake.night()["alarm"])

    def test_night_ends_a_morning(self) -> None:
        wake.tick(MONDAY_8_15)
        with mock.patch("homectl.presets.apply", return_value={"ok": True}), \
                mock.patch("homectl.spotify.pause"):
            wake.night()
        self.assertEqual(wake.status()["state"], "idle")


class LightsOffIsTheMaster(Room):
    """2026-12-25: All off at 8:12, the sunrise lit the room at 8:15. Off
    again at 8:16, and its next step lit the room at 8:25. It rang at 8:35."""

    def test_off_just_before_the_sunrise_skips_that_morning(self) -> None:
        self.off_at(MONDAY_8_15 - 180)
        self.assertEqual(wake.next_alarm(MONDAY_8_15 - 100).day, 3)     # Night says so already
        out = wake.tick(MONDAY_8_15)
        self.assertEqual(out, {"woke": False, "why": "he turned the lights off"})
        self.assertIsNone(wake.tick(MONDAY_8_35))
        self.sunrise.assert_not_called()
        self.shown.assert_not_called()

    def test_off_at_bedtime_skips_nothing(self) -> None:
        self.off_at(MONDAY_8_15 - 8 * 3600)
        self.assertEqual(wake.tick(MONDAY_8_15)["message"], "Good morning")

    def test_one_light_still_on_is_not_the_room_off(self) -> None:
        self.off_at(MONDAY_8_15 - 180)
        self.tell(LAMPS[:1], {"on": True, "brightness": 20})
        self.assertEqual(wake.tick(MONDAY_8_15)["message"], "Good morning")

    def test_off_in_the_sunrise_ends_it_and_nothing_rings(self) -> None:
        wake.tick(MONDAY_8_15)
        self.off_at(MONDAY_8_15 + 119)
        self.assertEqual(wake.tick(MONDAY_8_15 + 120), {"ended": "lights off"})
        self.assertEqual(wake.status(MONDAY_8_15 + 121)["state"], "idle")
        self.assertTrue(all(c.kwargs == {"on": False} for c in self.applied.call_args_list))
        self.assertIsNone(wake.tick(MONDAY_8_35))
        self.shown.assert_not_called()
        self.assertEqual(wake.status(MONDAY_8_15 + 121)["skipped"]["why"], "lights")

    def test_off_while_it_rings_stops_the_music_and_keeps_the_meetings(self) -> None:
        with mock.patch("homectl.firetv.his_screen", return_value=False), \
                mock.patch("homectl.spotify.pause") as pause:
            wake.tick(MONDAY_8_15)
            wake.tick(MONDAY_8_35)
            self.stage_kind = "morning"
            wake._run["music"] = "Bossa Nova Coffee"
            self.off_at(MONDAY_8_35 + 30)
            self.assertEqual(wake.tick(MONDAY_8_35 + 31), {"stopped": "lights off"})
        pause.assert_called_once()
        self.assertEqual(wake.status()["state"], "showing")

    def test_undo_brings_the_alarm_back(self) -> None:
        self.off_at(MONDAY_8_15 - 180)
        now = MONDAY_8_15 - 100
        self.assertEqual(alarms.status(now, self.clock)["skipped"]["why"], "lights")
        alarms.change({"action": "undo", "id": "first"}, now, self.clock)
        self.assertIsNone(alarms.status(now, self.clock)["skipped"])
        self.assertEqual(wake.tick(MONDAY_8_15)["message"], "Good morning")

    def test_undo_after_the_sunrise_was_ended_starts_it_again(self) -> None:
        wake.tick(MONDAY_8_15)
        self.off_at(MONDAY_8_15 + 60)
        wake.tick(MONDAY_8_15 + 61)
        alarms.change({"action": "undo", "id": "first"}, MONDAY_8_15 + 90, self.clock)
        self.assertEqual(wake.tick(MONDAY_8_15 + 100)["message"], "Good morning")


class TheSunriseGivesWay(Room):
    """The real _sunrise thread, on a clock that only sleep() moves."""

    def rise(self, at_s: float, look: dict | None) -> list:
        mock.patch.stopall()
        self.setUp()
        clock = [1000.0]
        self.clock = 1000.0

        def sleep(s: float) -> None:
            clock[0] += s
            self.clock = clock[0]
            if look is not None and clock[0] >= 1000 + at_s and not done:
                done.append(True)
                self.tell(LAMPS, look)
        done: list = []
        mock.patch.object(wake.time, "time", lambda: clock[0]).start()
        mock.patch.object(wake.time, "sleep", sleep).start()
        wake._run.update(state="sunrise", began=1000.0, ring_at=2200.0, alarm=None, tv=True)
        SUNRISE(1000.0, 1000.0, 2200.0)
        return [c.kwargs for c in self.applied.call_args_list]

    def test_left_alone_it_rises_to_full(self) -> None:
        sent = self.rise(0, None)
        self.assertEqual([k["brightness"] for k in sent[::len(LAMPS)]], [1, 35, 100])

    def test_off_a_minute_in_is_the_last_word(self) -> None:
        sent = self.rise(60, {"on": False})
        self.assertEqual([k.get("brightness") for k in sent], [1] * 3 + [35] * 3 + [None] * 3)
        self.assertTrue(all(k["on"] is False for k in sent[6:]))
        self.assertEqual(wake._run, {})

    def test_a_light_he_set_keeps_what_he_set_and_the_alarm_still_rings(self) -> None:
        sent = self.rise(60, {"on": True, "brightness": 40, "color_temp": 2700})
        self.assertEqual([k["brightness"] for k in sent], [1] * 3 + [35] * 3)     # never the 100
        self.assertEqual(wake._run["state"], "sunrise")


class ALongGlideHearsOtherPrograms(unittest.TestCase):
    """The clock's 60 second look ran in the watcher at 8:11:12. His All off
    at 8:12:05 went through the server, and the glide lit the room again."""

    WANT = {"on": True, "brightness": 85, "rgb": None, "kelvin": 5000}

    def over(self, look: dict, at: float = 20.0, want: dict | None = None) -> bool:
        with mock.patch.object(lights, "claimed_at", return_value=at), \
                mock.patch.object(lights, "claimed_look", return_value=look):
            return fade._overruled("Bedroom bulb", 10.0, want or self.WANT)

    def test_a_newer_off_or_look_wins(self) -> None:
        self.assertTrue(self.over({"on": False}))
        self.assertTrue(self.over({"on": True, "brightness": 20, "color_temp": 5000}))
        self.assertTrue(self.over({"on": True, "color": "ff2a0a"}))

    def test_its_own_word_and_an_older_one_do_not(self) -> None:
        self.assertFalse(self.over({"on": True, "brightness": 85, "color_temp": 5000}))
        self.assertFalse(self.over({"on": False}, at=5.0))
        self.assertFalse(self.over({"on": False}, want={"on": False, "brightness": None, "rgb": None, "kelvin": None}))

    def test_the_glide_stops_sending(self) -> None:
        sent, told = [], {"at": 0.0, "look": {}}

        def brightness(ip, level, **k):
            sent.append(level)
            told.update(at=2e12, look={"on": False})      # he presses All off now
            return True
        start = {"on": True, "brightness": 20, "kelvin": 2200, "rgb": None}
        with mock.patch.object(fade, "_start", return_value=start), \
                mock.patch.object(lan, "holds", return_value=True), \
                mock.patch.object(lan, "color_temp", return_value=True), \
                mock.patch.object(lan, "brightness", brightness), \
                mock.patch.object(fade.time, "sleep"), \
                mock.patch.object(lights, "claimed_at", lambda n: told["at"]), \
                mock.patch.object(lights, "claimed_look", lambda n: told["look"]):
            fade._glide("Bedroom bulb", "1.2.3.4", 1, self.WANT, 60.0)
        self.assertEqual(len(sent), 1)


class ThePhoneKeepsAList(Room):
    def add(self, now: float, **alarm) -> dict:
        return alarms.change({"action": "add", "alarm": alarm}, now)["row"]

    def test_the_old_alarm_is_the_first_row(self) -> None:
        got = alarms.status(FRIDAY_NIGHT)["alarms"]
        self.assertEqual([(a["time"], a["days"], a["on"], a["sunrise"]) for a in got],
                         [("08:35", [0, 1, 2, 3, 4], True, 20)])

    def test_a_weekend_alarm_rings_on_the_weekend_with_its_own_sunrise(self) -> None:
        self.add(FRIDAY_NIGHT, time="10:00", days=[5, 6], sunrise=30, tv=False)
        ten = datetime(2026, 10, 31, 10, 0).timestamp()
        self.assertIsNone(wake.tick(ten - 31 * 60))
        self.assertEqual(wake.tick(ten - 30 * 60)["message"], "Good morning")
        self.assertEqual(wake.tick(ten), {"woke": True, "rang": True})
        self.shown.assert_not_called()                    # lights only
        self.pick.assert_not_called()
        self.assertEqual(wake.status(ten)["state"], "idle")

    def test_no_days_rings_once_then_switches_off(self) -> None:
        row = self.add(SATURDAY_8_15, time="08:20", days=[], sunrise=0)
        at = SATURDAY_8_15 + 300
        with mock.patch("homectl.firetv.his_screen", return_value=False):
            wake.tick(at)
            wake.tick(at + 1)
        self.sunrise.assert_not_called()
        self.shown.assert_called()
        kept = next(a for a in alarms.status(at)["alarms"] if a["id"] == row["id"])
        self.assertEqual((kept["on"], kept["next"]), (False, None))

    def test_a_time_already_past_waits_for_its_next_day(self) -> None:
        now = MONDAY_8_35 + 60
        row = self.add(now, time="08:35", days=[0])
        self.assertNotIn(row["id"], [r["id"] for r, _, _ in alarms.due(now)])

    def test_skip_is_one_day_and_undo_takes_it_back(self) -> None:
        alarms.change({"action": "skip", "id": "first"}, FRIDAY_NIGHT)
        got = alarms.status(FRIDAY_NIGHT)
        self.assertEqual((got["next"][:10], got["skipped"]["at"][:10]), ("2026-11-03", "2026-11-02"))
        self.assertEqual(wake.tick(MONDAY_8_15), {"woke": False, "why": "he skipped it"})
        self.assertIsNone(wake.tick(MONDAY_8_15 + 15))
        alarms.change({"action": "undo", "id": "first"}, FRIDAY_NIGHT)
        self.assertEqual(alarms.status(FRIDAY_NIGHT)["next"][:10], "2026-11-02")

    def test_a_holiday_stays_skipped_through_the_days_before_it(self) -> None:
        with mock.patch.object(wake.time, "time", return_value=FRIDAY_NIGHT):
            got = wake.change({"action": "skip", "id": "first", "date": "2026-11-06"})
        self.assertEqual((got["next"][:10], got["skipped"]), ("2026-11-02", None))
        # A press of Skip, lights off and a new time do not write over it.
        alarms.change({"action": "skip", "id": "first"}, FRIDAY_NIGHT)
        alarms.skipped_now("first", date(2026, 11, 3), "lights")
        alarms.change({"action": "edit", "id": "first", "alarm": {
            "time": "08:35", "days": [0, 1, 2, 3, 4], "label": "Work"}}, FRIDAY_NIGHT)
        thursday = datetime(2026, 11, 5, 12, 0).timestamp()
        got = alarms.status(thursday)
        self.assertEqual((got["next"][:10], got["skipped"]["at"][:10], got["skipped"]["why"]),
                         ("2026-11-09", "2026-11-06", "you"))
        friday = datetime(2026, 11, 6, 8, 15).timestamp()
        self.assertEqual(wake.tick(friday), {"woke": False, "why": "he skipped it"})
        self.assertIsNone(wake.tick(friday + 20 * 60))
        self.sunrise.assert_not_called()

    def test_undo_takes_a_holiday_back(self) -> None:
        alarms.change({"action": "skip", "id": "first", "date": "2026-11-06"}, FRIDAY_NIGHT)
        thursday = datetime(2026, 11, 5, 12, 0).timestamp()
        alarms.change({"action": "undo", "id": "first"}, thursday)
        self.assertEqual(alarms.status(thursday)["next"][:10], "2026-11-06")

    def test_a_date_it_cannot_skip_is_refused(self) -> None:
        for bad in ("2026-10-30", "2026-11-07", "2028-01-03", "Friday", "", 5):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                alarms.change({"action": "skip", "id": "first", "date": bad}, FRIDAY_NIGHT)

    def test_a_dated_skip_leaves_todays_sunrise_running(self) -> None:
        wake.tick(MONDAY_8_15)
        with mock.patch.object(wake.time, "time", return_value=MONDAY_8_15 + 60):
            got = wake.change({"action": "skip", "id": "first", "date": "2026-11-06"})
        self.assertEqual(got["state"], "sunrise")

    def test_switching_the_alarm_off_in_its_sunrise_ends_it(self) -> None:
        wake.tick(MONDAY_8_15)
        with mock.patch.object(wake.time, "time", return_value=MONDAY_8_15 + 60):
            wake.change({"action": "set", "id": "first", "on": False})
        self.assertEqual(wake.status(MONDAY_8_15 + 61)["state"], "idle")
        self.assertIsNone(wake.tick(MONDAY_8_35))

    def test_skip_in_the_sunrise_is_today_not_tomorrow(self) -> None:
        wake.tick(MONDAY_8_15)
        with mock.patch.object(wake.time, "time", return_value=MONDAY_8_15 + 60):
            got = wake.change({"action": "skip", "id": "first"})
        self.assertEqual((got["state"], got["next"][:10]), ("idle", "2026-11-03"))

    def test_a_sunrise_that_starts_before_midnight(self) -> None:
        self.add(FRIDAY_NIGHT, time="00:10", days=[5], sunrise=20)
        at = datetime(2026, 10, 31, 0, 10).timestamp()
        self.assertEqual(wake.tick(at - 20 * 60)["message"], "Good morning")

    def test_bad_alarms_are_refused(self) -> None:
        for bad in ({"time": "8:35"}, {"time": "24:00"}, {"time": "08:00", "days": [7]},
                    {"time": "08:00", "sunrise": 15}, {"time": "08:00", "sunrise": 0, "tv": False}, {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                alarms.change({"action": "add", "alarm": bad}, FRIDAY_NIGHT)
        with self.assertRaises(ValueError):
            wake.change({})

    def test_no_look_by_the_clock_in_the_morning(self) -> None:
        from homectl import ambient
        self.assertEqual([hour for hour, _ in ambient.MOOD_SLOTS], [18, 22])

    def test_a_sent_playlist_must_be_spotify(self) -> None:
        with self.assertRaises(ValueError):
            wake.set_music({"uri": "https://example.com"})


class TheMusicIsNewEachDay(unittest.TestCase):
    def setUp(self) -> None:
        wake._end()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock.patch.object(wake, "MUSIC_FILE", Path(tmp.name) / "wake_music.json").start()
        self.addCleanup(mock.patch.stopall)

    def test_a_playlist_heard_lately_is_skipped(self) -> None:
        wake._music_keep({"day": "2000-01-01", "seen": [{"uri": "spotify:playlist:a", "query": "q"}]})
        found = [{"name": "A", "uri": "spotify:playlist:a"}, {"name": "B", "uri": "spotify:playlist:b"}]
        with mock.patch.object(wake, "_ask_model", return_value="bossa nova sunrise"), \
                mock.patch("homectl.spotify.find_playlists", return_value=found) as search:
            pick = wake._pick_music()
        search.assert_called_with("bossa nova sunrise")
        self.assertEqual(pick["uri"], "spotify:playlist:b")
        self.assertEqual(wake._music_kept()["by"], "model")

    def test_no_model_means_the_floor_picks(self) -> None:
        with mock.patch.object(wake, "_ask_model", return_value=""), \
                mock.patch("homectl.spotify.find_playlists",
                           return_value=[{"name": "C", "uri": "spotify:playlist:c"}]) as search:
            pick = wake._pick_music()
        self.assertIn(search.call_args.args[0], wake.MUSIC_FLOOR)
        self.assertEqual((pick["name"], wake._music_kept()["by"]), ("C", "floor"))

    def test_a_pick_sent_for_today_is_kept(self) -> None:
        wake.set_music({"uri": "spotify:playlist:zz", "name": "OpenClaw's pick", "by": "openclaw"})
        with mock.patch("homectl.spotify.find_playlists") as search:
            pick = wake._pick_music()
        search.assert_not_called()
        self.assertEqual(pick["name"], "OpenClaw's pick")


class TheBalancesAreFinHubs(unittest.TestCase):
    """The same rule as FinHub's dashboard: shares at today's price, cash at
    face, a T-bill on its straight line, and an account with an unpriced
    holding keeps its last balance."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "finance.db"
        conn = sqlite3.connect(db)
        conn.executescript("""
            CREATE TABLE snapshots (id INTEGER PRIMARY KEY, month TEXT);
            CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, type TEXT, active INTEGER, sort INTEGER);
            CREATE TABLE balances (snapshot_id INTEGER, account_id INTEGER, amount REAL);
            CREATE TABLE prices (symbol TEXT, price REAL, fetched_at TEXT, source TEXT);
            CREATE TABLE holdings (id INTEGER PRIMARY KEY, account_id INTEGER, symbol TEXT, kind TEXT,
                quantity REAL, cost_basis REAL, purchase_date TEXT, maturity_date TEXT,
                face_value REAL, broker_price REAL);
            INSERT INTO snapshots VALUES (1, '2026-11');
            INSERT INTO accounts VALUES (1, 'Schwab', 'investment', 1, 1),
                                        (2, 'Robinhood', 'investment', 1, 2),
                                        (3, 'Wells Fargo Trading', 'investment', 1, 3);
            INSERT INTO balances VALUES (1, 3, 5000.0);
            INSERT INTO holdings VALUES
                (1, 1, 'VTI', 'etf', 10, 2000, NULL, NULL, NULL, NULL),
                (2, 1, 'CASH', 'cash', 500, NULL, NULL, NULL, NULL, NULL),
                (3, 2, 'TB', 'tbill', 1, 980, '2026-10-01', '2026-12-01', 1000, NULL),
                (4, 3, 'ODD', 'other', 3, NULL, NULL, NULL, NULL, NULL);
        """)
        conn.commit()
        conn.close()
        mock.patch.object(finhub, "DB", db).start()
        self.addCleanup(mock.patch.stopall)

    def test_each_account_and_the_move_since_the_close(self) -> None:
        with mock.patch.object(finhub, "_quote", return_value=(250.0, 245.0)):
            got = finhub.brokerages(date(2026, 11, 1))
        values = {a["name"]: a["value"] for a in got["accounts"]}
        self.assertEqual(values["Schwab"], 3000.0)            # 10 x 250 + 500 cash
        self.assertAlmostEqual(values["Robinhood"], 980 + 20 * 31 / 61, places=2)
        self.assertEqual(values["Wells Fargo"], 5000.0)       # unpriced: its last balance
        self.assertEqual(got["change"], 50.0)                 # 10 x (250 - 245)
        self.assertEqual(got["pct"], round(50 / 2450 * 100, 2))

    def test_a_coin_is_priced_as_its_dollar_pair(self) -> None:
        # Yahoo's "BTC" is a fund. On 2026-10-28 that put Robinhood 2.9% off
        # FinHub's own number until coins were asked for as BTC-USD.
        self.assertEqual(finhub._ticker({"symbol": "BTC", "kind": "crypto"}), "BTC-USD")
        self.assertEqual(finhub._ticker({"symbol": "VOO", "kind": "etf"}), "VOO")


if __name__ == "__main__":
    unittest.main()
