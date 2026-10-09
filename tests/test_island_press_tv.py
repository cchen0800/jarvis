"""T031c2: the phone's button does what fits the place, on the TV.

A `press` from the door reaches the TV page's game (game.js), which hands
it to the town (life.js `press`). The town picks the nearest thing in
reach: a Smiski to say hi to, a free seat to sit on, or TJ to pat. The
town runs here in node with no `three`, the way the TV runs it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# The player's Smiski (body 5) is steered, let go, and set down at SPOT
# (a function of the town, so it can stand by TJ wherever he is; it may
# name the Smiski to watch as a third number). Then the button is pressed,
# and the town runs 12 seconds.
PRESS = """
  const life = l.makeLife({seed: 7}), game = g.makeGame(life);
  const me = (n, more) => game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'qn'}], ...more});
  me(1);
  life.skip(60);
  me(2, {steer: {n: 2, who: 'owner', x: 0, y: -1}}); life.step(0.1);
  me(3, {let_go: {n: 3}}); life.step(0.1);
  const who = life.folk[5], spot = (SPOT)(life);
  who.x = spot[0]; who.z = spot[1];
  const wrong = p.wrongAt(who.x, who.z);
  const pal = PAL === null ? null : life.folk[PAL === 'spot' ? spot[2] : PAL];
  me(4, {press: {n: 4, who: 'owner'}});
  const ball0 = life.ball ? [life.ball.x, life.ball.z] : null;
  const saw = {waved: false, patted: 0, patLow: 9, palWaved: false, nearCat: 9, place: null, steerAfter: false, ballFast: 0};
  for (let t = 0; t < 12; t += 1 / 15) {
    life.step(1 / 15);
    if (who.show.pose === 'wave') saw.waved = true;
    if (!p.PACKS[who.show.pose]) saw.noFigure = who.show.pose;
    if (who.show.pose === 'pat') { saw.patted += 1 / 15; saw.patLow = Math.min(saw.patLow, Math.hypot(who.x - life.cat.show.x, who.z - life.cat.show.z)); }
    if (pal && pal.show.pose === 'wave') saw.palWaved = true;
    saw.nearCat = Math.min(saw.nearCat, Math.hypot(who.x - life.cat.show.x, who.z - life.cat.show.z));
    if (who.place !== null) saw.place = who.place;
    if (life.ball) saw.ballFast = Math.max(saw.ballFast, Math.hypot(life.ball.vx, life.ball.vz));
  }
  saw.rolled = ball0 ? Math.hypot(life.ball.x - ball0[0], life.ball.z - ball0[1]) : 0;
  saw.ballEnd = life.ball ? Math.hypot(life.ball.vx, life.ball.vz) : null;
  saw.ballWrong = life.ball ? p.wrongAt(life.ball.x, life.ball.z) : 'no ball';
  saw.steerAfter = life.doing()[5] === 'steer';
  // The same press read again does nothing more.
  const before = who.plan.length + ':' + (who.step && who.step.kind);
  me(4, {press: {n: 4, who: 'owner'}});
  saw.again = before === who.plan.length + ':' + (who.step && who.step.kind);
  // Left alone, the ball rolls home again (F008).
  if (life.ball && BALLHOME) {
    const home = () => Math.hypot(life.ball.x - l.BALL.at[0], life.ball.z - l.BALL.at[1]);
    life.skip(60);
    saw.awayAt60 = home();
    life.skip(180);
    saw.awayAt240 = home();
  }
  console.log(JSON.stringify({wrong, ...saw, kind: saw.place === null ? null : p.PLACES[saw.place].kind}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class Press(unittest.TestCase):

    def run_node(self, spot: str, pal=None, home=False):
        script = PRESS.replace("SPOT", spot).replace("PAL", json.dumps(pal)).replace("BALLHOME", json.dumps(home))
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js'),"
                " import('./design/village/plan.js')]).then(([l, g, p]) => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        out = json.loads(got.stdout)
        self.assertIsNone(out["wrong"], "the test set it down where nobody can stand")
        return out

    def test_by_a_bench_it_sits(self):
        # Where a sitter steps up to a bench on the town's island that has
        # both seats free and nobody near. (Which bench is free after a
        # minute of the town depends on everything else the town does: on
        # 2026-10-09 two Smiskis sat on the one by the guards' hall.)
        out = self.run_node("life => { const taken = new Set(life.folk.map(w => w.place));"
                            " const pl = p.PLACES.find((q, k) => q.kind === 'bench' && Math.abs(q.at[0]) < 28 && Math.abs(q.at[1]) < 18"
                            " && !taken.has(k) && (q.next === undefined || !taken.has(q.next))"
                            " && life.folk.every(w => w.hidden || Math.hypot(w.x - q.via[0], w.z - q.via[1]) > 1.8));"
                            " return [pl.via[0], pl.via[1]]; }")
        self.assertEqual(out["kind"], "bench", "it did not sit on the bench")

    def test_by_tj_it_pats_him(self):
        # A step out from TJ, away from the fountain.
        out = self.run_node("life => { const c = life.cat.show, a = Math.atan2(c.x - p.SQUARE.x, c.z - p.SQUARE.z);"
                            " return [p.SQUARE.x + Math.sin(a) * 1.9, p.SQUARE.z + Math.cos(a) * 1.9]; }")
        self.assertIsNone(out["place"], "it sat down instead")
        self.assertLess(out["nearCat"], 0.9, "it never came to TJ")
        self.assertTrue(out["waved"], "it never patted TJ")
        # F007: the pat is its own pose, bent low over TJ, not the hi wave.
        self.assertGreater(out["patted"], 2, "it never bent down to pat TJ")
        self.assertLess(out["patLow"], 0.9, "it bent down away from TJ")
        self.assertNotIn("noFigure", out, "the TV has no figure for a pose it showed")
        self.assertTrue(out["steerAfter"], "it did not wait for the stick after")

    def test_by_the_ball_it_kicks_it(self):
        # A step from the ball in the park, on the side away from the pond.
        out = self.run_node("life => [l.BALL.at[0] + 0.9, l.BALL.at[1]]", home=True)
        self.assertIsNone(out["place"], "it sat down instead")
        self.assertGreater(out["ballFast"], 2, "the ball was never kicked")
        self.assertGreater(out["rolled"], 1, "the ball did not roll away")
        self.assertEqual(out["ballEnd"], 0, "the ball never slowed to a stop")
        self.assertIsNone(out["ballWrong"], "the ball rolled where nobody can stand")
        self.assertTrue(out["steerAfter"], "it did not wait for the stick after")
        self.assertGreater(out["awayAt60"], 1, "the ball went home too soon")
        self.assertLess(out["awayAt240"], 0.05, "the ball never rolled home")

    def test_by_a_smiski_it_says_hi(self):
        # A step from a Smiski that walks or stands, can wave back, and has
        # nobody else and no seat, cat or ball as near to that spot. (Who
        # that is after a minute depends on everything else the town does:
        # on 2026-10-09 Smiski 8, who stood on the road east of the square,
        # moved to the city and walked there beside another.)
        out = self.run_node("life => { const doing = life.doing(), far = (x, z, at) => Math.hypot(at[0] - x, at[1] - z) > 1.2;"
                            " const i = life.folk.findIndex((o, k) => k !== 5 && !o.hidden && !o.sk && !o.order && o.job === 'folk' && o.y < 0.3"
                            " && ['walk', 'stand'].includes(doing[k]) && !p.wrongAt(o.x, o.z + 0.8)"
                            " && life.folk.every((w, j) => j === k || j === 5 || w.hidden || far(o.x, o.z + 0.8, [w.x, w.z]))"
                            " && p.PLACES.every(q => far(o.x, o.z + 0.8, q.at))"
                            " && far(o.x, o.z + 0.8, [life.cat.show.x, life.cat.show.z]) && far(o.x, o.z + 0.8, [life.ball.x, life.ball.z]));"
                            " const o = life.folk[i]; return [o.x, o.z + 0.8, i]; }", pal="spot")
        self.assertIsNone(out["place"], "it sat down instead")
        self.assertTrue(out["waved"], "it never waved")
        self.assertTrue(out["palWaved"], "the other one never waved back")
        self.assertTrue(out["steerAfter"], "it did not wait for the stick after")
        self.assertTrue(out["again"], "the same press acted twice")


if __name__ == "__main__":
    unittest.main()
