"""M002: a gift. A player gives a friend a thing from the Closet, and the friend finds it
in the next morning's news and in their own Closet."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at
from tests.test_island_meet import island_of, play_day, news
from tests.test_island_door import here, CHRIS, AARON, TOKEN, MORNING
import server
from homectl import island, island_store


def with_a_thing(isl: dict, who: str = "p0") -> tuple[dict, str]:
    """`who` rolls once and wears what it got. Answers the island and the thing's id."""
    isl = island.act(isl, who, {"action": "roll"}, at(10))
    item = isl["players"][who]["last"]["item"]
    isl = island.act(isl, who, {"action": "wear", "item": item}, at(10))
    return isl, item


def gift(isl: dict, who: str, to: str, item: str, now=None) -> dict:
    return island.act(isl, who, {"action": "gift", "to": to, "item": item}, now or at(11))


def next_morning(isl: dict, day: int = 9) -> dict:
    """Both players play October `day`; the night runs; it is 09:00 the morning after."""
    for who in ("p0", "p1"):
        play_day(isl, who, day)
    island.catch_up(isl, at(9, day=day + 1))
    return isl


class Gifts(unittest.TestCase):
    def test_a_gift_leaves_your_closet_and_comes_off(self):
        isl, item = with_a_thing(island_of(2))
        isl = gift(isl, "p0", "p1", item)
        p0 = isl["players"]["p0"]
        self.assertNotIn(item, p0["closet"])
        self.assertNotIn(item, p0["wear"])
        self.assertNotIn(item, isl["players"]["p1"]["closet"], "the friend finds it in the morning, not now")
        self.assertEqual(island.view(isl, "p0", at(11))["gave"], {"to": "p1", "item": item})

    def test_the_friend_finds_it_the_next_morning(self):
        isl, item = with_a_thing(island_of(2))
        isl = gift(isl, "p0", "p1", item)
        isl = next_morning(isl)
        p1 = isl["players"]["p1"]
        self.assertIn(item, p1["closet"])
        name = island.items()["by"][item]["name"]
        card = news(isl, "p1")
        self.assertEqual(card["gifts"], [f"A parcel from Pip: {name}."])
        self.assertTrue(card["text"], "the day's own news is still there")
        self.assertNotIn("gifts", news(isl, "p0"))
        self.assertIsNone(island.view(isl, "p0", at(9, day=10))["gave"], "a new day, a new gift")
        # The parcel is told once: the morning after next it is gone.
        isl = next_morning(isl, day=10)
        self.assertNotIn("gifts", island.view(isl, "p1", at(9, day=11))["card"])
        self.assertIn(item, isl["players"]["p1"]["closet"])

    def test_a_thing_the_friend_has_pays_shells_back(self):
        isl, item = with_a_thing(island_of(2))
        isl["players"]["p1"] = island.closet(isl["players"]["p1"])
        isl["players"]["p1"]["closet"].append(item)
        shells = isl["players"]["p1"]["shells"]
        isl = gift(isl, "p0", "p1", item)
        isl = next_morning(isl)
        p1 = isl["players"]["p1"]
        back = island.BACK[island.items()["by"][item]["rare"]]
        self.assertEqual(p1["shells"], shells + island.DAY_SHELLS + island.TURN_SHELLS.get(
            p1["log"][-1]["turn"], 0) + back)
        self.assertEqual(p1["closet"].count(item), 1)
        self.assertIn(f"{back} shells", news(isl, "p1")["gifts"][0])

    def test_a_gift_counts_as_a_meeting(self):
        isl, item = with_a_thing(island_of(2))
        isl = gift(isl, "p0", "p1", item)
        self.assertEqual(isl["meetings"]["p0|p1"], 1)
        self.assertEqual(island.hearts_between(isl, "p0", "p1"), 0)

    def test_a_gift_to_nobody_yourself_or_of_a_thing_you_do_not_own_is_refused(self):
        isl, item = with_a_thing(island_of(2))
        for to, thing in (("p9", item), ("p0", item), ("p1", "no-such-thing"), ("p1", None), (None, item)):
            with self.assertRaises(island.Refused, msg=f"{to} {thing}"):
                gift(isl, "p0", to, thing)
        self.assertIn(item, isl["players"]["p0"]["closet"])

    def test_a_friend_who_has_not_started_cannot_get_one(self):
        isl, item = with_a_thing(island_of(1))
        with self.assertRaises(island.Refused):
            gift(isl, "p0", "p1", item)

    def test_one_gift_a_day(self):
        isl, item = with_a_thing(island_of(2))
        isl = island.act(isl, "p0", {"action": "roll"}, at(10))
        other = isl["players"]["p0"]["last"]["item"]
        if other == item:
            self.skipTest("the second roll gave the same thing")
        isl = gift(isl, "p0", "p1", item)
        with self.assertRaises(island.Refused):
            gift(isl, "p0", "p1", other, at(23))
        self.assertIn(other, isl["players"]["p0"]["closet"])
        isl = next_morning(isl)
        isl = gift(isl, "p0", "p1", other, at(11, day=10))
        self.assertNotIn(other, isl["players"]["p0"]["closet"])

    def test_a_save_from_before_gifts_still_plays(self):
        isl = island_of(2)
        for p in isl["players"].values():
            p.pop("parcels", None)
            p.pop("gave", None)
        isl = next_morning(isl)
        self.assertNotIn("gifts", news(isl, "p1"))
        self.assertIsNone(island.view(isl, "p0", at(9, day=10))["gave"])


class GiftThroughTheDoor(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        self.file = Path(self.files.name) / "island.json"
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "ISLAND_STORE", island_store.Store(self.file))):
            p.start()
            self.addCleanup(p.stop)

    def test_the_phone_can_send_a_gift(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        here(f"/island/act?at={MORNING}&as=mochi", {"action": "start", "name": "Mochi", "house": 8})
        status, v = here(f"/island/act?at={MORNING}", {"action": "roll"})
        self.assertEqual(status, 200)
        item = v["closet"]["last"]["item"]
        status, v = here(f"/island/act?at={MORNING}", {"action": "gift", "to": "mochi", "item": item})
        self.assertEqual(status, 200, v)
        self.assertNotIn(item, v["closet"]["owned"])
        self.assertEqual(v["gave"], {"to": "mochi", "item": item})
        saved = json.loads(self.file.read_text())
        self.assertEqual(saved["players"]["mochi"]["parcels"][0]["item"], item)
        status, v = here(f"/island/act?at={MORNING}", {"action": "gift", "to": "nobody", "item": item})
        self.assertEqual(status, 400)
        self.assertFalse(v["ok"])


if __name__ == "__main__":
    unittest.main()
