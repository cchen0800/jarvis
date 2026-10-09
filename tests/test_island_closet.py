"""The closet: a roll gives a Smiski one thing to wear (homectl/island.py).

Chris, 2026-10-09: "rolling for outfits and cool new stuff like skateboards,
light sabers", "like 100 of them with different rarities". The list is
design/village/items.js. A roll costs shells, the game's own coin: a day with
your Smiski pays them, and no money buys them.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
from homectl import island, island_store

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
LA = ZoneInfo("America/Los_Angeles")
NOW = dt.datetime(2026, 10, 9, 10, 0, tzinfo=LA)
STRANGER = "someone@example.org"


def started(seed: int = 7, who: str = "owner") -> dict:
    return island.act(island.new(seed), who, {"action": "start", "name": "Pip", "house": 7}, NOW)


def roll(isl: dict, who: str = "owner") -> dict:
    return island.act(isl, who, {"action": "roll"}, NOW)


def rich(isl: dict, shells: int = 10 ** 6, who: str = "owner") -> dict:
    island.closet(isl["players"][who])["shells"] = shells
    return isl


class TheList(unittest.TestCase):
    def setUp(self) -> None:
        self.all = island.items()

    def test_there_are_a_hundred_things_and_more_in_five_rarities(self):
        things = self.all["items"]
        self.assertGreaterEqual(len(things), 100)
        self.assertEqual(len({t["id"] for t in things}), len(things))
        self.assertEqual(len({t["name"] for t in things}), len(things))
        count = collections.Counter(t["rare"] for t in things)
        self.assertEqual(sorted(count), [0, 1, 2, 3, 4])
        # The rarer, the fewer.
        self.assertEqual(sorted(count.values(), reverse=True), [count[r] for r in range(5)])
        self.assertEqual(len(self.all["rarities"]), 5)
        self.assertEqual(len(self.all["odds"]), 5)
        self.assertEqual(sorted(self.all["odds"], reverse=True), self.all["odds"])

    def test_every_thing_has_a_slot_the_page_names(self):
        slots = set(self.all["slots"])
        self.assertFalse([t["id"] for t in self.all["items"] if t["slot"] not in slots])
        script = (ROOT / "web" / "island.js").read_text()
        for slot in slots:
            self.assertRegex(script, rf"\b{slot}: '")

    def test_the_skateboards_and_the_light_swords_are_in_it(self):
        names = " ".join(t["name"] for t in self.all["items"])
        self.assertIn("Skateboard", names)
        self.assertIn("Light Sword", names)
        # Another company owns the other name for a light sword.
        self.assertNotRegex(names.lower(), r"light ?saber")

    @unittest.skipUnless(NODE, "needs node")
    def test_the_written_lists_are_the_list(self):
        """items.json (the rules) and island-items.js (the phone) say what items.js says."""
        out = subprocess.run([NODE, "--input-type=module", "-e",
                              "import {ITEMS, RARITIES, ODDS, SLOTS, CLOTH} from './design/village/items.js';"
                              "console.log(JSON.stringify({rarities: RARITIES, odds: ODDS, slots: SLOTS, cloth: Object.keys(CLOTH),"
                              "kinds: ITEMS.map(i => i.kind), items: ITEMS.map(({id, name, slot, rare}) => ({id, name, slot, rare}))}))"],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        src = json.loads(out.stdout)
        for key in ("rarities", "odds", "slots", "items"):
            self.assertEqual(self.all[key], src[key], key)
        page = (ROOT / "web" / "island-items.js").read_text()
        told = json.loads(page[page.index("{"):page.rindex("}") + 1])
        self.assertEqual(told["items"], src["items"])
        self.assertEqual(told["rarities"], src["rarities"])
        # Every thing has a shape: clothes grown with the figure, or a shape in gear.js.
        gear = (ROOT / "design" / "village" / "gear.js").read_text()
        shapes = set(re.findall(r"^  (\w+): it =>", gear, re.M)) | set(src["cloth"])
        self.assertFalse(sorted(set(src["kinds"]) - shapes))

    def test_the_picture_sheet_has_a_tile_for_every_thing(self):
        page = (ROOT / "web" / "island-items.js").read_text()
        told = json.loads(page[page.index("{"):page.rindex("}") + 1])
        sheet = (ROOT / "web" / "island-items.webp").read_bytes()
        self.assertEqual(sheet[:4], b"RIFF")
        self.assertEqual(sheet[8:12], b"WEBP")
        # A lossy WebP says its size at bytes 26 to 29.
        if sheet[12:16] == b"VP8 ":
            wide = int.from_bytes(sheet[26:28], "little") & 0x3FFF
            tall = int.from_bytes(sheet[28:30], "little") & 0x3FFF
            rows = -(-len(told["items"]) // told["cols"])
            self.assertEqual((wide, tall), (told["cols"] * told["tile"], rows * told["tile"]))


class Rolls(unittest.TestCase):
    def test_a_new_smiski_has_shells_for_four_rolls_and_nothing_else(self):
        c = island.view(started(), "owner", NOW)["closet"]
        self.assertEqual(c["shells"], island.START_SHELLS)
        self.assertEqual(c["shells"] // c["cost"], 4)
        self.assertEqual((c["owned"], c["wear"], c["rolls"], c["last"]), ([], [], 0, None))
        self.assertEqual(c["of"], len(island.items()["items"]))

    def test_a_roll_costs_shells_and_gives_one_thing(self):
        isl = roll(started())
        p = isl["players"]["owner"]
        self.assertEqual(p["shells"], island.START_SHELLS - island.ROLL_COST)
        self.assertEqual(len(p["closet"]), 1)
        self.assertIn(p["closet"][0], island.items()["by"])
        self.assertEqual(p["last"], {"n": 1, "item": p["closet"][0], "new": True, "back": 0})
        self.assertEqual(island.view(isl, "owner", NOW)["closet"]["last"]["item"], p["closet"][0])

    def test_with_too_few_shells_a_roll_is_refused_and_nothing_changes(self):
        isl = rich(started(), island.ROLL_COST - 1)
        before = json.dumps(isl, sort_keys=True)
        with self.assertRaises(island.Refused) as no:
            roll(isl)
        self.assertIn(str(island.ROLL_COST), str(no.exception))
        self.assertEqual(json.dumps(isl, sort_keys=True), before)

    def test_the_same_island_rolls_the_same_things(self):
        def six(seed: int, who: str = "owner") -> list[str]:
            isl = rich(started(seed, who), who=who)
            for _ in range(6):
                isl = roll(isl, who)
            return isl["players"][who]["closet"]
        self.assertEqual(six(7), six(7))
        self.assertNotEqual(six(7), six(8))
        # Two players of one island do not roll the same list.
        self.assertNotEqual(six(7), six(7, "f0123456789ab"))

    def test_a_roll_is_open_at_every_step_of_the_day(self):
        isl = started()
        for step in ("news", "moment", "out", "evening", "asleep"):
            isl["players"]["owner"]["step"] = step
            before = isl["players"]["owner"]["rolls"] if "rolls" in isl["players"]["owner"] else 0
            isl = roll(rich(isl))
            self.assertEqual(isl["players"]["owner"]["rolls"], before + 1, step)
            self.assertEqual(isl["players"]["owner"]["step"], step)

    def test_a_thing_it_has_pays_shells_back(self):
        isl = rich(started(), 1000)
        p = isl["players"]["owner"]
        p["closet"] = [t["id"] for t in island.items()["items"]]
        isl = roll(isl)
        p = isl["players"]["owner"]
        rare = island.items()["by"][p["last"]["item"]]["rare"]
        self.assertFalse(p["last"]["new"])
        self.assertEqual(p["last"]["back"], island.BACK[rare])
        self.assertEqual(p["shells"], 1000 - island.ROLL_COST + island.BACK[rare])
        self.assertEqual(len(p["closet"]), len(island.items()["items"]))
        # The least it pays back is under the cost, so rolls do not pay for themselves.
        self.assertLess(island.BACK[0], island.ROLL_COST)

    def test_the_rarer_the_thing_the_fewer_the_rolls(self):
        isl = rich(started(3))
        got = collections.Counter()
        for _ in range(3000):
            isl = roll(isl)
            got[island.items()["by"][isl["players"]["owner"]["last"]["item"]]["rare"]] += 1
        self.assertEqual(sorted(got), [0, 1, 2, 3, 4])
        self.assertEqual([r for r, _ in got.most_common()], [0, 1, 2, 3, 4])
        self.assertGreater(got[0], 1350)
        self.assertLess(got[4], 90)

    def test_ten_rolls_never_pass_with_nothing_rare(self):
        isl = rich(started(11))
        dry = longest = 0
        for _ in range(3000):
            isl = roll(isl)
            rare = island.items()["by"][isl["players"]["owner"]["last"]["item"]]["rare"]
            dry = 0 if rare >= island.RARE else dry + 1
            longest = max(longest, dry)
        self.assertEqual(longest, island.PITY - 1)

    def test_a_day_heard_out_pays_shells(self):
        isl = started()
        p = isl["players"]["owner"]
        p["today"] = {"pep": "calm", "turn": "great"}
        island._answer(p, "comfort")
        self.assertEqual(p["shells"], island.START_SHELLS + island.DAY_SHELLS + island.TURN_SHELLS["great"])
        # A day pays for a roll.
        self.assertGreaterEqual(island.DAY_SHELLS, island.ROLL_COST)


class Wear(unittest.TestCase):
    def setUp(self) -> None:
        self.isl = started()
        by = collections.defaultdict(list)
        for t in island.items()["items"]:
            by[t["slot"]].append(t["id"])
        self.hats, self.hands = by["head"][:2], by["hand"][:1]
        island.closet(self.isl["players"]["owner"])["closet"] = self.hats + self.hands

    def wear(self, item) -> list[str]:
        self.isl = island.act(self.isl, "owner", {"action": "wear", "item": item}, NOW)
        return self.isl["players"]["owner"]["wear"]

    def test_it_wears_one_thing_in_each_slot(self):
        self.assertEqual(self.wear(self.hats[0]), [self.hats[0]])
        self.assertEqual(self.wear(self.hands[0]), [self.hats[0], self.hands[0]])
        # A second hat takes the first one's place.
        self.assertEqual(self.wear(self.hats[1]), [self.hands[0], self.hats[1]])

    def test_the_same_thing_again_takes_it_off(self):
        self.wear(self.hats[0])
        self.assertEqual(self.wear(self.hats[0]), [])

    def test_a_thing_it_does_not_have_is_refused(self):
        other = next(t["id"] for t in island.items()["items"] if t["id"] not in self.hats + self.hands)
        for item in (other, "no-such-thing", None, 7, ["x"]):
            with self.assertRaises(island.Refused):
                self.wear(item)
        self.assertEqual(self.isl["players"]["owner"]["wear"], [])

    def test_the_town_is_told_what_it_wears(self):
        self.wear(self.hats[0])
        self.wear(self.hands[0])
        mine = next(s for s in island.tv(self.isl, NOW)["smiskis"] if s["id"] == "owner")
        self.assertEqual(mine["wear"], [self.hats[0], self.hands[0]])

    @unittest.skipUnless(NODE, "needs node")
    def test_the_town_dresses_it_in_clothes_and_things(self):
        """game.js turns the ids into grown clothes with their colours, and a list of shapes."""
        out = subprocess.run([NODE, "--input-type=module", "-e",
                              "import {outfit, GEAR} from './design/village/game.js';"
                              "import {ITEMS} from './design/village/items.js';"
                              "const tee = ITEMS.find(i => i.kind === 'tee'), board = ITEMS.find(i => i.kind === 'board');"
                              "const w = outfit([tee.id, board.id, 'beanie', 'no-such-thing']);"
                              "console.log(JSON.stringify({tee: w.tee, want: tee.c, gear: w[GEAR], board: board.id, beanie: w.beanie}))"],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual(got["tee"], got["want"])
        self.assertEqual(got["gear"], [got["board"]])
        # A word from before the closet still puts the plain piece on.
        self.assertIs(got["beanie"], True)


class OldSaves(unittest.TestCase):
    def test_a_smiski_from_before_the_closet_gets_its_first_shells_once(self):
        isl = started()
        p = isl["players"]["owner"]
        for key in ("rolls", "dry", "last"):
            p.pop(key, None)
        p["shells"], p["wear"], p["closet"] = 0, ["tee"], ["tee"]
        first = island.view(isl, "owner", NOW)["closet"]
        again = island.view(isl, "owner", NOW)["closet"]
        self.assertEqual(first["shells"], island.START_SHELLS)
        self.assertEqual(again, first)
        # A word that is not on the list is not in the closet.
        self.assertEqual((first["owned"], first["wear"]), ([], []))
        isl = roll(isl)
        self.assertEqual(isl["players"]["owner"]["shells"], island.START_SHELLS - island.ROLL_COST)


class Door(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        self.file = Path(self.files.name) / "island.json"
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "ISLAND_STORE", island_store.Store(self.file))):
            p.start()
            self.addCleanup(p.stop)

    def act(self, body: dict, who: str = CHRIS) -> tuple[int, dict]:
        status, _, out = ask("/island/act", who, body, {"X-Jarvis-Remote": "1"})
        return status, json.loads(out)

    def test_a_roll_through_the_door_is_saved(self):
        self.assertEqual(self.act({"action": "start", "name": "Pip", "house": 7})[0], 200)
        status, view = self.act({"action": "roll"})
        self.assertEqual(status, 200)
        item = view["closet"]["last"]["item"]
        self.assertEqual(view["closet"]["owned"], [item])
        saved = json.loads(self.file.read_text())["players"]["owner"]
        self.assertEqual(saved["closet"], [item])
        status, view = self.act({"action": "wear", "item": item})
        self.assertEqual((status, view["closet"]["wear"]), (200, [item]))

    def test_a_refused_roll_says_why(self):
        self.act({"action": "start", "name": "Pip", "house": 7})
        for _ in range(4):
            self.assertEqual(self.act({"action": "roll"})[0], 200)
        saved = json.loads(self.file.read_text())["players"]["owner"]
        if saved["shells"] < island.ROLL_COST:
            status, out = self.act({"action": "roll"})
            self.assertEqual(status, 400)
            self.assertIn("shells", json.dumps(out))

    def test_a_guest_of_the_house_cannot_roll(self):
        self.assertNotEqual(self.act({"action": "roll"}, AARON)[0], 200)

    def test_the_list_the_pictures_and_the_shapes_are_served(self):
        for path, kind in (("/island-items.js", "text/javascript"), ("/island-items.webp", "image/webp"),
                           ("/island-art/gear.js", "text/javascript"), ("/island-art/items.js", "text/javascript")):
            status, fields, body = ask(path, STRANGER)
            self.assertEqual(status, 200, path)
            self.assertIn(kind, fields["content-type"], path)
            self.assertTrue(body, path)

    def test_the_page_has_a_closet(self):
        page = (ROOT / "web" / "island.html").read_text()
        for part in ('data-tab="closet"', 'id="closet"', 'id="roll"', 'id="reveal"', 'src="/island-items.js"',
                     "from '/island-art/gear.js'"):
            self.assertIn(part, page)
        # The list is there before the page's own script reads it.
        self.assertLess(page.index('src="/island-items.js"'), page.index('src="/island.js"'))


if __name__ == "__main__":
    unittest.main()
