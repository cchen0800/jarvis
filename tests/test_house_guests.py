"""Friends staying over get the living room remote and a welcome tour.

Chris, 2026-11-20: "i have friends that are staying over and i want to give
them access to jarvis on the p3 in the living room ... they create an
account with their gmail and then they get access to everything in the
living room." Chris adds a Gmail address in Settings (POST /house-guests).
The friend signs in with Google, sees web/welcome.html once, and then has
Aaron's remote: the living room only.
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
from homectl import house_guests, island_friends

GUEST = "pal.sleepover@gmail.com"
FRIEND = "avivbrook@gmail.com"


class TheList(unittest.TestCase):
    def setUp(self) -> None:
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.gate = self.dir / "emails.txt"
        self.gate.write_text(f"{CHRIS}\n{AARON}\n")
        self.guests = house_guests.Guests(self.dir / "house-guests.txt", gate=self.gate,
                                          seen=self.dir / "welcomed.json")
        self.house = frozenset({CHRIS, AARON})

    def test_an_added_guest_is_on_both_lists(self):
        self.assertEqual(self.guests.add(" Pal.Sleepover@Gmail.com ", self.house), GUEST)
        self.assertEqual(self.guests.emails(), {GUEST})
        self.assertEqual(self.gate.read_text().split(), [CHRIS, AARON, GUEST])

    def test_the_guest_list_is_written_before_the_gates_list(self):
        seen = []
        real = self.guests._gate
        self.guests._gate = lambda change: (seen.append(GUEST in (self.guests.emails() or ())), real(change))
        self.guests.add(GUEST, self.house)
        self.assertEqual(seen, [True], "the gate let a guest in before the server knew the guest")

    def test_removal_leaves_the_gate_first(self):
        self.guests.add(GUEST, self.house)
        seen = []
        real = self.guests._gate
        self.guests._gate = lambda change: (seen.append(GUEST in (self.guests.emails() or ())), real(change))
        self.guests.remove(GUEST)
        self.assertEqual(seen, [True], "the guest left the server's list while still on the gate's")
        self.assertNotIn(GUEST, self.gate.read_text())
        self.assertEqual(self.guests.emails(), frozenset())

    def test_what_it_refuses(self):
        for bad in ("nope", "", CHRIS, AARON):
            with self.assertRaises(house_guests.Refused, msg=bad):
                self.guests.add(bad, self.house)
        with self.assertRaises(house_guests.Refused):
            self.guests.remove(GUEST)
        self.assertEqual(self.gate.read_text().split(), [CHRIS, AARON])

    def test_a_list_that_cannot_be_read_is_none(self):
        self.guests.path.write_text("not an address\n")
        self.assertIsNone(self.guests.emails())

    def test_the_tour_is_remembered_and_forgotten(self):
        self.guests.add(GUEST, self.house)
        self.assertFalse(self.guests.welcomed(GUEST))
        self.guests.mark_welcomed(GUEST)
        self.assertTrue(self.guests.welcomed(GUEST))
        self.guests.mark_welcomed(CHRIS)
        self.assertFalse(self.guests.welcomed(CHRIS), "only a guest is written down")
        self.guests.remove(GUEST)
        self.assertFalse(self.guests.welcomed(GUEST))

    def test_the_list_lives_beside_the_gates_list(self):
        with patch.object(house_guests.devmode, "ACTIVE", False):
            self.assertEqual(house_guests.default_file(str(self.gate)), self.dir / "house-guests.txt")


class TheDoor(unittest.TestCase):
    def setUp(self) -> None:
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.gate = Path(d.name) / "emails.txt"
        self.gate.write_text(f"{CHRIS}\n{AARON}\n{FRIEND}\n")
        self.guests = house_guests.Guests(Path(d.name) / "house-guests.txt", gate=self.gate,
                                          seen=Path(d.name) / "welcomed.json")
        friends = island_friends.Friends(Path(d.name) / "island-friends.txt", gate=self.gate,
                                         first=frozenset({FRIEND}))
        gate = lambda: frozenset(self.gate.read_text().split())
        for p in (patch.object(server, "sso_emails", gate),
                  patch.object(server, "HOUSE_GUESTS", self.guests),
                  patch.object(server, "ISLAND_FRIENDS", friends)):
            p.start()
            self.addCleanup(p.stop)

    def post(self, body, who=CHRIS, headers=None):
        status, _, out = ask("/house-guests", who, body, headers)
        return status, json.loads(out)

    def test_chris_adds_a_guest_who_gets_the_living_room_only(self):
        self.assertIsNone(server.sso_role(GUEST))
        status, v = self.post({"email": GUEST})
        self.assertEqual(status, 200, v)
        self.assertEqual(v["guests"], [{"email": GUEST, "welcomed": False}])
        self.assertEqual(server.sso_role(GUEST), server.LIVING_ROOM_REMOTE)
        for path in ("/state", "/tv/state", "/cam/snap.jpg", "/house-guests", "/island/state"):
            status, _, _ = ask(path, GUEST)
            self.assertEqual(status, 401, path)

    def test_the_first_visit_is_the_tour_then_the_remote(self):
        self.post({"email": GUEST})
        status, headers, _ = ask("/", GUEST)
        self.assertEqual((status, headers.get("location")), (302, "/welcome"))
        status, _, out = ask("/welcome", GUEST)
        self.assertEqual(status, 200)
        self.assertIn(b"Your phone is the remote", out)
        status, _, out = ask("/welcome/done", GUEST, {})
        self.assertEqual(status, 200, out)
        status, headers, _ = ask("/", GUEST)
        self.assertEqual((status, headers.get("location")), (302, "/living-room/"))
        status, _, out = ask("/living-room/", GUEST)
        self.assertEqual(status, 200)
        self.assertIn(b'href="/welcome"', out, "no way to see the tour again")
        self.assertNotIn(b"guest-form", out)

    def test_aaron_never_sees_the_tour(self):
        status, headers, _ = ask("/", AARON)
        self.assertEqual((status, headers.get("location")), (302, "/living-room/"))

    def test_only_chris_keeps_the_list(self):
        self.post({"email": GUEST})
        for who in (GUEST, AARON, FRIEND, "someone@example.org"):
            status, _ = self.post({"email": "another@gmail.com"}, who)
            self.assertIn(status, (401, 403), who)
        self.assertNotIn("another@gmail.com", self.gate.read_text())

    def test_another_site_cannot_add_a_guest(self):
        status, _ = self.post({"email": GUEST}, headers={"X-Jarvis-Remote": ""})
        self.assertEqual(status, 403)
        self.assertNotIn(GUEST, self.gate.read_text())

    def test_an_island_friend_cannot_be_made_a_guest(self):
        status, v = self.post({"email": FRIEND})
        self.assertNotEqual(status, 200)
        self.assertTrue(v.get("error"))
        self.assertEqual(server.sso_role(FRIEND), server.ISLAND_GUEST)

    def test_a_broken_list_lets_no_owner_in_by_the_door(self):
        self.post({"email": GUEST})
        self.guests.path.write_text("not an address\n")
        self.guests._read = None
        self.assertIsNone(server.sso_role(CHRIS))
        self.assertIsNone(server.sso_role(GUEST), "a guest was read as an owner")
        self.assertEqual(server.sso_role(AARON), server.LIVING_ROOM_REMOTE)

    def test_the_list_is_on_chriss_remote_only(self):
        status, _, out = ask("/remote", CHRIS)
        self.assertEqual(status, 200)
        self.assertIn(b'id="guest-form"', out)
        self.assertNotIn(b'href="/welcome"', out)


if __name__ == "__main__":
    unittest.main()
