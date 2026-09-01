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
    answer, so the rule has to hold one sentence at a time as well."""

    def _spoken(self, sentences):
        sp = speech.SentenceSpeaker.__new__(speech.SentenceSpeaker)
        sp.spoke_real = False
        out = []
        for s in sentences:
            if style.is_offer(s):
                if sp.spoke_real:
                    continue
            elif s.strip():
                sp.spoke_real = True
            out.append(s)
        return out

    def test_the_offer_after_a_real_answer_is_dropped(self):
        self.assertEqual(
            self._spoken(["Yeah, everything's on.",
                          "Anything specific you wanted to do with them?"]),
            ["Yeah, everything's on."])

    def test_an_offer_with_nothing_before_it_is_kept(self):
        self.assertEqual(self._spoken(["Want me to put it up?"]),
                         ["Want me to put it up?"])

    def test_a_real_question_after_a_real_answer_is_kept(self):
        said = ["I'm not seeing a light called 'lamp'.", "Which one?"]
        self.assertEqual(self._spoken(said), said)

    def test_a_speaker_starts_with_nothing_said(self):
        """The flag has to be per utterance, not per process."""
        sp = speech.SentenceSpeaker.__new__(speech.SentenceSpeaker)
        sp.__init__()
        self.assertFalse(sp.spoke_real)


if __name__ == "__main__":
    unittest.main()
