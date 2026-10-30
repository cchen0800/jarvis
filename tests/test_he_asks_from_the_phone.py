"""Ask: hold the key on the phone remote, say it, let go.

Chris, 2026-10-29: voice Jarvis back, and no microphone in the room. The
phone's Ask key records while it is held and posts the clip to /listen with
the room its remote is on. The Mini's ear writes it down, the same router as
the voice answers it, the answer shows on the phone, and a model's answer
shows on that room's TV as a card (tvos/fx.js, kind "answer").

What these tests hold:
- A light or a look with no room named means the room he asked from.
- A question from the living room never reaches the bedroom's TV, screen,
  music or lights. The bedroom's own lanes do not change.
- A TV is a screen a guest can see: an answer about money or health stays
  on the phone.
- Only the owner's remote may ask. Aaron's remote has no Ask key, and the
  route is not his.
"""
from __future__ import annotations

import io
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, devmode, fx, listen, presets, voice_intents

ROOT = Path(__file__).resolve().parent.parent
LIVING = config.LIVING_ROOM


def lane(text: str, room: str | None = None) -> str | None:
    """What he said, into the fast lanes, from a room."""
    with config.asked_from(room):
        return server._fast_intent(voice_intents.strip_wake_prefix(text), speak=False)


def lit() -> dict:
    return {d["name"]: d["on"] for d in devmode.snapshot()["lights"]}


class TheRoomRidesWithTheQuestion(unittest.TestCase):

    def test_the_bedroom_unless_a_phone_says_otherwise(self) -> None:
        self.assertEqual(config.here(), config.DEFAULT_ROOM)
        self.assertEqual(config.resolve_room(None), config.DEFAULT_ROOM)
        with config.asked_from("living"):
            self.assertEqual(config.here(), LIVING)
            self.assertEqual(config.resolve_room(None), LIVING)
            self.assertEqual(config.resolve_room("bedroom"), config.DEFAULT_ROOM)
        self.assertEqual(config.here(), config.DEFAULT_ROOM)

    def test_everywhere_is_not_a_place_to_stand(self) -> None:
        with config.asked_from("everywhere"):
            self.assertEqual(config.here(), config.DEFAULT_ROOM)

    def test_another_request_at_the_same_moment_is_still_the_bedroom(self) -> None:
        """The room lives in the asking request's thread only."""
        seen = []
        with config.asked_from("living"):
            t = threading.Thread(target=lambda: seen.append(config.resolve_room(None)))
            t.start()
            t.join()
        self.assertEqual(seen, [config.DEFAULT_ROOM])


