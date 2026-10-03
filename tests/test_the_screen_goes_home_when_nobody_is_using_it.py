"""An idle screen gives the room back.

Chris, 2026-09-02: "if it's idle, the screen should always go back to the
home after idle."

It did not, and the reason was one entry in a table. Every kind of screen
holds a lease and the sweeper collects it, except the ones that ARE home --
and "os", the wake screen, was in that list. So saying his name showed the
circle, the circle is not a takeover, the room's own deck went away, and
nothing ever put it back: if Chris only asked a question, no other screen
followed, and the circle owned the television for hours.

The second half is what "idle" means. A lease used to run from the moment a
screen went up, so a page Chris was reading, scrolling and asking questions
about died on exactly the same clock as a page nobody had looked at since it
opened. Idle is time since anybody last touched it.
"""
from __future__ import annotations

import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import stage


class TheWakeScreenExpiresTests(unittest.TestCase):

    def test_the_circle_holds_the_screen_for_minutes_not_for_ever(self) -> None:
        self.assertIsNotNone(stage.LEASE["os"],
                             "the wake screen is permanent again")
        self.assertLessEqual(stage.LEASE["os"], 300.0)

    def test_it_expires(self) -> None:
        stage.show("os", {"screen": "home"})
        self.assertFalse(stage.expired())
        self.assertTrue(stage.expired(now=time.time() + stage.LEASE["os"] + 1))

    def test_a_wake_starts_the_clock_again(self) -> None:
        """Every wake re-shows "os", so a conversation with pauses in it does
        not expire in the middle."""
        stage.show("os", {"screen": "home"})
        first = stage.state()["expires_at"]
        time.sleep(0.02)
        stage.show("os", {"screen": "home"})
        self.assertGreater(stage.state()["expires_at"], first)

    def test_home_itself_is_never_collected(self) -> None:
        """The deck and the quiet-hours clock ARE home. A lease on them would
        be the screen going home from home, once every two minutes."""
        for kind in ("idle", "face", "black"):
            with self.subTest(kind=kind):
                self.assertIsNone(stage.LEASE[kind])
        stage.show("cards", {"cards": [{"headline": "hi"}], "ambient": True})
        self.assertIsNone(stage.state()["expires_at"])


class NotWhileHeIsTalkingTests(unittest.TestCase):

    def test_the_sweeper_waits_for_a_quiet_room(self) -> None:
        """Sending the screen home under a question he is halfway through
        asking is worse than leaving the circle up a minute longer."""
        with mock.patch.object(stage, "expired", lambda now=None: True), \
             mock.patch.object(stage, "busy", lambda: True), \
             mock.patch.object(server, "_stage_home") as home:
            self.assertEqual(server._sweep_once(), "held")
            home.assert_not_called()

    def test_a_quiet_room_gets_its_screen_back(self) -> None:
        # No video plays on it: the sweeper asks the page first now
        # (tests/test_an_app_stays_open_while_a_video_plays.py).
        with mock.patch.object(stage, "expired", lambda now=None: True), \
             mock.patch.object(stage, "busy", lambda: False), \
             mock.patch.object(server, "_pilot_is_working", lambda: False), \
             mock.patch.object(server, "_video_is_playing", lambda: False), \
             mock.patch.object(server, "_stage_home") as home:
            self.assertEqual(server._sweep_once(), "home")
            home.assert_called_once()

    def test_a_lease_still_running_is_left_alone(self) -> None:
        with mock.patch.object(stage, "expired", lambda now=None: False), \
             mock.patch.object(server, "_stage_home") as home:
            self.assertEqual(server._sweep_once(), "fresh")
            home.assert_not_called()

    def test_busy_is_read_off_the_room_not_guessed(self) -> None:
        with mock.patch.object(stage, "_snap",
                               return_value={"listening": True}):
            self.assertTrue(stage.busy())
        with mock.patch.object(stage, "_snap",
                               return_value={"speaking": True}):
            self.assertTrue(stage.busy())
        with mock.patch.object(stage, "_snap", return_value={}):
            self.assertFalse(stage.busy())


class IdleMeansSinceHeTouchedItTests(unittest.TestCase):

    def _panel(self) -> float:
        server._stage_show({"kind": "panel", "size": "half",
                            "url": "https://example.com"})
        return stage.state()["expires_at"]

    def test_reading_the_page_keeps_it(self) -> None:
        due = self._panel()
        time.sleep(0.02)
        stage.act({"do": "read"})
        self.assertGreater(stage.state()["expires_at"], due)

    def test_scrolling_clicking_and_typing_all_count(self) -> None:
        """They all go through stage.act, which is the point of putting the
        clock there rather than in seven route handlers."""
        for do in ("scroll", "click", "type", "media", "nav"):
            with self.subTest(do=do):
                due = self._panel()
                time.sleep(0.02)
                stage.act({"do": do})
                self.assertGreater(stage.state()["expires_at"], due)

    def test_a_full_term_not_a_nudge(self) -> None:
        """Touching it gives back the whole lease. A page he is still reading
        should not run out because he read it late."""
        self._panel()
        stage.act({"do": "read"})
        left = stage.state()["expires_at"] - time.time()
        self.assertGreater(left, stage.LEASE["panel"] - 1)

    def test_a_screen_with_no_lease_stays_that_way(self) -> None:
        """Touch must not invent an expiry for home."""
        stage.show("idle")
        stage.act({"do": "read"})
        self.assertIsNone(stage.state()["expires_at"])


