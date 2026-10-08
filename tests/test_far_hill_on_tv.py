"""The far hill (FS002c): the giant TJ lies out at sea on the TV page.

game.js tells the page whether the hill is here from `island.hill.here`, and
the page hides the hill when it is gone, or when the camera is on its own
side (it would lie in front of the town). The built page carries all of it.
"""
import pathlib
import re
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
VILLAGE = ROOT / "design" / "village"
BUILT = ROOT / "design" / "screensavers" / "78-smiski-town.html"

# game.js `take` run in node with a pretend `on`: prints what it was told.
PROBE = """
import {makeGame} from '%s';
const told = [];
const game = makeGame({folk: []}, {hill: here => told.push(here)});
game.take({hill: {day: 164, here: false, does: 'gone'}});
game.take({hill: {day: 12, here: true, does: null}});
game.take({smiskis: []});
console.log(JSON.stringify(told));
"""


class FarHillOnTheTV(unittest.TestCase):
    def test_the_message_says_gone_and_here(self):
        try:
            out = subprocess.run(["node", "--input-type=module", "-e", PROBE % (VILLAGE / "game.js").as_uri()],
                                 capture_output=True, text=True, timeout=60)
        except FileNotFoundError:
            self.skipTest("no node")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[false,true]")

    def test_the_page_hides_the_hill_when_gone(self):
        src = (VILLAGE / "theme.html").read_text()
        self.assertIn("folk.makeHill()", src)
        self.assertRegex(src, r"farHill\.visible = holder\.dataset\.hill === 'here'")
        self.assertRegex(src, r"hill: \(here, does\) => \{ holder\.dataset\.hill = here \? 'here' : 'gone'; hillDoes = does; \}")

    def test_the_hill_wears_tj_coat_and_is_not_in_the_fit(self):
        folk = (VILLAGE / "folk.js").read_text()
        body = folk[folk.index("export function makeHill"):]
        self.assertIn("TJ_COAT.fur", body)
        self.assertIn("TJ_COAT.black", body)
        self.assertIn("fuse(hill)", body)
        plan = (VILLAGE / "plan.js").read_text()
        fit = plan[plan.index("export function extent"):]
        fit = fit[:fit.index("\n}\n")]
        self.assertNotIn("HILL", fit)

    def test_the_built_page_holds_the_hill(self):
        page = BUILT.read_text()
        self.assertIn("function makeHill", page)
        self.assertTrue(re.search(r"const HILL = \{x: [\d.]+", page))


if __name__ == "__main__":
    unittest.main()
