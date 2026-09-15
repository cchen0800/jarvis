"""The browser panel as something Chris uses, not something he watches.

Every test here is a bug that reached him. The panel could open YouTube and
then only stare at it: no pause, no skip, no way back out of a video. Worse,
clicking and typing worked and reported failure, so Burse retried actions he
had already done or invented a way around them.
"""
import time
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, stage


class ActIdTests(unittest.TestCase):
    """One counter, or the room waits on a number nobody will send.

    server.py had its own click counter and stage.act stamped its own over
    the top. They agreed only while every act was a click; the first scroll
    moved one and not the other, and from then on every click and keystroke
    answered "the screen did not answer within 6s" while working perfectly.
    """

    def test_the_id_the_appliance_is_told_is_the_id_the_room_waits_on(self) -> None:
        snap = stage.act({"do": "click", "ref": "ref_1", "expect": "Go"})
        self.assertEqual(server._act_id(snap), snap["act"]["id"])

    def test_a_scroll_between_two_clicks_does_not_desynchronise_them(self) -> None:
        first = server._act_id(stage.act({"do": "click", "ref": "ref_1"}))
        stage.act({"do": "scroll", "to": "down"})
        second = server._act_id(stage.act({"do": "click", "ref": "ref_2"}))
        self.assertGreater(second, first + 1, "the scroll must consume an id too")

    def test_a_payload_id_is_never_trusted(self) -> None:
        # Passing one in and hoping it survives is exactly what broke.
        snap = stage.act({"do": "click", "ref": "ref_1", "id": 999})
        self.assertNotEqual(snap["act"]["id"], 999)


class ActResultTests(unittest.TestCase):
    """What the screen says came back has to survive the trip."""

    def test_the_video_fields_are_carried_through(self) -> None:
        server._act_result({"id": 5, "ok": True, "paused": True,
                            "at": 90, "length": 3600, "muted": False})
        got = server._CLICK["result"]
        self.assertIs(got["paused"], True)
        self.assertEqual(got["at"], 90)
        self.assertEqual(got["length"], 3600)

    def test_a_nonsense_field_does_not_land(self) -> None:
        # It arrives over HTTP, so the shape is not to be trusted.
        server._act_result({"id": 6, "ok": True, "at": "soon"})
        self.assertNotIn("at", server._CLICK["result"])

    def test_a_click_result_still_looks_like_one(self) -> None:
        server._act_result({"id": 7, "ok": False, "why": "changed", "now": "Next"})
        got = server._CLICK["result"]
        self.assertEqual(got["why"], "changed")
        self.assertEqual(got["now"], "Next")


class ClockTests(unittest.TestCase):
    """Times are spoken out loud, so they are said the way a person says them."""

    def test_under_an_hour_has_no_hour(self) -> None:
        self.assertEqual(server._clock(90), "1:30")

    def test_over_an_hour_has_one(self) -> None:
        self.assertEqual(server._clock(3723), "1:02:03")

    def test_nothing_sensible_is_still_a_time(self) -> None:
        self.assertEqual(server._clock(None), "0:00")
        self.assertEqual(server._clock("soon"), "0:00")


class RefusalTests(unittest.TestCase):
    """A refusal names what would have worked."""

    def setUp(self) -> None:
        # The panel check comes first on purpose: "no browser panel is open"
        # is the more useful answer when there is nothing to control.
        stage.show("panel", {"size": "half", "at": "bottom-right",
                             "src": "https://example.com"})

    def test_nothing_to_control_is_said_before_anything_else(self) -> None:
        stage.show("idle", {})
        self.assertIn("no browser panel", server._panel_media({"verb": "play"})["why"])

    def test_an_unknown_verb_lists_the_real_ones(self) -> None:
        out = server._panel_media({"verb": "fast-forward-a-bit"})
        self.assertFalse(out["ok"])
        self.assertIn("pause", out["why"])

    def test_an_unknown_direction_lists_the_real_ones(self) -> None:
        out = server._panel_nav({"how": "sideways"})
        self.assertFalse(out["ok"])
        self.assertIn("back", out["why"])


