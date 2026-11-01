import base64
import json
import os
import subprocess
import sys
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile

spec = importlib.util.spec_from_file_location("bridge", Path(__file__).parents[1] / "bridge/lights_bridge.py")
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class ScopedBridge(unittest.TestCase):
    def test_original_command_is_data_and_never_a_shell(self):
        helper = str(Path(__file__).parents[1] / "bridge/lights_bridge.py")
        for original in ("whoami", "lights:not-base64", "lights:" + base64.b64encode(b'{"action":"set","room":"bedroom","on":false}').decode()):
            env = dict(os.environ, SSH_ORIGINAL_COMMAND=original)
            run = subprocess.run([sys.executable, helper], env=env, capture_output=True, text=True, timeout=3)
            self.assertFalse(json.loads(run.stdout)["ok"])

    def test_scope_cannot_be_overridden(self):
        for body in ({"action": "shell"}, {"action": "snapshot", "room": "bedroom"},
                     {"action": "set", "room": "everywhere", "on": False},
                     {"action": "set", "name": "Bedroom bulb", "on": False},
                     {"action": "set", "on": 1}, {"action": "set", "brightness": True}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_only_the_fixed_room_reaches_the_server(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": True}
        result = bridge.handle({"action": "set", "name": "all", "on": False}, call)
        self.assertTrue(result["ok"])
        self.assertEqual(seen, [("/set", {"name": "all", "on": False, "room": "living room", "strict": True})])

    def test_reads_discard_bedroom_and_private_fields(self):
        result = bridge.handle({"action": "snapshot"}, lambda path, body: {
            "screen": "private", "lights": [
                {"name": "Bedroom bulb", "room": "bedroom", "on": True},
                {"name": "Living room lamp", "room": "living room", "on": True, "id": "private"}]})
        self.assertEqual(result.pop("theme_names"), list(bridge.THEME_NAMES))
        self.assertEqual(result, {"ok": True, "scene": None, "lamps": [], "themes": [],
                                  "lights": [{"name": "Living room lamp", "room": "living room", "on": True}]})

    # The Lamps menu on the TV (Chris, 2026-10-11): the two floor lamps hold
    # three colour bulbs each, and the menu sets any of the six.

    def test_the_six_lamp_bulbs_ride_in_a_list_of_their_own(self):
        bulb = lambda name, **more: dict({"name": name, "room": "living room", "group": name.rsplit(" ", 1)[0],
                                          "on": True, "brightness": 70, "id": "private", "matter": {"node": 3}}, **more)
        result = bridge.handle({"action": "snapshot"}, lambda path, body: {"lights": [
            bulb("Right lamp bottom", color_temp=2700), bulb("Left lamp top", color="7a35ff"),
            {"name": "Left lamp middle", "room": "bedroom", "on": True},
            {"name": "Living room lamp", "room": "living room", "on": True}]})
        self.assertEqual([light["name"] for light in result["lights"]], ["Living room lamp"],
                         "the home row still shows the room's three lights, not nine")
        self.assertEqual(result["lamps"], [
            {"name": "Left lamp top", "group": "Left lamp", "on": True, "brightness": 70, "color": "7a35ff"},
            {"name": "Right lamp bottom", "group": "Right lamp", "on": True, "brightness": 70, "color_temp": 2700}])
        self.assertNotIn("private", json.dumps(result))

    def test_a_lamp_name_is_one_of_a_closed_list(self):
        self.assertEqual(bridge.validate({"action": "set", "name": "lamp top", "color": "FF3D7A"}),
                         {"color": "FF3D7A", "name": "lamp top", "room": "living room", "strict": True})
        self.assertEqual(bridge.validate({"action": "set", "names": ["Left lamp top", "Right lamp bottom"], "on": False}),
                         {"on": False, "names": ["Left lamp top", "Right lamp bottom"], "room": "living room", "strict": True})
        for body in ({"action": "set", "names": [], "on": True},
                     {"action": "set", "names": "Left lamp top", "on": True},
                     {"action": "set", "names": ["Left lamp top", "Left lamp top"], "on": True},
                     {"action": "set", "names": ["Left lamp top", "Bedroom bulb"], "on": True},
                     {"action": "set", "names": ["Left lamp top", "Living room lamp"], "on": True},
                     {"action": "set", "names": [["Left lamp top"]], "on": True},
                     {"action": "set", "names": ["Left lamp top"], "name": "all", "on": True},
                     {"action": "set", "names": ["Left lamp top"]},
                     {"action": "set", "names": ["Left lamp top"], "room": "bedroom", "on": True},
                     {"action": "set", "name": "lamp side", "on": True}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_bulbs_picked_one_by_one_are_set_side_by_side(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": body["name"] != "Right lamp top"}
        picked = ["Left lamp top", "Right lamp bottom"]
        self.assertTrue(bridge.handle({"action": "set", "names": picked, "brightness": 40}, call)["ok"])
        self.assertEqual(sorted(seen, key=lambda s: s[1]["name"]), [
            ("/set", {"brightness": 40, "name": name, "room": "living room", "strict": True}) for name in picked])
        self.assertFalse(bridge.handle({"action": "set", "names": ["Left lamp top", "Right lamp top"], "on": True}, call)["ok"],
                         "one bulb that says no is not a yes")

    def test_a_gradient_is_for_a_lamp_and_only_colours_or_whites(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": True}
        self.assertTrue(bridge.handle({"action": "gradient", "name": "the lamps", "stops": ["1E5BFF", "5cc8ff", "2700k"]}, call)["ok"])
        self.assertEqual(seen, [("/set", {"name": "the lamps", "gradient": ["1e5bff", "5cc8ff", "2700k"],
                                          "room": "living room", "strict": True})])
        for body in ({"action": "gradient", "name": "Left lamp top", "stops": ["ff0000"]},
                     {"action": "gradient", "name": "all", "stops": ["ff0000"]},
                     {"action": "gradient", "name": "Left lamp", "stops": []},
                     {"action": "gradient", "name": "Left lamp", "stops": ["ff0000"] * 4},
                     {"action": "gradient", "name": "Left lamp", "stops": ["red"]},
                     {"action": "gradient", "name": "Left lamp", "stops": ["99999k"]},
                     {"action": "gradient", "name": "Left lamp", "stops": [255]},
                     {"action": "gradient", "name": "Left lamp", "stops": "ff0000"},
                     {"action": "gradient", "name": "Left lamp", "stops": ["ff0000"], "room": "bedroom"},
                     {"action": "gradient", "name": "Left lamp"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_a_theme_is_named_from_a_short_list_and_put_on_by_name(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": True, "label": "Night", "themes": [{"private": 1}]}
        self.assertEqual(bridge.handle({"action": "theme_save", "label": "Night"}, call), {"ok": True, "message": "Saved as Night."})
        self.assertEqual(bridge.handle({"action": "theme", "name": "night"}, call), {"ok": True, "message": "Night is on."})
        self.assertEqual(seen, [("/lamps/themes/save", {"label": "Night"}), ("/lamps/themes/apply", {"name": "night"})])
        def refuses(path, body):
            raise RuntimeError("private diagnostic")
        said = bridge.handle({"action": "theme_save", "label": "Night"}, refuses)
        self.assertFalse(said["ok"])
        self.assertNotIn("private", json.dumps(said))
        for body in ({"action": "theme_save", "label": "Bedtime"}, {"action": "theme_save", "label": "night"},
                     {"action": "theme_save"}, {"action": "theme_save", "label": "Night", "room": "bedroom"},
                     {"action": "theme", "name": "../night"}, {"action": "theme", "name": 3}, {"action": "theme"},
                     {"action": "theme", "name": "night", "room": "bedroom"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_the_saved_themes_ride_with_the_room(self):
        def call(path, body):
            if path == "/lamps/themes":
                return {"themes": [{"name": "night", "label": "Night", "updated_at": 5, "bulbs": {
                    "Left lamp top": {"on": True, "brightness": 40, "color": "1e5bff", "id": "private"},
                    "Bedroom bulb": {"on": True}}}, {"name": "Bad Name", "bulbs": {}}, "junk"], "names": ["x"]}
            return {"lights": []}
        result = bridge.handle({"action": "snapshot"}, call)
        self.assertEqual(result["themes"], [{"name": "night", "label": "Night",
                                             "bulbs": {"Left lamp top": {"on": True, "brightness": 40, "color": "1e5bff"}}}])
        self.assertNotIn("private", json.dumps(result))

    def test_save_keeps_the_living_room_under_the_first_free_name(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            if body is None:
                return [{"name": "living_room_movie", "label": "Movie"}, {"name": "living_room_lamps", "label": "lamps"},
                        {"name": "living_room_lamps_2", "label": "Lamps 2"}]
            return {"name": "living_room_lamps_3", "label": body["label"], "lights": {"private": 1}}
        self.assertEqual(bridge.handle({"action": "save"}, call),
                         {"ok": True, "message": "Saved as Lamps 3.", "name": "living_room_lamps_3", "label": "Lamps 3"})
        self.assertEqual(seen[-1], ("/presets/capture", {"label": "Lamps 3", "room": "living room"}))
        self.assertFalse(bridge.handle({"action": "save"}, lambda path, body: [] if body is None else {"error": "no"})["ok"])
        for body in ({"action": "save", "label": "Bedtime"}, {"action": "save", "room": "bedroom"},
                     {"action": "save", "name": "night"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_ambient_uses_fixed_read_paths_and_discards_private_fields(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            if path == "/weather?days=7":
                return {"ok": True, "now": {"temp": 61, "sky": "clear"}, "days": [{"low": 52}],
                        "hours": [{"at": "2026-10-31T16:00", "temp": 61, "sky": "clear", "rain": 0, "token": "private"}] * 14,
                        "fresh": True, "token": "private"}
            return {"playing": True, "track": "Track", "artist": "Artist", "art": "https://i.scdn.co/image/example",
                    "progress_ms": 1000, "uri": "private", "context_uri": "private"}
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)), patch.object(bridge, "track_duration", return_value=180000):
            result = bridge.handle({"action": "ambient"}, call)
        self.assertEqual(seen, [("/weather?days=7", None), ("/music", {"action": "current"}),
                                ("/tvos/api/headlines", None)])
        self.assertEqual(result["weather"]["temp"], 61)
        self.assertNotIn("token", result["weather"])
        # The next twelve hours ride along for the Clay clock's forecast (2026-10-31).
        self.assertEqual(result["weather"]["hours"], [{"at": "2026-10-31T16:00", "temp": 61, "sky": "clear", "rain": 0}] * 12)
        self.assertEqual(result["music"]["duration_ms"], 180000)
        self.assertNotIn("uri", result["music"])
        self.assertNotIn("context_uri", result["music"])
        with self.assertRaises(ValueError):
            bridge.handle({"action": "ambient", "path": "/set"}, call)

    def test_ambient_filters_image_hosts_and_survives_source_failures(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)):
            pool = Path(folder) / "apps/homectl/var/wallpapers.json"
            pool.parent.mkdir(parents=True)
            pool.write_text(json.dumps({"pool": [
                {"from": "bing", "src": "https://www.bing.com/picture.jpg", "title": "Landscape"},
                {"from": "wallhaven", "src": "https://w.wallhaven.cc/full/picture.jpg"},
                {"from": "bing", "src": "https://evil.example/private"},
                {"from": "bing", "src": "http://www.bing.com/insecure"}]}))
            def call(path, body):
                if path == "/weather?days=7":
                    raise RuntimeError("private diagnostic")
                return {"playing": True, "art": "https://evil.example/private"}
            result = bridge.handle({"action": "ambient"}, call)
        self.assertIsNone(result["weather"])
        self.assertIsNone(result["music"])
        self.assertEqual(len(result["wallpapers"]), 2)
        self.assertNotIn("private", json.dumps(result))
        self.assertIsNone(bridge.track_duration("../../private"))

    def test_headlines_are_lines_of_text(self):
        def call(path, body):
            if path == "/tvos/api/headlines":
                return {"headlines": [{"source": "AP", "title": " One ", "at": 5, "link": "https://private"},
                                      {"title": "Two", "at": "soon"}, {"title": ""}, {"source": "X", "title": "Three"},
                                      {"title": "Four"}]}
            return {}
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)):
            result = bridge.handle({"action": "ambient"}, call)
        self.assertEqual(result["headlines"], [{"source": "AP", "title": "One", "at": 5},
                                               {"source": "News", "title": "Two", "at": None},
                                               {"source": "X", "title": "Three", "at": None},
                                               {"source": "News", "title": "Four", "at": None}])
        self.assertNotIn("private", json.dumps(result))

    def test_a_photo_is_asked_for_by_number_only(self):
        for body in ({"action": "photo"}, {"action": "photo", "index": "0"}, {"action": "photo", "index": 19},
                     {"action": "photo", "index": 0, "src": "https://evil.example"}, {"action": "photo", "index": True}):
            with self.assertRaises(ValueError, msg=body):
                bridge.validate(body)
        # Nineteen stories turn over on the screensaver: sixteen real, three jokes.
        self.assertIsNone(bridge.validate({"action": "photo", "index": 18}))

    def test_a_photo_crosses_small_enough_for_the_p3(self):
        import shutil
        if not shutil.which("sips"):
            self.skipTest("sips is macOS only")
        jpeg = subprocess_jpeg()
        seen = []
        call = lambda path, body: {"headlines": [{"title": "One", "image": "https://cdn.arstechnica.net/a.jpg"},
                                                {"title": "Two"}]}
        def fetch(path):
            seen.append(path)
            return jpeg
        got = bridge.handle({"action": "photo", "index": 0}, call, fetch)
        self.assertEqual(seen, ["/photo?src=https%3A%2F%2Fcdn.arstechnica.net%2Fa.jpg"])
        self.assertEqual(got["title"], "One")
        self.assertTrue(got["src"].startswith("data:image/jpeg;base64,"))
        self.assertLessEqual(len(json.dumps(got)), 32768)
        self.assertIsNone(bridge.handle({"action": "photo", "index": 1}, call, fetch)["src"])
        self.assertIsNone(bridge.handle({"action": "photo", "index": 3}, call, fetch)["src"])

    def test_partial_failure_is_not_success(self):
        result = bridge.handle({"action": "set", "on": False}, lambda path, body: {"ok": False})
        self.assertFalse(result["ok"])

    def test_wallpaper_gallery_is_bounded_and_has_stable_ids_and_credits(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)):
            path = Path(folder) / "apps/homectl/var/wallpapers.json"
            path.parent.mkdir(parents=True)
            rows = [{"from": "bing", "src": "https://www.bing.com/photo-" + str(i) + ".jpg", "title": "Photo", "credit": "A location (© Photographer)"} for i in range(40)]
            path.write_text(json.dumps({"pool": rows}))
            first = bridge.ambient(lambda *_: {})["wallpapers"]
            second = bridge.ambient(lambda *_: {})["wallpapers"]
        self.assertEqual(len(first), 32)
        self.assertEqual(first[0]["src"], rows[-1]["src"])
        self.assertEqual(first[0]["credit"], rows[-1]["credit"])
        self.assertEqual(first, second)
        self.assertEqual(len({row["id"] for row in first}), 32)
        self.assertRegex(first[0]["id"], r"^[a-f0-9]{16}$")

class LivingRoomLooks(unittest.TestCase):
    def test_a_look_is_a_name_and_the_room_is_fixed(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": True, "label": "Movie"}
        result = bridge.handle({"action": "look", "name": "living_room_movie"}, call)
        self.assertEqual(result, {"ok": True, "message": "Movie is on."})
        self.assertEqual(seen, [("/scene", {"name": "living_room_movie", "room": "living room"})])

    def test_a_look_cannot_carry_a_room_or_odd_name(self):
        for body in ({"action": "look", "name": "movie", "room": "bedroom"},
                     {"action": "look", "name": "../night"}, {"action": "look", "name": 3},
                     {"action": "look"}, {"action": "looks", "room": "bedroom"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_the_list_asks_for_the_living_room_only(self):
        seen = []
        def call(path, body):
            seen.append(path)
            return [{"name": "living_room_movie", "label": "Movie", "desc": "low", "lights": "private"}]
        result = bridge.handle({"action": "looks"}, call)
        self.assertEqual(seen, ["/scenes?room=living%20room&guest=1"])
        self.assertEqual(result["looks"], [{"name": "living_room_movie", "label": "Movie", "desc": "low"}])

    def test_a_look_that_half_worked_is_not_success(self):
        result = bridge.handle({"action": "look", "name": "living_room_party"}, lambda p, b: {"ok": False})
        self.assertFalse(result["ok"])

    def test_the_snapshot_says_which_look_is_on(self):
        result = bridge.handle({"action": "snapshot"}, lambda p, b: {"scene": "living_room_chill", "lights": []})
        self.assertEqual(result["scene"], "living_room_chill")


if __name__ == "__main__":
    unittest.main()


def subprocess_jpeg():
    """A real 1600x900 photo-like JPEG, made with sips from noise."""
    import os, subprocess, tempfile
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / "a.bmp"
        w, h = 1600, 900
        row = (w * 3 + 3) & ~3
        header = b"BM" + (54 + row * h).to_bytes(4, "little") + b"\0\0\0\0" + (54).to_bytes(4, "little")
        header += (40).to_bytes(4, "little") + w.to_bytes(4, "little") + h.to_bytes(4, "little")
        header += (1).to_bytes(2, "little") + (24).to_bytes(2, "little") + b"\0" * 24
        raw.write_bytes(header + os.urandom(row * h))
        out = Path(folder) / "a.jpg"
        subprocess.run(["sips", "-s", "format", "jpeg", str(raw), "--out", str(out)], capture_output=True, check=True)
        return out.read_bytes()


class ScreensaverReport(unittest.TestCase):
    """The P3 says what its screensaver shows (homectl/themelights.py)."""

    def test_the_report_passes_with_nothing_else(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            return {"ok": True, "following": "51-grain-sun", "strip": True}
        got = bridge.handle({"action": "standby", "on": True, "view": "51-grain-sun", "strip": True}, call)
        self.assertEqual(got, {"ok": True, "following": "51-grain-sun", "strip": True})
        self.assertEqual(seen, [("/tvos/api/standby/living", {"on": True, "view": "51-grain-sun", "strip": True})])

    def test_a_report_cannot_carry_anything_else(self):
        for body in ({"action": "standby"}, {"action": "standby", "on": "yes"},
                     {"action": "standby", "on": True, "view": "../x"},
                     {"action": "standby", "on": True, "strip": 1},
                     {"action": "standby", "on": True, "room": "bedroom"},
                     {"action": "standby", "on": True, "color": "ff0000"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                bridge.validate(body)

    def test_a_strange_answer_is_not_passed_on(self):
        got = bridge.handle({"action": "standby", "on": True, "view": None},
                            lambda path, body: {"ok": True, "following": "<script>", "strip": "yes"})
        self.assertEqual(got, {"ok": True, "following": None, "strip": True})
