"""Asked what the room is doing, he reads it rather than guessing.

On 2026-08-31 the harness asked "are any lights on right now" at a bedroom
with all three lights on at 85%. He answered "nah, looks like everything's
off". He was not inventing it: the live session's `room_state` handed him
`lights.inventory()`, which is the catalogue of bulbs. It carries a name, an
id, a model and a transport, and nothing at all about on, off or brightness.
Given a list with no state in it, a model guesses, and a guess is delivered in
the same confident voice as an answer.

The same tool over HTTP had always been right, because it reads `/room`. Two
implementations of one tool disagreed, and the one running in the bedroom was
the wrong one.

The rule these tests hold: anything that reports the room reports its state.
"""
from __future__ import annotations

import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import lights, live


class HeReadsTheRoomTests(unittest.TestCase):
    def test_the_snapshot_says_what_every_light_is_doing(self) -> None:
        shot = lights.snapshot()
        self.assertTrue(shot, "the simulated room has lights")
        for entry in shot:
            self.assertIn("on", entry, f"{entry['name']} has no on/off state")
            self.assertIn("brightness", entry,
                          f"{entry['name']} has no brightness")

    def test_room_state_carries_that_state_to_the_model(self) -> None:
        """The tool the live session actually calls, not its HTTP twin."""
        out = live.Tools()._room_state({})
        self.assertIn("lights", out)
        self.assertTrue(out["lights"], "room_state named no lights at all")
        for entry in out["lights"]:
            self.assertIn("on", entry,
                          "room_state handed the model a catalogue, not a room")

    def test_a_light_that_is_on_reads_as_on(self) -> None:
        """The failure was a wrong answer, not a missing key."""
        first = lights.snapshot()[0]["name"]
        lights.set_light(first, on=True, brightness=85)
        after = {e["name"]: e for e in live.Tools()._room_state({})["lights"]}
        self.assertTrue(after[first]["on"],
                        f"{first} was turned on and still reads as off")


if __name__ == "__main__":
    unittest.main()
