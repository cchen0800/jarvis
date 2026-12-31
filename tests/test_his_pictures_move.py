"""His own pictures, moving on their own pixels, with the lamps in time.

Chris, 2026-10-25, with two pictures (a couple on a hill under a pixel-sorted
sky, and a night sky seen through a ceiling of glass panes): "design a few
themes tonight that follow these photos, sync them to the lights". Then,
after a first try that drew them again as shaders: "it needs to have the same
exact amount of detail and intricacy as the photo i gave you". Then "make the
sky panes move".

What these hold. Each theme is his picture painted wide, and a shader that
moves the picture's own pixels (Picture's `motion` in
design/screensavers/picture.js) on the hour's clock. tools/picture_lamps.mjs
asks that shader what it draws beside each lamp bulb every half second of a
round (data/picture_lamps.json), and homectl/themebeats.py makes each track
a round a bulb can play, started on the same clock. So the lamps wear the
moving picture, in time with it.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import lampprog, themebeats

import server

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
LAMPS = json.loads((ROOT / "data" / "picture_lamps.json").read_text())["themes"]
MOTION = re.compile(r'<script type="x-shader/x-fragment" id="motion"([^>]*)>([\s\S]*?)</script>')


def page(theme_id: str) -> str:
    return (THEMES / f"{theme_id}.html").read_text()


def attr(tag: str, name: str) -> str:
    return re.search(name + r'="([^"]*)"', tag).group(1)


def rows() -> dict[str, dict]:
    text = (THEMES / "themes.js").read_text()
    return {r["id"]: r for r in json.loads(text[text.index("["):text.rindex("]") + 1])}


class ThePicturesAreHisTests(unittest.TestCase):

    def test_both_themes_are_listed_at_the_end_with_a_row_for_the_room(self) -> None:
        listed = rows()
        # A new theme goes at the end of the list, so the picker shows it
        # first. These two did on 2026-10-25; Skyspace, Soft knots, Clay
        # clock, the five soft shapes (2026-11-05), the twenty Future
        # themes (2026-11-18) and the seven word themes (2026-11-22) came after,
        # and the two New Year ones (2026-12-31).
        self.assertLess(len(listed) - list(listed).index("99-smear"), 40)
        self.assertEqual(list(listed).index("99-sky-panes"), list(listed).index("99-smear") + 1)
        for theme_id in ("99-smear", "99-sky-panes"):
            with self.subTest(theme_id):
                self.assertEqual(len(listed[theme_id]["lights"]), 5)
                self.assertTrue(server.THEME_FILE.match(f"{theme_id}.html"))
                self.assertTrue((THEMES / "thumbs" / f"{theme_id}.jpg").exists())

    def test_the_picture_is_his_own_painted_wide(self) -> None:
        """Nothing is drawn in its place: the page shows the picture, and the
        shader only moves it (every colour it writes comes from u_pic)."""
        for theme_id, slug in (("99-smear", "smear"), ("99-sky-panes", "sky-panes")):
            with self.subTest(theme_id):
                text = page(theme_id)
                self.assertIn(f"image: 'pictures/{slug}.jpg'", text)
                self.assertTrue((THEMES / "pictures" / f"{slug}.jpg").exists())
                self.assertTrue((THEMES / "pictures" / f"{slug}-source.webp").exists())
                self.assertIn("motion: 'motion'", text)
                shader = MOTION.search(text).group(2)
                self.assertIn("texture2D(u_pic", shader)
                self.assertIn("void scene(){", shader)
                self.assertNotIn("void main", shader)

    def test_picture_js_moves_the_pixels_on_the_hours_clock(self) -> None:
        js = (THEMES / "picture.js").read_text()
        self.assertIn("motion(cfg.motion", js)
        self.assertIn("(Date.now() % 3600000) / 1000", js)
        self.assertIn("uniform sampler2D u_pic", js)


class TheLampsWearThePictureTests(unittest.TestCase):

    def test_the_tracks_were_made_from_the_pages_as_they_are(self) -> None:
        """Change a theme's shader, its bulbs or its picture, and run
        tools/picture_lamps.mjs again, or this fails."""
        self.assertEqual(sorted(LAMPS), ["99-sky-panes", "99-smear"])
        for theme_id, spec in LAMPS.items():
            with self.subTest(theme_id):
                found = MOTION.search(page(theme_id))
                tag, src = found.group(1), found.group(2)
                image = re.search(r"\n\s*image: '([^']+)'", page(theme_id)).group(1)
                made = hashlib.sha256()
                for part in (src.encode(), attr(tag, "data-bulbs").encode(), attr(tag, "data-loop").encode(),
                             (THEMES / image).read_bytes()):
                    made.update(part)
                self.assertEqual(spec["made"], made.hexdigest()[:16])
                self.assertEqual(spec["loop"], int(attr(tag, "data-loop")))
                self.assertEqual(len(json.loads(attr(tag, "data-bulbs"))), 6)

    def test_six_bulbs_each_with_a_round_a_bulb_can_play(self) -> None:
        for theme_id in LAMPS:
            parts = themebeats.bulbs(theme_id)
            self.assertTrue(themebeats.covers(theme_id))
            self.assertEqual(sorted(parts), [(s, h) for s in range(2) for h in range(3)])
            for key, part in parts.items():
                with self.subTest(theme_id, bulb=key):
                    self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0)
                    self.assertLessEqual(len(part.program.points), lampprog.MOST_STEPS)
                    self.assertLessEqual(max(part.program.speeds), lampprog.FLASH)
                    self.assertEqual(part.keys[0][0], 0.0)
                    lampprog.check(lampprog.blob(part.program.steps(0.0)[0]))

    def test_each_bulb_follows_the_picture_beside_it_in_time(self) -> None:
        """At every half second of the round, on the clock the page draws by,
        the bulb shows nearly the colour of the moving picture beside it."""
        for theme_id, spec in LAMPS.items():
            parts = themebeats.bulbs(theme_id)
            for b in spec["bulbs"]:
                with self.subTest(theme_id, bulb=(b["side"], b["height"])):
                    part, track = parts[(b["side"], b["height"])], themebeats._track(b["track"])
                    missed = [math.dist(themebeats.colour(part, j * spec["step"] * 1000), c) for j, c in enumerate(track)]
                    self.assertLess(sum(missed) / len(missed), 20)
                    self.assertLess(max(missed), 60)

    def test_the_light_over_the_panes_reaches_the_left_lamp_first(self) -> None:
        """The rose light crosses from the left lamp to the right one: each
        top bulb is reddest when it passes, the left one first."""
        spec = LAMPS["99-sky-panes"]

        def reddest(side: int) -> float:
            track = themebeats._track(next(b for b in spec["bulbs"] if (b["side"], b["height"]) == (side, 0))["track"])
            first = track[:len(track) // 2]          # the first minute: the rose pass
            return max(range(len(first)), key=lambda j: first[j][0] - first[j][2] / 2) * spec["step"]

        self.assertLess(reddest(0), reddest(1))
        self.assertLess(reddest(1) - reddest(0), 45)

    def test_a_bulb_that_never_changes_holds_its_colour_in_a_short_round(self) -> None:
        start, loop, keys, program = themebeats.picture_round("2a4d91" * 240, .5, 120)
        self.assertEqual((start, loop), (0.0, themebeats.STILL_LOOP))
        self.assertEqual(keys[0][1], (0x2a, 0x4d, 0x91))
        self.assertLessEqual(len(program.points), lampprog.MOST_STEPS)


if __name__ == "__main__":
    unittest.main()
