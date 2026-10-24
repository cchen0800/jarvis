"""The phone shows each TV's power and input as they change, and both TVs
turn on, off and change input as fast as the hardware lets them.

Chris, 2026-10-23: "Do significant work on the wake up and the turn off and
switching the inputs on the TV going as fast as possible. as smooth as
possible, the remote should reflect the state of the TV as much as possible."

Before: the phone read each TV once every 30 seconds. The press record has
Turn on pressed seven times in five minutes, and a living room input change
of 11 to 19 seconds. The bedroom TV in standby left the Wi-Fi, where no adb
key could reach it.
"""
from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import devmode, firetv, tvwatch, wol


class AWatch(unittest.TestCase):
    def setUp(self) -> None:
        self.tv = {"reachable": True, "on": False, "input": None}
        self.reads = 0

        def read():
            self.reads += 1
            return dict(self.tv)
        self.watch = tvwatch.Watch("test", read, slow=30.0)

    def test_a_waiting_phone_hears_the_change_at_once(self) -> None:
        first = self.watch.refresh()
        got = {}

        def phone():
            got.update(self.watch.wait(first["version"], timeout=5))
        t = threading.Thread(target=phone)
        t.start()
        time.sleep(0.1)
        self.tv["on"] = True
        t0 = time.time()
        self.watch.refresh()
        t.join(2)
        self.assertTrue(got.get("on"))
        self.assertLess(time.time() - t0, 0.5)

    def test_a_read_that_changed_nothing_wakes_no_phone(self) -> None:
        first = self.watch.refresh()
        self.watch.refresh()
        self.assertEqual(self.watch.seen()["version"], first["version"])
        t0 = time.time()
        self.watch.wait(first["version"], timeout=0.3)
        self.assertGreaterEqual(time.time() - t0, 0.25)

    def test_a_press_shows_on_every_phone_before_the_tv_moves(self) -> None:
        first = self.watch.refresh()
        self.watch.begin("on")
        seen = self.watch.wait(first["version"], timeout=1)
        self.assertEqual(seen["busy"]["what"], "on")
        self.assertFalse(seen["on"], "the TV has not moved yet")

    def test_the_mark_clears_with_the_new_picture_in_one_change(self) -> None:
        self.watch.refresh()
        self.watch.begin("on")
        busy = self.watch.seen()["version"]
        self.tv["on"] = True
        self.watch.end()
        seen = self.watch.seen()
        self.assertEqual(seen["version"], busy + 1)
        self.assertIsNone(seen["busy"])
        self.assertTrue(seen["on"])

    def test_a_looking_phone_makes_the_reads_fast(self) -> None:
        self.assertEqual(self.watch.interval(), 30.0)
        self.watch.wait(None, timeout=0)
        self.assertEqual(self.watch.interval(), tvwatch.FAST_S)

    def test_a_press_keeps_the_reads_fast_a_while_after(self) -> None:
        with self.watch.acting("off"):
            self.assertEqual(self.watch.interval(), tvwatch.FAST_S)
        self.assertEqual(self.watch.interval(), tvwatch.FAST_S)

    def test_a_read_that_fails_is_unreachable_not_a_crash(self) -> None:
        watch = tvwatch.Watch("bad", lambda: 1 / 0, slow=30.0)
        self.assertFalse(watch.refresh()["reachable"])

    def test_a_wait_is_never_longer_than_the_phone_waits(self) -> None:
        first = self.watch.refresh()
        t0 = time.time()
        with mock.patch.object(tvwatch, "WAIT_MAX_S", 0.2):
            self.watch.wait(first["version"], timeout=99)
        self.assertLess(time.time() - t0, 1.0)