class OneDispatchTableTests(unittest.TestCase):
    """Two classes route `browse`, and they used to carry a copy each.

    When only one learned a new action, the other fell through to the
    headless browser: the same sentence drove an invisible Chrome on one path
    and the panel on the other. This is the test that would have caught it.
    """

    def _browse_enum(self) -> list:
        for group in live.TOOLS:
            for spec in group.get("function_declarations", []):
                if spec.get("name") == "browse":
                    return spec["parameters"]["properties"]["action"]["enum"]
        self.fail("browse is not in the tool list any more")

    def test_every_stage_action_has_a_route(self) -> None:
        for action in self._browse_enum():
            if not action.startswith("stage_"):
                continue
            with self.subTest(action=action):
                self.assertIsNotNone(
                    live._stage_call({"action": action}),
                    f"{action} is offered to Burse but reaches no route")

    def test_the_headless_actions_are_left_alone(self) -> None:
        for action in ("open", "read", "click", "type", "scroll", "back"):
            self.assertIsNone(live._stage_call({"action": action}),
                              f"{action} is the headless browser, not the panel")

    def test_a_spoken_verb_is_understood(self) -> None:
        # The model says what a person says. "skip" is "forward".
        self.assertEqual(live._media_body({"verb": "skip"})["verb"], "forward")
        self.assertEqual(live._media_body({"verb": "stop"})["verb"], "pause")


class NoTelevisionHereTests(unittest.TestCase):
    """A machine with no television says so, fast, and names the panel.

    Asked out loud for "a lofi video on the stage", Burse reached for the
    kiosk browser that only exists on the Mini, waited out a two minute
    timeout and got a connection error. He said "damn it" in the room and
    tried again, while a browser panel sat on the screen in front of Chris,
    able to do exactly what was asked.
    """

    def test_it_refuses_instead_of_reaching_for_a_screen_that_is_not_there(self) -> None:
        from homectl import sites
        out = sites.youtube("anything")
        self.assertFalse(out["ok"])
        self.assertTrue(out["no_screen"])

    def test_the_refusal_is_terminal(self) -> None:
        from homectl import sites
        # A model with a retry in it will call again unless told to stop.
        self.assertIs(sites.youtube("anything")["retry"], False)

    def test_it_names_the_panel_and_how_to_play_it(self) -> None:
        from homectl import sites
        instead = sites.youtube("anything")["instead"]
        self.assertIn("show", instead)
        self.assertIn("stage_media", instead)

    def test_opening_a_page_answers_the_same_way(self) -> None:
        from homectl import sites
        self.assertTrue(sites.page("https://a.test")["no_screen"])

    def test_controlling_it_answers_the_same_way(self) -> None:
        from homectl import sites
        self.assertTrue(sites.control("play")["no_screen"])


class OnlyTheToolsThisMachineHasTests(unittest.TestCase):
    """A rule a model can read is a suggestion. A missing tool is not.

    Asked for a video on the stage, Burse called `watch` every single time,
    because that tool says YouTube is its job. Making the refusal instant and
    naming the panel did not change his mind. Removing the tool did.

    The other half of that, learned the expensive way on 2026-08-31: a tool
    that is missing when it SHOULD be there is just as bad and much quieter.
    `watch` was gated on a Chrome kiosk, which stopped existing when
    BurseStage took the television, so the one machine in the house with a TV
    stopped offering the video tool. The model did not refuse. It substituted:
    a Spotify podcast twice and a Google search once, and nothing appeared on
    the screen any of the three times.
    """

    def _names(self, tools) -> list:
        return [f["name"] for g in tools if "function_declarations" in g
                for f in g["function_declarations"]]

    def test_the_television_tool_is_absent_when_there_is_no_screen(self) -> None:
        from unittest import mock
        with mock.patch.object(live, "_has_a_screen", return_value=False):
            self.assertNotIn("watch", self._names(live.tools_here()))

    def test_a_stage_that_is_drawing_is_a_screen_enough_for_video(self) -> None:
        """The regression that cost an evening: no kiosk, but a TV right there.

        BurseStage acks every scene it draws, so a recent ack IS the screen.
        """
        from unittest import mock
        from homectl import kiosk, stage
        with mock.patch.object(kiosk, "present", return_value=False), \
                mock.patch.object(stage, "last_ack", return_value={"version": 12}):
            self.assertIn("watch", self._names(live.tools_here()))

    def test_a_drawing_stage_still_loses_the_headless_browser(self) -> None:
        """watch coming back must not bring the invisible Chrome with it."""
        from unittest import mock
        from homectl import kiosk, stage
        with mock.patch.object(kiosk, "present", return_value=False), \
                mock.patch.object(stage, "last_ack", return_value={"version": 12}):
            browse = next(f for g in live.tools_here()
                          if "function_declarations" in g
                          for f in g["function_declarations"]
                          if f["name"] == "browse")
            actions = browse["parameters"]["properties"]["action"]["enum"]
            for gone in ("open", "read", "click", "type", "scroll", "back"):
                self.assertNotIn(gone, actions)

    def test_the_panel_is_still_offered(self) -> None:
        self.assertIn("browse", self._names(live.tools_here()))

    def test_nothing_else_is_taken_away(self) -> None:
        from unittest import mock
        with mock.patch.object(live, "_has_a_screen", return_value=False):
            here, all_of_them = set(self._names(live.tools_here())), set(self._names(live.TOOLS))
            self.assertEqual(all_of_them - here, {"watch"})

    def test_the_search_lane_survives(self) -> None:
        # google_search is not a function declaration and must not be dropped
        # along with them.
        self.assertIn({"google_search": {}}, live.tools_here())

    def test_a_room_with_a_television_keeps_it(self) -> None:
        from unittest import mock
        from homectl import kiosk
        with mock.patch.object(kiosk, "present", return_value=True):
            self.assertIn("watch", self._names(live.tools_here()))


