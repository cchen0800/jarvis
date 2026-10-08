"""T031d: while the stick walks your Smiski, the TV's camera follows it.

The town (life.js), the game (game.js) and the close camera (close.js) run
here in node with no `three`, the way the TV runs them. The camera here is
the close camera's pose; the picture is worked out from it with the lens of
plan.js `ORBIT` at 16 by 9.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# Pip (body 5) walks to the square's front (c4), then the stick pushes it
# left across the square for 6 seconds, the phone's 10 pushes a second, and
# lets go. The camera follows from a circle pose, the way theme.html asks it
# (`game.steering()` is the wait). FRAMES of 30 a second.
PLAY = """
  const life = l.makeLife({seed: 7}), game = g.makeGame(life), dt = 1 / 30;
  const me = (n, more) => game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'c4'}], ...more});
  me(1);
  life.skip(120);
  const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
  const t2 = Math.tan(p.ORBIT.lens * Math.PI / 360);
  // Where a point is in the picture: -1 to 1 each way, 0 the middle.
  const seen = (q, pt) => {
    const e = c.eye(q), f = q.aim.map((v, i) => v - e[i]), n = Math.hypot(...f), fw = f.map(v => v / n);
    let r = [fw[2], 0, -fw[0]]; const rn = Math.hypot(...r); r = r.map(v => -v / rn);
    const u = [r[1] * fw[2] - r[2] * fw[1], r[2] * fw[0] - r[0] * fw[2], r[0] * fw[1] - r[1] * fw[0]];
    const d = pt.map((v, i) => v - e[i]), z = d.reduce((s, v, i) => s + v * fw[i], 0);
    return [d.reduce((s, v, i) => s + v * r[i], 0) / z / (t2 * 16 / 9), d.reduce((s, v, i) => s + v * u[i], 0) / z / t2];
  };
  let n = 2, f = null, t = 0, eyes = [], worst = 0, near = 0, bad = [], letGo = null, back = null, walked = 0;
  const from = game.spot(5);
  const frame = () => {
    life.step(dt); t += dt;
    if (game.steering() !== null && !(f && !f.out())) f = c.makeClose(() => game.spot(5), c.FOLLOW, null, () => game.steering() === 5);
    const q = f && f.step(dt, circle);
    if (f && !q) { f = null; if (back === null) back = t; }
    const pose = q || circle, e = c.eye(pose);
    eyes.push(e);
    if (c.inside(e)) bad.push(+t.toFixed(2));
    if (q && q.k === 1) {
      near++;
      const s = game.spot(5), [x, y] = seen(q, s), [x2, y2] = seen(q, [s[0], s[1] + 0.7, s[2]]);
      worst = Math.max(worst, Math.abs(x), Math.abs(y), Math.abs(x2), Math.abs(y2));
    }
  };
  for (let i = 0; i < 180; i++) { if (i % 3 === 0) me(n, {steer: {n: n++, who: 'owner', x: -1, y: 0}}); frame(); }
  walked = Math.hypot(game.spot(5)[0] - from[0], game.spot(5)[2] - from[2]);
  me(n, {let_go: {n: n++}}); letGo = t;
  WAIT
  for (let i = 0; i < 30 * 14 && back === null; i++) frame();
  const moves = eyes.slice(1).map((e, i) => Math.hypot(...e.map((v, j) => v - eyes[i][j])));
  let ratio = 0;
  for (let i = 1; i < moves.length; i++) if (moves[i - 1] > 0.01) ratio = Math.max(ratio, moves[i] / moves[i - 1]);
  console.log(JSON.stringify({walked, near, worst, ratio, bad, letGo, back, fly: c.FOLLOW.fly, most: Math.max(...moves)}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class TheCameraFollows(unittest.TestCase):

    def run_node(self, script: str):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js'),"
                " import('./design/village/plan.js'), import('./design/village/close.js')])"
                ".then(([l, g, p, c]) => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_it_follows_across_the_square_and_flies_back_8_seconds_after_let_go(self) -> None:
        out = self.run_node(PLAY.replace("WAIT", ""))
        self.assertGreater(out["walked"], 4, "the stick did not walk it across the square")
        self.assertGreater(out["near"], 100, "the camera never came close")
        self.assertLessEqual(out["worst"], 1 / 3, "it left the middle third of the picture")
        self.assertLessEqual(out["ratio"], 3, "a frame's move was over 3 times the one before")
        self.assertEqual(out["bad"], [], "the camera went under the ground or into a house")
        self.assertIsNotNone(out["back"], "it never flew back to the circle")
        self.assertAlmostEqual(out["back"] - out["letGo"], 8 + out["fly"], delta=0.2,
                               msg="it flies back 8 seconds after the last push")

    def test_a_push_while_it_waits_starts_the_8_seconds_again(self) -> None:
        # 5 seconds after let go, one more push and let go: the camera stays
        # and flies back 8 seconds after that push, not after the first.
        out = self.run_node(PLAY.replace("WAIT", """
          for (let i = 0; i < 150; i++) frame();
          me(n, {steer: {n: n++, who: 'owner', x: 1, y: 0}}); frame(); frame();
          me(n, {let_go: {n: n++}}); letGo = t;
        """))
        self.assertIsNotNone(out["back"])
        self.assertAlmostEqual(out["back"] - out["letGo"], 8 + out["fly"], delta=0.2)
        self.assertLessEqual(out["ratio"], 3)

    def test_steered_round_by_the_houses_it_never_looks_straight_down(self) -> None:
        # F011: Pip walks to c5, between houses, and the stick turns it round
        # in a circle for 8 seconds. The follow used to climb to 81 degrees
        # there, straight down on a green dot. Now it looks down 60 at most
        # (a frame may go a little over, to stay out of a roof) and sees Pip.
        out = self.run_node("""
          const life = l.makeLife({seed: 7}), game = g.makeGame(life), dt = 1 / 30;
          const me = (n, more) => game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'c5'}], ...more});
          me(1); life.skip(120);
          const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
          let n = 2, f = null, top = 0, seen = 0, near = 0, named = 0;
          for (let i = 0; i < 240; i++) {
            if (i % 3 === 0) me(n, {steer: {n: n++, who: 'owner', x: +Math.sin(i / 20).toFixed(2), y: +Math.cos(i / 20).toFixed(2)}});
            life.step(dt);
            if (game.steering() !== null && !(f && !f.out())) f = c.makeClose(() => game.spot(5), c.FOLLOW, null, () => game.steering() === 5);
            const q = f && f.step(dt, circle);
            if (q && q.k === 1) { near++; top = Math.max(top, q.tilt); if (c.clear(q, 0)) seen++; if (c.inTheWay(q).length) named++; }
          }
          console.log(JSON.stringify({near, top, seen: seen / Math.max(1, near), named}));
        """)
        self.assertGreater(out["near"], 150, "the camera never came close")
        self.assertLessEqual(out["top"], 63, "the follow looked straight down")
        self.assertGreaterEqual(out["seen"], 0.95, "a roof hid your Smiski")
        self.assertEqual(out["named"], 0, "F015: a house was named in the way where none is")

    def test_at_its_own_door_the_houses_in_the_way_are_named(self) -> None:
        # F015: Pip walks to the door of house 7, in a lane between three
        # houses, and the stick turns it round for 8 seconds. No calm turn
        # of the camera sees it there, so close.js names the houses on the
        # line, for the page to fade. With those left out the line is clear
        # in at least 90% of the close frames, and the tilt is as before.
        out = self.run_node("""
          const life = l.makeLife({seed: 7}), game = g.makeGame(life), dt = 1 / 30;
          const me = (n, more) => game.take({smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'h7'}], ...more});
          me(1); life.skip(120);
          const start = game.spot(5);
          const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
          let n = 2, f = null, top = 0, plain = 0, faded = 0, near = 0, houses = new Set(), far = 0;
          for (let i = 0; i < 240; i++) {
            if (i % 3 === 0) me(n, {steer: {n: n++, who: 'owner', x: +Math.sin(i / 20).toFixed(2), y: +Math.cos(i / 20).toFixed(2)}});
            life.step(dt);
            if (game.steering() !== null && !(f && !f.out())) f = c.makeClose(() => game.spot(5), c.FOLLOW, null, () => game.steering() === 5);
            const q = f && f.step(dt, circle);
            if (q && q.k === 1) {
              near++; top = Math.max(top, q.tilt);
              const way = c.inTheWay(q);
              way.forEach(h => houses.add(h));
              far = Math.max(far, ...way.map(h => Math.hypot(p.HOUSES[h].x - q.aim[0], p.HOUSES[h].z - q.aim[2])));
              if (c.clear(q, 0)) plain++;
              if (c.clear(q, 0, way)) faded++;
            }
          }
          console.log(JSON.stringify({start, near, top, plain: plain / Math.max(1, near), faded: faded / Math.max(1, near), houses: [...houses], far}));
        """)
        self.assertLess(abs(out["start"][0] - 8.2) + abs(out["start"][2] + 12.2), 1, "Pip did not start at its door")
        self.assertGreater(out["near"], 150, "the camera never came close")
        self.assertLess(out["plain"], 0.9, "the lane no longer hides Pip; this test proves nothing")
        self.assertGreaterEqual(out["faded"], 0.9, "a house in the way was not named")
        self.assertLessEqual(out["top"], 63, "the follow looked straight down")
        self.assertLessEqual(out["far"], 8, "a house far from Pip was named")

    def test_the_tv_page_follows_on_a_steer(self) -> None:
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("view.follow(() => play.spot(b), () => play.steering() === b)", theme)
        self.assertIn("play.take(d.island); seek(); follow();", theme)
        orbit = (ROOT / "design" / "village" / "orbit.js").read_text()
        self.assertIn("makeClose(spot, FOLLOW, from, wait)", orbit)
        built = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn("FOLLOW", built, "build_theme.py was run")

    def test_a_house_in_the_way_fades_on_the_tv(self) -> None:
        # F015b: each house is marked, so the one mesh of the town can fade
        # it alone, and the page fades what close.js names each frame while
        # the camera is close. design/village/fade_check.mjs proves it in a
        # real Chrome.
        town = (ROOT / "design" / "village" / "town.js").read_text()
        self.assertIn("g.userData.house = i;", town)
        self.assertIn("town.userData.fade = (way, dt) =>", town)
        ink = (ROOT / "design" / "village" / "ink.js").read_text()
        self.assertIn("root.userData.gone = gone.value;", ink)
        self.assertIn("uGone[int(aHouse + 0.5)]", ink)
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("land.userData.fade(p ? close.inTheWay(p) : [], dt)", theme)
        self.assertIn("view.step(dt);\n  fadeHouses(dt);", theme)
        orbit = (ROOT / "design" / "village" / "orbit.js").read_text()
        self.assertIn("closePose: () =>", orbit)
        for built in ("design/screensavers/78-smiski-town.html", "livingroom/public/games/island.js"):
            self.assertIn("fadeHouses", (ROOT / built).read_text(), f"{built} was not built")


if __name__ == "__main__":
    unittest.main()
