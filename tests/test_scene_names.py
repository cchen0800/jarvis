"""Chris says what he wants, not what the file calls it.

Every look had to be named verbatim: `wind_down` worked and "something warm
and low for the end of the day" did not, even though that sentence is the
preset's own description. Chris asked for this to stop on 2026-08-31. Being
told his own room has no such scene is a worse answer than picking the
obvious one, and an assistant that needs the exact string is a command line
with a voice.

The rule these tests hold: guess when one look is clearly the answer, ask
when two are, and never invent one that is not there.
"""
from __future__ import annotations

import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import presets


class HeSaysItHisOwnWayTests(unittest.TestCase):
    def picks(self, said: str) -> str | None:
        hit = presets.find(said)
        return hit["name"] if hit else None

    def test_the_exact_name_still_wins_outright(self) -> None:
        for name in ("wind_down", "movie", "deep_work", "sleep"):
            self.assertEqual(self.picks(name), name)

    def test_spaces_instead_of_underscores(self) -> None:
        self.assertEqual(self.picks("wind down"), "wind_down")
        self.assertEqual(self.picks("deep work"), "deep_work")

    def test_a_name_buried_in_a_sentence(self) -> None:
        self.assertEqual(self.picks("put on the movie one"), "movie")
        self.assertEqual(self.picks("movie mode"), "movie")

    def test_described_rather_than_named(self) -> None:
        """The descriptions are already written; they should be reachable."""
        self.assertEqual(self.picks("something warm and low"), "wind_down")
        self.assertEqual(self.picks("make it bright and cold"), "workout")
        self.assertEqual(self.picks("time to focus"), "deep_work")
        self.assertEqual(self.picks("cool blue white"), "trading")

    def test_being_the_words_beats_merely_containing_them(self) -> None:
        """`sleep` IS "everything off". `movie` is "backlight only,
        everything else off", which means nearly the opposite. Word overlap
        alone tied them, and a tie meant Chris got asked which he meant."""
        self.assertEqual(self.picks("everything off"), "sleep")

    def test_a_look_that_does_not_exist_is_not_invented(self) -> None:
        self.assertIsNone(self.picks("party time in here"))
        self.assertIsNone(self.picks("aurora borealis"))

    def test_nothing_asked_for_is_nothing_chosen(self) -> None:
        self.assertIsNone(self.picks(""))
        self.assertIsNone(self.picks("   "))

    def test_a_refusal_names_what_would_have_worked(self) -> None:
        with self.assertRaises(ValueError) as caught:
            presets.get("aurora borealis")
        said = str(caught.exception)
        self.assertIn("Did you mean", said)
        self.assertTrue(any(p["name"] in said for p in presets.all_presets()))


if __name__ == "__main__":
    unittest.main()
