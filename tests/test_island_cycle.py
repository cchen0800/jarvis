"""Day and night on the island, as in Minecraft (D001).

`design/village/cycle.js` turns the sky once in 20 minutes from the real
time. A test here runs it in node for every second of two cycles and checks
the four parts last 10, 1.5, 7 and 1.5 minutes, that nothing jumps from one
second to the next, that night is never black, and that the build puts the
cycle in the island app and not in theme 78.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest

from homectl import config

NODE = shutil.which("node")
APP = config.APP_DIR
CYCLE = APP / "design" / "village" / "cycle.js"


def seconds() -> list[dict]:
    """The sky at each second of two whole cycles, from an odd start."""
    code = (f"import {{phase, tint}} from '{CYCLE}';"
            "const out = [], t0 = Date.UTC(2026, 9, 7, 23, 51, 0);"
            "for (let s = 0; s <= 2400; s++) { const p = phase(t0 + s * 1000); out.push({...p, tint: tint(p)}); }"
            "console.log(JSON.stringify(out));")
    run = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


@unittest.skipUnless(NODE, "no node on this machine")
class TheSkyTurnsEveryTwentyMinutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sky = seconds()

    def test_the_four_parts_last_10_15_7_and_15_minutes(self) -> None:
        # Count the seconds of each part in one cycle (the first 1200).
        count: dict[str, int] = {}
        for p in self.sky[:1200]:
            count[p["part"]] = count.get(p["part"], 0) + 1
        self.assertEqual(count, {"day": 600, "sunset": 90, "night": 420, "sunrise": 90})

    def test_the_parts_come_in_order(self) -> None:
        runs = [self.sky[0]["part"]]
        for p in self.sky:
            if p["part"] != runs[-1]:
                runs.append(p["part"])
        order = ["day", "sunset", "night", "sunrise"]
        for a, b in zip(runs, runs[1:]):
            self.assertEqual(order[(order.index(a) + 1) % 4], b, runs)

    def test_23_51_is_minute_11_of_the_cycle(self) -> None:
        # 23:51 is 1431 minutes past midnight, and 1431 modulo 20 is 11.
        self.assertAlmostEqual(self.sky[0]["minute"], 11, places=6)
        self.assertEqual(self.sky[0]["part"], "sunset")

    def test_nothing_jumps_from_one_second_to_the_next(self) -> None:
        for a, b in zip(self.sky, self.sky[1:]):
            self.assertLessEqual(abs(a["dark"] - b["dark"]), 0.02, (a, b))
            self.assertLessEqual(abs(a["warm"] - b["warm"]), 0.04, (a, b))
            for x, y in zip(a["tint"], b["tint"]):
                self.assertLessEqual(abs(x - y), 6, (a, b))   # 2% of the way a second
            for body in ("sun", "moon"):
                if a[body] is not None and b[body] is not None:
                    self.assertLessEqual(abs(a[body] - b[body]), 0.01, (body, a, b))

    def test_the_sun_and_moon_rise_and_set_at_the_edges(self) -> None:
        # A body only comes up near 0 and only goes down near 1, so it never
        # pops into the middle of the sky.
        for a, b in zip(self.sky, self.sky[1:]):
            for body in ("sun", "moon"):
                if a[body] is None and b[body] is not None:
                    self.assertLess(b[body], 0.01, (body, b))
                if a[body] is not None and b[body] is None:
                    self.assertGreater(a[body], 0.99, (body, a))

    def test_day_is_bright_and_night_is_deep_blue_never_black(self) -> None:
        day = [p for p in self.sky if p["part"] == "day"]
        night = [p for p in self.sky if p["part"] == "night"]
        self.assertTrue(all(p["tint"] == [255, 255, 255] and p["moon"] is None for p in day))
        for p in night:
            r, g, b = p["tint"]
            self.assertGreater(b, r)            # blue, not grey
            self.assertGreaterEqual(min(r, g, b), 80)   # never black
            self.assertIsNone(p["sun"])
            self.assertIsNotNone(p["moon"])


def bands(rows: list[float]) -> list[dict]:
    """makeSky drawn at noon with the sea line at each row, on a pretend
    page: the band of sky's height and whether the sun shows."""
    code = (f"import {{phase, makeSky}} from '{CYCLE}';"
            "const el = () => ({style: {}, after(d) {}, append(d) {}});"
            "globalThis.document = {createElement: el};"
            "const made = []; const make = document.createElement;"
            "document.createElement = () => { const d = make(); made.push(d); return d; };"
            "const sky = makeSky(el()), noon = phase(5 * 60000);"
            f"const out = {json.dumps(rows)}.map(row => {{ sky.show(noon, row);"
            "  return {row, band: made[1].style.height, sun: made[3].style.display}; });"
            "console.log(JSON.stringify(out));")
    run = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


