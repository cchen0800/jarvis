"""Saying his name while he is talking has to stop him.

Two things were wrong.

**It only worked inside a live session.** `on_chunk` had one branch that kept
scanning the wake word while Jarvis spoke, and it was reached only when
`self.live` was set. Everywhere else the branch above it returned without
scoring anything at all, so an announcement, the morning brief or a fallback
answer talked over Chris to the end however loudly he said the name.

**And it used the cold-wake bar.** The two mistakes are not the same size. A
missed barge-in is Chris raising his voice at a machine that will not shut up,
which is the complaint. A false one is Jarvis going quiet for a moment, which
is what he wanted anyway. His own voice is also in the microphone while he
speaks, so a barge-in is scored against exactly the burial a television
causes.
"""
import inspect
import unittest

import ears


class TheBarFitsTheMistakeTests(unittest.TestCase):

    def test_cutting_him_off_is_easier_than_waking_him_cold(self):
        self.assertLess(ears.BARGE_THRESHOLD, 0.5)

    def test_it_is_not_so_low_that_the_room_cuts_him_off(self):
        """Below the loud-room near-miss floor this would fire on anything."""
        self.assertGreater(ears.BARGE_THRESHOLD, ears.NEAR_MISS_LOUD)

    def test_a_stricter_setting_still_wins(self):
        """If Chris turns wake sensitivity all the way up, the barge-in bar
        must not quietly be looser than the wake bar he asked for."""
        body = inspect.getsource(ears.Session.on_chunk)
        # Both barge-in sites, and neither uses the constant bare. Matched on
        # the tokens rather than the literal line, because the second one
        # wraps.
        self.assertEqual(body.count("BARGE_THRESHOLD"), 2)
        for chunk in body.split("BARGE_THRESHOLD")[:-1]:
            self.assertTrue(chunk.rstrip().endswith("min(")
                            or chunk.rstrip().endswith("min("),
                            "barge-in used the bar without min()")
        self.assertEqual(body.count("BARGE_THRESHOLD, wake_threshold()"), 2)


class BothPathsStopHimTests(unittest.TestCase):

    def setUp(self):
        self.body = inspect.getsource(ears.Session.on_chunk)

    def test_the_live_path_stops_him(self):
        self.assertIn("self.live.interrupt()", self.body)

    def test_the_path_with_no_session_stops_him_too(self):
        """The whole bug. This branch used to return deaf."""
        i = self.body.index("AirPlay lags")
        window = self.body[i:i + 900]
        self.assertIn("hey_jarvis", window)
        self.assertIn("stop_talking", window)

    def test_it_holds_the_floor_for_what_he_says_next(self):
        """His name alone is a turn opener. Making him say it twice is the
        same complaint one step later."""
        i = self.body.index("AirPlay lags")
        self.assertIn("self.prompt_until", self.body[i:i + 900])


class StoppingActuallyStopsTests(unittest.TestCase):
    """Two of the three alone leave him talking."""

    def setUp(self):
        self.body = inspect.getsource(ears.Session.stop_talking)

    def test_it_cuts_the_speaker(self):
        self.assertIn("stop_playback", self.body)

    def test_it_reopens_the_ear_on_the_very_next_frame(self):
        """Without this the branch keeps ignoring Chris for the rest of the
        old answer's runtime, so he is cut off and then unheard. The frame
        after the interruption is the one he is speaking into."""
        self.assertIn("_flag_cache", self.body)

    def test_it_reopens_it_without_waiting_for_a_thread(self):
        """An executor that has not been scheduled yet is still swallowing
        him, so the cache is expired here and now."""
        i = self.body.index("_flag_cache")
        self.assertNotIn("run_in_executor", self.body[:i])

    def test_it_does_not_write_the_file_the_whole_house_reads(self):
        """speech owns that file and stop_playback stamps it correctly a
        moment later. ears writing it too made a test of the wake gate leave
        a stamp that failed six hang-up tests in another module."""
        self.assertNotIn("_mark_speaking", self.body)
        self.assertNotIn("SPEAK_FLAG.write", self.body)

    def test_the_music_comes_back_up(self):
        """It was ducked for an answer that is now over."""
        self.assertIn("DUCK.restore", self.body)

    def test_it_says_why_in_the_log(self):
        self.assertIn("stopped talking", self.body)


if __name__ == "__main__":
    unittest.main()
