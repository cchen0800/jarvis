"""He asked for YouTube. Give him YouTube.

The rule lives in `_panel_search`, which is the door the bedroom actually
uses: the model reaches for `browse` with action `stage_search`, never for
`watch`. The first version of this fix went into `_watch_on_panel` and changed
nothing in the room, which is the third time in one evening that two
implementations of one capability let a fix pass its tests and miss the house.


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

    def _search(self, body):
        shown = {}

        def show(b):
            shown.update(b)
            return {"payload": {"src": b.get("src", "")}}

        with mock.patch.object(server, "_stage_show", side_effect=show):
            return server._panel_search(body), shown

    def _watch(self, action, value=""):
        shown = {}

        def show(b):
            shown.update(b)
            return {"payload": {"src": b.get("src", "")}}

        with mock.patch.object(server, "_stage_show", side_effect=show), \
             mock.patch.object(server, "_tv_acted"):
            out = server._watch_on_panel(action, value, {})
        return out, shown

    def test_the_door_the_bedroom_uses_opens_youtube(self):
        """browse action=stage_search with no value. This is the real one."""
        out, shown = self._search({"site": "youtube"})
        self.assertTrue(out["ok"])
        self.assertIn("youtube.com", shown["src"])

    def test_watch_with_no_topic_gets_there_too(self):
        out, shown = self._watch("youtube")
        self.assertTrue(out["ok"])
        self.assertIn("youtube.com", shown["src"])

    def test_it_fills_the_screen_because_a_video_is_the_point(self):
        _, shown = self._watch("youtube")
        self.assertEqual(shown["size"], "full")

    def test_every_site_he_can_search_is_a_site_he_can_open(self):
        """A topicless ask must never dead-end on a site that has a search."""
        for site in server._SEARCH_SITES:
            with self.subTest(site=site):
                out, shown = self._search({"site": site})
                self.assertTrue(out["ok"], f"{site} refused")
                self.assertTrue(shown["src"].startswith("https://"))

    def test_he_is_told_what_to_say_not_asked_what_he_wants(self):
        """Anything in a tool result can end up spoken, so this one is
        written to be read: the page is up, and he picks from it."""
        out, _ = self._search({"site": "youtube"})
        self.assertNotIn("?", out.get("say", ""))
        self.assertIn("up", out["say"].lower())

    def test_a_topic_still_searches_for_it(self):
        """The ordinary path must not change."""
        out, shown = self._search({"site": "youtube", "value": "skateboarding"})
        self.assertTrue(out["ok"])
        self.assertIn("search_query=skateboarding", shown["src"])

    def test_a_site_that_does_not_exist_still_says_so(self):
        out, _ = self._search({"site": "myspace"})
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
