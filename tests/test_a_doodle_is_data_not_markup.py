"""His hand on the screen is path data and nothing else.

A doodle is the one place a model writes something the TV renders as-is:
SVG path data, straight onto a `d` attribute. So the grammar is enforced in
code (homectl/doodle.py), not asked for in a prompt: a stroke that is not
made of path characters is dropped, a doodle with nothing drawable left is
refused, and every cap is a number the tests can read.

The other promises: a doodle is an event on top of the screen, never the
screen itself, so the page Chris was reading is still there under it; the
`because` he wrote when he drew it is what "what are you doing?" reads back,
with its age, so a stale drawing is never described as up; and both doors
into the room (the bedroom's live Tools and the laptop's HTTPTools) send the
same request to the same route.
"""
from __future__ import annotations

import time
import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import doodle, live, stage
import server


class GrammarTests(unittest.TestCase):
    def test_a_clean_doodle_comes_through_with_defaults(self) -> None:
        out = doodle.normalize({
            "strokes": ["M10 10 L90 90",
                        {"d": "M50 20 Q80 50 50 80", "color": "coral",
                         "width": 3}],
            "because": "he asked for a cat"})
        self.assertEqual(out["shape"], "doodle")
        self.assertEqual(out["strokes"][0],
                         {"d": "M10 10 L90 90", "color": "chalk", "width": 5})
        self.assertEqual(out["strokes"][1]["color"], "coral")
        self.assertEqual(out["hold"], doodle.DEFAULT_HOLD)
        self.assertEqual(out["because"], "he asked for a cat")
        self.assertIn("at", out)

    def test_a_fill_makes_a_shape_and_stays_in_the_palette(self) -> None:
        out = doodle.normalize({"strokes": [
            {"d": "M10 10 L90 10 L90 90 Z", "fill": "azure", "opacity": 0.6},
            {"d": "M10 10 L90 90", "fill": "url(#evil)", "opacity": 7},
            {"d": "M20 20 L80 80", "fill": "coral", "opacity": 9}]})
        first, second, third = out["strokes"]
        self.assertEqual((first["fill"], first["opacity"]), ("azure", 0.6))
        self.assertNotIn("fill", second, "a non-palette fill got through")
        self.assertNotIn("opacity", second)
        self.assertEqual(third["opacity"], 1.0, "opacity was not clamped")

    def test_markup_in_a_stroke_is_dropped_not_drawn(self) -> None:
        out = doodle.normalize({"strokes": [
            "M10 10 L90 90",
            'M0 0"/><script>alert(1)</script><path d="M0 0',
            "M5 5 L url(javascript:x)",
            "L10 10 L20 20",              # never moved anywhere first
            "M" + "1 " * (doodle.MAX_PATH_CHARS // 2 + 10),  # one stroke the size of a picture
            42,
        ], "because": "x"})
        self.assertEqual([s["d"] for s in out["strokes"]], ["M10 10 L90 90"])

    def test_a_doodle_with_nothing_drawable_is_refused(self) -> None:
        for body in ({"strokes": ["<svg onload=x>"]},
                     {"strokes": []},
                     {"because": "no strokes at all"}):
            with self.assertRaises(ValueError, msg=body):
                doodle.normalize(body)

    def test_the_caps_hold(self) -> None:
        many = [f"M{i} 0 L{i} 100" for i in range(doodle.MAX_STROKES + 20)]
        out = doodle.normalize({"strokes": many, "hold": 999,
                                "caption": "c" * 300, "because": "b" * 500})
        self.assertEqual(len(out["strokes"]), doodle.MAX_STROKES)
        self.assertEqual(out["hold"], doodle.MAX_HOLD)
        self.assertEqual(len(out["caption"]), doodle.MAX_CAPTION)
        self.assertEqual(len(out["because"]), doodle.MAX_BECAUSE)
        odd = doodle.normalize({"strokes": [{"d": "M1 1 L2 2", "color": "neon",
                                             "width": 40}]})
        self.assertEqual(odd["strokes"][0]["color"], doodle.DEFAULT_COLOR)
        self.assertEqual(odd["strokes"][0]["width"], doodle.MAX_WIDTH)


class StageTests(unittest.TestCase):
    """A doodle is an event on top of the screen, never the screen itself."""

    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(),
                                 stage._STATE.update(saved)))

    def test_a_doodle_leaves_the_page_under_it_alone(self) -> None:
        stage.show("os", {"screen": "money"}, ttl=None)
        out = server._stage_mark({"strokes": ["M10 10 L90 90"],
                                  "because": "a line for the test"})
        self.assertEqual(out["kind"], "os", "the doodle replaced the page")
        self.assertEqual(out["mark"]["shape"], "doodle")
        self.assertTrue(out["mark"]["id"], "the page dedupes marks on id")
        self.assertEqual(stage.state()["kind"], "os")

    def test_what_are_you_doing_reads_the_because_back(self) -> None:
        stage.show("os", {"screen": "home"}, ttl=None)
        server._stage_mark({"strokes": ["M10 10 L90 90"], "caption": "a cat",
                            "because": "you looked bored", "hold": 10})
        now = time.time()
        fresh = stage.summary(now=now + 2)
        self.assertEqual(fresh["showing"], "os")
        self.assertEqual(fresh["doodle"]["because"], "you looked bored")
        self.assertEqual(fresh["doodle"]["caption"], "a cat")
        self.assertTrue(fresh["doodle"]["still_up"])
        stale = stage.summary(now=now + 600)
        self.assertFalse(stale["doodle"]["still_up"],
                         "a ten-minute-old doodle described as on screen")
        self.assertGreaterEqual(stale["doodle"]["ago_s"], 599)

    def test_the_summary_tells_the_rooms_own_deck_from_an_answer(self) -> None:
        deck = [{"headline": "Clock"}]
        stage.show("cards", {"cards": deck, "ambient": True})
        self.assertTrue(stage.summary().get("ambient"))
        stage.show("cards", {"cards": deck})
        self.assertNotIn("ambient", stage.summary(),
                         "a deck he asked for was called the room's own")

    def test_room_state_carries_the_screen_on_both_doors(self) -> None:
        server._stage_mark({"strokes": ["M1 1 L2 2"],
                            "because": "for the room test"})
        self.assertEqual(server._room()["screen"]["doodle"]["because"],
                         "for the room test")
        tools = live.Tools.__new__(live.Tools)
        self.assertEqual(tools._room_state({})["screen"]["doodle"]["because"],
                         "for the room test")


