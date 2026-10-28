"""The looks on the laptop keyboard.

On 2026-09-10 Chris asked for ctrl+option+1, 2, 3, 4 to reach the room
without a word, then pointed at the phone's grid of looks and said everything
on it gets a number. The keys live in JarvisKeys on the laptop, which knows
nothing about the room: it asks GET /keys which number is which and POSTs
the number to /keys/press. Everything that decides what a number means lives
in homectl/keys.py, so the rules these tests hold are the whole contract the
keyboard has with the room.

The order is the phone's order (the presets, as he keeps them), a press is
the same as tapping that tile, and a number past the grid is refused with
the numbers that exist.
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, fade, keys, presets


class TheLetterTests(unittest.TestCase):
    """ctrl+option+X is good night, asked for 2026-09-20.

    A letter and not a number because the numbers follow the phone's grid:
    Night is 8 only because it is eighth, and dragging one tile would move
    it. Good night is reached for in the dark, so it must not wander.
    """

    def test_x_is_good_night(self) -> None:
        self.assertEqual(keys.LETTERS["x"], "night")
        self.assertEqual(keys.press("x")["name"], "night")

    def test_the_chord_and_the_sentence_are_the_same_act(self) -> None:
        """Said out loud, good night is the night look gliding to dark over
        fifteen minutes (2026-10-28), and nothing else. The key must not
        grow its own idea of bedtime."""
        with mock.patch.object(keys.presets, "apply",
                               wraps=keys.presets.apply) as applied:
            keys.press("x")
        applied.assert_called_once_with("night", fade_s=fade.GOODNIGHT_S)
        said = (Path(__file__).resolve().parent.parent / "server.py").read_text()
        self.assertIn('presets.apply("night", fade_s=fade.GOODNIGHT_S)', said)

    def test_a_letter_beats_a_look_that_steals_its_name(self) -> None:
        """A look called "X" must not shadow the chord: the chord is the
        thing Chris's hand knows in the dark."""
        with mock.patch.object(keys, "LETTERS", {"x": "night"}), \
             mock.patch.object(keys, "keyed", return_value=[
                 {"key": 1, "name": "x", "label": "X"},
                 {"key": 2, "name": "night", "label": "Night"}]), \
             mock.patch.object(keys.presets, "apply",
                               return_value={"ok": True}) as applied:
            keys.press("x")
        applied.assert_called_once_with("night", fade_s=fade.GOODNIGHT_S)

    def test_an_unbound_letter_says_what_the_letters_are(self) -> None:
        with self.assertRaises(ValueError) as caught:
            keys.press("q")
        self.assertIn("x night", str(caught.exception))


class TheKeysTests(unittest.TestCase):
    def setUp(self) -> None:
        self.looks = presets.all_presets()
        self.assertGreaterEqual(len(self.looks), 2, "the room has looks")

    def test_the_numbers_follow_the_phone(self) -> None:
        keyed = keys.keyed()
        self.assertEqual([k["name"] for k in keyed],
                         [p["name"] for p in self.looks])
        self.assertEqual([k["key"] for k in keyed],
                         list(range(1, len(self.looks) + 1)))
        for k in keyed:
            self.assertTrue(k["label"], f"key {k['key']} has no label to log")

    def test_a_press_is_a_tap_on_that_tile(self) -> None:
        last = len(self.looks)
        out = keys.press(last)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["name"], self.looks[-1]["name"])
        self.assertEqual(out["label"], self.looks[-1]["label"])
        self.assertEqual(config.read_state().get("scene"), self.looks[-1]["name"],
                         "the room does not say it is wearing that look")
        out = keys.press(1)
        self.assertEqual(config.read_state().get("scene"), self.looks[0]["name"])

    def test_a_number_arrives_as_text_from_the_keyboard(self) -> None:
        """The agent sends JSON, and a string "2" must mean the same as 2."""
        out = keys.press("2")
        self.assertEqual(out["name"], self.looks[1]["name"])

    def test_a_name_or_a_label_reaches_the_same_look(self) -> None:
        look = self.looks[-1]
        self.assertEqual(keys.press(look["name"])["key"], len(self.looks))
        self.assertEqual(keys.press(look["label"].upper())["key"], len(self.looks))

    def test_a_number_past_the_grid_says_which_numbers_exist(self) -> None:
        with self.assertRaises(ValueError) as caught:
            keys.press(len(self.looks) + 1)
        for k in keys.keyed():
            self.assertIn(k["label"], str(caught.exception))

    def test_reordering_the_phone_renumbers_the_keys(self) -> None:
        """The tile in the third place is key 3, whatever he drags there."""
        reversed_looks = list(reversed(self.looks))
        with mock.patch.object(presets, "all_presets", return_value=reversed_looks):
            self.assertEqual(keys.keyed()[0]["name"], self.looks[-1]["name"])
            self.assertEqual(keys.press(1)["name"], self.looks[-1]["name"])


class TheDoorTests(unittest.TestCase):
    """The routes JarvisKeys calls, by the names it calls them."""

    def test_the_keyboard_has_its_two_routes(self) -> None:
        import server
        self.assertIn("/keys", server.ROUTES["GET"])
        self.assertIn("/keys/press", server.ROUTES["POST"])
        self.assertEqual(server.ROUTES["GET"]["/keys"]({}, {}), keys.keyed())

    def test_a_press_through_the_door_puts_on_the_look(self) -> None:
        import server
        looks = presets.all_presets()
        out = server.ROUTES["POST"]["/keys/press"]({}, {"key": len(looks)})
        self.assertEqual(out["name"], looks[-1]["name"])
        self.assertEqual(config.read_state().get("scene"), looks[-1]["name"])

    def test_a_press_with_no_number_is_a_missing_field(self) -> None:
        """KeyError is what the server turns into a 400, not a 500."""
        import server
        with self.assertRaises(KeyError):
            server.ROUTES["POST"]["/keys/press"]({}, {})


if __name__ == "__main__":
    unittest.main()
