"""The soft shapes: five abstract shapes in Puff flower's look.

Chris, 2026-11-05: "design a few really beautiful shapes that match the
shape we have for the current flower? the rotating moving one ... more
abstract shapes", with "a very minimalistic dashboard type of view" in the
type of Under the sky, "a constant font that looks really artistic".

What these hold. Each page is made by tools/glow_themes.py and carries the
engine (tools/soft_shapes.js) in it. The colour is the flower's fitted
numbers. The words are Geist, flat, one ink, and the time is the biggest
of them; For you is the theme's own, so the TV keeps its box away. Every
shape comes back to the same place on the hour, and no part jumps from one
frame to the next.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
import math

ROOT = Path(__file__).resolve().parent.parent
SAVERS = ROOT / "design" / "screensavers"
ENGINE = ROOT / "tools" / "soft_shapes.js"
FLOWER = ROOT / "tools" / "puff_flower.js"
IDS = ("99-soft-stack", "99-petal-orb", "99-soft-rings", "99-pinwheel", "99-soft-wreath")
SCENES = ("stack", "orb", "rings", "pinwheel", "wreath")


def oklab(c: list[float]) -> tuple[float, float, float]:
    """A screen colour (0 to 1) in OKLab."""
    r, g, b = (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)
    l = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3)
    m = (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3)
    s = (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    return (.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
            .0259040371 * l + .7827717662 * m - .808675766 * s)


def page(tid: str) -> str:
    return (SAVERS / f"{tid}.html").read_text()


def style(tid: str) -> str:
    text = page(tid)
    return text[text.index("<style>"):text.index("</style>")]


class ThePagesTests(unittest.TestCase):

    def test_the_engine_is_in_each_page_not_beside_it(self) -> None:
        """The TVs' servers hand out only the theme files they know."""
        engine = ENGINE.read_text()
        for tid in IDS:
            self.assertIn(engine, page(tid), tid)
            self.assertNotIn('src="soft_shapes.js"', page(tid), tid)

    def test_each_page_draws_its_own_shape(self) -> None:
        for tid, scene in zip(IDS, SCENES):
            self.assertIn(f"SoftShapes.start(Object.assign(SoftShapes.scenes.{scene}(", page(tid), tid)

    def test_for_you_is_the_themes_own(self) -> None:
        for tid in IDS:
            self.assertIn(f'data-id="{tid}"', page(tid))
            self.assertIn('data-for-you="own"', page(tid), tid)

    def test_every_word_is_geist_in_one_ink(self) -> None:
        """One ink, the small lines a little softer but no paler than three
        quarters of it: a poster designer found grey lines at 60% too faint
        from the couch, then asked for the small lines to step back
        (2026-11-05)."""
        for tid in IDS:
            css = style(tid)
            self.assertIn('.sw{position:absolute;display:grid;color:var(--ink);font-family:"Geist"', css, tid)
            ink = re.search(r"--ink:#([0-9a-f]{6});--muted:rgb\(([\d ]+) / ([\d.]+)\);--soft:rgb\(([\d ]+) / ([\d.]+)\)", css)
            self.assertIsNotNone(ink, tid)
            rgb = " ".join(str(int(ink.group(1)[k:k + 2], 16)) for k in (0, 2, 4))
            self.assertEqual(ink.group(2), rgb, tid)
            self.assertEqual(ink.group(4), rgb, tid)
            self.assertGreaterEqual(float(ink.group(5)), .72, tid)
            self.assertNotIn("font-style:italic", css, tid)

    def test_no_word_sits_in_a_box(self) -> None:
        """No card, panel, blur or background behind any word. The rule under
        the story is a line, drawn as a border on its top only."""
        for tid in IDS:
            for rule in re.findall(r"\.sw[\w\s.,:()'\"-]*\{[^}]*\}", style(tid)):
                for word in ("background", "backdrop-filter", "blur(", "border-radius", "box-shadow"):
                    self.assertNotIn(word, rule, (tid, rule))
                self.assertNotRegex(rule, r"border(-left|-right|-bottom)?:", (tid, rule))

    def test_the_time_is_the_biggest_word(self) -> None:
        for tid in IDS:
            css = style(tid)
            clock = int(re.search(r"\.sw \.fr-clock\{[^}]*font-size:(\d+)px", css).group(1))
            sizes = [int(x) for x in re.findall(r"font-size:(\d+)px", css)]
            self.assertEqual(max(sizes), clock, tid)
            self.assertGreaterEqual(clock, 2.5 * sorted(sizes)[-2], tid)

    def test_no_weekday_in_a_type_geist_does_not_have(self) -> None:
        """Geist has no Japanese letters, and the weekday is said once."""
        for tid in IDS:
            self.assertIsNone(re.search(r"[぀-ヿ]", page(tid)), tid)
            self.assertNotRegex(page(tid), r"\\u30[4-9a-f][0-9a-f]", tid)

    def test_no_long_dash(self) -> None:
        for tid in IDS:
            self.assertNotIn(chr(0x2014), page(tid), tid)

    def test_each_is_in_the_list_once_with_five_lights(self) -> None:
        text = (SAVERS / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        ids = [r["id"] for r in rows]
        for tid in IDS:
            self.assertEqual(ids.count(tid), 1, tid)
            row = rows[ids.index(tid)]
            self.assertEqual(row["group"], "Shapes", tid)
            self.assertEqual(len(row["lights"]), 5, tid)
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{6}", c) for c in row["lights"]), tid)


class TheColourTests(unittest.TestCase):

    def test_the_rule_is_the_flowers_and_the_colours_the_reels(self) -> None:
        """The ease, how fast the bands crowd to an edge and the camera's
        line tilted up are the flower's fit O1. The ten colours are the
        reel's (Chris, 2026-11-05: "it still looks super saturated. Look at
        the original reel"): each near the hue of the flower's same colour,
        with no dimming, and cream and pale pink lighter than the flower
        shows them (its page dims its fit to .85). The fit had made them
        darker and muddier than the reel."""
        flower = json.loads(re.search(r"const D = (\{.*?\});\n", FLOWER.read_text(), re.S).group(1))
        engine = ENGINE.read_text()
        look = engine[engine.index("const LOOK = {"):engine.index("};", engine.index("const LOOK = {"))]
        col = json.loads(re.sub(r"(?<![\d])\.", "0.", re.search(r"col: (\[\[.*?\]\])", look, re.S).group(1).replace("\n", "")))
        for key, theirs in (("smooth", flower["smooth"]), ("gam", flower["gam"]), ("lift", flower["lift"])):
            self.assertAlmostEqual(float(re.search(key + r": ([\d.]+)", look).group(1)), theirs, places=3, msg=key)
        self.assertEqual(float(re.search(r"dim: ([\d.]+)", look).group(1)), 1)
        self.assertEqual(len(col), 10)
        lin = lambda x: x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
        srgb = lambda x: x * 12.92 if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055
        for j, (mine, theirs) in enumerate(zip(col, flower["col"])):
            a, b = oklab(mine), oklab([srgb(flower["dim"] * lin(x)) for x in theirs])
            if math.hypot(b[1], b[2]) > .04:
                turn = abs((math.degrees(math.atan2(a[2], a[1]) - math.atan2(b[2], b[1])) + 180) % 360 - 180)
                self.assertLess(turn, 35, j)
            if j in (2, 4):
                self.assertGreater(a[0], b[0] + .02, j)

    def test_the_loop_is_the_flowers_and_fades_as_it_does(self) -> None:
        """Chris, 2026-11-05: "the style doesnt match for any of these, look
        at the most recent flower, these look like too saturated". The first
        five squeezed cream and green into 4% of the loop and faded in OKLab.
        Now each colour starts where the flower's does, and one fades into
        the next in linear light, dimmed, as the flower's loopc."""
        engine = ENGINE.read_text()
        look = engine[engine.index("const LOOK = {"):engine.index("};", engine.index("const LOOK = {"))]
        pos = json.loads(re.sub(r"(?<![\d])\.", "0.", re.search(r"pos: (\[[^\]]*\])", look).group(1)))
        flower = json.loads(re.search(r"const D = (\{.*?\});\n", FLOWER.read_text(), re.S).group(1))
        for mine, theirs in zip(pos, flower["pos"]):
            self.assertAlmostEqual(mine, theirs, places=3)
        self.assertIn("const POS = LOOK.pos;", engine)
        self.assertIn("return mix(a.xyz,b.xyz,w);}", engine)
        self.assertIn("LOOK.dim * lin(x)", engine)
        self.assertNotIn("unlab", engine)

    def test_the_five_stand_on_the_flowers_ground_in_its_ink(self) -> None:
        """The flower's ground (puff_flower.glsl, GROUND) behind every one,
        and the flower page's ink for the words."""
        glsl = (ROOT / "tools" / "puff_flower.glsl").read_text()
        self.assertIn("const vec3 GROUND=vec3(206.,215.,234.)/255.;", glsl)
        ink = re.search(r"--ink:(#[0-9a-f]{6})", page("99-puff-flower")).group(1)
        for tid in IDS:
            self.assertIn("gl_FragColor=vec4(206.,215.,234.,255.)/255.;", page(tid), tid)
            self.assertIn(f"--ink:{ink};", style(tid), tid)
            self.assertNotIn("night:", page(tid), tid)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TheFlowTests(unittest.TestCase):
    """The colour moves as it moves on the flower."""

    def test_each_shape_wears_one_stretch_of_the_loop_and_it_flows_back(self) -> None:
        """At any moment a shape's parts spread over a third to three fifths
        of the loop, so it shows about the reel's seven colours at once, each
        part runs about the flower's span, and the whole stretch flows back
        7 loops a round."""
        script = ("global.window = {};\nrequire(" + json.dumps(str(ENGINE)) + ");\n"
                  "const S = window.SoftShapes, out = {};\n"
                  "for (const [name, make] of Object.entries(S.scenes)) {\n"
                  "  const sc = make(), parts = Array.from({length: sc.count}, () => ({}));\n"
                  "  const places = t => { sc.frame(t, parts); return parts.map(q => q.place); };\n"
                  "  sc.frame(4.1, parts);\n"
                  "  const a = places(4.1), b = places(4.1 + 1 / 60);\n"
                  "  out[name] = {width: Math.max(...a) - Math.min(...a), spans: parts.map(q => q.span),\n"
                  "    step: a.map((x, i) => b[i] - x), flow: S.FLOW, round: 15};\n"
                  "}\nconsole.log(JSON.stringify(out));\n")
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        for name, o in json.loads(done.stdout).items():
            self.assertEqual(o["flow"], 7, name)
            self.assertGreater(o["width"], 1 / 3, name)
            self.assertLess(o["width"], .6, name)
            for span in o["spans"]:
                self.assertGreaterEqual(span, .11, name)
                self.assertLessEqual(span, .45, name)
            for step in o["step"]:
                self.assertAlmostEqual(step, -7 / 15 / 60, places=6, msg=name)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TheMotionTests(unittest.TestCase):
    """Each scene's frame(), run in node with the engine's own code."""

    def run_scenes(self, body: str) -> dict:
        script = ("global.window = {};\nrequire(" + json.dumps(str(ENGINE)) + ");\n"
                  "const S = window.SoftShapes, out = {};\n"
                  "for (const [name, make] of Object.entries(S.scenes)) {\n"
                  "  const sc = make(), parts = Array.from({length: sc.count}, () => ({}));\n"
                  "  const at = t => { sc.frame(t, parts); return parts.map(q => [...q.m, ...q.o, q.place, q.span]); };\n"
                  + body + "\n}\nconsole.log(JSON.stringify(out));\n")
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_five_scenes_are_there(self) -> None:
        out = self.run_scenes("out[name] = sc.count;")
        self.assertEqual(sorted(out), sorted(SCENES))

    def test_every_shape_is_the_same_on_the_hour(self) -> None:
        """Every move's round divides an hour, so the hour starting again is
        never seen. The colour place may be whole loops on: the same colour."""
        out = self.run_scenes(
            "  const a = at(7.25), b = at(7.25 + 3600);\n"
            "  let worst = 0;\n"
            "  a.forEach((row, i) => row.forEach((x, k) => {\n"
            "    const d = Math.abs(x - b[i][k]), place = k === row.length - 2;\n"
            "    worst = Math.max(worst, place ? Math.abs(d - Math.round(d)) : d); }));\n"
            "  out[name] = worst;")
        for name, worst in out.items():
            self.assertLess(worst, 1e-6, name)

    def test_no_part_jumps_from_one_frame_to_the_next(self) -> None:
        """At 60 frames a second over a whole minute, the seam of every round
        included: no number of any part moves more than a twentieth a frame."""
        out = self.run_scenes(
            "  let prev = at(0), worst = 0;\n"
            "  for (let t = 1 / 60; t <= 60; t += 1 / 60) {\n"
            "    const cur = at(t);\n"
            "    cur.forEach((row, i) => row.forEach((x, k) => { worst = Math.max(worst, Math.abs(x - prev[i][k])); }));\n"
            "    prev = cur; }\n"
            "  out[name] = worst;")
        for name, worst in out.items():
            self.assertLess(worst, .05, name)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TheBackgroundTests(unittest.TestCase):
    """The smaller shapes behind each (Chris, 2026-11-05: "I want more
    shapes in the background"), run with each page's own list."""

    def run_page(self, tid: str, body: str) -> object:
        call = re.search(r"SoftShapes\.scenes\.(\w+)\((\{.*?\})\), \{\}\)\);", page(tid))
        self.assertIsNotNone(call, tid)
        script = ("global.window = {};\nrequire(" + json.dumps(str(ENGINE)) + ");\n"
                  "const S = window.SoftShapes, sc = S.scenes." + call.group(1) + "(" + call.group(2) + ");\n"
                  "const parts = Array.from({length: sc.count}, () => ({}));\n"
                  "const at = t => { sc.frame(t, parts); return parts.map(q => [...q.m, ...q.o, q.place, q.span]); };\n"
                  + body + "\n")
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_each_page_has_five_to_seven_behind_it(self) -> None:
        for tid in IDS:
            out = self.run_page(tid, "sc.frame(3, parts); console.log(JSON.stringify(parts.filter(q => q.fixed).map(q => [q.o[2], q.fade, q.mesh in sc.meshes])));")
            self.assertGreaterEqual(len(out), 5, tid)
            self.assertLessEqual(len(out), 7, tid)
            for z, fade, known in out:
                self.assertLessEqual(z, -1, tid)
                self.assertGreater(fade, 0, tid)
                self.assertLessEqual(fade, .6, tid)
                self.assertTrue(known, tid)

    def test_they_too_are_the_same_on_the_hour_and_never_jump(self) -> None:
        for tid in IDS:
            worst = self.run_page(tid,
                "const a = at(7.25), b = at(7.25 + 3600); let hour = 0, step = 0;\n"
                "a.forEach((row, i) => row.forEach((x, k) => { const d = Math.abs(x - b[i][k]);\n"
                "  hour = Math.max(hour, k === row.length - 2 ? Math.abs(d - Math.round(d)) : d); }));\n"
                "let prev = at(0);\n"
                "for (let t = 1 / 60; t <= 60; t += 1 / 60) { const cur = at(t);\n"
                "  cur.forEach((row, i) => row.forEach((x, k) => { step = Math.max(step, Math.abs(x - prev[i][k])); })); prev = cur; }\n"
                "console.log(JSON.stringify([hour, step]));")
            self.assertLess(worst[0], 1e-6, tid)
            self.assertLess(worst[1], .05, tid)


if __name__ == "__main__":
    unittest.main()