class TheLivingRoomLanes(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def test_lights_off_is_the_living_rooms_lights(self) -> None:
        with config.asked_from("bedroom"):
            server.lights.set_light("all", on=True)
        with config.asked_from("living"):
            server.lights.set_light("all", on=True)
        self.assertEqual(lane("turn off the lights", "living"), "Lights off.")
        now = lit()
        self.assertTrue(now["Bedroom bulb"], "the bedroom stays as it was")
        self.assertFalse(now["Living room lamp"])

    def test_a_colour_and_a_level_follow_the_room_too(self) -> None:
        self.assertEqual(lane("make the lights blue", "living"), "Blue.")
        self.assertEqual(lane("lights to 40 percent", "living"), "Brightness 40.")
        lamp = next(d for d in devmode.snapshot()["lights"] if d["name"] == "Living room lamp")
        self.assertEqual(lamp["brightness"], 40)

    def test_brighter_does_not_step_from_the_bedrooms_level(self) -> None:
        """The cached room line is the bedroom's; elsewhere a step starts plain."""
        with mock.patch.object(server, "_room_brightness", return_value=10) as read:
            self.assertEqual(lane("make the lights brighter", "living"), "Brightness 90.")
        read.assert_not_called()

    def test_a_look_by_its_own_name(self) -> None:
        put = []
        with mock.patch.object(presets, "apply",
                               side_effect=lambda name, **kw: put.append((name, kw.get("room"))) or {"label": "Movie"}):
            self.assertEqual(lane("movie", "living"), "Movie.")
            self.assertEqual(lane("put on the living room movie", "living"), "Movie.")
        self.assertEqual(put, [("living_room_movie", LIVING)] * 2)

    def test_everything_off_and_goodnight_are_its_off_look(self) -> None:
        put = []
        with mock.patch.object(presets, "apply",
                               side_effect=lambda name, **kw: put.append((name, kw.get("room"))) or {}):
            self.assertEqual(lane("turn everything off", "living"), "Everything off.")
            self.assertEqual(lane("goodnight jarvis", "living"), "Everything off.")
        self.assertEqual(put, [("living_room_off", LIVING)] * 2)

    def test_the_bedrooms_tv_music_and_screen_are_out_of_reach(self) -> None:
        """Said on the couch, these go to the model, which is told the room."""
        with mock.patch.object(server.firetv, "power") as power, \
                mock.patch.object(server.firetv, "on") as on, \
                mock.patch.object(server.firetv, "launch") as launch, \
                mock.patch.object(server.spotify, "play") as play, \
                mock.patch.object(server.spotify, "pause") as pause, \
                mock.patch.object(server.stage, "show") as show, \
                mock.patch.object(server.lightshow, "start") as show_lights:
            for said in ("turn the tv off", "turn on the tv", "open netflix",
                         "play some jazz", "pause the music", "show me the weather",
                         "clear the screen", "put on a light show"):
                with self.subTest(said=said):
                    self.assertIsNone(lane(said, "living"))
        for m in (power, on, launch, play, pause, show, show_lights):
            m.assert_not_called()

    def test_the_bedroom_lanes_did_not_change(self) -> None:
        with config.asked_from("living"):
            server.lights.set_light("all", on=True)
        self.assertEqual(lane("lights off"), "Lights off.")
        now = lit()
        self.assertFalse(now["Bedroom bulb"])
        self.assertTrue(now["Living room lamp"], "the living room stays as it was")
        with mock.patch.object(server.firetv, "power") as power:
            self.assertEqual(lane("turn the tv off"), "TV off.")
        power.assert_called_once_with(False)


class TheModelIsToldTheRoom(unittest.TestCase):

    def _route(self, room: str) -> tuple[list, mock.Mock]:
        asked = []
        jev = mock.Mock(return_value=None)

        def burse(question, cap=None):
            asked.append(question)
            return "Done."

        with mock.patch.object(server, "_fast_intent", return_value=None), \
                mock.patch.object(server, "_jev_intent", jev), \
                mock.patch.object(server, "_ask_burse", side_effect=burse), \
                mock.patch.object(server, "_WarmStream"), \
                mock.patch.object(server, "_room_snapshot", return_value="ok"), \
                mock.patch.object(server, "_screen_line", return_value=""), \
                mock.patch.object(server, "_today_context", return_value=""), \
                mock.patch.object(server, "_schedule_room_snapshot_refresh"), \
                mock.patch.object(server.config, "update_state"):
            with config.asked_from(room):
                out = server._ask_route("make it cosy", speak=False)
        self.assertEqual(out["answer"], "Done.")
        return asked, jev

    def test_from_the_living_room(self) -> None:
        asked, jev = self._route("living")
        self.assertIn("asking from the living room", asked[0])
        self.assertIn('room="living room"', asked[0])
        jev.assert_not_called()

    def test_from_the_bedroom_nothing_is_added(self) -> None:
        asked, jev = self._route("bedroom")
        self.assertEqual(asked, ["make it cosy"])
        jev.assert_called_once()


class ALoginThatRanOutIsNotAnAnswer(unittest.TestCase):
    """2026-10-29, live on the Mini: "what is the capital of Japan" came back
    as "Failed to authenticate: OAuth session expired and could not be
    refreshed", source warm-brain, so the TV card would have shown it."""

    def _route(self, said: str) -> dict:
        warm = mock.Mock(first_delta=0.1, elapsed=0.1, error=None)
        warm.close.return_value = (said, None, False)
        with mock.patch.object(server, "_fast_intent", return_value=None), \
                mock.patch.object(server, "_jev_intent", return_value=None), \
                mock.patch.object(server, "_ask_burse", return_value=None), \
                mock.patch.object(server, "_WarmStream", return_value=warm), \
                mock.patch.object(server, "_room_snapshot", return_value="ok"), \
                mock.patch.object(server, "_screen_line", return_value=""), \
                mock.patch.object(server, "_today_context", return_value=""), \
                mock.patch.object(server, "_schedule_room_snapshot_refresh"), \
                mock.patch.object(server.config, "update_state"):
            return server._ask_route("what is the capital of japan", speak=False)

    def test_it_is_said_as_the_fault_it_is(self) -> None:
        out = self._route("Failed to authenticate: OAuth session expired and could not be refreshed")
        self.assertEqual((out["source"], out["answer"]), ("not-logged-in", server.NOT_LOGGED_IN))
        sent = []
        with mock.patch.object(server, "_fx_send", side_effect=lambda *a, **k: sent.append(a) or {}):
            self.assertTrue(server._answer_on_tv("what is the capital of japan", out, "bedroom")["skipped"])
        self.assertEqual(sent, [])

    def test_a_real_answer_still_comes_through(self) -> None:
        out = self._route("Tokyo.")
        self.assertEqual((out["source"], out["answer"]), ("warm-brain", "Tokyo."))


class TheAnswerOnTheTv(unittest.TestCase):

    def _show(self, result: dict, room: str = "living", heard: str = "what is on tonight"):
        sent = []
        reply = {"ok": True, "message": "On the living room TV."}
        with mock.patch.object(server, "_fx_send",
                               side_effect=lambda spec, to, wav=None: sent.append((spec, to)) or dict(reply)):
            out = server._answer_on_tv(heard, result, room)
        return out, sent

    def test_a_models_answer_is_a_card_in_that_room(self) -> None:
        out, sent = self._show({"source": "warm-brain", "answer": "The Lakers at 7."})
        self.assertTrue(out["ok"])
        spec, to = sent[0]
        self.assertEqual(to, "living")
        self.assertEqual((spec["kind"], spec["heard"], spec["text"]),
                         ("answer", "what is on tonight", "The Lakers at 7."))

    def test_a_quick_command_is_not_a_card(self) -> None:
        """The room changing is the answer; "Lights off." on the TV is noise."""
        for source in ("fast-path", "jev-lane", "not-logged-in", "cooldown", "queued"):
            with self.subTest(source=source):
                out, sent = self._show({"source": source, "answer": "Lights off."})
                self.assertEqual(sent, [])
                self.assertTrue(out.get("skipped"))

    def test_money_and_health_stay_on_the_phone(self) -> None:
        for heard, answer in (("what is my net worth", "Your net worth is $41,200."),
                              ("how was my knee", "Your knee was 4 out of 10 today."),
                              ("how many drinks this week", "Three drinks this week.")):
            with self.subTest(heard=heard):
                out, sent = self._show({"source": "warm-brain", "answer": answer}, heard=heard)
                self.assertEqual(sent, [])
                self.assertTrue(out["private"])

    def test_a_tv_page_from_before_the_card_says_so_plainly(self) -> None:
        with mock.patch.object(server, "_fx_send",
                               return_value={"ok": False, "error": "Living room: Unsupported effect."}):
            out = server._answer_on_tv("hi", {"source": "burse", "answer": "Hello."}, "living")
        self.assertEqual(out["error"], "The living room TV shows answers after its next update.")


class TheCard(unittest.TestCase):

    def test_it_is_trimmed_and_quiet(self) -> None:
        spec = fx.answer("  what   time  ", "It is   seven.")
        self.assertEqual((spec["kind"], spec["heard"], spec["text"], spec["quiet"]),
                         ("answer", "what time", "It is seven.", True))

    def test_a_long_answer_is_cut_where_the_tv_page_allows(self) -> None:
        spec = fx.answer("x" * 400, "word " * 400)
        self.assertLessEqual(len(spec["heard"]), fx.ANSWER_HEARD_MAX)
        self.assertLessEqual(len(spec["text"]), fx.ANSWER_MAX)
        self.assertTrue(spec["text"].endswith("…"))

    def test_an_empty_answer_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            fx.answer("hi", "   ")

    def test_both_tv_pages_know_it(self) -> None:
        self.assertIn("kind === 'answer'", (ROOT / "tvos" / "fx.js").read_text())
        self.assertIn("fx.kind==='answer'", (ROOT / "livingroom" / "server.mjs").read_text())


class Sink(io.BytesIO):
    def close(self) -> None:
        pass


CLIP = b"\x10\x00" * 16000


def post(path: str, headers: dict) -> tuple[int, bytes]:
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(CLIP)
    h.request_version = "HTTP/1.1"
    h.requestline = f"POST {path} HTTP/1.1"
    h.command = "POST"
    h.path = path
    h.headers = {"Content-Length": str(len(CLIP)), **headers}
    h.client_address = ("127.0.0.1", 5555)
    h.close_connection = False
    h.server = None
    h._handle("POST")
    head, _, out = h.wfile.getvalue().partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), out


