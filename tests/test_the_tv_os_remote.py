"""The bedroom's TV OS: one phone remote and one home screen for both TVs.

Chris asked on 2026-09-30 for the TVs to work like a real TV OS: apps that
open full screen and play on the television, driven from the phone. The
living room and the bedroom share the screens in tvos/ and one protocol. These
tests hold the bedroom to that protocol, and to the room's rules: a guest
never reaches it, every action is checked before anything moves, and a
locked TV is never taken whole.
"""
from __future__ import annotations

import io
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import devmode, tvos
import server

AARON = "aaronmhung@gmail.com"
CHRIS = "chris@example.com"


class FakeHands:
    """Records what the remote asked the stage to do."""

    def __init__(self, open_=True, src="https://www.hulu.com/hub/home", title="Hulu | Home"):
        self.calls: list[tuple] = []
        self.state = {"open": open_, "src": src, "title": title}
        self.answer: dict = {"ok": True}
        self.answers: dict[str, dict] = {}      # one hand's own answer, by name

    def hands(self) -> tvos.Hands:
        def rec(name):
            def call(*args):
                self.calls.append((name, *args))
                if name == "show_page":
                    self.state = {"open": True, "src": args[0], "title": ""}
                if name == "home":
                    self.state = {"open": False}
                return dict(self.answers.get(name, self.answer))
            return call
        return tvos.Hands(
            show_page=rec("show_page"), home=rec("home"), launcher=rec("launcher"),
            panel=lambda: dict(self.state), keys=rec("keys"),
            type_text=rec("type_text"), click_at=rec("click_at"),
            pointer=rec("pointer"), scroll=rec("scroll"), media=rec("media"),
            nav=rec("nav"), fill=rec("fill"), volume=rec("volume"))


def remote(fake: FakeHands) -> tvos.Remote:
    folder = tempfile.mkdtemp()
    return tvos.Remote(fake.hands(), tvos.Recent(Path(folder) / "recent.json"))


