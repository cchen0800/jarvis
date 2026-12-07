"""A press says what it did, and the camera is on the phone.

The record of presses for November 2026 had Click pressed 220 times on
Netflix, Prime Video and Hulu, often 3 to 15 times in a row with the page
the same. Three causes, all fixed on 2026-12-06:

- a click never said what it hit, so a click on nothing looked like a click
  on a button (`hit`, read just before the click)
- a video key that changed nothing answered "Full screen" in green, or
  nothing at all (`_media_missed`)
- the living room TV was asked a second time for an input only after 6 s

The same day Chris asked for the camera "somewhere in the app". The phone's
Home has a Camera row now, with a switch for recording (POST /cam/power).
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import guard
import server
from homectl import livingtv, tvos


class AVideoKeyThatMissed(unittest.TestCase):

    def test_full_screen_that_stayed_small_is_a_miss(self):
        self.assertTrue(server._media_missed("fullscreen", None, {"fullscreen": False}))
        self.assertEqual(server._media_missed("fullscreen", None, {"fullscreen": True}), "")

    def test_leaving_full_screen_is_checked_too(self):
        self.assertTrue(server._media_missed("exit_fullscreen", None, {"fullscreen": True}))
        self.assertEqual(server._media_missed("exit_fullscreen", None, {"fullscreen": False}), "")

    def test_play_and_pause_are_read_off_the_page(self):
        self.assertTrue(server._media_missed("pause", None, {"paused": False}))
        self.assertTrue(server._media_missed("play", None, {"paused": True}))
        self.assertEqual(server._media_missed("pause", None, {"paused": True}), "")

    def test_a_toggle_needs_a_read_from_before_it(self):
        self.assertEqual(server._media_missed("toggle", None, {"paused": True}), "")
        was = {"found": True, "paused": True, "title": "A film"}
        self.assertTrue(server._media_missed("toggle", was, {"paused": True, "title": "A film"}))
        self.assertEqual(server._media_missed("toggle", was, {"paused": False, "title": "A film"}), "")

    def test_another_video_is_no_evidence(self):
        was = {"found": True, "paused": True, "title": "A film"}
        self.assertEqual(server._media_missed("toggle", was, {"paused": True, "title": "The next one"}), "")

    def test_a_page_that_cannot_say_gets_no_verdict(self):
        self.assertEqual(server._media_missed("fullscreen", None, {}), "")
        self.assertEqual(server._media_missed("fullscreen", None, {"fullscreen": False, "found": False}), "")
        self.assertEqual(server._media_missed("pause", None, {"paused": False, "ad": True}), "")

    def test_a_miss_reaches_the_phone_as_a_no(self):
        """The TV app says ok either way. A second look, then a plain no."""
        answers = [{"ok": True, "found": True, "fullscreen": False, "paused": False, "at": 3},
                   {"ok": True, "found": True, "fullscreen": False, "paused": False, "at": 4}]
        with mock.patch.object(server, "_act", side_effect=answers), \
                mock.patch.object(server, "_person_took_page"), \
                mock.patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                mock.patch.object(server.time, "sleep"):
            got = server._panel_media({"verb": "fullscreen"})
        self.assertFalse(got["ok"])
        self.assertIn("full screen", got["why"])

    def test_a_slow_player_is_not_called_a_miss(self):
        answers = [{"ok": True, "found": True, "fullscreen": False, "paused": False, "at": 3},
                   {"ok": True, "found": True, "fullscreen": True, "paused": False, "at": 4}]
        with mock.patch.object(server, "_act", side_effect=answers), \
                mock.patch.object(server, "_person_took_page"), \
                mock.patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                mock.patch.object(server.stage, "video"), \
                mock.patch.object(server.time, "sleep"):
            got = server._panel_media({"verb": "fullscreen"})
        self.assertTrue(got["ok"])
        self.assertTrue(got["fullscreen"])


class AClickSaysWhatItHit(unittest.TestCase):

    def _click(self, peek, click):
        sent = []

        def act(payload, timeout=None):
            sent.append(payload["do"])
            return dict(peek if payload["do"] == "peek" else click)
        with mock.patch.object(server, "_act", side_effect=act), \
                mock.patch.object(server.stage, "state", return_value={"kind": "panel"}):
            return server._tvos_click_at(0.5, 0.5), sent

    def test_the_name_is_read_before_the_click(self):
        got, sent = self._click({"ok": True, "label": "Play  Episode 3"}, {"ok": True, "clicked": ""})
        self.assertEqual(sent, ["peek", "click_at"])
        self.assertEqual(got["hit"], "Play Episode 3")

    def test_a_click_on_nothing_says_so_with_an_empty_name(self):
        got, _ = self._click({"ok": True, "label": ""}, {"ok": True})
        self.assertEqual(got["hit"], "")

    def test_a_password_field_is_never_named(self):
        got, _ = self._click({"ok": True, "label": "Password", "secret": True}, {"ok": True})
        self.assertNotIn("hit", got)

    def test_a_page_too_slow_to_say_is_clicked_anyway(self):
        got, sent = self._click({"ok": False, "answered": False}, {"ok": True})
        self.assertEqual(sent, ["peek", "click_at"])
        self.assertTrue(got["ok"])
        self.assertNotIn("hit", got)

    def test_the_refusal_is_in_plain_words(self):
        got, _ = self._click({"ok": True, "label": "x"},
                             {"ok": False, "why": "the pointer is not over the app"})
        self.assertFalse(got["ok"])
        self.assertIn("Slide it back", got["why"])

    def test_the_record_of_presses_does_not_keep_the_name(self):
        """`message` is what the record keeps. The name rides its own field."""
        src = Path(tvos.__file__).read_text()
        self.assertIn('out["hit"] = got["hit"]', src)
        self.assertIn('self._said(got, "Clicked")', src)


class TheSecondAsk(unittest.TestCase):

    def test_the_living_room_tv_is_asked_again_sooner(self):
        self.assertLess(livingtv.ASK_AGAIN_AFTER, 6.0)
        # Not so soon that a TV on its way (4 s is common) is asked twice.
        self.assertGreater(livingtv.ASK_AGAIN_AFTER, 4.0)


class TheCameraOnThePhone(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for patch in (mock.patch.object(guard, "OFF_FILE", self.root / "off"),
                      mock.patch.object(server, "CAM_ROOT", self.root)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_off_is_the_file_guard_reads(self):
        self.assertEqual(server.cam_power({"on": False}), {"ok": True, "off": True})
        self.assertTrue(guard.OFF_FILE.exists())
        self.assertTrue(server.cam_report()["off"])
        self.assertFalse(server.cam_report()["recording"])

    def test_on_takes_the_file_away(self):
        server.cam_power({"on": False})
        self.assertEqual(server.cam_power({"on": True}), {"ok": True, "off": False})
        self.assertFalse(guard.OFF_FILE.exists())
        self.assertFalse(server.cam_report()["off"])

    def test_the_phone_reads_the_file_not_a_stale_status(self):
        (self.root / "status.json").write_text('{"off": false, "recording": true}')
        server.cam_power({"on": False})
        self.assertTrue(server.cam_report()["off"])

    def test_only_the_owner_reaches_the_switch(self):
        self.assertIn("/cam/power", server.ROUTES["POST"])
        for role in server.GUEST_ROLES:
            for path in ("/cam", "/cam/power", "/cam/live.mjpg", "/cam/snap.jpg"):
                self.assertNotIn(path, server.allowed_paths(role))

    def test_a_guest_page_has_no_camera(self):
        html = (Path(server.__file__).parent / "web" / "remote.html").read_text()
        import re
        guest = re.sub(r"<!--owner-->.*?<!--/owner-->", "", html, flags=re.S)
        self.assertIn('id="home-cam"', html)
        self.assertNotIn("cam-sheet", guest)
        self.assertNotIn("home-cam", guest)
        # Settings has it too, first (Chris, 2026-12-06), and a guest's has not.
        self.assertIn('id="settings-cam"', html)
        self.assertNotIn("settings-cam", guest)
        self.assertNotIn("rest-cam", guest)


if __name__ == "__main__":
    unittest.main()
