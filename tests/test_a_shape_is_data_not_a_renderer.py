"""His hand on the screen is a list of names and numbers, never a renderer.

Chris, 2026-09-02: "make it so that jarvis can animate & generate 3d shapes
like in auto cad ... no outline, just put it on top of the black like the
rest of the screen. This replaces the doodling as well."

So one grammar (homectl/shape.py) replaced two: the freehand doodle, where
the model wrote SVG path data the page rendered as-is, and the 2D scene in
Manim's language. What survives from both is the rule that made them safe:
the model supplies data, the page owns the look. A solid is a NAME. A surface
is an EXPRESSION, parsed against a whitelist and sampled here, so the page
never sees code and the model never hand-plots a grid. A caption does not
exist. Every cap is a number the tests can read.

The other promises carry over: a drawing is an event on top of the screen,
never the screen itself; the `because` written at the time is what "what are
you doing?" reads back, with its age; and both doors into the room (the
bedroom's live Tools and the laptop's HTTPTools) send the same request to the
same route.
"""
from __future__ import annotations

import random
import time
import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import live, shape, stage
import server


class GrammarTests(unittest.TestCase):
    def test_a_clean_drawing_comes_through_with_defaults(self) -> None:
        out = shape.normalize({
            "objects": ["torus", {"kind": "cube", "color": "lime", "faces": True}],
            "because": "he asked for a torus"})
        self.assertEqual(out["shape"], "shapes")
        self.assertEqual(out["objects"][0],
                         {"kind": "torus", "color": "cyan", "spin": "xy",
                          "speed": 1.0, "size": 1.0, "tube": 0.35})
        self.assertEqual(out["objects"][1]["color"], "lime")
        self.assertTrue(out["objects"][1]["faces"])
        self.assertEqual(out["place"], shape.DEFAULT_PLACE)
        self.assertEqual(out["hold"], shape.DEFAULT_HOLD)
        self.assertEqual(out["about"], "a torus in cyan and a cube in lime")
        self.assertEqual(out["because"], "he asked for a torus")
        self.assertIn("at", out)

    def test_a_surface_is_an_expression_in_and_numbers_out(self) -> None:
        """An expression is code; a grid of heights is data. The page gets
        the grid, and never the string."""
        out = shape.normalize({"objects": [
            {"kind": "surface", "fn": "sin(x) * cos(y)", "n": 10}]})
        s = out["objects"][0]
        self.assertNotIn("fn", s)
        self.assertEqual(len(s["heights"]), 10)
        self.assertEqual(len(s["heights"][0]), 10)
        self.assertEqual(s["x"], [-3.0, 3.0])
        self.assertAlmostEqual(s["heights"][0][0], 0.1397, places=3)

    def test_a_pole_is_a_gap_not_a_spike(self) -> None:
        out = shape.normalize({"objects": [
            {"kind": "surface", "fn": "1 / x", "n": 9, "xrange": [-2, 2]}]})
        row = out["objects"][0]["heights"][0]
        self.assertIsNone(row[4], "x = 0 should be a hole in the surface")
        self.assertEqual(sum(v is not None for v in row), 8)

    def test_a_curve_is_expressions_in_t(self) -> None:
        out = shape.normalize({"objects": [
            {"kind": "curve", "x": "cos(t)", "y": "sin(t)", "n": 20}]})
        pts = out["objects"][0]["points"]
        self.assertEqual(len(pts), 20)
        self.assertEqual(pts[0], [1.0, 0.0, 0.0])
        self.assertNotIn("x", out["objects"][0])

    def test_code_in_an_expression_is_refused_not_run(self) -> None:
        for fn in ("__import__('os').system('x')", "x.__class__",
                   "open('/etc/passwd')", "lambda: 1", "sin(x", "x if x else 1",
                   "'a' * 3", "x[0]", "True"):
            with self.assertRaises(ValueError, msg=fn):
                shape.normalize({"objects": [{"kind": "surface", "fn": fn}]})

    def test_a_power_tower_is_a_gap_not_a_hang(self) -> None:
        """Python raises a big int to a big int exactly, and "9 ** 9 ** 9 ** 9"
        would sit on the Mini's CPU for the rest of the day. Every number is
        a float before it runs, so the same expression overflows at once and
        the surface is refused for having nothing on it."""
        t0 = time.monotonic()
        for fn in ("9 ** 9 ** 9 ** 9", "floor(9) ** floor(99999999)",
                   "2 ** 100000000000"):
            with self.assertRaises(ValueError, msg=fn):
                shape.normalize({"objects": [{"kind": "surface", "fn": fn}]})
        self.assertLess(time.monotonic() - t0, 2.0)
        # while an honest big power is just a steep surface
        out = shape.normalize({"objects": [{"kind": "surface", "fn": "x ** 9"}]})
        self.assertTrue(out["objects"][0]["heights"])

    def test_junk_is_dropped_and_nothing_drawable_is_refused(self) -> None:
        out = shape.normalize({"objects": [
            "cube", "unicorn", 42, {"kind": "morph", "from": "cube", "to": "sphere"},
            {"kind": "curve"}, {"kind": "surface"}]})
        self.assertEqual([o["kind"] for o in out["objects"]], ["cube"])
        for body in ({"objects": ["unicorn"]}, {"objects": []},
                     {"because": "no objects at all"}):
            with self.assertRaises(ValueError, msg=body):
                shape.normalize(body)

    def test_a_morph_walks_two_lattices(self) -> None:
        out = shape.normalize({"objects": [{
            "kind": "morph", "from": "sphere", "to": {"kind": "torus", "tube": 0.5}}]})
        m = out["objects"][0]
        self.assertEqual(m["from"], {"kind": "sphere"})
        self.assertEqual(m["to"], {"kind": "torus", "tube": 0.5})
        self.assertEqual(out["about"], "a sphere becoming a torus in cyan")

    def test_the_caps_hold(self) -> None:
        many = ["cube"] * (shape.MAX_OBJECTS + 5)
        out = shape.normalize({"objects": many, "hold": 9999,
                               "because": "b" * 500, "place": "the moon"})
        self.assertEqual(len(out["objects"]), shape.MAX_OBJECTS)
        self.assertEqual(out["hold"], shape.MAX_HOLD)
        self.assertEqual(len(out["because"]), shape.MAX_BECAUSE)
        self.assertEqual(out["place"], shape.DEFAULT_PLACE)
        odd = shape.normalize({"objects": [
            {"kind": "knot", "color": "neon", "size": 40, "speed": -3, "p": 99,
             "spin": "sideways", "at": [9, 0, 0]}]})["objects"][0]
        self.assertEqual(odd["color"], shape.DEFAULT_COLOR)
        self.assertEqual(odd["size"], 2.0)
        self.assertEqual(odd["speed"], 0.0)
        self.assertEqual(odd["p"], 9)
        self.assertEqual(odd["spin"], shape.DEFAULT_SPIN)
        self.assertEqual(odd["at"], [3.0, 0.0, 0.0])
        big = shape.normalize({"objects": [
            {"kind": "surface", "fn": "x", "n": 999},
            {"kind": "curve", "x": "t", "n": 99999}]})["objects"]
        self.assertEqual(len(big[0]["heights"]), shape.MAX_GRID)
        self.assertEqual(len(big[1]["points"]), shape.MAX_CURVE_POINTS)

    def test_a_floor_does_not_turn(self) -> None:
        out = shape.normalize({"objects": ["grid", "tunnel"]})
        self.assertEqual([o["spin"] for o in out["objects"]], ["none", "none"])

    def test_no_words_ride_the_picture(self) -> None:
        """Chris: 'it should just be the animation'. There is no caption key
        to carry, and one sent anyway is dropped at the grammar."""
        out = shape.normalize({"objects": ["cube"], "caption": "a cube",
                               "label": "x", "text": "hello"})
        for key in ("caption", "label", "text"):
            self.assertNotIn(key, out)
        self.assertNotIn("caption", out["objects"][0])

    def test_the_place_takes_the_old_corner_key_too(self) -> None:
        out = shape.normalize({"objects": ["cube"], "corner": "top-left"})
        self.assertEqual(out["place"], "top-left")
        out = shape.normalize({"objects": ["cube"], "place": "center"})
        self.assertEqual(out["place"], "center")


