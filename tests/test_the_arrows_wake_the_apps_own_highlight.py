"""HBO Max moves its own highlight with the arrow keys. The remote wakes it.

Seen on the bedroom TV on 2026-10-03. HBO Max's website has a white ring that
the arrow keys move from tile to tile, the way a TV app does. But it only
moves once something on the page is selected, and a fresh page has nothing
selected, so the phone's Arrows pad looked dead. One Tab puts the ring on the
page. After that the arrows are HBO Max's own.

The rule, the same in both rooms (homectl/tvos.py _wake_highlight,
livingroom/server.mjs wakeHighlight):

- the arrow goes in first, because the app often needs no help: after Back,
  HBO Max puts its ring back on the tile it was on;
- if nothing a person can press is selected after it, one Tab goes in;
- a page with nothing selected always gets its Tab, after a second look a
  moment later (the page may be between two tiles). One Tab for a page was
  the rule until 2026-10-04, kept by the page's address, and it left the
  arrows dead on the bedroom TV: a Tab went into HBO Max while it loaded
  and selected nothing, and HBO Max closed and opened again has the same
  address;
- only one Tab for a page that has a thing selected which is not a thing to
  press (a title page's <main>), or a second one would walk the ring along
  the page;
- a playing film gets none: the Tab would land on the player's own buttons;
- a Tab that lands on a "Skip to ..." link is followed by OK and one more
  Tab. On a fresh HBO Max page the first Tab stop is a small "Skip to Main
  Content" link, and the first row was three more presses of Down from it.
  OK on the link and a Tab land on the banner (the bedroom TV, 2026-10-03).

An app is marked with `arrows` in tvos/apps.json, and the phone opens such an
app on its Arrows pad.
"""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import tvos
import server
from tests.test_the_tv_os_remote import FakeHands, remote as plain_remote

HBO_HOME = "https://play.hbomax.com/"
HBO_TITLE = "https://play.hbomax.com/show/8c11d041"
DOWN = {"type": "key", "key": "down"}
ROOT = Path(server.config.APP_DIR)


class Screen(FakeHands):
    """A TV that can say what its page has selected, and whether a film is on."""

    def __init__(self, src=HBO_HOME, selected=None, film=False):
        super().__init__(src=src, title="HBO Max")
        self.selected: dict | None = {} if selected is None else selected
        self.film = film
        self.blind = False            # the TV does not answer the question

    def remote(self) -> tvos.Remote:
        r = plain_remote(self)

        def keys(names):
            self.calls.append(("keys", names))
            # What HBO Max does with a Tab: it selects the first thing.
            if names == "tab" and not self.blind:
                self.selected = {"tag": "button"}
            return {"ok": True}

        def media(*args):
            self.calls.append(("media", *args))
            return {"ok": True, "found": self.film}
        r.hands = dataclasses.replace(
            r.hands, keys=keys, media=media,
            selected=lambda: None if self.blind else dict(self.selected))
        return r

    def pressed(self) -> list[str]:
        return [c[1] for c in self.calls if c[0] == "keys"]


