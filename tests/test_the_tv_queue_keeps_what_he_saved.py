"""The TV queue keeps what Chris saved until he has watched it.

Chris, 2026-09-02: "I want to add content to a TV queue so that I can
collect things throughout the day and watch them later", and "inspect and
manipulate the queue from anywhere so that managing playback is
effortless."

What this file guards:

- An item survives a restart, records where it came from and when, and a
  second copy of the same video is refused with its position.
- Play puts the item on the stage panel and reports what landed, never what
  was asked for; a search item learns its real URL from the screen.
- Pause writes the position down, so "resume what I was watching" has a
  place to go back to; a video left near its end is history, watched.
- Clear needs a spoken yes.
- The queue's words never reach Spotify's fast lanes, and "what's playing"
  names the video when the screen is showing one.
- Both doors carry the tool, the warm brain has it too, and the deck shows
  what is up next.
"""
from __future__ import annotations

import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import spotify, stage, tvqueue

RICK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for what, value in (("FILE", Path(self.tmp.name) / "tvqueue.json"),
                            ("title_for", lambda url: {"title": "Rick Astley" if "dQw4" in url else "",
                                                       "author": ""})):
            p = mock.patch.object(tvqueue, what, value)
            p.start()
            self.addCleanup(p.stop)
        stage.show("idle")


class TheListTests(Sandbox):

    def test_an_item_records_its_source_title_and_time_and_survives_a_reload(self):
        out = tvqueue.add("https://youtu.be/dQw4w9WgXcQ?si=share", source="phone")
        self.assertTrue(out["ok"])
        item = out["item"]
        self.assertEqual(item["url"], RICK)
        self.assertEqual(item["title"], "Rick Astley")
        self.assertEqual(item["source"], "phone")
        self.assertGreater(item["added_at"], time.time() - 5)
        # A fresh read from disk is the restart.
        again = json.loads(tvqueue.FILE.read_text())["items"]
        self.assertEqual(again[0]["url"], RICK)

    def test_the_same_video_twice_is_refused_with_its_position(self):
        tvqueue.add(RICK)
        out = tvqueue.add("https://youtu.be/dQw4w9WgXcQ")
        self.assertFalse(out["ok"])
        self.assertTrue(out["duplicate"])
        self.assertEqual(out["position"], 1)
        self.assertEqual(len(tvqueue.items()), 1)

    def test_a_search_is_an_item_too_and_next_puts_it_first(self):
        tvqueue.add(RICK)
        out = tvqueue.add("kubernetes architecture talk", position="next")
        self.assertEqual(out["position"], 1)
        self.assertEqual(tvqueue.items()[0]["kind"], "search")
        self.assertEqual(tvqueue.spoken_next(), "Next is kubernetes architecture talk, then 1 more.")

    def test_move_remove_and_find_by_words(self):
        tvqueue.add(RICK)
        tvqueue.add("kubernetes architecture talk")
        tvqueue.add("https://example.com/page", title="A page about ducks")
        self.assertEqual(tvqueue.move("ducks", "next")["position"], 1)
        self.assertEqual(tvqueue.items()[0]["title"], "A page about ducks")
        self.assertEqual(tvqueue.remove("kubernetes")["removed"]["kind"], "search")
        self.assertEqual([tvqueue.label(r) for r in tvqueue.items()],
                         ["A page about ducks", "Rick Astley"])
        self.assertFalse(tvqueue.remove("nothing like this")["ok"])

    def test_clear_needs_a_yes(self):
        tvqueue.add(RICK)
        out = tvqueue.clear()
        self.assertFalse(out["ok"])
        self.assertTrue(out["needs_confirm"])
        self.assertEqual(len(tvqueue.items()), 1)
        self.assertEqual(tvqueue.clear(confirm=True)["cleared"], 1)
        self.assertEqual(tvqueue.items(), [])

    def test_a_finished_video_is_history_and_an_unfinished_one_is_resumable(self):
        tvqueue.add(RICK)
        tvqueue.add("https://example.com/talk", title="A long talk")
        first = tvqueue.take()
        tvqueue.note_position(1000, 1050)      # 50 s from the end: watched
        second = tvqueue.take()                # retires the first
        tvqueue.note_position(300, 3600)       # left early: unfinished
        tvqueue.finish()
        hist = tvqueue.state()["history"]
        self.assertEqual({h["id"]: h["watched"] for h in hist},
                         {first["id"]: True, second["id"]: False})
        self.assertEqual(tvqueue.resumable()["id"], second["id"])
        self.assertEqual(tvqueue.play_url({"url": RICK, "position_s": 300}),
                         RICK + "&t=300s")

    def test_marking_by_hand(self):
        tvqueue.add(RICK)
        self.assertIn("watched", tvqueue.mark("rick")["say"])
        self.assertEqual(tvqueue.items(), [])
        self.assertIn("unwatched", tvqueue.mark("rick", watched=False)["say"])
        self.assertEqual(tvqueue.items()[0]["url"], RICK)


