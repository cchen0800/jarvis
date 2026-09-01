"""He never wanted "anything else?", and the prompt has never been enough.

The persona file bans these in its own words: "Never end by offering more.
'Anything else?', 'Anything else going on?', 'Hope that helps', 'Let me know
if you need anything' are one sentence wearing different clothes, and none of
them is ever right. He says the next thing when he has one. Worse, a question
holds the microphone open twice as long, so the habit costs him the room as
well as the time."

Across 521 real turns, 29% of his answers still end with a question back at
Chris. One evening's exam on 2026-08-31 produced six more:

    "Anything specific you wanted to do with them?"
    "Something specific you were trying to find?"
    "Want to know how they used to build them?"
    "Want me to find an open place nearby or put up a menu or something?"
    "YouTube is up. Pick one, or want me to scroll?"
    "What's actually on tap, dude?"

style.py exists for this and says so at the top: a rule written in a prompt is
weighed against every other rule in the file and sometimes lost. This one is
not weighed.
"""
import unittest
from unittest import mock

from homectl import speech, style


class TheOffersGoTests(unittest.TestCase):

    def test_the_six_from_that_evening(self):
        for said, want in [
            ("Yeah, everything's on. Light bars are red. Anything specific "
             "you wanted to do with them?",
             "Yeah, everything's on. Light bars are red."),
            ("Looks like the Wikipedia page for mangoes. Something specific "
             "you were trying to find?",
             "Looks like the Wikipedia page for mangoes."),
            ("It's the Wikipedia page for skateboarding. Want to know how "
             "they used to build them?",
             "It's the Wikipedia page for skateboarding."),
            ("Dude, can't do that. Want me to find an open place nearby or "
             "put up a menu or something?",
             "Dude, can't do that."),
            ("YouTube is up. Pick one, or want me to scroll?",
             "YouTube is up. Pick one."),
        ]:
            with self.subTest(said=said[:40]):
                self.assertEqual(style.no_offer(said), want)

    def test_the_classics_from_the_persona_file(self):
        for bad in ("Anything else?", "Anything else going on?",
                    "Let me know if you need anything?",
                    "Want me to do that?", "Should I put it up?",
                    "Need anything else?"):
            with self.subTest(bad=bad):
                self.assertTrue(style.is_offer(bad), bad)


class ARealQuestionSurvivesTests(unittest.TestCase):

    def test_a_question_that_is_him_doing_his_job(self):
        """He genuinely cannot tell which light, so he genuinely must ask."""
        said = ("I'm not seeing a light called 'lamp'. I can turn on the "
                "bars, the backlight, or the bulb, which one?")
        self.assertEqual(style.no_offer(said), said)

    def test_an_answer_that_is_only_an_offer_is_left_alone(self):
        """A question is a poor answer. Silence is a worse one."""
        for lone in ("Want me to put it up?", "Anything else?"):
            with self.subTest(lone=lone):
                self.assertEqual(style.no_offer(lone), lone)

    def test_plain_answers_are_untouched(self):
        for good in ("Lamp's on.", "It's 9 41 PM.", "Paused.",
                     "Skipped. Billie Holiday's on now.",
                     "Which light did you mean?"):
            with self.subTest(good=good):
                self.assertEqual(style.no_offer(good), good)


class TheStreamedVoiceDropsThemTooTests(unittest.TestCase):
    """The TV route speaks a sentence at a time and never sees the whole
    answer, so the rule has to hold one sentence at a time as well.

    This drives the real SentenceSpeaker. The first version of this test
    reimplemented the filter and asserted against its own copy, which proves
    the copy and nothing about the code that runs in the bedroom.
    """

    def _spoken(self, text):
        said = []
        with mock.patch.object(speech, "say",
                               side_effect=lambda t, **kw: said.append(t)), \
             mock.patch.object(speech.config, "ENV", {}):
            sp = speech.SentenceSpeaker()
            for word in text.split(" "):
                sp.feed(word + " ")
            sp.finish(text)
        return [t.strip() for t in said]

    def test_the_offer_after_a_real_answer_never_gets_rendered(self):
        said = self._spoken("Yeah, everything's on. Anything specific you "
                            "wanted to do with them?")
        self.assertTrue(said, "he said nothing at all")
        self.assertFalse(any("anything specific" in t.lower() for t in said),
                         said)
        self.assertTrue(any("everything's on" in t.lower() for t in said), said)

    def test_an_offer_with_nothing_before_it_is_still_said(self):
        """A question is a poor answer. Silence is a worse one."""
        said = self._spoken("Want me to put it up?")
        self.assertTrue(any("want me to put it up" in t.lower() for t in said),
                        said)

    def test_a_real_question_survives_the_stream(self):
        said = self._spoken("I'm not seeing a light called lamp. Which one?")
        self.assertTrue(any("which one" in t.lower() for t in said), said)

    def test_a_speaker_starts_with_nothing_said(self):
        """The flag has to be per utterance, not per process."""
        with mock.patch.object(speech.config, "ENV", {}):
            sp = speech.SentenceSpeaker()
        self.assertFalse(sp.spoke_real)


class TheLogRecordsWhatWasSaidTests(unittest.TestCase):
    """The conversation log is what a person and a harness both read to judge
    him, so it has to hold what the room actually said."""

    def test_the_offer_never_reaches_the_record(self):
        from homectl import convo
        written = []
        row = convo.Turn("s1")
        row.hear("are any lights on")
        row.say("Yeah, everything's on.")
        row.say(" Anything specific you wanted to do with them?")
        with mock.patch.object(convo, "_append", written.append):
            row.write()
        self.assertEqual(written[0]["said"], "Yeah, everything's on.")

    def test_a_real_answer_is_recorded_whole(self):
        from homectl import convo
        written = []
        row = convo.Turn("s2")
        row.hear("what time is it")
        row.say("It's 9 41 PM.")
        with mock.patch.object(convo, "_append", written.append):
            row.write()
        self.assertEqual(written[0]["said"], "It's 9 41 PM.")


if __name__ == "__main__":
    unittest.main()
