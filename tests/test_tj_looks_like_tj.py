"""FS003: the small TJ in the square looks like Chris's cat.

Chris's photos (design/village/story/tj/) show a white, fluffy cat with a
black cap on his head, one black patch across his back, and a bushy black
tail. `makeNeko` in folk.js draws him from `TJ_COAT`; this reads both.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLK = ROOT / "design" / "village" / "folk.js"
BUILT = ROOT / "design" / "screensavers" / "78-smiski-town.html"


def light(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def neko(src: str) -> str:
    start = src.index("function makeNeko(")
    return src[start:src.index("\n}\n", start)]


class TJLooksLikeTJ(unittest.TestCase):
    def setUp(self) -> None:
        self.src = FOLK.read_text()

    def coat(self) -> dict:
        m = re.search(r"TJ_COAT = \{fur: '(#\w{6})', shade: '(#\w{6})', black: '(#\w{6})'\}", self.src)
        self.assertIsNotNone(m, "folk.js has no TJ_COAT")
        return dict(zip(("fur", "shade", "black"), m.groups()))

    def test_he_is_white_and_his_marks_are_black(self) -> None:
        coat = self.coat()
        self.assertGreater(light(coat["fur"]), 0.9)
        self.assertLess(light(coat["black"]), 0.2)

    def test_he_is_not_ginger_any_more(self) -> None:
        self.assertNotIn("#f2a65a", self.src)

    def test_the_cap_the_patch_and_the_tail_are_black(self) -> None:
        body = neko(self.src)
        for mark in ("cap", "patch", "tail"):
            self.assertRegex(body, rf"named\('{mark}', part\([^\n]*?\bblack\b", f"the {mark} is not black")

    def test_his_body_and_legs_are_white(self) -> None:
        body = neko(self.src)
        self.assertIn("body.add(part(ball, fur,", body)
        self.assertIn("g.add(new THREE.Mesh(leg, fur))", body)

    def test_the_tv_page_is_built_with_him(self) -> None:
        self.assertIn(self.coat()["fur"], BUILT.read_text())


if __name__ == "__main__":
    unittest.main()
