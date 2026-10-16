"""One phone remote for both rooms (web/remote.html).

Chris, 2026-10-01: "now build it in the real remotes". The remote is one page
this Mini serves for both rooms: /remote opens on the bedroom, /living-room/
on the living room, and the room picker at its top switches between them.

These tests hold the parts that break without anyone noticing: who may load
the page, that its open files carry no secret, that the phone names the
living room's pictures exactly the way that TV does, and that "lights off"
typed in the bedroom reaches the bedroom's lights rather than a refusal.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, tvos, wallpapers

CHRIS = "chris@example.com"
AARON = "aaronmhung@gmail.com"


# Aaron held the lights-only role until 2026-10-06, when Chris gave him the
# living room remote (tests/test_aaron_has_the_living_room_remote.py). The
# lights-only role is what he falls back to if the remote is taken away, and
# what the next guest gets, so the guest in these tests is Aaron with the remote taken away.
_no_remote = patch.object(server, "REMOTE_GUEST_EMAILS", frozenset())


def setUpModule() -> None:
    _no_remote.start()


def tearDownModule() -> None:
    _no_remote.stop()


class Sink(io.BytesIO):
    def close(self) -> None:  # keep the bytes readable after the reply
        pass


def request(path: str, peer: str = "127.0.0.1", headers: dict | None = None) -> tuple[int, dict, bytes]:
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(b"")
    h.request_version = "HTTP/1.1"
    h.requestline = f"GET {path} HTTP/1.1"
    h.command = "GET"
    h.path = path
    h.headers = dict(headers or {})
    h.client_address = (peer, 5555)
    h.close_connection = False
    h.server = None
    h._handle("GET")
    raw = h.wfile.getvalue()
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split(" ", 2)[1])
    fields = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
    return status, fields, body


class ThePageTests(unittest.TestCase):
    def setUp(self) -> None:
        who = patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON}))
        who.start()
        self.addCleanup(who.stop)

    def test_the_bedroom_address_opens_the_bedroom(self) -> None:
        status, _, body = request("/remote")
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('data-room="bedroom"', page)
        self.assertIn('src="/remote.js?v=' + server._remote_version() + '"', page)
        self.assertNotIn("__REMOTE_", page)
        self.assertNotIn("__TOKEN__", page)

    def test_the_living_room_address_opens_the_same_page_on_the_living_room(self) -> None:
        for path in ("/living-room", "/living-room/", "/living-room/remote"):
            status, _, body = request(path)
            self.assertEqual(status, 200, path)
            self.assertIn('data-room="living"', body.decode(), path)
            self.assertIn('data-panel="tj"', body.decode(), path)

    def test_the_owner_gets_it_through_the_door_and_a_guest_does_not(self) -> None:
        door = {"X-Forwarded-For": "203.0.113.5"}
        self.assertEqual(request("/living-room/", headers={**door, "X-Auth-Request-Email": CHRIS})[0], 200)
        for who in (AARON, "stranger@example.com", ""):
            for path in ("/living-room/", "/remote"):
                status, _, body = request(path, headers={**door, "X-Auth-Request-Email": who})
                self.assertNotEqual(status, 200, (who, path))
                if server.TOKEN:
                    self.assertNotIn(server.TOKEN.encode(), body)

    def test_a_stranger_on_the_wifi_gets_no_page(self) -> None:
        for path in ("/remote", "/living-room/"):
            self.assertNotEqual(request(path, peer="192.168.1.77")[0], 200, path)

    def test_the_script_and_style_are_open_and_hold_no_secret(self) -> None:
        for path in server.REMOTE_ASSETS:
            status, fields, body = request(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
            self.assertEqual(fields["cache-control"], "no-store", path)
            if server.TOKEN:
                self.assertNotIn(server.TOKEN.encode(), body)
            status, fields, _ = request(path + "?v=" + server._remote_version(), peer="192.168.1.77")
            self.assertIn("immutable", fields["cache-control"], path)

    def test_the_old_remote_files_are_gone(self) -> None:
        for name in ("remote.html", "tj.js", "tj.css"):
            self.assertFalse((config.APP_DIR / "tvos" / name).exists(), name)


class TheBedroomTakesLightsOffTests(unittest.TestCase):
    """The words people type, not only the remote's own hint. The night build
    read "lights off" and "lamp 30%"; these are the phrasings it missed."""

    INVENTORY = [{"name": "Bedroom bulb"}, {"name": "Chris Light Bars"}, {"name": "RGBIC TV Backlight"}]

    def test_typed_light_requests_are_read(self) -> None:
        cases = {
            "Jarvis, turn on the lights.": {"name": "all", "on": True},
            "switch the bedroom lights off": {"name": "all", "on": False},
            "turn off all the lights": {"name": "all", "on": False},
            "dim the lights to 30%": {"name": "all", "on": True, "brightness": 30},
            "set all the lights to 5 percent": {"name": "all", "on": True, "brightness": 5},
            "turn off the lamp": {"name": "Bedroom bulb", "on": False},
        }
        for text, want in cases.items():
            self.assertEqual(tvos.light_command(text), {"set": want}, text)
        for text in ("open hulu", "lights", "turn off the tv", "dim the lights to 0",
                     "dim the lights to 300", "", None, "x" * 600):
            self.assertIsNone(tvos.light_command(text), text)

    def test_lights_off_goes_to_the_bedroom_lights_not_the_tv(self) -> None:
        remote = MagicMock()
        with patch.object(server.lights, "inventory", return_value=self.INVENTORY), \
                patch.object(server.lights, "set_light", return_value={"ok": True, "results": []}) as set_light, \
                patch.object(server.scenes, "list_scenes", return_value=[]), \
                patch.object(server, "_tvos", return_value=remote):
            out = server._tvos_command("Turn off the lights")
        self.assertEqual(out, {"ok": True, "message": "All off"})
        self.assertEqual(set_light.call_args.args, ("all",))
        self.assertEqual(set_light.call_args.kwargs, {"room": config.DEFAULT_ROOM, "strict": True, "on": False})
        remote.run_all.assert_not_called()

    def test_a_light_that_does_not_answer_is_said(self) -> None:
        with patch.object(server.lights, "inventory", return_value=self.INVENTORY), \
                patch.object(server.lights, "set_light", return_value={"ok": False, "error": "Bedroom bulb is offline"}), \
                patch.object(server.scenes, "list_scenes", return_value=[]), \
                patch.object(server, "_tvos", return_value=MagicMock()):
            out = server._tvos_command("dim the lights to 40")
        self.assertFalse(out["ok"])
        self.assertIn("did not take", out["error"])

    def test_anything_else_still_goes_to_the_tv(self) -> None:
        remote = MagicMock()
        remote.run_all.return_value = {"ok": True, "message": "Opened Hulu"}
        with patch.object(server, "_tvos", return_value=remote), \
                patch.object(server.lights, "set_light") as set_light:
            self.assertEqual(server._tvos_command("open hulu")["message"], "Opened Hulu")
        remote.run_all.assert_called_once_with([{"type": "launch", "service": "hulu"}], via="words")
        set_light.assert_not_called()


class TheNightBuildsButtonsStayTests(unittest.TestCase):
    """The night build (2026-10-01) added back 10 s, forward 10 s, a sleep
    timer and light sync to the old remote. The new remote keeps every one,
    and each sends something the room accepts."""

    def setUp(self) -> None:
        self.page = (config.APP_DIR / "web" / "remote.html").read_text()

    def test_the_seek_keys_are_keys_the_bedroom_takes(self) -> None:
        # Since 2026-10-02 they are the Video face's back and forward, which
        # move the video itself (tvos/media.js) in both rooms.
        for verb in ("back", "forward"):
            self.assertIn(f'data-media-press="{verb}"', self.page)
            self.assertEqual(tvos.validate({"type": "media", "verb": verb})["verb"], verb)
        p3 = (config.APP_DIR / "livingroom" / "server.mjs").read_text()
        self.assertRegex(p3, r"MEDIA_VERBS\s*=\s*\[[^\]]*'back'[^\]]*'forward'")

    def test_every_sleep_button_is_a_time_the_bedroom_takes(self) -> None:
        minutes = [int(m) for m in re.findall(r'data-sleep="(\d+)"', self.page)]
        self.assertEqual(minutes, [0, 30, 60, 90, 120])
        for m in minutes:
            self.assertEqual(tvos.validate({"type": "sleep", "minutes": m}), {"type": "sleep", "minutes": m})
        # The row shows in the bedroom when its TV app has the feature. Since
        # 2026-10-04 the living room has the same row for its own TV, so the
        # sheet decides (paintTvSheet) and not a data-needs mark.
        script = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("features().has('sleep')", script)
        self.assertIn("sleep", tvos.FEATURES)
        self.assertGreaterEqual(server.LIVING_SLEEP_MAX, max(minutes))

    def test_light_sync_is_offered_in_either_room(self) -> None:
        # Not inside a block that only one room shows.
        self.assertEqual(tvos.validate({"type": "lightsync"}), {"type": "lightsync"})
        button = self.page.index('data-go="lightsync"')
        opened = self.page.rfind("<div data-only=", 0, button)
        self.assertGreater(self.page.rfind("</div>", 0, button), opened)


def _bridge():
    path = config.APP_DIR / "livingroom" / "bridge" / "lights_bridge.py"
    spec = importlib.util.spec_from_file_location("lights_bridge_for_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TheRoomsPicturesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        pool = [{"src": f"https://www.bing.com/th?id=OHR.Place{i}_EN-US{i}_UHD.jpg", "title": f"Photo {i}",
                 "credit": f"Place {i}, somewhere", "from": "bing"} for i in range(40)]
        pool += [{"src": "https://w.wallhaven.cc/full/ab/wallhaven-ab12cd.png", "title": "night city neon",
                  "credit": "night city neon", "from": "wallhaven"},
                 {"src": "https://evil.example/x.jpg", "title": "no", "from": "bing"},
                 {"src": "http://w.wallhaven.cc/full/zz/wallhaven-zz99zz.jpg", "from": "wallhaven"}]
        self.file = self.dir / "apps" / "homectl" / "var" / "wallpapers.json"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(json.dumps({"pool": pool, "at": 0}))
        for p in (patch.object(wallpapers, "FILE", self.file),
                  patch.object(wallpapers, "CHOICES_FILE", self.dir / "room_wallpapers.json")):
            p.start()
            self.addCleanup(p.stop)

    def test_the_phone_names_and_orders_pictures_like_the_living_room_tv(self) -> None:
        # The TV's list comes from the P3's helper on this Mini; the TV picks
        # its every-3-minutes picture by place in that list.
        def no_call(*args, **kwargs):
            raise OSError("no room in a test")
        with patch.object(Path, "home", return_value=self.dir):
            tv = _bridge().ambient(no_call)["wallpapers"]
        mine = wallpapers.gallery()
        self.assertEqual([(w["id"], w["from"]) for w in mine], [(w["id"], w["from"]) for w in tv])
        self.assertEqual(mine[0]["id"], hashlib.sha256(mine[0]["src"].encode()).hexdigest()[:16])
        self.assertEqual(mine[0]["title"], "Photo 39")
        # The newest 32 Bing rows, less the bad address among them: the TV
        # drops it after taking its 32, so the phone must too.
        self.assertEqual(sum(w["from"] == "bing" for w in mine), 31)

    def test_the_phone_gets_the_tall_cut_and_small_previews(self) -> None:
        bing = wallpapers.gallery()[0]
        self.assertTrue(bing["phone"].endswith("_1080x1920.jpg"))
        self.assertIn("w=240&h=426", bing["thumb"])
        art = next(w for w in wallpapers.gallery() if w["from"] == "wallhaven")
        self.assertEqual(art["phone"], art["src"])
        self.assertEqual(art["thumb"], "https://th.wallhaven.cc/lg/ab/ab12cd.jpg")
        self.assertEqual(art["sample"], "https://th.wallhaven.cc/small/ab/ab12cd.jpg")
        self.assertIn("th.wallhaven.cc", server.PHOTO_HOSTS)

    def test_a_strange_address_is_left_out(self) -> None:
        srcs = {w["src"] for w in wallpapers.gallery()}
        self.assertNotIn("https://evil.example/x.jpg", srcs)
        self.assertFalse(any(s.startswith("http:") for s in srcs))

    def test_each_room_keeps_its_own_picture(self) -> None:
        self.assertEqual(wallpapers.chosen()["bedroom"],
                         {"id": None, "source": "bing", "rotate": False, "saver": "smiski", "at": 0.0})
        pick = wallpapers.gallery()[3]["id"]
        out = wallpapers.choose("living room", wallpaper=pick)
        self.assertEqual((out["ok"], out["room"], out["id"]), (True, "living room", pick))
        self.assertEqual(wallpapers.chosen()["living room"]["id"], pick)
        self.assertIsNone(wallpapers.chosen()["bedroom"]["id"])

    def test_changing_pictures_and_a_pinned_one(self) -> None:
        wallpapers.choose("bedroom", source="wallhaven", rotate=True)
        got = wallpapers.chosen()["bedroom"]
        self.assertEqual((got["source"], got["rotate"]), ("wallhaven", True))
        pick = wallpapers.gallery()[0]
        wallpapers.choose("bedroom", wallpaper=pick["id"])
        got = wallpapers.chosen()["bedroom"]
        self.assertEqual((got["id"], got["source"], got["rotate"]), (pick["id"], "bing", False))

    def test_only_a_picture_from_the_gallery_is_taken(self) -> None:
        with self.assertRaises(ValueError):
            wallpapers.choose("bedroom", wallpaper="0" * 16)
        with self.assertRaises(ValueError):
            wallpapers.choose("bedroom", source="anywhere")
        self.assertFalse((self.dir / "room_wallpapers.json").exists())

    # The bedroom TV follows the phone (2026-10-01): its screensaver's photo
    # scene shows what the phone shows, by the phone's own rule.
    def test_the_bedroom_tv_keeps_its_own_turns_until_the_phone_picks(self) -> None:
        self.assertIsNone(wallpapers.screensaver("bedroom"))

    def test_a_picked_picture_is_held_up_on_the_tv(self) -> None:
        art = next(w for w in wallpapers.gallery() if w["from"] == "wallhaven")
        wallpapers.choose("bedroom", source="bing")      # the phone showed Bing photos
        wallpapers.choose("bedroom", wallpaper=art["id"])
        got = wallpapers.screensaver("bedroom")
        self.assertEqual(got["pick"], {"scene": "photos", "photo": art["src"]})
        self.assertEqual({p["from"] for p in got["photos"]}, {"wallhaven"})
        self.assertIn(art["src"], [p["src"] for p in got["photos"]])

    def test_changing_pictures_take_turns_in_the_phones_order(self) -> None:
        wallpapers.choose("bedroom", source="bing", rotate=True)
        got = wallpapers.screensaver("bedroom")
        self.assertEqual(got["pick"], {"scene": "photos"})
        # The phone takes pool("bing")[now // 3 min % len] (web/remote.js);
        # the TV takes the same place in this list (tvos/standby.js).
        phone = [w["src"] for w in wallpapers.gallery() if w["from"] == "bing"]
        self.assertEqual([p["src"] for p in got["photos"]], phone)

    def test_stopping_the_turns_without_a_pick_holds_the_newest(self) -> None:
        wallpapers.choose("bedroom", source="bing", rotate=False)
        newest = next(w for w in wallpapers.gallery() if w["from"] == "bing")
        self.assertEqual(wallpapers.screensaver("bedroom")["pick"],
                         {"scene": "photos", "photo": newest["src"]})

    def test_a_living_room_pick_leaves_the_bedroom_alone(self) -> None:
        wallpapers.choose("living room", wallpaper=wallpapers.gallery()[0]["id"])
        self.assertIsNone(wallpapers.screensaver("bedroom"))

    def test_the_bedroom_screensaver_data_carries_the_pick(self) -> None:
        quiet = (patch.object(server.spotify, "current", return_value=None),
                 patch.object(server, "_tvos_headlines", return_value={"ok": True, "headlines": []}))
        for p in quiet:
            p.start()
            self.addCleanup(p.stop)
        self.assertNotIn("pick", server._tvos_standby())
        wallpapers.choose("bedroom", source="wallhaven", rotate=True)
        out = server._tvos_standby()
        self.assertEqual(out["pick"], {"scene": "photos"})
        self.assertEqual({p["from"] for p in out["photos"]}, {"wallhaven"})

    # Chris, 2026-10-03: "choose from all the different themes and wall
    # papers, including the smiski ones", on the Settings page.
    # Since 2026-10-05 the living themes (51 onward) come after the fifty.
    # Chris, 2026-10-06: "reorder the themes from Newest first". A new theme
    # goes at the end of themes.js, so the last row comes first, on the phone
    # and on the TV (tvos/standby.js reads the list the same way). Not the
    # highest number: 51 to 63 came after 98, and he did not find them.
    def test_the_phone_lists_the_themes_the_tv_has_newest_first(self) -> None:
        rows = wallpapers.themes()
        self.assertGreaterEqual(len(rows), 50)
        ids = [r["id"] for r in rows]
        text = wallpapers.THEMES_FILE.read_text()
        made = [r["id"] for r in json.loads(text[text.index("["):text.rindex("]") + 1]) if r["id"] != "00-example"]
        self.assertEqual(ids, made[::-1])
        self.assertLess(ids.index("63-paper-layers"), ids.index("98-summer-window"), "the newest theme is the first tile")
        self.assertEqual(ids[-1], "01-molten-chrome")
        moon = next(r for r in rows if r["id"] == "12-moon-sea")
        self.assertEqual((moon["name"], moon["group"]), ("Moon sea", "Nature"))
        self.assertTrue(moon["pitch"], "the Themes page says what a theme is")
        tv = (wallpapers.THEMES_FILE.parent.parent.parent / "tvos" / "standby.js").read_text()
        self.assertIn("map(t=>({id:t.id,name:String(t.name||t.id)})).reverse()", tv, "the TV steps through them in the phone's order")
        self.assertNotIn("00-example", [r["id"] for r in rows])
        for r in rows:
            self.assertTrue((wallpapers.THEMES_FILE.parent / f"{r['id']}.html").is_file(), r["id"])
            self.assertTrue((wallpapers.THEMES_FILE.parent / "thumbs" / f"{r['id']}.jpg").is_file(), r["id"])

    def test_a_theme_or_a_smiski_clip_becomes_the_rooms_screensaver(self) -> None:
        for saver in ("12-moon-sea", "smiski-night", "aurora", "smiski"):
            out = wallpapers.choose("bedroom", saver=saver)
            self.assertEqual(out["saver"], saver)
            self.assertEqual(wallpapers.chosen()["bedroom"]["saver"], saver)
            self.assertEqual(wallpapers.screensaver("bedroom")["pick"]["scene"], saver)
        self.assertEqual(wallpapers.chosen()["living room"]["saver"], "smiski")
        for bad in ("99-not-a-theme", "00-example", "../server", "music", ""):
            with self.assertRaises(ValueError):
                wallpapers.choose("bedroom", saver=bad)
        self.assertEqual(wallpapers.chosen()["bedroom"]["saver"], "smiski")

    def test_a_theme_keeps_the_rooms_picture_behind_the_apps(self) -> None:
        pick = wallpapers.gallery()[2]
        wallpapers.choose("bedroom", wallpaper=pick["id"])
        self.assertEqual(wallpapers.chosen()["bedroom"]["saver"], "photos")
        wallpapers.choose("bedroom", saver="07-skyspace")
        got = wallpapers.screensaver("bedroom")
        # The home screen wears pick.photo; the screensaver shows pick.scene.
        self.assertEqual(got["pick"], {"scene": "07-skyspace", "photo": pick["src"]})
        self.assertEqual(wallpapers.chosen()["bedroom"]["id"], pick["id"])
        # A picture picked again, or the changing pictures, is the photo scene.
        wallpapers.choose("bedroom", source="bing", rotate=True)
        self.assertEqual(wallpapers.screensaver("bedroom")["pick"], {"scene": "photos"})

    def test_a_choice_saved_before_there_were_screensavers_is_smiski(self) -> None:
        # The Mini's file from before 2026-10-03 has a picture and no saver.
        pick = wallpapers.gallery()[0]
        wallpapers.CHOICES_FILE.write_text(json.dumps(
            {"bedroom": {"id": pick["id"], "source": "bing", "rotate": False, "at": 5.0}}))
        self.assertEqual(wallpapers.chosen()["bedroom"]["saver"], "smiski")
        self.assertEqual(wallpapers.screensaver("bedroom")["pick"], {"scene": "smiski", "photo": pick["src"]})

    def test_a_screensaver_with_no_pictures_fetched_yet_still_shows(self) -> None:
        wallpapers.choose("bedroom", saver="41-first-light")
        self.file.write_text(json.dumps({"pool": [], "at": 0}))
        self.assertEqual(wallpapers.screensaver("bedroom"), {"pick": {"scene": "41-first-light"}})

    def test_a_guest_cannot_read_or_pick_pictures(self) -> None:
        with patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})):
            for path in ("/wallpapers", "/wallpapers/choose", "/wallpapers/layout"):
                self.assertFalse(server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=AARON), path)
                self.assertTrue(server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=CHRIS), path)


if __name__ == "__main__":
    unittest.main()
