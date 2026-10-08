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

import gzip
import json
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
from tests.test_the_games_on_the_living_room_tv import get
import server
from homectl import island_live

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


class OneSmiskiOnEveryScreen(Door):
    """Chris, 2026-10-08: "When I load it up on my computer and my phone and I
    move [on] my phone, it's two different states. They need to be the same
    state." The page that walks a Smiski sends where it stands; every page
    hears it (homectl/island_live.py)."""

    def setUp(self) -> None:
        super().setUp()
        island_live.forget()
        self.addCleanup(island_live.forget)

    def report(self, **more) -> dict:
        return {"x": 3.5, "z": -2.25, "aim": 1.2, "vx": 1.5, "vz": 0, "go": True, "p": 0,
                "c": "phone1", "state": "out", "to": "j3", **more}

    def test_a_report_from_one_page_reaches_every_page(self) -> None:
        status, _, body = ask("/island/at", CHRIS, self.report())
        self.assertEqual(status, 200, body)
        seq = json.loads(body)["seq"]
        status, _, body = ask(f"/island/live?after={seq - 1}", CHRIS)
        self.assertEqual(status, 200)
        got = json.loads(body)
        self.assertEqual(got["seq"], seq)
        me = got["at"]["owner"]
        self.assertEqual((me["x"], me["z"], me["go"], me["c"], me["state"], me["to"]), (3.5, -2.25, True, "phone1", "out", "j3"))
        self.assertGreaterEqual(me["age"], 0)

    def test_the_server_names_the_player_and_a_guest_or_a_stranger_sends_nothing(self) -> None:
        self.assertEqual(ask("/island/at", CHRIS, self.report(player="someone"))[0], 200)
        self.assertEqual(list(json.loads(ask("/island/live", CHRIS)[2])["at"]), ["owner"])
        for who in (AARON, STRANGER):
            self.assertIn(ask("/island/at", who, self.report())[0], (401, 403), who)
            self.assertIn(ask("/island/live", who)[0], (401, 403), who)
        # Another site's page cannot post with the Google cookie.
        self.assertEqual(ask("/island/at", CHRIS, self.report(), headers={"X-Jarvis-Remote": "0"})[0], 403)

    def test_a_place_off_the_island_or_not_a_number_is_refused(self) -> None:
        for bad in ({"x": "3"}, {"x": float("nan")}, {"z": 1e6}, {"vx": 500}, {"c": "a b"}, {"p": -1}, {"state": 5}):
            self.assertEqual(ask("/island/at", CHRIS, self.report(**bad))[0], 400, bad)
        self.assertEqual(json.loads(ask("/island/live", CHRIS)[2])["at"], {})

    def test_a_page_waits_for_news_and_hears_it_at_once(self) -> None:
        seq = json.loads(ask("/island/live", CHRIS)[2])["seq"]
        t = time.monotonic()
        self.assertEqual(json.loads(ask(f"/island/live?after={seq}&wait=0.3", CHRIS)[2])["seq"], seq)
        self.assertGreaterEqual(time.monotonic() - t, 0.25)   # nothing new: it waited
        got = {}
        waiter = threading.Thread(target=lambda: got.update(json.loads(ask(f"/island/live?after={seq}&wait=10", CHRIS)[2])))
        waiter.start()
        time.sleep(0.1)
        t = time.monotonic()
        ask("/island/at", CHRIS, self.report(x=7))
        waiter.join(5)
        self.assertLess(time.monotonic() - t, 1.0)   # the news woke it
        self.assertEqual(got["at"]["owner"]["x"], 7)
        # A count from before a restart answers at once.
        t = time.monotonic()
        ask(f"/island/live?after={seq + 999}&wait=10", CHRIS)
        self.assertLess(time.monotonic() - t, 1.0)


class TheScriptLoadsOnce(Door):
    def test_a_second_visit_gets_not_changed_and_the_first_gets_it_gzipped(self) -> None:
        status, head, body = ask("/games/island.js", CHRIS, headers={"Accept-Encoding": "gzip, br"})
        self.assertEqual(status, 200)
        self.assertEqual(head["content-encoding"], "gzip")
        file = ROOT / "livingroom" / "public" / "games" / "island.js"
        self.assertEqual(gzip.decompress(body), file.read_bytes())
        self.assertIn("no-cache", head["cache-control"])
        tag = head["etag"]
        for sent in (tag, "W/" + tag, '"old", ' + tag):
            status, head, body = ask("/games/island.js", CHRIS, headers={"If-None-Match": sent})
            self.assertEqual((status, body), (304, b""), sent)
        self.assertEqual(ask("/games/island.js", CHRIS, headers={"If-None-Match": '"old"'})[0], 200)


class TheHands(unittest.TestCase):
    def test_the_web_page_has_its_own_stick_do_keys_and_today(self) -> None:
        app = (ROOT / "design" / "village" / "app.js").read_text()
        self.assertIn("location.pathname === '/island/play'", app)
        for part in ("iw-stick", "iw-do", "iw-today", "fetch('/island/tv'", "'steer'", "'let_go'", "'press'", "ArrowUp",
                     "fetch('/island/at'", "/island/live?after=", "'X-Jarvis-Remote': '1'", "life.put(", "Frame.onShape"):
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
