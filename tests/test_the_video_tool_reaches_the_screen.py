"""Both doors to `watch` reach the same room.

`live.Tools._watch` called `homectl.sites` directly, which drives the Chrome
kiosk. The kiosk was retired when BurseStage took the television, so on the
one machine in the house with a TV every video request went to a dead surface.
`server._watch_action` had already learned to pick the kiosk or the stage
panel; the bedroom never reached it, because the live session carries its own
copy of the tool.

Observed 2026-08-31, both from the Mini, with the panel working perfectly when
driven straight at the API:

    "put on some youtube"       -> "What do you want to watch?"
    "put on some skateboarding" -> "I can't put it on the TV, so watched it on
                                    the panel instead."

Nothing reached the screen either time. This was the fifth capability that
night written twice with the bedroom running the copy nobody fixed: the lights
(`_room_state` beside `/room`), the music stamp, the topicless search, and the
panel size ceiling were the others.
"""
import unittest
from unittest import mock

from homectl import live


class OneImplementationTests(unittest.TestCase):

    def _posted(self, args):
        sent = {}

        def post(path, body, timeout=None):
            sent.update(path=path, body=body, timeout=timeout)
            return {"ok": True}

        tools = live.Tools()
        tools._server_post = post
        tools._watch(args)
        return sent

    def test_a_video_request_goes_to_the_rooms_route(self):
        sent = self._posted({"action": "youtube", "value": "skateboarding"})
        self.assertEqual(sent["path"], "/watch")
        self.assertEqual(sent["body"]["value"], "skateboarding")

    def test_a_topicless_request_is_passed_on_rather_than_refused(self):
        """It used to answer {"error": "say what to play"} right here, which
        is why the room never saw the fix that opens the site."""
        sent = self._posted({"action": "youtube"})
        self.assertEqual(sent["body"]["action"], "youtube")
        self.assertEqual(sent["body"]["value"], "")

    def test_the_controls_go_the_same_way(self):
        for action in ("play", "pause", "forward", "back", "mute",
                       "fullscreen", "stage", "status"):
            with self.subTest(action=action):
                sent = self._posted({"action": action})
                self.assertEqual(sent["path"], "/watch")
                self.assertEqual(sent["body"]["action"], action)

    def test_it_waits_long_enough_for_a_search_to_land(self):
        """_watch_on_panel holds for the results page before picking one."""
        self.assertGreaterEqual(
            self._posted({"action": "youtube", "value": "x"})["timeout"], 30)

    def test_it_no_longer_drives_the_retired_kiosk(self):
        """The whole point. `sites` is the Chrome path and it is not here."""
        import inspect
        body = inspect.getsource(live.Tools._watch)
        self.assertNotIn("sites.", body)

    def test_the_two_doors_send_the_same_thing(self):
        """HTTPTools is the third copy of this dispatcher."""
        local, remote = {}, {}
        t = live.Tools()
        t._server_post = lambda p, b, timeout=None: local.update(b) or {}
        t._watch({"action": "youtube", "value": "lofi"})
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: remote.update(b or {}) or {}
        h._watch({"action": "youtube", "value": "lofi"})
        self.assertEqual(local["action"], remote["action"])
        self.assertEqual(local["value"], remote["value"])


if __name__ == "__main__":
    unittest.main()