class OneTabWakesTheRingTests(unittest.TestCase):
    def test_an_arrow_that_selects_nothing_is_followed_by_one_tab(self) -> None:
        tv = Screen()
        tv.remote().run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab"])

    def test_the_arrow_goes_first_and_an_app_that_took_it_gets_no_tab(self) -> None:
        # After Back, HBO Max puts its ring on the tile it was on by itself.
        tv = Screen(selected={"tag": "a"})
        tv.remote().run_all([DOWN, {"type": "key", "key": "right"}])
        self.assertEqual(tv.pressed(), ["arrowdown", "arrowright"])
        self.assertNotIn("media", [c[0] for c in tv.calls], "no question about a film either")

    def test_a_title_page_has_its_main_selected_which_is_not_a_thing_to_press(self) -> None:
        tv = Screen(src=HBO_TITLE, selected={"tag": "main"})
        tv.remote().run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab"])

    def test_a_tab_that_selected_nothing_is_tried_again_on_the_next_arrow(self) -> None:
        # The bedroom TV, 2026-10-04: an arrow pressed while HBO Max was
        # still loading. The Tab selected nothing, and with one Tab for a
        # page the arrows were dead until OK.
        tv = Screen()
        r = tv.remote()
        r.run_all([DOWN])
        tv.selected = {}                       # the Tab found nothing to select
        r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown", "tab"])

    def test_the_same_app_opened_again_is_woken_again(self) -> None:
        # The same day: HBO Max, one arrow, Home, HBO Max again. The page has
        # the same address, and its arrows were dead.
        for fresh in ({}, {"tag": "main"}):    # what the page opened again has selected
            tv = Screen(selected={"tag": "main"})
            r = tv.remote()
            r.run_all([DOWN])
            tv.selected = {"tag": "div"}       # the one Tab for this page is spent
            r.run_all([DOWN])
            self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown"])
            tv.selected = fresh
            r.run_all([{"type": "open", "url": HBO_HOME}, DOWN])
            self.assertEqual(tv.pressed()[-2:], ["arrowdown", "tab"], fresh)

    def test_a_ring_that_is_lost_later_is_woken_again(self) -> None:
        tv = Screen()
        r = tv.remote()
        r.run_all([DOWN])
        tv.selected = {"tag": "a"}             # the ring is seen on a tile...
        r.run_all([DOWN])
        tv.selected = {}                       # ...and later it is gone
        r.run_all([DOWN])
        self.assertEqual(tv.pressed()[-2:], ["arrowdown", "tab"])

    def test_only_one_tab_while_a_thing_that_is_no_tile_is_selected(self) -> None:
        tv = Screen(src=HBO_TITLE, selected={"tag": "main"})
        r = tv.remote()
        r.run_all([DOWN])
        tv.selected = {"tag": "div"}           # the Tab landed on a thing that is no tile
        r.run_all([DOWN, DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown", "arrowdown"],
                         "a second Tab would walk the ring along the page")

    def test_a_page_between_two_tiles_gets_a_second_look_and_no_tab(self) -> None:
        # A Tab from nothing lands on the "Skip to" link and goes on to the
        # banner, so a page that only blinked would lose its place.
        tv = Screen(selected={"tag": "a"})
        r = tv.remote()
        looks = iter([{}, {"tag": "a"}])
        r.hands = dataclasses.replace(r.hands, selected=lambda: next(looks))
        with patch.object(tvos.time, "sleep") as nap:
            r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown"])
        nap.assert_called_once_with(tvos.SETTLE_S)

    def test_a_tv_that_stops_answering_at_the_second_look_gets_no_tab(self) -> None:
        tv = Screen()
        r = tv.remote()
        looks = iter([{}, None])
        r.hands = dataclasses.replace(r.hands, selected=lambda: next(looks))
        r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown"])

    def test_a_new_page_may_be_woken_again(self) -> None:
        tv = Screen()
        r = tv.remote()
        r.run_all([DOWN])
        tv.state["src"] = HBO_TITLE
        tv.selected = {"tag": "main"}
        r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown", "tab"])

    def test_a_click_may_take_the_ring_away_so_the_next_arrow_may_wake_it(self) -> None:
        tv = Screen()
        r = tv.remote()
        r.run_all([DOWN])
        tv.selected = {}
        r.run_all([{"type": "click", "button": "left"}, DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown", "tab"])

    def test_ok_may_take_the_ring_away_so_the_next_arrow_may_wake_it(self) -> None:
        # The bedroom TV, 2026-10-03: the first Tab lands on HBO Max's "Skip
        # to Main Content" link. OK on it selects the whole page, which is
        # not a thing to press, and the arrows were dead after it.
        tv = Screen()
        r = tv.remote()
        r.run_all([DOWN])
        tv.selected = {"tag": "main"}          # what OK on that link leaves
        r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "arrowdown"], "still one Tab for a page")
        tv.selected = {"tag": "main"}
        r.run_all([{"type": "key", "key": "enter"}, DOWN])
        self.assertEqual(tv.pressed()[-3:], ["enter", "arrowdown", "tab"])

    def test_a_playing_film_gets_no_tab(self) -> None:
        tv = Screen(film=True)
        tv.remote().run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown"],
                         "a Tab would land on the player's own buttons, and OK would press one")

    def test_a_tv_that_does_not_say_gets_no_tab(self) -> None:
        tv = Screen()
        tv.blind = True
        tv.remote().run_all([DOWN, DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "arrowdown"])

    def test_ok_and_the_other_keys_are_left_alone(self) -> None:
        tv = Screen()
        tv.remote().run_all([{"type": "key", "key": k} for k in ("enter", "escape", "tab", "space")])
        self.assertEqual(tv.pressed(), ["enter", "escape", "tab", "space"])


