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
import tempfile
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

    def hands(self) -> tvos.Hands:
        def rec(name):
            def call(*args):
                self.calls.append((name, *args))
                if name == "show_page":
                    self.state = {"open": True, "src": args[0], "title": ""}
                if name == "home":
                    self.state = {"open": False}
                return dict(self.answer)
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
                    {"type": "launch", "service": "netflix", "query": "a"},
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
            ("launcher", {"do": "tvos_point", "x": 0.6, "y": 0.5}),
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
        self.assertEqual(fake.calls[4:], [("media", "toggle"), ("nav", "back"), ("fill",),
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

    def test_the_stages_refusal_reaches_the_phone_in_its_own_words(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": False, "why": "no browser panel is open"}
        out = remote(fake).run_all([{"type": "key", "key": "play_pause"}])
        self.assertEqual(out, {"ok": False, "error": "no browser panel is open"})

    def test_a_held_tv_is_said_not_hidden(self) -> None:
        fake = FakeHands()
        fake.answer = {"ok": True, "tv_held": True, "tv": "the TV is locked"}
        out = remote(fake).run_all([{"type": "launch", "service": "hulu"}])
        self.assertTrue(out["tv_held"])
        self.assertIn("the TV is locked", out["message"])

    def test_status_names_the_app_and_what_the_room_can_do(self) -> None:
        st = remote(FakeHands()).status()
        self.assertEqual((st["app"], st["title"], st["room"]), ("hulu", "Hulu | Home", "Bedroom"))
        self.assertIn("volume", st["features"])
        self.assertNotIn("lights", st["features"])
        self.assertNotIn("pairing", st["features"])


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

    def test_a_locked_tv_is_never_taken_whole(self) -> None:
        with patch.object(server.tvlock, "locked", return_value=True):
            self.assertEqual(server._tvos_fill_body(), {"size": "half", "at": "center"})
        with patch.object(server.tvlock, "locked", return_value=False):
            self.assertEqual(server._tvos_fill_body(), {"x": 0, "y": 0, "w": 1, "h": 1})

    def test_the_panel_title_is_only_trusted_on_the_same_site(self) -> None:
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {"src": "https://www.disneyplus.com/"}}), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.hulu.com/", "title": "Hulu"}):
            self.assertEqual(server._tvos_panel()["title"], "")
        with patch.object(server.stage, "state", return_value={"kind": "panel", "payload": {"src": "https://www.disneyplus.com/"}}), \
                patch.dict(server._PANEL_TEXT, {"url": "https://www.disneyplus.com/browse", "title": "Disney+"}):
            got = server._tvos_panel()
            self.assertEqual((got["url"], got["title"]), ("https://www.disneyplus.com/browse", "Disney+"))

    def test_the_weather_card_reads_the_rooms_forecast(self) -> None:
        with patch.object(server.weather, "forecast", return_value={"now": {"temp": 66, "sky": "clear"}, "days": [{"high": 81, "low": 64}]}):
            self.assertEqual(server._tvos_weather(), {"ok": True, "temp": 66, "sky": "clear", "high": 81, "low": 64})
        with patch.object(server.weather, "forecast", return_value={"ok": False, "why": "offline", "days": []}):
            self.assertFalse(server._tvos_weather()["ok"])

    def test_an_app_holds_the_screen_and_home_turns_the_tv_on_ask(self) -> None:
        with patch.object(server, "_stage_show", return_value={"ok": True}) as show, \
                patch.object(server.stage, "hold") as hold:
            server._tvos_show("https://www.hulu.com/")
            self.assertTrue(show.call_args.args[0]["asked"])
            self.assertEqual(hold.call_count, 1)
        with patch.object(server, "_stage_home", return_value={"kind": "cards", "tv_held": True, "tv": "locked"}) as home:
            self.assertEqual(server._tvos_home(), {"ok": True, "tv_held": True, "tv": "locked"})
            self.assertEqual(home.call_args.kwargs, {"wake": True, "asked": True})


class Sink(io.BytesIO):
    def close(self) -> None:  # keep the bytes readable after the reply
        pass


def get(path: str, peer: str = "127.0.0.1") -> tuple[int, bytes]:
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(b"")
    h.request_version = "HTTP/1.1"
    h.requestline = f"GET {path} HTTP/1.1"
    h.command = "GET"
    h.path = path
    h.headers = {}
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
        self.assertNotIn("__TVOS_", page)
        self.assertNotIn("__TOKEN__", page)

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
        for path in ("/tvos/os.js", "/tvos/os.css", "/tvos/bridge.js", "/tvos/fonts/geist-latin.woff2"):
            status, body = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertNotIn(server.TOKEN.encode() or b"\0", body)

    def test_the_catalog_route_returns_the_shared_list(self) -> None:
        got = server.ROUTES["GET"]["/tvos/api/catalog"]({}, {})
        self.assertEqual(json.loads(json.dumps(got))["services"], tvos.APPS)


if __name__ == "__main__":
    unittest.main()
