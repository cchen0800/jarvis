"""A dead room must tell Chris, once, at a decent hour.

The audit that bred the watchdog found three daemons unloaded and a stale
stage binary with every log looking routine. These tests pin the telling
rules, which are the part of a watchdog that goes wrong: a watchdog that
spams is muted and a watchdog that dedupes too hard is silent, and both
end as "he found out by talking to a dead room".
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401

import watchdog


class PlanTests(unittest.TestCase):
    def test_a_new_fault_goes_out_once(self) -> None:
        p = watchdog.plan(["ears down"], {}, now=1000.0,
                          snoozed=False, quiet=False)
        self.assertEqual(p["notify"], ["ears down"])
        self.assertIn("ears down", p["sent"])

    def test_the_same_fault_is_not_repeated_every_tick(self) -> None:
        sent = {"ears down": 1000.0}
        p = watchdog.plan(["ears down"], sent, now=1000.0 + 60,
                          snoozed=False, quiet=False)
        self.assertEqual(p["notify"], [])

    def test_a_fault_that_lasts_is_mentioned_again(self) -> None:
        """Six hours of a deaf room deserves a second buzz, or the first
        one scrolling away is the last he ever hears of it."""
        sent = {"ears down": 1000.0}
        p = watchdog.plan(["ears down"], sent,
                          now=1000.0 + watchdog.RENOTIFY_H * 3600 + 1,
                          snoozed=False, quiet=False)
        self.assertEqual(p["notify"], ["ears down"])

    def test_a_clear_is_announced_and_forgotten(self) -> None:
        sent = {"ears down": 1000.0}
        p = watchdog.plan([], sent, now=2000.0, snoozed=False, quiet=False)
        self.assertEqual(p["clears"], ["ears down"])
        self.assertEqual(p["sent"], {})

    def test_quiet_hours_hold_the_notice_instead_of_dropping_it(self) -> None:
        """Nothing is marked sent, so the first tick after 08:00 delivers.
        A dead room at 3am waits for morning; it does not vanish."""
        p = watchdog.plan(["ears down"], {}, now=1000.0,
                          snoozed=False, quiet=True)
        self.assertEqual(p["notify"], [])
        self.assertEqual(p["held"], ["ears down"])
        self.assertNotIn("ears down", p["sent"])
        morning = watchdog.plan(["ears down"], p["sent"], now=1000.0 + 5 * 3600,
                                snoozed=False, quiet=False)
        self.assertEqual(morning["notify"], ["ears down"])

    def test_a_fault_whose_error_changes_is_still_one_fault(self) -> None:
        # A dead server went from refused to timed out, and he was told
        # "back to normal" and "a problem" at once while it was still down.
        first = "the server does not answer /health: Connection refused"
        p = watchdog.plan([first], {}, now=1000.0, snoozed=False, quiet=False)
        p = watchdog.plan(["the server does not answer /health: timed out"], p["sent"],
                          now=1300.0, snoozed=False, quiet=False)
        self.assertEqual(p["notify"], [])
        self.assertEqual(p["clears"], [])
        gone = watchdog.plan([], p["sent"], now=1600.0, snoozed=False, quiet=False)
        self.assertEqual(gone["clears"], ["the server does not answer /health"])

    def test_a_map_saved_with_whole_lines_folds_onto_the_names(self) -> None:
        sent = {"the server does not answer /health: Connection refused": 1000.0}
        p = watchdog.plan(["the server does not answer /health: timed out"], sent,
                          now=1300.0, snoozed=False, quiet=False)
        self.assertEqual((p["notify"], p["clears"]), ([], []))

    def test_the_snooze_is_a_dial_that_is_not_the_off_switch(self) -> None:
        p = watchdog.plan(["ears down"], {}, now=1000.0,
                          snoozed=True, quiet=False)
        self.assertEqual(p["notify"], [])
        self.assertEqual(p["clears"], [])


class CheckShapeTests(unittest.TestCase):
    def test_a_machine_without_the_appliance_is_not_a_fault(self) -> None:
        """The laptop runs the watchdog code in tests without a stage app
        installed; a missing binary means "not this machine", never "stale"."""
        with mock.patch.object(watchdog, "STAGE_APP",
                               Path("/nonexistent/BurseStage")):
            self.assertEqual(watchdog.check_stage_binary(), [])


if __name__ == "__main__":
    unittest.main()