class PlayingGoesThroughTheStageTests(Sandbox):
    """The route owns the screen. It is patched at the seams the real panel
    would answer through, and the answer is what the screen said."""

    def setUp(self):
        super().setUp()
        import server
        self.server = server
        self.shown = []
        self.where = {"ok": True, "kind": "video", "url": RICK,
                      "title": "Rick Astley - Never Gonna Give You Up"}
        self.media = {"ok": True, "verb": "play", "paused": False,
                      "at": 12.0, "length": 212.0, "say": "playing at 0:12"}

        def show(body):
            self.shown.append(body)
            stage.show("panel", {"src": body["src"], "size": "full", "at": "center"})
            return {"ok": True, "payload": {"src": body["src"]}}

        for what, value in (("_stage_show", show),
                            ("_panel_where", lambda body=None: self.where),
                            ("_panel_media", lambda body: {**self.media, "verb": body["verb"]}),
                            ("_ensure_stage", lambda: None),
                            ("_tv_acted", lambda: None)):
            p = mock.patch.object(server, what, value)
            p.start()
            self.addCleanup(p.stop)

    def test_play_opens_the_link_and_reports_what_landed(self):
        tvqueue.add(RICK)
        out = self.server._queue_action({"action": "play"})
        self.assertTrue(out["ok"])
        self.assertEqual(self.shown[0]["src"], RICK)
        self.assertEqual(self.shown[0]["kind"], "panel")
        self.assertEqual(out["landed"], "Rick Astley - Never Gonna Give You Up")
        self.assertEqual(out["position"], 12.0)
        self.assertEqual(tvqueue.now()["url"], RICK)
        self.assertEqual(tvqueue.items(), [])
        self.assertIn("Playing Rick Astley", out["say"])

    def test_a_search_item_learns_its_url_from_the_screen(self):
        tvqueue.add("never gonna give you up")
        with mock.patch.object(self.server, "_watch_on_panel",
                               lambda action, value, b: {"ok": True, "playing": value}):
            out = self.server._queue_action({"action": "play"})
        self.assertTrue(out["ok"])
        cur = tvqueue.now()
        self.assertEqual(cur["url"], RICK)
        self.assertEqual(cur["kind"], "youtube")
        self.assertEqual(cur["title"], "Rick Astley - Never Gonna Give You Up")

    def test_a_failed_search_says_so_instead_of_claiming_it_played(self):
        tvqueue.add("something obscure")
        with mock.patch.object(self.server, "_watch_on_panel",
                               lambda action, value, b: {"ok": False, "why": "nothing countable"}):
            out = self.server._queue_action({"action": "play"})
        self.assertFalse(out["ok"])
        self.assertIn("could not find", out["say"])

    def test_pause_writes_the_position_down_and_resume_goes_back_there(self):
        tvqueue.add(RICK)
        self.server._queue_action({"action": "play"})
        self.media = {**self.media, "paused": True, "at": 90.0}
        out = self.server._queue_action({"action": "pause"})
        self.assertTrue(out["ok"])
        self.assertEqual(tvqueue.now()["position_s"], 90.0)
        self.server._queue_action({"action": "stop"})
        self.assertIsNone(tvqueue.now())
        self.shown.clear()
        out = self.server._queue_action({"action": "resume_watching"})
        self.assertTrue(out["ok"])
        self.assertEqual(self.shown[0]["src"], RICK + "&t=90s")

    def test_next_moves_on_and_the_last_one_says_so(self):
        tvqueue.add(RICK)
        tvqueue.add("https://example.com/talk", title="A long talk")
        self.server._queue_action({"action": "play"})
        out = self.server._queue_action({"action": "next"})
        self.assertEqual(self.shown[-1]["src"], "https://example.com/talk")
        self.assertEqual(out["left"], 0)
        out = self.server._queue_action({"action": "next"})
        self.assertFalse(out["ok"])
        self.assertEqual(out["say"], "That was the last one.")
        self.assertIsNone(tvqueue.now())

    def test_queue_this_takes_the_page_that_is_open(self):
        stage.show("panel", {"src": RICK, "size": "full", "at": "center"})
        out = self.server._queue_action({"action": "add", "what": "this"})
        self.assertTrue(out["ok"])
        self.assertEqual(out["item"]["url"], RICK)
        self.assertEqual(out["item"]["source"], "screen")

    def test_queue_this_with_nothing_open_says_so(self):
        self.where = {"ok": False, "why": "no browser panel is open"}
        out = self.server._queue_action({"action": "add", "what": "this"})
        self.assertFalse(out["ok"])
        self.assertIn("nothing is open", out["why"])

    def test_adding_does_not_interrupt_what_is_playing(self):
        tvqueue.add(RICK)
        self.server._queue_action({"action": "play"})
        self.shown.clear()
        self.server._queue_action({"action": "add", "what": "https://example.com/x"})
        self.assertEqual(self.shown, [])
        self.assertEqual(stage.state()["kind"], "panel")

    def test_show_puts_the_list_on_the_screen(self):
        tvqueue.add(RICK)
        out = self.server._queue_action({"action": "show"})
        self.assertEqual(out["count"], 1)
        self.assertEqual(self.shown[-1]["kind"], "text")
        self.assertTrue(self.shown[-1]["title"].startswith("TV queue"))
        self.assertIn("Rick Astley", self.shown[-1]["body"])