class NoSecondBrowserToFallBackOnTests(unittest.TestCase):
    """The invisible browser is the same Chrome the television uses.

    On a machine with neither, `open` and its siblings fail with a bare
    connection error, and they are what Burse falls back to the moment a
    panel action does not go his way. Asked for a video on the stage, he
    opened YouTube in a browser Chris cannot see and reported it as done.
    """

    def _browse(self, tools) -> dict:
        return next(f for g in tools if "function_declarations" in g
                    for f in g["function_declarations"] if f["name"] == "browse")

    def test_the_headless_actions_are_not_offered(self) -> None:
        actions = self._browse(live.tools_here())["parameters"]["properties"]["action"]["enum"]
        for gone in ("open", "read", "click", "type", "scroll", "back"):
            self.assertNotIn(gone, actions)

    def test_the_panel_actions_all_survive(self) -> None:
        actions = self._browse(live.tools_here())["parameters"]["properties"]["action"]["enum"]
        for kept in ("show", "move", "stage_read", "stage_click", "stage_type",
                     "stage_media", "stage_back"):
            self.assertIn(kept, actions)

    def test_the_description_stops_advertising_a_screen_that_is_missing(self) -> None:
        said = self._browse(live.tools_here())["description"].lower()
        self.assertNotIn("invisible", said)
        self.assertIn("untrusted", said, "the injection warning must survive")

    def test_the_original_list_is_not_edited_in_place(self) -> None:
        # tools_here runs per session. Trimming the shared list would make the
        # first session on a laptop permanently narrow every session after it.
        live.tools_here()
        actions = self._browse(live.TOOLS)["parameters"]["properties"]["action"]["enum"]
        self.assertIn("open", actions)


class EveryPanelRouteAnswersTheSameWayTests(unittest.TestCase):
    """One shape, or a caller cannot tell success from noise.

    Scrolling answered with the raw stage snapshot, which has no `ok` field
    at all, while click, type, media and nav all answer with one. Anything
    checking the obvious field read every successful scroll as a failure, and
    the whole screen state went into the model's context for nothing.
    """

    def setUp(self) -> None:
        stage.show("panel", {"size": "half", "at": "bottom-right",
                             "src": "https://example.com"})

    def test_scrolling_says_whether_it_worked(self) -> None:
        out = server._panel_scroll({"to": "down"})
        self.assertIs(out["ok"], True)
        self.assertEqual(out["scrolled"], "down")

    def test_scrolling_does_not_answer_with_the_whole_screen(self) -> None:
        self.assertNotIn("payload", server._panel_scroll({"to": "down"}))

    def test_no_panel_is_the_same_refusal_everywhere(self) -> None:
        stage.show("idle", {})
        for out in (server._panel_scroll({"to": "down"}),
                    server._panel_media({"verb": "play"}),
                    server._panel_nav({"how": "back"})):
            self.assertIs(out["ok"], False)
            self.assertIn("no browser panel", out["why"])


