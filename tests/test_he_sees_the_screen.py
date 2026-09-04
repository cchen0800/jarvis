"""One night with the browser, 2026-09-04, and the four faults it showed.

  - "Every time I ask Jarvis to play a YouTube video, he always plays a
    short." The Shorts shelf sits between the first and second real result
    with the search words in every title, so the word match chose a Short
    every time.
  - "Press continue" reached the room as an empty ref. The model was told
    "say which ref" and told Chris there were "a couple of things that could
    be Continue". There was one.
  - "I put some examples on the screen," with no tool call at all. Chris: "it
    didn't put anything on the screen."
  - A browser on the screen came back to the brain as `showing: panel` and
    nothing else, so it could not choose, count or check.
"""
from __future__ import annotations

import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import convo, live, stage


def _el(ref, label, top, *, href="/watch?v=x", kind="link", area=40000,
        left=0, onscreen=True, where="content"):
    return {"ref": ref, "kind": kind, "label": label, "where": where,
            "area": area, "top": top, "left": left, "href": href,
            "onscreen": onscreen}


# A YouTube results page the way the walker handed it over on 2026-09-04:
# one real video, a shelf of five Shorts, another real video.
_OLLIE_PAGE = [
    _el("ref_1", "How To Ollie In Under 4 Minutes", 427),
    _el("ref_2", "HOW TO OLLIE FOR BEGINNERS", 1112, href="/shorts/M63a", left=96),
    _el("ref_3", "Learn How To Ollie EASY With These 5 Steps", 1112,
        href="/shorts/CehO", left=328),
    _el("ref_4", "How to Ollie on a Skateboard in Slow Motion", 1112,
        href="/shorts/4Gzg", left=560),
    _el("ref_5", "How to Ollie Effortlessly Part 2", 1112, href="/shorts/A-7q",
        left=793),
    _el("ref_6", "How to Ollie with Ricky Glaser", 1230),
]


class ShortsAreNotVideosTests(unittest.TestCase):

    def test_a_short_is_not_counted(self) -> None:
        found = server._results(_OLLIE_PAGE)
        self.assertEqual([e["ref"] for e in found], ["ref_1", "ref_6"])

    def test_the_word_match_no_longer_lands_on_a_short(self) -> None:
        # The Short scored three words of three; the lesson scored two.
        found = server._results(_OLLIE_PAGE)
        best = server._like("how to ollie on a skateboard", found)[0]
        self.assertEqual(best["ref"], "ref_1")

    def test_a_short_counts_when_he_says_the_word(self) -> None:
        found = server._results(_OLLIE_PAGE, shorts=True)
        self.assertEqual(len(found), 6)

    def test_the_pick_reads_the_word_short_off_his_words(self) -> None:
        stage.show("panel", {"size": "full", "src": "https://youtube.com/results?search_query=x"})
        clicked = []
        read, click = server._read_panel_now, server._panel_click
        server._read_panel_now = lambda wait_s=4.0: {
            "url": "https://youtube.com/results?search_query=x", "title": "t",
            "end": True, "elements": _OLLIE_PAGE}
        server._panel_click = lambda b: (clicked.append(b) or {"ok": True, "clicked": "x"})
        try:
            out = server._panel_pick({"like": "ollie shorts"})
            self.assertTrue(out["ok"])
            self.assertTrue(clicked[0]["ref"].startswith("ref_"))
            self.assertEqual(out["offered"], 6)
            clicked.clear()
            out = server._panel_pick({"like": "how to ollie"})
            self.assertEqual(out["offered"], 2)
            self.assertEqual(clicked[0]["ref"], "ref_1")
        finally:
            server._read_panel_now, server._panel_click = read, click
            stage.show("idle", {})

    def test_where_says_how_many_shorts_it_skipped(self) -> None:
        stage.show("panel", {"size": "full", "src": "https://youtube.com"})
        read = server._read_panel_now
        server._read_panel_now = lambda wait_s=4.0: {
            "url": "https://youtube.com/results?search_query=x", "title": "t",
            "end": True, "elements": _OLLIE_PAGE}
        try:
            out = server._panel_where()
            self.assertEqual(out["countable"], 2)
            self.assertEqual(out["shorts_skipped"], 4)
        finally:
            server._read_panel_now = read
            stage.show("idle", {})


class WatchSaysWhereItLandedTests(unittest.TestCase):
    """`watch youtube` used to answer "playing" with the label it clicked."""

    def setUp(self) -> None:
        self._search = server._panel_search
        self._wait = server._watch_wait_for_results
        self._pick = server._panel_pick
        server._panel_search = lambda b: {"ok": True}
        server._watch_wait_for_results = lambda seconds=12.0: {
            "ok": True, "countable": 2, "title": "results"}
        self.picks: list[dict] = []

    def tearDown(self) -> None:
        server._panel_search = self._search
        server._watch_wait_for_results = self._wait
        server._panel_pick = self._pick

    def test_a_video_page_is_playing(self) -> None:
        server._panel_pick = lambda b: (self.picks.append(b) or {
            "ok": True, "clicked": "How To Ollie", "landed_kind": "video",
            "landed": "https://youtube.com/watch?v=KJnZ",
            "landed_title": "How To Ollie In Under 4 Minutes"})
        out = server._watch_on_panel("youtube", "how to ollie", {})
        self.assertTrue(out["ok"])
        self.assertEqual(out["playing"], "How To Ollie In Under 4 Minutes")
        self.assertNotIn("short", out)
        self.assertFalse(self.picks[0]["shorts"])

    def test_anything_else_is_not_playing(self) -> None:
        server._panel_pick = lambda b: {
            "ok": True, "clicked": "CCS", "landed_kind": "page",
            "landed": "https://youtube.com/@ccs", "landed_title": "CCS"}
        out = server._watch_on_panel("youtube", "how to ollie", {})
        self.assertFalse(out["ok"])
        self.assertIn("not a video", out["why"])

    def test_the_word_short_is_passed_along_and_said_back(self) -> None:
        server._panel_pick = lambda b: (self.picks.append(b) or {
            "ok": True, "clicked": "x", "landed_kind": "video",
            "landed": "https://youtube.com/shorts/M63a", "landed_title": "x"})
        out = server._watch_on_panel("youtube", "ollie shorts", {})
        self.assertTrue(self.picks[0]["shorts"])
        self.assertTrue(out["short"])


