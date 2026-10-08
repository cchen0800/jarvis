"""T031: the phone's stick walks your Smiski on the TV.

A `steer` from the door reaches the TV page's game (game.js), which turns
the push into a way on the ground and hands it to the town (life.js
`steer`). The town runs here in node with no `three`, the way the TV runs
it. The walk stops at the sea, at a house and at a wall, by the same test
map_check.mjs uses (plan.js `wrongAt` and `wayWrong`), and the 50 keep
walking about.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# Play one steered walk: the player's Smiski (body 5) walks to `start`,
# then the stick pushes `way` (x right, y down; with no camera, up is -z)
# for `secs` seconds at 15 steps a second, the way the phone sends it.
WALK = """
  const life = l.makeLife({seed: 7}), game = g.makeGame(life);
  const me = (n, more) => game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: START}], ...more});
  me(1);
  life.skip(120);
  const who = life.folk[5], from = [who.x, who.z];
  const others = life.folk.filter((w, i) => i !== 5).map(w => [w.x, w.z]);
  me(2, {steer: {n: 2, who: 'owner', x: WAY[0], y: WAY[1]}});
  const bad = [];
  let moved = 0, still = 0, last = [who.x, who.z];
  for (let t = 0; t < SECS; t += 1 / 15) {
    life.step(1 / 15);
    const w = p.wrongAt(who.x, who.z);
    if (w) bad.push(w);
    const d = Math.hypot(who.x - last[0], who.z - last[1]);
    moved = Math.max(moved, d); still = d < 1e-9 ? still + 1 : 0;
    last = [who.x, who.z];
  }
  const l2 = Math.hypot(...WAY), ux = WAY[0] / l2, uz = WAY[1] / l2;
  const ahead = p.wayWrong(who.x, who.z, who.x + ux * 0.7, who.z + uz * 0.7);
  const walked = life.folk.filter((w, i) => i !== 5).filter((w, k) => Math.hypot(w.x - others[k][0], w.z - others[k][1]) > 0.5).length;
  // Let go: it stands where it is.
  me(3, {let_go: {n: 3}});
  const at = [who.x, who.z];
  life.skip(5);
  const after = Math.hypot(who.x - at[0], who.z - at[1]);
  console.log(JSON.stringify({from, to: [who.x, who.z], far: Math.hypot(who.x - from[0], who.z - from[1]),
    bad, moved, still, ahead, walked, after, doing: life.doing()[5]}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class Steering(unittest.TestCase):

    def run_node(self, script: str):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js'),"
                " import('./design/village/plan.js')]).then(([l, g, p]) => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def walk(self, start: str, way: str, secs: int = 40):
        return self.run_node(WALK.replace("START", json.dumps(start)).replace("WAY", way).replace("SECS", str(secs)))

    def stops(self, out, why: str) -> None:
        self.assertGreater(out["far"], 0.5, "it never walked")
        self.assertEqual(out["bad"], [], "it stood where nobody can stand")
        self.assertGreater(out["still"], 15, "it did not stop")
        self.assertIsNotNone(out["ahead"], "it stopped with nothing in front of it")
        self.assertIn(why, out["ahead"])
        self.assertLessEqual(out["moved"], 0.4, "a step popped")
        self.assertGreater(out["walked"], 30, "the 50 stood still")
        self.assertLess(out["after"], 1e-9, "it walked on after let go")

    def test_up_the_stick_is_away_from_the_camera(self) -> None:
        out = self.run_node("""
          const r = v => v.map(n => Math.round(n * 1000) / 1000 + 0);
          console.log(JSON.stringify([r(g.steerWay({x: 0, y: -1})), r(g.steerWay({x: 1, y: 0})),
            r(g.steerWay({x: 0, y: -1}, [1, 0])), r(g.steerWay({x: 1, y: 0}, [1, 0])), r(g.steerWay({x: 3, y: 4}))]));
        """)
        # No camera: it looks to -z. A camera that looks to +x: up is +x, right is +z.
        self.assertEqual(out, [[0, -1], [1, 0], [1, 0], [0, 1], [0.6, 0.8]])

    def test_it_stops_at_the_sea(self) -> None:
        # From the end of the pier, straight out (down the stick is +z, the pier's way).
        self.stops(self.walk("j3", "[0, 1]"), "sea")

    def first_way_to(self, why: str):
        """The first point of the walks with `why` (a house, a jump of the
        ground) ahead on a straight line, 1.5 to 4 units off, and nothing else
        before it. Straight along x or z: a push at a slant slides along a
        wall (life.js `steerStep`) and does not stop."""
        return self.run_node("""
          for (const [n, [x, z]] of Object.entries(p.NODES)) for (const u of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            if (p.wrongAt(x, z) || p.wayWrong(x, z, x + u[0] * 1.5, z + u[1] * 1.5)) continue;
            const w = p.wayWrong(x, z, x + u[0] * 4, z + u[1] * 4);
            if (w && w.includes(WHY)) { console.log(JSON.stringify([n, u])); process.exit(0); }
          }
          console.log('null');
        """.replace("WHY", json.dumps(why)))

    def test_it_stops_at_a_house(self) -> None:
        start, way = self.first_way_to("house")
        self.stops(self.walk(start, json.dumps(way), 20), "house")

    def test_it_stops_at_a_wall(self) -> None:
        start, way = self.first_way_to("jump")
        self.stops(self.walk(start, json.dumps(way), 20), "jump")

    def test_a_full_push_runs_two_and_a_half_times_a_walk(self) -> None:
        # Chris, 2026-10-07: "they need to walk 2.5x faster". A full push
        # runs at 2.5 times the walk's speed; a soft one walks, slower.
        out = self.run_node("""
          const life = l.makeLife({seed: 7}), game = g.makeGame(life);
          let open = null;
          for (const [n, [x, z]] of Object.entries(p.NODES)) for (const u of [[1, 0], [-1, 0], [0, 1], [0, -1]])
            if (!open && !p.wrongAt(x, z) && !p.wayWrong(x, z, x + u[0] * 4, z + u[1] * 4)) open = [n, u];
          game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: open[0]}]});
          life.skip(120);
          const who = life.folk[5], go = k => {
            const from = [who.x, who.z];
            life.steer(5, [open[1][0] * k, open[1][1] * k]);
            for (let i = 0; i < 15; i++) life.step(1 / 15);   // one second
            const far = Math.hypot(who.x - from[0], who.z - from[1]), gait = who.gait;
            life.steer(5, null);
            return [far / (l.GAITS.walk.speed * who.pace), gait];
          };
          const full = go(1);
          life.skip(3);
          open[1] = open[1].map(v => -v);   // back the way it came, still open
          console.log(JSON.stringify({full, soft: go(0.5)}));
        """)
        self.assertAlmostEqual(out["full"][0], 2.5, delta=0.15)
        self.assertEqual(out["full"][1], "run")
        self.assertAlmostEqual(out["soft"][0], 1.25, delta=0.1)
        self.assertEqual(out["soft"][1], "walk")

    def test_a_push_with_no_player_walks_nobody(self) -> None:
        out = self.run_node("""
          const life = l.makeLife({seed: 7}), game = g.makeGame(life);
          const before = life.folk.map(w => w.order);
          game.take({smiskis: [], steer: {n: 1, who: 'owner', x: 1, y: 0}});
          life.steer(5, [1, 0]);   // not a player's Smiski: the town keeps it
          console.log(JSON.stringify([life.folk.filter(w => w.stick).length, game.steered()]));
        """)
        self.assertEqual(out, [0, None])


if __name__ == "__main__":
    unittest.main()
