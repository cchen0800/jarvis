"""T029: a tap on the phone's map flies the TV's camera to that place.

The flight is close.js with its `PLACE` numbers, so it runs here in node
with no `three`, the same way the TV runs it. orbit.js gives it the
circle's pose each frame; here the circle is a fixed pose like it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# The square's front, the end of the pier, the tower, the mountain top, the
# lighthouse and the pond: the five corners of the island and its middle.
PLACES = ["c4", "j3", "x2", "o2", "t2", "pc"]


@unittest.skipUnless(NODE, "no node on this machine")
class TheFlight(unittest.TestCase):

    def run_node(self, script: str):
        code = ("Promise.all([import('./design/village/close.js'), import('./design/village/game.js'),"
                " import('./design/village/plan.js')]).then(([c, g, p]) => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_a_node_is_a_spot_on_the_ground_and_a_bad_name_is_nothing(self) -> None:
        out = self.run_node("""
          console.log(JSON.stringify([g.flyTo('c4'), p.high(0, 6.9), g.flyTo('nope'),
            g.flyTo('__proto__'), g.flyTo(4), g.flyTo(null)]));
        """)
        self.assertEqual(out[0], [0, out[1], 6.9])
        self.assertEqual(out[2:], [None, None, None, None])

    def test_each_place_is_reached_quickly_and_never_from_inside_the_ground_or_a_house(self) -> None:
        out = self.run_node("""
          const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
          const out = {};
          for (const to of %s) {
            const at = g.flyTo(to), f = c.makeClose(() => at, c.PLACE), dt = 1 / 30;
            let t = 0, q, bad = [], there = null, last = null, most = 0;
            while ((q = f.step(dt, circle))) {
              t += dt;
              const e = c.eye(q), why = c.inside(e);
              if (why) bad.push([+t.toFixed(2), why]);
              if (last) most = Math.max(most, Math.hypot(...e.map((v, i) => v - last[i])));
              last = e;
              if (there === null && q.k === 1) there = {t, miss: Math.hypot(...q.aim.map((v, i) => v - at[i])), far: q.far};
            }
            out[to] = {bad, there, end: t, most};
          }
          console.log(JSON.stringify({out, place: c.PLACE}));
        """ % json.dumps(PLACES))
        place = out["place"]
        self.assertGreaterEqual(place["fly"], 0.8, "the bar: a fly takes 0.8 to 2 seconds")
        self.assertLessEqual(place["fly"], 2)
        for to, r in out["out"].items():
            with self.subTest(to):
                self.assertEqual(r["bad"], [], "the camera went under the ground or into a house")
                self.assertIsNotNone(r["there"], "the camera never got there")
                self.assertLessEqual(r["there"]["t"], place["fly"] + 0.05)
                self.assertLess(r["there"]["miss"], 0.01, "it looks at the place")
                self.assertAlmostEqual(r["there"]["far"], place["far"])
                self.assertAlmostEqual(r["end"], place["fly"] * 2 + place["stay"], delta=0.1,
                                       msg="it stays, then goes back to the circle")
                self.assertLess(r["most"], 6, "no frame jumps")

    def test_a_second_tap_sets_off_from_where_the_camera_is(self) -> None:
        # Halfway to the pier, a tap on the lighthouse. Without `from`, the
        # new flight starts at the circle, and the camera jumps back.
        out = self.run_node("""
          const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
          const dt = 1 / 30, first = c.makeClose(() => g.flyTo('j3'), c.PLACE);
          let q, last, moves = [];
          for (let i = 0; i < 30; i++) q = first.step(dt, circle);
          last = c.eye(q);
          const second = c.makeClose(() => g.flyTo('t2'), c.PLACE, q);
          for (let i = 0; i < 80; i++) {
            const e = c.eye(second.step(dt, circle));
            moves.push(Math.hypot(...e.map((v, j) => v - last[j])));
            last = e;
          }
          console.log(JSON.stringify(moves));
        """)
        self.assertLess(out[0], 1, "the first frame of the new flight is where the old one was")
        self.assertLess(max(out), 6)

    def test_a_drag_after_a_fly_turns_round_the_place_and_then_flies_back(self) -> None:
        # F005: fly to the square, then drag 30 degrees round in one second,
        # hold 8 seconds, and fly back to the circle. Each frame's move is
        # at most 3 times the one before (while it moves), and the camera is
        # never in the ground or a house.
        out = self.run_node("""
          const circle = {turn: 30, tilt: p.ORBIT.tilt, far: 110, aim: [p.MIDDLE[0], 2, p.MIDDLE[1]]};
          const dt = 1 / 30, to = g.flyTo('c4'), f = c.makeClose(() => to, c.PLACE);
          let q; for (let i = 0; i < 90; i++) q = f.step(dt, circle);
          const focus = {aim: q.aim, far: q.far}, start = {turn: q.turn, tilt: q.tilt, zoom: 1};
          const eyes = [c.eye(q)], bad = [];
          const look = g.lookFrom(start), seen = [];
          for (let i = 1; i <= 30; i++) {
            const at = look({turn: i, tilt: 0, zoom: 1, drag: 5});
            const r = c.round(at, focus); seen.push(r);
            eyes.push(c.eye(r));
          }
          for (let i = 0; i < 240; i++) eyes.push(c.eye(c.round(look({turn: 30, tilt: 0, zoom: 1, drag: 5}), focus)));
          const back = c.makeBack(seen.at(-1));
          let b; while ((b = back.step(dt, circle))) eyes.push(c.eye(b));
          eyes.push(c.eye(circle));
          for (const e of eyes) if (c.inside(e)) bad.push(e);
          const moves = eyes.slice(1).map((e, i) => Math.hypot(...e.map((v, j) => v - eyes[i][j])));
          let ratio = 0;
          for (let i = 1; i < moves.length; i++) if (moves[i - 1] > 0.01) ratio = Math.max(ratio, moves[i] / moves[i - 1]);
          const angle = e => Math.atan2(e[0] - focus.aim[0], e[2] - focus.aim[2]) * 180 / Math.PI;
          console.log(JSON.stringify({turned: angle(eyes[30]) - angle(eyes[0]), at: seen.at(-1).aim, to, bad,
            ratio, last: moves.at(-1), backAt: c.PLACE.fly}));
        """)
        self.assertAlmostEqual(out["turned"], 30, delta=0.01, msg="it turned 30 degrees round the square")
        self.assertLess(max(abs(a - b) for a, b in zip(out["at"], out["to"])), 0.01, "round the square, not the middle")
        self.assertEqual(out["bad"], [])
        self.assertLessEqual(out["ratio"], 3, "no frame's move is over 3 times the one before")
        self.assertLess(out["last"], 6, "the flight back ends on the circle")

    def test_the_tv_page_turns_round_a_place_on_a_look(self) -> None:
        orbit = (ROOT / "design" / "village" / "orbit.js").read_text()
        self.assertIn("pose = round(at, focus)", orbit)
        self.assertIn("start(from => makeBack(from))", orbit)
        built = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn("makeBack", built, "build_theme.py was run")

    def test_the_tv_page_flies_on_a_fly(self) -> None:
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("game.flyTo(f.to)", theme)
        self.assertIn("view.fly(at)", theme)
        orbit = (ROOT / "design" / "village" / "orbit.js").read_text()
        self.assertIn("fly(to) { start(from => makeClose(() => to, PLACE, from)); }", orbit)
        built = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn("flyTo", built, "build_theme.py was run")


if __name__ == "__main__":
    unittest.main()