class OneAppListTests(unittest.TestCase):
    def test_both_rooms_read_the_same_file(self) -> None:
        mjs = (Path(server.config.APP_DIR) / "livingroom" / "catalog.mjs").read_text()
        self.assertIn("../tvos/apps.json", mjs)
        ids = [a["id"] for a in tvos.APPS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("hulu", ids)
        for app in tvos.APPS:
            self.assertTrue(app["url"].startswith("https://"), app)
            self.assertIn(app["group"], {g["id"] for g in tvos.GROUPS})

    def test_a_page_is_named_by_its_site(self) -> None:
        self.assertEqual(tvos.app_for("https://www.hulu.com/watch/abc"), "hulu")
        self.assertEqual(tvos.app_for("https://play.hbomax.com/x"), "hbo")
        self.assertIsNone(tvos.app_for("https://evil.example/"))
        self.assertIsNone(tvos.app_for(""))


class CheckedBeforeAnythingMovesTests(unittest.TestCase):
    def test_bad_actions_are_refused(self) -> None:
        for bad in ({"type": "launch", "service": "https://evil.example"},
                    {"type": "key", "key": "constructor"},
                    {"type": "move", "dx": float("inf"), "dy": 0},
                    {"type": "move", "dx": True, "dy": 0},
                    {"type": "move", "dx": 5000, "dy": 0},
                    {"type": "launch", "service": "peacock", "query": "a"},   # no search page
                    {"type": "launch", "service": "netflix", "query": " "},
                    {"type": "tv", "what": "input", "input": "hdmi2"},
                    {"type": "tv", "what": "reboot"},
                    {"type": "sleep", "minutes": 7}, {"type": "sleep", "minutes": "30"},
                    {"type": "click", "button": "right"},
                    {"type": "text", "text": "x" * 2001},
                    {"type": "shell"}, "home", None):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(bad)

    def test_one_bad_action_stops_the_whole_batch(self) -> None:
        fake = FakeHands()
        with self.assertRaises(ValueError):
            remote(fake).run_all([{"type": "key", "key": "up"},
                                  {"type": "key", "key": "evil"}])
        self.assertEqual(fake.calls, [])
        with self.assertRaises(ValueError):
            remote(fake).run_all([{"type": "home"}] * 33)

    def test_typed_words_match_the_living_room(self) -> None:
        self.assertEqual(tvos.command("Open HBO Max"), {"type": "launch", "service": "hbo"})
        self.assertEqual(tvos.command("open disney plus"), {"type": "launch", "service": "disney"})
        self.assertEqual(tvos.command("Open YouTube TV"), {"type": "launch", "service": "youtubetv"})
        self.assertEqual(tvos.command("Find jazz & bossa nova on YouTube"),
                         {"type": "launch", "service": "youtube", "query": "jazz & bossa nova"})
        self.assertEqual(tvos.command("Go home"), {"type": "home"})
        self.assertEqual(tvos.command("pause"), {"type": "key", "key": "play_pause"})
        self.assertEqual(tvos.command("screensaver"), {"type": "ambient"})
        for bad in ("cancel my Netflix subscription", "open https://evil.example", ""):
            with self.assertRaises(ValueError):
                tvos.command(bad)


class WhatEachPressDoesTests(unittest.TestCase):
    def test_launch_fills_the_screen_and_is_remembered(self) -> None:
        fake = FakeHands(open_=False)
        r = remote(fake)
        out = r.run_all([{"type": "launch", "service": "hulu"}])
        self.assertEqual(fake.calls, [("show_page", "https://www.hulu.com/")])
        self.assertEqual(out["message"], "Opened Hulu")
        r.run_all([{"type": "launch", "service": "youtube", "query": "jazz & piano"}])
        self.assertEqual(fake.calls[-1],
                         ("show_page", "https://www.youtube.com/results?search_query=jazz%20%26%20piano"))
        self.assertEqual(r.status()["recent"], ["youtube", "hulu"])

    def test_home_closes_the_app_and_the_screensaver_starts_on_the_launcher(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "home"}])
        self.assertEqual(fake.calls[-1], ("home",))
        self.assertEqual((r.status()["title"], r.status()["app"]), ("Home", None))
        r.run_all([{"type": "ambient"}])
        self.assertEqual(fake.calls[-2:], [("home",), ("launcher", {"do": "tvos_standby"})])

    def test_with_no_app_open_the_launcher_takes_the_presses(self) -> None:
        fake = FakeHands(open_=False)
        r = remote(fake)
        r.run_all([{"type": "key", "key": "down"}, {"type": "key", "key": "enter"},
                   {"type": "move", "dx": 140, "dy": 0}, {"type": "click"}])
        self.assertEqual(fake.calls, [
            ("launcher", {"do": "tvos_key", "key": "down"}),
            ("launcher", {"do": "tvos_key", "key": "enter"}),
            ("pointer", 0.6, 0.5),
            ("launcher", {"do": "tvos_click", "x": 0.6, "y": 0.5})])
        self.assertFalse(r.run_all([{"type": "text", "text": "jazz"}])["ok"])
        self.assertEqual(r.run_all([{"type": "key", "key": "play_pause"}])["message"], "Open an app first.")

    def test_keys_reach_the_page_by_the_panels_own_names(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "key", "key": k} for k in ("up", "left", "enter", "escape")])
        self.assertEqual([c[1] for c in fake.calls],
                         ["arrowup", "arrowleft", "enter", "escape"])
        r.run_all([{"type": "key", "key": "play_pause"}, {"type": "key", "key": "back"},
                   {"type": "key", "key": "fullscreen"}, {"type": "key", "key": "volume_up"},
                   {"type": "key", "key": "mute"}, {"type": "text", "text": "café 🎬"}])
        # Full screen is the video's own (tests/test_the_pointer_comes_first.py):
        # a look at the video, then the press. It used to be ("fill",), which
        # only stretched a frame that already covered the TV.
        self.assertEqual(fake.calls[4:], [("media", "toggle"), ("nav", "back"),
                                          ("media", "status", tvos.SEEK_S, None),
                                          ("media", "fullscreen", tvos.SEEK_S, None),
                                          ("volume", "up"), ("volume", "mute"),
                                          ("type_text", "café 🎬")])

    def test_the_pointer_stays_on_the_screen_and_clicks_where_it_is(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "move", "dx": -2000, "dy": -2000}])
        self.assertEqual(fake.calls[-1], ("pointer", 0.0, 0.0))
        r.run_all([{"type": "move", "dx": 140, "dy": 0}, {"type": "click"}])
        self.assertEqual(fake.calls[-1], ("click_at", 0.1, 0.0))
        r.run_all([{"type": "scroll", "dx": 0, "dy": 300}])
        self.assertEqual(fake.calls[-1], ("scroll", "down", 0.5))

    def test_back_with_nowhere_to_go_is_escape(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": True, "moved": False}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("keys", "escape")])
        fake.calls.clear()
        fake.answer = {"ok": True, "moved": True}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back")])

    def test_back_on_the_page_an_app_opened_on_goes_to_the_apps_front_page(self) -> None:
        # Chris, 2026-10-04: "the screen is just stuck at white". An app opens
        # on the video it was left on, and the only page behind that one is
        # the empty page the TV app holds while closed.
        fake = FakeHands(src="https://www.youtube.com/watch?v=abc")
        fake.answers["nav"] = {"ok": False, "why": "there is nothing behind this page", "first": True}
        out = remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("show_page", "https://www.youtube.com/")])
        self.assertEqual(out, {"ok": True, "message": "Back to YouTube"})

    def test_back_on_an_apps_front_page_goes_to_the_tv_home(self) -> None:
        # One rule for both TVs (2026-10-26): the page behind, the app's
        # front page, then the TV's home. It used to press Escape here.
        fake = FakeHands(src="https://www.youtube.com/")
        fake.answers["nav"] = {"ok": False, "why": "there is nothing behind this page", "first": True}
        out = remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("home",)])
        self.assertEqual(out["message"], "Home")

    def test_the_status_says_where_back_goes(self) -> None:
        # Chris, 2026-10-26: "back button is confusing and is hard to expect
        # what it will go back to". The phone's key says the place.
        def goes(src, back=None, **more):
            fake = FakeHands(src=src)
            if back is not None:
                fake.state["back"] = back
            fake.state.update(more)
            return remote(fake).status().get("back")
        recommended = {"title": "Recommended - YouTube", "url": "https://www.youtube.com/feed/recommended"}
        self.assertEqual(goes("https://www.youtube.com/watch?v=abc", recommended), {"to": "Recommended"})
        # A page named only for its app, or "Home", is named by the app,
        # so "Back to Home" never sounds like the TV's home.
        self.assertEqual(goes("https://www.netflix.com/title/1", {"title": "Home - Netflix", "url": "https://www.netflix.com/browse"}), {"to": "Netflix"})
        self.assertEqual(goes("https://www.youtube.com/watch?v=abc", {"title": "YouTube", "url": "https://www.youtube.com/"}), {"to": "YouTube"})
        # Nothing behind: the app's front page, then the TV's home.
        self.assertEqual(goes("https://www.youtube.com/watch?v=abc", {}), {"to": "YouTube"})
        self.assertEqual(goes("https://www.youtube.com/", {}), {"to": "TV home"})
        self.assertEqual(goes("https://play.hbomax.com/show/abc", {}), {"to": "HBO Max"})
        # A TV app that does not report the page behind says nothing, and
        # neither does a page that is no app's: the key says a plain "Back".
        self.assertIsNone(goes("https://www.youtube.com/watch?v=abc"))
        self.assertIsNone(goes("https://example.com/a", {}))
        # Ultra scroll and a game have Backs of their own.
        self.assertIsNone(goes("https://www.tiktok.com/foryou", {}, ultra={"service": "tiktok", "count": 2}))

    def test_the_page_behind_is_only_trusted_from_a_read_of_this_page(self) -> None:
        state = {"kind": "panel", "payload": {"src": "https://www.youtube.com/watch?v=abc"}, "at": 0}
        behind = {"title": "Recommended - YouTube", "url": "https://www.youtube.com/feed/recommended"}
        with patch.object(server.stage, "state", return_value=state), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.youtube.com/watch?v=abc", "title": "A", "at": 1.0, "back": behind}), \
                patch.dict(server._LAST_VIDEO, {"t": 0.0, "row": None}):
            self.assertEqual(server._tvos_panel()["back"], behind)
        # Autoplay moved on after the read: the page behind is not known.
        with patch.object(server.stage, "state", return_value=state), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.youtube.com/watch?v=abc", "title": "A", "at": 1.0, "back": behind}), \
                patch.dict(server._LAST_VIDEO, {"t": 2.0, "row": {"url": "https://www.youtube.com/watch?v=xyz", "title": "B"}}):
            self.assertNotIn("back", server._tvos_panel())
        # A TV app from before 2026-10-26 reports none.
        with patch.object(server.stage, "state", return_value=state), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.youtube.com/watch?v=abc", "title": "A", "at": 1.0, "back": None}), \
                patch.dict(server._LAST_VIDEO, {"t": 0.0, "row": None}):
            self.assertNotIn("back", server._tvos_panel())

    def test_the_tv_app_report_keeps_only_a_web_page_behind(self) -> None:
        self.assertEqual(server._back_item({"title": "Recommended", "url": "https://www.youtube.com/feed"}),
                         {"title": "Recommended", "url": "https://www.youtube.com/feed"})
        self.assertEqual(server._back_item({}), {})
        self.assertEqual(server._back_item({"title": "x", "url": "about:blank"}), {})
        self.assertEqual(server._back_item("nope"), {})

    def test_back_on_a_search_goes_to_the_app_and_not_to_its_namesake(self) -> None:
        # tv.youtube.com ends in youtube.com, and is another app.
        fake = FakeHands(src="https://tv.youtube.com/browse/abc")
        fake.answers["nav"] = {"ok": False, "why": "there is nothing behind this page", "first": True}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://tv.youtube.com/"))
        # HBO Max opens at one address and lives at another.
        fake = FakeHands(src="https://play.hbomax.com/show/abc")
        fake.answers["nav"] = {"ok": False, "why": "there is nothing behind this page", "first": True}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.hbomax.com/"))

    def test_a_tv_app_from_before_the_fix_is_brought_back_from_its_empty_page(self) -> None:
        # It goes back to the empty page and says it moved there.
        fake = FakeHands(src="https://www.youtube.com/watch?v=abc")
        fake.answers["nav"] = {"ok": True, "moved": True, "url": "about:blank"}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("show_page", "https://www.youtube.com/")])
        fake = FakeHands(src="https://www.youtube.com/")
        fake.answers["nav"] = {"ok": True, "moved": True, "url": "about:blank"}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("show_page", "https://www.youtube.com/")])

    def test_a_page_that_is_not_an_app_gets_escape_and_no_address(self) -> None:
        fake = FakeHands(src="https://example.com/a/b")
        fake.answers["nav"] = {"ok": False, "why": "there is nothing behind this page", "first": True}
        remote(fake).run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("nav", "back"), ("keys", "escape")])

    def test_a_slow_finger_scrolls_a_little_and_a_fast_one_a_screen_at_most(self) -> None:
        # The TV app adds the parts up and glides, so there is no least
        # amount. It used to jump a tenth of the screen for one pixel.
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "scroll", "dx": 0, "dy": 6}])
        self.assertEqual(fake.calls[-1], ("scroll", "down", 0.01))
        r.run_all([{"type": "scroll", "dx": 0, "dy": -2000}])
        self.assertEqual(fake.calls[-1], ("scroll", "up", 1.0))
        fake.calls.clear()
        r.run_all([{"type": "scroll", "dx": 0, "dy": 0.4}])
        self.assertEqual(fake.calls, [])

    def test_the_stages_refusal_reaches_the_phone_in_its_own_words(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": False, "why": "no browser panel is open"}
        out = remote(fake).run_all([{"type": "key", "key": "play_pause"}])
        self.assertEqual(out, {"ok": False, "error": "no browser panel is open"})

    def test_a_held_tv_is_said_not_hidden(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": True, "tv_held": True, "tv": "the TV is locked"}
        out = remote(fake).run_all([{"type": "launch", "service": "netflix"}])
        self.assertTrue(out["tv_held"])
        self.assertIn("the TV is locked", out["message"])

    def test_status_names_the_app_and_what_the_room_can_do(self) -> None:
        st = remote(FakeHands()).status()
        self.assertEqual((st["app"], st["title"], st["room"]), ("hulu", "Hulu | Home", "Bedroom"))
        self.assertIn("volume", st["features"])
        self.assertNotIn("pairing", st["features"])      # the phone is signed in already


class TheRoomsRulesTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._who = patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON}))
        self._who.start()

    def tearDown(self) -> None:
        self._who.stop()

    def test_the_roommate_never_reaches_the_bedroom_remote(self) -> None:
        for path in ("/tvos/api/actions", "/tvos/api/command", "/tvos/api/status"):
            self.assertFalse(server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=AARON), path)
            self.assertTrue(server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=CHRIS), path)

    def test_an_app_he_opens_fills_the_screen_even_with_hands_off(self) -> None:
        # A press on the remote is a person: the app takes the whole screen.
        for locked in (True, False):
            with patch.object(server.tvlock, "locked", return_value=locked):
                self.assertEqual(server._tvos_fill_body(), {"x": 0, "y": 0, "w": 1, "h": 1})

    def test_jarvis_by_himself_still_stops_at_half_with_hands_off(self) -> None:
        with patch.object(server.tvlock, "locked", return_value=True):
            self.assertEqual(server._panel_ceiling("full", {}), "half")
            self.assertEqual(server._panel_ceiling("wide", {}), "half")
            self.assertEqual(server._panel_place(dict(server._tvos_fill_body()))["w"], 1)
        with patch.object(server.tvlock, "locked", return_value=False):
            self.assertEqual(server._panel_ceiling("full", {}), "full")

    def test_the_panel_title_is_only_trusted_on_the_same_site(self) -> None:
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {"src": "https://www.disneyplus.com/"}}), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.hulu.com/", "title": "Hulu"}):
            self.assertEqual(server._tvos_panel()["title"], "")
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {"src": "https://www.disneyplus.com/"}}), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.disneyplus.com/browse", "title": "Disney+"}), \
                patch.dict(server._LAST_VIDEO, {"t": 0.0, "row": None}):
            got = server._tvos_panel()
            self.assertEqual((got["url"], got["title"]), ("https://www.disneyplus.com/browse", "Disney+"))

    def test_the_weather_card_reads_the_rooms_forecast(self) -> None:
        # The wind rides along since 2026-10-05: a living theme spins its windmill with it.
        # The days ride along since 2026-10-12: the screensaver's forecast panel draws them.
        # A week of them and the next twelve hours since 2026-10-31: the Clay clock's forecast.
        day = {"date": "2026-10-12", "high": 81, "low": 64, "sky": "clear", "rain": 0}
        hour = {"at": "2026-10-12T16:00", "temp": 66, "sky": "clear", "rain": 0}
        with patch.object(server.weather, "forecast", return_value={"now": {"temp": 66, "sky": "clear", "wind": 7},
                                                                    "days": [day, {**day, "date": "2026-10-13", "extra": 1}],
                                                                    "hours": [{**hour, "extra": 1}] * 14}) as read:
            self.assertEqual(server._tvos_weather(), {"ok": True, "temp": 66, "sky": "clear", "wind": 7, "high": 81, "low": 64,
                                                      "days": [day, {**day, "date": "2026-10-13"}], "hours": [hour] * 12})
            self.assertEqual(read.call_args.args, (7,))
        with patch.object(server.weather, "forecast", return_value={"ok": False, "why": "offline", "days": []}):
            self.assertFalse(server._tvos_weather()["ok"])

    def test_an_app_holds_the_screen_and_home_turns_the_tv_on_ask(self) -> None:
        with patch.object(server, "_stage_show", return_value={"ok": True}) as show, \
                patch.object(server.stage, "hold") as hold:
            server._tvos_show("https://www.hulu.com/")
            self.assertTrue(show.call_args.args[0]["asked"])
            self.assertEqual(hold.call_count, 1)
        # Home paints "idle" and asks for the TV as a person (since
        # 2026-10-25 it skips the card deck the launcher never draws).
        with patch.object(server, "_ensure_stage_soon", return_value={"took_tv": False, "why": "locked"}) as wake:
            self.assertEqual(server._tvos_home(), {"ok": True, "tv_held": True, "tv": "locked"})
            self.assertEqual(wake.call_args.kwargs, {"asked": True})
        server.stage.show("idle")


