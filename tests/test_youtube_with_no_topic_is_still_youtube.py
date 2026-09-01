"""He asked for YouTube. Give him YouTube.

"Hey Jarvis, put on some YouTube." "Throw some YouTube." Both are Chris's own
words out of the conversation log. The panel route answered a bare `youtube`
with `{"ok": False, "why": "say what to play"}`, and Burse turned that into
"You gotta tell me what to put on. What are you looking for?"

He is standing in front of a screen he owns, and the answer costs nothing: put
the home page up and let him choose from a page instead of out of his head.
Across 521 real turns he ends 29% of his answers with a question back, and
this is what most of them look like: a refusal wearing a friendly voice.
"""
import unittest
from unittest import mock

import server


class YouTubeWithNoTopicTests(unittest.TestCase):

    def _panel(self, action, value=""):
        shown = {}

        def show(body):
            shown.update(body)
            return {"payload": {"src": body.get("src", "")}}

        with mock.patch.object(server, "_stage_show", side_effect=show), \
             mock.patch.object(server, "_tv_acted"):
            out = server._watch_on_panel(action, value, {})
        return out, shown

    def test_no_topic_still_puts_youtube_on_the_screen(self):
        out, shown = self._panel("youtube")
        self.assertTrue(out["ok"])
        self.assertIn("youtube.com", shown["src"])

    def test_it_fills_the_screen_because_a_video_is_the_point(self):
        _, shown = self._panel("youtube")
        self.assertEqual(shown["size"], "full")

    def test_he_is_told_what_to_say_not_asked_what_he_wants(self):
        """The note steers the model away from the question back.

        Anything in a tool result can end up spoken, so this one is written to
        be read: it says the page is up and he can name one from here.
        """
        out, _ = self._panel("youtube")
        self.assertNotIn("?", out.get("say", ""))
        self.assertIn("up", out["say"].lower())

    def test_a_topic_still_searches_for_it(self):
        """The ordinary path must not change."""
        with mock.patch.object(server, "_panel_search",
                               return_value={"ok": False, "why": "stub"}) as srch, \
             mock.patch.object(server, "_tv_acted"):
            server._watch_on_panel("youtube", "skateboarding", {})
        self.assertEqual(srch.call_args[0][0]["value"], "skateboarding")


if __name__ == "__main__":
    unittest.main()
