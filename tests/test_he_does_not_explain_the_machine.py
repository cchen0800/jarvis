"""Chris asked for a light and heard about OAuth.

Eleven of twenty-two answers in the silent exam on 2026-09-01 were about the
plumbing rather than the room:

    "I need permission to control the lights in this session. You'll need to
     authorize the home tools either in an interactive Claude Code session or
     through your settings before I can turn off the other lights for you."
    "I don't have access to the timer function in this session."
    "I can't order food in this session."

He is in bed. He cannot authorize anything from there, he did not ask how
Jarvis works, and none of it is spoken English. It is not a dev-only problem
either: any time the cold CLI answers without a tool, this is what comes out
of the HomePod.

The prompt now forbids it and this filter guarantees it, for the same reason
`no_offer` sits next to it: a rule in a prompt is weighed against every other
rule and sometimes lost.
"""
import unittest

from homectl import style


REAL_ANSWERS = [
    "I need permission to control the lights in this session. You'll need to "
    "authorize the home tools either in an interactive Claude Code session or "
    "through your settings before I can turn off the other lights for you.",
    "I don't have access to the timer function in this session.",
    "I can't order food in this session.",
    "I need permission to control the music in this session. You'll need to "
    "authorize the home tools to skip or change what's playing.",
    "The home tools need to be authorized in an interactive session or via "
    "your Claude Code settings before I can control the lights.",
    # These two survived the first pattern: no plumbing noun, just the word
    # permission. Chris does not have permissions, he has a light switch.
    "I need permission to control the lights.",
    "I need permission to pause the music.",
]


class ThePlumbingNeverReachesTheRoomTests(unittest.TestCase):

    def test_every_answer_the_exam_caught_is_gone(self):
        for said in REAL_ANSWERS:
            with self.subTest(said=said[:40]):
                out = style.no_plumbing(said)
                self.assertNotIn("authoriz", out.lower())
                self.assertNotIn("claude code", out.lower())
                self.assertNotIn("this session", out.lower())
                self.assertNotIn("permission", out.lower())

    def test_what_is_left_is_still_an_answer(self):
        """Silence is worse than a refusal. He has to say something."""
        for said in REAL_ANSWERS:
            with self.subTest(said=said[:40]):
                self.assertTrue(style.no_plumbing(said).strip())

    def test_the_refusal_is_one_short_spoken_sentence(self):
        out = style.no_plumbing(REAL_ANSWERS[0])
        self.assertLessEqual(len(out.split()), 8)
        self.assertTrue(out.endswith("."))


class TheRealAnswerSurvivesTests(unittest.TestCase):

    def test_a_plain_answer_is_untouched(self):
        for good in ("The lamp is on at 40%.",
                     "Lights off.",
                     "Playing jazz on Spotify.",
                     "In the closet on the top shelf."):
            with self.subTest(good=good):
                self.assertEqual(style.no_plumbing(good), good)

    def test_a_real_question_back_survives(self):
        """no_offer's rule holds here too: a clarifying question is him doing
        his job, not him explaining himself."""
        q = "I cannot find a light called lamp, which one did you mean?"
        self.assertEqual(style.no_plumbing(q), q)

    def test_only_the_plumbing_sentence_goes(self):
        mixed = ("Dad texted you. Authorize the home tools first.")
        self.assertEqual(style.no_plumbing(mixed), "Dad texted you.")

    def test_the_word_session_alone_is_not_plumbing(self):
        """He talks about gym sessions. The pattern has to be narrower than
        the word."""
        said = "Your next gym session is Thursday."
        self.assertEqual(style.no_plumbing(said), said)

    def test_a_tool_that_is_a_real_object_survives(self):
        said = "The tools are in the closet on the top shelf."
        self.assertEqual(style.no_plumbing(said), said)


class ItIsWiredInEverywhereTests(unittest.TestCase):
    """Three surfaces, because the answer reaches Chris by three routes: the
    HomePod, the phone shortcut, and the log a review reads."""

    def test_the_spoken_answer(self):
        import inspect
        from homectl import speech
        self.assertIn("no_plumbing", inspect.getsource(speech.say))

    def test_the_typed_answer(self):
        import inspect
        import server
        self.assertIn("no_plumbing", inspect.getsource(server.ask))

    def test_the_written_turn(self):
        import inspect
        from homectl import convo
        self.assertIn("no_plumbing", inspect.getsource(convo.Turn))

    def test_the_prompt_asks_for_it_too(self):
        """The filter is the floor, not the plan. He should not generate it."""
        import server
        for word in ("Claude Code", "permissions", "cannot do that from here"):
            self.assertIn(word, server.VOICE_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
