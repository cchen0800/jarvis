"""Chris said the name over music and there is no line for it at all.

Observed on the Mini 2026-09-01 at 08:46, between two near misses that
transcribed the music itself:

    08:46:52 near miss (0.04) at -23 dBFS over a -34 dBFS room: "okay, i don't know."
    08:47:07 near miss (0.05) at -24 dBFS over a -34 dBFS room: "i really don't know."

Chunks arrive every 80 ms and the near-miss cooldown is 1.2 s, so only one
chunk in fifteen is ever transcribed. In a quiet room near misses are rare and
the one that gets through is Chris. With music on, the music fires a near miss
continuously, spends the check, and his "Jarvis" lands in the fourteen that
are skipped.

The pace is for the room. A chunk that scores higher than the one which spent
the last check preempts it, because a better score is better evidence.
"""
import unittest

import ears


class TheGateTests(unittest.TestCase):
    """The decision, as `on_chunk` makes it, on a clock we control."""

    def _may_check(self, now, last_check, last_score, score):
        since = now - last_check
        due = since > ears.NEAR_MISS_COOLDOWN_S
        better = score > last_score + ears.NEAR_MISS_BETTER_BY
        return since > ears.NEAR_MISS_MIN_GAP_S and (due or better)

    def test_the_music_no_longer_spends_his_turn(self):
        """The exact sequence from the log: music at 0.04 takes the check,
        then Chris scores 0.13 half a second later."""
        self.assertTrue(self._may_check(100.0, 0.0, 0.0, 0.04))
        self.assertTrue(self._may_check(100.5, 100.0, 0.04, 0.13))

    def test_more_of_the_same_music_does_not(self):
        """Only BETTER preempts. A steady soundtrack is checked at the
        ordinary pace and no faster."""
        for again in (0.03, 0.04, 0.05):
            with self.subTest(score=again):
                self.assertFalse(self._may_check(100.5, 100.0, 0.04, again))

    def test_the_ordinary_pace_still_comes_round(self):
        """A lapsed cooldown resets the bar without anything scoring higher,
        so a quiet room behaves exactly as it did."""
        self.assertTrue(self._may_check(
            100.0 + ears.NEAR_MISS_COOLDOWN_S + 0.1, 100.0, 0.9, 0.04))

    def test_nothing_transcribes_faster_than_the_minimum_gap(self):
        """A rising score must not transcribe every frame of a crescendo."""
        self.assertFalse(self._may_check(100.1, 100.0, 0.04, 0.99))
        self.assertLess(ears.NEAR_MISS_MIN_GAP_S, ears.NEAR_MISS_COOLDOWN_S)

    def test_a_rising_score_is_checked_at_most_a_few_times_a_second(self):
        """Walk a score upward one chunk at a time and count the checks."""
        chunk = ears.CHUNK / ears.RATE
        now, last, last_score, checks = 0.0, -99.0, 0.0, 0
        for i in range(25):                     # two seconds of 80 ms chunks
            score = 0.02 + i * 0.02
            if self._may_check(now, last, last_score, score):
                checks += 1
                last, last_score = now, score
            now += chunk
        self.assertLessEqual(checks, 8, "Parakeet is being run too often")
        self.assertGreaterEqual(checks, 3, "a rising score is being missed")


class TheBookkeepingTests(unittest.TestCase):

    def test_the_session_remembers_what_spent_the_check(self):
        import inspect
        src = inspect.getsource(ears.Session.__init__)
        self.assertIn("last_check_score", src)

    def test_it_is_recorded_on_every_check_not_only_a_preempting_one(self):
        """Otherwise the bar never rises and every chunk preempts."""
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        i = body.index("self.last_check = now")
        self.assertIn("self.last_check_score = score", body[i:i + 400])

    def test_both_conditions_reach_the_gate(self):
        import inspect
        body = inspect.getsource(ears.Session.on_chunk)
        self.assertIn("due or better", body)
        self.assertIn("NEAR_MISS_MIN_GAP_S", body)


if __name__ == "__main__":
    unittest.main()
