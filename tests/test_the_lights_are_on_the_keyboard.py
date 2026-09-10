"""The room's lights on the laptop keyboard.

On 2026-09-10 Chris asked for ctrl+option+1, 2, 3, 4 to flip the lights
without saying a word. The keys live in JarvisKeys on the laptop, which knows
nothing about the room: it asks GET /lights/keys which number is which and
POSTs the number to /lights/toggle. Everything that decides what a number
means lives here, in one place, so the rules these tests hold are the whole
contract the keyboard has with the room.

The order is the room as seen from the desk (the inventory order), "all" is
the number after the last light, and a toggle reports what the room did.
"""
from __future__ import annotations

import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import lights


def _state(name: str) -> bool:
    return bool(lights.get_state(name).get("on"))


class TheKeysTests(unittest.TestCase):
    def setUp(self) -> None:
        self.names = [t["name"] for t in lights.inventory()]
        self.assertGreaterEqual(len(self.names), 2, "the simulated room has lights")
        lights.set_light("all", on=False)

    def test_the_numbers_follow_the_room_and_all_comes_last(self) -> None:
        keys = lights.keyed()
        self.assertEqual([k["name"] for k in keys], self.names + ["all"])
        self.assertEqual([k["key"] for k in keys],
                         list(range(1, len(self.names) + 2)))

    def test_one_press_lights_it_and_the_next_darkens_it(self) -> None:
        first = self.names[0]
        out = lights.toggle(1)
        self.assertTrue(out["ok"])
        self.assertEqual(out["name"], first)
        self.assertTrue(out["on"])
        self.assertTrue(_state(first), f"{first} did not come on")
        # Only that light moved.
        for other in self.names[1:]:
            self.assertFalse(_state(other), f"key 1 also moved {other}")
        out = lights.toggle(1)
        self.assertFalse(out["on"])
        self.assertFalse(_state(first), f"{first} did not go off")

    def test_a_number_arrives_as_text_from_the_keyboard(self) -> None:
        """The agent sends JSON, and a string "2" must mean the same as 2."""
        second = self.names[1]
        lights.toggle("2")
        self.assertTrue(_state(second))

    def test_all_lights_a_half_lit_room_before_it_darkens_it(self) -> None:
        all_key = len(self.names) + 1
        lights.set_light(self.names[0], on=True)
        out = lights.toggle(all_key)
        self.assertTrue(out["on"], "a half-lit room should be lit, not darkened")
        self.assertTrue(all(_state(n) for n in self.names))
        out = lights.toggle(all_key)
        self.assertFalse(out["on"])
        self.assertFalse(any(_state(n) for n in self.names))
        # The word works as well as the number.
        lights.toggle("all")
        self.assertTrue(all(_state(n) for n in self.names))

    def test_a_number_past_the_room_says_which_numbers_exist(self) -> None:
        with self.assertRaises(ValueError) as caught:
            lights.toggle(len(self.names) + 2)
        for k in lights.keyed():
            self.assertIn(k["name"], str(caught.exception))

    def test_a_press_is_a_command_from_chris(self) -> None:
        """A keypress pauses the ambient mood the way a spoken command does:
        it stamps the claim, so a scene hand-back cannot undo it."""
        first = self.names[0]
        before = lights.claimed_at(first)
        lights.toggle(1)
        self.assertGreater(lights.claimed_at(first), before)


class TheDoorTests(unittest.TestCase):
    """The routes JarvisKeys calls, by the names it calls them."""

    def test_the_keyboard_has_its_two_routes(self) -> None:
        import server
        self.assertIn("/lights/keys", server.ROUTES["GET"])
        self.assertIn("/lights/toggle", server.ROUTES["POST"])
        keys = server.ROUTES["GET"]["/lights/keys"]({}, {})
        self.assertEqual(keys, lights.keyed())

    def test_a_press_through_the_door_moves_the_light(self) -> None:
        import server
        lights.set_light("all", on=False)
        out = server.ROUTES["POST"]["/lights/toggle"]({}, {"key": 1})
        self.assertTrue(out["on"])
        self.assertTrue(_state(lights.inventory()[0]["name"]))

    def test_a_press_with_no_number_is_a_missing_field(self) -> None:
        """KeyError is what the server turns into a 400, not a 500."""
        import server
        with self.assertRaises(KeyError):
            server.ROUTES["POST"]["/lights/toggle"]({}, {})


if __name__ == "__main__":
    unittest.main()
