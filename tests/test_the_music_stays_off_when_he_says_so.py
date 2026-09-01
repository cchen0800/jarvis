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


class OnlyAPersonStampsTests(unittest.TestCase):

    def test_the_room_api_stamps_a_real_request(self):
        import server
        with mock.patch.object(server.spotify, "claim") as claim, \
             mock.patch.object(server.spotify, "pause",
                               return_value={"ok": True}):
            server._music_action({"action": "pause"})
        claim.assert_called_once_with("pause")

    def test_the_library_call_does_not_stamp(self):
        """`spotify.pause()` is what the duck itself calls.

        If it stamped, the session's own pause would look like Chris asking
        for quiet and the music would never come back at all: the same bug,
        inverted, and just as annoying.
        """
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call"), \
             mock.patch.object(spotify, "config") as cfg:
            dev.faking.return_value = False
            spotify.pause()
            cfg.update_state.assert_not_called()

    def test_reading_something_is_not_asking_for_it(self):
        """`current` and `devices` are questions, not commands."""
        import server
        for quiet in ("current", "devices"):
            with self.subTest(action=quiet):
                with mock.patch.object(server.spotify, "claim") as claim, \
                     mock.patch.object(server.spotify, "current",
                                       return_value={}), \
                     mock.patch.object(server.spotify, "devices",
                                       return_value=[]):
                    try:
                        server._music_action({"action": quiet})
                    except Exception:
                        pass
                claim.assert_not_called()


if __name__ == "__main__":
    unittest.main()
