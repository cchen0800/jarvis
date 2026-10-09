"""The phone remote that changes with the TV (Chris, 2026-10-02).

Chris asked for a remote that is "really useful", tailored to what is on the
TV and fast. The review (https://claude.ai/artifact/MV2nQKWTpAm3qxzLtrPrjB)
found the phone could not open an app although both TVs could. These tests
hold the room side of the rebuild: a link pasted on the phone opens on the
TV but never one of the house's own machines, a tap on the phone's picture
of the TV clicks that spot, the bedroom says when its screensaver is up,
scenes run with the same calls the buttons make, and the page carries what
it needs to draw before its first request.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import livingroom_gateway as gw, remote_scenes, tvos
import server
from tests.test_the_tv_os_remote import CHRIS, FakeHands, get, remote


class PastedLinksTests(unittest.TestCase):
    def test_a_public_page_opens_and_a_bare_one_gets_https(self) -> None:
        for raw, want in (("youtu.be/abc", "https://youtu.be/abc"),
                          ("https://www.youtube.com/watch?v=x", "https://www.youtube.com/watch?v=x"),
                          ("  tiktok.com/@a/video/1 ", "https://tiktok.com/@a/video/1"),
                          ("example.com:8080/x", "https://example.com:8080/x"),
                          ("https://8.8.8.8/x", "https://8.8.8.8/x")):
            self.assertEqual(tvos.checked_link(raw), want, raw)

    def test_the_houses_own_machines_and_other_schemes_stay_off(self) -> None:
        """The bedroom's panel runs on the Mini, so a link to 127.0.0.1 would
        open the room's controls with the machine's own trust."""
        for bad in ("http://127.0.0.1:18130/", "localhost:3000", "https://192.168.1.142/",
                    "https://10.0.0.1", "https://[::1]/", "http://0x7f.1/", "http://2130706433/",
                    "https://x.0x7f/", "https://jarvis.local/", "javascript:alert(1)",
                    "mailto:a@b.com", "ftp://x.com", "file:///etc/passwd", "https://u:p@x.com",
                    "", "x" * 2001, None, 5):
            with self.assertRaises(ValueError, msg=repr(bad)):
                tvos.checked_link(bad)

    def test_a_link_opens_like_an_app_and_joins_recent(self) -> None:
        fake = FakeHands(open_=False)
        r = remote(fake)
        out = r.run_all([{"type": "open", "url": "youtube.com/watch?v=abc"}])
        self.assertEqual(out["message"], "Opened YouTube")
        self.assertIn(("show_page", "https://youtube.com/watch?v=abc"), fake.calls)
        self.assertEqual(r.recent.ids[0], "youtube")
        out = r.run_all([{"type": "open", "url": "https://www.nytimes.com/x"}])
        self.assertEqual(out["message"], "Opened nytimes.com")
        self.assertEqual(r.recent.ids, ["youtube"])

    def test_the_living_room_keeps_the_same_rule(self) -> None:
        mjs = (Path(server.config.APP_DIR) / "livingroom" / "server.mjs").read_text()
        self.assertIn("export function checkedLink", mjs)
        self.assertIn("if (action.type==='open') return {type:'open',url:checkedLink(action.url)};", mjs)


class TapThePictureTests(unittest.TestCase):
    def test_a_tap_is_a_share_of_the_screen(self) -> None:
        self.assertEqual(tvos.validate({"type": "click", "x": 0.5, "y": 0.25}),
                         {"type": "click", "button": "left", "x": 0.5, "y": 0.25})
        for bad in ({"type": "click", "x": 1.2, "y": 0.5}, {"type": "click", "x": 0.5},
                    {"type": "click", "x": True, "y": 0.5}, {"type": "click", "x": "0.5", "y": 0.5},
                    {"type": "click", "x": float("nan"), "y": 0.5}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(bad)

    def test_the_pointer_jumps_there_and_clicks(self) -> None:
        fake = FakeHands()
        r = remote(fake)
        r.run_all([{"type": "click", "x": 0.2, "y": 0.75}])
        self.assertIn(("click_at", 0.2, 0.75), fake.calls)
        self.assertIn(("pointer", 0.2, 0.75), fake.calls)
        # The next slide on the pad goes on from that spot.
        self.assertEqual((r.x, r.y), (0.2, 0.75))

    def test_with_no_app_open_the_launcher_takes_the_tap(self) -> None:
        fake = FakeHands(open_=False)
        remote(fake).run_all([{"type": "click", "x": 0.1, "y": 0.9}])
        self.assertIn(("launcher", {"do": "tvos_click", "x": 0.1, "y": 0.9}), fake.calls)

    def test_the_picture_route_sends_a_jpeg_or_says_why_not(self) -> None:
        token = {"Authorization": "Bearer " + server.TOKEN} if server.TOKEN else {}
        with patch.object(server, "_tvos_shot", return_value=(b"\xff\xd8jpeg", "")):
            status, body = get("/tvos/api/shot", headers=token)
        self.assertEqual((status, body), (200, b"\xff\xd8jpeg"))
        with patch.object(server, "_tvos_shot", return_value=(None, "Open an app first.")):
            status, body = get("/tvos/api/shot", headers=token)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "Open an app first.")
        # A stranger on the wifi gets no picture of the TV.
        self.assertEqual(get("/tvos/api/shot", peer="192.168.1.77")[0], 401)

    def test_no_app_means_no_picture_and_no_stage_call(self) -> None:
        with patch.object(server, "_no_panel", return_value={"ok": False}), \
                patch.object(server, "_act") as act:
            jpeg, why = server._tvos_shot()
        self.assertIsNone(jpeg)
        self.assertIn("Open an app first", why)
        act.assert_not_called()

    def test_the_living_room_picture_crosses_the_gateway_and_nothing_else_new(self) -> None:
        self.assertEqual(gw.remote_path("/living-room/api/shot", "GET"), "/api/shot")
        self.assertIsNone(gw.remote_path("/living-room/api/shot", "POST"))
        self.assertIsNone(gw.remote_path("/living-room/json/list", "GET"))


class TheScreensaverFaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = dict(server._TVOS_STANDBY)

    def tearDown(self) -> None:
        server._TVOS_STANDBY.update(self.saved)

    def test_the_tv_page_says_and_the_status_carries_it(self) -> None:
        server._tvos_standby_state({"on": True, "view": "07-skyspace"})
        self.assertEqual(server._tvos_standby_now(), {"on": True, "view": "07-skyspace", "under": None})
        server._tvos_standby_state({"on": True, "view": "../../etc", "under": "<b>"})
        self.assertIsNone(server._tvos_standby_now()["view"])
        self.assertIsNone(server._tvos_standby_now()["under"])
        # Awake, the page says what rests under its home screen, so the
        # phone wears the same picture (Chris, 2026-10-09).
        server._tvos_standby_state({"on": False, "under": "smiski"})
        self.assertEqual(server._tvos_standby_now(), {"on": False, "view": None, "under": "smiski"})
        # A page that stopped talking three minutes ago is not believed.
        server._TVOS_STANDBY["at"] -= server.STANDBY_FRESH_S + 1
        self.assertFalse(server._tvos_standby_now()["on"])

    def test_status_has_a_screensaver_only_with_no_app_open(self) -> None:
        fake = FakeHands(open_=False)
        hands = fake.hands()
        hands.standby = lambda: {"on": True, "view": "flow"}
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))
        self.assertEqual(r.status()["ambient"], {"sleeping": True, "view": "flow"})
        hands.standby = lambda: {"on": False, "view": None, "under": "74-cloud-door"}
        self.assertEqual(r.status()["ambient"], {"sleeping": False, "view": None, "under": "74-cloud-door"})
        fake.state = {"open": True, "src": "https://www.netflix.com/browse", "title": ""}
        self.assertNotIn("ambient", r.status())

    def test_home_from_the_phone_lifts_the_screensaver(self) -> None:
        fake = FakeHands(open_=False)
        hands = fake.hands()
        hands.standby = lambda: {"on": True}
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))
        r.run_all([{"type": "home"}])
        self.assertIn(("launcher", {"do": "tvos_key", "key": "escape"}), fake.calls)

    def test_the_route_takes_the_report(self) -> None:
        self.assertEqual(server.ROUTES["POST"]["/tvos/api/standby/state"]({}, {"on": False}), {"ok": True})
        os_js = (Path(server.config.APP_DIR) / "tvos" / "os.js").read_text()
        self.assertIn("api('/standby/state'", os_js)


class ScenesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file = Path(tempfile.mkdtemp()) / "scenes.json"
        self.patch = patch.object(remote_scenes, "FILE", self.file)
        self.patch.start()
        # The functions took FILE as a default when they were defined.
        self.save = lambda row: remote_scenes.save(row, self.file)
        self.load = lambda: remote_scenes.load(self.file)

    def tearDown(self) -> None:
        self.patch.stop()

    def test_a_scene_is_a_look_an_app_and_a_sleep_timer(self) -> None:
        out = self.save({"name": "Movie night", "room": "bedroom", "look": "movie",
                         "app": "netflix", "sleep": 120})
        self.assertEqual(out["scene"], {"id": "movie_night", "name": "Movie night", "room": "bedroom",
                                        "look": "movie", "app": "netflix", "resume": True, "sleep": 120})
        self.assertEqual([s["id"] for s in self.load()], ["movie_night"])
        # The same name replaces it rather than adding a twin.
        self.save({"name": "Movie night", "room": "bedroom", "app": "hulu", "resume": False})
        self.assertEqual(self.load()[0]["app"], "hulu")
        self.assertIs(self.load()[0]["resume"], False)
        # The same name in the other room is a scene of its own, and saving
        # it again replaces that one, not the bedroom's.
        for app in ("netflix", "youtube"):
            self.save({"name": "Movie night", "room": "living", "app": app})
        self.assertEqual([(s["id"], s["room"], s["app"]) for s in self.load()],
                         [("movie_night", "bedroom", "hulu"), ("movie_night_2", "living", "youtube")])
        remote_scenes.delete("movie_night", self.file)
        remote_scenes.delete("movie_night_2", self.file)
        self.assertEqual(self.load(), [])

    def test_bad_scenes_say_what_to_fix(self) -> None:
        for bad, words in (({"room": "bedroom", "app": "netflix"}, "name"),
                           ({"name": "X", "room": "garage", "app": "netflix"}, "bedroom or the living room"),
                           ({"name": "X", "room": "bedroom", "app": "https://evil"}, "app from the list"),
                           ({"name": "X", "room": "bedroom", "look": "Movie Night!"}, "look from the list"),
                           ({"name": "X", "room": "living", "sleep": 30}, "Only the bedroom"),
                           ({"name": "X", "room": "bedroom", "sleep": 7}, "Sleep in"),
                           ({"name": "X", "room": "bedroom"}, "needs a look")):
            with self.assertRaises(ValueError) as caught:
                self.save(bad)
            self.assertIn(words, str(caught.exception))

    def test_there_is_a_limit(self) -> None:
        for i in range(remote_scenes.MAX):
            self.save({"name": f"S{i}", "room": "bedroom", "app": "netflix"})
        with self.assertRaises(ValueError):
            self.save({"name": "One more", "room": "bedroom", "app": "netflix"})

    def test_running_a_bedroom_scene_uses_the_buttons_own_calls(self) -> None:
        self.save({"name": "Movie night", "room": "bedroom", "look": "movie", "app": "netflix", "sleep": 120})
        runs = []
        fake_remote = type("R", (), {"run_all": lambda self, a, via="": runs.append(a) or {"ok": True}})()
        with patch.object(server.presets, "apply", return_value={"ok": True}) as look, \
                patch.object(server, "_tvos", return_value=fake_remote):
            out = server._remote_scene_run({"id": "movie_night"})
        self.assertEqual(out, {"ok": True, "message": "Movie night is on", "room": "bedroom"})
        look.assert_called_once_with("movie", room="bedroom")
        self.assertEqual(runs, [[{"type": "launch", "service": "netflix", "resume": True}],
                                [{"type": "sleep", "minutes": 120}]])

    def test_a_living_room_scene_goes_through_the_gateway(self) -> None:
        self.save({"name": "Game", "room": "living", "app": "espn", "resume": False})
        sent = []

        class Gate:
            def request(self, path, method, body):
                sent.append((path, method, json.loads(body)))
                return 200, b'{"ok":true,"message":"Opened ESPN website"}', "application/json", None
        with patch.object(gw.Gateway, "from_file", return_value=Gate()):
            out = server._remote_scene_run({"id": "game"})
        self.assertTrue(out["ok"])
        self.assertEqual(sent, [("/living-room/api/actions", "POST",
                                 {"actions": [{"type": "launch", "service": "espn"}]})])

    def test_a_part_that_fails_is_named_and_the_rest_still_run(self) -> None:
        self.save({"name": "Late", "room": "bedroom", "look": "night", "app": "youtube"})
        fake_remote = type("R", (), {"run_all": lambda self, a, via="": {"ok": False, "error": "the TV is locked"}})()
        with patch.object(server.presets, "apply", return_value={"ok": True}), \
                patch.object(server, "_tvos", return_value=fake_remote):
            out = server._remote_scene_run({"id": "late"})
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "Late: the TV is locked.")
        with self.assertRaises(ValueError):
            server._remote_scene_run({"id": "gone"})

    def test_a_guest_never_reaches_the_scenes(self) -> None:
        for path in ("/remote/scenes", "/remote/scenes/run", "/remote/scenes/save"):
            self.assertNotIn(path, server.allowed_paths(server.LIVING_ROOM_GUEST))


class ThePageCarriesWhatItNeedsTests(unittest.TestCase):
    def test_apps_status_and_scenes_ride_in_the_page(self) -> None:
        door = {"X-Forwarded-For": "203.0.113.9", "X-Auth-Request-Email": CHRIS}
        with patch.object(server, "sso_emails", return_value=frozenset({CHRIS})):
            status, body = get("/", headers=door)
        page = body.decode()
        self.assertEqual(status, 200)
        start = page.index('<script id="boot" type="application/json">') + len('<script id="boot" type="application/json">')
        boot = json.loads(page[start:page.index("</script>", start)])
        self.assertEqual(len(boot["apps"]), len(tvos.APPS))
        # How a tile looks, never where it goes.
        self.assertNotIn("url", boot["apps"][0])
        self.assertIn("bedroom", boot)
        self.assertIn("scenes", boot)

    def test_nothing_in_it_can_close_the_script_early(self) -> None:
        with patch.object(remote_scenes, "load", return_value=[{"name": "</script><b>"}]):
            text = server._remote_boot()
        self.assertNotIn("</", text)
        self.assertEqual(json.loads(text)["scenes"][0]["name"], "</script><b>")


class MusicAndFullScreenTests(unittest.TestCase):
    def test_the_new_buttons_are_known_in_both_rooms(self) -> None:
        mjs = (Path(server.config.APP_DIR) / "livingroom" / "server.mjs").read_text()
        for verb in ("previous", "exit_fullscreen", "like", "shuffle"):
            self.assertEqual(tvos.validate({"type": "media", "verb": verb}), {"type": "media", "verb": verb})
            self.assertIn(verb, server.MEDIA_VERBS)
            self.assertIn(f"'{verb}'", mjs)

    def test_the_card_reads_the_song_and_the_full_screen(self) -> None:
        row = tvos._media_row({"found": True, "kind": "music", "title": "Song", "artist": "Band",
                               "liked": True, "shuffle": False, "fullscreen": False, "previous": True})
        self.assertEqual((row["kind"], row["artist"], row["liked"], row["previous"]), ("music", "Band", True, True))
        self.assertTrue(tvos._media_row({"found": True, "fullscreen": True})["fullscreen"])
        self.assertEqual(tvos._media_row({"found": True})["kind"], "video")


if __name__ == "__main__":
    unittest.main()
