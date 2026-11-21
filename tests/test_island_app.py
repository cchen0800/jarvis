"""Smiski Island as an app on the bedroom TV (T071).

Chris's note N001, 2026-10-07: the island opens the way a game opens, from
an Island button next to Games on the remote, full screen on the TV, and
Home closes it. The owner plays. A guest's remote has no Island button.
The TV's list of games, and the living room's, stay five.
"""
from __future__ import annotations

import io
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import activity, tvos
from tests.test_the_games_on_the_living_room_tv import FakeHands, bedroom, get

ROOT = Path(server.config.APP_DIR)
GAMES_DIR = ROOT / "livingroom" / "public" / "games"


def remote_page(room: str = "bedroom", locked: bool = False, headers: dict | None = None) -> str:
    """The phone remote as server.py hands it out."""
    h = server.Handler.__new__(server.Handler)
    h.rfile, h.wfile = io.BytesIO(), io.BytesIO()
    h.request_version = "HTTP/1.1"
    h.requestline, h.command, h.path = "GET /remote HTTP/1.1", "GET", "/remote"
    h.headers = headers or {}
    h.client_address = ("127.0.0.1", 5555)
    h.close_connection = False
    h.server = None
    h._serve_remote(room, locked)
    return h.wfile.getvalue().partition(b"\r\n\r\n")[2].decode()


class TheIslandOpensLikeAGame(unittest.TestCase):
    def test_the_bedroom_takes_the_press(self) -> None:
        self.assertEqual(tvos.validate({"type": "game", "id": "island"}), {"type": "game", "id": "island"})

    def test_the_press_opens_the_page_on_the_panel_and_home_closes_it(self) -> None:
        fake = FakeHands()
        r = bedroom(fake)
        out = r.run_all([{"type": "game", "id": "island"}])
        self.assertEqual(out["message"], "Island")
        self.assertEqual(fake.state["src"], server.GAMES_PAGE + "island")
        status = r.status()
        self.assertEqual((status["game"], status["title"]), ("island", "Island"))
        r.run_all([{"type": "home"}])
        self.assertIsNone(r.status()["game"])

    def test_the_mini_fills_the_screen_with_it(self) -> None:
        shown = []
        with patch.object(server, "_tvos_show", lambda url: shown.append(url) or {"ok": True}):
            server._tvos_game("island")
        self.assertEqual(shown, [f"http://127.0.0.1:{server.PORT}/games/island"])

    def test_the_record_names_it(self) -> None:
        self.assertEqual(activity.press_names([{"type": "game", "id": "island"}]), ["game:island"])
        self.assertEqual(activity.screen_of({"connected": True, "game": "island"})["game"], "island")


class TheListsStayFive(unittest.TestCase):
    def test_the_island_is_not_a_game_on_any_list(self) -> None:
        self.assertNotIn("island", tvos.GAMES)
        self.assertEqual(len(tvos.GAMES), 5)
        self.assertEqual(tvos.OPENS, tvos.GAMES | {"island": "Island", "minecraft": "Minecraft"})
        self.assertNotIn("island", (GAMES_DIR / "boot.js").read_text())
        self.assertNotIn("island", (ROOT / "livingroom" / "server.mjs").read_text().split("export const GAMES=", 1)[1].split("\n", 1)[0])
        self.assertNotIn('data-game="island"', (ROOT / "web" / "remote.html").read_text())
        self.assertFalse(set(tvos.ISLAND) & set(tvos.BY_ID))


class ThePage(unittest.TestCase):
    def test_it_is_served_with_its_own_rules(self) -> None:
        status, body, head = get("/games/island")
        self.assertEqual(status, 200)
        self.assertIn("text/html", head)
        self.assertIn(b'src="/games/island.js"', body)
        self.assertIn("script-src 'self' https://cdnjs.cloudflare.com;", head)
        self.assertIn("connect-src 'none'", head)
        self.assertIn("style-src 'self';", head)
        # The games keep theirs.
        self.assertIn("script-src 'self';", get("/games/golf")[2])
        self.assertIn(b'<canvas id="stage"', get("/games/")[1])

    def test_it_holds_no_inline_code_and_no_screensaver_frame(self) -> None:
        html = (GAMES_DIR / "island.html").read_text()
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        self.assertNotIn("<style", html)
        self.assertNotIn("frame.js", html)
        js = (GAMES_DIR / "island.js").read_text()
        # app.js stands in for the screensaver's frame: no clock, no cards.
        self.assertTrue(js.startswith("// BUILT FILE") and (ROOT / "design" / "village" / "app.js").read_text() in js)
        self.assertNotRegex(js, r"""src=["']frame\.js|fr-clock|fr-card""")
        self.assertIn("Frame.scene.append(holder)", js)
        for name, kind in (("island.js", "text/javascript"), ("island.css", "text/css")):
            status, _, head = get("/games/" + name)
            self.assertEqual(status, 200, name)
            self.assertIn(kind, head)

    def test_only_the_tv_app_on_this_machine_gets_it(self) -> None:
        self.assertEqual(get("/games/island", peer="192.168.1.50")[0], 404)
        self.assertEqual(get("/games/island", headers={"X-Forwarded-For": "1.2.3.4"})[0], 404)


