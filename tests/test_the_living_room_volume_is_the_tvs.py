"""The living room's volume is the TV's own (homectl/livingtv.py, server.py).

Chris, 2026-10-13: "the volume control for the living room ... doesn't seem
to work". The phone's slider set the P3's Windows volume. The PS5 was on
screen, so nothing anyone heard changed, and the TV's own number (the one
its remote turns) was out of reach. Now the Mini answers every volume press
for the living room from the TV, over adb, and the P3 never sees one.

A pretend TV stands in for adb here. It keeps a level and a mute, takes the
calls the module sends, and answers the read the module makes.
"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import livingtv
from homectl import livingroom_gateway as gw
from tests.test_aaron_has_the_living_room_remote import AtTheDoor, ask


class PretendTv:
    def __init__(self, level=20, muted=False):
        self.level, self.muted = level, muted
        self.sent: list[str] = []
        self.silent = self.stuck = False

    def run(self, *args, timeout=8):
        if args[0] == "devices":
            return 0, f"List of devices attached\n{livingtv.ADDR}\tdevice\n"
        if args[0] == "connect":
            return 0, "connected"
        if self.silent:
            return 1, "error: device offline"
        cmd = " ".join(args[2:])
        self.sent.append(cmd)
        m = re.search(r"--set (\d+)", cmd)
        if m and not self.stuck:
            self.level = int(m[1])
        if "--adj raise" in cmd:
            self.level = min(100, self.level + 1)
        if "--adj lower" in cmd:
            self.level = max(0, self.level - 1)
        if "KEYCODE_VOLUME_MUTE" in cmd:
            self.muted = not self.muted
        if "dumpsys audio" in cmd:
            return 0, (f"   Muted: {str(self.muted).lower()}\n   Max: 100\n"
                       f"   streamVolume:{self.level}\n")
        return 0, ""


class TvBase(unittest.TestCase):
    def setUp(self):
        self.tv = PretendTv()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        for p in (patch.object(livingtv, "_faked", lambda: False),
                  patch.object(livingtv, "_on_network", lambda timeout=1.0: not self.tv.silent),
                  patch.object(livingtv, "_run", lambda *a, **k: self.tv.run(*a, **k)),
                  patch.object(livingtv, "STORE", Path(self.dir.name) / "firetv.json")):
            p.start()
            self.addCleanup(p.stop)
        livingtv._allowed.update(at=0.0, ok=False)
        livingtv._level.update(level=None, max=100, muted=None, at=0.0)


class TheTvsOwnNumber(TvBase):
    def test_a_read_is_the_tvs_level_top_and_mute(self):
        self.tv.level, self.tv.muted = 27, True
        self.assertEqual(livingtv.volume_level(),
                         {"ok": True, "level": 27, "max": 100, "muted": True})

    def test_a_set_lands_on_the_tv_and_is_read_back(self):
        got = livingtv.volume_set(31)
        self.assertTrue(got["ok"])
        self.assertEqual(got["volume"]["level"], 31)
        self.assertEqual(self.tv.level, 31)
        self.assertIn("cmd media_session volume --stream 3 --set 31", self.tv.sent[-1])
        self.assertEqual(len(self.tv.sent), 1, "the set and its read go in one call")

    def test_a_set_is_held_inside_the_range(self):
        livingtv.volume_set(250)
        self.assertEqual(self.tv.level, 100)
        livingtv.volume_set(-4)
        self.assertEqual(self.tv.level, 0)

    def test_a_tv_that_stayed_put_is_not_called_set(self):
        self.tv.stuck = True
        got = livingtv.volume_set(40)
        self.assertFalse(got["ok"])
        self.assertEqual(got["volume"]["level"], 20)

    def test_up_and_down_are_one_step_of_the_quick_call(self):
        self.assertEqual(livingtv.volume_key("up")["volume"]["level"], 21)
        self.assertIn("--adj raise", self.tv.sent[-1])
        self.assertEqual(livingtv.volume_key("down")["volume"]["level"], 20)
        self.assertIn("--adj lower", self.tv.sent[-1])

    def test_mute_is_the_tvs_own_key_and_says_which_way_it_went(self):
        self.assertEqual(livingtv.volume_key("mute")["message"], "Muted")
        self.assertIn("KEYCODE_VOLUME_MUTE", self.tv.sent[-1])
        self.assertEqual(livingtv.volume_key("mute")["message"], "Sound on")

    def test_a_silent_tv_says_so_in_words(self):
        self.tv.silent = True
        for got in (livingtv.volume_level(), livingtv.volume_set(30), livingtv.volume_key("up")):
            self.assertFalse(got["ok"])
            self.assertEqual(got["error"], "The living room TV is not answering.")

    def test_a_tv_this_room_turned_off_is_called_off(self):
        livingtv._write({"off_at": 1.0})
        self.tv.silent = True
        self.assertEqual(livingtv.volume_level()["error"], "The living room TV is off.")

    def test_the_status_level_asks_the_tv_nothing(self):
        self.assertIsNone(livingtv.volume_known())
        livingtv.volume_level()
        sent = len(self.tv.sent)
        known = livingtv.volume_known()
        self.assertEqual((known["level"], known["max"]), (20, 100))
        self.assertIn("age", known)
        self.assertEqual(len(self.tv.sent), sent)

    def test_a_dev_run_has_no_tv_volume(self):
        self.assertTrue(livingtv.has_volume())
        with patch.object(livingtv, "_faked", lambda: True):
            self.assertFalse(livingtv.has_volume())


class P3:
    """The P3 behind the gateway: Windows' volume, and every call it got."""
    def __init__(self):
        self.got: list[tuple[str, str, bytes | None]] = []

    def request(self, path, method, body=None):
        self.got.append((path, method, body))
        if path.endswith("/api/status"):
            out = {"connected": True, "title": "Home", "features": ["media", "volume"],
                   "volume": {"level": 7, "max": 100, "muted": False, "age": 1.0}}
        elif path.endswith("/api/volume"):
            out = {"ok": True, "level": 7, "max": 100, "muted": False}
        else:
            out = {"ok": True, "message": "Sent"}
        return 200, json.dumps(out).encode(), "application/json", None


