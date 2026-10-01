"""Rooms, and the accident they exist to prevent.

Before 2026-09-19 every light was one flat list and "all" meant the list. The
living room lights were kept out of it by hiding them, because the first time
they were in it, "turn off all the lights" at bedtime switched off a room
Chris was sitting in. These tests hold the fix down: a command means the room
it was meant for, nothing said means the bedroom, and reaching the whole
apartment takes words that say so.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import config, devmode, lights, presets, scenes


class RoomTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        lights.clear_claims()

    def _names(self, room=None):
        return {d["name"] for d in lights.inventory(room=room)}

    # -- the catalogue -----------------------------------------------------

    def test_every_light_knows_its_room(self) -> None:
        for light in lights.inventory(room=config.EVERYWHERE):
            self.assertIn(light["room"], config.rooms(), light["name"])

    def test_the_two_rooms_hold_different_lights(self) -> None:
        bedroom, living = self._names("bedroom"), self._names("living room")
        self.assertTrue(bedroom)
        self.assertTrue(living)
        self.assertEqual(bedroom & living, set())

    def test_a_light_in_no_room_is_invisible(self) -> None:
        self.assertTrue(config.light_hidden("Kitchen strip"))
        self.assertIsNone(config.room_of("Kitchen strip"))
        self.assertNotIn("Kitchen strip", self._names(config.EVERYWHERE))

    # -- the accident ------------------------------------------------------

    def test_turning_everything_off_leaves_the_living_room_alone(self) -> None:
        lights.set_light("all", on=True, room="living room")
        lights.set_light("all", on=False)          # no room said: the bedroom
        for light in lights.inventory(room="living room"):
            self.assertTrue(lights.get_state(light["name"])["on"],
                            f"{light['name']} was switched off from the bedroom")
        for light in lights.inventory(room="bedroom"):
            self.assertFalse(lights.get_state(light["name"])["on"])

    def test_nothing_said_means_the_bedroom(self) -> None:
        picked = {t["name"] for t in lights.targets("all")}
        self.assertEqual(picked, self._names("bedroom"))

    def test_the_whole_apartment_has_to_be_asked_for(self) -> None:
        picked = {t["name"] for t in lights.targets("all", room="the whole apartment")}
        self.assertEqual(picked, self._names(config.EVERYWHERE))

    def test_an_unknown_room_does_not_become_every_room(self) -> None:
        """A room nobody recognises is the bedroom, never the whole flat."""
        self.assertEqual(config.resolve_room("kitchen"), config.DEFAULT_ROOM)
        picked = {t["name"] for t in lights.targets("all", room="kitchen")}
        self.assertEqual(picked, self._names("bedroom"))

    # -- the words ---------------------------------------------------------

    def test_the_lamp_means_the_bedroom_one(self) -> None:
        self.assertEqual(lights.resolve("lamp", room="bedroom")["name"],
                         "Bedroom bulb")

    def test_two_lamps_in_one_room_is_a_question_not_a_guess(self) -> None:
        """'lamp' in the living room names two things. Refusing beats
        quietly reaching into the bedroom for the one it is not."""
        with self.assertRaises(ValueError) as caught:
            lights.resolve("lamp", room="living room")
        self.assertIn("ambiguous", str(caught.exception))

    def test_a_light_in_the_other_room_still_answers(self) -> None:
        """Said from bed, "the ikea lamp" is about the living room."""
        self.assertEqual(lights.resolve("ikea lamp", room="bedroom")["name"],
                         "Living room ikea lamp")

    def test_tv_means_a_different_light_in_each_room(self) -> None:
        self.assertEqual(lights.resolve("tv", room="bedroom")["name"],
                         "RGBIC TV Backlight")
        self.assertEqual(lights.resolve("tv", room="living room")["name"],
                         "living room TV light")

    # -- looks -------------------------------------------------------------

    def test_a_look_paints_one_room(self) -> None:
        scenes.apply_scene("wind_down")
        touched = {r["light"] for r in
                   presets.apply("wind_down")["results"]}
        self.assertEqual(touched, self._names("bedroom"))

    def test_a_look_can_be_asked_for_in_the_living_room(self) -> None:
        touched = {r["light"] for r in
                   presets.apply("hangout", room="living room")["results"]}
        self.assertEqual(touched, self._names("living room"))

    def test_sleep_does_not_darken_the_living_room(self) -> None:
        lights.set_light("all", on=True, room="living room")
        scenes.apply_scene("sleep")
        for light in lights.inventory(room="living room"):
            self.assertTrue(lights.get_state(light["name"])["on"],
                            f"{light['name']} went dark at bedtime")

    # -- the plug ----------------------------------------------------------

    def test_the_plug_is_in_the_catalogue_with_one_knob(self) -> None:
        plug = lights.resolve("ikea lamp")
        self.assertEqual(plug["supports"], ["turn"])
        self.assertEqual(plug["room"], "living room")

    def test_a_colour_for_the_whole_room_does_not_fail_on_the_plug(self) -> None:
        """A plug cannot be blue. Saying so is right; failing the room is not."""
        out = lights.set_light("all", room="living room", on=True, color="blue")
        self.assertTrue(out["ok"], out)

    # -- readouts ----------------------------------------------------------

    def test_a_readout_shows_the_whole_flat_by_default(self) -> None:
        """Reading is not commanding: showing a light he did not ask about is
        harmless, switching one off is not."""
        shown = {row["name"] for row in lights.snapshot()}
        self.assertEqual(shown, self._names(config.EVERYWHERE))

    def test_a_readout_can_be_narrowed_to_one_room(self) -> None:
        shown = {row["name"] for row in lights.snapshot(room="living room")}
        self.assertEqual(shown, self._names("living room"))

    def test_every_readout_row_says_which_room(self) -> None:
        for row in lights.snapshot():
            self.assertIn("room", row, row["name"])


if __name__ == "__main__":
    unittest.main()