class TheButton(unittest.TestCase):
    def test_the_owner_has_it_next_to_games(self) -> None:
        # Since 2026-10-08 both are app tiles in a section of their own, with
        # Ultra scroll, and no longer small buttons under the apps.
        page = remote_page()
        self.assertRegex(page, r'Games</span></button>\s*<!--island--><button[^>]*class="app own"[^>]*id="open-island"[^>]*data-needs="island"')
        self.assertIn(">Island</span></button>", page)
        own = page[page.index('id="own-apps"'):page.index('id="home-chips"')]
        for mark in ('data-go="games"', 'id="open-island"', 'id="open-minecraft"', 'data-go="ultra"', 'id="open-2048"'):
            self.assertIn(mark, own)
        self.assertEqual(own.count('class="app own"'), 5)

    def test_a_guest_has_none(self) -> None:
        self.assertNotIn("open-island", remote_page("living", locked=True))
        with patch.object(server, "ISLAND_PLAYERS", {}):
            self.assertNotIn("open-island", remote_page())

    def test_the_tap_sends_the_press(self) -> None:
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("$('#open-island')?.addEventListener('click', () => openGame('island'));", js)



class TheController(unittest.TestCase):
    """T072: while the island is up, the phone shows its own face."""

    def test_the_island_has_its_own_face(self) -> None:
        html = (ROOT / "web" / "remote.html").read_text()
        self.assertIn('data-face="island"', html)
        self.assertIn('id="island-pad"', html)
        self.assertIn('id="island-today">Today<', html)
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("if (x.game === 'island') return 'island';", js)

    def test_today_sits_outside_the_faces_so_a_read_does_not_close_it(self) -> None:
        html = (ROOT / "web" / "remote.html").read_text()
        self.assertGreater(html.index('id="island-sheet"'), html.index("</main>"))
        self.assertGreater(html.index('id="island-sheet"'), html.index('<nav id="bar"'))



class TheIslandPress(unittest.TestCase):
    """T073, first part: the island's presses are in the closed list."""

    def test_each_of_the_four_shapes_is_taken(self) -> None:
        for good in ({"type": "island", "look": {"turn": 0.4, "tilt": 30, "zoom": 1.5}},
                     {"type": "island", "look": {"turn": -12}},
                     {"type": "island", "fly": "c4"},
                     {"type": "island", "steer": {"x": 0.3, "y": -1}},
                     {"type": "island", "let_go": True}):
            self.assertEqual(tvos.validate(good), good)

    def test_extra_keys_are_dropped(self) -> None:
        self.assertEqual(tvos.validate({"type": "island", "fly": "c4", "url": "https://evil.example"}),
                         {"type": "island", "fly": "c4"})
        self.assertEqual(tvos.validate({"type": "island", "look": {"zoom": 2, "eval": "x"}}),
                         {"type": "island", "look": {"zoom": 2}})

    def test_a_wrong_press_is_refused(self) -> None:
        for bad in ({}, {"look": {}}, {"look": {"turn": "far"}}, {"look": {"zoom": 0}},
                    {"look": {"tilt": 1e9}}, {"look": {"turn": float("nan")}}, {"look": {"turn": True}},
                    {"fly": ""}, {"fly": "../x"}, {"fly": 7}, {"fly": "c" * 40},
                    {"steer": {"x": 2, "y": 0}}, {"steer": {"x": 0}}, {"steer": [0, 1]},
                    {"let_go": False}, {"let_go": 1},
                    {"fly": "c4", "let_go": True}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate({"type": "island", **bad})

    def test_the_record_names_it_with_no_numbers(self) -> None:
        names = activity.press_names([{"type": "island", "look": {"turn": 0.4}},
                                      {"type": "island", "fly": "c4"},
                                      {"type": "island", "steer": {"x": 1, "y": 0}}])
        # The stick comes every 55 ms while a thumb is down, like the
        # pointer, so it is not a press (2026-10-21). The others are.
        self.assertEqual(names, ["island", "island"])


if __name__ == "__main__":
    unittest.main()
