"""A phone says home or away, through the one path past the Google gate.

Chris, 2026-11-14: "we should make it so it only turns on when people are
home", by his phone's location. The key opens this path and nothing else,
and nothing else opens this path.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
from homectl import presence

TOKEN = "t" * 32
STRANGER = ""  # the gate let nobody in: the path is open at Caddy


class Presence(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        root = Path(self.files.name)
        for p in (patch.object(presence, "KEYS_FILE", root / "keys.json"),
                  patch.object(presence, "STATE_FILE", root / "presence.json"),
                  patch.object(presence, "LOG_FILE", root / "presence.jsonl"),
                  patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON}))):
            p.start()
            self.addCleanup(p.stop)
        presence._misses.clear()
        self.key = presence.new_key("chris")

    def say(self, state, key=None, who=STRANGER, method_body=True):
        headers = {presence.HEADER: self.key if key is None else key}
        return ask("/presence/report", who, {"state": state} if method_body else None, headers)

    def test_home_then_away_is_recorded(self):
        status, _, out = self.say("home")
        self.assertEqual(status, 200, out)
        self.assertEqual(json.loads(out)["anyone_home"], True)
        status, _, out = self.say("away")
        self.assertEqual(status, 200, out)
        self.assertEqual(json.loads(out)["anyone_home"], False)
        rows = [json.loads(r) for r in presence.LOG_FILE.read_text().splitlines()]
        self.assertEqual([r["state"] for r in rows], ["home", "away"])

    def test_wrong_or_missing_key_is_refused(self):
        for key in ("", "nope", self.key[:-1]):
            status, _, _ = self.say("home", key=key)
            self.assertEqual(status, 401, key)
        self.assertIsNone(presence.status()["anyone_home"])

    def test_the_owner_login_alone_does_not_open_it(self):
        status, _, _ = self.say("home", key="", who=CHRIS)
        self.assertEqual(status, 401)

    def test_only_home_or_away(self):
        status, _, _ = self.say("on fire")
        self.assertEqual(status, 400)

    def test_get_is_refused(self):
        status, _, _ = self.say("home", method_body=False)
        self.assertEqual(status, 405)

    def test_guessing_keys_is_slowed(self):
        for _ in range(presence.MISSES_PER_MIN):
            self.say("home", key="guess")
        status, _, _ = self.say("home")
        self.assertEqual(status, 429)

    def test_the_key_opens_nothing_else(self):
        for path in ("/presence", "/state", "/tv", "/lights", "/app"):
            status, _, _ = ask(path, STRANGER, None, {presence.HEADER: self.key})
            self.assertIn(status, (302, 401, 403, 404), path)

    def test_a_new_key_ends_the_old_one(self):
        old = self.key
        self.key = presence.new_key("chris")
        self.assertIsNone(presence.who_has(old))
        self.assertEqual(presence.who_has(self.key), "chris")

    def test_the_owner_reads_who_is_home(self):
        self.say("home")
        status, _, out = ask("/presence", CHRIS)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(out)["people"]["chris"]["state"], "home")


if __name__ == "__main__":
    unittest.main()
