"""Spotify on the phone remote is his library, and a tap plays on the TV.

Chris, 2026-12-03: "make the spotify app on the remote actually like the
mobile spotify app so i can choose songs from my phone and it is organized
just like how it is on my phone by song artist album etc".
"""
import unittest
from unittest import mock

from tests import support  # noqa: F401
import server
from homectl import spotify, spotlib

WHO = [{"name": "Mac DeMarco", "uri": "spotify:artist:mac"}, {"name": "Khruangbin", "uri": "spotify:artist:khr"}]


def song(i, who, album="Salad Days"):
    return {"uri": f"spotify:track:t{i}", "name": f"Song {i}", "artist": who["name"], "artists": [who],
            "album": album, "album_uri": "spotify:album:a1", "art": "", "ms": 1000, "added": "",
            "explicit": False, "playable": True}


DATA = {"at": 1.0, "playlists": [], "following": None,
        "albums": [{"uri": "spotify:album:a1", "name": "Salad Days", "artist": "Mac DeMarco",
                    "artists": [WHO[0]], "art": "pic", "year": "2014", "tracks": 11, "kind": "album", "added": ""}],
        "liked": [song(1, WHO[1], "Mordechai"), song(2, WHO[0]), song(3, WHO[0])]}
TV = [{"name": "iPhone", "id": "phone", "active": True},
      {"name": "Web Player (Safari)", "id": "bedroom-tv", "active": False},
      {"name": "Web Player (Chrome)", "id": "living-tv", "active": False}]


class Library(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(spotlib.devmode, "faking", return_value=False),
                  mock.patch.object(spotlib, "_data", return_value=DATA),
                  mock.patch.object(spotify, "claim"),
                  mock.patch.object(spotify, "devices", return_value=TV),
                  mock.patch.object(spotlib.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def test_an_artist_is_anyone_with_a_liked_song_or_a_saved_album(self):
        out = spotlib.library()
        self.assertEqual([(a["name"], a["songs"], a["albums"]) for a in out["artists"]],
                         [("Mac DeMarco", 2, 1), ("Khruangbin", 1, 0)])
        self.assertEqual(out["liked"], 3)
        self.assertFalse(out["follows"])

    def test_liked_songs_sort_the_way_the_phone_asks(self):
        self.assertEqual([t["name"] for t in spotlib.tracks("liked", sort="artist")["tracks"]],
                         ["Song 1", "Song 2", "Song 3"])
        self.assertEqual([t["album"] for t in spotlib.tracks("liked", sort="album")["tracks"]],
                         ["Mordechai", "Salad Days", "Salad Days"])

    def test_a_song_in_an_album_plays_on_this_rooms_tv_and_the_album_goes_on(self):
        with mock.patch.object(spotify, "_call") as call:
            out = spotlib.play("living", "spotify:album:a1", "spotify:track:t2")
        call.assert_called_once_with("PUT", "/me/player/play", body={
            "context_uri": "spotify:album:a1", "offset": {"uri": "spotify:track:t2"}},
            query={"device_id": "living-tv"})
        self.assertEqual(out["device"], "Web Player (Chrome)")

    def test_a_liked_song_plays_with_the_songs_after_it(self):
        with mock.patch.object(spotify, "_call") as call:
            spotlib.play("bedroom", "liked", "spotify:track:t2")
        call.assert_called_once_with("PUT", "/me/player/play", body={
            "uris": ["spotify:track:t2", "spotify:track:t3"]}, query={"device_id": "bedroom-tv"})

    def test_shuffle_is_set_before_a_playlist_starts(self):
        with mock.patch.object(spotify, "_call") as call:
            spotlib.play("bedroom", "spotify:playlist:p1", shuffle=True)
        self.assertEqual([c.args[1] for c in call.call_args_list], ["/me/player/shuffle", "/me/player/play"])
        self.assertEqual(call.call_args_list[0].kwargs["query"], {"state": "true", "device_id": "bedroom-tv"})

    def test_it_never_plays_on_his_phone_when_the_tv_has_no_spotify_page(self):
        with mock.patch.object(spotify, "devices", return_value=TV[:1]), \
             mock.patch.object(spotify, "_call") as call:
            with self.assertRaisesRegex(RuntimeError, "not ready"):
                spotlib.play("bedroom", "liked", wait=0)
        call.assert_not_called()

    def test_only_a_spotify_address_is_taken(self):
        for bad in ("https://evil.example/x", "spotify:playlist:../me", "spotify:show:abc"):
            with self.assertRaises(ValueError):
                spotlib.tracks(bad)
        with self.assertRaises(ValueError):
            spotlib.play("bedroom", "", "spotify:album:a1")
        with self.assertRaises(ValueError):
            spotlib.play("garage", "liked")


class Door(unittest.TestCase):
    def test_no_guest_reaches_his_library(self):
        for role in server.GUEST_ROLES:
            for path in ("/spotify/library", "/spotify/tracks", "/spotify/search", "/spotify/play"):
                self.assertNotIn(path, server.allowed_paths(role))
        self.assertFalse(server.island_guest_path("/spotify/library"))

    def test_the_routes_are_there(self):
        for path in ("/spotify/library", "/spotify/tracks", "/spotify/search"):
            self.assertIn(path, server.ROUTES["GET"])
        self.assertIn("/spotify/play", server.ROUTES["POST"])


if __name__ == "__main__":
    unittest.main()