class FreshHome(Screen):
    """HBO Max's fresh Home page, as the bedroom TV showed it: the first Tab
    selects the "Skip to Main Content" link, OK on that link selects <main>,
    and a Tab from <main> selects the banner."""

    def remote(self) -> tvos.Remote:
        r = super().remote()

        def keys(names):
            self.calls.append(("keys", names))
            now = self.selected.get("tag")
            if names == "tab":
                self.selected = ({"tag": "a", "text": "Skip to Main Content"} if not now
                                 else {"tag": "a", "text": "The Pitt Watch Now"})
            elif names == "enter" and (self.selected.get("text") or "").startswith("Skip"):
                self.selected = {"tag": "main", "text": "Home"}
            return {"ok": True}
        r.hands = dataclasses.replace(r.hands, keys=keys)
        return r


class TheFirstArrowLandsOnThePageTests(unittest.TestCase):
    def test_a_tab_that_lands_on_the_skip_link_goes_through_it(self) -> None:
        tv = FreshHome()
        tv.remote().run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab", "enter", "tab"])
        self.assertEqual(tv.selected["text"], "The Pitt Watch Now", "the highlight is on the banner")

    def test_the_next_arrow_is_hbo_maxs_own(self) -> None:
        tv = FreshHome()
        r = tv.remote()
        r.run_all([DOWN])
        r.run_all([DOWN, {"type": "key", "key": "right"}])
        self.assertEqual(tv.pressed()[4:], ["arrowdown", "arrowright"])

    def test_a_tab_that_lands_on_a_real_thing_stops_there(self) -> None:
        # A title page: the Tab lands on the Watch button, and OK must not
        # be pressed for him.
        tv = Screen(src=HBO_TITLE, selected={"tag": "main"})
        tv.remote().run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab"])

    def test_only_a_link_that_says_skip_to(self) -> None:
        self.assertTrue(tvos.SKIP_LINK.match("Skip to Main Content"))
        self.assertTrue(tvos.SKIP_LINK.match(" skip to content"))
        for words in ("", "Skip Intro", "The Skipper", "Watch Now", "Skip"):
            self.assertIsNone(tvos.SKIP_LINK.match(words), words)

    def test_a_button_that_says_skip_to_is_left_alone(self) -> None:
        tv = Screen()
        r = tv.remote()

        def keys(names):
            tv.calls.append(("keys", names))
            if names == "tab":
                tv.selected = {"tag": "button", "text": "Skip to the end"}
            return {"ok": True}
        r.hands = dataclasses.replace(r.hands, keys=keys)
        r.run_all([DOWN])
        self.assertEqual(tv.pressed(), ["arrowdown", "tab"])