class TheIdleHandTests(unittest.TestCase):
    """The idle screen draws from a set of recipes with no model at all."""

    def test_every_recipe_is_drawable(self) -> None:
        for i, recipe in enumerate(shape.RECIPES):
            name, objects = recipe(random.Random(i))
            with self.subTest(recipe=recipe.__name__):
                out = shape.normalize({"objects": objects, "because": name})
                self.assertEqual(len(out["objects"]), len(objects), name)
                self.assertTrue(name)

    def test_compose_is_seeded_and_never_the_same_twice_running(self) -> None:
        a = shape.compose(seed=7)
        self.assertEqual(a, shape.compose(seed=7), "the same seed drew differently")
        self.assertIn(a["place"], shape.PLACES)
        self.assertNotEqual(a["place"], "center", "the idle deck keeps the middle")
        self.assertIn(a["recipe"], a["because"])
        self.assertEqual(a["hold"], shape.DEFAULT_HOLD)
        self.assertTrue(shape.normalize(a)["about"])
        b = shape.compose(seed=7, avoid=[a["recipe"]])
        self.assertNotEqual(b["recipe"], a["recipe"], "the last drawing came round again")

    def test_every_object_gets_a_colour(self) -> None:
        for seed in range(20):
            for o in shape.compose(seed=seed)["objects"]:
                self.assertIn(o.get("color"), shape.PALETTE)


