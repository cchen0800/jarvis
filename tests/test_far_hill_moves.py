"""The far hill moves on its day (FS002d).

plan.js `hillMove` says how far into its one move the giant TJ is at a time
on the page's clock; game.js hands the page the day's `does`; the page poses
the hill only while it shows, and does no work while it is at rest.
"""
import json
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
VILLAGE = ROOT / "design" / "village"
BUILT = ROOT / "design" / "screensavers" / "78-smiski-town.html"

# Samples hillMove every tenth of a second for four minutes, for each does.
MOVE = """
import {hillMove, HILL_MOVE} from '%s';
const out = {};
for (const does of ['ear', 'eye', 'tail', 'head', null, 'gone', 'dance']) {
  const k = [];
  for (let i = 0; i <= 2400; i++) k.push(hillMove(does, i / 10));
  out[String(does)] = k;
}
console.log(JSON.stringify({out, m: HILL_MOVE}));
"""

TOLD = """
import {makeGame} from '%s';
const told = [];
const game = makeGame({folk: []}, {hill: (here, does) => told.push([here, does])});
game.take({hill: {day: 131, here: true, does: 'eye'}});
game.take({hill: {day: 12, here: true, does: null}});
game.take({hill: {day: 9, here: true, does: 5}});
console.log(JSON.stringify(told));
"""


def node(src):
    out = subprocess.run(["node", "--input-type=module", "-e", src], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class FarHillMoves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            got = node(MOVE % (VILLAGE / "plan.js").as_uri())
        except FileNotFoundError:
            raise unittest.SkipTest("no node")
        cls.k, cls.m = got["out"], got["m"]

    def test_each_move_comes_and_goes_back_to_rest(self):
        for does in ("ear", "eye", "tail", "head"):
            k = self.k[does]
            moving = [i for i, v in enumerate(k) if v > 0]
            self.assertTrue(moving, does)
            self.assertAlmostEqual(max(k), 1, places=2, msg=does)
            # Two moves in four minutes, each 4 to 6 seconds long.
            runs = [i for i in moving if i == 0 or k[i - 1] == 0]
            self.assertEqual(len(runs), 2, does)
            self.assertEqual(runs[1] - runs[0], self.m["every"] * 10, does)
            self.assertTrue(4 <= self.m["for"] <= 6)
            self.assertLessEqual(len(moving), 2 * self.m["for"] * 10, does)
            # At rest after each move.
            for r in runs:
                self.assertEqual(k[r + self.m["for"] * 10 + 1], 0, does)

    def test_a_still_day_changes_nothing(self):
        for does in ("null", "gone", "dance"):
            self.assertEqual(set(self.k[does]), {0}, does)

    def test_the_page_gets_the_days_move(self):
        try:
            told = node(TOLD % (VILLAGE / "game.js").as_uri())
        except FileNotFoundError:
            self.skipTest("no node")
        self.assertEqual(told, [[True, "eye"], [True, None], [True, None]])

    def test_the_page_poses_only_while_he_shows_and_moves(self):
        src = (VILLAGE / "theme.html").read_text()
        self.assertIn("const k = farHill.visible ? plan.hillMove(hillDoes, clock + hillShift) : 0;", src)
        self.assertIn("if (k || hillWas) folk.poseHill(farHill, hillDoes, k);", src)
        folk = (VILLAGE / "folk.js").read_text()
        self.assertIn("export function poseHill", folk)
        self.assertIn("hill.userData.parts = {head, ear, eye, tail};", folk)
        page = BUILT.read_text()
        self.assertIn("function poseHill", page)
        self.assertIn("function hillMove", page)


if __name__ == "__main__":
    unittest.main()
