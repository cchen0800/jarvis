"""The morning brief timed out every single morning.

Chris kept hearing "My brain is not answering right now." The brain was fine:
`GET /health` on the Mini said ok, and a small question came back in seven
seconds.

The brief is not a small question. It asks the brain to read INDEX.md and
whichever context branches matter today, and measured on the Mini on
2026-09-01 that took **75.5 seconds** against a 60 second ceiling. So it
failed on the clock, every time, and `except Exception: return ""` threw the
reason away. The only evidence anything was wrong was Chris hearing the
fallback line out loud.

Three things were wrong and all three are fixed here: the ceiling, the
silence, and the line itself.
"""
import unittest
from unittest import mock

from homectl import ambient, style


class TheCeilingFitsTheWorkTests(unittest.TestCase):

    def test_it_allows_longer_than_the_brief_actually_takes(self):
        """75.5s measured. A ceiling under that is a guaranteed failure."""
        import inspect
        default = inspect.signature(ambient._brain).parameters["timeout"].default
        self.assertGreater(default, 90)

    def test_the_reason_is_never_swallowed(self):
        """A silent failure is the normal failure here."""
        with mock.patch.object(ambient.urllib.request, "urlopen",
                               side_effect=TimeoutError("too slow")), \
             mock.patch("sys.stderr") as err:
            self.assertEqual(ambient._brain("anything"), "")
        said = " ".join(str(c) for c in err.write.call_args_list)
        self.assertIn("TimeoutError", said)

    def test_a_good_answer_says_how_long_it_took(self):
        """So the next time it creeps past the ceiling, the log shows it
        creeping rather than only the day it breaks."""
        r = mock.MagicMock()
        r.__enter__ = lambda s: s
        r.__exit__ = lambda *a: None
        with mock.patch.object(ambient.urllib.request, "urlopen", return_value=r), \
             mock.patch.object(ambient.json, "load",
                               return_value={"answer": "Morning."}), \
             mock.patch("sys.stderr") as err:
            self.assertEqual(ambient._brain("anything"), "Morning.")
        said = " ".join(str(c) for c in err.write.call_args_list)
        self.assertIn("answered in", said)


class TheFallbackIsForAPersonTests(unittest.TestCase):

    def _fallback(self) -> str:
        with mock.patch.object(ambient, "_brain", return_value=""), \
             mock.patch.object(ambient, "held", return_value=[]):
            return ambient.compose_brief(now=0)

    def test_it_does_not_name_a_daemon(self):
        """Chris does not have a brain, he has a morning."""
        said = self._fallback().lower()
        self.assertNotIn("brain", said)

    def test_it_still_greets_him_and_says_there_is_nothing(self):
        said = self._fallback()
        self.assertIn("Good morning", said)
        self.assertTrue(said.strip().endswith("."))


class OneBriefOneStyleTests(unittest.TestCase):
    """deliver_brief puts this exact string on the TV before it ever reaches
    speech.say, so styling it at the speaker left an em dash on the screen."""

    def _composed(self, answer: str) -> str:
        with mock.patch.object(ambient, "_brain", return_value=answer), \
             mock.patch.object(ambient, "held", return_value=[]):
            return ambient.compose_brief(now=0)

    def test_the_em_dash_never_reaches_the_screen(self):
        out = self._composed("The IT thing's tightening up—nothing blowing up "
                             "today.")
        self.assertFalse(style.has_dash(out), out)

    def test_an_offer_goes_too(self):
        out = self._composed("Leads need applying. Want me to pull them up?")
        self.assertNotIn("Want me to", out)

    def test_plumbing_goes_too(self):
        out = self._composed("Authorize the home tools first. Dad texted you.")
        self.assertNotIn("uthoriz", out)
        self.assertIn("Dad texted you.", out)

    def test_a_clean_brief_is_left_alone(self):
        good = ("Room's good, you're on schedule. Focus on the Runpod "
                "application this morning.")
        self.assertEqual(self._composed(good), good)


if __name__ == "__main__":
    unittest.main()
