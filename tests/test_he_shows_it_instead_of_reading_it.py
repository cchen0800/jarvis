"""The general habit: anything with shape goes on the screen.

`weather` and `directions` each solved this for one topic. This is the rest of
it. Chris, 2026-09-01: "fix the general habit, make him use the stage always."

The measurement that shaped it. Over his last 130 spoken turns the median is
THREE words and the mean 6.9, so he is not generally chatty. All eight turns
over twenty-five words are Jarvis narrating something a screen was already
there to show:

    66 words on what skateboarding is        (read off a page he had open)
    37 words on a hotel listing              (read off a page he had open)
    31 words on a hoodie collection          (read off a page he had open)
    102 words on his ACL rehab               (from ask_brain)

A prompt asking for brevity does not survive a tool that hands the model a
paragraph. So the tools put the paragraph where it belongs first, and hand
back what to say instead.
"""
import unittest
from unittest import mock

from homectl import live


LONG = " ".join(f"word{i}" for i in range(80))
SHORT = "Lights are on."


class ALongAnswerGoesOnTheScreenTests(unittest.TestCase):

    def setUp(self):
        self.tools = live.Tools()
        self.sent = []
        self.tools._server_post = (
            lambda p, b, timeout=None: self.sent.append((p, b)) or {"ok": True})

    def _run(self, text, kind="idle"):
        with mock.patch("homectl.stage.state", return_value={"kind": kind}):
            return self.tools.show_if_long("a question", text)

    def test_it_reaches_the_screen(self):
        self._run(LONG)
        self.assertEqual(self.sent[0][0], "/tv/show")
        self.assertEqual(self.sent[0][1]["kind"], "text")

    def test_the_whole_answer_goes_there_not_a_summary(self):
        self._run(LONG)
        self.assertIn("word79", self.sent[0][1]["body"])

    def test_the_model_is_told_to_say_one_sentence(self):
        out = self._run(LONG)
        self.assertIn("ONE short sentence", out)
        self.assertIn("ON THE SCREEN", out)

    def test_a_short_answer_is_left_completely_alone(self):
        self.assertEqual(self._run(SHORT), SHORT)
        self.assertEqual(self.sent, [])

    def test_the_threshold_is_near_where_a_spoken_answer_stops_working(self):
        self.assertGreater(live.Tools.SHOW_OVER_WORDS, 25)
        self.assertLessEqual(live.Tools.SHOW_OVER_WORDS, 45)

    def test_nothing_is_shown_when_there_is_nothing_to_say(self):
        self.assertEqual(self._run(""), "")
        self.assertEqual(self.sent, [])


class ItNeverStealsTheScreenTests(unittest.TestCase):
    """Taking away a page or a video Chris chose, to show him a paragraph, is
    a worse failure than reading the paragraph out."""

    def setUp(self):
        self.tools = live.Tools()
        self.sent = []
        self.tools._server_post = (
            lambda p, b, timeout=None: self.sent.append((p, b)) or {"ok": True})

    def test_a_page_he_put_up_is_left_alone(self):
        with mock.patch("homectl.stage.state", return_value={"kind": "panel"}):
            out = self.tools.show_if_long("q", LONG)
        self.assertEqual(self.sent, [])
        self.assertEqual(out, LONG)

    def test_his_own_resting_surfaces_may_be_painted_over(self):
        for kind in ("idle", "face", "os", "text", "cards"):
            with self.subTest(kind=kind):
                self.sent.clear()
                with mock.patch("homectl.stage.state",
                                return_value={"kind": kind}):
                    self.tools.show_if_long("q", LONG)
                self.assertTrue(self.sent, f"{kind} should have yielded")

    def test_no_screen_at_all_falls_back_to_saying_it(self):
        """Reading it out beats silence."""
        self.tools._server_post = mock.Mock(side_effect=OSError("no stage"))
        with mock.patch("homectl.stage.state", return_value={"kind": "idle"}):
            self.assertEqual(self.tools.show_if_long("q", LONG), LONG)

    def test_an_unreadable_stage_does_not_break_the_answer(self):
        with mock.patch("homectl.stage.state", side_effect=RuntimeError("?")):
            self.assertTrue(self.tools.show_if_long("q", LONG))


class TheDeepAnswerUsesItTests(unittest.TestCase):
    """ask_brain is where the 102 word rehab answer came from."""

    def test_its_answer_goes_through_the_rule(self):
        import inspect
        self.assertIn("show_if_long",
                      inspect.getsource(live.Tools._ask_brain))

    def test_a_timeout_still_never_names_the_machinery(self):
        body = __import__("inspect").getsource(live.Tools._ask_brain)
        self.assertIn("never name the", body)


class APageHeIsLookingAtTests(unittest.TestCase):
    """The worst version: reading out a page he can see."""

    def setUp(self):
        self.tools = live.Tools()

    def test_the_result_says_he_can_see_it(self):
        out = self.tools._already_visible({"text": "a page full of words"})
        self.assertIn("LOOKING at this page", out["note"])

    def test_nothing_is_trimmed_or_shown(self):
        out = self.tools._already_visible({"text": "abc"})
        self.assertEqual(out["text"], "abc")

    def test_an_empty_read_is_untouched(self):
        self.assertEqual(self.tools._already_visible({"error": "no page"}),
                         {"error": "no page"})

    def test_read_and_scroll_both_go_through_it(self):
        import inspect
        body = inspect.getsource(live.Tools._browse)
        self.assertEqual(body.count("_already_visible"), 2)


class ThePromptSaysItTooTests(unittest.TestCase):
    """The filter is the floor. He should not generate it in the first place."""

    def test_the_screen_rule_is_in_the_prompt(self):
        text = live.SYSTEM if hasattr(live, "SYSTEM") else ""
        if not text:
            import inspect
            text = inspect.getsource(live)
        self.assertIn("YOU HAVE A SCREEN", text)
        self.assertIn("A wall of speech is a failure of the screen", text)

    def test_it_names_the_tool_to_reach_for(self):
        import inspect
        self.assertIn("show_on_tv", inspect.getsource(live))


if __name__ == "__main__":
    unittest.main()
