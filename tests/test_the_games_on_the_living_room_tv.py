"""Five games on both TVs, played from the phone remote.

Chris, 2026-10-07: "five new mini games for the Jarvis in the living room
that players can play on their remote", and then "put it on both tv's".
Tennis, Golf, Brawl, Rift and Skate are one set of pages
(livingroom/public/games). The P3 serves them to the living room TV and the
Mini serves them to the bedroom TV. The rules of each game and the P3's door
are checked in livingroom/test/games.test.mjs.

This file is the Mini's half: the phone names a game and never an address,
the remote shows a game pad while one is up, opening a game brings the TV to
the Jarvis screen the way an app does, the record of presses knows a game by
its name, and the bedroom TV gets the pages from this machine and from
nowhere else.
"""
from __future__ import annotations

import re
import tempfile
import time
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import activity, lgtv, livingroom_gateway as gw, tvos

ROOT = Path(server.config.APP_DIR)
GAMES = ["tennis", "golf", "brawl", "rift", "skate"]


def page(name: str) -> str:
    return (ROOT / "web" / name).read_text()


class TheFiveNamesAreOneList(unittest.TestCase):
    def test_every_place_that_keeps_the_list_agrees(self) -> None:
        self.assertEqual(list(tvos.GAMES), GAMES)
        self.assertEqual(sorted(activity.GAMES), sorted(GAMES))
        p3 = (ROOT / "livingroom" / "server.mjs").read_text()
        listed = re.search(r"export const GAMES=\{([^}]+)\}", p3).group(1)
        self.assertEqual(re.findall(r"([a-z]+):'([A-Za-z]+)'", listed), list(tvos.GAMES.items()))
        self.assertEqual(re.findall(r'data-game="([a-z]+)"', page("remote.html")), GAMES)
        for game in GAMES:
            self.assertTrue((ROOT / "livingroom" / "public" / "games" / f"{game}.js").is_file(), game)

    def test_a_game_is_not_an_app(self) -> None:
        # The app list is public websites only (tests/test_the_tv_os_remote.py
        # holds every address to https). A game is the TV's own page.
        self.assertFalse(set(GAMES) & set(tvos.BY_ID))
        self.assertNotIn("games", {g["id"] for g in tvos.GROUPS})


class ThePhoneHasTheGames(unittest.TestCase):
    def test_games_show_only_where_the_tv_has_them(self) -> None:
        html = page("remote.html")
        self.assertIn('data-go="games" data-needs="games"', html)
        # First of the TV's own apps. Since 2026-10-08 it is a tile under
        # Play, with Island and Ultra scroll; before, a small button in the
        # row under the apps, which on a phone was wider than the screen.
        own = html[html.index('id="own-apps"'):html.index('id="home-chips"')]
        self.assertLess(own.index('data-go="games"'), own.index('data-go="ultra"'))

    def test_the_phone_names_a_game_and_never_an_address(self) -> None:
        js = page("remote.js")
        self.assertIn("tvAction(id ? {type: 'game', id} : {type: 'game'})", js)
        self.assertNotIn("/games/", js)
        self.assertNotIn("/games/", page("remote.html"))

    def test_the_remote_turns_into_a_game_pad_while_a_game_is_up(self) -> None:
        html, js, css = page("remote.html"), page("remote.js"), page("remote.css")
        self.assertIn('data-face="game"', html)
        self.assertEqual(re.findall(r'data-game-key="([a-z]+)"', html), ["up", "left", "enter", "right", "down", "back"])
        self.assertIn("if (x.game) return 'game';", js)
        # A game is played with taps: an arrow held down repeats, OK does not.
        self.assertIn("key !== 'enter' && key !== 'back'", js)
        # The pointer does nothing in a game, so the game pad has no key
        # for it. Since 2026-10-26 the Pointer key lives inside the faces
        # that use it, not in the bar.
        game = html[html.index('data-face="game"'):html.index("<!-- Offers over the player")]
        self.assertNotIn("data-pad-open", game)
        self.assertNotIn('id="pad-key"', html)
        # The phone stops asking the page for a video while a game is up.
        self.assertIn("!x.ultra && !x.game", js)

    def test_home_leaves_the_game_pad_at_once(self) -> None:
        self.assertIn("ultra: null, game: null}", page("remote.js"))

    def test_the_words_on_the_pad_are_plain(self) -> None:
        html = page("remote.html")
        face = html[html.index('data-face="game"'):html.index("<!-- Offers over the player")]
        self.assertEqual(re.findall(r">([A-Za-z ]+)</button>", face), ["OK", "Pause", "Games"])


