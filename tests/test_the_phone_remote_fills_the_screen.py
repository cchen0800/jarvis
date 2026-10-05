"""The phone remote fills the iPhone's screen, top to bottom.

On 2026-10-04 Chris sent a picture of the remote opened from his Home Screen
(iOS 27): a dark fade over the top of the wallpaper and a black strip 68
points tall at the bottom. Both come from how iOS shows a Home Screen web
app, and neither shows on a Mac. tools/phone_sim/ opens the page the same
way in the iPhone simulator; these tests hold the three fixes in place."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "web" / "remote.css").read_text()
PAGE = (ROOT / "web" / "remote.js").read_text()
APP = (ROOT / "JarvisRemote" / "JarvisRemote" / "RemoteScreen.swift").read_text()


class TheBottom(unittest.TestCase):
    def test_the_home_screen_page_is_as_tall_as_the_screen(self):
        # iOS lays the Home Screen page out one status bar short. A page of
        # the screen's own height (lvh) leaves no black strip under it.
        rule = re.search(r"@media \(display-mode: standalone\) \{\s*html \{([^}]*)\}", CSS)
        self.assertIsNotNone(rule, "the Home Screen rule is gone")
        self.assertIn("min-height: 100lvh", rule.group(1))


class TheTop(unittest.TestCase):
    def test_the_body_wears_the_colour_at_the_top_of_the_picture(self):
        # iOS paints the body's colour behind the status bar. It reads the
        # body, not the html element: measured in the simulator.
        body = re.search(r"\nbody \{(.*?)\n\}", CSS, re.S)
        self.assertIsNotNone(body)
        self.assertIn("background: var(--top-tint, #05070c)", body.group(1))
        self.assertIn("root.setProperty('--top-tint', t.top)", PAGE)

    def test_a_sample_kept_from_before_is_taken_again(self):
        self.assertIn("if (!t || !t.top)", PAGE, "an old sample has no top colour")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_top_colour_is_the_middle_of_the_top_rows(self):
        start = PAGE.index("  function topOf(d) {")
        source = PAGE[start:PAGE.index("\n  }\n", start) + 4]
        script = source + """
          const d = new Uint8ClampedArray(32 * 32 * 4).fill(200);
          for (let row = 0; row < 3; row++) for (let col = 8; col < 24; col++) {
            const i = (row * 32 + col) * 4; d[i] = 10; d[i + 1] = 40; d[i + 2] = 50;
          }
          console.log(JSON.stringify(topOf(d)));
        """
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), "rgb(10, 40, 50)")

    def test_the_iphone_app_draws_no_fade_of_its_own(self):
        edges = re.search(r"if #available\(iOS 26\.0, \*\) \{(.*?)\n        \}", APP, re.S)
        self.assertIsNotNone(edges, "the app no longer hides the scroll edge fade")
        for edge in ("topEdgeEffect", "bottomEdgeEffect", "leftEdgeEffect", "rightEdgeEffect"):
            self.assertIn(edge, edges.group(1))
        self.assertIn("edge.isHidden = true", edges.group(1))


if __name__ == "__main__":
    unittest.main()
