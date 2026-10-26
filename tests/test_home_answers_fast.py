"""Bedroom Home answers first, and the TV checks run after it.

The audit of 2026-10-25 timed Home at 1.15 s: 0.8 s built a card deck the
TV's launcher never draws, then two adb reads asked the TV what the watcher
had read a moment before. On 20 Oct, with the TV off the Wi-Fi, one Home
waited 31 s behind a stuck press and 76 s for its own wake.
"""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import firetv, stage, tvos
import server
from tests.test_the_tv_os_remote import FakeHands


class HomePaintsWhatTheLauncherDraws(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(stage.show, "idle")

    def test_home_shows_idle_and_builds_no_deck(self) -> None:
        stage.show("panel", {"src": "https://www.youtube.com/"})
        with patch.object(server.ambient, "ambient_cards", side_effect=AssertionError("built a deck")), \
                patch.object(server, "_ensure_stage_soon", return_value={"took_tv": True, "why": ""}):
            out = server._tvos_home()
        self.assertEqual(out, {"ok": True})
        self.assertEqual(stage.state()["kind"], "idle")

    def test_a_held_tv_is_still_said(self) -> None:
        with patch.object(server, "_ensure_stage_soon",
                          return_value={"took_tv": False, "why": "the TV is locked"}):
            out = server._tvos_home()
        self.assertEqual(out, {"ok": True, "tv_held": True, "tv": "the TV is locked"})


class TheWatchersReadStandsIn(unittest.TestCase):
    def watch(self, **seen):
        return patch.object(server.TVWATCH["bedroom"], "seen", return_value=seen)

    def test_a_fresh_read_on_the_mini_moves_nothing(self) -> None:
        with self.watch(reachable=True, awake=True, hw=firetv.MINI_HW, age=0.8), \
                patch.object(firetv, "switch_input", side_effect=AssertionError("asked the TV")):
            self.assertTrue(server._ensure_stage(asked=True)["took_tv"])

    def test_an_old_read_or_another_input_asks_the_tv(self) -> None:
        for seen in ({"reachable": True, "awake": True, "hw": firetv.MINI_HW, "age": 5.0},
                     {"reachable": True, "awake": True, "hw": "HW1", "age": 0.5},
                     {"reachable": True, "awake": False, "hw": None, "age": 0.5}):
            with self.subTest(seen=seen), self.watch(**seen), \
                    patch.object(firetv, "switch_input", return_value={"ok": True}) as sw:
                server._ensure_stage(asked=True)
                sw.assert_called_once()


class APressWaitsASecondForTheWake(unittest.TestCase):
    def test_a_slow_wake_answers_at_the_cap_and_runs_on(self) -> None:
        done = threading.Event()

        def slow(asked=False):
            time.sleep(0.4)
            done.set()
            return {"took_tv": False, "why": "late"}

        with patch.object(server, "_ensure_stage", side_effect=slow):
            began = time.time()
            got = server._ensure_stage_soon(asked=True, cap=0.05)
            self.assertLess(time.time() - began, 0.3)
            self.assertTrue(got["took_tv"], "a late answer says nothing about the TV")
            # A second press while the wake runs starts no second walk.
            again = server._ensure_stage_soon(asked=True, cap=0.05)
            self.assertTrue(again.get("later"))
            self.assertTrue(done.wait(2))
        time.sleep(0.05)
        self.assertTrue(server._WAKING.acquire(blocking=False), "the wake let go")
        server._WAKING.release()

    def test_a_quick_wake_answers_with_what_happened(self) -> None:
        with patch.object(server, "_ensure_stage", return_value={"took_tv": False, "why": "locked"}):
            self.assertEqual(server._ensure_stage_soon(asked=True, cap=1.0),
                             {"took_tv": False, "why": "locked"})


class APressBehindAStuckOneSaysBusy(unittest.TestCase):
    def test_busy_after_the_wait(self) -> None:
        fake = FakeHands()
        r = tvos.Remote(fake.hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
        r.lock.acquire()
        self.addCleanup(r.lock.release)
        with patch.object(tvos, "BUSY_S", 0.05):
            out = r.run_all([{"type": "home"}])
        self.assertEqual(out["error"], "Busy, try again")
        self.assertNotIn(("home",), fake.calls, "nothing was sent")


if __name__ == "__main__":
    unittest.main()
