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

class HouseStyleTests(unittest.TestCase):
    """The one rule Chris states more than any other, moved out of the prompt.

    It was in his global instructions, in SOUL.md, and finally as the first
    line of SOUL.md. Burse broke it twice anyway, the second time after the
    hoist. Prose lost, so this is the part that does not have to be weighed
    against anything.
    """

    def test_a_spaced_em_dash_becomes_the_comma_he_would_have_used(self) -> None:
        from homectl import style
        self.assertEqual(style.plain("that's it — ceiling's at 1"),
                         "that's it, ceiling's at 1")

    def test_the_unspaced_form_does_not_glue_two_words_together(self) -> None:
        from homectl import style
        self.assertEqual(style.plain("word—word"), "word, word")

    def test_a_double_hyphen_is_the_same_rule_typed_differently(self) -> None:
        from homectl import style
        self.assertEqual(style.plain("a -- b"), "a, b")

    def test_clean_text_is_returned_unchanged(self) -> None:
        from homectl import style
        for text in ("nothing to change", "a hyphenated-word survives",
                     "a minus sign: 5-3"):
            self.assertEqual(style.plain(text), text)

    def test_both_real_violations_from_today_are_caught(self) -> None:
        from homectl import style
        for said in ("put it on the screen. that's it — ceiling's at 1.",
                     "test — rung 3 through notice()"):
            self.assertFalse(style.has_dash(style.plain(said)), said)

    def test_speech_strips_it_at_the_one_place_every_path_converges(self) -> None:
        """say() is the funnel every spoken path reaches, so the rule is
        applied once here instead of trusted to a dozen callers."""
        from homectl import speech
        with patch.object(speech, "_say_system") as system, \
             patch.object(speech.devmode, "faking", return_value=True), \
             patch.object(speech.devmode, "said"):
            speech.say("the rent is due — pay it")
        system.assert_called_once()
        self.assertEqual(system.call_args[0][0], "the rent is due, pay it")

    def test_the_screen_never_renders_one(self) -> None:
        from homectl import stage
        out = stage._plain({"cards": [{"headline": "a — b"}], "title": "c—d"})
        self.assertEqual(out["cards"][0]["headline"], "a, b")
        self.assertEqual(out["title"], "c, d")

    def test_a_url_keeps_its_dashes(self) -> None:
        """A dash inside a link is structure, not punctuation. Rewriting one
        turns a working page into a 404."""
        from homectl import stage
        url = "https://example.com/a-b–c"
        self.assertEqual(stage._plain({"url": url})["url"], url)


class RepeatAndRehearsalTests(InitiativeGateTests):
    """Nothing in the ladder stopped the same notice firing every four hours,
    and initiative_log() being readable is not the same as it being read."""

    def test_the_same_thing_said_twice_is_suppressed(self) -> None:
        initiative.set_ceiling(3)
        initiative.notice("kalshi moved", rung=3)
        out = initiative.notice("kalshi moved", rung=3)
        self.assertEqual(out["rung"], 0)
        self.assertIn("already told him", out["why"])
        self.assertIsNone(out["say_on_channel"])

    def test_punctuation_and_case_do_not_make_it_a_new_thing(self) -> None:
        initiative.set_ceiling(3)
        initiative.notice("Kalshi moved.", rung=3)
        self.assertEqual(initiative.notice("kalshi moved", rung=3)["rung"], 0)

    def test_worse_news_still_gets_through(self) -> None:
        """Changed wording is changed news. Down 12 and down 25 are two
        different things and both deserve to land."""
        initiative.set_ceiling(3)
        initiative.notice("kalshi down 12%", rung=3)
        self.assertEqual(initiative.notice("kalshi down 25%", rung=3)["rung"], 3)

    def test_escalating_the_same_fact_is_allowed(self) -> None:
        """He put it on the screen an hour ago and it now deserves the phone.
        Suppression is for repeats at the same volume, not for getting louder."""
        initiative.set_ceiling(3)
        initiative.notice("kalshi moved", rung=1)
        self.assertEqual(initiative.notice("kalshi moved", rung=3)["rung"], 3)

    def test_going_quieter_about_the_same_thing_is_a_repeat(self) -> None:
        initiative.set_ceiling(3)
        initiative.notice("kalshi moved", rung=3)
        self.assertEqual(initiative.notice("kalshi moved", rung=1)["rung"], 0)

    def test_a_dry_run_reaches_the_log_and_nothing_else(self) -> None:
        """A made-up number landed on his actual television during testing
        today. That is what this exists to stop."""
        initiative.set_ceiling(4)
        with patch("homectl.express.signal") as pulse, \
             patch("homectl.ambient.announce") as spoke:
            out = initiative.notice("pretend kalshi crashed", rung=4, dry=True)
        pulse.assert_not_called()
        spoke.assert_not_called()
        self.assertTrue(out["dry"])
        self.assertIsNone(out["say_on_channel"])
        self.assertEqual(len(self._rows()), 1)

    def test_a_dry_run_never_reaches_the_screen(self) -> None:
        initiative.set_ceiling(4)
        initiative.notice("pretend kalshi crashed", rung=1, dry=True)
        self.assertEqual(initiative.noticing(), [])

    def test_a_rehearsal_does_not_block_the_real_one(self) -> None:
        initiative.set_ceiling(3)
        initiative.notice("kalshi moved", rung=3, dry=True)
        self.assertEqual(initiative.notice("kalshi moved", rung=3)["rung"], 3)

    def test_a_suppressed_notice_does_not_itself_suppress_the_next(self) -> None:
        """Otherwise one repeat would silence the topic for a day."""
        initiative.set_ceiling(1)
        initiative.notice("kalshi moved", rung=1)
        initiative.notice("kalshi moved", rung=1)
        rows = [r for r in self._rows() if r.get("suppressed")]
        self.assertEqual(len(rows), 1)

    def test_the_house_style_is_applied_before_it_is_handed_to_his_phone(self) -> None:
        """This is the one path into Telegram that homectl can still reach."""
        initiative.set_ceiling(3)
        out = initiative.notice("kalshi moved — badly", rung=3)
        self.assertEqual(out["say_on_channel"], "kalshi moved, badly")


if __name__ == "__main__":
    unittest.main()
