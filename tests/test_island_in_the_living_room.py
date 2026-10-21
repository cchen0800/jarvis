"""Smiski Island on the living room TV too.

Chris, 2026-10-07: "Deploy again for both." The P3 serves the same page and
keeps the same door (livingroom/server.mjs, livingroom/test/island.test.mjs).
This machine holds the saved island, so it sends the P3 the island's state
as one more press, and it is the one that turns away what a phone may not
send: the state itself, and any island press from a person the island is
not open to.
"""
from __future__ import annotations

import json
import unittest
from datetime import datetime
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import island as island_mod, island_store, tvos
from homectl import livingroom_gateway as gw
from tests.test_aaron_has_the_living_room_remote import AARON, ask
from tests.test_island_app import remote_page

OPEN = {"type": "game", "id": "island"}
LOOK = {"type": "island", "look": {"turn": 4}}
STATE = {"type": "island", "state": {"day": 1}}


class Inline:
    """threading.Thread that runs its work at once, so a test can read it."""

    def __init__(self, target, daemon=None):
        self.target = target

    def start(self) -> None:
        self.target()


class Backend:
    """The P3 behind the gateway: it takes every press and keeps the bodies."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, dict]] = []

    def request(self, path, method, body):
        self.seen.append((path, json.loads(body) if body else {}))
        return 200, b'{"ok":true}', "application/json", None


class WhatTheDoorTakes(unittest.TestCase):
    def test_the_state_comes_from_this_machine_only(self) -> None:
        for player in (True, False):
            self.assertIn("Mini", server._island_refused([STATE], player))
            self.assertIn("Mini", server._island_refused(json.dumps({"actions": [STATE, LOOK]}).encode(), player))

    def test_the_island_is_the_players(self) -> None:
        self.assertIsNone(server._island_refused([OPEN, LOOK], True))
        for press in (OPEN, LOOK, {"type": "island", "let_go": True}):
            self.assertIn("not open to you", server._island_refused([press], False))

    def test_every_other_press_goes_as_before(self) -> None:
        for press in ({"type": "home"}, {"type": "game", "id": "golf"}, {"type": "key", "key": "up"}):
            self.assertIsNone(server._island_refused([press], False))

    def test_a_press_this_door_cannot_read_is_turned_away(self) -> None:
        # Python cannot read a bad UTF-8 byte; Node reads it as U+FFFD and
        # parses the rest. Passing it on let a guest open the island by hand.
        sneaky = b'{"actions":[{"type":"game","id":"island"}],"pad":"\xff"}'
        for body in (b"not json", sneaky, b'[1, 2]'):
            for player in (True, False):
                self.assertTrue(server._island_refused(body, player), body)

    def test_a_guest_cannot_open_it_by_hand(self) -> None:
        p3 = Backend()
        with patch.object(gw.Gateway, "from_file", return_value=p3), \
                patch.object(server, "_living_watch", return_value=None), \
                patch.object(server, "_living_tv_follow", return_value=False):
            status, _, out = ask("/living-room/api/actions", body={"actions": [OPEN]})
            self.assertEqual(status, 403)
            self.assertIn("not open to you", json.loads(out)["error"])
            self.assertEqual(ask("/living-room/api/actions", body={"actions": [{"type": "home"}]})[0], 200)
        self.assertEqual([body["actions"] for _, body in p3.seen], [[{"type": "home"}]])

    def test_the_wifi_line_holds_the_same_rules(self) -> None:
        p3 = Backend()
        with patch.object(gw.Gateway, "from_file", return_value=p3), \
                patch.object(server, "_living_watch", return_value=None), \
                patch.object(server, "_living_after"):
            self.assertEqual(server._rtc_run_living("living", [OPEN])[0], 403)
            self.assertEqual(server._rtc_run_living("living", [{"type": "home"}])[0], 200)
            self.assertEqual(server._rtc_run("living", [STATE])[0], 403)
            self.assertEqual(server._rtc_run("living", [OPEN])[0], 200)
        self.assertEqual([body["actions"] for _, body in p3.seen], [[{"type": "home"}], [OPEN]])


class TheSavedIsland(unittest.TestCase):
    def test_opening_it_sends_the_saved_island(self) -> None:
        p3 = Backend()
        with patch.object(gw.Gateway, "from_file", return_value=p3), \
                patch.object(server.threading, "Thread", Inline), \
                patch.object(server.devmode, "_REAL", {"tv"}), \
                patch.object(server, "_living_tv_follow", return_value=False):
            server._living_after(json.dumps({"actions": [OPEN]}).encode())
            server._living_after([{"type": "game", "id": "golf"}])
        self.assertEqual(len(p3.seen), 1)
        path, body = p3.seen[0]
        self.assertEqual(path, gw.PREFIX + "/api/actions")
        (press,) = body["actions"]
        self.assertEqual(press["type"], "island")
        self.assertIsInstance(press["state"], dict)
        # Small enough for the P3's door (32 KB) and its gateway.
        self.assertLess(len(json.dumps(press)), 32768)

    def test_a_change_on_the_phone_page_reaches_the_living_room(self) -> None:
        now = datetime(2026, 10, 7, 9, 0, tzinfo=island_store.LA)
        isl = island_mod.new(int(now.timestamp()), now)
        p3 = Backend()
        with patch.object(gw.Gateway, "from_file", return_value=p3), \
                patch.object(server.threading, "Thread", Inline), \
                patch.object(server.devmode, "_REAL", {"tv"}):
            server._living_island_push(isl, now)
        self.assertEqual(p3.seen[0][1]["actions"][0]["state"], json.loads(json.dumps(island_mod.tv(isl, now))))

    def test_a_dev_run_keeps_its_island_off_the_real_living_room(self) -> None:
        # The Mini has the gateway file, so a test or a dev run there would
        # put the dev island on the real living room TV.
        now = datetime(2026, 10, 7, 9, 0, tzinfo=island_store.LA)
        isl = island_mod.new(int(now.timestamp()), now)
        p3 = Backend()
        with patch.object(gw.Gateway, "from_file", return_value=p3), \
                patch.object(server.threading, "Thread", Inline):
            server._living_island_push(isl, now)
            server._living_after([OPEN])
        self.assertEqual(p3.seen, [])

    def test_no_living_room_set_up_sends_nothing(self) -> None:
        with patch.object(gw.Gateway, "from_file", return_value=None), \
                patch.object(server.threading, "Thread", Inline):
            server._living_island_push()


class TheButton(unittest.TestCase):
    def test_it_shows_in_a_room_that_has_the_island(self) -> None:
        page = remote_page()
        self.assertRegex(page, r'<!--island--><button[^>]*id="open-island"[^>]*data-needs="island"')
        self.assertNotIn('data-only="bedroom">Island', page)
        self.assertIn("island", tvos.FEATURES)

    def test_a_guest_still_has_none(self) -> None:
        self.assertNotIn("open-island", remote_page("living", locked=True))