class StageTests(unittest.TestCase):
    """A drawing is an event on top of the screen, never the screen itself."""

    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(),
                                 stage._STATE.update(saved)))

    def test_a_drawing_leaves_the_page_under_it_alone(self) -> None:
        stage.show("os", {"screen": "money"}, ttl=None)
        out = server._stage_mark({"objects": ["torus"],
                                  "because": "a torus for the test"})
        self.assertEqual(out["kind"], "os", "the drawing replaced the page")
        self.assertEqual(out["mark"]["shape"], "shapes")
        self.assertTrue(out["mark"]["id"], "the page dedupes marks on id")
        self.assertEqual(stage.state()["kind"], "os")

    def test_what_are_you_doing_reads_the_because_back(self) -> None:
        stage.show("os", {"screen": "home"}, ttl=None)
        server._stage_mark({"objects": ["knot"], "because": "you looked bored",
                            "hold": 10})
        now = time.time()
        fresh = stage.summary(now=now + 2)
        self.assertEqual(fresh["showing"], "os")
        self.assertEqual(fresh["drawing"]["because"], "you looked bored")
        self.assertEqual(fresh["drawing"]["about"], "a torus knot in cyan")
        self.assertTrue(fresh["drawing"]["still_up"])
        self.assertNotIn("doodle", fresh, "the old key is still being written")
        stale = stage.summary(now=now + 600)
        self.assertFalse(stale["drawing"]["still_up"],
                         "a ten-minute-old drawing described as on screen")
        self.assertGreaterEqual(stale["drawing"]["ago_s"], 599)

    def test_the_scene_grammar_is_still_gone(self) -> None:
        """A step list is not a drawing. The route falls through to the plain
        mark, which wants a place on the screen, so it is refused outright
        and nothing is drawn. A stroke list is a drawing again since
        2026-09-08: it belongs to homectl/doodle.py, tested next door."""
        stage.show("os", {"screen": "home"}, ttl=None)
        with self.assertRaises(ValueError):
            server._stage_mark({"steps": [{"kind": "dot", "at": [0, 0]}],
                                "because": "old"})
        self.assertNotIn("drawing", stage.summary())
        self.assertIsNone(stage.state().get("mark"))

    def test_room_state_carries_the_screen_on_both_doors(self) -> None:
        server._stage_mark({"objects": ["cube"], "because": "for the room test"})
        self.assertEqual(server._room()["screen"]["drawing"]["because"],
                         "for the room test")
        tools = live.Tools.__new__(live.Tools)
        self.assertEqual(tools._room_state({})["screen"]["drawing"]["because"],
                         "for the room test")


class TwoDoorsTests(unittest.TestCase):
    def _decl(self) -> dict:
        return next(f for g in live.TOOLS if "function_declarations" in g
                    for f in g["function_declarations"] if f["name"] == "shape")

    def test_both_doors_carry_shape(self) -> None:
        self.assertIn("because", self._decl()["parameters"]["required"],
                      "a drawing with no because has nothing to read back")
        self.assertTrue(callable(getattr(live.Tools, "_shape", None)))
        self.assertTrue(callable(getattr(live.HTTPTools, "_shape", None)))

    def test_the_live_door_posts_the_same_request_as_the_http_door(self) -> None:
        a = {"objects": ["torus"], "because": "same on both", "hold": 4,
             "place": "center"}
        seen: dict = {}
        bedroom = live.Tools.__new__(live.Tools)
        bedroom._server_post = lambda path, body, timeout=30: seen.setdefault(
            "live", (path, body))
        bedroom._shape(a)
        laptop = live.HTTPTools.__new__(live.HTTPTools)
        laptop._req = lambda method, path, body=None: seen.setdefault(
            "http", (path, body))
        laptop._shape(a)
        self.assertEqual(seen["live"][0], "/tv/mark")
        self.assertEqual(seen["live"], seen["http"])
        self.assertEqual(seen["live"][1]["place"], "center")


