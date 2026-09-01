"""The browser stopped being a page Burse pokes at and started being a place.

Five faults, all seen in the room, all with the same shape: the model was
doing work the room should do, and reporting requests as if they were results.

  - "Search YouTube for otters" built a Google image search. A URL written by
    a model is indistinguishable from any other URL, so nothing downstream
    could catch it.
  - "Play the one about spy cameras" had no way to be said. Only counting
    existed, so the description had to be turned into a number first.
  - What Chris wanted was two rows below the fold, and the answer was "I
    cannot find it" about a page where it is plainly there.
  - Every action answered with its own request. "Clicked" is a description of
    what was sent, and Burse read it out as an outcome.
  - The read numbered one list and the pick counted another, so "the third
    one" meant two different things depending on which call was made.
"""
from __future__ import annotations

import threading
import time
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, stage


def _els(*rows):
    """Elements the way the walker hands them over: label, top, area."""
    out = []
    for i, row in enumerate(rows, 1):
        label, top = row[0], row[1]
        out.append({"ref": f"ref_{i}", "kind": "link", "label": label,
                    "where": "content", "area": row[2] if len(row) > 2 else 40000,
                    "top": top, "left": 0, "href": "/watch?v=x",
                    "onscreen": True})
    return out


class SearchingTheSiteHeNamedTests(unittest.TestCase):
    """He asked for YouTube and got Google Images, on the screen, silently."""

    def test_youtube_search_goes_to_youtube(self) -> None:
        url = server._search_url("youtube", "otters holding hands")
        self.assertIn("youtube.com/results?search_query=", url)
        self.assertIn("otters", url)

    def test_every_site_he_can_name_has_an_address(self) -> None:
        for site in ("google", "images", "news", "maps", "wikipedia",
                     "youtube"):
            self.assertTrue(server._search_url(site, "x").startswith("https://"),
                            site)

    def test_a_site_that_does_not_exist_is_refused_by_name(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        out = server._panel_search({"site": "bandcamp", "what": "otters"})
        self.assertFalse(out["ok"])
        self.assertIn("bandcamp", out["why"])
        self.assertIn("youtube", out["the_real_ones"])

    def test_searching_for_nothing_opens_the_site(self) -> None:
        """This used to be a refusal, and the refusal was the bug.

        "Hey Jarvis, put on some YouTube" is Chris's own phrasing, and it got
        {"ok": False, "why": "say what to search for"} back, which he heard as
        "You gotta tell me what to search for, dude. Nothing showed up." He is
        looking at a screen he owns. See
        tests/test_youtube_with_no_topic_is_still_youtube.py.
        """
        out = server._panel_search({"site": "youtube"})
        self.assertTrue(out["ok"])
        self.assertIn("youtube.com", out["showing"])

    def test_the_model_never_writes_the_address(self) -> None:
        # It supplies the site and the words. Everything else is the room's.
        body = live._search_body({"action": "stage_search", "site": "youtube",
                                  "value": "otters"})
        self.assertEqual(body, {"site": "youtube", "what": "otters"})
        self.assertNotIn("http", str(body))

    def test_an_unnamed_site_falls_back_to_the_web(self) -> None:
        self.assertEqual(live._search_body({"value": "otters"})["site"],
                         "google")

    def test_it_reaches_both_dispatch_tables(self) -> None:
        self.assertEqual(live._stage_call({"action": "stage_search",
                                           "site": "youtube",
                                           "value": "otters"})[:2],
                         ("POST", "/stage/search"))

    def test_look_up_and_search_share_one_table(self) -> None:
        # Two tables of search addresses drift, and the drift shows up as the
        # same words going to different places on different days.
        self.assertEqual(server._lookup_url("otters", "images"),
                         server._search_url("images", "otters"))


class PickingTheOneHeDescribedTests(unittest.TestCase):
    """"Play the one about spy cameras" is the ordinary sentence."""

    def test_the_words_he_used_find_the_row(self) -> None:
        found = server._results(_els(("Cooking a whole fish", 100),
                                     ("Tiny spy cameras, tested", 400),
                                     ("Skate park lines", 700)))
        self.assertEqual(server._like("spy cameras", found)[0]["label"],
                         "Tiny spy cameras, tested")

    def test_a_plural_matches_a_singular(self) -> None:
        found = server._results(_els(("The spy camera nobody bought", 100)))
        self.assertTrue(server._like("spy cameras", found))

    def test_one_common_word_is_not_a_match(self) -> None:
        # Half the asked-for words have to land. Matching on "the" is how you
        # click the wrong video with total confidence.
        found = server._results(_els(("Cooking a whole fish", 100)))
        self.assertEqual(server._like("spy cameras", found), [])

    def test_filler_words_are_not_what_it_matches_on(self) -> None:
        found = server._results(_els(("Cooking a whole fish", 100)))
        self.assertEqual(server._like("play the one about that video", found),
                         [])

    def test_the_better_match_comes_first(self) -> None:
        found = server._results(_els(("Spy gear roundup", 100),
                                     ("Tiny spy cameras, tested", 400)))
        self.assertEqual(server._like("spy cameras", found)[0]["label"],
                         "Tiny spy cameras, tested")


class LookingFurtherDownThePageTests(unittest.TestCase):
    """"I cannot find it" about a page where it is plainly two rows down."""

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        self.reads = [
            {"url": "https://a.test", "title": "t", "end": False,
             "elements": _els(("Cooking a whole fish", 100))},
            {"url": "https://a.test", "title": "t", "end": False,
             "elements": _els(("Tiny spy cameras, tested", 100))},
        ]
        self.clicked: list[dict] = []
        self._read, self._click = server._read_panel_now, server._panel_click
        server._read_panel_now = lambda wait_s=4.0: (
            self.reads.pop(0) if self.reads else None)
        server._panel_click = lambda b: (self.clicked.append(b) or
                                         {"ok": True, "clicked": "x"})

    def tearDown(self) -> None:
        server._read_panel_now, server._panel_click = self._read, self._click
        stage.show("idle", {})

    def test_it_scrolls_until_it_finds_him_what_he_asked_for(self) -> None:
        out = server._panel_pick({"like": "spy cameras"})
        self.assertTrue(out["ok"])
        self.assertEqual(out["matched"], "Tiny spy cameras, tested")
        self.assertEqual(out["looked_screens"], 2)

    def test_it_stops_at_the_bottom_rather_than_forever(self) -> None:
        self.reads = [{"url": "https://a.test", "title": "t", "end": True,
                       "elements": _els(("Cooking a whole fish", 100))}]
        out = server._panel_pick({"like": "spy cameras"})
        self.assertFalse(out["ok"])
        self.assertIn("spy cameras", out["why"])

    def test_a_description_outranks_a_number_it_invented(self) -> None:
        # The model reaches for both at once, and the number in that call is
        # always a 1 it made up.
        body = live._pick_body({"like": "spy cameras", "nth": 1})
        self.assertNotIn("nth", body)
        self.assertEqual(body["like"], "spy cameras")

    def test_counting_still_works(self) -> None:
        self.assertEqual(live._pick_body({"nth": 3})["nth"], 3)


class SayingWhereItWentTests(unittest.TestCase):
    """A click that reports its own label lets him narrate the intention.

    "First one, coming right up," said about a channel page with no video on
    it at all. The room knows where the click landed; handing him that is the
    difference between a claim and an observation.
    """

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        server._panel_text_put({"url": "https://a.test", "text": "x" * 20,
                                "elements": [{"ref": "ref_1", "kind": "link",
                                              "label": "A video",
                                              "where": "content", "area": 900,
                                              "onscreen": True}]})
        self._await, self._read = server._await_act, server._read_panel_now
        server._await_act = lambda i: {"id": i, "ok": True}
        server._read_panel_now = lambda wait_s=4.0: {
            "url": "https://youtube.com/watch?v=real", "title": "Otters",
            "text": "", "end": True, "elements": []}

    def tearDown(self) -> None:
        server._await_act, server._read_panel_now = self._await, self._read
        stage.show("idle", {})

    def test_a_click_hands_back_the_page_it_reached(self) -> None:
        out = server._panel_click({"ref": "ref_1"})
        self.assertEqual(out["landed"], "https://youtube.com/watch?v=real")
        self.assertEqual(out["landed_title"], "Otters")
        self.assertEqual(out["landed_kind"], "video")

    def test_pressing_enter_hands_back_the_page_it_reached(self) -> None:
        out = server._panel_type({"ref": "ref_1", "text": "otters",
                                  "enter": True})
        self.assertEqual(out["landed"], "https://youtube.com/watch?v=real")

    def test_typing_without_enter_says_nothing_moved(self) -> None:
        # Only Enter can navigate, so only Enter pays for the read.
        out = server._panel_type({"ref": "ref_1", "text": "otters"})
        self.assertNotIn("landed", out)
        self.assertIn("nothing was submitted", out["note"])

    def test_a_scroll_says_whether_there_is_more(self) -> None:
        out = server._panel_scroll({"to": "down"})
        self.assertTrue(out["at_end"])

    def test_the_screen_going_quiet_is_said_out_loud(self) -> None:
        server._read_panel_now = lambda wait_s=4.0: None
        out = server._panel_click({"ref": "ref_1"})
        self.assertEqual(out["landed"], "")
        self.assertIn("did not say", out["landed_note"])


class OneListWithOneSetOfNumbersTests(unittest.TestCase):
    """The read ranked sixty handles by prominence and the pick counted a
    dozen by position, so "the third one" meant two different things."""

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        server._panel_text_put({
            "url": "https://a.test/results?q=otters", "text": "x" * 40,
            "elements": _els(("second down the page", 400),
                             ("first down the page", 100))})

    def tearDown(self) -> None:
        stage.show("idle", {})

    def test_the_read_numbers_what_the_pick_will_count(self) -> None:
        got = server._panel_text_get()["numbered"]
        self.assertEqual([r["n"] for r in got], [1, 2])
        self.assertEqual(got[0]["label"], "first down the page")

    def test_the_numbers_and_the_pick_agree(self) -> None:
        numbered = server._panel_text_get()["numbered"]
        counted = server._results(server._PANEL_TEXT["elements"])
        self.assertEqual([r["ref"] for r in numbered],
                         [e["ref"] for e in counted])


class KnowingWhatSortOfPageThisIsTests(unittest.TestCase):
    """"The first one" means a different thing on a results page than it does
    on an article, and he could not tell them apart."""

    def test_a_video_page_is_a_video(self) -> None:
        for url in ("https://www.youtube.com/watch?v=abc",
                    "https://youtu.be/abc", "https://vimeo.com/12345"):
            self.assertEqual(server._page_kind({"url": url}), "video", url)

    def test_a_search_page_is_results(self) -> None:
        for url in ("https://www.google.com/search?q=otters",
                    "https://www.youtube.com/results?search_query=otters"):
            self.assertEqual(server._page_kind({"url": url}), "results", url)

    def test_a_watch_page_is_not_read_as_a_search(self) -> None:
        # It carries a query too, so the order of the two tests is the whole
        # answer here.
        self.assertEqual(
            server._page_kind({"url": "https://youtube.com/watch?v=abc"}),
            "video")

    def test_a_wall_of_text_is_an_article(self) -> None:
        self.assertEqual(server._page_kind({"url": "https://a.test/post",
                                            "text": "x" * 2000,
                                            "elements": _els(("a link", 10))}),
                         "article")

    def test_it_says_page_when_it_does_not_know(self) -> None:
        # Not knowing is an answer. Guessing is not.
        self.assertEqual(server._page_kind({"url": "https://a.test/",
                                            "text": "hi"}), "page")


class AskingWhatIsUpWithoutReadingItAllTests(unittest.TestCase):
    """A full read is thousands of characters of context for a question that
    is usually much smaller than that."""

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        self._read = server._read_panel_now
        server._read_panel_now = lambda wait_s=4.0: {
            "url": "https://www.youtube.com/results?search_query=otters",
            "title": "otters - YouTube", "text": "x" * 900, "end": False,
            "y": 200, "elements": _els(("one", 100), ("two", 400))}

    def tearDown(self) -> None:
        server._read_panel_now = self._read
        stage.show("idle", {})

    def test_it_names_the_page_and_counts_what_is_on_it(self) -> None:
        out = server._panel_where()
        self.assertEqual(out["kind"], "results")
        self.assertEqual(out["countable"], 2)
        self.assertEqual(out["title"], "otters - YouTube")
        self.assertFalse(out["at_end"])

    def test_it_does_not_carry_the_page_text(self) -> None:
        self.assertNotIn("text", server._panel_where())

    def test_no_panel_is_said_plainly(self) -> None:
        stage.show("idle", {})
        self.assertFalse(server._panel_where()["ok"])

    def test_it_reaches_both_dispatch_tables(self) -> None:
        self.assertEqual(live._stage_call({"action": "stage_where"})[:2],
                         ("GET", "/stage/where"))


class AFreshReadIsActuallyFreshTests(unittest.TestCase):
    """It returned the moment the cache held anything at all. The cache is
    nearly always full, so it handed back the page from before the click."""

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        server._PANEL_TEXT.update({"at": time.time() - 60,
                                   "url": "https://old.test", "elements": []})

    def tearDown(self) -> None:
        stage.show("idle", {})

    def test_it_waits_for_a_read_that_came_after_it_asked(self) -> None:
        def answer():
            server._PANEL_TEXT.update({"at": time.time(),
                                       "url": "https://new.test"})
        threading.Timer(0.25, answer).start()
        got = server._read_panel_now(wait_s=3.0)
        self.assertEqual(got["url"], "https://new.test")

    def test_a_silent_screen_is_none_not_the_old_page(self) -> None:
        self.assertIsNone(server._read_panel_now(wait_s=0.4))


class TheToolSurfaceNamesThemTests(unittest.TestCase):
    """A tool the model cannot see is a tool that does not exist."""

    def _browse(self) -> dict:
        for group in live.TOOLS:
            for f in group.get("function_declarations", []):
                if f["name"] == "browse":
                    return f
        raise AssertionError("browse is gone")

    def test_both_new_actions_are_offered(self) -> None:
        enum = self._browse()["parameters"]["properties"]["action"]["enum"]
        self.assertIn("stage_search", enum)
        self.assertIn("stage_where", enum)

    def test_they_survive_on_a_machine_with_no_television(self) -> None:
        tool = live._panel_only(self._browse())
        enum = tool["parameters"]["properties"]["action"]["enum"]
        self.assertIn("stage_search", enum)
        self.assertIn("stage_where", enum)

    def test_the_sites_he_can_name_are_the_sites_that_work(self) -> None:
        offered = self._browse()["parameters"]["properties"]["site"]["enum"]
        for site in offered:
            self.assertIn(site, server._SEARCH_SITES, site)

    def test_a_wrong_action_names_the_new_ones(self) -> None:
        out = live._no_such_action("page_search")
        self.assertIn("stage_search", out["the_real_ones"])
        self.assertIn("stage_where", out["the_real_ones"])


if __name__ == "__main__":
    unittest.main()