class GrowingTheePanelTests(unittest.TestCase):
    """Resizing is the feature, and the ceiling on it is gone.

    It was deliberate once. Opening a page could never take the whole screen,
    because twice the model was told to default to a corner and twice it
    opened full screen on "put the news up"; growing past half needed a
    `because` naming the words that earned it. That cost Chris a whole
    conversation: "That didn't go full screen. It's still on half. Try
    telling me again."

    2026-09-02, in his words: "make it really easy for him to go full screen
    and dynamically size." So the friction is gone. One guard survives, and
    it is the only one that was ever about anybody else: a locked television
    is Megan's, and Jarvis does not take all of somebody else's screen.
    """

    def test_opening_full_opens_full(self) -> None:
        out = server._stage_show({"kind": "panel", "size": "full",
                                  "url": "https://example.com"})
        self.assertEqual((out.get("payload") or {}).get("size"), "full")

    def test_growing_needs_no_reason(self) -> None:
        """The exact call that used to come back at half."""
        server._stage_show({"kind": "panel", "size": "card",
                            "url": "https://example.com"})
        out = server._stage_show({"kind": "move", "size": "full"})
        self.assertEqual((out.get("payload") or {}).get("size"), "full")

    def test_wide_is_wide(self) -> None:
        out = server._stage_show({"kind": "panel", "size": "wide",
                                  "url": "https://example.com"})
        self.assertEqual((out.get("payload") or {}).get("size"), "wide")

    def test_a_locked_television_is_not_his_to_fill(self) -> None:
        """Megan is watching. Half is as far as it goes, whoever asked and
        however they phrased it."""
        from unittest import mock
        from homectl import tvlock
        with mock.patch.object(tvlock, "locked", return_value=True):
            out = server._stage_show({"kind": "panel", "size": "full",
                                      "url": "https://example.com"})
            self.assertEqual((out.get("payload") or {}).get("size"), "half")
            out = server._stage_show({
                "kind": "move", "size": "full",
                "because": "Chris said make it full screen"})
            self.assertEqual((out.get("payload") or {}).get("size"), "half")

    def test_a_reason_is_still_carried_for_the_log(self) -> None:
        """It gates nothing now, and it must not be refused either."""
        server._stage_show({"kind": "panel", "size": "card",
                            "url": "https://example.com"})
        out = server._stage_show({"kind": "move", "size": "full",
                                  "because": "Chris said make it full screen"})
        self.assertEqual((out.get("payload") or {}).get("size"), "full")

    def test_moving_keeps_the_page_it_was_showing(self) -> None:
        server._stage_show({"kind": "panel", "size": "card",
                            "url": "https://example.com/keep-me"})
        out = server._stage_show({"kind": "move", "size": "half"})
        self.assertEqual((out.get("payload") or {}).get("src"),
                         "https://example.com/keep-me")


class AskingAgainForThePageYouAreOnTests(unittest.TestCase):
    """Two opposite bugs, one line apart.

    The stage page skips repainting when the payload has not changed, so a
    mark does not restart a running card deck. For the panel that was wrong:
    Chris clicks a search result, the page moves, the state still names the
    address he arrived from, and asking for that address again does nothing
    because the room believes it is already showing.

    Repainting the panel on every tick is worse, and was tried: the state
    then drags it back to the last URL Burse named, so a click undoes itself
    half a second later. `at` is what separates the two.
    """

    def _page(self) -> str:
        # The signature guard lives in the bridge module of the one stage
        # page (ui/ builds it into web/os.html).
        from pathlib import Path
        return (Path(server.__file__).parent / "ui" / "src"
                / "bridge.js").read_text()

    def test_the_panel_signature_carries_when_it_was_asked_for(self) -> None:
        self.assertIn('s.kind === "panel" ? "|" + s.at', self._page())

    def test_showing_a_screen_moves_that_clock(self) -> None:
        first = stage.show("panel", {"src": "https://example.com"})["at"]
        time.sleep(0.01)
        again = stage.show("panel", {"src": "https://example.com"})["at"]
        self.assertGreater(again, first, "a repeat request has to read as new")

    def test_an_act_riding_past_does_not(self) -> None:
        # Otherwise every scroll would reload the page it just scrolled.
        before = stage.show("panel", {"src": "https://example.com"})["at"]
        time.sleep(0.01)
        self.assertEqual(stage.act({"do": "scroll", "to": "down"})["at"], before)