class CityTests(unittest.TestCase):
    """Chris, 2026-09-03: "giving the capability to build like a city". A
    city is a generator: knobs and a seed go over, the page lays it out.
    Nothing about where a tower stands is ever data the model sends."""

    def test_a_city_is_knobs_and_a_seed(self) -> None:
        out = shape.normalize({"objects": [{"kind": "city"}]})["objects"][0]
        self.assertEqual(out["kind"], "city")
        self.assertEqual(out["spin"], "none", "a city does not turn, the camera moves")
        self.assertEqual(out["fly"], shape.DEFAULT_FLY)
        self.assertTrue(out["lights"] and out["traffic"])
        self.assertEqual(set(out) & {"points", "heights", "towers"}, set())
        self.assertGreater(out["seed"], 0)

    def test_the_knobs_are_clamped_and_the_flight_is_named(self) -> None:
        out = shape.normalize({"objects": [{
            "kind": "city", "blocks": 500, "height": 9, "density": 0,
            "lights": False, "fly": "zoom", "seed": 12}]})["objects"][0]
        self.assertEqual((out["blocks"], out["height"], out["density"]), (24, 2.0, 0.3))
        self.assertFalse(out["lights"])
        self.assertEqual(out["fly"], shape.DEFAULT_FLY, "an unknown flight falls back")
        self.assertEqual(out["seed"], 12)
        self.assertEqual(shape.about([out]), "a city in cyan")

    def test_the_idle_hand_can_build_one(self) -> None:
        name, objects = shape._r_city(random.Random(5))
        self.assertEqual(name, "a city")
        self.assertIn(objects[0]["fly"], shape.FLIES)
        shape.normalize({"objects": objects})       # drawable as it stands


class TheRoomFollowsTheDrawingTests(unittest.TestCase):
    """Chris, 2026-09-03: "dim the deck when it's centered" and "coordinate
    the lights sometimes with the visual". Both ride paths that exist: a
    body class the deck's CSS reads, and the ack's `glow`, which the glow
    module paints under its own rules (the setting, a light he set, a light
    that is off)."""

    ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]

    def test_a_centred_drawing_dims_the_deck(self) -> None:
        js = (self.ROOT / "ui" / "src" / "shape.js").read_text()
        css = (self.ROOT / "ui" / "src" / "os.css").read_text()
        self.assertIn("classList.toggle('shapes-center'", js)
        self.assertIn("body.shapes-center .stage-view", css)

    def test_the_drawing_colour_rides_the_ack(self) -> None:
        js = (self.ROOT / "ui" / "src" / "shape.js").read_text()
        main = (self.ROOT / "ui" / "src" / "main.jsx").read_text()
        self.assertIn("new CustomEvent('shapes'", js)
        self.assertIn("addEventListener('shapes'", main)
        self.assertIn("glow: litBy", main)
        self.assertIn("RAINBOW_S = 8", js, "a rainbow must not paint the bulb every frame")

    def test_a_corner_drawing_stays_in_its_box(self) -> None:
        """Chris, 2026-09-03: "make it so the city stays in a specified border
        and doesn't interfere with what's on the screen." The last pass masks
        the picture to the corner's box with a feathered edge; the centre has
        no box because the deck dims there instead."""
        js = (self.ROOT / "ui" / "src" / "shape.js").read_text()
        self.assertIn("uniform vec4 uBox", js)
        self.assertIn("smoothstep(0.0, uFeather", js)
        self.assertIn("R: Math.min(W, H) * 0.34, box: null", js)

    def test_drawings_live_in_the_band_by_default(self) -> None:
        """Chris, 2026-09-03: "populate the bottom quarter of the screen ...
        I want stuff to populate in there". The default place is the band,
        the idle hand draws there, and the page knows the same name."""
        self.assertEqual(shape.DEFAULT_PLACE, "bottom")
        self.assertEqual(shape.normalize({"objects": ["knot"]})["place"], "bottom")
        self.assertEqual(shape.compose(seed=7)["place"], "bottom")
        js = (self.ROOT / "ui" / "src" / "shape.js").read_text()
        self.assertIn("const DEFAULT_PLACE = 'bottom'", js)
        self.assertIn("if (place === 'bottom')", js)

    def test_the_built_page_carries_both(self) -> None:
        built = (self.ROOT / "web" / "os.html").read_text()
        self.assertIn("shapes-center", built, "web/os.html was not rebuilt")


if __name__ == "__main__":
    unittest.main()
