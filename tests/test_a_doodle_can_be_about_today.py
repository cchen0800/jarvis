"""He draws what is going on, not only what is in his recipe book.

Chris, 2026-09-08: "I like the doodles that were also representative of
things that were going on in this world, as if it was a custom doodle every
time."

Thirteen hand-written recipes cannot do that: a fern is a fern and today is
not. What today needs is a VOCABULARY, and homectl/tabler.py is 4,231 line
icons (Tabler, MIT) that can be named and drawn. The doodle grammar takes a
named thing wherever it takes path data, and by the time the page sees it,
it is path data like anything else: the renderer never learns that an icon
set exists.

The rules these hold:

- **The vocabulary answers in plain English, or it answers nothing.** The
  model cannot be handed 4,231 names, so it asks for "a rain cloud". An icon
  that is only nearly the thing asked for is worse on a television than a
  gap, so `find` is allowed to return None.
- **The headline scanner is pickier than the model.** It reads words nobody
  chose for it, and Tabler is full of widget names that are also ordinary
  English. Left loose it drew a shop, an arrow and a rounded corner for "a
  coffee shop on the corner".
- **The transform keeps path data as path data.** An icon is scaled and
  moved into the 0-100 square here, not on the page.
- **Nothing drawable is not a drawing.** A headline with no thing in it
  falls back to a recipe rather than putting a blank on the television.
"""
from __future__ import annotations

import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import doodle, tabler


class TheVocabularyTests(unittest.TestCase):
    def test_it_is_the_size_it_claims_to_be(self) -> None:
        names = tabler.names()
        self.assertGreater(len(names), 4000)
        self.assertNotIn("brand-github", names, "company logos are not doodles")
        self.assertFalse([n for n in names if n.endswith("-off")],
                         "the crossed-out twins came along too")

    def test_it_answers_the_way_a_person_asks(self) -> None:
        for query, want in [("rocket", "rocket"), ("a rocket", "rocket"),
                            ("rain cloud", "cloud-rain"), ("television", "device-tv"),
                            ("a bicycle", "bike"), ("stock market", "chart-line"),
                            ("satellites", "satellite"), ("coffee", "coffee")]:
            self.assertEqual(tabler.find(query), want, query)

    def test_nothing_is_a_real_answer(self) -> None:
        for query in ("", "   ", "wibble nonsense", "asdfgh"):
            self.assertIsNone(tabler.find(query), query)

    def test_the_scanner_refuses_what_the_model_may_have(self) -> None:
        """Strict mode is for words nobody chose. `corner` is a real Tabler
        icon and a real English word, and the drawing wants neither."""
        for widget in ("corner", "round", "line", "devices", "layout"):
            self.assertIsNone(tabler.find(widget, strict=True), widget)
            # ... but a model that asks for one by name still gets it.
        self.assertEqual(tabler.find("corner-down-left"), "corner-down-left")

    def test_a_pair_of_words_gets_the_exact_name_or_nothing(self) -> None:
        """The bug: `rain flooding` scored a match on the second word alone,
        took the pair, and the rain was never drawn."""
        self.assertIsNone(tabler.find("rain flooding", strict=True))
        self.assertEqual(tabler.find("cloud rain", strict=True), "cloud-rain")


class ThePlacingTests(unittest.TestCase):
    def test_an_icon_lands_in_the_square_it_was_given(self) -> None:
        import re
        got = tabler.strokes("rocket", x=30, y=70, size=20)
        self.assertTrue(got)
        nums = [float(v) for d in got for v in re.findall(r"-?\d+\.?\d*", d)]
        self.assertTrue(all(-1 <= v <= 101 for v in nums[:2]), nums[:2])
        # The whole glyph sits inside its box: the first move is the only
        # absolute pair, and 24 units scaled by 20/24 spans exactly 20.
        first = got[0].split()
        self.assertEqual(first[0], "M")
        self.assertGreaterEqual(float(first[1]), 30 - 10)
        self.assertLessEqual(float(first[1]), 30 + 10)

    def test_scaling_leaves_arc_flags_alone(self) -> None:
        """An arc is radii, a rotation, two flags and an endpoint. Scale the
        flags and it sweeps the other way round."""
        out = tabler.transform("M 10 10 a 4 4 0 0 1 8 0", 2.0, 0, 0)
        self.assertEqual(out, "M 20 20 a 8 8 0 0 1 16 0")

    def test_an_unknown_command_is_refused_not_guessed(self) -> None:
        with self.assertRaises(ValueError):
            tabler.transform("M 1 1 W 5", 2.0, 0, 0)

    def test_an_icon_nobody_has_draws_nothing(self) -> None:
        self.assertEqual(tabler.strokes("no-such-icon"), [])


