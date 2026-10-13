"""His hand on the screen is path data, and the pen is not in the data.

A doodle is the one place a model writes something the page renders as
geometry: SVG path data, parsed straight into a curve. So the grammar is
enforced in code (homectl/doodle.py), not asked for in a prompt: a stroke
that is not made of path characters is dropped, a doodle with nothing
drawable left is refused, and every cap is a number these tests can read.

The second half is the reason it came back at all. Chris, 2026-09-08: "it
kinda looked a little too robotic ... I kinda want something more actually
elegant and cool." The fix was to put the hand in the renderer -- the taper,
the tremor, the pacing, the rounded corners -- and keep the data exact. So
these tests hold the line the other way round from most: the server's own
recipes must be EXACT and REPEATABLE. A recipe that jitters its own numbers
is two hands fighting, and it looks like neither.

The rest is the same as any drawing: it rides on top of the screen and never
replaces it, the `because` written at the time is what "what are you doing?"
reads back, and both doors into the room send the same request to the same
route.
"""
from __future__ import annotations

import random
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
            "subject": "a cat", "because": "he asked for a cat"})
        self.assertEqual(out["shape"], "doodle")
        self.assertEqual(out["strokes"][0],
                         {"d": "M10 10 L90 90", "color": "chalk", "width": 5})
        self.assertEqual(out["strokes"][1]["color"], "coral")
        self.assertEqual(out["place"], doodle.DEFAULT_PLACE)
        self.assertEqual(out["hand"], doodle.DEFAULT_HAND)
        self.assertEqual(out["hold"], doodle.DEFAULT_HOLD)
        self.assertEqual(out["about"], "a doodle of a cat")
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

    def test_a_faint_stroke_rides_along_and_a_solid_one_costs_nothing(self) -> None:
        out = doodle.normalize({"strokes": [{"d": "M1 1 L9 9", "alpha": 0.3},
                                            {"d": "M2 2 L8 8"},
                                            {"d": "M3 3 L7 7", "alpha": 40},
                                            {"d": "M4 4 L6 6", "alpha": -9}]})
        self.assertEqual(out["strokes"][0]["alpha"], 0.3)
        for i in (1, 2):
            self.assertNotIn("alpha", out["strokes"][i],
                             "a solid stroke paid for a key that means nothing")
        self.assertEqual(out["strokes"][3]["alpha"], 0.05,
                         "a negative alpha drew nothing at all")

    def test_markup_in_a_stroke_is_dropped_not_drawn(self) -> None:
        out = doodle.normalize({"strokes": [
            "M10 10 L90 90",
            'M0 0"/><script>alert(1)</script><path d="M0 0',
            "M5 5 L url(javascript:x)",
            "L10 10 L20 20",              # never moved anywhere first
            "M" + "1 " * (doodle.MAX_PATH_CHARS // 2 + 10),  # a whole picture in one d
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
        out = doodle.normalize({"strokes": many, "hold": 999, "place": "moon",
                                "hand": "drunk", "subject": "c" * 300,
                                "because": "b" * 500})
        self.assertEqual(len(out["strokes"]), doodle.MAX_STROKES)
        self.assertEqual(out["hold"], doodle.MAX_HOLD)
        self.assertEqual(out["place"], doodle.DEFAULT_PLACE)
        self.assertEqual(out["hand"], doodle.DEFAULT_HAND)
        self.assertLessEqual(len(out["about"]), doodle.MAX_SUBJECT + 12)
        self.assertEqual(len(out["because"]), doodle.MAX_BECAUSE)
        odd = doodle.normalize({"strokes": [{"d": "M1 1 L2 2", "color": "neon",
                                             "width": 40}]})
        self.assertEqual(odd["strokes"][0]["color"], doodle.DEFAULT_COLOR)
        self.assertEqual(odd["strokes"][0]["width"], doodle.MAX_WIDTH)

    def test_the_whole_drawing_has_a_size_too(self) -> None:
        """A hundred strokes each just under the per-stroke cap is a quarter
        of a megabyte on a poll every client makes."""
        fat = [{"d": "M0 0 " + "L1 1 " * 260} for _ in range(doodle.MAX_STROKES)]
        out = doodle.normalize({"strokes": fat})
        self.assertLessEqual(sum(len(s["d"]) for s in out["strokes"]),
                             doodle.MAX_TOTAL_CHARS)
        self.assertTrue(out["strokes"], "the budget refused the whole drawing")


class TheHandIsNotInTheDataTests(unittest.TestCase):
    """The renderer owns the pen. These recipes must stay exact."""

    def test_every_recipe_draws_something(self) -> None:
        for recipe in doodle.RECIPES:
            name, strokes = recipe(random.Random(7))
            kept = doodle.normalize({"strokes": strokes})["strokes"]
            self.assertEqual(len(kept), len(strokes),
                             f"{name}: a stroke it wrote was undrawable")

    def test_every_recipe_draws_on_any_day(self) -> None:
        """The idle screen seeds a recipe with the clock, so one seed proves
        little. The fern failed on one seed in five until 2026-10-12: its
        last leaf sat a hair past the tip, and the leaf's length came out as
        a complex number."""
        for recipe in doodle.RECIPES:
            for seed in range(200):
                name, strokes = recipe(random.Random(seed))
                kept = doodle.normalize({"strokes": strokes})["strokes"]
                self.assertEqual(len(kept), len(strokes),
                                 f"{name}, seed {seed}: a stroke it wrote was undrawable")

    def test_a_recipe_is_repeatable(self) -> None:
        """Same seed, same drawing. A recipe that rolls its own wobble would
        fail this, and it is the wobble the renderer is there to add."""
        for recipe in doodle.RECIPES:
            a = recipe(random.Random(4))
            b = recipe(random.Random(4))
            self.assertEqual(a, b, recipe.__name__)

    def test_no_placeholder_colour_reaches_the_screen(self) -> None:
        """`lead` and `accent` are what a recipe writes; only the palette may
        leave. A fill left as a placeholder used to fall through the mapping
        and be dropped, so every washed shape drew as an empty outline."""
        for i, recipe in enumerate(doodle.RECIPES):
            name, strokes = recipe(random.Random(i))
            washed = sum(1 for s in strokes if s.get("fill"))
            doodle.ink(strokes, *doodle.PAIRS[i % len(doodle.PAIRS)])
            kept = doodle.normalize({"strokes": strokes})["strokes"]
            for s in kept:
                self.assertIn(s["color"], doodle.PALETTE, name)
            self.assertEqual(sum(1 for s in kept if s.get("fill")), washed,
                             f"{name}: a wash was dropped on the way out")

    def test_the_idle_hand_is_free_and_instant(self) -> None:
        t0 = time.monotonic()
        spec = doodle.compose(seed=1234, hold=90)
        body = doodle.normalize(spec)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertTrue(body["strokes"])
        self.assertEqual(body["hold"], 90)
        self.assertIn("nobody asked", body["because"])
        self.assertTrue(spec["recipe"])
        self.assertTrue(body["about"].startswith("a doodle of "))

    def test_it_does_not_draw_the_same_thing_twice(self) -> None:
        first = doodle.compose(seed=1)["recipe"]
        second = doodle.compose(seed=1, avoid=[first])["recipe"]
        self.assertNotEqual(first, second)


class StageTests(unittest.TestCase):
    """A doodle is an event on top of the screen, never the screen itself."""

    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(),
                                 stage._STATE.update(saved)))
        # The ack too. An ack left behind makes `_appliance_is_drawing` true
        # for an hour of test time, and `tools_here` then offers `watch` to a
        # machine with no screen: two tests in test_panel_controls failed
        # somewhere else in the suite because of one ack in here.
        acked = dict(stage._ACK)
        self.addCleanup(lambda: (stage._ACK.clear(), stage._ACK.update(acked)))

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
        server._stage_mark({"strokes": ["M10 10 L90 90"], "subject": "a cat",
                            "because": "you looked bored", "hold": 10})
        now = time.time()
        fresh = stage.summary(now=now + 2)
        self.assertEqual(fresh["showing"], "os")
        self.assertEqual(fresh["drawing"]["because"], "you looked bored")
        self.assertEqual(fresh["drawing"]["about"], "a doodle of a cat")
        self.assertTrue(fresh["drawing"]["still_up"])
        stale = stage.summary(now=now + 600)
        self.assertFalse(stale["drawing"]["still_up"],
                         "a ten-minute-old doodle described as on screen")
        self.assertGreaterEqual(stale["drawing"]["ago_s"], 599)

    def test_the_drawing_is_part_of_what_is_on_the_screen(self) -> None:
        """Chris, 2026-09-08: asked what he was doodling, Jarvis did not know.

        Everything he needed was already in `screen.drawing` and the tool
        description already named it, and it still did not work: `on_screen`
        is the field the prompt calls "the thing on the screen", and the
        drawing sat in a key beside it. Over the bare circle there was no
        `on_screen` at all, so a doodle he had just drawn read as an empty
        screen."""
        stage.show("os", {"screen": "home"}, ttl=None)
        server._stage_mark({"strokes": ["M10 10 L90 90"], "subject": "a rocket",
                            "because": "the news", "hold": 600})
        got = stage.summary()
        self.assertEqual(got["on_screen"], "a doodle of a rocket",
                         "a doodle over the circle read as an empty screen")

    def test_it_rides_beside_the_card_it_is_drawn_over(self) -> None:
        stage.show("cards", {"cards": [{"headline": "Rain tomorrow"}]})
        server._stage_mark({"strokes": ["M1 1 L9 9"], "subject": "a cloud",
                            "because": "the weather", "hold": 600})
        # The ack comes after the mark because a mark bumps the version and
        # the page acks every version it commits. Ack the earlier one and the
        # room stops knowing which card is up until the next poll, which is
        # the real behaviour and not this test's business.
        stage.ack({"version": stage.state()["version"], "about": "a card about rain"})
        got = stage.summary()
        self.assertIn("a card about rain", got["on_screen"])
        self.assertIn("a doodle of a cloud", got["on_screen"])

    def test_a_drawing_that_has_gone_is_not_on_the_screen(self) -> None:
        """`drawing` still reports it, with its age, so "what did you draw
        earlier" works. `on_screen` must not: it is the present tense."""
        stage.show("os", {"screen": "home"}, ttl=None)
        now = time.time()
        server._stage_mark({"strokes": ["M1 1 L9 9"], "subject": "a fern",
                            "because": "quiet room", "hold": 20})
        later = stage.summary(now=now + 600)
        self.assertFalse(later["drawing"]["still_up"])
        self.assertNotIn("a doodle of a fern", str(later.get("on_screen") or ""),
                         "a drawing that came down ten minutes ago was "
                         "described as on the screen")

    def test_room_state_carries_the_screen_on_both_doors(self) -> None:
        server._stage_mark({"strokes": ["M1 1 L2 2"],
                            "because": "for the room test"})
        self.assertEqual(server._room()["screen"]["drawing"]["because"],
                         "for the room test")
        tools = live.Tools.__new__(live.Tools)
        self.assertEqual(tools._room_state({})["screen"]["drawing"]["because"],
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

    def test_every_enum_matches_the_server(self) -> None:
        """An enum that drifts from the grammar is a value the model sends
        and the server drops. Silent, both ways."""
        props = self._decl()["parameters"]["properties"]
        item = props["strokes"]["items"]["properties"]
        self.assertEqual(sorted(item["color"]["enum"]), sorted(doodle.PALETTE))
        self.assertEqual(sorted(item["fill"]["enum"]), sorted(doodle.PALETTE))
        self.assertEqual(sorted(props["place"]["enum"]), sorted(doodle.PLACES))
        self.assertEqual(sorted(props["hand"]["enum"]), sorted(doodle.HANDS))

    def test_no_caption_anywhere(self) -> None:
        """The caption went with the scenes on 2026-09-02 (Chris: "just the
        animation"). `subject` is words for the room, never for the screen."""
        props = self._decl()["parameters"]["properties"]
        self.assertNotIn("caption", props)
        self.assertIn("subject", props)

    def test_the_body_keeps_every_key(self) -> None:
        a = {"strokes": ["M1 1 L2 2"], "subject": "a cat", "place": "bottom",
             "hand": "steady", "because": "same on both", "hold": 4}
        self.assertEqual(live._doodle_body(a), a)
        self.assertEqual(live._doodle_body({})["hold"], 20)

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
