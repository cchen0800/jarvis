"""Moving an open app is only a move.

The bedroom TV, 2026-10-04. Chris was on an HBO Max title page and pressed
Full screen. The TV went back to HBO Max's Home, and a minute later the app
closed. Both came from one line: a move showed the panel again on the address
it had opened with.

  the page   A new show changes the state's `at`. The TV's page reads a new
             `at` as "this address was asked for again" and sends the address
             to the app. The app loads it whenever the page has moved on,
             which is always true after the first click inside a site.
  the hours  A new show gives the panel its one minute and drops `held`. An
             app a person opened holds the screen for three hours.

The remote's Full screen stopped asking for a move in 4ee36f4. The voice's
"full screen" and the browser card that grows or drifts still did.
"""
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import stage, tvlock

ROOT = Path(__file__).resolve().parent.parent
HBO = "https://play.hbomax.com/"
PLACE = ("size", "at", "x", "y", "w", "h")


def hours() -> float:
    due = stage.state().get("expires_at")
    return (due - time.time()) / 3600 if due else -1.0


class _Stage(unittest.TestCase):
    def setUp(self) -> None:
        # The TV is not locked here, except in the one test that locks it.
        # The real lock is a fact about the room, and it must not decide
        # whether these pass.
        self.lock = mock.patch.object(tvlock, "locked", return_value=False)
        self.lock.start()
        stage.show("idle", {})

    def tearDown(self) -> None:
        self.lock.stop()
        stage.show("idle", {})


class AnAppAPersonOpenedTests(_Stage):
    """HBO Max, opened from the remote: the whole screen, held for hours."""

    def setUp(self) -> None:
        super().setUp()
        server._tvos_show(HBO)
        self.before = stage.state()
        self.assertTrue(self.before["held"])
        self.assertGreater(hours(), 2.9)
        time.sleep(0.01)                # so a clock that moved shows

    def _same_page_same_hours(self) -> None:
        now = stage.state()
        self.assertEqual(now["kind"], "panel")
        self.assertEqual(now["payload"]["src"], HBO)
        self.assertEqual(now["at"], self.before["at"],
                         "a new `at` tells the TV's page to load the first address again")
        self.assertTrue(now["held"], "a pause would take the hours away")
        self.assertGreaterEqual(now["expires_at"], self.before["expires_at"])
        self.assertGreater(hours(), 2.9)
        self.assertGreater(now["version"], self.before["version"],
                           "the TV's page must hear about the new place")

    def test_the_voices_full_screen(self) -> None:
        out = server._watch_on_panel("fullscreen", "", {})
        self.assertEqual({k: out["payload"].get(k) for k in PLACE},
                         {"size": "full", "at": "center",
                          "x": None, "y": None, "w": None, "h": None},
                         "the old numbers would win over the new size in the app")
        self._same_page_same_hours()

    def test_a_card_that_grows_and_drifts(self) -> None:
        for body in ({"kind": "move", "size": "half", "at": "left"},
                     {"kind": "panel_move", "size": "card", "at": "top-right"},
                     {"kind": "move", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5},
                     dict(server._tvos_fill_body(), kind="move")):
            server._stage_show(body)
            self._same_page_same_hours()
        self.assertEqual({k: stage.state()["payload"].get(k) for k in "xywh"},
                         {"x": 0, "y": 0, "w": 1, "h": 1})

    def test_ultra_scroll_keeps_its_feeds_and_its_hours(self) -> None:
        server._tvos_ultra("https://www.tiktok.com/", 4, "tiktok")
        at = stage.state()["at"]
        server._stage_show({"kind": "move", "size": "full", "at": "center"})
        now = stage.state()
        self.assertEqual(now["payload"]["ultra"], {"service": "tiktok", "count": 4})
        self.assertEqual(now["payload"]["src"], "https://www.tiktok.com/")
        self.assertEqual(now["at"], at)
        self.assertTrue(now["held"])
        self.assertGreater(hours(), 2.9)

    def test_a_locked_tv_still_gets_half(self) -> None:
        self.lock.stop()
        with mock.patch.object(tvlock, "locked", return_value=True):
            out = server._watch_on_panel("fullscreen", "", {})
        self.lock.start()
        self.assertEqual(out["payload"]["size"], "half")
        self._same_page_same_hours()

    def test_opening_the_same_address_again_is_still_a_new_ask(self) -> None:
        """The other half. Three clicks into HBO Max, "open HBO Max" has to
        go back to its first page, and the TV's page knows that from `at`."""
        server._stage_show({"kind": "move", "size": "full", "at": "center"})
        server._tvos_show(HBO)
        self.assertGreater(stage.state()["at"], self.before["at"])


class APageTheRoomOpenedTests(_Stage):
    """A browser card opened by voice has one minute, and nobody holds it."""

    def setUp(self) -> None:
        super().setUp()
        server._stage_show({"kind": "panel", "size": "card",
                            "url": "https://example.com/first"})

    def test_a_move_starts_its_minute_again_and_no_more(self) -> None:
        with stage._COND:
            stage._STATE["expires_at"] = time.time() + 5      # 55 seconds in
        server._stage_show({"kind": "move", "size": "half"})
        now = stage.state()
        left = now["expires_at"] - time.time()
        self.assertGreater(left, 55, "somebody is driving it")
        self.assertLessEqual(left, 60)
        self.assertFalse(now["held"], "a move does not make it an app a person opened")

    def test_a_page_with_no_end_keeps_none(self) -> None:
        stage.show("panel", {"src": "https://example.com/first"}, ttl=None)
        server._stage_show({"kind": "move", "size": "half"})
        self.assertIsNone(stage.state()["expires_at"])


class NothingToMoveTests(_Stage):
    def test_a_move_with_no_panel_open_says_so_and_opens_nothing(self) -> None:
        """It used to put an empty browser on the TV for a minute."""
        before = stage.state()
        for out in (server._stage_show({"kind": "move", "size": "full"}),
                    server._watch_on_panel("fullscreen", "", {})):
            self.assertIs(out["ok"], False)
            self.assertIn("no browser panel", out["why"])
        now = stage.state()
        self.assertEqual((now["kind"], now["version"]), (before["kind"], before["version"]))


class TheTvsPageTests(unittest.TestCase):
    """The server keeps `at`. The TV's page (tvos/bridge.js) has to read that
    as a move and give the app no address."""

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_pages_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "tests/the_tv_page_moves_a_panel.test.mjs"],
                              cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [6-9]", "the tests ran, and were not only skipped")

    def test_the_app_has_a_move_that_loads_nothing(self) -> None:
        swift = (ROOT / "BurseStage" / "Sources" / "BurseStage" / "StageWindow.swift").read_text()
        self.assertIn('case "panelMove":', swift)
        self.assertIn("window.panel.move(to: Self.place(from: body), in: window.stageBounds)", swift)


if __name__ == "__main__":
    unittest.main()