class SayingHisNameDoesNotDestroyThePageTests(unittest.TestCase):
    """The wake word claims the screen. It must not claim it back off Chris.

    Burse put YouTube results up. Chris said the name to pick one of the
    videos, the wake fired, /tv/pop replaced the stage with Home, and the page
    was gone before he could say which. His words: "I chose it to pick a video
    out of a YouTube screen and the whole thing just exited."

    The rules already protected a tab open on the television and a screen
    watching another input. They did not protect the one thing Burse himself
    had just put there, which is the screen Chris is most certainly using.
    """

    def setUp(self) -> None:
        self.before = stage.state().get("kind")
        # Daytime, said out loud. Quiet hours refuse the screen before any of
        # these rules are reached, so without this the suite passed all
        # evening and failed at eleven at night for a reason that had nothing
        # to do with what it tests.
        self.day = patch.object(server.ambient, "is_quiet", return_value=False)
        self.day.start()

    def tearDown(self) -> None:
        self.day.stop()
        if self.before and self.before != stage.state().get("kind"):
            stage.show(self.before, {})

    def test_quiet_hours_still_keep_the_room_dark(self) -> None:
        # The rule that was quietly hiding the other two. It is deliberate,
        # so it gets its own test rather than a silent pass at night.
        stage.show("idle", {})
        with patch.object(server.ambient, "is_quiet", return_value=True):
            out = server._tv_pop()
        self.assertFalse(out["popped"])
        self.assertIn("quiet hours", out["why"])

    def test_a_page_on_the_stage_survives_the_wake_word(self) -> None:
        stage.show("panel", {"size": "half", "at": "center",
                             "src": "https://www.youtube.com/results?q=mango"})
        out = server._tv_pop()
        self.assertFalse(out["popped"])
        self.assertIn("page is open", out["why"])
        self.assertEqual(stage.state()["kind"], "panel")

    def test_the_page_itself_is_untouched(self) -> None:
        src = "https://www.youtube.com/results?q=mango"
        stage.show("panel", {"size": "half", "at": "center", "src": src})
        server._tv_pop()
        self.assertEqual(stage.state()["payload"]["src"], src)

    def test_home_still_claims_an_idle_screen(self) -> None:
        # The wake word bringing the screen back is the point of the thing.
        stage.show("idle", {})
        self.assertTrue(server._tv_pop()["popped"])
        self.assertEqual(stage.state()["kind"], "os")


class WhatIsOfferedFirstTests(unittest.TestCase):
    """"Choose the first video" chose YouTube's hamburger menu.

    The read came back in document order, and the first element on any page
    is its own furniture. Marking navigation was not enough on its own: the
    filter chips above the results survived it, and so did "Next" and
    "Search filters". Nor was size alone: the biggest links on that page were
    off-screen Shorts, some with no label at all.
    """

    def _js(self) -> str:
        from homectl import browse
        return browse.SNAPSHOT_JS

    def test_navigation_is_told_apart_from_content(self) -> None:
        js = self._js()
        for furniture in ("nav", "header", "aside", "footer",
                          "[role=navigation]", "[role=tab]"):
            self.assertIn(furniture, js)
        # Marked at the end, against the list that survived, so that
        # believing the page's own `main` can be undone when it swallows
        # everything.
        self.assertIn("e.where = chosen.has(e) ? 'content' : 'chrome'", js)

    def test_what_is_on_screen_comes_first(self) -> None:
        # "The first one" means the first one Chris can see.
        self.assertIn("(b.onscreen - a.onscreen)", self._js())

    def test_an_element_with_no_name_sinks(self) -> None:
        # It cannot be clicked safely: the click checks the label it was
        # approved against, and an empty one matches everything.
        self.assertIn("((b.label ? 1 : 0) - (a.label ? 1 : 0))", self._js())

    def test_the_room_keeps_both_fields(self) -> None:
        # Dropping `where` on the way through is what left Burse with a flat
        # list again after the walker had already worked it out.
        server._panel_text_put({
            "url": "https://a.test", "text": "x" * 200,
            "elements": [{"ref": "ref_1", "kind": "link", "label": "A menu",
                          "where": "chrome", "area": 40, "onscreen": True}]})
        got = server._PANEL_TEXT["elements"][0]
        self.assertEqual(got["where"], "chrome")
        self.assertEqual(got["area"], 40)

    def test_an_unmarked_element_is_treated_as_content(self) -> None:
        server._panel_text_put({
            "url": "https://a.test", "text": "x" * 200,
            "elements": [{"ref": "ref_1", "kind": "link", "label": "A"}]})
        self.assertEqual(server._PANEL_TEXT["elements"][0]["where"], "content")


