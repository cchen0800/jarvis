"""Aaron has the phone remote, fixed to the living room.

Chris, 2026-10-06: give Aaron every panel of the app for the living room,
and nothing of the bedroom, with the room picker fixed to the living room.

Before this he had web/livingroom.html, which is the living room's lights
and nothing else. Now the gate knows a third kind of guest. He gets the
remote itself (web/remote.html) with its room fixed, and the calls that page
makes: the living room TV through the P3, its lights and looks, its scenes,
its screensaver, the intercom to that TV, and TJ's feeder.

These tests hold the two halves. What he reaches: every panel works. What he
does not: the bedroom, by any route, including the ones that take a room in
a way the old clamp never saw (a scene by its id, a look by its name, the
intercom's target, a press on the Wi-Fi line).
"""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, remote_scenes
from homectl import livingroom_gateway as gw

AARON = "aaronmhung@gmail.com"
CHRIS = "chris@example.com"
DOOR = {"X-Forwarded-For": "203.0.113.5"}


class Sink(io.BytesIO):
    def close(self) -> None:  # keep the bytes readable after the reply
        pass


def ask(path: str, who: str = AARON, body: dict | bytes | None = None,
        headers: dict | None = None) -> tuple[int, dict, bytes]:
    """One request through the public door, as the gate would hand it on."""
    method = "GET" if body is None else "POST"
    raw = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
    sent = {**DOOR, "X-Auth-Request-Email": who}
    if method == "POST":
        sent.update({"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                     "Origin": gw.PUBLIC_ORIGIN, "Content-Length": str(len(raw))})
    sent.update(headers or {})
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(raw)
    h.request_version = "HTTP/1.1"
    h.requestline = f"{method} {path} HTTP/1.1"
    h.command = method
    h.path = path
    h.headers = sent
    h.client_address = ("127.0.0.1", 5555)
    h.close_connection = False
    h.server = None
    h._handle(method)
    head, _, out = h.wfile.getvalue().partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    fields = {k.strip().lower(): v.strip()
              for k, _, v in (line.partition(":") for line in lines[1:])}
    return int(lines[0].split(" ", 2)[1]), fields, out


def allowed(path: str, who: str = AARON) -> bool:
    return server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=who)


class AtTheDoor(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        scenes = Path(self.files.name) / "remote_scenes.json"
        scenes.write_text(json.dumps([
            {"id": "movie_night", "name": "Movie night", "room": "bedroom", "app": "netflix"},
            {"id": "game_day", "name": "Game day", "room": "living", "app": "youtube"},
        ]))
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "TOKEN", "t" * 32),
                  patch.object(remote_scenes, "FILE", scenes)):
            p.start()
            self.addCleanup(p.stop)


class WhoHeIs(AtTheDoor):
    def test_he_is_a_guest_with_the_remote_and_not_an_owner(self) -> None:
        self.assertEqual(server.sso_role(AARON), server.LIVING_ROOM_REMOTE)
        self.assertIn(server.LIVING_ROOM_REMOTE, server.GUEST_ROLES)
        self.assertEqual(server.sso_role(CHRIS), server.OWNER)

    def test_he_is_confined_to_the_living_room(self) -> None:
        self.assertEqual(server.guest_room(server.LIVING_ROOM_REMOTE), config.LIVING_ROOM)
        self.assertEqual(server.whoami(server.LIVING_ROOM_REMOTE)["room"], config.LIVING_ROOM)

    def test_taking_the_remote_away_leaves_him_the_lights_page(self) -> None:
        """Never an owner. He is on the gate's list, so a name on no guest
        list at all would be given the whole apartment."""
        with patch.object(server, "REMOTE_GUEST_EMAILS", frozenset()):
            self.assertEqual(server.sso_role(AARON), server.LIVING_ROOM_GUEST)
            self.assertFalse(allowed("/living-room/api/actions"))

    def test_the_app_page_is_still_not_his(self) -> None:
        self.assertFalse(server.page_allowed("127.0.0.1", "", proxied=True, sso=AARON))


