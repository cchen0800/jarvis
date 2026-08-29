"""The ceiling is the only thing standing between an untuned agent and Chris.

Every test here exists because the alternative is trusting a docstring, and
this repo has already proved that a rule the model can read is a suggestion.
The panel size rule took four attempts: Burse quoted it back correctly,
identified his own violation, then violated it again. So the clamp is code.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # must precede actuator imports
from homectl import initiative


class InitiativeGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name)
        for name, value in (("CEILING_FILE", root / "rung-ceiling"),
                            ("LOG_FILE", root / "initiative.jsonl")):
            patcher = patch.object(initiative, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self._quiet(False)
        self._off(False)

    def _quiet(self, value: bool) -> None:
        p = patch("homectl.ambient.is_quiet", return_value=value)
        p.start()
        self.addCleanup(p.stop)

    def _off(self, value: bool) -> None:
        p = patch("homectl.standby.is_off", return_value=value)
        p.start()
        self.addCleanup(p.stop)

    def _rows(self) -> list[dict]:
        return [json.loads(l) for l in
                initiative.LOG_FILE.read_text().splitlines() if l.strip()]

    # ------------------------------------------------------------- ceiling

    def test_absent_ceiling_file_reads_as_screen_only(self) -> None:
        """A fresh install must not be able to phone him. Nobody has tuned
        the thresholds yet, so the default is the quiet end, not the loud one."""
        self.assertFalse(initiative.CEILING_FILE.exists())
        self.assertEqual(initiative.ceiling(), 1)

    def test_corrupt_ceiling_file_reads_as_quiet_not_permission(self) -> None:
        initiative.CEILING_FILE.write_text("speak whenever you like")
        self.assertEqual(initiative.ceiling(), initiative.DEFAULT_CEILING)

    def test_ceiling_is_clamped_to_the_ladder(self) -> None:
        self.assertEqual(initiative.set_ceiling(99)["ceiling"], 4)
        self.assertEqual(initiative.set_ceiling(-3)["ceiling"], 0)

    def test_ceiling_is_read_fresh_every_time(self) -> None:
        """Chris changes this while Burse is mid-thought. A cached ceiling is
        a ceiling that does not apply until a restart."""
        initiative.set_ceiling(4)
        self.assertEqual(initiative.ceiling(), 4)
        initiative.set_ceiling(0)
        self.assertEqual(initiative.ceiling(), 0)

    # --------------------------------------------------------------- clamp

    def test_speaking_is_clamped_to_the_screen_and_said_so(self) -> None:
        initiative.set_ceiling(1)
        out = initiative.notice("kalshi moved", rung=4, reason="threshold")
        self.assertEqual(out["rung"], 1)
        self.assertEqual(out["asked_for"], 4)
        self.assertTrue(out["clamped"])
        self.assertIn("ceiling is 1", out["why"])

    def test_a_clamped_notice_hands_back_nothing_to_say(self) -> None:
        """The failure mode is being told no on the speak channel and then
        putting the text in the reply anyway. Same interruption, second door."""
        initiative.set_ceiling(1)
        out = initiative.notice("kalshi moved", rung=3)
        self.assertIsNone(out["say_on_channel"])
        self.assertIn("another channel", out["reminder"])

    def test_message_rung_hands_the_text_back_when_allowed(self) -> None:
        initiative.set_ceiling(3)
        out = initiative.notice("kalshi moved", rung=3)
        self.assertEqual(out["say_on_channel"], "kalshi moved")
        self.assertEqual(out["reminder"], "")

    def test_asking_below_the_ceiling_is_not_promoted(self) -> None:
        """The ceiling is a cap, never a target."""
        initiative.set_ceiling(4)
        out = initiative.notice("small thing", rung=0)
        self.assertEqual(out["rung"], 0)
        self.assertFalse(out["clamped"])

    # --------------------------------------------------------------- brakes

    def test_off_outranks_the_ceiling_and_urgent(self) -> None:
        initiative.set_ceiling(4)
        self._off(True)
        out = initiative.notice("anything", rung=4, urgent=True)
        self.assertEqual(out["rung"], 0)
        self.assertIn("the room is off", out["why"])

    def test_quiet_hours_hold_a_pulse_not_only_words(self) -> None:
        """A muted room does not flash either. 76 suppressed events once still
        turned every bedroom light on overnight, which reads as the lights
        randomly coming on and is worse than the announcement itself."""
        initiative.set_ceiling(4)
        self._quiet(True)
        out = initiative.notice("something", rung=2)
        self.assertEqual(out["rung"], 1)
        self.assertIn("quiet hours", out["why"])

    def test_urgent_crosses_quiet_hours_but_never_the_ceiling(self) -> None:
        initiative.set_ceiling(1)
        self._quiet(True)
        out = initiative.notice("timer he set", rung=4, urgent=True)
        self.assertEqual(out["rung"], 1)

    # ------------------------------------------------------------------ log

    def test_a_suppressed_notice_is_still_logged(self) -> None:
        """A thing he did not log is a thing Chris cannot correct, and the
        suppressed ones are exactly the ones worth reading back."""
        initiative.set_ceiling(0)
        initiative.notice("held back", rung=4, reason="why", watching="kalshi")
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["rung"], 0)
        self.assertEqual(rows[0]["asked"], 4)
        self.assertEqual(rows[0]["watching"], "kalshi")

    def test_a_channel_that_throws_still_leaves_a_log_line(self) -> None:
        initiative.set_ceiling(4)
        with patch("homectl.express.signal", side_effect=RuntimeError("no lan")):
            out = initiative.notice("pulse me", rung=2)
        self.assertIn("failed", out["did"])
        self.assertEqual(len(self._rows()), 1)

    def test_the_log_rotates_instead_of_growing_forever(self) -> None:
        initiative.set_ceiling(0)
        for n in range(initiative.LOG_KEEP * 2 + 5):
            initiative.notice(f"thing {n}", rung=0)
        self.assertLessEqual(len(self._rows()), initiative.LOG_KEEP * 2)

    # ------------------------------------------------------------ noticing

    def test_noticing_returns_only_what_reached_the_screen(self) -> None:
        initiative.set_ceiling(4)
        initiative.notice("on the screen", rung=1)
        initiative.notice("only in memory", rung=0)
        texts = [r["text"] for r in initiative.noticing()]
        self.assertEqual(texts, ["on the screen"])

    def test_noticing_dedupes_so_a_repeat_does_not_fill_the_deck(self) -> None:
        initiative.set_ceiling(4)
        for _ in range(4):
            initiative.notice("Kalshi Moved", rung=1)
        self.assertEqual(len(initiative.noticing()), 1)

    def test_a_clamped_speak_lands_on_the_ambient_screen(self) -> None:
        """The point of the ceiling is that a suppressed notice is not lost.
        It falls to the cheapest channel, where he sees it if he glances."""
        initiative.set_ceiling(1)
        initiative.notice("kalshi moved", rung=4)
        self.assertEqual([r["text"] for r in initiative.noticing()],
                         ["kalshi moved"])


if __name__ == "__main__":
    unittest.main()
