"""The Movie look: an offer on the phone, and the room put back after.

On 25 Oct Chris started an HBO film and set the lights by hand 2 minutes in.
He decided the room offers the Movie look, it never puts it on alone. Yes
saves the lights; the film ending puts them back, unless he set a light.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import config, movielook

ROOT = Path(__file__).resolve().parent.parent
WEB = (ROOT / "web" / "remote.js").read_text()


class FakePresets:
    def __init__(self, scenes: dict):
        self.scenes = scenes
        self.calls: list = []

    def snapshot(self, room):
        self.calls.append(("snapshot", room))
        return {"Bedroom lamp": {"on": True, "brightness": 80}, "Bedroom strip": {"on": False}}

    def apply(self, name, chosen=True, room=None):
        self.calls.append(("apply", name, chosen, room))
        self.scenes[room] = name
        return {"ok": True}

    def put_back(self, body, room, scene=None):
        self.calls.append(("put_back", body, room, scene))
        return {"ok": True}


class FakeLights:
    def __init__(self):
        self.at: dict = {}

    def claimed_at(self, name):
        return self.at.get(name, 0.0)


class Room:
    """A movie look with a fake room, a clock that only moves when told,
    and a sleep that moves the clock."""

    def __init__(self, test: unittest.TestCase, open_=True):
        self.now = 1000.0
        self.scenes = {config.DEFAULT_ROOM: "evening"}
        self.presets, self.lights = FakePresets(self.scenes), FakeLights()
        self.media: dict | None = {"paused": False}
        self.awake: bool | None = True
        self.open = open_
        self.notes: list = []
        state = patch.object(config, "read_state", lambda: {"room_scenes": dict(self.scenes)})
        state.start()
        test.addCleanup(state.stop)
        thread = patch.object(movielook.threading, "Thread")   # the watch runs by hand here
        thread.start()
        test.addCleanup(thread.stop)
        self.look = movielook.MovieLook(
            self.presets, self.lights, read_media=lambda: self.media, tv_awake=lambda: self.awake,
            app_open=lambda: self.open, note=lambda kind, **more: self.notes.append((kind, more)),
            clock=lambda: self.now, sleep=self.pass_time)

    def pass_time(self, s):
        self.now += s


class YesPutsItOn(unittest.TestCase):
    def test_yes_saves_the_room_then_puts_on_movie(self) -> None:
        r = Room(self)
        out = r.look.answer(True)
        self.assertEqual(out, {"ok": True, "message": "Movie look"})
        self.assertEqual([c[0] for c in r.presets.calls], ["snapshot", "apply"])
        self.assertEqual(r.presets.calls[1], ("apply", "movie", True, config.DEFAULT_ROOM))
        self.assertEqual(r.look.status(), {"on": True, "since": 1000.0})
        self.assertEqual(r.notes, [("movie_offer", {"answer": "yes"})])

    def test_not_now_touches_nothing_and_is_counted(self) -> None:
        r = Room(self)
        self.assertEqual(r.look.answer(False), {"ok": True})
        self.assertEqual(r.presets.calls, [])
        self.assertEqual(r.notes, [("movie_offer", {"answer": "no"})])

    def test_no_app_no_look(self) -> None:
        r = Room(self, open_=False)
        self.assertFalse(r.look.answer(True)["ok"])
        self.assertEqual(r.presets.calls, [])


class TheFilmEnding(unittest.TestCase):
    def on(self) -> Room:
        r = Room(self)
        r.look.put_on()
        return r

    def test_two_minutes_paused_puts_the_room_back(self) -> None:
        r = self.on()
        r.media = {"paused": True}
        self.assertIsNone(r.look.tick())
        r.now += 119
        self.assertIsNone(r.look.tick())
        r.now += 2
        self.assertEqual(r.look.tick(), "paused for 2 minutes")

    def test_play_again_starts_the_pause_over(self) -> None:
        r = self.on()
        r.media = {"paused": True}
        r.look.tick()
        r.now += 100
        r.media = {"paused": False}
        r.look.tick()
        r.media = {"paused": True}
        r.now += 100
        self.assertIsNone(r.look.tick())

    def test_the_tv_off_or_the_app_closed_ends_it(self) -> None:
        r = self.on()
        r.awake = False
        self.assertEqual(r.look.tick(), "the TV went off")
        r.awake, r.open = None, False
        self.assertEqual(r.look.tick(), "the app closed")

    def test_the_end_puts_back_the_lights_and_the_look_from_before(self) -> None:
        r = self.on()
        out = r.look.end("the app closed")
        self.assertEqual(out, {"ok": True, "put_back": True})
        kind, body, room, scene = r.presets.calls[-1]
        self.assertEqual((kind, room, scene), ("put_back", config.DEFAULT_ROOM, "evening"))
        self.assertEqual(body["Bedroom lamp"], {"on": True, "brightness": 80})
        self.assertFalse(r.look.status()["on"])
        self.assertEqual(r.look.end("again")["put_back"], False, "once only")

    def test_a_light_he_set_since_wins(self) -> None:
        r = self.on()
        r.lights.at["Bedroom lamp"] = r.now + 30
        out = r.look.end("the app closed")
        self.assertEqual(out["put_back"], False)
        self.assertIn("Bedroom lamp", out["why"])
        self.assertNotIn("put_back", [c[0] for c in r.presets.calls])

    def test_another_look_since_wins(self) -> None:
        r = self.on()
        r.scenes[config.DEFAULT_ROOM] = "night"
        self.assertEqual(r.look.end("the app closed")["why"], "another look was put on")


class ThePhoneOffersIt(unittest.TestCase):
    def test_the_offer_is_bedroom_only_and_comes_for_any_video(self) -> None:
        # 2026-12-18: any video but a feed of clips, 30 s in, after dark
        # ("offering to change the lights more often than not").
        self.assertIn("function movieOffer(", WEB)
        self.assertIn("MOVIE_AFTER_S = 30", WEB)
        self.assertIn("m.kind !== 'music' && !BY_ID[x?.app]?.feed", WEB)
        self.assertNotIn("MOVIE_LONG_S", WEB)
        self.assertIn("'/tvos/api/movie-look'", WEB)
        self.assertIn("function afterDark(", WEB)



class TheLivingRoomHasOneToo(unittest.TestCase):
    """Chris, 2026-12-18: "add the movie look offer to the living room too"."""

    def living(self) -> Room:
        r = Room(self)
        r.scenes[config.LIVING_ROOM] = "living_room_hangout"
        r.look = movielook.MovieLook(
            r.presets, r.lights, read_media=lambda: r.media, tv_awake=lambda: r.awake,
            app_open=lambda: r.open, room=config.LIVING_ROOM, look="living_room_movie",
            tv_name="living room TV", clock=lambda: r.now, sleep=r.pass_time)
        return r

    def test_yes_puts_on_the_living_rooms_movie_and_nothing_of_the_bedroom(self) -> None:
        r = self.living()
        self.assertTrue(r.look.answer(True)["ok"])
        self.assertEqual(r.presets.calls[0], ("snapshot", config.LIVING_ROOM))
        self.assertEqual(r.presets.calls[1], ("apply", "living_room_movie", True, config.LIVING_ROOM))
        self.assertEqual(r.scenes[config.DEFAULT_ROOM], "evening")

    def test_the_lights_come_back_when_the_living_room_app_closes(self) -> None:
        r = self.living()
        r.look.answer(True)
        r.open = False
        self.assertEqual(r.look.tick(), "the app closed")
        out = r.look.end("the app closed")
        self.assertTrue(out["put_back"])
        self.assertEqual(r.presets.calls[-1][0], "put_back")
        self.assertEqual(r.presets.calls[-1][2], config.LIVING_ROOM)

    def test_nothing_playing_names_the_living_room_tv(self) -> None:
        r = self.living()
        r.open = False
        self.assertIn("living room TV", r.look.answer(True)["error"])

    def test_the_server_has_a_route_a_living_room_guest_may_use(self) -> None:
        import server
        self.assertEqual(server._MOVIE_LIVING.room, config.LIVING_ROOM)
        self.assertEqual(server._MOVIE_LIVING.look, "living_room_movie")
        self.assertIn("/living-movie-look", server.REMOTE_PATHS)
        self.assertNotIn("/tvos/api/movie-look", server.REMOTE_PATHS)

    def test_the_server_reads_the_living_room_tv_through_the_p3(self) -> None:
        import server
        from homectl import livingroom_gateway as gateway

        class Gate:
            def __init__(self, answers):
                self.answers, self.asked = answers, []

            def request(self, path, method, body=None):
                self.asked.append((path, method))
                return 200, json.dumps(self.answers[path]).encode(), "application/json", None

        gate = Gate({"/living-room/api/status": {"connected": True, "app": "youtube"},
                     "/living-room/api/actions": {"media": {"paused": True}}})
        with patch.object(gateway.Gateway, "from_file", lambda: gate):
            self.assertTrue(server._living_app_open())
            self.assertEqual(server._living_media_now(), {"paused": True})
        self.assertEqual(gate.asked, [("/living-room/api/status", "GET"), ("/living-room/api/actions", "POST")])
        gate.answers["/living-room/api/status"] = {"connected": True, "app": "", "title": "Home"}
        with patch.object(gateway.Gateway, "from_file", lambda: gate):
            self.assertFalse(server._living_app_open())

    def test_the_living_status_says_whether_it_is_on(self) -> None:
        import server
        with patch.object(server.livingtv, "has_volume", lambda: False):
            out = json.loads(server._living_status_volume("/api/status", b'{"app": "youtube"}'))
        self.assertEqual(out["movie_look"], {"on": False, "since": None})

    def test_the_phone_offers_it_in_either_room(self) -> None:
        self.assertIn("const MOVIE_PATH = {bedroom: '/tvos/api/movie-look', living: '/living-movie-look'};", WEB)
        body = WEB[WEB.index("function movieOffer("):]
        body = body[:body.index("\n  }\n")]
        self.assertNotIn("room.key === 'bedroom'", body)
        self.assertIn("st[r.key].status", body)


class LightsWhileSomethingPlays(unittest.TestCase):
    """Chris, 2026-12-18: "anytime there's media playing you should allow me
    to adjust the lights", in both rooms."""

    def test_the_row_shows_whenever_media_is_up_in_either_room(self) -> None:
        body = WEB[WEB.index("function paintPlayLights()"):]
        body = body[:body.index("\n  }\n")]
        self.assertIn("Boolean(here().media)", body)
        self.assertNotIn("bedroom", body)
        self.assertIn("show('lights')", body)
        self.assertIn("applyLook(p, b)", body)
        self.assertIn("paintPlayLights();", WEB[WEB.index("function paintOffers()"):][:400])

    def test_the_row_sits_with_the_offers(self) -> None:
        page = (ROOT / "web" / "remote.html").read_text()
        offers = page[page.index('id="offers"'):]
        self.assertLess(offers.index('id="play-lights"'), offers.index('id="movie-offer"'))


if __name__ == "__main__":
    unittest.main()