class TheMiniPassesAGameThrough(unittest.TestCase):
    def test_the_door_carries_it_on_the_path_every_press_uses(self) -> None:
        # No new path through the public door: a game is one more press.
        self.assertEqual(gw.remote_path("/living-room/api/actions", "POST"), "/api/actions")
        for path in ("/living-room/games/", "/living-room/games/tennis", "/living-room/games/kit.js"):
            self.assertIsNone(gw.remote_path(path, "GET"), path)

    def test_opening_a_game_brings_the_tv_to_jarvis(self) -> None:
        lgtv._FAKE.update(paired=True, on=True, input="HDMI_2")
        self.assertTrue(server._living_tv_follow([{"type": "game", "id": "tennis"}]))
        for _ in range(50):
            if lgtv._FAKE["input"] == "HDMI_1":
                break
            time.sleep(0.01)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_1")

    def test_a_key_in_a_game_asks_nothing_of_the_tv(self) -> None:
        lgtv._FAKE.update(paired=True, on=True, input="HDMI_2")
        for key in ("up", "down", "left", "right", "enter", "back"):
            self.assertFalse(server._living_tv_follow([{"type": "key", "key": key}]), key)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_2")


class TheRecordKnowsAGame(unittest.TestCase):
    def test_a_game_is_named_from_the_closed_list(self) -> None:
        names = activity.press_names([{"type": "game", "id": "golf"}, {"type": "game"},
                                      {"type": "game", "id": "not a game"}, {"type": "game", "id": 7},
                                      {"type": "key", "key": "enter"}])
        self.assertEqual(names, ["game:golf", "game", "other", "other", "enter"])

    def test_the_screen_row_says_which_game(self) -> None:
        status = {"connected": True, "app": None, "title": "Skate", "game": "skate",
                  "url": "http://127.0.0.1:18140/games/skate"}
        row = activity.screen_of(status)
        self.assertEqual(row["game"], "skate")
        # The address is inside the house, so it stays out of the file.
        self.assertNotIn("url", row)
        self.assertEqual(activity.screen_of({**status, "game": "menu"})["game"], "menu")
        self.assertNotIn("game", activity.screen_of({**status, "game": "<script>"}))
        self.assertNotIn("game", activity.screen_of({**status, "game": None}))


class FakeHands:
    """The bedroom TV, as far as the remote can tell."""

    def __init__(self, games: bool = True) -> None:
        self.calls: list[tuple] = []
        self.state: dict = {"open": False}
        self.games = games

    def hands(self) -> tvos.Hands:
        def rec(name):
            def call(*args):
                self.calls.append((name, *args))
                if name == "show_page":
                    self.state = {"open": True, "src": args[0], "title": ""}
                if name == "game":
                    self.state = {"open": True, "src": server.GAMES_PAGE + (args[0] or ""), "title": ""}
                if name == "home":
                    self.state = {"open": False}
                return {"ok": True, "moved": True}
            return call
        return tvos.Hands(
            show_page=rec("show_page"), home=rec("home"), launcher=rec("launcher"),
            panel=lambda: dict(self.state), keys=rec("keys"), type_text=rec("type_text"),
            click_at=rec("click_at"), pointer=rec("pointer"), scroll=rec("scroll"),
            media=rec("media"), nav=rec("nav"), fill=rec("fill"), volume=rec("volume"),
            game=rec("game") if self.games else None)


def bedroom(fake: FakeHands) -> tvos.Remote:
    return tvos.Remote(fake.hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))


