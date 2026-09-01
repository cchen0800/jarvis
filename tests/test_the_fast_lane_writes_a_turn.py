"""The quickest actions stop being invisible to learning.

The ear's fast lane (`ears._fast_dispatch`) fires a one-breath "go home"
without opening a live session, so nothing used to write the turn: the
action that worked most often left no evidence, and the one that failed
left even less (LEARNING.md capture hole). Now the lane writes the same
convo row a session would have, win or lose, and a broken log can never
take the ear down with it: this file runs the Mini's ear.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import ears
from homectl import convo


class FastLaneTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(convo, "FILE",
                              Path(tmp.name) / "conversation.jsonl")
        p.start()
        self.addCleanup(p.stop)

    def _rows(self) -> list[dict]:
        try:
            return [json.loads(l)
                    for l in convo.FILE.read_text().splitlines()]
        except OSError:
            return []

    def test_a_win_lands_as_a_turn(self) -> None:
        with mock.patch.object(ears, "_post",
                               return_value={"ok": True}) as post:
            ears._fast_dispatch("jarvis go home")
        post.assert_called_once_with("/home", {}, 5)
        rows = self._rows()
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertEqual(row["kind"], "turn")
        self.assertEqual(row["session"], "fast-lane")
        self.assertEqual(row["heard"], "jarvis go home")
        self.assertEqual(row["tools"][0]["name"], "go_home")
        self.assertTrue(row["tools"][0]["ok"])

    def test_a_failure_lands_as_evidence(self) -> None:
        with mock.patch.object(ears, "_post",
                               side_effect=OSError("server is down")):
            ears._fast_dispatch("jarvis go home")
        row = self._rows()[0]
        self.assertFalse(row["tools"][0]["ok"])
        self.assertIn("server is down", row["tools"][0]["error"])
        self.assertIn("tool-failed", row["flags"])

    def test_a_broken_log_cannot_kill_the_ear(self) -> None:
        with mock.patch.object(ears, "_post", return_value={"ok": True}), \
             mock.patch.object(convo, "Turn",
                               side_effect=RuntimeError("log on fire")):
            ears._fast_dispatch("jarvis go home")   # must not raise


if __name__ == "__main__":
    unittest.main()
