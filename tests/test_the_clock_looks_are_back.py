"""The clock looks have their own switch, and so do the reminders.

The audit of 2026-10-25 found the bedroom's looks by the hour (Deep Work at
8:00, Evening at 18:00, Wind Down at 22:00) had not run since 30 Sep. The old
voice switch (var/power.json) was turned off that day, and it stopped them
too. Chris wants them back, with reminders and For you on a switch of their
own. The 10:30 alarm stays behind the old switch: it moves the TV's input.
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import ambient, config, initiative, scenes, settings, standby, watches

WEB = Path(__file__).resolve().parent.parent / "web"


class Room(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1_800_000_000.0
        config.update_state(mood_slot=None, last_manual_at=0, room_scenes={}, scene=None)
        self.values = {"clock_looks": True, "proactive": False}
        for target, value in ((ambient, "MOOD_ENABLED"),):
            p = mock.patch.object(target, value, True)
            p.start()
            self.addCleanup(p.stop)
        for name, fake in (("_slot_for", lambda now: ("evening", now - 5)),
                           ("_room_is_lit", lambda: True),
                           ("_his_show_plays", lambda: False)):
            p = mock.patch.object(ambient, name, fake)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(settings, "get", lambda name: self.values.get(name, settings.BY_NAME[name]["default"]))
        p.start()
        self.addCleanup(p.stop)
        self.apply = mock.patch.object(scenes, "apply_scene", return_value={"ok": True}).start()
        self.addCleanup(mock.patch.stopall)


class TheClockLooksRunWithTheVoiceOff(Room):
    def test_the_old_voice_switch_off_still_runs_the_clock(self) -> None:
        with mock.patch.object(standby, "is_off", return_value=True), \
                mock.patch.object(ambient, "wake_tick", side_effect=AssertionError("the alarm moves the TV")):
            out = ambient.tick(self.now, force=True)
        self.assertTrue(out["off"])
        self.assertEqual(out["mood"]["scene"], "evening")
        self.apply.assert_called_once_with("evening", chosen=False)

    def test_the_clock_looks_switch_off_stops_them(self) -> None:
        self.values["clock_looks"] = False
        self.assertIsNone(ambient.mood_tick(self.now))
        self.apply.assert_not_called()

    def test_a_look_he_put_on_for_a_purpose_stays(self) -> None:
        for look in ("movie", "night", "sleep"):
            with self.subTest(look=look):
                config.update_state(mood_slot=None, room_scenes={config.DEFAULT_ROOM: look})
                self.assertIsNone(ambient.mood_tick(self.now))
        self.apply.assert_not_called()
        config.update_state(mood_slot=None, room_scenes={config.DEFAULT_ROOM: "deep_work"})
        self.assertIsNotNone(ambient.mood_tick(self.now))


class OnlyALitBedroomCounts(unittest.TestCase):
    def test_the_lit_check_reads_the_bedroom_lights_only(self) -> None:
        with mock.patch.object(ambient.lights, "inventory", return_value=[]) as inv:
            self.assertFalse(ambient._room_is_lit())
        self.assertEqual(inv.call_args.kwargs, {"room": config.DEFAULT_ROOM})


class RemindersHaveTheirOwnSwitch(Room):
    def test_a_notice_reaches_the_screen_only_while_the_room_is_off(self) -> None:
        self.values["proactive"] = True
        with mock.patch.object(standby, "is_off", return_value=True), \
                mock.patch.object(initiative, "ceiling", return_value=3), \
                mock.patch.object(initiative, "_said_before", return_value=None):
            self.assertEqual(initiative.notice("A test notice", rung=3, dry=True)["rung"], 1)
            self.values["proactive"] = False
            self.assertEqual(initiative.notice("A test notice", rung=3, dry=True)["rung"], 0)

    def test_the_source_says_it(self) -> None:
        src = Path(initiative.__file__).read_text()
        self.assertIn('if settings.get("proactive") and rung >= 1:', src)
        self.assertNotIn("if standby.is_off() or initiative.ceiling() < 1:", Path(watches.__file__).read_text())

    def test_reminders_on_with_the_voice_off_deliver(self) -> None:
        self.values["proactive"] = True
        with mock.patch.object(standby, "is_off", return_value=True), \
                mock.patch("homectl.messaging.drain", return_value=["sent"]) as drain, \
                mock.patch.object(watches, "tick", return_value=[]) as wt:
            ambient.tick(self.now, force=True)
        drain.assert_called_once_with()
        wt.assert_called_once()

    def test_reminders_off_keep_to_personal_work(self) -> None:
        with mock.patch.object(standby, "is_off", return_value=True), \
                mock.patch("homectl.messaging.drain", return_value=[]) as drain, \
                mock.patch.object(watches, "tick", side_effect=AssertionError("reminders are off")):
            ambient.tick(self.now, force=True)
        drain.assert_called_once_with(key_prefix="personal:")


class ThePhoneHasBothSwitches(unittest.TestCase):
    def test_settings_rows(self) -> None:
        html = (WEB / "remote.html").read_text()
        self.assertIn('data-setting="clock_looks"', html)
        self.assertIn('data-setting="proactive"', html)
        self.assertIn("function loadRoomSwitches(", (WEB / "remote.js").read_text())
        self.assertTrue(settings.BY_NAME["clock_looks"]["default"])


if __name__ == "__main__":
    unittest.main()
