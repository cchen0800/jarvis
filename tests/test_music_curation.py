"""A mood change uses the saved library and cannot confirm an unchanged track."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import server
from homectl import live, musiccurator as curator, spotify, voice_intents

HOME = {"name": "bassanova", "uri": "spotify:playlist:home", "kind": "playlist"}
OLD = {"playing": True, "track": "Old", "artist": "Metal band", "uri": "spotify:track:old", "progress_ms": 60000}
NEW = {"playing": True, "track": "Curiosa", "artist": "Alaï", "uri": "spotify:track:new", "context_uri": HOME["uri"]}


class Curation(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(curator, "preferences", return_value={
                      "home_selection": {**HOME, "aliases": ["basinova", "bossa nova"]}}),
                  mock.patch.object(curator, "catalog", return_value=[HOME]),
                  mock.patch.object(spotify.devmode, "faking", return_value=False),
                  mock.patch.object(spotify, "claim"),
                  mock.patch.object(spotify, "_claim_speaker"),
                  mock.patch.object(spotify, "_device_id", return_value="speaker"),
                  mock.patch.object(spotify.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def test_default_replaces_the_album_and_verifies_new_context(self):
        with mock.patch.object(curator, "sample", return_value=[
                {"uri": OLD["uri"], "artist": OLD["artist"], "position": 0},
                {"uri": NEW["uri"], "artist": NEW["artist"], "position": 4}]), \
             mock.patch.object(spotify, "current", side_effect=[OLD, OLD, NEW]), \
             mock.patch.object(spotify, "_call") as call:
            out = curator.curate()
        self.assertTrue(out["verified"])
        call.assert_called_once_with("PUT", "/me/player/play", body={
            "context_uri": HOME["uri"], "offset": {"position": 4}}, query={"device_id": "speaker"})

    def test_ambiguous_mood_asks_and_does_not_play(self):
        with mock.patch.object(spotify, "_call") as call:
            out = curator.curate("workout")
        self.assertTrue(out["needs_choice"])
        call.assert_not_called()
        spotify.claim.assert_not_called()

    def test_explicit_different_mood_overrides_peaceful_default(self):
        workout = {"name": "Workout", "uri": "spotify:playlist:gym", "kind": "playlist"}
        with mock.patch.object(curator, "catalog", return_value=[HOME, workout]), \
             mock.patch.object(curator, "sample", return_value=[{"uri": NEW["uri"], "artist": "Other", "position": 2}]), \
             mock.patch.object(spotify, "current", side_effect=[OLD, {**NEW, "context_uri": workout["uri"]}]), \
             mock.patch.object(spotify, "_call"):
            out = curator.curate("Workout")
        self.assertTrue(out["verified"])
        self.assertEqual(out["selection"], "Workout")

    def test_missing_saved_preference_does_not_search_for_an_unrelated_album(self):
        with mock.patch.object(curator, "catalog", return_value=[]), \
             mock.patch.object(spotify, "_call") as call:
            self.assertTrue(curator.curate()["needs_choice"])
        call.assert_not_called()

    def test_same_track_is_not_a_successful_skip(self):
        with mock.patch.object(spotify, "current", return_value=OLD), \
             mock.patch.object(spotify, "_call") as call:
            out = spotify.skip()
        self.assertFalse(out["ok"])
        self.assertFalse(out["verified"])
        call.assert_called_once_with("POST", "/me/player/next")

    def test_readback_waits_for_a_delayed_track_change(self):
        with mock.patch.object(spotify, "current", side_effect=[OLD, OLD, NEW]), \
             mock.patch.object(spotify, "_call"):
            self.assertTrue(spotify.skip()["verified"])

    def test_previous_can_restart_the_current_track(self):
        with mock.patch.object(spotify, "current", side_effect=[OLD, {**OLD, "progress_ms": 200}]), \
             mock.patch.object(spotify, "_call"):
            self.assertTrue(spotify.skip(back=True)["verified"])

    def test_a_new_song_in_the_wrong_context_is_not_a_verified_curation(self):
        with mock.patch.object(spotify, "current", return_value={**NEW, "context_uri": "spotify:album:old"}):
            self.assertFalse(spotify.verify_change(OLD, context_uri=HOME["uri"])["ok"])

    def test_live_next_override_uses_the_actual_request(self):
        tools = live.Tools()
        tools.heard = "Change the music"
        with mock.patch.object(spotify, "music_device", return_value="speaker"), \
             mock.patch.object(curator, "curate", return_value={"ok": True}) as curate, \
             mock.patch.object(spotify, "skip") as skip:
            tools._music({"action": "next"})
        curate.assert_called_once_with("", device="speaker")
        skip.assert_not_called()

    def test_api_override_and_fast_lane_use_the_same_preference(self):
        with mock.patch.object(spotify, "music_device", return_value="speaker"), \
             mock.patch.object(curator, "curate", return_value={"ok": True, "say": "Playing Curiosa."}) as curate:
            server._music_action({"action": "next", "heard": "change the music"})
            self.assertEqual(server._fast_intent("change the music", speak=False), "Playing Curiosa.")
        self.assertEqual(curate.call_count, 2)

    def test_skip_failure_is_not_spoken_as_success(self):
        with mock.patch.object(spotify, "music_device", return_value="speaker"), \
             mock.patch.object(spotify, "skip", return_value={"ok":False,"error":"Still the same track."}):
            self.assertEqual(server._fast_intent("next song", speak=False), "Still the same track.")

    def test_remote_voice_preserves_the_request_for_the_override(self):
        tools = live.HTTPTools("http://unused", "test")
        tools.heard = "change the music"
        with mock.patch.object(tools, "_req") as req:
            tools._music({"action": "next"})
        self.assertEqual(req.call_args.args[2]["heard"], "change the music")

    def test_library_question_never_claims_a_speaker(self):
        with mock.patch.object(curator, "library", return_value={"ok": True}), \
             mock.patch.object(spotify, "music_device") as device:
            live.Tools()._music({"action": "library"})
            server._music_action({"action": "library"})
        device.assert_not_called()


class Library(unittest.TestCase):
    def test_every_library_entry_is_accessible_by_pagination(self):
        items = [{"name":f"Album {i}", "uri":f"spotify:album:{i}"} for i in range(125)]
        with mock.patch.object(curator, "catalog", return_value=items):
            first = curator.library()
            second = curator.library(offset=first["next_offset"])
            last = curator.library(offset=second["next_offset"])
        self.assertEqual(first["matches"] + second["matches"] + last["matches"], items)
        self.assertIsNone(last["next_offset"])

    def test_library_paginates_saved_albums_and_caches_without_playback(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(curator, "CACHE", Path(tmp) / "library.json"), \
             mock.patch.object(spotify.devmode, "faking", return_value=False), \
             mock.patch.object(spotify, "my_playlists", return_value=[HOME]), \
             mock.patch.object(spotify, "_call", side_effect=[
                 {"next":"page2", "items":[{"album":{"name":"One","uri":"spotify:album:one"}}]},
                 {"next":None, "items":[{"album":{"name":"Two","uri":"spotify:album:two"}}]}]) as call:
            self.assertEqual(len(curator.catalog()), 3)
            self.assertEqual(len(curator.catalog()), 3)
            self.assertEqual(call.call_count, 2)
            self.assertEqual(call.call_args.kwargs["query"]["offset"], 1)

    def test_new_playlist_count_and_legacy_response_both_work(self):
        with mock.patch.object(spotify.devmode, "faking", return_value=False), \
             mock.patch.object(spotify, "_call", return_value={"items":[
                 {"name":"new","uri":"a","items":{"total":16}},
                 {"name":"old","uri":"b","tracks":{"total":8}}]}):
            self.assertEqual([p["tracks"] for p in spotify.my_playlists()], [16,8])

    def test_sample_preserves_positions_around_unplayable_items(self):
        with mock.patch.object(spotify, "_call", return_value={"items":[
                 {"item":None}, {"item":{"uri":"spotify:track:new", "name":"New", "artists":[]}}]}):
            self.assertEqual(curator.sample(HOME)[0]["position"], 1)

    def test_change_and_skip_are_distinct_and_negation_is_respected(self):
        for phrase in ("change the music", "Hey Jarvis, put on something calmer", "I don't like this music",
                       "Why are you playing like heavy metal? I don't like that songs."):
            self.assertTrue(voice_intents.is_music_change_request(phrase), phrase)
        for phrase in ("next song", "don't change the music", "change the music to rock", "play heavy metal",
                       "change the music and turn off the lights"):
            self.assertFalse(voice_intents.is_music_change_request(phrase), phrase)


if __name__ == "__main__":
    unittest.main()