class ThePointerIsStateTests(unittest.TestCase):
    """The remote's pointer used to be an act with a 100 ms timer in front of
    it and a drawing script behind it. It is state now: where the pointer is,
    and only the newest position counts."""

    def test_the_pointer_rides_in_the_state_and_only_the_newest_counts(self) -> None:
        from homectl import stage
        before = stage.state()["version"]
        stage.point(0.25, 0.5)
        stage.point(0.3, 0.5)
        st = stage.state()
        self.assertGreater(st["version"], before)
        self.assertEqual((st["pointer"]["x"], st["pointer"]["y"]), (0.3, 0.5))
        self.assertEqual(st["pointer"]["n"], stage.point(0.3, 0.5)["pointer"]["n"] - 1)
        self.assertNotIn("pointer", stage._KEEP)      # never restored after a restart
        stage.point(2, -1)
        p = stage.state()["pointer"]
        self.assertEqual((p["x"], p["y"]), (1.0, 0.0))

    def test_a_move_is_state_and_a_press_goes_straight_in(self) -> None:
        with patch.object(server.stage, "point") as point:
            server._tvos_pointer(0.1, 0.2)
            point.assert_called_once_with(0.1, 0.2)
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {}}), \
                patch.object(server, "_act", return_value={"ok": True, "clicked": ""}) as act:
            self.assertTrue(server._tvos_click_at(0.4, 0.6)["ok"])
            self.assertEqual(act.call_args.args[0], {"do": "click_at", "x": 0.4, "y": 0.6, "direct": True})
        with patch.object(server.stage, "state", return_value={"kind": "idle", "payload": {}}):
            self.assertFalse(server._tvos_click_at(0.4, 0.6)["ok"])
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {}}), \
                patch.object(server, "_act", return_value={"ok": False, "answered": False}):
            self.assertIn("did not answer", server._tvos_click_at(0.4, 0.6)["why"])