class TheBedroomPicture(unittest.TestCase):
    """firetv.read: power, input and app in one adb call."""

    def picture(self, screen, top, session=""):
        return firetv._picture(screen, top, session)

    def test_on_the_mini(self) -> None:
        got = self.picture("mScreenState=ON", "ResumedActivity: x " + firetv.PLAYER,
                           "inputId: com.mediatek.tvinput/.hdmi.HDMIInputService/HW5")
        self.assertEqual((got["on"], got["input"], got["hw"]), (True, "mini", "HW5"))
        self.assertIn("Mac Mini", got["showing"])

    def test_a_tv_app_has_no_input(self) -> None:
        got = self.picture("mScreenState=ON", "ResumedActivity: com.netflix.ninja/.Main",
                           "inputId: x/HW5")
        self.assertEqual((got["input"], got["app"], got["showing"]), (None, "netflix", "netflix"))

    def test_a_dark_panel_shows_nothing(self) -> None:
        got = self.picture("mScreenState=OFF", "ResumedActivity: " + firetv.PLAYER, "inputId: x/HW5")
        self.assertEqual((got["on"], got["input"], got["showing"]), (False, None, ""))

    def test_on_suspend_is_not_on(self) -> None:
        self.assertFalse(self.picture("mScreenState=ON_SUSPEND", "")["on"])

    def test_one_adb_call_on_the_real_tv(self) -> None:
        out = ("  mScreenState=ON\n    mResumedActivity: ActivityRecord{1 u0 "
               + firetv.PLAYER + " t1}\n      inputId: com.mediatek.tvinput/.hdmi.HDMIInputService/HW4\n")
        with mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv, "_adb", return_value=out) as adb, \
             mock.patch.object(firetv._FAST, "warm"), \
             mock.patch.dict(firetv._MAC, learned=True):
            got = firetv.read()
        adb.assert_called_once()
        self.assertEqual(got["input"], "hdmi1")

    def test_a_tv_off_the_wifi_reads_unreachable(self) -> None:
        with mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv, "_adb", side_effect=RuntimeError("TV unreachable")):
            got = firetv.read()
        self.assertFalse(got["reachable"])
        self.assertTrue(got["can_wake"])

    def test_the_pretend_tv_reads_the_same_way(self) -> None:
        devmode.reset()
        firetv.on()
        got = firetv.read()
        self.assertEqual((got["on"], got["input"]), (True, "mini"))


