"""T027: the day's weather stays on the TV. This part: fog.

The island's message says the day's `weather` (HOW.md, "The message the TV
page takes"). The page draws it and decides nothing: game.js hands the word
to the page once each time it changes, and theme.html lays a soft white
fog over the picture, under the names and the line.
"""

from __future__ import annotations

import json
import re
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
  game.take({...base, weather: 'fog'});
  game.take({...base, weather: 'fog'});       // the same day read again
  game.take({...base, weather: 'sun'});
  game.take({...base, weather: 'snowstorm'}); // a word the TV does not know
  game.take({...base, weather: 'rain'});
  game.take(base);                            // no weather at all
  console.log(JSON.stringify({said, now: game.weather(), drawn: g.WEATHER}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class WeatherOnTheTv(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js')])"
                ".then(([l, g]) => {" + TAKE + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        assert got.returncode == 0, got.stderr
        cls.out = json.loads(got.stdout)

    def test_the_page_hears_each_change_once(self):
        # fog, then sun; the unknown word is sun, which is no change; rain
        # is not drawn yet (T027b), so it is sun too; no weather keeps it.
        self.assertEqual(self.out["said"], ["fog", "sun"])
        self.assertEqual(self.out["now"], "sun")

    def test_fog_is_drawn_and_every_word_of_the_rules_is_known(self):
        rules = (ROOT / "homectl" / "island.py").read_text()
        words = re.search(r"WEATHERS = \(([^)]*)\)", rules).group(1)
        for w in re.findall(r'"(\w+)"', words):
            self.assertIn(w, self.out["drawn"], w + " has no place in game.js WEATHER")
        self.assertTrue(self.out["drawn"]["fog"], "fog is not drawn")

    def test_the_built_page_has_the_fog_under_the_names(self):
        page = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn(".sk-fog", page)
        self.assertIn("weather:", page.split("makeGame(world")[1][:2000])


if __name__ == "__main__":
    unittest.main()
