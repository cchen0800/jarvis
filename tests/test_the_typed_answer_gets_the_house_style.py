"""What he types is held to the same rule as what he says.

`speech.say()` strips em dashes on the way to the speaker, so anything spoken
in the room was already clean. The text `ask()` HANDS BACK was not, and that
is the half Chris reads: the phone shortcut, the conversation log, and any
client reading the HTTP response.

The silent exam caught two in eight questions on 2026-09-01:

    "Light bars and TV backlight are on. Bedroom bulb is off. Also - I'm
     Burse, not Jarvis."                              (an em dash, and a lecture)
    "TV backlight I didn't check - want me to?"       (an em dash, and an offer)

No em dashes is the rule Chris has asked for more than any other. It is in his
global instructions, in SOUL.md, and in the first line of homectl/style.py.
"""
import unittest
from unittest import mock

import server
from homectl import style


class TheTypedAnswerTests(unittest.TestCase):

    def _asked(self, answer):
        with mock.patch.object(server, "_ask_route",
                               return_value={"answer": answer,
                                             "source": "test"}), \
             mock.patch.object(server.convo, "Turn") as turn:
            turn.return_value = mock.MagicMock()
            return server.ask("anything", speak=False)["answer"]

    def test_the_em_dash_never_reaches_his_phone(self):
        got = self._asked("Bedroom bulb is off. Also — I'm Burse, not Jarvis.")
        self.assertFalse(style.has_dash(got), got)

    def test_the_double_hyphen_form_too(self):
        self.assertFalse(style.has_dash(self._asked("a -- b")))

    def test_the_offer_goes_as_well(self):
        """Same rule as the voice: he does not end by offering more."""
        got = self._asked("Light bars are on. Want me to check the rest?")
        self.assertEqual(got, "Light bars are on.")

    def test_an_ordinary_answer_is_untouched(self):
        for good in ("Lamp's on.", "It's 9 41 PM.", "Which light did you mean?"):
            with self.subTest(good=good):
                self.assertEqual(self._asked(good), good)

    def test_an_answer_that_is_only_a_question_survives(self):
        self.assertEqual(self._asked("Want me to put it up?"),
                         "Want me to put it up?")


if __name__ == "__main__":
    unittest.main()
