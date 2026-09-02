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
        import inspect
        body = inspect.getsource(server._lease_sweeper)
        self.assertIn("stage.expired() and not stage.busy()", body)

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


if __name__ == "__main__":
    unittest.main()