@unittest.skipUnless(NODE, "no node on this machine")
class TheSunStaysInTheSky(unittest.TestCase):
    # F009: in a close view the sea line is above the top of the picture.
    # The band of sky was held at 120 px at least, so the sun sat in it as a
    # half disc on the ground. The band must end at the real sea line.
    def test_the_band_of_sky_ends_at_the_real_sea_line(self) -> None:
        for b in bands([-900, -40, 0, 60, 119, 300, 520]):
            self.assertEqual(b["band"], f"{max(0, round(b['row']))}px", b)

    def test_no_sun_when_the_sea_line_is_off_the_top(self) -> None:
        for b in bands([-900, -40, 0]):
            self.assertEqual(b["sun"], "none", b)
        for b in bands([300, 520]):
            self.assertEqual(b["sun"], "", b)


def shades(minute: float, in_picture: bool) -> str:
    """makeSky at a minute of the cycle: whether its page tint shows."""
    code = (f"import {{phase, makeSky}} from '{CYCLE}';"
            "const el = () => ({style: {}, after(d) {}, append(d) {}});"
            "globalThis.document = {createElement: el};"
            "const made = []; const make = document.createElement;"
            "document.createElement = () => { const d = make(); made.push(d); return d; };"
            f"makeSky(el()).show(phase({minute} * 60000), 400, {json.dumps(in_picture)});"
            "console.log(JSON.stringify(made[0].style.display));")
    run = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=30)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


@unittest.skipUnless(NODE, "no node on this machine")
class TheLampsGlowOverTheNight(unittest.TestCase):
    # D002b: in the soft toy look the 3D picture multiplies the tint in
    # itself (ink.js `plain`) and then draws the lamps, the lit windows and
    # the lighthouse's beam over it. The page's tint must then stay off, or
    # the glows are darkened again and the town is dark twice.
    def test_the_page_tint_is_off_when_the_picture_draws_it(self) -> None:
        for minute in (11, 15, 19):
            self.assertEqual(shades(minute, True), "none", minute)

    def test_the_page_tint_still_shows_for_the_drawn_look(self) -> None:
        for minute in (11, 15, 19):
            self.assertEqual(shades(minute, False), "", minute)

    def test_the_app_draws_the_glows_after_the_tint(self) -> None:
        app = (APP / "livingroom" / "public" / "games" / "island.js").read_text()
        self.assertIn("plain(renderer, scene, view.camera, nightTint)", app, "run python3 design/village/build_theme.py")
        self.assertIn("layers.set(GLOW)", app)


class OnlyTheAppTurns(unittest.TestCase):
    def test_the_app_has_the_cycle_and_theme_78_does_not(self) -> None:
        theme = (APP / "design" / "screensavers" / "78-smiski-town.html").read_text()
        app = (APP / "livingroom" / "public" / "games" / "island.js").read_text()
        self.assertTrue("const cycle = (() =>" in app, "run python3 design/village/build_theme.py")
        self.assertFalse("const cycle = (() =>" in theme, "theme 78 must keep the day")

    def test_a_change_of_look_at_night_does_not_flash_the_day(self) -> None:
        # The night is a page layer laid right after the canvas (makeSky).
        # The old picture of a change of look is a copy of the canvas, so
        # it has no night in it: it must sit right after the canvas too,
        # under the night and the fog, or the town flashes bright for a
        # second at night.
        app = (APP / "livingroom" / "public" / "games" / "island.js").read_text()
        fade = app.split("function show(name, fade)", 1)[1].split("setLook(name", 1)[0]
        self.assertIn("makeSky(canvas)", app)
        self.assertIn("canvas.after(old)", fade, "run python3 design/village/build_theme.py")


if __name__ == "__main__":
    unittest.main()
