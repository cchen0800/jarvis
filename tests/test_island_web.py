"""Smiski Island on a phone or a computer, away from the TV (/island/play).

Chris, 2026-10-08: "i want to see and interact with the island on the
website". The TV's island page, for a player, through the public door
(island.leveragedxlabs.com sends "/" there to "/island", and its Caddy block
passes only paths that start with /island or /games/island). The page reads
the saved island itself and takes its own stick, Do and keys (design/village/
app.js, web mode). A guest and a stranger get nothing, and the TV's games
stay the TV's.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
from tests.test_the_games_on_the_living_room_tv import get
import server

ROOT = Path(server.config.APP_DIR)
STRANGER = "someone@example.org"


class Door(unittest.TestCase):
    def setUp(self) -> None:
        p = patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON}))
        p.start()
        self.addCleanup(p.stop)


class ThePage(Door):
    def test_the_owner_gets_the_island_with_the_player_named(self) -> None:
        status, head, body = ask("/island/play", CHRIS)
        self.assertEqual(status, 200)
        page = body.decode()
        self.assertIn('src="/games/island.js"', page)
        self.assertIn('href="/games/island.css"', page)
        self.assertIn('<meta name="island-who" content="owner">', page)
        self.assertIn('<meta name="island-token" content="', page)
        self.assertIn("user-scalable=no", page)
        self.assertEqual(head["cache-control"], "no-store")

    def test_its_rules_let_it_read_this_server_and_nothing_else(self) -> None:
        csp = ask("/island/play", CHRIS)[1]["content-security-policy"]
        self.assertIn("connect-src 'self';", csp)
        self.assertIn("script-src 'self' https://cdnjs.cloudflare.com;", csp)
        self.assertIn("style-src 'self';", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        # The TV's page keeps its own rules: it talks to nothing.
        self.assertIn("connect-src 'none'", get("/games/island")[2])

    def test_a_guest_and_a_stranger_get_nothing(self) -> None:
        self.assertEqual(ask("/island/play", AARON)[0], 403)
        self.assertNotEqual(ask("/island/play", STRANGER)[0], 200)
        with patch.object(server, "ISLAND_PLAYERS", {}):
            self.assertEqual(ask("/island/play", CHRIS)[0], 403)

    def test_this_machine_gets_it_too(self) -> None:
        status, body, _ = get("/island/play")
        self.assertEqual(status, 200)
        self.assertIn(b'<meta name="island-who" content="owner">', body)


class ItsFiles(Door):
    def test_a_player_gets_the_island_script_and_style_through_the_door(self) -> None:
        for name, kind in (("island.js", "text/javascript"), ("island.css", "text/css")):
            status, head, _ = ask("/games/" + name, CHRIS)
            self.assertEqual(status, 200, name)
            self.assertIn(kind, head["content-type"])

    def test_the_rest_stays_the_tvs(self) -> None:
        # The TV's island page and the TV's games are not for the door, even
        # for the owner, and a guest gets no island file at all.
        for path in ("/games/island", "/games/golf", "/games/", "/games/golf.js", "/games/boot.js"):
            self.assertEqual(ask(path, CHRIS)[0], 404, path)
        for path in ("/games/island.js", "/games/island.css"):
            self.assertEqual(ask(path, AARON)[0], 404, path)
            self.assertEqual(ask(path, STRANGER)[0], 404, path)


class WhatItReads(Door):
    def test_a_player_reads_the_saved_island_through_the_door(self) -> None:
        # The page asks GET /island/tv for the Smiskis it draws and walks.
        status, _, body = ask("/island/tv", CHRIS)
        self.assertEqual(status, 200)
        self.assertIsInstance(json.loads(body)["smiskis"], list)
        for who in (AARON, STRANGER):
            self.assertIn(ask("/island/tv", who)[0], (401, 403), who)


class TheHands(unittest.TestCase):
    def test_the_web_page_has_its_own_stick_do_keys_and_today(self) -> None:
        app = (ROOT / "design" / "village" / "app.js").read_text()
        self.assertIn("location.pathname === '/island/play'", app)
        for part in ("iw-stick", "iw-do", "iw-today", "fetch('/island/tv'", "'steer'", "'let_go'", "'press'", "ArrowUp"):
            self.assertIn(part, app)
        built = (ROOT / "livingroom" / "public" / "games" / "island.js").read_text()
        self.assertIn(app, built)
        self.assertIn(".iw-stick", (ROOT / "livingroom" / "public" / "games" / "island.css").read_text())

    def test_every_path_the_page_asks_for_starts_with_island(self) -> None:
        # island.leveragedxlabs.com passes only "/", /island* and /games/island*.
        app = (ROOT / "design" / "village" / "app.js").read_text()
        import re
        for path in re.findall(r"""['"`](/[a-z][^'"`?]*)""", app):
            self.assertTrue(path.startswith(("/island", "/games/island")), path)


if __name__ == "__main__":
    unittest.main()