class ClickByItsWordsTests(unittest.TestCase):

    def test_the_brain_carries_the_words(self) -> None:
        self.assertEqual(live._click_body({"like": "Continue"})["like"], "Continue")
        self.assertEqual(live._click_body({"value": "Continue"})["like"], "Continue")
        body = live._click_body({"value": "ref_4"})
        self.assertEqual(body["ref"], "ref_4")
        self.assertNotIn("like", body)

    def test_one_match_is_chosen_not_asked_about(self) -> None:
        els = [_el("ref_1", "Continue", 300, kind="button", area=9000),
               _el("ref_2", "Continue reading our privacy policy", 900,
                   kind="link", area=800, onscreen=False)]
        chose = server._clickable_like("continue", els)
        self.assertEqual(chose["ref"], "ref_1")
        self.assertEqual(chose["others"], 1)

    def test_the_exact_phrase_beats_a_fragment(self) -> None:
        els = [_el("ref_1", "18", 300, kind="button", area=90000),
               _el("ref_2", "I am 18 or older - Enter", 400, kind="button",
                   area=9000)]
        self.assertEqual(server._clickable_like("I am 18 or older", els)["ref"],
                         "ref_2")

    def test_a_button_counts_even_though_it_is_not_a_result(self) -> None:
        els = [_el("ref_1", "Continue with Google", 300, kind="button",
                   href="", area=9000)]
        self.assertEqual(server._clickable_like("continue with google", els)["ref"],
                         "ref_1")

    def test_nothing_matching_is_none(self) -> None:
        self.assertIsNone(server._clickable_like("subscribe", [
            _el("ref_1", "Continue", 300, kind="button")]))

    def test_the_click_route_takes_words(self) -> None:
        stage.show("panel", {"src": "https://example.com"})
        server._panel_text_put({"url": "https://example.com", "text": "x" * 20,
                                "elements": [_el("ref_1", "Continue", 300,
                                                 kind="button", href="")]})
        read, await_ = server._read_panel_now, server._await_act
        server._read_panel_now = lambda wait_s=4.0: dict(server._PANEL_TEXT)
        server._await_act = lambda i: {"id": i, "ok": True}
        try:
            out = server._panel_click({"like": "continue"})
            self.assertTrue(out["ok"], out)
            self.assertEqual(out["matched"], "Continue")
            self.assertEqual(out["ref"], "ref_1")
        finally:
            server._read_panel_now, server._await_act = read, await_
            stage.show("idle", {})


class TheBrainSeesThePanelTests(unittest.TestCase):

    def setUp(self) -> None:
        stage.show("panel", {"size": "full", "src": "https://youtube.com/results?search_query=x"})
        server._panel_text_put({
            "url": "https://youtube.com/results?search_query=how+to+ollie",
            "title": "how to ollie - YouTube", "text": "x" * 20,
            "elements": _OLLIE_PAGE})

    def tearDown(self) -> None:
        stage.show("idle", {})

    def test_the_summary_numbers_what_the_pick_counts(self) -> None:
        out = stage.summary()
        self.assertEqual(out["showing"], "panel")
        self.assertEqual(out["page_kind"], "results")
        self.assertEqual(out["choices"][0], "1. How To Ollie In Under 4 Minutes")
        self.assertEqual(out["choices"][1], "1. How to Ollie with Ricky Glaser".replace("1.", "2."))
        self.assertEqual(out["countable"], 2)
        self.assertEqual(len(out["shorts"]), 4)

    def test_the_route_the_brain_asks_is_the_same_thing(self) -> None:
        out = server.ROUTES["GET"]["/stage/summary"]({}, None)
        self.assertTrue(out["ok"])
        self.assertEqual(out["countable"], 2)

    def test_a_closed_panel_says_nothing(self) -> None:
        stage.show("idle", {})
        self.assertEqual(server._panel_summary(), {})
        self.assertNotIn("page", stage.summary())


class ClaimedTheScreenTests(unittest.TestCase):

    def test_the_night_it_happened(self) -> None:
        self.assertTrue(convo.claimed_screen(
            "Alright, I put some examples on the screen. Have a look.", []))

    def test_a_screen_tool_makes_it_true(self) -> None:
        self.assertFalse(convo.claimed_screen(
            "I put some examples on the screen.", [{"name": "display"}]))
        self.assertFalse(convo.claimed_screen(
            "Pulled up some corgi videos.", [{"name": "watch"}]))

    def test_an_ordinary_sentence_is_not_a_claim(self) -> None:
        self.assertFalse(convo.claimed_screen("It's 64 degrees and clear.", []))
        self.assertFalse(convo.claimed_screen("", []))

    def test_the_turn_is_flagged(self) -> None:
        t = convo.Turn("s")
        t.hear("google how to talk dirty and give me examples")
        t.say("Alright, I put some examples on the screen.")
        self.assertIn("claimed-screen", t.flags())
        t.tool("display", {}, {"ok": True}, 0.01)
        self.assertNotIn("claimed-screen", t.flags())


if __name__ == "__main__":
    unittest.main()
