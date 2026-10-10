"""The island's homes (W001): the rules' list of houses is plan.js's list
of homes, the far village's six houses are among them with a way to their
lane, and 28 players each get a home of their own.
"""
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import unittest

from tests import support  # noqa: F401
from homectl import island

APP = pathlib.Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
MORNING = dt.datetime(2026, 10, 12, 9, 0)


def plan(expr: str):
    out = subprocess.run([NODE, "--input-type=module", "-e",
                          f"import * as p from '{(APP / 'design' / 'village' / 'plan.js').as_uri()}'; console.log(JSON.stringify({expr}))"],
                         capture_output=True, text=True, check=True, cwd=APP)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "no node on this machine")
class OneListOfHomes(unittest.TestCase):
    def test_the_rules_hold_the_homes_of_plan_js(self):
        self.assertEqual(list(island.HOUSES), plan("p.HOMES"))

    def test_the_far_village_is_open_with_a_way_to_each_door(self):
        houses, nodes, edges = plan("p.HOUSES"), plan("p.NODES"), plan("p.EDGES")
        far = [i for i, h in enumerate(houses) if h.get("far")]
        self.assertEqual(far, list(range(23, 29)))
        self.assertGreaterEqual(len(houses), 29)
        self.assertEqual(houses[:23], plan("p.HOUSES.slice(0, p.TOWN_HOUSES)"))   # houses 0 to 22 keep their numbers
        for i in far:
            self.assertIn(f"h{i}", nodes)
            self.assertTrue(any(a == f"h{i}" and b.startswith("fv") for a, b, *_ in edges), f"house {i} has no way to the lane")


class EveryPlayerAHome(unittest.TestCase):
    def test_twenty_eight_players_each_get_a_different_home(self):
        isl = island.new(7, MORNING)
        homes = []
        for n in range(28):
            free = island.free_houses(isl)
            self.assertTrue(free, f"player {n + 1} has no home")
            island.act_in_place(isl, f"p{n}", {"action": "start", "name": ("Fig " if n < 26 else "Fog ") + chr(65 + n % 26), "house": free[0]}, MORNING)
            homes.append(isl["players"][f"p{n}"]["house"])
        self.assertEqual(len(set(homes)), 28)
        self.assertEqual(island.free_houses(isl), [])
        with self.assertRaises(island.Refused):
            island.act_in_place(isl, "late", {"action": "start", "name": "Late", "house": 7}, MORNING)


if __name__ == "__main__":
    unittest.main()
