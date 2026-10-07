"""The small map of the island on the phone (T029b).

`web/island-map.js` is made from `design/village/plan.js` by
`design/village/phone_map.mjs`, so the phone has no numbers of its own. A
test here runs the maker and checks that the file it wrote is the file in
git, that each place is a real point of the walks, and that a tap on the map
sends the `fly` the door takes.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest

from homectl import island
from homectl import tvos
from homectl import config

NODE = shutil.which("node")
APP = config.APP_DIR
MAP = APP / "web" / "island-map.js"


def read_map() -> dict:
    text = MAP.read_text()
    m = re.search(r"window\.ISLAND_MAP = (\{.*\});", text, re.S)
    return json.loads(m.group(1))


@unittest.skipUnless(NODE, "no node on this machine")
class TheMapIsMadeFromThePlan(unittest.TestCase):
    def test_the_file_in_git_is_what_the_maker_writes(self) -> None:
        out = subprocess.run([NODE, str(APP / "design" / "village" / "phone_map.mjs"), "--print"],
                             capture_output=True, text=True, timeout=60, check=True).stdout
        self.assertEqual(out, MAP.read_text(), "run node design/village/phone_map.mjs")

    def test_each_place_is_a_point_of_the_walks(self) -> None:
        nodes = json.loads(subprocess.run(
            [NODE, "--input-type=module", "-e",
             f"import {{NODES}} from '{APP / 'design' / 'village' / 'plan.js'}'; console.log(JSON.stringify(NODES))"],
            capture_output=True, text=True, timeout=60, check=True).stdout)
        places = read_map()["places"]
        self.assertGreaterEqual(len(places), 5)
        for p in places:
            self.assertIn(p["node"], nodes)
            for got, want in zip((p["x"], p["z"]), nodes[p["node"]]):
                self.assertAlmostEqual(got, want, delta=0.051, msg=p)
            self.assertTrue(p["name"] and len(p["name"]) <= 10, p)

    def test_your_smiski_has_a_dot_wherever_it_can_be(self) -> None:
        """T029c: every node the rules can put your Smiski at is on the map,
        at its place in plan.js, so the phone draws its dot from `where`."""
        nodes = json.loads(subprocess.run(
            [NODE, "--input-type=module", "-e",
             f"import {{NODES}} from '{APP / 'design' / 'village' / 'plan.js'}'; console.log(JSON.stringify(NODES))"],
            capture_output=True, text=True, timeout=60, check=True).stdout)
        on_map = read_map()["nodes"]
        can_be = {f"h{h}" for h in island.HOUSES}
        can_be |= {pl["node"] for pl in island.story()["places"].values() if pl["node"] != "house"}
        for node in sorted(can_be):
            self.assertIn(node, on_map, node)
            for got, want in zip(on_map[node], nodes[node]):
                self.assertAlmostEqual(got, want, delta=0.051, msg=node)


class TheShape(unittest.TestCase):
    def test_the_shore_is_a_closed_ring_round_the_places(self) -> None:
        m = read_map()
        self.assertGreaterEqual(len(m["shore"]), 48)
        x0, z0, w, d = m["box"]
        for p in m["places"]:
            self.assertTrue(x0 <= p["x"] <= x0 + w and z0 <= p["z"] <= z0 + d, p)

    def test_a_tap_sends_a_fly_the_door_takes(self) -> None:
        for p in read_map()["places"]:
            self.assertEqual(tvos.validate_island({"type": "island", "fly": p["node"]}),
                             {"type": "island", "fly": p["node"]})
        script = (APP / "web" / "remote.js").read_text()
        self.assertIn("send({type: 'island', fly: ", script)
        page = (APP / "web" / "remote.html").read_text()
        self.assertIn('id="island-map"', page)
        self.assertIn('src="/island-map.js', page)

    def test_the_phone_reads_where_your_smiski_is(self) -> None:
        script = (APP / "web" / "remote.js").read_text()
        self.assertIn("call('/island/state')", script)
        self.assertIn("MAP.nodes[", script)


if __name__ == "__main__":
    unittest.main()
