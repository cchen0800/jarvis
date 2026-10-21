"""Chris adds a friend of the island on his phone.

Chris, 2026-10-09: "give me a quick place to add emails (in the jarvis app)
and once i add it there they can login and begin their character". The
remote's Settings posts the address to /island-friends. The server keeps
the friends' list (homectl/island_friends.py) and puts the address on the
Google gate's list. A friend is on the friends' list before the gate's
list and leaves the gate's list first, because anyone on the gate's list
who is not a known guest is an owner of the house.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
from homectl import island_friends, island_store

FIRST = "avivbrook@gmail.com"
NEW = "new.friend@example.org"
TOKEN = "t" * 32


class TheList(unittest.TestCase):
    def setUp(self) -> None:
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file, self.gate = Path(d.name) / "island-friends.txt", Path(d.name) / "emails.txt"
        self.gate.write_text(f"{CHRIS}\n{AARON}\n{FIRST}\n")
        self.friends = island_friends.Friends(self.file, gate=self.gate, first=frozenset({FIRST}))
        self.house = frozenset({CHRIS, AARON, FIRST})

    def gated(self) -> list[str]:
        return self.gate.read_text().split()

    def test_an_added_friend_is_on_both_lists(self):
        self.assertEqual(self.friends.add(" New.Friend@Example.org ", self.house), NEW)
        self.assertEqual(self.friends.emails(), {FIRST, NEW})
        self.assertEqual(self.gated(), [CHRIS, AARON, FIRST, NEW])
        self.assertEqual(self.friends.listing(), [{"email": FIRST, "fixed": True}, {"email": NEW, "fixed": False}])

    def test_the_friends_list_is_written_before_the_gates_list(self):
        seen = []
        real = self.friends._gate
        self.friends._gate = lambda change: (seen.append(NEW in (self.friends.emails() or ())), real(change))
        self.friends.add(NEW, self.house)
        self.assertEqual(seen, [True], "the gate let a friend in before the server knew the friend")
        self.friends._gate = real
        seen.clear()
        real_write = island_friends._write_list
        def watch(path, emails):
            if path == self.file:
                seen.append(NEW in self.gated())
            return real_write(path, emails)
        with patch.object(island_friends, "_write_list", watch):
            self.friends.remove(NEW)
        self.assertEqual(seen, [False], "a removed friend was still on the gate's list when the server forgot them")

    def test_the_friends_list_is_whole_or_untouched(self):
        # Written in place, the file was empty for a moment, and every friend
        # on the gate's list read as an owner in that moment.
        self.friends.add(NEW, self.house)
        with patch.object(island_friends.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.friends.remove(NEW)
        self.assertEqual(self.file.read_text(), NEW + "\n", "a failed write must leave the old list")
        self.assertEqual([p.name for p in self.file.parent.iterdir() if p.name.endswith(".tmp")], [])

    def test_the_gates_list_is_changed_in_place(self):
        before = os.stat(self.gate).st_ino
        self.friends.add(NEW, self.house)
        self.friends.remove(NEW)
        self.assertEqual(os.stat(self.gate).st_ino, before, "oauth2-proxy watches the file it opened")
        self.assertEqual(self.gated(), [CHRIS, AARON, FIRST])
        self.assertEqual(self.gate.read_text()[-1], "\n")

    def test_twice_is_once(self):
        self.friends.add(NEW, self.house)
        self.friends.add(NEW, self.house | {NEW})
        self.assertEqual(self.gated().count(NEW), 1)
        self.assertEqual(self.file.read_text(), NEW + "\n")

    def test_what_it_refuses(self):
        for bad in ("", "nobody", "a@b", "two words@example.org", "x@example.org\ny@example.org", "<b>@example.org", None, 7):
            with self.assertRaises(island_friends.Refused, msg=repr(bad)):
                self.friends.add(bad, self.house)
        # Someone the gate lets in already is an owner or a guest of the house.
        for inside in (CHRIS, AARON):
            with self.assertRaises(island_friends.Refused):
                self.friends.add(inside, self.house)
        with self.assertRaises(island_friends.Refused):
            self.friends.remove(FIRST)            # written in the code
        with self.assertRaises(island_friends.Refused):
            self.friends.remove(CHRIS)            # not a friend: never off the gate's list this way
        self.assertEqual(self.gated(), [CHRIS, AARON, FIRST])
        self.assertFalse(self.file.exists())

    def test_a_full_island_takes_no_more(self):
        with patch.object(island_friends, "MOST", 2):
            self.friends.add(NEW, self.house)
            with self.assertRaises(island_friends.Refused):
                self.friends.add("third@example.org", self.house)

    def test_a_list_that_cannot_be_read_is_none(self):
        self.friends.add(NEW, self.house)
        self.file.write_text("not an address\n")
        self.assertIsNone(island_friends.Friends(self.file, first=frozenset({FIRST})).emails())
        self.file.write_bytes(b"\xff\xfe\x00")
        self.assertIsNone(island_friends.Friends(self.file, first=frozenset({FIRST})).emails())
        with self.assertRaises(island_friends.Refused):
            island_friends.Friends(self.file, gate=self.gate).add("x@example.org", self.house)

    def test_the_list_lives_beside_the_gates_list(self):
        with patch.object(island_friends.devmode, "ACTIVE", False):
            self.assertEqual(island_friends.default_file("/x/hosting/oauth2-proxy/emails.txt"),
                             Path("/x/hosting/oauth2-proxy/island-friends.txt"))


class ThePhone(unittest.TestCase):
    def setUp(self) -> None:
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.gate = Path(d.name) / "emails.txt"
        self.gate.write_text(f"{CHRIS}\n{AARON}\n{FIRST}\n")
        self.friends = island_friends.Friends(Path(d.name) / "island-friends.txt", gate=self.gate, first=frozenset({FIRST}))
        gate = lambda: frozenset(self.gate.read_text().split())
        for p in (patch.object(server, "sso_emails", gate), patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "ISLAND_FRIENDS", self.friends),
                  patch.object(server, "ISLAND_STORE", island_store.Store(Path(d.name) / "island.json"))):
            p.start()
            self.addCleanup(p.stop)

    def post(self, body, who=CHRIS, headers=None):
        status, _, out = ask("/island-friends", who, body, headers)
        return status, json.loads(out)

    def test_chris_adds_a_friend_and_the_friend_starts_a_smiski(self):
        status, _, out = ask("/island/state", NEW)
        self.assertEqual(status, 401, "a stranger got in")
        status, v = self.post({"email": NEW})
        self.assertEqual(status, 200, v)
        self.assertIn({"email": NEW, "fixed": False}, v["friends"])
        self.assertEqual(server.sso_role(NEW), server.ISLAND_GUEST)
        status, _, out = ask("/island/act", NEW, {"action": "start", "name": "Nova", "house": 4})
        self.assertEqual(status, 200, out[:200])
        self.assertEqual(json.loads(out)["smiski"]["name"], "Nova")
        status, _, _ = ask("/state", NEW)
        self.assertEqual(status, 401, "a friend reached the house")
        status, _, out = ask("/island-friends", CHRIS)
        self.assertEqual([f["email"] for f in json.loads(out)["friends"]], [FIRST, NEW])

    def test_chris_removes_a_friend(self):
        self.post({"email": NEW})
        status, v = self.post({"email": NEW, "remove": True})
        self.assertEqual(status, 200, v)
        self.assertEqual([f["email"] for f in v["friends"]], [FIRST])
        self.assertNotIn(NEW, self.gate.read_text())
        self.assertIsNone(server.sso_role(NEW))

    def test_only_chris_keeps_the_list(self):
        for who in (FIRST, AARON, "someone@example.org"):
            status, _, _ = ask("/island-friends", who)
            self.assertEqual(status, 401, who)
            status, _ = self.post({"email": NEW}, who)
            self.assertIn(status, (401, 403), who)
        self.assertNotIn(NEW, self.gate.read_text())

    def test_another_site_cannot_add_a_friend(self):
        status, v = self.post({"email": NEW}, headers={"X-Jarvis-Remote": ""})
        self.assertEqual(status, 403)
        self.assertNotIn(NEW, self.gate.read_text())

    def test_a_refusal_says_why(self):
        for body in ({"email": "nope"}, {"email": AARON}, {"email": FIRST, "remove": True}):
            status, v = self.post(body)
            self.assertNotEqual(status, 200, body)
            self.assertFalse(v["ok"])
            self.assertTrue(v.get("error"), body)

    def test_a_broken_list_lets_no_owner_in_by_the_door(self):
        self.post({"email": NEW})
        self.friends.path.write_text("not an address\n")
        self.friends._seen = None
        self.assertIsNone(server.sso_role(CHRIS))
        self.assertIsNone(server.sso_role(NEW), "a friend was read as an owner")
        self.assertEqual(server.sso_role(AARON), server.LIVING_ROOM_REMOTE)
        status, _, _ = ask("/state", NEW)
        self.assertEqual(status, 401)

    def test_the_place_is_on_chriss_remote_only(self):
        status, _, out = ask("/remote", CHRIS)
        self.assertEqual(status, 200)
        self.assertIn(b'id="friend-form"', out)
        status, _, out = ask("/", AARON)
        if status == 302:
            status, _, out = ask("/living-room/", AARON)
        self.assertEqual(status, 200)
        self.assertNotIn(b"friend-form", out)
        self.assertNotIn(b"Island friends", out)


if __name__ == "__main__":
    unittest.main()