class TheGrammarTakesANameTests(unittest.TestCase):
    def test_a_named_thing_becomes_path_data(self) -> None:
        out = doodle.normalize({"strokes": [
            {"d": "M6 82 L94 82", "width": 4},
            {"icon": "rocket", "x": 38, "y": 46, "size": 34, "color": "coral"},
            {"icon": "a moon", "x": 78, "y": 24, "size": 18},
        ], "because": "for the test"})
        self.assertEqual(out["drew"], ["rocket", "moon"])
        self.assertEqual(out["about"], "a doodle of a rocket and a moon")
        self.assertGreater(len(out["strokes"]), 3)
        for s in out["strokes"]:
            self.assertNotIn("icon", s, "an icon reached the page unresolved")
            self.assertTrue(s["d"].startswith("M"))
        self.assertEqual(out["strokes"][1]["color"], "coral")

    def test_the_order_written_is_the_order_drawn(self) -> None:
        out = doodle.normalize({"strokes": [
            {"icon": "moon", "size": 10}, {"d": "M1 1 L9 9"}]})
        self.assertEqual(out["strokes"][-1]["d"], "M1 1 L9 9")

    def test_an_icon_nobody_has_is_said_not_swallowed(self) -> None:
        with self.assertRaises(ValueError) as e:
            doodle.normalize({"strokes": [{"icon": "wibble nonsense"}]})
        self.assertIn("wibble nonsense", str(e.exception))

    def test_the_icon_count_is_capped(self) -> None:
        many = [{"icon": "moon", "x": i, "size": 8} for i in range(doodle.MAX_ICONS + 6)]
        out = doodle.normalize({"strokes": many})
        self.assertEqual(len(out["drew"]), doodle.MAX_ICONS)


class WhatTodayLooksLikeTests(unittest.TestCase):
    HEADLINES = {
        "Heavy rain and flooding expected across Los Angeles": ["cloud-rain", "droplet"],
        "SpaceX launches 60 satellites into orbit": ["rocket", "satellite"],
        "A new coffee shop opens on the corner": ["coffee", "building-store"],
    }

    def test_a_headline_becomes_things_that_can_be_drawn(self) -> None:
        for line, want in self.HEADLINES.items():
            self.assertEqual(doodle.words_to_icons(line), want, line)

    def test_a_headline_with_nothing_in_it_draws_nothing(self) -> None:
        self.assertEqual(doodle.words_to_icons("He said she said, they agreed"), [])
        self.assertIsNone(doodle.about_today("He said she said, they agreed"))

    def test_the_scene_is_a_drawing_with_a_reason(self) -> None:
        line = "SpaceX launches 60 satellites into orbit"
        spec = doodle.about_today(line, seed=3, hold=90)
        body = doodle.normalize(spec)
        self.assertEqual(body["hold"], 90)
        self.assertIn("rocket", body["drew"])
        self.assertIn("satellites", body["because"])
        self.assertGreater(len(body["strokes"]), 6,
                           "no ground line, no shading: an icon on its own")
        self.assertTrue(spec["recipe"].startswith("today: "))

    def test_the_same_day_draws_the_same_thing(self) -> None:
        a = doodle.about_today("SpaceX launches 60 satellites", seed=11)
        b = doodle.about_today("SpaceX launches 60 satellites", seed=11)
        self.assertEqual(a, b, "a poll while it is up would redraw it")

    def test_a_scene_with_nothing_in_it_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            doodle.scene([])

    def test_every_layout_draws(self) -> None:
        """Four layouts, and one of them takes two icons or it cannot run."""
        seen = set()
        for seed in range(60):
            spec = doodle.scene(["rocket", "moon", "coffee"], seed=seed)
            seen.add(spec["strokes"][0].get("icon") or "path")
            body = doodle.normalize(spec)
            self.assertGreaterEqual(len(body["drew"]), 1, seed)
        self.assertTrue(seen)


if __name__ == "__main__":
    unittest.main()
