"""He should be able to change the voice he speaks in, out loud.

Chris, 2026-09-02, after auditioning all 23 voices on a page:

  "can you make it so that he can change his voice himself, i can request
   any of the options?"

The voice was already only a setting, so nothing needed to move: `voice_id`
in settings.json picks which ElevenLabs voice the TV speaks with, and
settings.py re-reads the file whenever it changes, so a write lands on the
very next sentence with no restart.

What was missing is a door. Chris says "Alice", not
"XrExE9yKIg1WjnnlVkGX", and the library names carry a marketing blurb
("Eric - Smooth, Trustworthy"), so the name he says never equals the name
stored. The match is therefore fuzzy, in three widening passes, and it looks
inside the blurb too: "the smooth one" finds Eric.

Two doors, as ever. `live.Tools` is the bedroom and calls speech directly;
`live.HTTPTools` is a laptop driving the real room and goes through
`POST /speech/voice`. A tool that only exists in one of them works in
testing and is missing in the room, which is the bug this file guards.

An unknown name refuses and hands back the list. Picking the nearest
sound-alike would mean Chris asks for a voice he heard on the page and gets
a different one, with nothing on screen to tell him.
"""
from __future__ import annotations

import unittest
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import live as live_mod
from homectl import speech


# The shape /voices returns, trimmed to what the matcher reads.
LIBRARY = [
    {"name": "Sarah - Mature, Reassuring, Confident", "id": "sarah-id",
     "gender": "female", "accent": "american"},
    {"name": "Alice - Clear, Engaging Educator", "id": "alice-id",
     "gender": "female", "accent": "british"},
    {"name": "Eric - Smooth, Trustworthy", "id": "eric-id",
     "gender": "male", "accent": "american"},
    {"name": "Russ – Deep, Smooth and Articulate", "id": "russ-id",
     "gender": "male", "accent": "american"},
    {"name": "Jarvis", "id": "jarvis-id",
     "gender": "male", "accent": "british"},
]


class TheNameHeSaysFindsTheVoiceTests(unittest.TestCase):
    def test_the_blurb_after_the_dash_is_not_part_of_the_name(self):
        self.assertEqual(speech.short_name("Eric - Smooth, Trustworthy"), "Eric")
        # The library uses an en dash for exactly one voice.
        self.assertEqual(
            speech.short_name("Russ – Deep, Smooth and Articulate"), "Russ")
        # A voice with no blurb is already its own name.
        self.assertEqual(speech.short_name("Jarvis"), "Jarvis")

    def test_he_says_the_first_name_and_that_is_enough(self):
        for said in ("Alice", "alice", "ALICE", " Alice "):
            hit = speech.match_voice(said, LIBRARY)
            self.assertIsNotNone(hit, said)
            self.assertEqual(hit["id"], "alice-id", said)

    def test_the_blurb_is_searched_too_so_a_description_lands(self):
        # "the smooth one" is a thing Chris would say, and Eric is the voice
        # whose blurb says smooth. Russ says it too, but Eric comes first.
        self.assertEqual(speech.match_voice("smooth", LIBRARY)["id"], "eric-id")
        self.assertEqual(
            speech.match_voice("engaging educator", LIBRARY)["id"], "alice-id")

    def test_a_name_no_voice_has_matches_nothing(self):
        self.assertIsNone(speech.match_voice("Beyonce", LIBRARY))
        self.assertIsNone(speech.match_voice("", LIBRARY))
        self.assertIsNone(speech.match_voice("   ", LIBRARY))

    def test_an_exact_name_beats_a_voice_that_merely_contains_it(self):
        # "Sarah" must not lose to a longer name that happens to contain it.
        library = LIBRARY + [{"name": "Sarah Jane - Bubbly", "id": "other-id",
                              "gender": "female", "accent": "american"}]
        self.assertEqual(speech.match_voice("Sarah", library)["id"], "sarah-id")


class ChangingItWritesTheSettingTests(unittest.TestCase):
    def setUp(self):
        self.saved: dict = {}
        catalog = mock.patch.object(speech, "voice_catalog",
                                    lambda fresh=False: LIBRARY)
        catalog.start()
        self.addCleanup(catalog.stop)

    def _capture(self):
        from homectl import settings
        return mock.patch.object(settings, "update",
                                 lambda changes: self.saved.update(changes))

    def test_asking_for_alice_stores_alices_id(self):
        with self._capture():
            out = speech.set_voice("Alice")
        self.assertTrue(out["ok"])
        self.assertEqual(out["voice"], "Alice")
        self.assertEqual(self.saved["voice_id"], "alice-id")
        # The engine goes with it: a stored voice id means nothing while the
        # engine is still kokoro, and he would sound unchanged.
        self.assertEqual(self.saved["engine"], "elevenlabs")

    def test_a_voice_he_does_not_have_changes_nothing_and_says_so(self):
        with self._capture():
            out = speech.set_voice("Beyonce")
        self.assertFalse(out["ok"])
        self.assertEqual(self.saved, {})
        # The refusal carries the list, so he can offer real names instead of
        # asking Chris to guess again.
        self.assertIn("Alice", out["choices"])
        self.assertIn("Jarvis", out["choices"])

    def test_he_can_read_back_which_voice_this_is(self):
        from homectl import settings
        with mock.patch.object(settings, "get", lambda name: "eric-id"):
            self.assertEqual(speech.current_voice()["voice"], "Eric")


class BothDoorsCarryTheToolTests(unittest.TestCase):
    """The bedroom uses live.Tools; a laptop driving the real room uses
    HTTPTools. A tool in only one of them is the oldest bug in this repo."""

    def test_the_model_is_told_the_tool_exists(self):
        names = [t["name"] for block in live_mod.TOOLS
                 for t in block.get("function_declarations", [])]
        self.assertIn("set_voice", names)

    def test_the_bedroom_door_writes_the_setting(self):
        saved: dict = {}
        from homectl import settings
        with mock.patch.object(speech, "voice_catalog",
                               lambda fresh=False: LIBRARY), \
             mock.patch.object(settings, "update", lambda c: saved.update(c)):
            out = live_mod.Tools().run("set_voice", {"name": "Alice"})
        self.assertEqual(out["result"]["voice"], "Alice")
        self.assertEqual(saved["voice_id"], "alice-id")

    def test_the_bedroom_door_reads_back_when_no_name_is_given(self):
        from homectl import settings
        with mock.patch.object(speech, "voice_catalog",
                               lambda fresh=False: LIBRARY), \
             mock.patch.object(settings, "get", lambda name: "jarvis-id"):
            out = live_mod.Tools().run("set_voice", {})["result"]
        self.assertEqual(out["voice"], "Jarvis")
        self.assertIn("Alice", out["choices"])

    def test_the_laptop_door_posts_to_the_room(self):
        sent = {}

        class Fake(live_mod.HTTPTools):
            def _req(self, method, path, body=None):
                sent.update({"method": method, "path": path, "body": body})
                return {"ok": True, "voice": "Alice"}

        out = Fake("http://x", "t").run("set_voice", {"name": "Alice"})
        self.assertEqual(out["result"]["voice"], "Alice")
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(sent["path"], "/speech/voice")
        self.assertEqual(sent["body"], {"name": "Alice"})

    def test_the_room_serves_the_route_the_laptop_posts_to(self):
        import server
        self.assertIn("/speech/voice", server.ROUTES["POST"])


if __name__ == "__main__":
    unittest.main()