class TheRoute(unittest.TestCase):
    """POST /listen, the way the phone sends it."""

    def setUp(self) -> None:
        for p in (mock.patch.object(server, "TOKEN", "t" * 32),
                  mock.patch.object(listen, "transcribe", return_value="movie")):
            p.start()
            self.addCleanup(p.stop)

    def _ask(self, query: str, headers: dict) -> tuple[int, dict, list]:
        import json
        rooms = []

        def answer(heard, speak=True):
            rooms.append(config.here())
            return {"ok": True, "source": "warm-brain", "answer": "Movie."}

        with mock.patch.object(server, "ask", side_effect=answer), \
                mock.patch.object(server, "_answer_on_tv", return_value={"ok": True}) as tv:
            status, out = post("/listen" + query, headers)
        body = json.loads(out or b"{}")
        body["_tv_calls"] = tv.call_args_list
        return status, body, rooms

    def test_the_room_rides_with_the_clip(self) -> None:
        status, body, rooms = self._ask("?room=living&show=1",
                                        {"Authorization": "Bearer " + "t" * 32, "X-Jarvis-Remote": "1"})
        self.assertEqual(status, 200)
        self.assertEqual(rooms, [LIVING])
        self.assertEqual((body["heard"], body["room"], body["answer"]), ("movie", "living", "Movie."))
        self.assertEqual(len(body["_tv_calls"]), 1)

    def test_no_room_is_the_bedroom_and_no_card_unless_asked(self) -> None:
        """The old panel's hold-to-talk sends neither, and works as before."""
        status, body, rooms = self._ask("", {"Authorization": "Bearer " + "t" * 32})
        self.assertEqual(status, 200)
        self.assertEqual(rooms, [config.DEFAULT_ROOM])
        self.assertNotIn("tv", body)
        self.assertEqual(body["_tv_calls"], [])

    def test_through_the_door_only_a_page_of_ours_may_post(self) -> None:
        """The Google cookie signs any request; another site cannot add a header."""
        door = {"X-Forwarded-For": "203.0.113.5", "X-Auth-Request-Email": "chris@example.com"}
        with mock.patch.object(server, "sso_emails", return_value=frozenset({"chris@example.com"})):
            status, _, rooms = self._ask("?room=living", door)
            self.assertEqual(status, 403)
            self.assertEqual(rooms, [])
            status, _, rooms = self._ask("?room=living", {**door, "X-Jarvis-Remote": "1"})
            self.assertEqual(status, 200)

    def test_it_is_not_on_the_living_room_guests_list(self) -> None:
        self.assertNotIn("/listen", server.REMOTE_PATHS)


class ThePhone(unittest.TestCase):
    """web/remote.*: the Ask key, its card, and what it posts."""

    html = (ROOT / "web" / "remote.html").read_text()
    js = (ROOT / "web" / "remote.js").read_text()

    def test_the_key_and_the_card_are_on_the_page(self) -> None:
        self.assertIn('id="ask"', self.html)
        self.assertIn('id="ask-card"', self.html)

    def test_it_posts_the_room_and_asks_for_the_card(self) -> None:
        self.assertIn("`/listen?room=${encodeURIComponent(room.key)}&show=1`", self.js)

    def test_a_guests_remote_has_no_ask_key(self) -> None:
        self.assertIn("askKey.hidden = Boolean(LOCK);", self.js)

    def test_the_intercom_still_posts_its_clip(self) -> None:
        self.assertIn("micPost(`/intercom?to=", self.js)


if __name__ == "__main__":
    unittest.main()
