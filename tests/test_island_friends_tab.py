"""M003: the Friends tab. The other players, each with its name, house, step, hearts and
when it last came, from GET /island/friends."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at
from tests.test_island_meet import island_of, play_day
from tests.test_island_door import here, door, CHRIS, AARON, TOKEN, MORNING
import server
from homectl import island, island_store

ROOT = Path(__file__).resolve().parents[1]


class FriendsList(unittest.TestCase):
    def test_the_others_and_not_yourself(self):
        isl = island_of(3)
        got = island.friends(isl, "p0", at(10))
        self.assertEqual([f["id"] for f in got["friends"]], ["p1", "p2"])
        f = got["friends"][0]
        self.assertEqual((f["name"], f["house"], f["step"], f["hearts"], f["ago"], f["wear"]),
                         ("Burse", 8, island.STEPS[0], 0, 0, []))
        self.assertIn(f["state"], ("home", "pier", "out", "walk", "hide", "ferry"))

    def test_the_view_carries_the_cap_on_hearts_so_the_page_holds_no_number(self):
        # The page draws empty hearts up to the cap. The cap lives in island.py only.
        self.assertEqual(island.friends(island_of(2), "p0", at(10))["hearts_max"], island.HEARTS_MAX)
        self.assertEqual(island.friends(island_of(1), "nobody", at(10))["hearts_max"], island.HEARTS_MAX)
        page = (ROOT / "web" / "island.js").read_text()
        self.assertNotIn("repeat(5 - ", page)
        self.assertIn("hearts_max", page)
        # Every call draws with the view's cap, never with a number of its own.
        import re
        calls = re.findall(r"HEARTS\(([^)]*)\)", page)
        self.assertGreaterEqual(len(calls), 2, calls)
        for args in calls:
            if "," in args:          # the definition has none
                self.assertRegex(args, r",\s*v\.hearts_max\s*$", args)

    def test_hearts_and_days_since_the_friend_came(self):
        isl = island_of(2)
        isl["meetings"] = {"p0|p1": 3}
        play_day(isl, "p1")
        island.catch_up(isl, at(9, day=12))
        f = island.friends(isl, "p0", at(10, day=12))["friends"][0]
        self.assertEqual((f["hearts"], f["ago"]), (1, 3))

    def test_a_friends_card_says_how_its_last_day_went(self):
        """F033: a card carries one line from the friend's last day, the moment's outcome, with its name."""
        isl = island_of(2)
        self.assertIsNone(island.friends(isl, "p0", at(10))["friends"][0]["last"], "no day played yet")
        play_day(isl, "p1")
        row = isl["players"]["p1"]["log"][-1]
        want = island.day_words(row["day"])["turn"][row["turn"]].replace("{name}", isl["players"]["p1"]["name"])
        f = island.friends(isl, "p0", at(10, day=10))["friends"][0]
        self.assertEqual(f["last"], want)
        self.assertNotIn("{name}", f["last"])
        self.assertIn("f.last", (ROOT / "web/island.js").read_text(), "the page draws it")

    def test_a_friend_wears_what_it_wears(self):
        isl = island.act(island_of(2), "p1", {"action": "roll"}, at(10))
        item = isl["players"]["p1"]["last"]["item"]
        isl = island.act(isl, "p1", {"action": "wear", "item": item}, at(10))
        self.assertEqual(island.friends(isl, "p0", at(10))["friends"][0]["wear"], [item])

    def test_alone_there_is_nobody(self):
        self.assertEqual(island.friends(island_of(1), "p0", at(10))["friends"], [])

    def test_before_a_smiski_there_is_no_list(self):
        got = island.friends(island_of(1), "p9", at(10))
        self.assertEqual((got["smiski"], got["friends"], got["named"]), (None, [], []))

    # M003b: what a friend does now, one word from its step of the day.
    def test_what_a_friend_does_now(self):
        isl = island_of(2)
        self.assertEqual(island.friends(isl, "p0", at(10))["friends"][0]["does"], "Waking")
        island.act_in_place(isl, "p1", {"action": "read"}, at(10))
        self.assertEqual(island.friends(isl, "p0", at(10))["friends"][0]["does"], "Up")
        island.act_in_place(isl, "p1", {"action": "pep", "tone": island.plan_day(1)["fits"]}, at(10))
        self.assertEqual(island.friends(isl, "p0", at(11))["friends"][0]["does"], "Out")
        self.assertEqual(island.friends(isl, "p0", at(18))["friends"][0]["does"], "Home")
        island.act_in_place(isl, "p1", {"action": "answer", "pick": "comfort"}, at(18))
        island.act_in_place(isl, "p1", {"action": "sleep"}, at(18))
        self.assertEqual(island.friends(isl, "p0", at(19))["friends"][0]["does"], "Asleep")
        for step, word in island.DOES.items():
            self.assertEqual(island.does_now({"step": step}), word)
        self.assertEqual(island.does_now({"step": "nothing"}), "Up")

    # M003b: the named ones it knows, each with the player's own hearts and one line.
    def test_the_named_ones_it_knows(self):
        isl = island_of(2)
        isl["players"]["p0"]["hearts"] = {"mochi": 2, "rail": 9}
        got = island.friends(isl, "p0", at(10))["named"]
        cast = island.story()["cast"]
        # F031: on day 1 it knows the day's partner, then the ones it has hearts with, and nobody else
        self.assertEqual([k["id"] for k in got], [island.plan_day(1)["with"], "mochi", "rail"])
        self.assertNotIn("tofu", [k["id"] for k in got])
        by = {k["id"]: k for k in got}
        self.assertEqual((by["mochi"]["name"], by["mochi"]["hearts"], by["mochi"]["about"]),
                         ("Mochi", 2, cast["mochi"]["about"]))
        self.assertEqual((by["rail"]["hearts"], by["nori"]["hearts"]), (island.HEARTS_MAX, 0))
        for k in got:
            self.assertTrue(k["about"] and len(k["about"]) <= 60, k)
            self.assertNotIn("—", k["about"])
        isl["players"]["p0"]["day"] = 7 * (cast["tofu"]["arrives"] - 1) + 1
        self.assertIn("tofu", [k["id"] for k in island.known(isl, "p0")])
        # a friend's own hearts stay theirs
        self.assertEqual(island.friends(isl, "p1", at(10))["named"][0]["hearts"], 0)

    def test_known_lists_only_the_ones_it_has_met(self):
        """F031: day 9 lists the partners of days 1 to 9 in the order it met them, never Old Yuzu."""
        isl = island_of(1)
        p = isl["players"]["p0"]
        p["day"] = 9
        ids = [k["id"] for k in island.known(isl, "p0")]
        met = []
        for day in range(1, 10):
            w = island.plan_day(day)["with"]
            if w not in met:
                met.append(w)
        self.assertEqual(ids, met)
        self.assertEqual(ids[:3], ["nori", "neko", "pico"])
        self.assertNotIn("yuzu", ids)
        self.assertLess(len(ids), 13)
        p["hearts"] = {"yuzu": 1}
        self.assertEqual([k["id"] for k in island.known(isl, "p0")], met + ["yuzu"], "hearts make one known, after the met ones")
        p["day"] = 180
        self.assertIn("tofu", [k["id"] for k in island.known(isl, "p0")], "the cast arrives in time")
        p["day"] = 200
        self.assertIn("tofu", [k["id"] for k in island.known(isl, "p0")], "after day 180 the list stays")

    def test_the_page_draws_a_friend_and_the_named_ones(self):
        html = (ROOT / "web/island.html").read_text()
        js = (ROOT / "web/island.js").read_text()
        self.assertIn("window.drawFriend = (pose, wear)", html)
        self.assertIn('id="named-list"', html)
        self.assertIn("window.drawFriend(FRIEND_POSE[f.does]", js)
        self.assertIn("f.does} · ${AGO(f.ago)}", js)
        self.assertIn("v.named", js)

    def test_the_page_has_a_friends_tab_with_a_gift_button(self):
        html = (ROOT / "web/island.html").read_text()
        js = (ROOT / "web/island.js").read_text()
        self.assertIn('data-tab="friends"', html)
        self.assertIn('id="friends"', html)
        self.assertIn("/island/friends", js)
        self.assertIn("action: 'gift'", js)


class FriendsDoor(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        self.file = Path(self.files.name) / "island.json"
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "ISLAND_STORE", island_store.Store(self.file))):
            p.start()
            self.addCleanup(p.stop)

    def test_the_route_lists_the_others(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        here(f"/island/act?at={MORNING}&as=mochi", {"action": "start", "name": "Mochi", "house": 8})
        status, v = here(f"/island/friends?at={MORNING}")
        self.assertEqual(status, 200, v)
        self.assertEqual([(f["id"], f["name"]) for f in v["friends"]], [("mochi", "Mochi")])

    def test_a_guest_gets_no_list(self):
        status, _ = door("/island/friends", AARON)
        self.assertNotEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