class OnlyAppsThatSayItTests(unittest.TestCase):
    def test_hbo_max_is_the_app_marked_today(self) -> None:
        marked = [a["id"] for a in tvos.APPS if a.get("arrows")]
        self.assertEqual(marked, ["hbo"])

    def test_netflix_and_a_game_get_the_raw_arrows_and_no_question(self) -> None:
        # Netflix ignores Tab-then-arrows, and 2048 needs the arrows as they are.
        for src in ("https://www.netflix.com/browse", "https://play2048.co/"):
            tv = Screen(src=src)
            tv.remote().run_all([DOWN])
            self.assertEqual([c[0] for c in tv.calls], ["keys"], src)
            self.assertEqual(tv.pressed(), ["arrowdown"], src)

    def test_a_room_that_cannot_read_the_page_does_not_claim_the_feature(self) -> None:
        self.assertNotIn("arrows", plain_remote(FakeHands()).status()["features"])
        self.assertIn("arrows", Screen().remote().status()["features"])


class TheBedroomReadsTheSelectionTests(unittest.TestCase):
    def test_the_question_is_a_selector_and_the_answer_is_a_tag(self) -> None:
        asked = []

        def act(payload, timeout=None):
            asked.append(payload)
            return {"ok": True, "dom": [{"tag": "a", "text": "Skip to Main Content", "box": {}}], "of": 1}
        with patch.object(server, "_act", act):
            self.assertEqual(server._tvos_selected(), {"tag": "a", "text": "Skip to Main Content"})
        self.assertEqual(asked, [{"do": "dom", "selector": ":focus"}])

    def test_nothing_selected_and_no_answer_are_different(self) -> None:
        with patch.object(server, "_act", lambda p, timeout=None: {"ok": True, "dom": [], "of": 0}):
            self.assertEqual(server._tvos_selected(), {})
        with patch.object(server, "_act", lambda p, timeout=None: {"ok": False, "answered": False}):
            self.assertIsNone(server._tvos_selected())


class TabStopsOnLinksInTheTvAppTests(unittest.TestCase):
    def test_the_bedroom_browser_does_not_follow_the_macs_keyboard_setting(self) -> None:
        # With the Mac's "Keyboard navigation" off, Tab stops only on text
        # boxes, and the waking Tab selected nothing (tools/remote_real.py on
        # a laptop, 2026-10-03). The Mini has it on, which is luck.
        swift = (ROOT / "BurseStage" / "Sources" / "BurseStage" / "BrowserPanel.swift").read_text()
        self.assertIn("cfg.preferences.tabFocusesLinks = true", swift)


class ThePhoneOpensItOnArrowsTests(unittest.TestCase):
    def test_the_page_is_told_which_apps_take_arrows(self) -> None:
        with patch.object(server, "_tvos", side_effect=RuntimeError("no stage")):
            apps = {a["id"]: a for a in json.loads(server._remote_boot())["apps"]}
        self.assertIs(apps["hbo"].get("arrows"), True)
        self.assertNotIn("arrows", apps["netflix"])
        self.assertNotIn("url", apps["hbo"], "still no address in the page")

    def test_such_an_app_starts_on_arrows_only_where_the_room_can_wake_it(self) -> None:
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertRegex(js, r"\(a\.arrows && features\(\)\.has\('arrows'\)\)\) \? 'arrows' : 'pointer'")


class TheLivingRoomHasTheSameRuleTests(unittest.TestCase):
    def test_the_same_words_in_both_servers(self) -> None:
        mjs = (ROOT / "livingroom" / "server.mjs").read_text()
        self.assertIn("async function wakeHighlight()", mjs)
        self.assertIn("const SKIP_LINK=/^\\s*skip to\\b/i;", mjs)
        tags = set(re.search(r"ITEM_TAGS=new Set\(\[([^\]]+)\]", mjs).group(1).replace("'", "").split(","))
        self.assertEqual(tags, set(tvos.ITEM_TAGS))
        self.assertIn("browser.selected?['arrows']:[]", mjs)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_living_rooms_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "--test-name-pattern", "wakes",
                               "test/server.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [1-9]", "the test ran, and was not only skipped")


if __name__ == "__main__":
    unittest.main()
