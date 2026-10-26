"""Ultra scroll: one to ten TikTok or Reels feeds side by side on a TV.

Chris, 2026-10-02: "start off with either one TikTok or one Reels page and
then we can go all the way up to ten side by side". He picked both TVs, one
feed or all of them moved at once, and every feed's sound playing together.

The phone names a site and a number. The address is the TV's own, never the
phone's, and the living room keeps the same table (livingroom/server.mjs).
"""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import stage, tvos


class FakeHands:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.state: dict = {"open": False}

    def hands(self) -> tvos.Hands:
        def rec(name):
            def call(*args):
                self.calls.append((name, *args))
                if name == "ultra":
                    url, count, service = args
                    self.state = {"open": True, "src": url, "title": "",
                                  "ultra": {"service": service, "count": count}}
                if name == "home":
                    self.state = {"open": False}
                return {"ok": True}
            return call
        return tvos.Hands(
            show_page=rec("show_page"), home=rec("home"), launcher=rec("launcher"),
            panel=lambda: dict(self.state), keys=rec("keys"),
            type_text=rec("type_text"), click_at=rec("click_at"),
            pointer=rec("pointer"), scroll=rec("scroll"), media=rec("media"),
            nav=rec("nav"), fill=rec("fill"), volume=rec("volume"),
            ultra=rec("ultra"), ultra_key=rec("ultra_key"),
            ultra_do=lambda verb, feed: (self.calls.append(("ultra_do", verb, feed))
                                         or {"ok": True, "say": "Liked"}))


def remote(fake: FakeHands) -> tvos.Remote:
    return tvos.Remote(fake.hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))


