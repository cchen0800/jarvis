"""T027c: a rainbow stays on the TV.

game.js hands the page `rainbow` like any drawn weather, and the built
theme stands a soft rainbow on the sea line, in the sky band above it. The
layer is not drawn at all on any other day, so it costs the TV nothing then.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

TAKE = """
  const life = l.makeLife({seed: 7}), said = [];
  const game = g.makeGame(life, {weather: w => said.push(w)});
  const base = {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'c4'}]};
  for (const w of ['rain', 'rainbow', 'rainbow', 'sun', 'rainbow']) game.take({...base, weather: w});
  console.log(JSON.stringify({said, now: game.weather()}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class RainbowOnTheTv(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js')])"
                ".then(([l, g]) => {" + TAKE + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        assert got.returncode == 0, got.stderr
        cls.out = json.loads(got.stdout)
        cls.pages = [(ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text(),
                     (ROOT / "livingroom" / "public" / "games" / "island.css").read_text()
                     + (ROOT / "livingroom" / "public" / "games" / "island.js").read_text()]

    def test_a_rainbow_reaches_the_page_once_each_change(self):
        self.assertEqual(self.out["said"], ["rain", "rainbow", "sun", "rainbow"])
        self.assertEqual(self.out["now"], "rainbow")

    def test_both_built_pages_draw_the_rainbow(self):
        for page in self.pages:
            self.assertIn(".sk-bow.on", page)
            self.assertIn("const WEATHER = {sun: true, fog: true, rain: true, storm: true, rainbow: true}", page)
            handler = page.split("makeGame(world")[1][:2000]
            self.assertIn("'rainbow'", handler.split("weather:")[1].split("\n")[0])

    def test_another_day_draws_no_rainbow(self):
        # The layer starts hidden, so it costs nothing until a rainbow day.
        for page in self.pages:
            self.assertRegex(page, r"\.sk-bow\{[^}]*display:none")


if __name__ == "__main__":
    unittest.main()
