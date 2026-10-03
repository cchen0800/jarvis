"""An app stays open until Chris closes it, or leaves it alone for hours.

Chris, 2026-10-02, after trying the TV himself: "the app tends to crash
often." Nothing crashed. The bedroom TV went home by itself, a minute after
his phone stopped looking at it.

An app he opens holds the screen for three hours. The phone reads the video
every four seconds (the media verb "status"), and the stage counted every
media verb that was not a play as a pause, which cut the three hours to one
minute. So the TV went home a minute after the phone locked, or after he
left the TV tab. The same cut came with Play / Pause, Captions and Full
screen. The log of his own test shows it: the last read at 23:01:21, the app
closed at 23:02:22.

The rule now:
- A look at the video, and every press that is not a pause, never shortens
  the time an app has.
- A pause gives the idle minute back only to a page the room opened by
  itself. An app a person opened keeps its hours.
- What a Play / Pause press did is read off the page's answer.
- When the time runs out, the room asks the page. A video that plays gets
  three more hours, so a long film is never sent home.
"""
from __future__ import annotations

import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import stage

YOUTUBE = {"src": "https://www.youtube.com/watch?v=x"}


def left() -> float:
    return stage.state()["expires_at"] - time.time()


class Saved(unittest.TestCase):
    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(), stage._STATE.update(saved)))


class NothingThePhoneDoesClosesTheApp(Saved):
    def test_a_look_at_the_video_keeps_the_hours(self) -> None:
        stage.show("panel", YOUTUBE)
        stage.hold()
        for _ in range(5):
            stage.act({"do": "media", "verb": "status"})
        self.assertGreater(left(), 3000, "the phone's read cut the app to a minute")

    def test_no_press_on_the_video_cuts_the_hours(self) -> None:
        for verb in ("toggle", "captions", "fullscreen", "exit_fullscreen", "mute",
                     "unmute", "like", "shuffle", "pause", "seek", "next", "previous"):
            with self.subTest(verb=verb):
                stage.show("panel", YOUTUBE)
                stage.hold()
                stage.act({"do": "media", "verb": verb})
                self.assertGreater(left(), 3000, f"{verb} cut the app to a minute")

    def test_a_page_nobody_opened_still_goes_after_its_minute(self) -> None:
        # The room's own browser page, not an app from the launcher.
        stage.show("panel", {"src": "https://example.com"})
        stage.act({"do": "media", "verb": "status"})
        self.assertLessEqual(left(), stage.LEASE["panel"] + 1)
        stage.act({"do": "media", "verb": "play"})
        stage.act({"do": "media", "verb": "pause"})
        self.assertLessEqual(left(), stage.LEASE["panel"] + 1)

    def test_a_new_page_does_not_inherit_the_hold(self) -> None:
        stage.show("panel", YOUTUBE)
        stage.hold()
        self.assertTrue(stage.state()["held"])
        stage.show("panel", {"src": "https://example.com"})
        self.assertFalse(stage.state()["held"])

    def test_the_hold_survives_a_restart(self) -> None:
        # A deploy restarts the room; the app on the TV keeps its hours.
        self.assertIn("held", stage._KEEP)


class ThePageSaysWhatAPressDid(Saved):
    def test_a_toggle_that_started_the_video_gives_it_hours(self) -> None:
        stage.show("panel", {"src": "https://example.com"})
        stage.video(playing=True)
        self.assertGreater(left(), 3000)

    def test_a_toggle_that_stopped_it_keeps_a_held_app(self) -> None:
        stage.show("panel", YOUTUBE)
        stage.hold()
        stage.video(playing=False)
        self.assertGreater(left(), 3000, "a pause sent his app home in a minute")

    def test_a_toggle_that_stopped_it_gives_the_minute_back_to_the_rooms_own_page(self) -> None:
        stage.show("panel", {"src": "https://example.com"})
        stage.video(playing=True)
        stage.video(playing=False)
        self.assertLessEqual(left(), stage.LEASE["panel"] + 1)

    def test_home_is_never_given_a_clock(self) -> None:
        stage.show("idle")
        stage.video(playing=True)
        self.assertIsNone(stage.state()["expires_at"])

    def test_the_server_reads_the_answer_after_a_press(self) -> None:
        stage.show("panel", {"src": "https://example.com"})
        answer = {"ok": True, "found": True, "paused": False, "at": 5, "length": 600}
        with mock.patch.object(server, "_act", lambda act, timeout=None: dict(answer)), \
             mock.patch.object(server, "_person_took_page", lambda body: None):
            got = server._panel_media({"verb": "toggle"})
        self.assertTrue(got["ok"])
        self.assertGreater(left(), 3000, "a video the press started kept the idle minute")


