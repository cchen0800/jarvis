"""Asking for quiet during a conversation has to outlast the conversation.

A session pauses Spotify on the way in, because music through the microphone
reads as endless speech and the model's turn never ends. It plays it again on
the way out. That pair is machinery, and for a while it overruled the man.

Measured in the room on 2026-08-31, polling Spotify once a second while the
exam said "hey jarvis, pause the music":

    t+6s   playing
    t+7s   paused          <- he did what he was asked, and said "Paused."
    t+13s  paused
    t+14s  playing         <- the session ended and put it back on

Seven seconds of quiet. He was telling the truth for exactly as long as the
sentence took to say, which is the worst kind of true.
"""
import time
import unittest
from unittest import mock

import ears
from homectl import spotify


class TheDuckDoesNotOverruleHimTests(unittest.TestCase):

    def test_a_pause_asked_for_mid_session_survives_the_hang_up(self):
        played = []
        with mock.patch.object(ears, "_MUSIC_DUCKED_AT", time.time() - 10), \
             mock.patch.object(spotify, "asked_at", return_value=time.time()), \
             mock.patch.object(spotify, "play",
                               side_effect=lambda **kw: played.append(kw)):
            ears._resume_music()
        self.assertEqual(played, [], "the session put the music back on")

    def test_music_nobody_touched_comes_back(self):
        """The duck must still work. This is the ordinary case: Chris asks
        the time over a song and expects the song to carry on."""
        played = []
        with mock.patch.object(ears, "_MUSIC_DUCKED_AT", time.time()), \
             mock.patch.object(spotify, "asked_at", return_value=time.time() - 60), \
             mock.patch.object(spotify, "play",
                               side_effect=lambda **kw: played.append(kw)):
            ears._resume_music()
        self.assertEqual(len(played), 1, "the music never came back")

    def test_asking_for_a_different_song_also_stops_the_resume(self):
        """"Play something else" is a request too, and resuming the old track
        over the new one is the same bug wearing a different hat."""
        played = []
        with mock.patch.object(ears, "_MUSIC_DUCKED_AT", time.time() - 5), \
             mock.patch.object(spotify, "asked_at", return_value=time.time() - 1), \
             mock.patch.object(spotify, "play",
                               side_effect=lambda **kw: played.append(kw)):
            ears._resume_music()
        self.assertEqual(played, [])


class EveryPathStampsTests(unittest.TestCase):
    """The stamp lives on the library call, not at a boundary above it.

    The first version put it in `server._music_action`, and it passed its own
    tests while the bedroom carried on exactly as before: `live.Tools._music`
    calls this module directly and never touches the server. Two
    implementations of the same tool had cost a day on the lights that same
    morning. So the test is that BOTH doors stamp, and that the ducking is the
    only thing that opts out.
    """

    def _stamped(self, run) -> bool:
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call"), \
             mock.patch.object(spotify, "current",
                               return_value={"playing": True, "track": "x"}), \
             mock.patch.object(spotify, "_pick", return_value={"uris": ["a", "b"]}), \
             mock.patch.object(spotify, "_device_id", return_value="dev"), \
             mock.patch.object(spotify, "claim") as claim:
            dev.faking.return_value = False
            run()
        return claim.called

    def test_the_room_api_stamps(self):
        import server
        self.assertTrue(self._stamped(
            lambda: server._music_action({"action": "pause"})))

    def test_the_live_session_stamps_too(self):
        """The door the bedroom actually uses."""
        from homectl import live
        self.assertTrue(self._stamped(
            lambda: live.Tools()._music({"action": "pause"})))

    def test_a_skip_from_the_live_session_stamps(self):
        from homectl import live
        self.assertTrue(self._stamped(
            lambda: live.Tools()._music({"action": "next"})))

    def test_the_duck_is_the_only_thing_that_opts_out(self):
        """If the duck stamped, the music would never come back at all:
        the same bug inverted, and just as annoying."""
        self.assertFalse(self._stamped(lambda: spotify.pause(claim_it=False)))
        self.assertFalse(self._stamped(
            lambda: spotify.play(device="d", claim_it=False)))

    def test_reading_something_is_not_asking_for_it(self):
        """`current` is a question, not a command."""
        self.assertFalse(self._stamped(lambda: spotify.current()))


if __name__ == "__main__":
    unittest.main()
