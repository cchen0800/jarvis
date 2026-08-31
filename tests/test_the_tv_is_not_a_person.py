"""Chris's television made his bedroom read as crowded, for hours at a time.

Four voices in a room with one person in it. `v1` was Chris, with 1985 words.
`v3`, `v4` and `v5` had 19, 120 and 17 words between them across 483 "turns",
which is not how a person talks. With more than one voice talking, the room
is a conversation Jarvis is not in, so his reply window collapses from twelve
seconds to two and a half, and a one second pause became enough to lose him.

Three separate faults made that happen, and each is closed here.

  The television counted as a stranger. Every fragment it produced that could
  not be placed was written down as a voice in the room, so anything playing
  was permanently a second person.

  Overheard audio taught the roster. A fragment that half-matched still
  dragged a centroid towards itself, so a voice slowly turned into whatever
  the room kept making, and then attracted more of it.

  The test harness enrolled. tools/mouth.py speaks with a synthesised voice
  and ran dozens of times a day.
"""
from __future__ import annotations

import time
import unittest

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import voices

import ears


class _Roster:
    """The voice file, in memory, so a test never touches the real one."""

    def __enter__(self):
        self.file = voices.FILE
        voices.FILE = voices.FILE.with_name("voices.tv-test.json")
        voices.FILE.unlink(missing_ok=True)
        voices._cache, voices._mtime = None, -1.0
        return self

    def __exit__(self, *a):
        voices.FILE.unlink(missing_ok=True)
        voices.FILE = self.file
        voices._cache, voices._mtime = None, -1.0


def _voice(seed: int, seconds: float = 1.2) -> np.ndarray:
    """Something with enough structure in it to fingerprint."""
    rng = np.random.default_rng(seed)
    n = int(voices.RATE * seconds)
    t = np.arange(n) / voices.RATE
    tone = sum(np.sin(2 * np.pi * f * t) for f in (110 + seed * 17, 320, 700))
    noise = rng.normal(0, 0.15, n)
    return ((tone / 3 + noise) * 9000).astype(np.int16)


class TheTelevisionIsNotAStrangerTests(unittest.TestCase):

    def test_an_unplaceable_voice_over_the_room_is_not_written_down(self) -> None:
        with _Roster():
            voices.observe(_voice(1), enrol=False, background=True)
            self.assertEqual(voices._load()["recent"], [])

    def test_the_same_voice_in_a_quiet_room_is(self) -> None:
        # The difference is the room, not the voice. Same audio, both ways.
        with _Roster():
            voices.observe(_voice(1), enrol=False, background=False)
            self.assertEqual(len(voices._load()["recent"]), 1)

    def test_a_television_alone_cannot_crowd_the_room(self) -> None:
        with _Roster():
            for seed in range(6):
                voices.observe(_voice(seed), enrol=False, background=True)
            self.assertFalse(voices.crowded())

    def test_chris_speaking_over_the_television_still_counts(self) -> None:
        # He is placeable, so he is written down whatever else is on.
        with _Roster():
            me = _voice(3)
            voices.observe(me, "hey jarvis turn the lights down")
            voices.observe(me, enrol=False, background=True)
            self.assertTrue([r for r in voices._load()["recent"] if r["sid"]])