class HisWordsReachTheQueueNotSpotifyTests(Sandbox):

    def setUp(self):
        super().setUp()
        import server
        self.server = server

        def boom(*a, **k):
            raise AssertionError("Spotify was asked")

        for what in ("play", "pause", "skip"):
            p = mock.patch.object(spotify, what, boom)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(server, "_queue_action",
                              lambda b: {"ok": True, "say": f"queue:{b['action']}"})
        p.start()
        self.addCleanup(p.stop)

    def test_the_queue_words_are_fast_lanes(self):
        for heard, want in (("what's next", "Nothing is queued."),
                            ("jarvis what is next in the queue", "Nothing is queued."),
                            ("show me the queue", "queue:show"),
                            ("play my queue", "queue:play"),
                            ("play the queue", "queue:play"),
                            ("next video", "queue:next"),
                            ("skip this video", "queue:next"),
                            ("play the next one", "queue:next"),
                            ("pause the video", "queue:pause"),
                            ("resume the video", "queue:resume"),
                            ("resume what I was watching", "queue:resume_watching")):
            self.assertEqual(self.server._fast_intent(heard), want, heard)

    def test_a_bare_pause_and_next_are_still_spotifys(self):
        with mock.patch.object(spotify, "pause", lambda: None), \
             mock.patch.object(spotify, "skip", lambda back=False: {"ok": True}):
            self.assertEqual(self.server._fast_intent("pause"), "Paused.")
            self.assertEqual(self.server._fast_intent("next"), "Skipped.")

    def test_whats_playing_names_the_video_when_the_screen_shows_one(self):
        tvqueue.add(RICK)
        tvqueue.take()
        stage.show("panel", {"src": RICK, "size": "full", "at": "center"})
        for heard in ("what's playing", "whats playing", "what is playing"):
            self.assertEqual(self.server._fast_intent(heard),
                             "Rick Astley, on the TV.", heard)


class BothDoorsCarryTheToolTests(Sandbox):

    def test_the_model_is_told_the_tool_exists(self):
        from homectl import live as live_mod
        names = [t["name"] for block in live_mod.TOOLS
                 for t in block.get("function_declarations", [])]
        self.assertIn("tv_queue", names)

    def test_the_bedroom_door_asks_the_room_which_owns_the_screen(self):
        from homectl import live as live_mod
        sent = {}

        class Fake(live_mod.Tools):
            def _server_post(self, path, body, timeout=10):
                sent.update({"path": path, "body": body})
                return {"ok": True, "say": "Queued x, number 1."}

        out = Fake().run("tv_queue", {"action": "add", "what": RICK,
                                      "position": "next"})
        self.assertEqual(out["result"]["say"], "Queued x, number 1.")
        self.assertEqual(sent["path"], "/queue")
        self.assertEqual(sent["body"], {"action": "add", "what": RICK,
                                        "position": "next"})

    def test_the_laptop_door_posts_the_same_body(self):
        from homectl import live as live_mod
        sent = {}

        class Fake(live_mod.HTTPTools):
            def _req(self, method, path, body=None):
                sent.update({"method": method, "path": path, "body": body})
                return {"ok": True}

        Fake("http://x", "t").run("tv_queue", {"action": "clear", "confirm": True})
        self.assertEqual((sent["method"], sent["path"]), ("POST", "/queue"))
        self.assertEqual(sent["body"], {"action": "clear", "what": "", "confirm": True})

    def test_the_room_serves_the_routes(self):
        import server
        self.assertIn("/queue", server.ROUTES["POST"])
        self.assertIn("/queue", server.ROUTES["GET"])
        tvqueue.add(RICK)
        self.assertEqual(server.ROUTES["GET"]["/queue"]({}, {})["count"], 1)

    def test_the_warm_brain_has_it_too(self):
        src = Path(__file__).resolve().parent.parent.joinpath("mcp_server.py").read_text()
        m = re.search(r"@mcp\.tool\(\)\s*\ndef tv_queue\(", src)
        self.assertIsNotNone(m)
        self.assertIn('_homectl_post("/queue"', src)

    def test_the_deck_shows_what_is_up_next(self):
        from homectl import ambient
        tvqueue.add(RICK)
        cards = ambient.ambient_cards({"queue": tvqueue.card()}, time.time())
        up = [c for c in cards if c.get("eyebrow") == "up next"]
        self.assertEqual(len(up), 1)
        self.assertEqual(up[0]["headline"], "Rick Astley")
        self.assertEqual(up[0]["meta"], "1 in the queue")


if __name__ == "__main__":
    unittest.main()