class PuttingThePageAwayTests(unittest.TestCase):
    """A surface you can open and cannot shut is not finished.

    show opens the panel and move resizes it, and nothing took it away. Asked
    to close it, Burse called `page_close`, which does not exist, got back
    four words that told him nothing, and the page stayed on the screen.
    """

    def test_closing_a_page_puts_the_room_back_home(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://example.com"})
        out = server._panel_close({})
        self.assertTrue(out["closed"])
        self.assertNotEqual(stage.state()["kind"], "panel")

    def test_closing_nothing_is_not_an_error(self) -> None:
        stage.show("idle", {})
        self.assertTrue(server._panel_close({})["ok"])

    def test_close_is_offered_to_him(self) -> None:
        actions = next(
            f for g in live.tools_here() if "function_declarations" in g
            for f in g["function_declarations"]
            if f["name"] == "browse")["parameters"]["properties"]["action"]["enum"]
        self.assertIn("close", actions)

    def test_close_reaches_a_route(self) -> None:
        self.assertEqual(live._stage_call({"action": "close"})[1], "/stage/close")

    def test_an_invented_action_names_the_real_ones(self) -> None:
        out = live._no_such_action("page_close")
        self.assertIs(out["retry"], False)
        for verb in ("show", "close", "stage_media", "stage_read"):
            self.assertIn(verb, out["the_real_ones"])


class CountingTheWayChrisCountsTests(unittest.TestCase):
    """"Click the first one" landed on YouTube's side panel, twice.

    Two faults under one sentence. The walker marked all sixty controls on a
    search page as furniture, so the ranking had nothing to sort and the list
    came back in document order, which starts with the hamburger. And the
    ordinal itself was the model's arithmetic: read sixty entries, find the
    first real one, click its handle, every step of it a chance to miss.
    """

    def _els(self, *rows):
        out = []
        for i, row in enumerate(rows, 1):
            kind, label, where, area, top = row[:5]
            out.append({"ref": f"ref_{i}", "kind": kind, "label": label,
                        "where": where, "area": area, "top": top,
                        "left": row[5] if len(row) > 5 else 0,
                        "onscreen": True})
        return out

    def test_the_page_is_counted_top_to_bottom(self) -> None:
        els = self._els(("link", "third", "content", 5000, 900),
                        ("link", "first", "content", 5000, 100),
                        ("link", "second", "content", 5000, 500))
        got = [e["label"] for e in server._results(els)]
        self.assertEqual(got, ["first", "second", "third"])

    def test_one_card_is_one_thing_however_many_links_it_has(self) -> None:
        # YouTube gives a result a thumbnail link, a title link and a channel
        # link, all starting at the same height. Counting handles counts
        # nothing Chris can see.
        els = self._els(("link", "thumbnail", "content", 40000, 264),
                        ("link", "the title", "content", 2800, 264),
                        ("link", "the channel", "content", 400, 270),
                        ("link", "next result", "content", 40000, 600))
        got = server._results(els)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["label"], "thumbnail", "the biggest one wins")

    def test_a_row_of_three_is_three_things_not_one(self) -> None:
        # YouTube's home page is a grid. Collapsing on height alone turned a
        # shelf of three videos into one.
        els = self._els(("link", "left one", "content", 40000, 136, 0),
                        ("link", "middle one", "content", 40000, 136, 360),
                        ("link", "right one", "content", 40000, 136, 720))
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["left one", "middle one", "right one"])

    def test_the_sites_own_furniture_is_never_counted(self) -> None:
        els = self._els(("link", "Guide", "chrome", 576, 0),
                        ("link", "a result", "content", 40000, 300))
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["a result"])

    def test_a_control_is_not_a_result(self) -> None:
        els = self._els(("button", "Search filters", "content", 4047, 64),
                        ("link", "a result", "content", 40000, 300))
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["a result"])

    def test_something_with_no_name_is_not_offered(self) -> None:
        # The click is checked against the label it was approved against, so
        # an empty one confirms nothing.
        els = self._els(("link", "", "content", 90000, 10),
                        ("link", "a result", "content", 40000, 300))
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["a result"])

    def test_counting_starts_at_one(self) -> None:
        out = server._panel_pick({"nth": 0})
        self.assertFalse(out["ok"])
        self.assertIn("starts at one", out["why"])