class TheBedroomLightsTests(unittest.TestCase):
    """The living room had its lights on the TV and the phone from the first
    day. The bedroom's were only in the Jarvis app. Same pages, same shape,
    and every call is clamped to the bedroom."""

    NAMES = {"Bedroom bulb", "Chris Light Bars", "RGBIC TV Backlight"}

    def test_the_room_says_it_has_lights_and_looks(self) -> None:
        st = remote(FakeHands()).status()
        self.assertIn("lights", st["features"])
        self.assertIn("looks", st["features"])

    def test_a_light_change_is_checked_first(self) -> None:
        ok = tvos.validate_light({"name": "Bedroom bulb", "on": True, "brightness": 40}, self.NAMES)
        self.assertEqual(ok, {"name": "Bedroom bulb", "on": True, "brightness": 40})
        self.assertEqual(tvos.validate_light({"on": False}, self.NAMES), {"name": "all", "on": False})
        for bad in ({"name": "Living room lamp", "on": True}, {"name": "Bedroom bulb"},
                    {"name": "Bedroom bulb", "on": 1}, {"name": "Bedroom bulb", "brightness": 0},
                    {"name": "Bedroom bulb", "brightness": "50"}, {"name": "Bedroom bulb", "color": "red"},
                    {"name": "Bedroom bulb", "color_temp": 100}, {"name": "Bedroom bulb", "on": True, "room": "living room"},
                    "all", None):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate_light(bad, self.NAMES)
        with self.assertRaises(ValueError):
            tvos.validate_look({"name": "../etc"})
        self.assertEqual(tvos.validate_look({"name": "movie"}), "movie")

    def test_lights_are_named_the_way_he_says_them(self) -> None:
        row = tvos.light_row({"name": "RGBIC TV Backlight", "room": "bedroom", "on": True,
                              "brightness": 70, "color": "ffa757", "supports": ["color"],
                              "reachable": True, "id": "x", "transport": "lan"})
        self.assertEqual(row["label"], "TV backlight")
        self.assertNotIn("id", row)
        self.assertNotIn("label", tvos.light_row({"name": "Living room lamp", "on": False}))
        self.assertEqual(tvos.light_message({"name": "Bedroom bulb", "brightness": 60}), "Lamp 60%")
        self.assertEqual(tvos.light_message({"name": "all", "on": False}), "All off")
        self.assertEqual(tvos.light_message({"name": "Chris Light Bars", "on": True, "color": "00dcff"}), "Light bars colour set")

    def test_every_call_is_clamped_to_the_bedroom(self) -> None:
        bulbs = [{"name": n} for n in self.NAMES]
        with patch.object(server.lights, "inventory", return_value=bulbs), \
                patch.object(server.lights, "set_light", return_value={"ok": True}) as set_light:
            out = server._tvos_light_set({"name": "Bedroom bulb", "on": True, "brightness": 55})
            self.assertEqual(out, {"ok": True, "message": "Lamp 55%"})
            self.assertEqual(set_light.call_args.args, ("Bedroom bulb",))
            self.assertEqual(set_light.call_args.kwargs, {"room": "bedroom", "strict": True, "on": True, "brightness": 55})
            set_light.return_value = {"ok": False}
            self.assertFalse(server._tvos_light_set({"name": "all", "on": False})["ok"])
            with self.assertRaises(ValueError):
                server._tvos_light_set({"name": "Living room lamp", "on": True})
        with patch.object(server.scenes, "apply_scene", return_value={"ok": True, "label": "Movie"}) as apply:
            self.assertEqual(server._tvos_look({"name": "movie"}), {"ok": True, "message": "Movie is on."})
            self.assertEqual(apply.call_args.kwargs, {"room": "bedroom"})
        with patch.object(server.lights, "snapshot", return_value=[{"name": "Bedroom bulb", "room": "bedroom", "on": True, "id": "z"}]) as snap, \
                patch.object(server.scenes, "current", return_value="movie"):
            got = server._tvos_lights()
            self.assertEqual(snap.call_args.kwargs, {"room": "bedroom"})
            self.assertEqual((got["scene"], got["lights"][0]["label"]), ("movie", "Lamp"))
        with patch.object(server.scenes, "list_scenes", return_value=[{"name": "movie", "label": "Movie", "desc": ""}]) as ls:
            self.assertEqual(server._tvos_looks()["looks"][0]["label"], "Movie")
            self.assertEqual(ls.call_args.args, ("bedroom",))
        for path in ("/tvos/api/lights", "/tvos/api/looks"):
            self.assertIn(path, server.ROUTES["GET"])
        for path in ("/tvos/api/lights/set", "/tvos/api/looks/apply"):
            self.assertIn(path, server.ROUTES["POST"])


