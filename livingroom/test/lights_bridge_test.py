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
        self.assertEqual(result, {"ok": True, "scene": None, "lights": [{"name": "Living room lamp", "room": "living room", "on": True}]})

    def test_ambient_uses_fixed_read_paths_and_discards_private_fields(self):
        seen = []
        def call(path, body):
            seen.append((path, body))
            if path == "/weather":
                return {"ok": True, "now": {"temp": 61, "sky": "clear"}, "days": [{"low": 52}],
                        "fresh": True, "token": "private"}
            return {"playing": True, "track": "Track", "artist": "Artist", "art": "https://i.scdn.co/image/example",
                    "progress_ms": 1000, "uri": "private", "context_uri": "private"}
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)), patch.object(bridge, "track_duration", return_value=180000):
            result = bridge.handle({"action": "ambient"}, call)
        self.assertEqual(seen, [("/weather", None), ("/music", {"action": "current"}),
                                ("/tvos/api/headlines", None)])
        self.assertEqual(result["weather"]["temp"], 61)
        self.assertNotIn("token", result["weather"])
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
                if path == "/weather":
                    raise RuntimeError("private diagnostic")
                return {"playing": True, "art": "https://evil.example/private"}
            result = bridge.handle({"action": "ambient"}, call)
        self.assertIsNone(result["weather"])
        self.assertIsNone(result["music"])
        self.assertEqual(len(result["wallpapers"]), 2)
        self.assertNotIn("private", json.dumps(result))
        self.assertIsNone(bridge.track_duration("../../private"))

    def test_headlines_are_three_lines_of_text(self):
        def call(path, body):
            if path == "/tvos/api/headlines":
                return {"headlines": [{"source": "AP", "title": " One ", "at": 5, "link": "https://private"},
                                      {"title": "Two", "at": "soon"}, {"title": ""}, {"source": "X", "title": "Three"},
                                      {"title": "Four"}]}
            return {}
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge.Path, "home", return_value=Path(folder)):
            result = bridge.handle({"action": "ambient"}, call)
        self.assertEqual(result["headlines"], [{"source": "AP", "title": "One", "at": 5},
                                               {"source": "News", "title": "Two", "at": None}])
        self.assertNotIn("private", json.dumps(result))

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