class TheRemoteNamesASiteAndANumber(unittest.TestCase):
    def test_only_the_two_sites_and_one_to_ten_feeds(self) -> None:
        self.assertEqual(tvos.validate({"type": "ultra", "service": "tiktok"}),
                         {"type": "ultra", "service": "tiktok", "count": 1})
        self.assertEqual(tvos.validate({"type": "ultra", "service": "reels", "count": 10})["count"], 10)
        for bad in ({"service": "https://evil.example"}, {"service": "tiktok", "count": 11},
                    {"service": "tiktok", "count": 0}, {"service": "tiktok", "count": True},
                    {"service": "tiktok", "count": 2.5}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(dict(bad, type="ultra"))

    def test_one_feed_or_all_of_them(self) -> None:
        self.assertEqual(tvos.validate({"type": "ultra_next"}),
                         {"type": "ultra_next", "way": "next", "feed": "all"})
        self.assertEqual(tvos.validate({"type": "ultra_next", "way": "prev", "feed": 3}),
                         {"type": "ultra_next", "way": "prev", "feed": 3})
        for bad in ({"feed": 0}, {"feed": 11}, {"feed": "3"}, {"way": "sideways"}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(dict(bad, type="ultra_next"))

    def test_both_rooms_open_the_same_addresses(self) -> None:
        mjs = (Path(server.config.APP_DIR) / "livingroom" / "server.mjs").read_text()
        for service, (name, url) in tvos.ULTRA.items():
            self.assertRegex(mjs, rf"{service}:\{{name:'{re.escape(name)}',url:'{re.escape(url)}'\}}")
        self.assertIn("ultra", tvos.FEATURES)


class TheBedroomRunsIt(unittest.TestCase):
    def test_the_grid_goes_up_with_the_tvs_own_address(self) -> None:
        fake = FakeHands()
        out = remote(fake).run_all([{"type": "ultra", "service": "reels", "count": 4}])
        self.assertEqual(out["message"], "4 Reels feeds")
        self.assertEqual(fake.calls, [("ultra", "https://www.instagram.com/reels/", 4, "reels")])

    def test_next_moves_one_feed_or_every_feed(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "ultra", "service": "tiktok", "count": 3}])
        r.run_all([{"type": "ultra_next", "feed": 2}, {"type": "ultra_next", "way": "prev"}])
        self.assertEqual(fake.calls[1:], [("ultra_key", "next", 2), ("ultra_key", "prev", None)])

    def test_up_and_down_move_every_feed_and_the_wheel_skips_nothing(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "ultra", "service": "tiktok", "count": 2}])
        r.run_all([{"type": "key", "key": "down"}, {"type": "scroll", "dx": 0, "dy": 400}])
        self.assertEqual(fake.calls[1:], [("ultra_key", "next", None)])

    def test_like_comments_save_and_pause_reach_one_feed_or_all(self) -> None:
        # Chris, 2026-10-02: "open close comments add to saved etc".
        self.assertEqual(tvos.validate({"type": "ultra_do", "do": "comments", "feed": 4}),
                         {"type": "ultra_do", "do": "comments", "feed": 4})
        for bad in ({"do": "share"}, {"do": "like", "feed": 11}, {"do": "like", "feed": "2"}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(dict(bad, type="ultra_do"))
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "ultra", "service": "tiktok", "count": 3}])
        out = r.run_all([{"type": "ultra_do", "do": "like", "feed": 2}])
        r.run_all([{"type": "ultra_do", "do": "save"}])
        self.assertEqual(out["message"], "Liked")
        self.assertEqual(fake.calls[1:], [("ultra_do", "like", 2), ("ultra_do", "save", None)])

    def test_the_page_script_is_one_function_both_rooms_share(self) -> None:
        root = Path(server.config.APP_DIR)
        js = (root / "tvos" / "feed.js").read_text()
        for verb in tvos.ULTRA_DO:
            self.assertIn(f"verb === '{verb}'", js)
        self.assertIn("ultra_do:a=>({action:'ultraDo'", (root / "tvos" / "bridge.js").read_text())
        self.assertIn('case "ultraDo":', (root / "BurseStage" / "Sources" / "BurseStage"
                                          / "StageWindow.swift").read_text())
        self.assertIn("join(HERE,'..','tvos','feed.js')", (root / "livingroom" / "browser.mjs").read_text())
        self.assertIn("ULTRA_DO=['like','comments','save','pause']", (root / "livingroom" / "server.mjs").read_text())

    def test_next_with_no_grid_says_so(self) -> None:
        out = remote(FakeHands()).run_all([{"type": "ultra_next"}])
        self.assertFalse(out["ok"])
        self.assertIn("not on", out["error"])

    def test_status_says_how_many_feeds(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        self.assertIsNone(r.status()["ultra"])
        r.run_all([{"type": "ultra", "service": "tiktok", "count": 5}])
        self.assertEqual(r.status()["ultra"], {"service": "tiktok", "count": 5})
        self.assertEqual(r.status()["app"], "tiktok")


class TheStageCarriesTheGrid(unittest.TestCase):
    def test_only_a_clean_grid_rides_on_the_panel(self) -> None:
        self.assertEqual(server._ultra_grid({"service": "tiktok", "count": 3}),
                         {"service": "tiktok", "count": 3})
        for bad in (None, "tiktok", {"service": "evil", "count": 3},
                    {"service": "tiktok", "count": 99}, {"service": "tiktok", "count": "3"}):
            self.assertIsNone(server._ultra_grid(bad), bad)

    def test_the_bridge_draws_the_grid_and_passes_the_keys(self) -> None:
        js = (Path(server.config.APP_DIR) / "tvos" / "bridge.js").read_text()
        self.assertIn("action:'ultra'", js)
        self.assertIn("action:'ultraHide'", js)
        self.assertIn("ultra_key:a=>({action:'ultraKey'", js)
        swift = (Path(server.config.APP_DIR) / "BurseStage" / "Sources" / "BurseStage"
                 / "StageWindow.swift").read_text()
        for action in ('case "ultra":', 'case "ultraHide":', 'case "ultraKey":'):
            self.assertIn(action, swift)

    def test_a_key_reaches_the_grid_only_while_it_is_up(self) -> None:
        acts_before = len(stage.state().get("acts") or [])
        stage.show("idle", {})
        server._tvos_ultra_key("next", None)
        self.assertEqual(len(stage.state().get("acts") or []), acts_before)


class OnlyTheVideoAtOnceAndNoRepeats(unittest.TestCase):
    """Chris, 2026-10-25: "the whole entire thing is not cropped properly, i
    just want to see the video only", "when i add reels or toks it takes too
    long", "when i add multiple they all lag and start on the same one". The
    real sites are tools/ultra_qa.py; livingroom/test/ultra.test.mjs runs
    tvos/ultra.js on a page built like TikTok's."""

    root = Path(server.config.APP_DIR)

    def test_one_eye_in_every_feed_for_both_rooms(self) -> None:
        js = (self.root / "tvos" / "ultra.js").read_text()
        for word in ("verb === 'go'", "rect:", "id:", "open:"):
            self.assertIn(word, js)
        self.assertIn("/tvos/ultra.js", server.TVOS_ASSETS)
        bridge = (self.root / "tvos" / "bridge.js").read_text()
        self.assertIn("action:'ultra',src:p.src || '',count:ultra.count || 1,script:ULTRA", bridge)
        swift = (self.root / "BurseStage" / "Sources" / "BurseStage" / "StageWindow.swift").read_text()
        self.assertIn('script: (body["script"] as? String) ?? ""', swift)
        self.assertIn("join(HERE,'..','tvos','ultra.js')", (self.root / "livingroom" / "browser.mjs").read_text())

    def test_the_bedroom_shows_the_video_box_and_keeps_spares_silent(self) -> None:
        swift = (self.root / "BurseStage" / "Sources" / "BurseStage" / "UltraGrid.swift").read_text()
        self.assertIn("holder.clipsToBounds = true", swift)
        self.assertIn("holder.bounds = inside", swift)
        self.assertIn("setAllMediaPlaybackSuspended(true)", swift)
        self.assertIn("private static let spareMost = 3", swift)
        self.assertIn('key(feed.web, "next")', swift, "a repeat moves on")
        # The test switch never reaches the Mini by itself.
        self.assertIn('flag("BURSE_ALWAYS_VISIBLE") ?? false',
                      (self.root / "BurseStage" / "Sources" / "BurseStage" / "Config.swift").read_text())

    def test_back_closes_open_comments_and_otherwise_goes_home(self) -> None:
        # 2026-10-25 in the bedroom: Back over the grid said "no panel is open".
        fake = FakeHands()
        comments = {"open": True}

        def ultra_do(verb, feed):
            fake.calls.append(("ultra_do", verb, feed))
            return {"ok": True, "say": "Comments closed"} if comments["open"] else {"ok": False, "why": "nothing is open"}
        hands = fake.hands()
        hands.ultra_do = ultra_do
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
        r.run_all([{"type": "ultra", "service": "reels", "count": 2}])
        self.assertEqual(r.run_all([{"type": "key", "key": "back"}])["message"], "Comments closed")
        comments["open"] = False
        self.assertEqual(r.run_all([{"type": "key", "key": "back"}])["message"], "Home")
        self.assertEqual(fake.calls[1:], [("ultra_do", "back", None), ("ultra_do", "back", None), ("home",)])
        js = (self.root / "tvos" / "feed.js").read_text()
        self.assertIn("verb === 'back'", js)


class ThePhoneHasTheControls(unittest.TestCase):
    def test_ultra_is_offered_only_where_the_tv_has_it(self) -> None:
        # Since 2026-10-02 it starts from a chip on the Home face.
        page = (Path(server.config.APP_DIR) / "web" / "remote.html").read_text()
        self.assertIn('data-go="ultra" data-needs="ultra"', page)
        for site in tvos.ULTRA:
            self.assertIn(f'data-ultra-site="{site}"', page)
        js = (Path(server.config.APP_DIR) / "web" / "remote.js").read_text()
        self.assertIn("type: 'ultra_next', way, feed", js)

    def test_the_remote_turns_into_the_ultra_remote_while_it_is_on(self) -> None:
        # The phone draws the TV's own grid, and hides the buttons that do
        # nothing to a feed (Chris, 2026-10-02: "a dedicated remote").
        page = (Path(server.config.APP_DIR) / "web" / "remote.html").read_text()
        self.assertIn('id="ultra-map"', page)
        self.assertIn('data-face="ultra"', page)
        face = page[page.index('data-face="ultra"'):page.index('data-face="island"')]
        self.assertNotIn("data-pad-open", face)
        self.assertNotIn('id="pad-key"', page)
        js = (Path(server.config.APP_DIR) / "web" / "remote.js").read_text()
        self.assertIn("ULTRA_PAGE = [608, 1080]", js)
        swift = (Path(server.config.APP_DIR) / "BurseStage" / "Sources" / "BurseStage"
                 / "UltraGrid.swift").read_text()
        self.assertIn("NSSize(width: 608, height: 1080)", swift)
        mjs = (Path(server.config.APP_DIR) / "livingroom" / "browser.mjs").read_text()
        self.assertIn("ULTRA_PAGE={w:608,h:1080}", mjs)
        self.assertIn("type: 'ultra', service, count", js)


if __name__ == "__main__":
    unittest.main()