class AtTheMini(AtTheDoor, TvBase):
    """The phone's calls, through the door, the way the phone sends them."""
    def setUp(self):
        AtTheDoor.setUp(self)
        TvBase.setUp(self)
        self.p3 = P3()
        self.pressed: list = []
        for p in (patch.object(gw.Gateway, "from_file", return_value=self.p3),
                  patch.object(server, "_living_watch",
                               lambda tail, body, via="web": self.pressed.append(tail)),
                  patch.object(server, "_living_tv_follow", return_value=False)):
            p.start()
            self.addCleanup(p.stop)

    def post(self, *actions):
        code, _, out = ask("/living-room/api/actions", body={"actions": list(actions)})
        return code, json.loads(out)

    def test_the_slider_sets_the_tv_and_the_p3_never_hears_it(self):
        code, out = self.post({"type": "volume", "level": 33})
        self.assertEqual(code, 200)
        self.assertEqual(out["volume"]["level"], 33)
        self.assertEqual(self.tv.level, 33)
        self.assertEqual(self.p3.got, [])

    def test_the_slider_opens_on_the_tvs_number(self):
        self.tv.level = 24
        code, _, out = ask("/living-room/api/volume")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(out)["level"], 24)
        self.assertEqual(self.p3.got, [])

    def test_plus_minus_and_mute_reach_the_tv(self):
        self.post({"type": "key", "key": "volume_up"})
        self.assertEqual(self.tv.level, 21)
        self.post({"type": "key", "key": "mute"})
        self.assertTrue(self.tv.muted)
        self.assertEqual(self.p3.got, [])

    def test_a_volume_press_is_still_in_the_record(self):
        self.post({"type": "key", "key": "volume_down"})
        self.assertEqual(self.pressed, ["/api/actions"])

    # The phone sends the presses made in one moment together, so a Mute
    # can ride with an arrow. Until 2026-10-21 such a press went to the P3
    # whole, and its Mute muted Windows while the TV played on.
    def sent_to_p3(self):
        return [json.loads(body)["actions"] for path, _m, body in self.p3.got
                if path.endswith("/api/actions")]

    def test_a_mute_sent_with_an_arrow_mutes_the_tv_and_the_p3_gets_the_arrow(self):
        code, out = self.post({"type": "key", "key": "right"}, {"type": "key", "key": "mute"})
        self.assertEqual(code, 200)
        self.assertTrue(self.tv.muted)
        self.assertEqual(self.sent_to_p3(), [[{"type": "key", "key": "right"}]])
        self.assertTrue(out["ok"])
        self.assertEqual(out["message"], "Muted", "the phone says what the TV did")
        self.assertTrue(out["volume"]["muted"])

    def test_a_level_sent_with_home_sets_the_tv_and_the_p3_goes_home(self):
        self.post({"type": "volume", "level": 50}, {"type": "home"})
        self.assertEqual(self.tv.level, 50)
        self.assertEqual(self.sent_to_p3(), [[{"type": "home"}]])

    def test_the_p3s_part_still_does_what_a_press_does_after(self):
        followed = []
        with patch.object(server, "_living_after", followed.append):
            self.post({"type": "launch", "app": "netflix"}, {"type": "key", "key": "volume_up"})
        self.assertEqual(followed, [[{"type": "launch", "app": "netflix"}]])
        self.assertEqual(self.tv.level, 21)

    def test_a_silent_tv_still_lets_the_rest_go_and_says_so(self):
        self.tv.silent = True
        code, out = self.post({"type": "key", "key": "down"}, {"type": "key", "key": "mute"})
        self.assertEqual(code, 503)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "The living room TV is not answering.")
        self.assertEqual(self.sent_to_p3(), [[{"type": "key", "key": "down"}]])

    def test_a_bad_level_beside_a_press_sends_nothing_anywhere(self):
        code, _ = self.post({"type": "key", "key": "up"}, {"type": "volume", "level": 140})
        self.assertEqual(code, 400)
        self.assertEqual(self.tv.sent, [])
        self.assertEqual(self.p3.got, [])

    def test_a_level_out_of_range_is_refused_and_sends_nothing(self):
        for level in (101, -1, "loud", True, None):
            code, _ = self.post({"type": "volume", "level": level})
            self.assertEqual(code, 400, level)
        self.assertEqual(self.tv.sent, [])
        self.assertEqual(self.p3.got, [])

    def test_a_silent_tv_is_an_error_the_phone_shows(self):
        self.tv.silent = True
        code, out = self.post({"type": "volume", "level": 30})
        self.assertEqual(code, 503)
        self.assertEqual(out["error"], "The living room TV is not answering.")
        self.assertEqual(self.p3.got, [], "the P3's volume is not the fallback")

    def test_the_status_carries_the_tvs_level_not_windows(self):
        _, _, out = ask("/living-room/api/status")
        self.assertNotIn("volume", json.loads(out), "no level read yet: the phone asks for one")
        livingtv.volume_set(18)
        _, _, out = ask("/living-room/api/status")
        status = json.loads(out)
        self.assertEqual(status["volume"]["level"], 18)
        self.assertIn("volume_level", status["features"])
        self.assertEqual(status["features"].count("volume"), 1)
        self.assertEqual(status["title"], "Home")

    def test_a_dev_run_keeps_the_p3s_volume(self):
        with patch.object(livingtv, "_faked", lambda: True):
            self.post({"type": "volume", "level": 9})
            _, _, out = ask("/living-room/api/status")
        self.assertEqual(self.tv.sent, [])
        self.assertEqual(len(self.p3.got), 2)
        self.assertEqual(json.loads(out)["volume"]["level"], 7)

    def test_a_fault_here_sends_the_press_on_to_the_p3(self):
        with patch.object(server, "_living_volume", side_effect=RuntimeError("boom")):
            code, _ = self.post({"type": "volume", "level": 9})
        self.assertEqual(code, 200)
        self.assertEqual(len(self.p3.got), 1)

    def test_the_wifi_line_sets_the_tv_too(self):
        code, out = server._rtc_run("living", [{"type": "volume", "level": 26}])
        self.assertEqual(code, 200)
        self.assertEqual(out["volume"]["level"], 26)
        self.assertEqual(self.tv.level, 26)
        self.assertEqual(self.p3.got, [])

    def test_the_wifi_line_splits_a_mixed_press_too(self):
        code, out = server._rtc_run("living", [{"type": "key", "key": "mute"}, {"type": "key", "key": "left"}])
        self.assertEqual(code, 200)
        self.assertTrue(self.tv.muted)
        self.assertEqual(self.sent_to_p3(), [[{"type": "key", "key": "left"}]])


if __name__ == "__main__":
    unittest.main()