class ResumeSearchAndTheTelevisionTests(unittest.TestCase):
    """Continue opens the page he left, "find X on Y" opens that app's own
    search, the remote seeks ten seconds, and the bedroom's TV takes power,
    input and a sleep timer from the sheet."""

    def test_continue_opens_the_page_he_left(self) -> None:
        fake = FakeHands(open_=False)
        r = remote(fake)
        r.run_all([{"type": "launch", "service": "netflix"}])
        # The TV reports where Netflix got to; home remembers it.
        fake.state = {"open": True, "src": "https://www.netflix.com/", "url": "https://www.netflix.com/watch/81234?trackId=1", "title": "Severance"}
        r.run_all([{"type": "home"}])
        st = r.status()
        self.assertEqual(st["recent"], ["netflix"])
        self.assertEqual(st["resume"]["netflix"]["title"], "Severance")
        r.run_all([{"type": "launch", "service": "netflix", "resume": True}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.netflix.com/watch/81234?trackId=1"))
        # Netflix is on: its tile again sends nothing, so nothing reloads.
        fake.calls.clear()
        out = r.run_all([{"type": "launch", "service": "netflix"}])
        self.assertEqual(fake.calls, [])
        self.assertTrue(out["same"])
        # Home, then the tile: a place under 30 minutes old comes back.
        r.run_all([{"type": "home"}])
        r.run_all([{"type": "launch", "service": "netflix"}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.netflix.com/watch/81234?trackId=1"))
        # A long press (fresh) is the front door.
        r.run_all([{"type": "home"}])
        r.run_all([{"type": "launch", "service": "netflix", "fresh": True}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.netflix.com/"))
        # Nothing but the app's own site is ever kept.
        rec = r.recent
        rec.place("netflix", "https://evil.example/watch", "x")
        self.assertEqual(rec.url_for("netflix"), "https://www.netflix.com/watch/81234?trackId=1")
        # The file is read back, old bare-id files included.
        again = tvos.Recent(rec.path)
        self.assertEqual(again.url_for("netflix"), rec.url_for("netflix"))
        rec.path.write_text(json.dumps(["hulu", "nope"]))
        self.assertEqual(tvos.Recent(rec.path).ids, ["hulu"])

    def test_search_inside_any_app_that_has_a_search_page(self) -> None:
        self.assertEqual(tvos.command("Find Severance on Netflix"), {"type": "launch", "service": "netflix", "query": "Severance"})
        self.assertEqual(tvos.command("search hulu for the bear"), {"type": "launch", "service": "hulu", "query": "the bear"})
        self.assertEqual(tvos.command("look up lofi beats on Spotify"), {"type": "launch", "service": "spotify", "query": "lofi beats"})
        self.assertEqual(tvos.command("find Loki on Disney+"), {"type": "launch", "service": "disney", "query": "Loki"})
        self.assertEqual(tvos.command("find jazz & bossa nova on YouTube"), {"type": "launch", "service": "youtube", "query": "jazz & bossa nova"})
        with self.assertRaisesRegex(ValueError, "no search page"):
            tvos.command("find Poker Face on Peacock")
        fake = FakeHands(open_=False)
        remote(fake).run_all([{"type": "launch", "service": "netflix", "query": "jazz & piano"}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.netflix.com/search?q=jazz%20%26%20piano"))
        for app in tvos.APPS:
            if app.get("search"):
                self.assertIn("{q}", app["search"], app["id"])
                self.assertTrue(app["search"].startswith("https://"), app["id"])

    def test_rewind_and_forward_seek_ten_seconds(self) -> None:
        fake = FakeHands()
        remote(fake).run_all([{"type": "key", "key": "rewind"}, {"type": "key", "key": "forward"}])
        self.assertEqual(fake.calls, [("media", "back", 10), ("media", "forward", 10)])
        self.assertEqual(remote(FakeHands(open_=False)).run_all([{"type": "key", "key": "rewind"}])["message"], "Open an app first.")

    def test_the_television_takes_power_input_and_a_sleep_timer(self) -> None:
        fake = FakeHands(open_=False)
        tv: list = []
        hands = fake.hands()
        hands.tv_power = lambda on: (tv.append(("power", on)), {"ok": True})[1]
        hands.tv_input = lambda which: (tv.append(("input", which)), {"ok": True})[1]
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))
        self.assertEqual(r.run_all([{"type": "tv", "what": "off"}])["message"], "TV off")
        self.assertEqual(r.run_all([{"type": "tv", "what": "input", "input": "hdmi1"}])["message"], "TV on HDMI 1")
        self.assertEqual(tv, [("power", False), ("input", "hdmi1")])
        out = r.run_all([{"type": "sleep", "minutes": 30}])
        self.assertAlmostEqual(out["sleep_at"], time.time() + 1800, delta=5)
        self.assertAlmostEqual(r.status()["sleep_at"], time.time() + 1800, delta=5)
        self.assertEqual(r.run_all([{"type": "sleep", "minutes": 0}])["message"], "Sleep timer off")
        self.assertIsNone(r.status()["sleep_at"])
        # TV on cancels a running timer; when the timer fires, home then off.
        r.run_all([{"type": "sleep", "minutes": 60}])
        r.run_all([{"type": "tv", "what": "on"}])
        self.assertIsNone(r.status()["sleep_at"])
        fake.state = {"open": True, "src": "https://www.hulu.com/watch/abc", "url": "https://www.hulu.com/watch/abc", "title": "The Bear"}
        r.run_all([{"type": "sleep", "minutes": 15}])
        r._sleep_now()
        self.assertEqual(fake.calls[-1], ("home",))
        self.assertEqual(tv[-1], ("power", False))
        self.assertEqual(r.status()["resume"]["hulu"]["title"], "The Bear")
        # TV off cancels it too: left running, the timer woke the dark TV
        # when it fired, only to turn it off again.
        r.run_all([{"type": "sleep", "minutes": 30}])
        r.run_all([{"type": "tv", "what": "off"}])
        self.assertIsNone(r.status()["sleep_at"])
        # With a quiet home, the timer closes the app without the plain
        # home, which is allowed to wake the TV and move its input.
        quiet: list = []
        hands.home_quiet = lambda: (quiet.append("quiet"), {"ok": True})[1]
        before = len(fake.calls)
        r._sleep_now()
        self.assertEqual(quiet, ["quiet"])
        self.assertNotIn(("home",), fake.calls[before:])
        self.assertEqual(tv[-1], ("power", False))
        # A room with no television control says so instead of pretending.
        plain = remote(FakeHands(open_=False))
        self.assertFalse(plain.run_all([{"type": "tv", "what": "off"}])["ok"])
        self.assertFalse(plain.run_all([{"type": "sleep", "minutes": 30}])["ok"])
        for name in ("tv_power", "tv_input", "sleep", "search"):
            self.assertIn(name, tvos.FEATURES)

    def test_light_words_in_ask_jarvis(self) -> None:
        looks = [{"name": "movie", "label": "Movie"}, {"name": "deep_work", "label": "Deep Work"}]
        self.assertEqual(tvos.light_command("lights off"), {"set": {"name": "all", "on": False}})
        self.assertEqual(tvos.light_command("Turn all the lights on"), {"set": {"name": "all", "on": True}})
        self.assertEqual(tvos.light_command("lamp off"), {"set": {"name": "Bedroom bulb", "on": False}})
        self.assertEqual(tvos.light_command("tv backlight to 30%"), {"set": {"name": "RGBIC TV Backlight", "on": True, "brightness": 30}})
        self.assertEqual(tvos.light_command("lights 50"), {"set": {"name": "all", "on": True, "brightness": 50}})
        self.assertEqual(tvos.light_command("movie mode", looks), {"look": "movie"})
        self.assertEqual(tvos.light_command("make it deep work", looks), {"look": "deep_work"})
        for words in ("open netflix", "lights 0", "lamp", "cancel my subscription", "", None):
            self.assertIsNone(tvos.light_command(words, looks), words)
        with patch.object(server, "_tvos") as rem, patch.object(server.scenes, "list_scenes", return_value=looks), \
                patch.object(server, "_tvos_light_set", return_value={"ok": True, "message": "All off"}) as set_, \
                patch.object(server, "_tvos_look", return_value={"ok": True, "message": "Movie is on."}) as look:
            rem.return_value.run_all.return_value = {"ok": True, "message": "Opened Hulu"}
            self.assertEqual(server._tvos_command("open hulu")["message"], "Opened Hulu")
            self.assertEqual(server._tvos_command("lights off")["message"], "All off")
            self.assertEqual(set_.call_args.args[0], {"name": "all", "on": False})
            self.assertEqual(server._tvos_command("movie")["message"], "Movie is on.")
            self.assertEqual(look.call_args.args[0], {"name": "movie"})
            with self.assertRaises(ValueError):
                server._tvos_command("cancel my subscription")


class Sink(io.BytesIO):
    def close(self) -> None:  # keep the bytes readable after the reply
        pass


def get(path: str, peer: str = "127.0.0.1", headers: dict | None = None) -> tuple[int, bytes]:
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(b"")
    h.request_version = "HTTP/1.1"
    h.requestline = f"GET {path} HTTP/1.1"
    h.command = "GET"
    h.path = path
    h.headers = headers or {}
    h.client_address = (peer, 5555)
    h.close_connection = False
    h.server = None
    h._handle("GET")
    raw = h.wfile.getvalue()
    status = int(raw.split(b" ", 2)[1])
    return status, raw.split(b"\r\n\r\n", 1)[1]


class TheScreensAreServedTests(unittest.TestCase):
    def test_logos_are_limited_to_known_services(self) -> None:
        for app in tvos.APPS:
            status, body = get('/tvos/logos/' + app['id'] + '.svg')
            self.assertEqual(status, 200, app['id'])
            self.assertIn(b'<svg', body)
        for path in ('/tvos/logos/unknown.svg', '/tvos/logos/../../server.py',
                     '/tvos/logos/sources.json', '/tvos/logos/netflix.svg/extra'):
            self.assertEqual(get(path)[0], 404, path)

    def test_the_home_screen_is_filled_in_for_the_bedroom(self) -> None:
        status, body = get("/tvos/home")
        self.assertEqual(status, 200)
        page = body.decode()
        self.assertIn('data-api="/tvos/api"', page)
        self.assertIn('data-room="Bedroom"', page)
        self.assertIn('href="/tvos/os.css"', page)
        self.assertIn('src="/tvos/standby.js"', page)
        self.assertNotIn("__TVOS_", page)
        self.assertNotIn("__TOKEN__", page)

    def test_the_home_screen_is_the_minimal_one(self) -> None:
        """Chris, 2026-10-02: no Full layout, just Minimal. The wallpaper,
        a small clock with the weather, the lights as chips and one row of
        apps; the lights and More services screens are one step in."""
        page = get("/tvos/home")[1].decode()
        for part in ('id="tv-row"', 'id="chips"', 'data-go="lights"', 'id="mn-name"', 'id="mn-hint"',
                     'class="mn-photo"', 'id="tv-wx"', 'id="pair-card"', 'id="tv-hint-remote"',
                     'data-screen="lights"', 'data-screen="more"'):
            self.assertIn(part, page)
        for gone in ('id="tv-grid"', 'class="plate"', 'id="wx"', "What are we watching"):
            self.assertNotIn(gone, page)

    def test_the_home_screen_holds_still(self) -> None:
        """A slow endless drift under blurred glass made the bedroom TV lag
        on 2026-08-31. Nothing on the TV's own style loops, and nothing
        blurs what is behind it. (The phone's live dot is the one loop.)"""
        css = (Path(server.__file__).parent / "tvos" / "os.css").read_text()
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        self.assertFalse("backdrop-filter" in css, "a blur behind glass is back in os.css")
        loops = [line for line in css.splitlines() if "infinite" in line]
        self.assertEqual([line.split("{")[0] for line in loops], [".alive.up"])

    def test_the_stage_is_the_launcher_with_the_bridge(self) -> None:
        status, body = get("/stage")
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('data-view="tv"', page)
        self.assertIn('src="/tvos/bridge.js"', page)
        _, plain = get("/tvos/home")
        self.assertNotIn("bridge.js", plain.decode())

    def test_the_remote_page_is_closed_to_a_stranger(self) -> None:
        status, _ = get("/remote", peer="192.168.1.77")
        self.assertNotEqual(status, 200)

    def test_the_script_and_style_are_served(self) -> None:
        fonts = [p for p in server.TVOS_ASSETS if p.startswith("/tvos/fonts/")]
        self.assertEqual(len(fonts), 8)
        for path in ("/tvos/os.js", "/tvos/os.css", "/tvos/bridge.js", "/tvos/standby.js",
                     "/tvos/standby.css", *fonts):
            status, body = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertNotIn(server.TOKEN.encode() or b"\0", body)

    def test_the_screensaver_themes_are_served(self) -> None:
        """Chris, 2026-10-02: cycle through the fifty new themes on the TV.
        standby.js shows them in a frame from /tvos/themes/; nothing outside
        the folder's own names comes back."""
        for path in ("/tvos/themes/12-moon-sea.html", "/tvos/themes/frame.js",
                     "/tvos/themes/frame.css", "/tvos/themes/themes.js"):
            status, body = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertNotIn(server.TOKEN.encode() or b"\0", body)
        for path in ("/tvos/themes/README.md", "/tvos/themes/shot.sh",
                     "/tvos/themes/..%2F..%2Fserver.py", "/tvos/themes/99-none.html"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 404, path)

    def test_the_phone_gets_a_small_still_of_each_theme_and_clip(self) -> None:
        """Chris, 2026-10-03: pick a theme or a Smiski clip on the phone's
        Settings page. A theme's tile is its 640x360 card (2026-11-03), a
        clip's a 320x180 still; nothing else in either folder comes back as
        a picture."""
        for path in ("/tvos/themes/thumbs/12-moon-sea.jpg", "/tvos/themes/thumbs/50-last-light.jpg",
                     "/tvos/video/smiski-day.jpg", "/tvos/video/smiski-night.jpg",
                     "/tvos/video/smiski-dark.jpg"):
            status, body = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertEqual(body[:3], b"\xff\xd8\xff", path)
            self.assertLess(len(body), 40_000, path)
        for path in ("/tvos/themes/thumbs/00-example.jpg", "/tvos/themes/shots/12-moon-sea.jpg",
                     "/tvos/themes/thumbs/..%2F..%2Fx.jpg", "/tvos/video/none.jpg"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 404, path)

    def test_a_theme_made_from_a_picture_gets_its_picture(self) -> None:
        """Chris, 2026-10-05: a picture he likes becomes the TV's backdrop.
        A picture theme loads picture.js and picture.css, and from pictures/
        its backdrop, its blurred copy and the picture of where its sky is.
        The picture as it came from Pinterest is not handed out."""
        for path in ("/tvos/themes/73-seaside-kitchen.html", "/tvos/themes/picture.js",
                     "/tvos/themes/picture.css"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
        for path, start in (("/tvos/themes/pictures/seaside-kitchen.jpg", b"\xff\xd8\xff"),
                            ("/tvos/themes/pictures/seaside-kitchen-soft.jpg", b"\xff\xd8\xff"),
                            ("/tvos/themes/pictures/seaside-kitchen-outside.png", b"\x89PNG")):
            status, body = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertTrue(body.startswith(start), path)
        for path in ("/tvos/themes/pictures/seaside-kitchen-source.webp",
                     "/tvos/themes/pictures/seaside-kitchen-source.jpg",
                     "/tvos/themes/pictures/..%2F..%2F..%2Fserver.py",
                     "/tvos/themes/pictures/none.jpg", "/tvos/themes/pictures/none.mp4"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 404, path)
        # The cloud door moves: its clip goes out in byte ranges, the way
        # WebKit asks for a <video>.
        clip = (server.THEMES_DIR / "pictures" / "cloud-door.mp4").read_bytes()
        status, body = get("/tvos/themes/pictures/cloud-door.mp4", peer="192.168.1.77",
                           headers={"Range": "bytes=0-1"})
        self.assertEqual((status, body), (206, clip[:2]))
        # Every file a picture theme's page names is there to be served.
        for theme in ("73-seaside-kitchen", "74-cloud-door", "75-under-the-sky"):
            page = (server.THEMES_DIR / f"{theme}.html").read_text()
            named = re.findall(r"'(pictures/[a-z0-9-]+\.[a-z0-9]+)'", page)
            self.assertTrue(named, theme)
            for name in named:
                self.assertTrue(server.THEME_PICTURE.match(name), name)
                self.assertTrue((server.THEMES_DIR / name).is_file(), name)

    def test_the_smiski_clips_are_served_in_ranges(self) -> None:
        """Chris, 2026-10-02: Smiski is the screensaver on both TVs.
        standby.js plays tvos/video/ from /tvos/video/, and WebKit plays a
        <video> only when the server answers a byte range."""
        whole = (server.config.APP_DIR / "tvos" / "video" / "smiski-day.mp4").read_bytes()
        for name in ("smiski-day", "smiski-night", "smiski-dark"):
            status, body = get(f"/tvos/video/{name}.mp4", peer="192.168.1.77")
            self.assertEqual(status, 200, name)
            self.assertGreater(len(body), 100_000, name)
        status, body = get("/tvos/video/smiski-day.mp4", peer="192.168.1.77",
                           headers={"Range": "bytes=0-1"})
        self.assertEqual((status, body), (206, whole[:2]))
        for path in ("/tvos/video/none.mp4", "/tvos/video/..%2F..%2Fserver.py",
                     "/tvos/video/smiski-day.mov"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 404, path)

    def test_the_site_is_the_remote(self) -> None:
        """Chris, 2026-10-01: the whole public site is the remote. The bare
        address lands an owner on it, the living room is the same page
        (web/remote.html, which reaches the P3 through the gateway), a guest
        still gets his own page, and the old panel keeps its address."""
        door = {"X-Forwarded-For": "203.0.113.9", "X-Auth-Request-Email": CHRIS}
        with patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})):
            status, body = get("/", headers=door)
            page = body.decode()
            self.assertEqual(status, 200)
            self.assertIn('src="/remote.js?v=', page)
            self.assertIn('data-room="bedroom"', page)
            self.assertIn('rel="manifest"', page)
            # The living room's addresses, including the one a phone may have
            # saved from the first version of the site.
            for path in ("/remote?room=livingroom", "/?room=livingroom", "/living-room/"):
                status, body = get(path, headers=door)
                page = body.decode()
                self.assertEqual(status, 200, path)
                self.assertIn('data-room="living"', page, path)
                self.assertNotIn("__REMOTE_", page, path)
            # The roommate still lands on his own lights page.
            status, _ = get("/", headers={"X-Forwarded-For": "203.0.113.9", "X-Auth-Request-Email": AARON})
            self.assertEqual(status, 302)
            # The old phone panel is still there for what the remote lacks.
            status, body = get("/app", headers=door)
            self.assertEqual(status, 200)
            self.assertNotIn('src="/remote.js', body.decode())
        # On the wifi the bare address is the remote too, on the token rule.
        status, body = get("/")
        self.assertEqual(status, 200)
        self.assertIn('src="/remote.js?v=', body.decode())
        self.assertNotEqual(get("/", peer="192.168.1.77")[0], 200)

    def test_the_catalog_route_returns_the_shared_list(self) -> None:
        got = server.ROUTES["GET"]["/tvos/api/catalog"]({}, {})
        self.assertEqual(json.loads(json.dumps(got))["services"], tvos.APPS)


if __name__ == "__main__":
    unittest.main()


class TheScreensaverTests(unittest.TestCase):
    """The screensaver both TVs share (tvos/standby.js, 2026-10-01). It is
    handed photos, music and headlines; these hold what it is handed to the
    hosts and fields it may show."""

    def test_photos_come_from_the_two_wallpaper_hosts_taken_in_turn(self) -> None:
        pool = [{"from": "bing", "src": f"https://www.bing.com/{i}.jpg", "title": f"b{i}"} for i in range(3)]
        pool += [{"from": "wallhaven", "src": "https://w.wallhaven.cc/full/a.jpg"},
                 {"from": "bing", "src": "https://evil.example/x.jpg"},
                 {"from": "bing", "src": "http://www.bing.com/plain.jpg"},
                 {"from": "bing", "src": "https://www.bing.com:8443/port.jpg"},
                 {"from": "elsewhere", "src": "https://www.bing.com/odd.jpg"}, "junk"]
        photos = tvos.standby_photos(pool)
        self.assertEqual([p["src"] for p in photos], [
            "https://www.bing.com/2.jpg", "https://w.wallhaven.cc/full/a.jpg",
            "https://www.bing.com/1.jpg", "https://www.bing.com/0.jpg"])
        self.assertEqual(len(tvos.standby_photos([{"from": "bing", "src": f"https://www.bing.com/{i}"}
                                                  for i in range(50)])), 32)

    def test_music_needs_playback_and_spotify_art(self) -> None:
        now = 1000.0
        self.assertIsNone(tvos.standby_music({"playing": False, "art": "https://i.scdn.co/a"}, now))
        self.assertIsNone(tvos.standby_music({"playing": True, "art": "https://evil.example/a"}, now))
        got = tvos.standby_music({"playing": True, "art": "https://i.scdn.co/image/a", "track": "T",
                                  "artist": "A", "progress_ms": 5, "uri": "spotify:track:x"}, now)
        self.assertEqual(got, {"track": "T", "artist": "A", "progress_ms": 5, "playing": True,
                               "art": "https://i.scdn.co/image/a", "at": now})

    def test_headlines_are_the_newest_three(self) -> None:
        items = [{"title": "old", "source": "A", "published_at": 1}, {"title": " new ", "source": "B", "published_at": 9},
                 {"title": "", "published_at": 99}, {"title": "mid", "published_at": 5}, {"title": "undated"}]
        self.assertEqual(tvos.standby_headlines(items), [
            {"source": "B", "title": "new", "at": 9}, {"source": "News", "title": "mid", "at": 5},
            {"source": "A", "title": "old", "at": 1}])

    def test_onion_stories_slip_in_under_a_serious_name(self) -> None:
        """Chris's gag (2026-10-01): two Onion stories among the real ones,
        each under a serious paper's name that stays the same all day."""
        real = [{"title": f"Real {i}", "source": "AP", "published_at": i,
                 "image": "https://cdn.arstechnica.net/a.jpg"} for i in range(5)]
        joke = [{"title": "Area Man Passionate Defender Of What He Imagines Constitution To Be",
                 "image": "https://theonion.com/wp-content/uploads/x.jpg"},
                {"title": "Nation Shrugs", "image": "https://evil.example/x.jpg"}]
        hosts = ("cdn.arstechnica.net", "theonion.com")
        got = tvos.standby_headlines(real, joke, hosts=hosts)
        self.assertEqual([h["title"] for h in got], ["Real 4", joke[0]["title"], "Real 3", "Nation Shrugs", "Real 2"])
        self.assertIn(got[1]["source"], tvos.SERIOUS_PAPERS)
        self.assertEqual(got[1]["source"], tvos.standby_headlines(real, joke, hosts=hosts)[1]["source"])
        self.assertEqual(got[1]["image"], joke[0]["image"])
        self.assertNotIn("image", got[3], "a picture from any other host is dropped")
        self.assertNotIn("The Onion", [h["source"] for h in got])

    def test_the_onion_feed_never_reaches_the_news(self) -> None:
        from homectl import dashboard
        self.assertNotIn(dashboard.ONION_FEED, [url for _, _, url in dashboard.NEWS_FEEDS])
        self.assertTrue(dashboard.ONION_SKIP.search("Let's See You Pervs Jerk Off To This"))
        self.assertFalse(dashboard.ONION_SKIP.search("Dude Wipes Introduces New Flushable Khakis"))
        self.assertIn("theonion.com", server.PHOTO_HOSTS)

    def test_the_bedroom_route_survives_every_source_failing(self) -> None:
        with patch.object(server.spotify, "current", side_effect=RuntimeError("down")), \
                patch.object(server.dashboard, "news", side_effect=RuntimeError("down")), \
                patch.object(server.dashboard, "onion", side_effect=RuntimeError("down")):
            got = server._tvos_standby()
        self.assertEqual(got["music"], None)
        self.assertEqual(got["headlines"], [])
        self.assertTrue(got["ok"])


class TheVideoCardTests(unittest.TestCase):
    """The phone's video card: a read of what plays, a jump to a time, and
    the site's own buttons, all through tvos/media.js in the page."""

    def test_only_known_verbs_and_a_real_time_pass(self) -> None:
        self.assertEqual(tvos.validate({"type": "media", "verb": "seek", "to": 754}),
                         {"type": "media", "verb": "seek", "to": 754.0})
        self.assertEqual(tvos.validate({"type": "media", "verb": "skip", "to": 9}),
                         {"type": "media", "verb": "skip"})
        for bad in ({"type": "media", "verb": "eval"},
                    {"type": "media", "verb": "seek"},
                    {"type": "media", "verb": "seek", "to": -1},
                    {"type": "media", "verb": "seek", "to": float("nan")},
                    {"type": "media", "verb": "seek", "to": True},
                    {"type": "media", "verb": "seek", "to": "12:04"},
                    {"type": "media", "verb": "seek", "to": 90000}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(bad)
        self.assertIn("media", tvos.FEATURES)

    def test_a_jump_reaches_the_page_and_answers_with_the_new_place(self) -> None:
        fake = FakeHands(src="https://www.netflix.com/watch/1")
        fake.answer = {"ok": True, "found": True, "app": "netflix", "title": "Severance",
                       "at": 754, "length": 3300, "paused": False, "skip": None,
                       "next": True, "captions": False, "say": "playing at 12:34 of 55:00"}
        got = remote(fake).run_all([{"type": "media", "verb": "seek", "to": 754}])
        self.assertEqual(fake.calls, [("media", "seek", 10, 754.0)])
        self.assertTrue(got["ok"])
        self.assertEqual(got["message"], "Playing at 12:34 of 55:00")
        self.assertEqual(got["media"]["at"], 754)
        self.assertEqual(got["media"]["title"], "Severance")

    def test_status_with_no_app_or_no_video_is_no_card(self) -> None:
        closed = FakeHands(open_=False)
        self.assertEqual(remote(closed).run_all([{"type": "media", "verb": "status"}]),
                         {"ok": True, "media": None})
        self.assertEqual(closed.calls, [])
        fake = FakeHands()
        fake.answer = {"ok": True, "found": False, "title": "Hulu"}
        self.assertIsNone(remote(fake).run_all([{"type": "media", "verb": "status"}])["media"])
        fake.answer = {"ok": False, "why": "I do not know how to status"}   # an older app
        self.assertIsNone(remote(fake).run_all([{"type": "media", "verb": "status"}])["media"])

    def test_a_refusal_is_said_in_the_sites_words(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": False, "why": "nothing to skip right now"}
        got = remote(fake).run_all([{"type": "media", "verb": "skip"}])
        self.assertEqual(got, {"ok": False, "error": "Nothing to skip right now"})

    def test_the_stage_runs_the_shared_script_and_retries_a_sleeping_player(self) -> None:
        acts: list = []
        answers = [{"ok": False, "retry": True}, {"ok": True, "say": "Next episode", "at": 0}]

        def act(payload, timeout=None):
            acts.append(payload)
            return answers.pop(0)
        with patch.object(server, "_act", side_effect=act), \
                patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                patch.object(server.time, "sleep"):
            got = server._panel_media({"verb": "next"})
        self.assertEqual([a.get("again") for a in acts], [None, True])
        self.assertEqual(got["say"], "Next episode")
        with patch.object(server, "_act", return_value={"ok": True}) as one, \
                patch.object(server.stage, "state", return_value={"kind": "panel"}):
            server._panel_media({"verb": "seek", "to": 99999})
        self.assertEqual(one.call_args[0][0]["to"], 86400.0)

    def test_reading_the_video_does_not_take_the_page_from_the_pilot(self) -> None:
        with patch.object(server, "_act", return_value={"ok": True, "found": True}), \
                patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                patch.object(server, "_person_took_page") as took:
            server._panel_media({"verb": "status"})
            self.assertFalse(took.called)
            server._panel_media({"verb": "toggle"})
            self.assertTrue(took.called)

    def test_the_script_is_served_to_the_stage(self) -> None:
        self.assertIn("/tvos/media.js", server.TVOS_ASSETS)
        src = (Path(server.config.APP_DIR) / "tvos" / "media.js").read_text()
        self.assertTrue(src.rstrip().endswith("})"), "the bridge wraps it as (src)(verb, arg)")
        bridge = (Path(server.config.APP_DIR) / "tvos" / "bridge.js").read_text()
        self.assertIn("media.js", bridge)


class TheThemeStepperTests(unittest.TestCase):
    """Previous and Next theme on the phone: one step of the screensaver's
    ring, answered with the theme the TV landed on."""

    def test_only_one_step_either_way(self) -> None:
        self.assertEqual(tvos.validate({"type": "theme", "step": -1}), {"type": "theme", "step": -1})
        for bad in (0, 2, True, "1", None):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate({"type": "theme", "step": bad})
        self.assertIn("themes", tvos.FEATURES)

    def test_a_step_closes_the_app_and_names_the_theme(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": True, "theme": {"scene": "07-neon", "name": "Neon", "n": 12, "of": 55}}
        got = remote(fake).run_all([{"type": "theme", "step": 1}])
        self.assertEqual([c[0] for c in fake.calls], ["home", "launcher"])
        self.assertEqual(fake.calls[-1][1], {"do": "tvos_theme", "step": 1})
        self.assertEqual(got["message"], "Neon · 12 of 55")

    def test_off_the_home_screen_it_says_so(self) -> None:
        fake = FakeHands(open_=False)
        fake.answer = {"ok": False, "why": "Go to the home screen first."}
        got = remote(fake).run_all([{"type": "theme", "step": -1}])
        self.assertEqual(got, {"ok": False, "error": "Go to the home screen first."})
        self.assertEqual([c[0] for c in fake.calls], ["launcher"])

    @staticmethod
    def kept(theme) -> dict:
        """What the server keeps of the TV page's answer (server._act_result)."""
        server._act_result({"id": 987101, "ok": True, "theme": theme})
        return server._ACT_RESULTS.pop(987101)

    def test_the_theme_passes_the_servers_filter_on_its_way_to_the_phone(self) -> None:
        # The fake TV above answers the remote directly. The real one answers
        # through the server's filter, which dropped `theme`: the bedroom TV
        # took the step and the phone said "The screensaver did not answer."
        # (found by tools/remote_real.py, 2026-10-04).
        kept = self.kept({"scene": "07-neon", "name": "Neon", "n": 12, "of": 55, "more": "x"})
        self.assertEqual(kept["theme"], {"scene": "07-neon", "name": "Neon", "n": 12, "of": 55})
        fake = FakeHands()
        fake.answer = kept
        got = remote(fake).run_all([{"type": "theme", "step": 1}])
        self.assertEqual(got["message"], "Neon · 12 of 55")

    def test_a_theme_that_is_not_one_is_dropped(self) -> None:
        # An answer can come from a page on the internet, so the filter keeps
        # a plain name, a short label and two small numbers, and nothing else.
        for bad in ("flow", ["flow"], None, {"name": "Neon"}, {"scene": "../x"}, {"scene": "Flow <b>"},
                    {"scene": "flow", "n": "many"}):
            self.assertNotIn("theme", self.kept(bad), repr(bad))
        cut = self.kept({"scene": "flow", "name": "n" * 500, "n": 10 ** 9, "of": -5})["theme"]
        self.assertEqual((len(cut["name"]), cut["n"], cut["of"]), (60, 999, 0))


class TheSearchBoxKeepsWhatHeTypesTests(unittest.TestCase):
    def test_the_iphone_does_not_correct_a_typed_address(self) -> None:
        # The box takes web addresses. On 2026-12-22 two typed addresses
        # opened as ordinary words with ".com" behind them, both wrong sites.
        page = (Path(__file__).resolve().parent.parent / "web" / "remote.html").read_text()
        box = re.search(r'<input id="search"[^>]*>', page).group(0)
        self.assertIn('autocorrect="off"', box)