class TheBedroomWakesFromOffTheWifi(unittest.TestCase):
    """In standby the bedroom TV leaves the Wi-Fi (2026-10-23)."""

    def setUp(self) -> None:
        self.net = {"up": False, "lit": None, "packets": 0, "keys": []}
        net = self.net

        def packet():
            net["packets"] += 1
            if net["packets"] >= 2:          # back on the Wi-Fi after two
                net["up"], net["lit"] = True, False
            return True

        def key(name):
            net["keys"].append(name)
            if name == "KEYCODE_WAKEUP" and net["up"]:
                net["lit"] = True
            if name == "KEYCODE_SLEEP" and net["up"]:
                net["lit"] = False
        for p in (mock.patch.object(firetv.devmode, "faking", return_value=False),
                  mock.patch.object(firetv, "wake_packet", side_effect=packet),
                  mock.patch.object(firetv, "_on_network", side_effect=lambda timeout=1.0: net["up"]),
                  mock.patch.object(firetv, "awake", side_effect=lambda: net["lit"] if net["up"] else None),
                  mock.patch.object(firetv, "_key", side_effect=key),
                  mock.patch.object(firetv.subprocess, "run"),
                  mock.patch.object(firetv.time, "sleep"),
                  mock.patch.object(firetv, "WOL_EVERY", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def test_turn_on_sends_wake_packets_then_lights_the_panel(self) -> None:
        got = firetv.power(True)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["via"], "wake packet")
        self.assertGreaterEqual(self.net["packets"], 2)
        self.assertEqual(self.net["keys"], ["KEYCODE_WAKEUP"])

    def test_a_tv_that_never_comes_back_says_so(self) -> None:
        with mock.patch.object(firetv, "WAKE_NET_S", 0.05):
            self.net["packets"] = -10**9
            got = firetv.power(True)
        self.assertFalse(got["ok"])
        self.assertIn("own remote", got["error"])
        self.assertEqual(self.net["keys"], [], "a key went to a TV off the Wi-Fi")

    def test_off_on_a_tv_off_the_wifi_is_already_off(self) -> None:
        got = firetv.power(False)
        self.assertEqual(got["via"], "off the Wi-Fi")
        self.assertEqual(self.net["keys"], [])

    def test_the_packet_is_the_cards_number_sixteen_times(self) -> None:
        data = wol.packet("a8:4a:63:c0:19:16")
        self.assertEqual(len(data), 6 + 16 * 6)
        self.assertEqual(data[6:12], bytes.fromhex("a84a63c01916"))
        self.assertIsNone(wol.packet("not a number"))


class TheBedroomTurnsOnWithOneRequest(unittest.TestCase):
    """The switch service's request wakes a dark panel straight onto HDMI 2:
    lit in 1.5 s, on the Mini in 2.2 s on the real TV (2026-10-23). The old
    turn-on (a wake key, its wait, then the change) took 6 to 23 s."""

    def setUp(self) -> None:
        for p in (mock.patch.object(firetv.devmode, "faking", return_value=False),
                  mock.patch.object(firetv, "awake", return_value=False),
                  mock.patch.object(firetv, "_kiosk_home_running", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def test_a_dark_tv_wakes_onto_the_mini_with_one_request(self) -> None:
        with mock.patch.object(firetv, "_direct", return_value=True) as direct, \
             mock.patch.object(firetv, "power") as power, \
             mock.patch.object(firetv, "_key") as key:
            got = firetv.on()
        self.assertEqual(got["via"], "one request")
        direct.assert_called_once_with(firetv.MINI_HW, lit=True)
        power.assert_not_called()
        key.assert_not_called()

    def test_a_request_that_did_not_wake_it_falls_back_to_the_key(self) -> None:
        with mock.patch.object(firetv, "_direct", return_value=False), \
             mock.patch.object(firetv, "power", return_value={"ok": True}) as power, \
             mock.patch.object(firetv, "switch_input", return_value={"ok": True, "via": "direct"}):
            got = firetv.on()
        power.assert_called_once_with(True)
        self.assertTrue(got["ok"])


class AnOffTheTvIgnoredGoesAgainTheSureWay(unittest.TestCase):
    """2026-10-23: a bedroom Off answered "off" and the panel stayed lit.
    The fast program took the key and the TV never pressed it."""

    def test_the_bedroom_sends_sleep_again_the_old_way(self) -> None:
        lit = {"now": True}
        sent = []

        def adb(*args, **kw):
            if "keyevent" in args:
                sent.append(args[-1])
                lit["now"] = False          # the sure way works
            return ""
        with mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv._FAST, "send", return_value=True), \
             mock.patch.object(firetv, "_adb", side_effect=adb), \
             mock.patch.object(firetv, "awake", side_effect=lambda: lit["now"]), \
             mock.patch.object(firetv, "_route_changed"), \
             mock.patch.object(firetv.time, "sleep"):
            got = firetv.power(False)
        self.assertTrue(got["ok"])
        self.assertEqual(got["key"], "fast+old")
        self.assertEqual(sent, ["KEYCODE_SLEEP"])

    def test_a_panel_that_never_goes_dark_is_not_called_off(self) -> None:
        with mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv._FAST, "send", return_value=True), \
             mock.patch.object(firetv, "_adb", return_value=""), \
             mock.patch.object(firetv, "awake", return_value=True), \
             mock.patch.object(firetv, "_route_changed"), \
             mock.patch.object(firetv.time, "sleep"):
            got = firetv.power(False)
        self.assertFalse(got["ok"])
        self.assertIn("did not turn off", got["error"])


class TheWatchRoutes(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()

    def test_the_bedroom_watch_answers_with_the_tv_and_its_lock(self) -> None:
        out = server._tv_watch("bedroom", {})
        self.assertIn("version", out)
        self.assertIn("lock", out["tv"])
        self.assertIn("on", out["tv"])

    def test_a_press_is_marked_busy_while_it_runs(self) -> None:
        seen = []
        real = firetv.power

        def power(on):
            seen.append(server.TVWATCH["bedroom"].seen()["busy"])
            return real(on)
        with mock.patch.object(firetv, "power", side_effect=power):
            server._tv_action({"action": "off"})
        self.assertEqual(seen[0]["what"], "off")
        self.assertIsNone(server.TVWATCH["bedroom"].seen()["busy"])

    def test_the_bedroom_watch_is_not_a_guest_path(self) -> None:
        self.assertNotIn("/tv/watch", server.REMOTE_PATHS)
        self.assertIn("/living-tv/watch", server.REMOTE_PATHS)


if __name__ == "__main__":
    unittest.main()
