"""A television does not lower Chris's voice, it buries it.

Measured on the Mini on 2026-09-01, over a YouTube video:

    08:26:03 room: loudest -6 dBFS, floor -34 dBFS, best wake 0.00 (fires at 0.50)
    08:27:03 room: loudest -6 dBFS, floor -34 dBFS, best wake 0.05 (fires at 0.50)
    08:24:52 room: loudest -12 dBFS, floor -34 dBFS, best wake 0.27 (fires at 0.50)

and in the same room twenty minutes earlier, with nothing on:

    08:11:07 wake (0.70) at -39 dBFS over a -39 dBFS room

The transcript second opinion already rescues a bad score ("wake by transcript
(0.31): 'jervis.'"), but it only ran above a FIXED floor of 0.15. Over the
video almost every attempt scored under that, so it never ran and Chris was
dropped with no line in the log at all.

A fixed number is a guess about a room that changes. `voiced()` solved the
same problem for the same reason and says so in its docstring: the floor
moves, so the answer has to move with it. Two readings decide this one, the
room's and his.
"""
import math
import unittest

import ears


class _Room:
    """Just enough Session to exercise the floor."""
    def __init__(self, noise: float):
        self.noise = noise
    voiced = ears.Session.voiced
    near_miss_floor = ears.Session.near_miss_floor
    near_miss_slide = ears.Session.near_miss_slide


def _talking(noise: float) -> float:
    """His voice well clear of the room."""
    return _Room(noise).near_miss_floor(noise * 6)


def _just_the_room(noise: float) -> float:
    return _Room(noise).near_miss_floor(noise * 0.9)


class AQuietRoomIsUnchangedTests(unittest.TestCase):
    """Everything that works today has to keep working. Only the loud case
    is allowed to move."""

    def test_the_floor_is_exactly_what_it_always_was(self):
        self.assertEqual(_talking(ears.QUIET_NOISE), ears.NEAR_MISS)
        self.assertEqual(_talking(0.001), ears.NEAR_MISS)

    def test_a_quiet_room_does_not_require_him_to_be_loud(self):
        """Today's behaviour transcribes a near miss whatever the level. A
        mumble at 3am must not become a new way to be ignored."""
        self.assertEqual(_just_the_room(ears.QUIET_NOISE), ears.NEAR_MISS)


class ALoudRoomSlidesTests(unittest.TestCase):

    def test_the_television_floor_reaches_the_scores_he_actually_leaves(self):
        """0.05 and 0.27 were real attempts at -34 dBFS. Both must now get
        the transcriber."""
        floor = _talking(0.02)
        self.assertLessEqual(floor, 0.05)
        self.assertLessEqual(floor, 0.27)

    def test_it_slides_rather_than_switching(self):
        """A room half as loud gets a floor in between, not one end or the
        other."""
        mid = _talking(0.008)
        self.assertLess(mid, ears.NEAR_MISS)
        self.assertGreater(mid, ears.NEAR_MISS_LOUD)

    def test_louder_is_always_lower(self):
        floors = [_talking(n) for n in (0.003, 0.006, 0.01, 0.014, 0.02)]
        self.assertEqual(floors, sorted(floors, reverse=True))

    def test_it_bottoms_out_rather_than_running_away(self):
        """The rolling floor clamps each sample at 0.02, so that is the real
        ceiling, but a bad reading must not drive the floor to zero."""
        self.assertGreaterEqual(_talking(0.05), ears.NEAR_MISS_LOUD)
        self.assertGreaterEqual(_talking(1.0), ears.NEAR_MISS_LOUD)

    def test_the_film_talking_to_itself_is_never_transcribed(self):
        """The other half of what Chris asked for: his level, not only the
        room's. Without this Parakeet runs on the soundtrack all evening."""
        for noise in (0.006, 0.01, 0.02):
            with self.subTest(noise=noise):
                self.assertGreater(_just_the_room(noise), 1.0)


class TheWakeBarItselfIsUntouchedTests(unittest.TestCase):
    """If this ever drops, the television starts waking him, and that is the
    worse bug of the two."""

    def test_waking_still_needs_the_full_threshold(self):
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("score >= wake_threshold()", body)

    def test_the_slide_only_gates_the_second_opinion(self):
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("score >= floor", body)
        self.assertIn("near_miss_floor", body)

    def test_the_transcript_is_still_the_gate(self):
        """Only the literal name wakes him, however low the floor goes."""
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("heard_the_name", body)


class TheRoomSaysWhatItIsDoingTests(unittest.TestCase):
    """A rule nobody can see is a rule nobody can debug, and this one moves."""

    def test_the_room_line_reports_the_floor_it_used(self):
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("asks at", body)

    def test_it_logs_a_number_chris_can_act_on(self):
        """The full floor answers "was THIS frame worth transcribing", and for
        a frame of soundtrack that is 1.1. Printing 1.1 told him nothing. The
        line answers the question he is asking: if I speak now, what is the
        bar?"""
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("near_miss_slide()", body)
        self.assertNotIn("near_miss_floor(self.loudest)", body)
        for noise in (0.003, 0.006, 0.014, 0.02):
            with self.subTest(noise=noise):
                self.assertLessEqual(_Room(noise).near_miss_slide(),
                                     ears.NEAR_MISS)

    def test_the_logged_number_is_what_a_speaking_frame_gets(self):
        for noise in (0.006, 0.014, 0.02):
            with self.subTest(noise=noise):
                self.assertAlmostEqual(_Room(noise).near_miss_slide(),
                                       _talking(noise), places=6)

    def test_an_empty_transcript_still_leaves_a_line(self):
        """A room too loud to transcribe and a room with nobody in it used to
        read identically."""
        import inspect
        self.assertIn("nothing transcribable",
                      inspect.getsource(ears.Session.on_chunk))


if __name__ == "__main__":
    unittest.main()
