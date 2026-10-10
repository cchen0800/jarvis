"""FD005: the close camera's last way up never ends in a tall building.

When no side round a Smiski is clear, `closeAt` in close.js looks from
above as the last way. In the city that point can be inside the tall tower
or the 18 floor glass building. The pose it returns must put the camera
outside every block and above the ground, from any turn it starts at.
close.js runs here in node with no `three`, as in test_island_fly.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# A spot at the tall tower's foot in the plaza, one on the city's beach by
# the glass building, and one in the town's square (where nothing is tall).
SPOTS = "{plaza: p.cityAt(2.6, -5.1), beach: p.cityAt(-6.7, 4.5), square: [0, 6.9]}"


@unittest.skipUnless(NODE, "no node on this machine")
class TheLastWay(unittest.TestCase):

    def run_node(self, script: str):
        code = ("Promise.all([import('./design/village/close.js'), import('./design/village/plan.js')])"
                ".then(([c, p]) => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_with_every_side_blocked_the_camera_is_outside_every_block(self) -> None:
        # A ring of 24 posts, 3 away and 9 tall, blocks every side up to the
        # steepest tilt but 80. From 80 the line is clear of the ring, so only
        # the city's own buildings can catch the camera.
        out = self.run_node("""
          const out = {};
          for (const [name, [x, z]] of Object.entries(%s)) {
            const spot = [x, p.high(x, z), z];
            const ring = Array.from({length: 24}, (_, i) => ({x: x + 3 * Math.sin(i / 12 * Math.PI), z: z + 3 * Math.cos(i / 12 * Math.PI), r: 1.0, top: 9}));
            c.BLOCKS.push(...ring);
            out[name] = [];
            for (let turn = 0; turn < 360; turn += 30) {
              const q = c.closeAt(spot, turn, 1), e = c.eye(q);
              out[name].push({turn, tilt: q.tilt, far: +q.far.toFixed(2), eye: e.map(v => +v.toFixed(2)), why: c.inside(e, 1)});
            }
            c.BLOCKS.splice(c.BLOCKS.length - ring.length, ring.length);
          }
          console.log(JSON.stringify(out));
        """ % SPOTS)
        bad = [(name, q) for name, qs in out.items() for q in qs if q["why"]]
        self.assertEqual(bad, [], "the last way ends inside something")
        for name, qs in out.items():
            for q in qs:
                # Still a look from above, and no further off than twice the close distance.
                self.assertGreaterEqual(q["tilt"], 66, (name, q))
                self.assertLessEqual(q["far"], 28, (name, q))

    def test_a_clear_side_is_still_taken_before_the_last_way(self) -> None:
        # With nothing added, the square has clear sides at the first tilt.
        out = self.run_node("""
          const q = c.closeAt([0, p.high(0, 6.9), 6.9], 30, 1);
          console.log(JSON.stringify([q.tilt, q.far, c.clear(q, 1)]));
        """)
        self.assertEqual(out, [24, 14, True])