class ThePageHeGets(AtTheDoor):
    def test_the_remote_opens_fixed_to_the_living_room(self) -> None:
        for path in ("/living-room", "/living-room/", "/living-room/remote"):
            status, _, body = ask(path)
            page = body.decode()
            self.assertEqual(status, 200, path)
            self.assertIn('data-room="living"', page, path)
            self.assertIn('data-lock="living"', page, path)
            self.assertNotIn("__REMOTE_", page, path)

    def test_his_page_holds_no_token(self) -> None:
        _, _, body = ask("/living-room/")
        self.assertIn(b'data-token=""', body)
        self.assertNotIn(server.TOKEN.encode(), body)

    def test_his_page_says_nothing_about_the_bedroom(self) -> None:
        told = []
        with patch.object(server, "_tvos", side_effect=lambda: told.append(1)):
            _, _, body = ask("/living-room/")
        boot = json.loads(body.decode().split('<script id="boot" type="application/json">')[1]
                          .split("</script>")[0])
        self.assertEqual(told, [], "the bedroom TV was asked for its status")
        self.assertNotIn("bedroom", boot)
        self.assertEqual([s["id"] for s in boot["scenes"]], ["game_day"])

    def test_every_address_he_may_have_saved_lands_on_it(self) -> None:
        for path in ("/", "/app", "/remote", "/livingroom"):
            status, fields, _ = ask(path)
            self.assertEqual((status, fields.get("location")), (302, "/living-room/"), path)

    def test_the_owner_page_is_not_locked(self) -> None:
        with patch.object(server, "_tvos", side_effect=RuntimeError("no TV in a test")):
            status, _, body = ask("/living-room/", who=CHRIS)
        self.assertEqual(status, 200)
        self.assertIn(b'data-lock=""', body)

    def test_the_script_locks_the_room_when_the_page_says_so(self) -> None:
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("room = ROOMS[LOCK || key] || ROOMS.bedroom;", js)
        self.assertIn("if (LOCK) return;", js)


class WhatHeReaches(AtTheDoor):
    def test_every_call_the_living_room_remote_makes(self) -> None:
        for path in server.REMOTE_PATHS | server.GUEST_PATHS:
            self.assertTrue(allowed(path), path)

    def test_each_tv_control_in_his_list_is_one_the_gateway_knows(self) -> None:
        for path in server.REMOTE_PATHS:
            if path.startswith(gw.PREFIX + "/"):
                self.assertTrue(gw.remote_path(path, "GET") or gw.remote_path(path, "POST"), path)

    def test_the_living_room_tv_answers_him(self) -> None:
        seen = []

        class Backend:
            def request(self, path, method, body):
                seen.append((path, method))
                return 200, b'{"ok":true}', "application/json", None

        with patch.object(gw.Gateway, "from_file", return_value=Backend()), \
                patch.object(server, "_living_watch", return_value=None), \
                patch.object(server, "_living_tv_follow", return_value=False):
            self.assertEqual(ask("/living-room/api/status")[0], 200)
            self.assertEqual(ask("/living-room/api/actions", body={"actions": [{"type": "home"}]})[0], 200)
        self.assertEqual(seen, [("/living-room/api/status", "GET"), ("/living-room/api/actions", "POST")])

    def test_the_feeder_and_the_tv_power_answer_him(self) -> None:
        with patch.object(server.feeder, "status", return_value={"ok": True, "state": "standby"}), \
                patch.object(server, "_living_tv_state", return_value={"ok": True, "on": True}):
            self.assertEqual(ask("/feeder")[0], 200)
            self.assertEqual(ask("/living-tv")[0], 200)


class WhatHeDoesNotReach(AtTheDoor):
    def test_not_the_bedroom_tv(self) -> None:
        for path in ("/tv", "/tv/lock", "/tv/state", "/tv/show", "/tvos/api/actions",
                     "/tvos/api/status", "/tvos/api/command", "/tvos/api/volume",
                     "/tvos/api/lights/set", "/stage/shot", "/stage/click"):
            self.assertFalse(allowed(path), path)

    def test_not_the_camera_the_money_the_microphone_or_the_settings(self) -> None:
        for path in ("/cam", "/cam/live.mjpg", "/cam/clip", "/finances", "/body", "/ask",
                     "/say", "/listen", "/settings", "/voices", "/inbox", "/conversation",
                     "/device/key", "/device/list", "/keys/press", "/music", "/home"):
            self.assertFalse(allowed(path), path)

    def test_not_what_both_rooms_share(self) -> None:
        for path in ("/wallpapers/layout", "/presets/reorder"):
            self.assertFalse(allowed(path), path)

    def test_a_route_invented_later_is_shut(self) -> None:
        self.assertFalse(allowed("/some/route/invented/later"))
        self.assertFalse(allowed("/living-room/api/display"))

    def test_the_bedroom_tv_refuses_him_through_the_handler(self) -> None:
        ran = []
        with patch.object(server, "_tvos", side_effect=lambda: ran.append(1)):
            self.assertEqual(ask("/tvos/api/actions", body={"actions": [{"type": "home"}]})[0], 401)
            self.assertEqual(ask("/tv", body={"action": "off"})[0], 401)
            self.assertEqual(ask("/tv/lock")[0], 401)
            # The bedroom's own TV page: he is known, and the answer is no.
            self.assertEqual(ask("/tv")[0], 403)
            self.assertEqual(ask("/cam/snap.jpg")[0], 401)
        self.assertEqual(ran, [])