class TheBrowserGoesAfterAMinuteTests(unittest.TestCase):
    """Chris, 2026-09-08: "get rid of the browser if it is idle for more than
    one minute."

    It was fifteen. The clock itself was already right -- every scroll, click
    and type restamps it -- so the change is one number plus the two ways a
    minute is short enough to be wrong: a pilot step that thinks for longer
    than that, and a page Chris is asking about out loud."""

    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(),
                                 stage._STATE.update(saved)))

    def test_a_browser_nobody_touches_lasts_one_minute(self) -> None:
        self.assertEqual(stage.LEASE["panel"], 60.0)
        stage.show("panel", {"src": "https://example.com"})
        self.assertFalse(stage.expired(now=time.time() + 55))
        self.assertTrue(stage.expired(now=time.time() + 61))

    def test_driving_it_keeps_it(self) -> None:
        """A minute of reading is idle; a minute of scrolling is not."""
        stage.show("panel", {"src": "https://example.com"})
        first = stage.state()["expires_at"]
        time.sleep(0.02)
        stage.act({"do": "scroll", "to": "down"})
        later = stage.state()["expires_at"]
        self.assertGreater(later, first, "a scroll did not restart the clock")
        self.assertGreater(later - time.time(), stage.LEASE["panel"] - 1,
                           "a scroll bought less than a full minute")

    def test_the_sweeper_holds_it_while_the_pilot_is_working(self) -> None:
        """One pilot step is a screenshot, a model call and an act, and that
        can outrun a minute. Collecting between two steps of a job Chris
        asked for reads as a crash."""
        stage.show("panel", {"src": "https://example.com"})
        with mock.patch("homectl.jobs.active",
                        lambda: [{"kind": "browser", "state": "running"}]):
            self.assertTrue(server._pilot_is_working())
        with mock.patch("homectl.jobs.active",
                        lambda: [{"kind": "night", "state": "running"}]):
            self.assertFalse(server._pilot_is_working())

    def test_a_broken_job_ledger_does_not_pin_the_screen(self) -> None:
        def boom():
            raise RuntimeError("the ledger is unreadable")
        with mock.patch("homectl.jobs.active", boom):
            self.assertFalse(server._pilot_is_working(),
                             "an unreadable ledger left the browser up for ever")

    def test_a_playing_video_is_not_idle(self) -> None:
        """Nobody drives a video. It plays for ten minutes with nothing
        touched, so the idle clock would collect it before the first chorus."""
        stage.show("panel", {"src": "https://youtube.com/watch?v=x"})
        stage.act({"do": "media", "verb": "play"})
        left = stage.state()["expires_at"] - time.time()
        self.assertGreater(left, 3000, "a playing video kept the idle minute")

    def test_pausing_gives_the_minute_back(self) -> None:
        stage.show("panel", {"src": "https://youtube.com/watch?v=x"})
        stage.act({"do": "media", "verb": "play"})
        stage.act({"do": "media", "verb": "pause"})
        left = stage.state()["expires_at"] - time.time()
        self.assertLessEqual(left, stage.LEASE["panel"] + 1,
                             "a paused video held the screen for hours")

    def test_the_remote_does_not_cut_a_held_app_back_to_a_minute(self) -> None:
        """Chris, 2026-10-02: "the app keeps going home in the middle of
        video content." An app opened from the launcher holds the screen
        for hours, and every remote press inside it is a touch. Each touch
        set the clock to one minute, so the video went home a minute after
        he picked it."""
        stage.show("panel", {"src": "https://youtube.com/tv"})
        stage.hold()
        stage.act({"do": "key", "keys": ["Enter"]})
        stage.act({"do": "click_at", "x": 0.5, "y": 0.5})
        stage.point(0.4, 0.6)
        left = stage.state()["expires_at"] - time.time()
        self.assertGreater(left, 3000, "a remote press shrank the hold to a minute")

    def test_hold_never_invents_an_expiry_for_home(self) -> None:
        """Home has no lease. Handing it one would send home home."""
        stage.show("idle")
        stage.hold()
        self.assertIsNone(stage.state()["expires_at"])

    def test_watch_holds_the_screen_for_the_video(self) -> None:
        """The tool reports `playing`; that is the moment nothing will touch
        the screen again until it ends."""
        import inspect
        body = inspect.getsource(server._watch_on_panel)
        self.assertIn("stage.hold()", body,
                      "watch starts a video and leaves it on the idle clock")

    def test_being_held_restarts_the_clock(self) -> None:
        """The sweeper used to skip and leave the lease expired, so a page
        died the instant Chris stopped speaking about it. At fifteen minutes
        nobody noticed; at one minute it is the common case."""
        stage.show("panel", {"src": "https://example.com"})
        expired_at = stage.state()["expires_at"]
        stage.touch()
        self.assertGreater(stage.state()["expires_at"], expired_at)


if __name__ == "__main__":
    unittest.main()
