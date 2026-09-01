"""A page that has been closed is not a stale page. It is no page.

`/stage/panel-text` is the one thing Burse reads when Chris asks what is on
the screen or asks him to read it out. It caches the last page the appliance
reported, and marks the cache stale after sixty seconds.

The exam closed a Wikipedia page and read the endpoint back three seconds
later. It returned 1766 characters of the Mango article, age 5.0s, stale
False, while the television was showing the room's own cards. The age check
cannot catch this: the ghost is young. Every path that swaps the panel for
something else left one behind, which is the same shape as the bug that had
Burse describing a page nobody could see earlier the same evening.
"""
import unittest
from unittest import mock

import server


class AClosedPageIsNoPageTests(unittest.TestCase):

    def _with_stage(self, kind, cached_text="the mango is a stone fruit"):
        row = {"at": 1788235000.0, "text": cached_text,
               "url": "https://en.wikipedia.org/wiki/Mango", "elements": []}
        return (mock.patch.object(server.stage, "state",
                                  return_value={"kind": kind}),
                mock.patch.object(server, "_PANEL_TEXT", row))

    def test_cards_on_the_screen_means_there_is_no_page(self):
        stage, cache = self._with_stage("cards")
        with stage, cache:
            got = server._panel_text_get()
        self.assertFalse(got["ok"])
        self.assertEqual(got["text"], "")
        self.assertIn("cards", got["why"])

    def test_the_ghost_never_reaches_him_however_young(self):
        """The cache was five seconds old and read as live."""
        stage, cache = self._with_stage("cards")
        with stage, cache:
            got = server._panel_text_get()
        self.assertNotIn("mango", str(got).lower())

    def test_an_open_panel_still_reads_normally(self):
        """The guard must not blind him to a page that IS up."""
        stage, cache = self._with_stage("panel")
        with stage, cache, \
             mock.patch.object(server, "_read_panel_now", return_value=None):
            got = server._panel_text_get()
        self.assertTrue(got["ok"])
        self.assertIn("mango", got["text"].lower())

    def test_an_unknown_stage_falls_through_to_the_cache(self):
        """Early in a boot the stage has no state at all.

        Refusing then would make him blind to a page he can see, which is the
        failure this endpoint was written to fix in the first place.
        """
        with mock.patch.object(server.stage, "state", return_value=None), \
             mock.patch.object(server, "_PANEL_TEXT",
                               {"at": 1788235000.0, "text": "hello",
                                "url": "u", "elements": []}), \
             mock.patch.object(server, "_read_panel_now", return_value=None):
            got = server._panel_text_get()
        self.assertTrue(got["ok"])


if __name__ == "__main__":
    unittest.main()