class TheWalkerNeverHandsBackNothingTests(unittest.TestCase):
    """Sixty elements, every one of them furniture, is not a page with no
    content on it. It is a test that was wrong, and the caller cannot tell
    the two apart."""

    def _js(self) -> str:
        from homectl import browse
        return browse.SNAPSHOT_JS

    def test_the_main_region_may_demote_but_never_decide(self) -> None:
        js = self._js()
        self.assertIn("if (!body_els.length) body_els = seen.filter", js,
                      "believing `main` must be droppable")
        self.assertIn("if (!body_els.length) body_els = seen.slice()", js,
                      "and there must be a floor under that")

    def test_size_is_judged_in_bands(self) -> None:
        # Raw area made the order depend on which thumbnail was two pixels
        # wider, so "the first one" was not reliably the top one.
        self.assertIn("Math.log2", self._js())


class APersonIsNotAResultTests(unittest.TestCase):
    """"Play the first one" opened a YouTube channel page.

    The channel banner is the biggest thing at the top of a search for a
    creator's name, so counting top to bottom made it number one. Burse
    clicked it, landed on /@KOTARO_OTTER, and said "first one, coming right
    up" about a page with no video on it at all.
    """

    def _els(self, *rows):
        return [{"ref": f"ref_{i}", "kind": "link", "label": label,
                 "where": "content", "area": 40000, "top": top, "left": 0,
                 "href": href, "onscreen": True}
                for i, (label, href, top) in enumerate(rows, 1)]

    def test_a_channel_banner_is_skipped(self) -> None:
        els = self._els(("KOTSUMET 2.16M subscribers", "/@KOTARO_OTTER", 100),
                        ("Otters playing", "/watch?v=abc", 300))
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["Otters playing"])

    def test_so_are_the_other_ways_a_site_names_a_person(self) -> None:
        for href in ("/channel/UC123", "/user/bob", "/profile/anna",
                     "https://www.youtube.com/@Lofi"):
            els = self._els(("somebody", href, 100),
                            ("something", "/watch?v=abc", 300))
            self.assertEqual([e["label"] for e in server._results(els)],
                             ["something"], href)

    def test_an_ordinary_result_is_never_hidden(self) -> None:
        # Wrongly hiding a real result is worse than occasionally offering a
        # profile, so the pattern stays narrow.
        for href in ("/results?search_query=otters", "/watch?v=abc",
                     "/en/c/guide", "/u/12/docs", ""):
            els = self._els(("a result", href, 100))
            self.assertEqual(len(server._results(els)), 1, href)

    def test_the_walker_reports_where_a_link_goes(self) -> None:
        from homectl import browse
        self.assertIn("href: (el.getAttribute('href') || '')",
                      browse.SNAPSHOT_JS)


class SayWhereItWentTests(unittest.TestCase):
    """A click that reports its own label lets him narrate the intention.

    "First one, coming right up," said about /@KOTARO_OTTER, a page with no
    video on it at all. The room knows where the click landed; handing him
    that is the difference between a claim and an observation.

    `landed` rides on the click itself now, not on the pick, so every route
    that can move the page carries it. The behaviour lives in
    tests/test_a_smarter_browser.py; this holds the ordinal's own promise.
    """

    def test_a_pick_says_what_it_chose_and_out_of_how_many(self) -> None:
        stage.show("panel", {"size": "half", "src": "https://a.test"})
        reads = [{"url": "https://a.test", "title": "t", "end": True,
                  "elements": [{"ref": "ref_1", "kind": "link",
                                "label": "the only video", "where": "content",
                                "area": 40000, "top": 10, "left": 0,
                                "href": "/watch?v=x", "onscreen": True}]}]
        was_read, was_click = server._read_panel_now, server._panel_click
        server._read_panel_now = lambda wait_s=4.0: (reads[0] if reads else None)
        server._panel_click = lambda b: {"ok": True, "clicked": "the only video"}
        try:
            out = server._panel_pick({"nth": 1})
        finally:
            server._read_panel_now, server._panel_click = was_read, was_click
            stage.show("idle", {})
        self.assertEqual(out["nth"], 1)
        self.assertEqual(out["offered"], 1)