class OverheardAudioDoesNotTeachTests(unittest.TestCase):
    """A voice turning into whatever the room keeps making is how three
    phantoms reached hundreds of turns on almost no words."""

    def test_room_audio_leaves_the_fingerprint_alone(self) -> None:
        with _Roster():
            me = _voice(4)
            voices.observe(me, "hey jarvis")
            before = list(voices._load()["speakers"].values())[0]["centroid"]
            for _ in range(5):
                voices.observe(_voice(4), enrol=False)
            after = list(voices._load()["speakers"].values())[0]["centroid"]
            self.assertEqual(before, after)

    def test_room_audio_does_not_count_as_a_turn(self) -> None:
        # Turns are sentences said TO Jarvis. Counting fragments made the
        # number meaningless: one voice reached 341 turns on 120 words.
        with _Roster():
            me = _voice(5)
            voices.observe(me, "hey jarvis")
            for _ in range(4):
                voices.observe(_voice(5), enrol=False)
            sp = list(voices._load()["speakers"].values())[0]
            self.assertEqual(sp["turns"], 1)

    def test_speaking_to_him_still_teaches(self) -> None:
        # The good data is unaffected: a sentence addressed to Jarvis is
        # somebody saying something, and it still shapes the voice.
        with _Roster():
            voices.observe(_voice(6), "hey jarvis")
            before = list(voices._load()["speakers"].values())[0]["centroid"]
            # A second sentence from the same voice: near enough to match,
            # not identical, which is what a real one is.
            voices.observe(_voice(6, seconds=1.6), "turn the lights off")
            row = list(voices._load()["speakers"].values())[0]
            self.assertEqual(len(voices._load()["speakers"]), 1, "same voice")
            self.assertNotEqual(before, row["centroid"])
            self.assertEqual(row["turns"], 2)

    def test_room_audio_still_cannot_mint_a_person(self) -> None:
        with _Roster():
            voices.observe(_voice(7), enrol=False)
            self.assertEqual(voices._load()["speakers"], {})


class TheHarnessIsNotAResidentTests(unittest.TestCase):
    """Every e2e run taught the roster that a fourth person lives here."""

    def _sess(self, device_id: str):
        s = ears.Session(ws=None)
        s.device = {"id": device_id, "name": "x"}
        return s

    def test_the_qa_voice_never_enrols(self) -> None:
        with _Roster():
            self._sess("qa-e2e")._heard_voice(_voice(8), "hey jarvis")
            self.assertEqual(voices._load()["speakers"], {})

    def test_a_real_device_still_does(self) -> None:
        with _Roster():
            self._sess("macbook-air")._heard_voice(_voice(9), "hey jarvis")
            self.assertEqual(len(voices._load()["speakers"]), 1)

    def test_the_qa_voice_is_not_overheard_either(self) -> None:
        # Presence is the other half. A synthetic voice counted as somebody
        # in the room even when it enrolled nothing.
        with _Roster():
            s = self._sess("qa-e2e")
            s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.05)
            self.assertEqual(voices._load()["recent"], [])


class KnowingSomethingIsPlayingTests(unittest.TestCase):
    """The one question the roster could not answer for itself."""

    def _sess(self):
        s = ears.Session(ws=None)
        s.device = {"id": "macbook-air", "name": "x"}
        return s

    def test_a_quiet_room_is_not_playing_anything(self) -> None:
        s = self._sess()
        s.noise = 0.003                       # about -50 dBFS, Chris's bedroom
        s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.003)
        self.assertFalse(s.something_is_playing())

    def test_a_floor_that_rises_and_stays_up_is(self) -> None:
        s = self._sess()
        s.noise = 0.014                       # about -37 dBFS, something on
        s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.014)
        s.floor_high_since = time.time() - ears.PLAYING_FOR_S - 1
        self.assertTrue(s.something_is_playing())

    def test_one_loud_moment_is_not_a_television(self) -> None:
        # A door slamming raises the floor for a second. It is not a show.
        s = self._sess()
        s.noise = 0.014
        s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.014)
        self.assertFalse(s.something_is_playing())

    def test_it_says_so_when_the_room_starts_and_stops(self) -> None:
        # A rule that quietly changes who counts as being in the room is a
        # rule nobody can debug. Both edges get a line.
        said: list[str] = []
        was, ears.log = ears.log, said.append
        try:
            s = self._sess()
            s.noise = 0.014
            s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.014)
            s.floor_high_since = time.time() - ears.PLAYING_FOR_S - 1
            s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.014)
            s.noise = 0.002
            s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.002)
        finally:
            ears.log = was
        self.assertIn("has something playing", " ".join(said))
        self.assertIn("is quiet again", " ".join(said))

    def test_the_floor_dropping_ends_it(self) -> None:
        s = self._sess()
        s.noise = 0.014
        s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.014)
        s.floor_high_since = time.time() - 100
        s.noise = 0.002
        s.overhear(np.zeros(ears.CHUNK, dtype=np.int16), 0.002)
        self.assertFalse(s.something_is_playing())


if __name__ == "__main__":
    unittest.main()