class TheSweeperAsksThePage(Saved):
    def sweep(self, playing: bool) -> tuple[str, mock.Mock]:
        with mock.patch.object(stage, "expired", lambda now=None: True), \
             mock.patch.object(stage, "busy", lambda: False), \
             mock.patch.object(server, "_pilot_is_working", lambda: False), \
             mock.patch.object(server, "_video_is_playing", lambda: playing), \
             mock.patch.object(server, "_stage_home") as home:
            return server._sweep_once(), home

    def test_a_playing_video_is_never_sent_home(self) -> None:
        stage.show("panel", YOUTUBE)
        what, home = self.sweep(playing=True)
        self.assertEqual(what, "playing")
        home.assert_not_called()
        self.assertGreater(left(), 3000, "the film got no new hours")

    def test_the_rooms_own_page_is_not_marked_as_his(self) -> None:
        # The sweeper gives a playing video its hours. It does not say a
        # person opened the page, so a pause still gives the minute back.
        stage.show("panel", {"src": "https://example.com"})
        self.sweep(playing=True)
        self.assertFalse(stage.state()["held"])
        stage.video(playing=False)
        self.assertLessEqual(left(), stage.LEASE["panel"] + 1)

    def test_an_idle_app_still_goes_home(self) -> None:
        stage.show("panel", YOUTUBE)
        what, home = self.sweep(playing=False)
        self.assertEqual(what, "home")
        home.assert_called_once()

    def looks(self, *answers) -> bool:
        rows = list(answers)
        with mock.patch.object(server, "_act", lambda act, timeout=None: rows.pop(0)), \
             mock.patch.object(server, "VIDEO_LOOK_GAP_S", 0):
            return server._video_is_playing()

    def test_a_video_that_moves_is_playing(self) -> None:
        stage.show("panel", YOUTUBE)
        self.assertTrue(self.looks({"ok": True, "found": True, "paused": False, "at": 100},
                                   {"ok": True, "found": True, "paused": False, "at": 102}))

    def test_a_paused_video_is_not(self) -> None:
        stage.show("panel", YOUTUBE)
        self.assertFalse(self.looks({"ok": True, "found": True, "paused": True, "at": 100}))

    def test_a_video_that_ended_or_stalled_is_not(self) -> None:
        # The same second twice: an end screen must not hold the TV for ever.
        stage.show("panel", YOUTUBE)
        self.assertFalse(self.looks({"ok": True, "found": True, "paused": False, "at": 100},
                                    {"ok": True, "found": True, "paused": False, "at": 100}))

    def test_a_menu_is_not(self) -> None:
        stage.show("panel", YOUTUBE)
        self.assertFalse(self.looks({"ok": True, "found": False, "paused": True, "at": 0}))

    def test_a_tv_that_does_not_answer_is_not(self) -> None:
        stage.show("panel", YOUTUBE)
        self.assertFalse(self.looks({"ok": False, "answered": False}))

    def test_only_an_app_is_asked(self) -> None:
        stage.show("answer", {"text": "hi"})
        with mock.patch.object(server, "_act") as act:
            self.assertFalse(server._video_is_playing())
            act.assert_not_called()

    def test_ultra_scroll_is_not_asked(self) -> None:
        # Its feeds are not in the panel's page, so nothing there can answer.
        stage.show("panel", {"src": "https://www.tiktok.com/", "ultra": {"count": 3}})
        with mock.patch.object(server, "_act") as act:
            self.assertFalse(server._video_is_playing())
            act.assert_not_called()


if __name__ == "__main__":
    unittest.main()