class TheBedroomByAnotherName(AtTheDoor):
    """The routes that take a room some other way than `room`."""

    def test_an_effect_goes_to_the_living_room_whatever_he_asks(self) -> None:
        sent = []
        with patch.object(server, "_fx_send", side_effect=lambda spec, to, wav=None: sent.append(to) or {"ok": True}):
            for to in ("bedroom", "both", "living"):
                self.assertEqual(ask("/fx", body={"kind": "burst", "name": "confetti", "to": to})[0], 200)
        self.assertEqual(sent, ["living", "living", "living"])

    def test_stop_reaches_the_living_room_only(self) -> None:
        stopped = []
        with patch.object(server, "_fx_stop_living", side_effect=lambda: stopped.append("living") or {"ok": True}), \
                patch.object(server, "_fx_stop_bedroom", side_effect=lambda: stopped.append("bedroom") or {"ok": True}):
            self.assertEqual(ask("/fx/stop", body={"to": "both"})[0], 200)
        self.assertEqual(stopped, ["living"])

    def test_the_intercom_talks_to_the_living_room_only(self) -> None:
        heard = []
        with patch.object(server, "_intercom_send",
                          side_effect=lambda pcm, to, voice: heard.append(to) or {"ok": True}):
            for to in ("bedroom", "both"):
                status, _, _ = ask(f"/intercom?to={to}&voice=normal", body=b"\0" * 3200)
                self.assertEqual(status, 200, to)
        self.assertEqual(heard, ["living", "living"])

    def test_he_sees_the_living_rooms_scenes_only(self) -> None:
        status, _, body = ask("/remote/scenes")
        self.assertEqual(status, 200)
        self.assertEqual([s["id"] for s in json.loads(body)["scenes"]], ["game_day"])

    def test_a_bedroom_scene_does_not_run_change_or_go(self) -> None:
        ran = []
        with patch.object(server, "_remote_scene_run", side_effect=lambda b: ran.append(b) or {"ok": True}):
            self.assertEqual(ask("/remote/scenes/run", body={"id": "movie_night"})[0], 400)
            self.assertEqual(ask("/remote/scenes/run", body={"id": "game_day"})[0], 200)
        self.assertEqual([b["id"] for b in ran], ["game_day"])
        self.assertEqual(ask("/remote/scenes/delete", body={"id": "movie_night"})[0], 400)
        self.assertEqual(ask("/remote/scenes/save", body={
            "id": "movie_night", "name": "Mine now", "room": "living", "app": "hulu"})[0], 400)
        # The same id written another way is saved as movie_night too.
        for sneaky in ("Movie Night", "MOVIE-NIGHT", " movie night "):
            self.assertEqual(ask("/remote/scenes/save", body={
                "id": sneaky, "name": "Mine now", "room": "living", "app": "hulu"})[0], 400, sneaky)
        self.assertEqual({s["id"]: s["room"] for s in remote_scenes.load()},
                         {"movie_night": "bedroom", "game_day": "living"})

    def test_a_scene_he_saves_is_the_living_rooms(self) -> None:
        status, _, body = ask("/remote/scenes/save", body={"name": "Late", "room": "bedroom", "app": "hulu"})
        self.assertEqual(status, 200)
        out = json.loads(body)
        self.assertEqual(out["scene"]["room"], "living")
        self.assertTrue(all(s["room"] == "living" for s in out["scenes"]))
        self.assertEqual({s["id"]: s["room"] for s in remote_scenes.load()}["late"], "living")

    def test_a_bedroom_look_is_not_his_to_save_over_or_delete(self) -> None:
        looks = {config.DEFAULT_ROOM: [{"name": "movie"}, {"name": "night"}],
                 config.LIVING_ROOM: [{"name": "living_room_movie"}]}
        with patch.object(server.presets, "all_presets", side_effect=lambda room=None: looks[room]):
            for path, body in (("/presets/delete", {"name": "movie"}),
                               ("/presets/delete", {"name": "no such look"}),
                               ("/presets/save", {"name": "night", "label": "Night"}),
                               ("/presets/save", {"label": "Movie"}),
                               ("/presets/capture", {"name": "movie", "label": "Movie"})):
                with self.assertRaises(ValueError, msg=(path, body)):
                    server._living_only(path, {}, dict(body))
            # His own room's looks pass, and the bedroom TV's settings are dropped.
            for path, body in (("/presets/delete", {"name": "living_room_movie"}),
                               ("/presets/save", {"name": "living_room_movie", "tv": {"input": "mini"}}),
                               ("/presets/capture", {"label": "Reading", "tv": {"input": "mini"}})):
                sent = dict(body)
                server._living_only(path, {}, sent)
                self.assertNotIn("tv", sent, path)

    def test_a_look_he_saves_is_filed_under_the_living_room(self) -> None:
        saved = []
        with patch.object(server.presets, "all_presets", return_value=[]), \
                patch.object(server.presets, "capture",
                             side_effect=lambda label, **kw: saved.append(kw) or {"ok": True}):
            status, _, _ = ask("/presets/capture", body={"label": "Reading", "room": "bedroom"})
        self.assertEqual(status, 200)
        self.assertEqual(saved[0]["room"], config.LIVING_ROOM)

    def test_his_lights_and_looks_are_asked_for_the_living_room(self) -> None:
        asked = []
        with patch.object(server.presets, "all_presets", side_effect=lambda room=None: asked.append(room) or []), \
                patch.object(server.lights, "set_light",
                             side_effect=lambda name, **kw: asked.append((kw["room"], kw["strict"])) or {"ok": True}):
            self.assertEqual(ask("/presets?room=bedroom")[0], 200)
            self.assertEqual(ask("/set", body={"name": "all", "on": False, "room": "bedroom", "strict": False})[0], 200)
        self.assertEqual(asked, [config.LIVING_ROOM, (config.LIVING_ROOM, True)])

    def test_his_screensaver_is_the_living_rooms(self) -> None:
        picked = []
        both = {config.DEFAULT_ROOM: {"id": "a", "saver": "smiski"},
                config.LIVING_ROOM: {"id": "b", "saver": "sky"}}
        with patch.object(server.wallpapers, "gallery", return_value=[]), \
                patch.object(server.wallpapers, "themes", return_value=[]), \
                patch.object(server.wallpapers, "layouts", return_value={}), \
                patch.object(server.wallpapers, "chosen", return_value=both), \
                patch.object(server.wallpapers, "choose",
                             side_effect=lambda room, **kw: picked.append(room) or {"ok": True}):
            status, _, body = ask("/wallpapers")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["rooms"], {config.LIVING_ROOM: both[config.LIVING_ROOM]})
            self.assertEqual(ask("/wallpapers/choose", body={"room": "bedroom", "saver": "sky"})[0], 200)
        self.assertEqual(picked, [config.LIVING_ROOM])

    def test_his_wifi_line_carries_living_room_presses_only(self) -> None:
        ran = []
        with patch.object(server, "_rtc_run", side_effect=lambda room, actions: ran.append(room) or (200, {"ok": True})):
            self.assertEqual(server._rtc_run_living("bedroom", [{"type": "home"}])[0], 403)
            self.assertEqual(server._rtc_run_living("living", [{"type": "home"}])[0], 200)
        self.assertEqual(ran, ["living"])

    def test_his_offer_opens_the_confined_line(self) -> None:
        used, lit = [], []
        with patch.object(server.rtc, "answer",
                          side_effect=lambda sdp, run, lights=None: used.append(run) or lit.append(lights) or "v=0"):
            self.assertEqual(ask("/rtc/offer", body={"sdp": "v=0\r\n"})[0], 200)
            self.assertEqual(ask("/rtc/offer", who=CHRIS, body={"sdp": "v=0\r\n"})[0], 200)
        self.assertEqual(used, [server._rtc_run_living, server._rtc_run])
        # His line's lights (2026-12-18) are the living room's too.
        seen = []
        routes = dict(server.ROUTES["POST"])
        routes["/set"] = lambda q, b: seen.append(dict(b)) or {"ok": True, "results": []}
        with patch.dict(server.ROUTES, {"POST": routes}):
            lit[0]("/set", {"name": "all", "on": False, "room": "bedroom"})
            lit[1]("/set", {"name": "all", "on": False, "room": "bedroom"})
        self.assertEqual(seen[0]["room"], server.config.LIVING_ROOM)
        self.assertEqual(seen[1]["room"], "bedroom")


if __name__ == "__main__":
    unittest.main()


class EverythingOffIsTheOwners(AtTheDoor):
    """The power sheet's master switch and the Play on sheet (2026-12-02)
    reach both rooms, so a guest's page has neither and the door refuses."""

    def test_the_door_refuses_him_everything_off(self) -> None:
        self.assertFalse(allowed("/all-off"))
        self.assertTrue(allowed("/all-off", CHRIS))

    def test_his_page_has_no_master_switch_and_no_play_on(self) -> None:
        code, _, page = ask("/living-room/")
        self.assertEqual(code, 200)
        self.assertNotIn(b'id="all-off"', page)
        self.assertNotIn(b'id="send-sheet"', page)
        code, _, page = ask("/", CHRIS)
        self.assertIn(b'id="all-off"', page)
        self.assertIn(b'id="send-sheet"', page)

    def test_the_page_copy_worker_is_served_fresh(self) -> None:
        code, fields, body = ask("/remote-sw.js")
        self.assertEqual(code, 200)
        self.assertIn("javascript", fields.get("content-type", ""))
        self.assertEqual(fields.get("cache-control"), "no-store")
        self.assertIn(b"remote-v1", body)
