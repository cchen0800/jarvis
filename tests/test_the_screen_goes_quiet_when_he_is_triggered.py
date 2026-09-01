"""Whatever is playing on the screen is muted the moment Jarvis is triggered.

Chris's rule, and the reason is the whole of "he cannot hear me". The wake
word already had to fight through the soundtrack to get here. The sentence
after it has to fight through the same thing with no second opinion behind it,
because the near-miss transcript rescue only guards the NAME.

Muted, not ducked. A film at a quarter volume is still a room full of speech:
measured on the Mini on 2026-09-01, a video left the noise floor at -34 dBFS
and the wake model's best score in eight minutes was 0.27 against a bar of
0.50.

Not the television's own volume either. `firetv.volume` sends a remote key,
which turns down the socket Jarvis may be speaking through, and it cannot be
read back to restore. The video element can, and only the video moves.
"""
import unittest
from unittest import mock

import ears
import server


class EveryTriggerQuietsTheScreenTests(unittest.TestCase):

    def setUp(self):
        self.duck = ears.Duck()
        self.sent = []

    def _post(self, path, payload, timeout):
        self.sent.append((path, payload))
        return {"ok": True}

    def test_ducking_mutes_the_video(self):
        with mock.patch.object(ears, "_post", self._post):
            self.duck.duck()
        self.assertIn(("/watch", {"action": "mute"}), self.sent)

    def test_it_happens_even_with_no_music_playing(self):
        """"No matter what". The Spotify half returns early when nothing is
        playing, and the screen must not return early with it."""
        with mock.patch.object(ears, "_post", self._post), \
             mock.patch("homectl.spotify.TOKENS") as tok:
            tok.exists.return_value = False
            self.duck.duck()
        self.assertTrue(self.sent, "the screen was left playing")

    def test_it_happens_again_on_the_next_conversation(self):
        with mock.patch.object(ears, "_post", self._post):
            self.duck.duck()
            self.duck.restore()
            self.duck.duck()
        self.assertEqual(sum(1 for p, b in self.sent
                             if b.get("action") == "mute"), 2)

    def test_it_does_not_mute_twice_in_one_conversation(self):
        with mock.patch.object(ears, "_post", self._post):
            self.duck.duck()
            self.duck.duck()
        self.assertEqual(sum(1 for p, b in self.sent
                             if b.get("action") == "mute"), 1)


class TheSoundComesBackTests(unittest.TestCase):

    def setUp(self):
        self.duck = ears.Duck()
        self.sent = []

    def _post(self, path, payload, timeout):
        self.sent.append((path, payload))
        return {"ok": True}

    def test_restore_gives_the_video_its_sound_back(self):
        with mock.patch.object(ears, "_post", self._post):
            self.duck.duck()
            self.duck.restore()
        self.assertIn(("/watch", {"action": "unmute"}), self.sent)

    def test_a_page_that_was_never_muted_is_left_alone(self):
        """Chris may have muted it himself. Unmuting then puts sound on a
        page he silenced on purpose."""
        with mock.patch.object(ears, "_post", self._post):
            self.duck.restore()
        self.assertEqual(self.sent, [])

    def test_nothing_playing_is_not_a_mute_to_undo(self):
        """"nothing is playing on this page" is the ordinary answer here."""
        def nope(path, payload, timeout):
            self.sent.append((path, payload))
            return {"ok": False, "why": "nothing is playing on this page"}
        with mock.patch.object(ears, "_post", nope):
            self.duck.duck()
            self.duck.restore()
        self.assertEqual([b["action"] for p, b in self.sent], ["mute"])

    def test_a_screen_that_cannot_be_reached_does_not_break_the_wake(self):
        """Going quiet is the failure that matters here. A trigger must not
        die because the stage is down."""
        def boom(path, payload, timeout):
            raise OSError("stage is not there")
        with mock.patch.object(ears, "_post", boom):
            self.duck.duck()          # must not raise
            self.duck.restore()


class TheRouteExistsTests(unittest.TestCase):

    def test_unmute_reaches_the_video(self):
        """It was in MEDIA_VERBS but not in the watch map, so /watch could
        mute and never unmute."""
        self.assertEqual(server._WATCH_TO_MEDIA.get("unmute"), "unmute")

    def test_mute_still_does(self):
        self.assertEqual(server._WATCH_TO_MEDIA.get("mute"), "mute")

    def test_both_are_verbs_the_panel_knows(self):
        for verb in ("mute", "unmute"):
            self.assertIn(verb, server.MEDIA_VERBS)


if __name__ == "__main__":
    unittest.main()
