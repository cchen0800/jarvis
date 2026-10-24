"""The strip behind the TV copies the video on the screen.

Chris, 2026-10-24: "Is it possible to have a similar effect as like the
Govee strips that mimic the color on the screen?", then "yes build the first
one". The bedroom TV app reads the video inside the page (tvos/videosync.js)
and posts the strip's colours; homectl/videosync.py puts them on the strip.

What these hold: it is off until he turns it on; the switch wakes the strip
and a video never does; it plays only to a TV someone can see; a light show
keeps the strip's stream and wears the video in it, with one sender at a
time; the frames reach the strip and silence gives it back; and the phone
hears why a film cannot be copied.
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, lights, lightshow, strip, tvos, videosync, wallshow

ROOT = Path(__file__).resolve().parents[1]
BED = config.DEFAULT_ROOM
TV = "RGBIC TV Backlight"
LIVING_STRIP = "living room TV light"


def look(name: str) -> tuple:
    d = next(x for x in devmode.snapshot()["lights"] if x["name"] == name)
    return (d["on"], tuple(d["rgb"]), d["brightness"]) if d["on"] else (False,)


def wait_for(test, seconds: float = 3.0) -> None:
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


class _Video(unittest.TestCase):

    def setUp(self) -> None:
        strip.SYNC.stop()
        wallshow.stop(BED)
        devmode.reset()
        lights.clear_claims()
        lights.set_light(TV, on=True, brightness=35, color="warm")
        lights.clear_claims()
        self.before = look(TV)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for p in (mock.patch.object(videosync, "FILE", Path(folder.name) / "videosync.json"),
                  mock.patch.object(videosync.firetv, "awake", return_value=True),
                  mock.patch.object(videosync.firetv, "current_input", return_value=videosync.firetv.MINI_HW),
                  mock.patch.object(strip, "IDLE_S", 0.3),
                  # The simulator must never let a UDP packet out.
                  mock.patch.object(strip.lan, "_send")):
            p.start()
            self.addCleanup(p.stop)
        for kept in (videosync._seen, videosync._dark_until, videosync._said, videosync._fed, videosync._names):
            kept.clear()

    def tearDown(self) -> None:
        strip.SYNC.stop()
        wallshow.stop(BED)
        wallshow.wait(BED)
        lightshow._flag(None)

    def frame(self, colour: str = "ff0000", state: str = "playing", n: int = 12) -> dict:
        return videosync.frame(None, {"state": state, "strips": {TV: colour * n}})


class ItIsHisSwitchTests(_Video):

    def test_off_until_he_turns_it_on(self) -> None:
        self.assertFalse(videosync.is_on(BED))
        self.assertEqual(videosync.page(), {"ok": True, "on": False, "why": "off"})
        self.assertEqual(self.frame(), {"ok": True, "take": False, "why": "off"})
        self.assertFalse(strip.SYNC.status()["running"])
        self.assertEqual(look(TV), self.before)

    def test_on_hands_the_tv_app_the_script_and_the_strip(self) -> None:
        self.assertTrue(videosync.set_on(BED, True)["on"])
        got = videosync.page()
        self.assertTrue(got["on"])
        self.assertEqual(got["script"], (ROOT / "tvos" / "videosync.js").read_text())
        self.assertRegex(got["version"], r"^[0-9a-f]{12}$")
        self.assertEqual([s["name"] for s in got["layout"]["strips"]], [TV],
                         "the strip behind the TV, not the light bars")
        self.assertEqual(len(got["layout"]["strips"][0]["points"]), 12)
        self.assertEqual(got["layout"]["lead_s"], -0.4)
        self.assertEqual(got["every_s"], 0.05)

    def test_the_switch_wakes_a_strip_that_is_off(self) -> None:
        lights.set_light(TV, on=False)
        videosync.set_on(BED, True)
        self.assertEqual(look(TV)[0], True, "he asked for the strip to follow the video")

    def test_off_hands_the_strip_back_at_once(self) -> None:
        videosync.set_on(BED, True)
        self.assertTrue(self.frame()["take"])
        self.assertTrue(strip.SYNC.status()["running"])
        videosync.set_on(BED, False)
        self.assertFalse(strip.SYNC.status()["running"])
        wait_for(lambda: look(TV) == self.before)

    def test_the_living_room_is_not_built_yet(self) -> None:
        self.assertFalse(videosync.page("living room")["on"])
        with self.assertRaises(ValueError):
            videosync.set_on("living room", True)
        self.assertEqual(videosync.status("living room")["built"], False)


class TheFramesReachTheStripTests(_Video):

    def setUp(self) -> None:
        super().setUp()
        videosync.set_on(BED, True)

    def test_a_frame_lights_the_strip_and_silence_gives_it_back(self) -> None:
        got = self.frame("00ff00")
        self.assertEqual(got, {"ok": True, "take": True, "sent": [TV]})
        self.assertEqual(strip.SYNC.last_frame[TV], [(0, 255, 0)] * 12)
        self.assertTrue(lightshow.showing(), "glow and the voice lights yield")
        wait_for(lambda: not strip.SYNC.status()["running"])
        wait_for(lambda: look(TV) == self.before)

    def test_a_strip_that_is_off_stays_off(self) -> None:
        lights.set_light(TV, on=False)
        lights.clear_claims()
        with mock.patch.object(strip.express, "_snapshot", wraps=strip.express._snapshot) as read:
            self.assertEqual(self.frame(), {"ok": True, "take": False, "why": "The strip is off."})
            self.assertEqual(self.frame(), {"ok": True, "take": False, "why": "The strip is off."})
        self.assertEqual(read.call_count, 1, "an off strip is not read 20 times a second")
        self.assertEqual(look(TV), (False,))
        self.assertFalse(strip.SYNC.status()["running"])
        self.assertEqual(videosync.status(BED)["note"], "The strip is off.")

    def test_only_this_rooms_strip(self) -> None:
        got = videosync.frame(None, {"state": "playing", "strips": {LIVING_STRIP: "ff0000" * 15}})
        self.assertFalse(got["take"])
        self.assertFalse(strip.SYNC.status()["running"])

    def test_a_bad_frame_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            videosync.frame(None, {"state": "playing", "strips": {TV: "not a colour"}})
        self.assertEqual(videosync.frame(None, {"state": "none"}), {"ok": True, "take": False})

    def test_the_tv_app_reaches_it(self) -> None:
        text = (ROOT / "server.py").read_text()
        for route in ('"/tvos/api/videosync/page"', '"/tvos/api/videosync/frame"', '"/videosync"'):
            self.assertIn(route, text)
        self.assertIn('"/tvos/api/videosync/frame", "/tvos/api/videosync/page"', text,
                      "20 frames a second stay out of the log")


class OnlyWhileSomeoneSeesItTests(_Video):

    def setUp(self) -> None:
        super().setUp()
        videosync.set_on(BED, True)

    def test_a_tv_that_is_off(self) -> None:
        videosync.firetv.awake.return_value = None
        self.assertEqual(videosync.page(), {"ok": True, "on": False, "why": "The TV is off."})
        self.assertEqual(self.frame()["why"], "The TV is off.")
        self.assertFalse(strip.SYNC.status()["running"])

    def test_a_tv_on_another_input(self) -> None:
        videosync.firetv.current_input.return_value = None     # a Fire TV app has the screen
        self.assertEqual(videosync.page()["why"], "The TV shows something else.")
        self.assertFalse(self.frame()["take"])

    def test_the_tv_is_asked_once_in_thirty_seconds(self) -> None:
        for _ in range(5):
            self.frame()
        self.assertEqual(videosync.firetv.awake.call_count, 1)

    def test_a_check_that_breaks_is_not_a_reason_to_go_dark(self) -> None:
        videosync.firetv.awake.side_effect = RuntimeError("adb is busy")
        self.assertTrue(videosync.page()["on"])


class AShowKeepsTheStripTests(_Video):

    def setUp(self) -> None:
        super().setUp()
        videosync.set_on(BED, True)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for p in (mock.patch.object(wallshow, "SAVED_FILE", Path(folder.name) / "wallshow.json"),
                  mock.patch.object(wallshow, "SPEED_FILE", Path(folder.name) / "wallshow_speed.json")):
            p.start()
            self.addCleanup(p.stop)

    def test_his_show_wears_the_video_on_the_strip(self) -> None:
        wallshow.start("ocean", room=BED)
        got = self.frame("00ff00")
        self.assertEqual(got, {"ok": True, "take": True, "via": "show"})
        self.assertFalse(strip.SYNC.status()["running"], "one sender: the show")
        self.assertEqual(wallshow.status(BED)["screen"], [TV])
        self.assertEqual(wallshow.playing(BED), "ocean", "his show plays on")

    def test_a_show_he_starts_mid_video_takes_the_stream_quietly(self) -> None:
        self.assertTrue(self.frame()["take"])
        self.assertTrue(strip.SYNC.status()["running"])
        with mock.patch.object(strip, "end") as ended:
            wallshow.start("ocean", room=BED)
            self.assertEqual(self.frame()["via"], "show")
            self.assertFalse(strip.SYNC.status()["running"])
            time.sleep(strip.IDLE_S + 0.3)
        ended.assert_not_called()   # a stop packet would end the show's stream
        self.assertEqual(wallshow.playing(BED), "ocean")

    def test_a_theme_only_frame_still_leaves_his_show_alone(self) -> None:
        wallshow.start("ocean", room=BED)
        self.assertFalse(wallshow.screen_frame(BED, {TV: "00ff00" * 12})["take"],
                         "the screensaver's strip is for a theme's show only")


class ThePhoneHearsWhyTests(_Video):

    def setUp(self) -> None:
        super().setUp()
        videosync.set_on(BED, True)

    def test_a_protected_film_is_said(self) -> None:
        videosync.frame(None, {"state": "protected"})
        got = videosync.status(BED)
        self.assertEqual(got["state"], "protected")
        self.assertEqual(got["note"], "This app locks its picture, so the strip can't copy it.")

    def test_a_site_that_will_not_be_read_is_said(self) -> None:
        videosync.frame(None, {"state": "locked"})
        self.assertEqual(videosync.status(BED)["note"], "This site doesn't let its video be read.")

    def test_a_video_that_copies_needs_no_words(self) -> None:
        self.frame()
        got = videosync.status(BED)
        self.assertEqual(got["state"], "playing")
        self.assertIsNone(got["note"])

    def test_old_news_is_dropped(self) -> None:
        videosync.frame(None, {"state": "protected"})
        videosync._said[BED]["at"] -= videosync.SAID_FRESH_S + 1
        self.assertIsNone(videosync.status(BED)["note"])

    def test_the_bedroom_remote_shows_the_switch(self) -> None:
        self.assertIn("videosync", tvos.FEATURES)
        html = (ROOT / "web" / "remote.html").read_text()
        self.assertIn('data-needs="videosync"', html)


class TheSyncCanLeaveAStripDarkTests(_Video):

    def test_wake_false_with_every_strip_off_starts_nothing(self) -> None:
        lights.set_light(TV, on=False)
        lights.clear_claims()
        with self.assertRaises(strip.Dark):
            strip.SYNC.frame({"strips": {TV: "ff0000" * 12}}, wake=False)
        self.assertFalse(strip.SYNC.status()["running"])
        self.assertEqual(look(TV), (False,))

    def test_let_go_sends_no_stop_and_puts_nothing_back(self) -> None:
        strip.SYNC.frame({"strips": {TV: "ff0000" * 12}})
        lights.set_light(TV, color="blue")
        mine = look(TV)
        with mock.patch.object(strip, "end") as ended:
            self.assertEqual(strip.SYNC.let_go([TV, "Nope"]), [TV])
            time.sleep(strip.IDLE_S + 0.3)
        ended.assert_not_called()
        self.assertFalse(strip.SYNC.status()["running"])
        self.assertEqual(look(TV), mine)


if __name__ == "__main__":
    unittest.main()
