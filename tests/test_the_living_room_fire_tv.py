"""The living room TV is a Fire TV, worked over adb (homectl/livingtv.py).

A pretend TV stands in for adb here: it keeps a panel, a live input and a
list of the keys it got, and answers the three reads the module makes.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
from homectl import livingtv


class PretendFireTv:
    def __init__(self, on=True, hw="HW3", state="device", app=False):
        self.on, self.hw, self.state, self.app = on, hw, state, app
        self.keys, self.intents, self.silent = [], [], False

    def run(self, *args, timeout=8):
        if args[0] == "devices":
            return 0, f"List of devices attached\n{livingtv.ADDR}\t{self.state}\n" if self.state else ""
        if args[0] == "connect":
            return 0, "connected"
        if self.silent:
            return 1, "error: device offline"
        cmd = " ".join(args[2:])
        if "keyevent" in cmd:
            self.keys.append(args[-1])
            if args[-1] == "KEYCODE_SLEEP":
                self.on = False
            if args[-1] == "KEYCODE_WAKEUP":
                self.on = True
            return 0, ""
        if "am start" in cmd:
            self.intents.append(cmd)
            self.hw, self.app = cmd.split("%2F")[-1].split()[0], False
            return 0, "Starting"
        top = "com.netflix.ninja/.MainActivity" if self.app else livingtv.PLAYER
        return 0, (f"  mScreenState={'ON' if self.on else 'OFF'}\n"
                   f"    mResumedActivity: ActivityRecord{{1 u0 {top} t1}}\n"
                   f"      inputId: {livingtv.SERVICE}{self.hw}\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tv = PretendFireTv()
        self.dir = tempfile.TemporaryDirectory()
        for p in (patch.object(livingtv, "_faked", lambda: False),
                  patch.object(livingtv, "_run", lambda *a, **k: self.tv.run(*a, **k)),
                  patch.object(livingtv, "STORE", Path(self.dir.name) / "firetv.json"),
                  patch.object(livingtv.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)
        livingtv._allowed.update(at=0.0, ok=False)
        livingtv._wake.update(at=0.0, ok=None)
        self.addCleanup(self.dir.cleanup)


class WhatTheTvSays(Base):
    def test_a_lit_tv_on_hdmi_2_shows_jarvis(self):
        got = livingtv.status()
        self.assertTrue(got["on"])
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(got["showing"], "Jarvis")

    def test_the_ps5_is_hdmi_3_by_name(self):
        with patch.object(livingtv, "CAN_SWITCH", True):
            names = {i["id"]: i["name"] for i in livingtv.status()["inputs"]}
        self.assertEqual(names, {"HDMI_1": "HDMI 1", "HDMI_2": "Jarvis", "HDMI_3": "PS5"})

    def test_the_phone_is_offered_no_input_the_tv_will_not_take(self):
        got = livingtv.status()
        self.assertEqual(got["inputs"], [])
        self.assertEqual(got["showing"], "Jarvis")

    def test_an_app_on_the_tv_is_no_input(self):
        self.tv.app = True
        got = livingtv.status()
        self.assertIsNone(got["input"])
        self.assertEqual(got["showing"], "an app on the TV")

    def test_a_dark_panel_is_off(self):
        self.tv.on = False
        self.assertIs(livingtv.status()["on"], False)

    def test_a_silent_tv_is_not_called_off(self):
        livingtv.status()
        self.tv.silent = True
        got = livingtv.status()
        self.assertIs(got["reachable"], False)
        self.assertIsNone(got["on"])

    def test_a_tv_that_has_not_allowed_us_gets_no_command(self):
        self.tv.state = "unauthorized"
        self.assertIs(livingtv.status()["paired"], False)
        livingtv.off()
        livingtv.on()
        livingtv.switch("ps5")
        self.assertEqual(self.tv.keys + self.tv.intents, [])


class Presses(Base):
    def test_off_sends_sleep_and_reads_the_panel(self):
        got = livingtv.off()
        self.assertEqual(self.tv.keys, ["KEYCODE_SLEEP"])
        self.assertIs(got["on"], False)

    def test_off_on_a_dark_tv_sends_no_key(self):
        self.tv.on = False
        livingtv.off()
        self.assertEqual(self.tv.keys, [])

    def test_a_tv_silent_after_our_off_reads_off(self):
        livingtv.off()
        self.tv.silent = True
        self.assertIs(livingtv.status()["on"], False)

    def test_on_wakes_it_and_turns_it_to_jarvis(self):
        self.tv.on, self.tv.hw = False, "HW4"
        got = livingtv.on()
        self.assertEqual(self.tv.keys, ["KEYCODE_WAKEUP"])
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(livingtv.wake_state(), "woke")

    def test_on_already_on_jarvis_sends_nothing(self):
        livingtv.on()
        self.assertEqual(self.tv.keys + self.tv.intents, [])

    def test_a_tv_that_never_answers_fails_the_wake(self):
        livingtv.status()
        self.tv.silent = True
        got = livingtv.on(wait=0)
        self.assertIs(got["ok"], False)
        self.assertEqual(livingtv.wake_state(), "failed")

    def test_switch_reads_back_what_the_tv_shows(self):
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertIn("HW4", self.tv.intents[0])

    def test_a_tv_that_refuses_the_switch_says_so(self):
        self.tv.run_real = self.tv.run
        def run(*a, **k):
            if "am" in a and "start" in a:
                return 0, "SecurityException"
            return self.tv.run_real(*a, **k)
        with patch.object(livingtv, "_run", run):
            got = livingtv.switch("ps5")
        self.assertIs(got["ok"], False)
        self.assertEqual(got["input"], "HDMI_2")

    def test_an_unknown_input_is_refused(self):
        self.assertIs(livingtv.switch("HDMI_9")["ok"], False)

    def test_pair_remembers_the_first_yes(self):
        got = livingtv.pair()
        self.assertTrue(got["paired"])
        self.assertTrue(livingtv._read()["allowed"])


class TheServerUsesIt(unittest.TestCase):
    def test_the_power_key_goes_to_the_fire_tv_module(self):
        import server
        self.assertIs(server.livingtv, livingtv)
        self.assertFalse(hasattr(server, "lgtv"))


if __name__ == "__main__":
    unittest.main()