def get(path: str, peer: str = "127.0.0.1", headers: dict | None = None) -> tuple[int, bytes, str]:
    """One GET at the Mini's own handler: the status, the body, the head."""
    import io
    h = server.Handler.__new__(server.Handler)
    h.rfile, h.wfile = io.BytesIO(), io.BytesIO()
    h.request_version = "HTTP/1.1"
    h.requestline = f"GET {path} HTTP/1.1"
    h.command, h.path = "GET", path
    h.headers = headers or {}
    h.client_address = (peer, 5555)
    h.close_connection = False
    h.server = None
    h._handle("GET")
    raw = h.wfile.getvalue()
    head, _, body = raw.partition(b"\r\n\r\n")
    return int(raw.split(b" ", 2)[1]), body, head.decode("latin-1")


class TheBedroomTvHasThemToo(unittest.TestCase):
    """Chris, 2026-10-07: "put it on both tv's". The bedroom's pages come
    from the Mini, and its remote is homectl/tvos.py."""

    def test_the_bedroom_takes_the_same_press(self) -> None:
        self.assertEqual(tvos.validate({"type": "game", "id": "skate"}), {"type": "game", "id": "skate"})
        self.assertEqual(tvos.validate({"type": "game"}), {"type": "game"})
        self.assertEqual(tvos.validate({"type": "game", "id": "golf", "url": "https://evil.example"}),
                         {"type": "game", "id": "golf"})
        for bad in ("chess", "", "../server", 7, ["golf"], {"id": "golf"}, "https://evil.example"):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate({"type": "game", "id": bad})

    def test_a_game_opens_and_the_status_says_which(self) -> None:
        fake = FakeHands()
        r = bedroom(fake)
        self.assertIn("games", r.status()["features"])
        self.assertIsNone(r.status()["game"])
        out = r.run_all([{"type": "game", "id": "rift"}])
        self.assertEqual(out["message"], "Rift")
        self.assertEqual(fake.calls[-1], ("game", "rift"))
        now = r.status()
        self.assertEqual((now["game"], now["title"], now["app"]), ("rift", "Rift", None))
        self.assertEqual(r.run_all([{"type": "game"}])["message"], "Games")
        self.assertEqual(fake.calls[-1], ("game", None))
        self.assertEqual(r.status()["game"], "menu")
        r.run_all([{"type": "home"}])
        self.assertIsNone(r.status()["game"])

    def test_the_arrows_and_ok_reach_the_game_as_they_are(self) -> None:
        fake = FakeHands()
        r = bedroom(fake)
        r.run_all([{"type": "game", "id": "tennis"}])
        fake.calls.clear()
        r.run_all([{"type": "key", "key": k} for k in ("up", "left", "right", "down", "enter")])
        self.assertEqual(fake.calls, [("keys", "arrowup"), ("keys", "arrowleft"), ("keys", "arrowright"),
                                      ("keys", "arrowdown"), ("keys", "enter")])

    def test_back_in_a_game_is_the_games_own_back(self) -> None:
        # The page's history would leave for whatever the panel showed before.
        fake = FakeHands()
        r = bedroom(fake)
        r.run_all([{"type": "game", "id": "brawl"}])
        fake.calls.clear()
        r.run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls, [("keys", "escape")])
        # In an app, Back is still the page's Back.
        r.run_all([{"type": "launch", "service": "netflix"}])
        fake.calls.clear()
        r.run_all([{"type": "key", "key": "back"}])
        self.assertEqual(fake.calls[0], ("nav", "back"))

    def test_the_game_is_read_off_the_page_the_tv_is_on_now(self) -> None:
        # Picked from the list on the TV: the panel was opened on the list
        # and has moved to a game by itself.
        fake = FakeHands()
        r = bedroom(fake)
        r.run_all([{"type": "game"}])
        fake.state["url"] = server.GAMES_PAGE + "golf"
        self.assertEqual(r.status()["game"], "golf")
        for elsewhere in ("https://www.netflix.com/games/golf", "http://192.168.1.20:18130/games/golf",
                          "https://127.0.0.1:18130/games/golf", "http://127.0.0.1:18130/games/chess"):
            self.assertIsNone(tvos.game_at(elsewhere), elsewhere)

    def test_a_page_opened_after_a_game_is_not_the_game(self) -> None:
        # Found 2026-10-07 in tools/remote_real.py: the last read of the page
        # was still the game, on the same address as the page opened next,
        # and the phone showed the game pad over a menu.
        fake = FakeHands()
        r = bedroom(fake)
        r.run_all([{"type": "game", "id": "golf"}])
        fake.state.update(src="http://127.0.0.1:18130/weather", url=server.GAMES_PAGE + "golf")
        self.assertIsNone(r.status()["game"])

    def test_a_room_without_the_pages_has_no_button(self) -> None:
        fake = FakeHands(games=False)
        r = bedroom(fake)
        self.assertNotIn("games", r.status()["features"])
        self.assertEqual(r.run_all([{"type": "game", "id": "golf"}])["ok"], False)
        self.assertEqual(fake.calls, [])

    def test_the_mini_opens_its_own_page_and_fills_the_screen(self) -> None:
        shown = []
        was = server._tvos_show
        server._tvos_show = lambda url: shown.append(url) or {"ok": True}
        try:
            server._tvos_game("skate")
            server._tvos_game(None)
        finally:
            server._tvos_show = was
        self.assertEqual(shown, [f"http://127.0.0.1:{server.PORT}/games/skate",
                                 f"http://127.0.0.1:{server.PORT}/games/"])

    def test_the_pages_are_served_to_the_tv_app_on_this_machine(self) -> None:
        for path in ["/games", "/games/"] + ["/games/" + g for g in GAMES]:
            status, body, head = get(path)
            self.assertEqual(status, 200, path)
            self.assertIn(b'<canvas id="stage"', body)
            self.assertIn("text/html", head)
            # A game loads from this machine and talks to nothing.
            self.assertIn("connect-src 'none'", head)
            self.assertIn("script-src 'self';", head)
        for name in ["kit", "boot", "hub"] + GAMES:
            status, body, head = get(f"/games/{name}.js")
            self.assertEqual(status, 200, name)
            self.assertIn("text/javascript", head)
        status, body, head = get("/games/games.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", head)
        # The fonts the page asks for are ones this machine serves.
        for font in re.findall(r'url\("(/tvos/fonts/[a-z.-]+)"\)', body.decode()):
            if font in server.TVOS_ASSETS:
                self.assertEqual(get(font)[0], 200, font)
        self.assertIn("/tvos/fonts/geist-latin.woff2", server.TVOS_ASSETS)
        self.assertIn("/tvos/fonts/anton-latin.woff2", server.TVOS_ASSETS)

    def test_nothing_else_is_behind_that_address(self) -> None:
        for path in ("/games/chess", "/games/game.html", "/games/../server.py", "/games/%2e%2e/.env",
                     "/games/tennis/extra", "/games/kit.js.map", "/games/kit.py"):
            # No page: the address falls to the server's ordinary gate.
            self.assertIn(get(path)[0], (401, 404), path)

    def test_the_public_door_and_the_wifi_get_no_page(self) -> None:
        # The pages hold no token and control nothing, and the door stays
        # as wide as it was (CLAUDE.md, "One public URL").
        door = {"X-Forwarded-For": "203.0.113.9", "X-Auth-Request-Email": "cchen0800@gmail.com"}
        for path in ("/games/", "/games/tennis", "/games/kit.js"):
            self.assertEqual(get(path, headers=door)[0], 404, path)
            self.assertEqual(get(path, peer="192.168.1.50")[0], 404, path)
            self.assertEqual(get(path, peer="100.64.0.7")[0], 404, path)


class ThePretendRoomsPlayAlong(unittest.TestCase):
    """tools/remote_preview.py is how the phone page is looked at with no
    room behind it. Its pretend TVs answer a game the way the real ones do."""

    def test_a_game_shows_in_its_status_and_home_ends_it(self) -> None:
        source = (ROOT / "tools" / "remote_preview.py").read_text()
        self.assertIn('"games"]', source)
        self.assertIn('"game": self.game', source)
        self.assertIn('if kind in ("home", "ultra", "launch", "open", "standby", "lightsync"):', source)
        self.assertIn("game=game,", source)


if __name__ == "__main__":
    unittest.main()