class TwoDoorsTests(unittest.TestCase):
    def _decl(self) -> dict:
        return next(f for g in live.TOOLS if "function_declarations" in g
                    for f in g["function_declarations"] if f["name"] == "doodle")

    def test_both_doors_carry_doodle(self) -> None:
        self.assertIn("because", self._decl()["parameters"]["required"],
                      "a doodle with no because has nothing to read back")
        self.assertTrue(callable(getattr(live.Tools, "_doodle", None)))
        self.assertTrue(callable(getattr(live.HTTPTools, "_doodle", None)))

    def test_the_live_door_posts_the_same_request_as_the_http_door(self) -> None:
        a = {"strokes": ["M1 1 L2 2"], "because": "same on both", "hold": 4}
        seen: dict = {}
        bedroom = live.Tools.__new__(live.Tools)
        bedroom._server_post = lambda path, body, timeout=30: seen.setdefault(
            "live", (path, body))
        bedroom._doodle(a)
        laptop = live.HTTPTools.__new__(live.HTTPTools)
        laptop._req = lambda method, path, body=None: seen.setdefault(
            "http", (path, body))
        laptop._doodle(a)
        self.assertEqual(seen["live"][0], "/tv/mark")
        self.assertEqual(seen["live"], seen["http"])


if __name__ == "__main__":
    unittest.main()
