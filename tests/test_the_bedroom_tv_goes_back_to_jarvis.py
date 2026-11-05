"""The bedroom TV goes back to Jarvis when it is left on Amazon's own Home
(homectl/bedroomhold.py). Chris, 2026-11-04: a reboot left the TV on
Amazon's Home, and its own sleep timer turned it black 14 minutes later.

A pretend TV and clock stand in for the room. Nothing here reaches a real
device.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
from homectl import bedroomhold, firetv

MIN = 60.0


class Room:
    def __init__(self):
        self.t = 1_000_000.0
        self.tv = {"on": True, "hw": None, "app": "fire tv home", "dreaming": False, "press_ago": 0.0}
        self.moved = 0.0
        self.did = 0
        self.answer = {"ok": True}

    def clock(self):
        return self.t

    def to_jarvis(self):
        self.did += 1
        self.moved = self.t
        if self.answer.get("ok"):
            self.tv.update(hw="HW5", app=None, dreaming=False)
        return self.answer


class Base(unittest.TestCase):
    def setUp(self):
        self.room = r = Room()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = patch.object(bedroomhold, "OFF", Path(self.dir.name) / "off")
        p.start()
        self.addCleanup(p.stop)
        self.log = Path(self.dir.name) / "hold.jsonl"
        self.rule = bedroomhold.Rule(
            seen=lambda: {"on": r.tv["on"]}, read_tv=lambda: dict(r.tv),
            to_jarvis=r.to_jarvis, moved_at=lambda: r.moved,
            clock=r.clock, log=self.log)

    def minutes(self, n):
        """Read once a minute for n minutes; the TV's last key ages with the clock."""
        out = None
        for _ in range(n):
            out = self.rule.tick()
            self.room.t += MIN
            if self.room.tv["press_ago"] is not None:
                self.room.tv["press_ago"] += MIN
        return out


class AfterAReboot(Base):
    def test_amazon_home_goes_back_to_jarvis_before_the_tv_sleeps(self):
        # The TV came up on Amazon's Home with no key. Its own sleep timer
        # is 14 minutes; the rule moves it well before that.
        self.minutes(7)
        self.assertEqual(self.room.did, 1)
        self.assertEqual(self.room.tv["hw"], "HW5")
        self.assertIn("HDMI 2", self.log.read_text())

    def test_it_waits_for_five_quiet_minutes(self):
        self.minutes(5)
        self.assertEqual(self.room.did, 0)

    def test_a_key_on_amazon_home_holds_it(self):
        for _ in range(20):
            self.room.tv["press_ago"] = 30.0     # he is using Amazon's Home
            self.minutes(1)
        self.assertEqual(self.room.did, 0)

    def test_once_on_jarvis_it_does_nothing_more(self):
        self.minutes(30)
        self.assertEqual(self.room.did, 1)

    def test_a_failed_move_is_tried_again_after_the_cooldown(self):
        self.room.answer = {"ok": False, "error": "Hands off"}
        self.minutes(7)
        self.assertEqual(self.room.did, 1)
        self.minutes(5)
        self.assertEqual(self.room.did, 1)
        self.minutes(8)
        self.assertEqual(self.room.did, 2)
        self.assertIn("Hands off", self.log.read_text())


class HisScreenStaysHis(Base):
    def test_a_dark_tv_is_never_woken(self):
        self.room.tv["on"] = False
        self.minutes(30)
        self.assertEqual(self.room.did, 0)

    def test_a_fire_tv_app_is_never_touched(self):
        self.room.tv["app"] = "netflix"
        self.minutes(60)
        self.assertEqual(self.room.did, 0)

    def test_another_hdmi_input_is_never_touched(self):
        self.room.tv.update(hw="HW6", app=None)
        self.minutes(60)
        self.assertEqual(self.room.did, 0)

    def test_amazons_screensaver_counts_as_nobody_there(self):
        self.room.tv.update(app="netflix", dreaming=True, press_ago=0.0)
        self.minutes(2)
        self.assertEqual(self.room.did, 1)

    def test_jarvis_moving_the_tv_counts_as_a_key(self):
        self.room.tv["press_ago"] = None
        self.room.moved = self.room.t
        self.minutes(5)
        self.assertEqual(self.room.did, 0)

    def test_the_off_switch_stops_it(self):
        bedroomhold.OFF.touch()
        self.minutes(30)
        self.assertEqual(self.room.did, 0)


class TheRead(unittest.TestCase):
    def test_it_reads_amazon_home_and_the_last_key(self):
        said = ("  mScreenState=ON\n"
                "  mWakefulness=Awake\n"
                "  mLastUserActivityTime=1229478 (95000 ms ago)\n"
                "  ResumedActivity: ActivityRecord{235e413 u0 com.amazon.tv.launcher/.ui.HomeActivity_vNext t3325}\n")
        with patch.object(firetv, "_adb", return_value=said):
            got = firetv.use_read()
        self.assertEqual(got, {"on": True, "hw": None, "app": "fire tv home",
                               "dreaming": False, "press_ago": 95.0})

    def test_it_reads_hdmi_2(self):
        said = ("  mScreenState=ON\n  mWakefulness=Awake\n"
                "  ResumedActivity: ActivityRecord{1 u0 com.amazon.tv.inputpreference.service/"
                "com.amazon.tv.inputpreference.player.PassthroughPlayerActivity t1}\n"
                "    inputId: com.droidlogic.tvinput/.services.Hdmi2InputService/HW5\n")
        with patch.object(firetv, "_adb", return_value=said):
            got = firetv.use_read()
        self.assertEqual(got["hw"], "HW5")
        self.assertIsNone(got["press_ago"])


if __name__ == "__main__":
    unittest.main()
