"""One song is not an evening of music, and a one-song queue breaks the room.

Asked to play chill jazz on 2026-08-31, Burse searched with limit 1, matched a
track called "Chill Jazz", and played it as `{"uris": [one_track]}`. That is a
queue exactly one song long, and everything after it failed quietly:

    next   returned ok and stopped the music, because nothing followed it
    pause  answered 403 "Player command failed: Restriction violated",
           because a stopped player cannot be paused

Burse read those results and said "Skipped." with the same song still on the
screen, and "Spotify's being weird, but I paused it anyway" to a room that was
already silent. Both sentences are lies told in good faith by a model handed a
success code for a failure.

Chris's own history says which half matters most: of 58 music requests, two
named an artist and none named a song. "Some rap." "Soft chill music." "Play
some jazz." A mood is a request for an evening of it.
"""
import unittest
from unittest import mock

from homectl import spotify


FOUND = {
    "tracks": {"items": [{"uri": "spotify:track:T1", "name": "Chill Jazz",
                          "album": {"uri": "spotify:album:A1"}}]},
    "albums": {"items": [{"uri": "spotify:album:A9"}]},
    "playlists": {"items": [{"uri": "spotify:playlist:P1"}]},
    "artists": {"items": [{"uri": "spotify:artist:R1"}]},
}


class SomewhereToGoTests(unittest.TestCase):

    def test_a_mood_gets_a_playlist(self):
        """His actual words, all of them moods."""
        for said in ("some jazz", "soft chill music", "play some rap",
                     "chill jazz", "something upbeat", "jazz"):
            with self.subTest(said=said):
                self.assertEqual(spotify._pick(FOUND, said),
                                 {"context_uri": "spotify:playlist:P1"})

    def test_a_title_plays_that_song_inside_its_album(self):
        """The song he asked for, with the rest of the record behind it.

        Not `uris`: that is the dead end. The album is the context and the
        track is the offset, so the exact song starts and `next` still works.
        """
        got = spotify._pick(FOUND, "Bohemian Rhapsody by Queen")
        self.assertEqual(got, {"context_uri": "spotify:album:A1",
                               "offset": {"uri": "spotify:track:T1"}})

    def test_a_track_with_no_album_queues_the_rest_of_the_search(self):
        found = {"tracks": {"items": [{"uri": "spotify:track:T1"},
                                      {"uri": "spotify:track:T2"}]}}
        self.assertEqual(spotify._pick(found, "Bohemian Rhapsody by Queen"),
                         {"uris": ["spotify:track:T1", "spotify:track:T2"]})

    def test_nothing_found_is_nothing(self):
        self.assertEqual(spotify._pick({}, "asdfgh"), {})

    def test_no_search_result_is_ever_a_lone_track(self):
        """The whole point, stated once so it cannot regress.

        Whatever the query and whatever comes back, the player is never handed
        a single uri with nothing after it.
        """
        for said in ("some jazz", "Bohemian Rhapsody", "Gunna", "x"):
            with self.subTest(said=said):
                body = spotify._pick(FOUND, said)
                self.assertNotEqual(body.get("uris"), ["spotify:track:T1"])
                self.assertTrue(body.get("context_uri") or
                                len(body.get("uris") or []) > 1)


class AlreadyQuietIsQuietTests(unittest.TestCase):

    def test_pausing_a_stopped_player_is_success(self):
        """Spotify calls it a restriction. Chris calls it done."""
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call") as call, \
             mock.patch.object(spotify, "current", return_value={"playing": False}):
            dev.faking.return_value = False
            call.side_effect = RuntimeError(
                'Spotify API 403: {"error": {"message": "Player command '
                'failed: Restriction violated"}}')
            got = spotify.pause()
        self.assertTrue(got["ok"])
        self.assertTrue(got["paused"])
        # Nothing extra. Burse narrates whatever a tool hands him: an
        # "already" field came back out of his mouth as "Paus-oh. Wait. It
        # was already paused", to a man who had heard music a second before.
        self.assertEqual(set(got), {"ok", "paused"})

    def test_a_403_while_music_plays_is_still_a_failure(self):
        """The escape hatch must not swallow a real refusal."""
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call") as call, \
             mock.patch.object(spotify, "current", return_value={"playing": True}):
            dev.faking.return_value = False
            call.side_effect = RuntimeError("Spotify API 403: nope")
            with self.assertRaises(RuntimeError):
                spotify.pause()


class ASkipThatStopsTheMusicSaysSoTests(unittest.TestCase):

    def test_a_skip_into_silence_is_not_ok(self):
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call"), \
             mock.patch.object(spotify, "claim"), \
             mock.patch.object(spotify, "time") as clock, \
             mock.patch.object(spotify, "current", return_value={"playing": False}):
            dev.faking.return_value = False
            clock.sleep.return_value = None
            got = spotify.skip()
        self.assertFalse(got["ok"])
        self.assertIn("stopped", got["error"])

    def test_a_skip_that_lands_names_the_new_song(self):
        """So Burse can name the new song instead of only saying Skipped."""
        with mock.patch.object(spotify, "devmode") as dev, \
             mock.patch.object(spotify, "_call"), \
             mock.patch.object(spotify, "claim"), \
             mock.patch.object(spotify, "time") as clock, \
             mock.patch.object(spotify, "current",
                               side_effect=[{"playing": True, "track": "Old song"},
                                            {"playing": True, "track": "Pusherman",
                                             "artist": "Curtis Mayfield"}]):
            dev.faking.return_value = False
            clock.sleep.return_value = None
            got = spotify.skip()
        self.assertTrue(got["ok"])
        self.assertEqual(got["track"], "Pusherman")


if __name__ == "__main__":
    unittest.main()
