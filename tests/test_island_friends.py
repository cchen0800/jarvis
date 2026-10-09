"""Friends play Smiski Island and reach nothing else.

Chris, 2026-10-09: "let them play as me for now". A friend is on the Google
gate's own list, so the server must know him as an island friend before it
asks whether he is an owner. He gets the island's pages with no token in
them, plays as the owner, and every other page and route of the house
refuses him.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
from homectl import island_store

FRIEND = "avivbrook@gmail.com"
TOKEN = "t" * 32

# A sample of the house: pages that carry the token, both rooms, the camera,
# money, the TV and the living room's door.
HOUSE = ("/", "/app", "/remote", "/living-room/", "/livingroom", "/os", "/tv", "/mic",
         "/state", "/cam", "/cam/snap.jpg", "/finances", "/wallpapers", "/feeder",
         "/living-room/api/status", "/tv/state", "/whoami", "/presets")
PRESSES = (("/lights", {"room": "bedroom", "on": True}), ("/tv", {"action": "status"}),
           ("/living-tv", {"action": "on"}), ("/feeder", {"portions": 1}),
           ("/living-room/api/actions", {"actions": [{"type": "home"}]}))


class Friends(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON, FRIEND})),
                  patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "ISLAND_STORE", island_store.Store(Path(self.files.name) / "island.json"))):
            p.start()
            self.addCleanup(p.stop)

    def test_the_two_friends_are_named(self):
        for who in ("avivbrook@gmail.com", "KianaeCourtney@gmail.com "):
            self.assertEqual(server.sso_role(who), server.ISLAND_GUEST, who)
        self.assertEqual(server.sso_role(CHRIS), server.OWNER)

    def test_a_friend_plays_as_the_owner(self):
        status, _, out = ask("/island/state", FRIEND)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(out)["player"], "owner")
        status, _, out = ask("/island/act", FRIEND, {"action": "start", "name": "Bo", "house": 3})
        self.assertEqual(status, 200, out[:200])

    def test_the_island_pages_open_with_no_token_in_them(self):
        for path in ("/island/play", "/island"):
            status, _, out = ask(path, FRIEND)
            self.assertEqual(status, 200, path)
            self.assertNotIn(TOKEN.encode(), out, path)
        status, _, out = ask("/island/play", FRIEND)
        self.assertIn(b'<meta name="island-token" content="">', out)
        status, _, out = ask("/island/play", CHRIS)
        self.assertIn(TOKEN.encode(), out, "the owner's page lost its token")

    def test_the_island_files_load(self):
        for path in ("/games/island.js", "/games/island.css"):
            status, _, _ = ask(path, FRIEND)
            self.assertEqual(status, 200, path)

    def test_the_house_refuses_a_friend(self):
        for path in HOUSE:
            status, _, out = ask(path, FRIEND)
            self.assertIn(status, (401, 403, 404), path)
            self.assertNotIn(TOKEN.encode(), out, path)
        for path, body in PRESSES:
            status, _, out = ask(path, FRIEND, body)
            self.assertIn(status, (401, 403, 404), path)

    def test_a_friend_is_not_a_living_room_guest(self):
        self.assertNotIn(server.ISLAND_GUEST, server.GUEST_ROLES)
        self.assertFalse(server.page_allowed("127.0.0.1", "", True, FRIEND))
        self.assertFalse(server.api_allowed("/state", "127.0.0.1", "", True, FRIEND))
        self.assertTrue(server.api_allowed("/island/act", "127.0.0.1", "", True, FRIEND))

    def test_aaron_still_has_no_island(self):
        status, _, _ = ask("/island/state", AARON)
        self.assertEqual(status, 401)
        status, _, _ = ask("/island/play", AARON)
        self.assertNotEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
