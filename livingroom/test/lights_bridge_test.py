import base64
import json
import os
import subprocess
import sys
import importlib.util
from pathlib import Path
import unittest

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
        self.assertEqual(result, {"ok": True, "lights": [{"name": "Living room lamp", "room": "living room", "on": True}]})

    def test_partial_failure_is_not_success(self):
        result = bridge.handle({"action": "set", "on": False}, lambda path, body: {"ok": False})
        self.assertFalse(result["ok"])

if __name__ == "__main__":
    unittest.main()
