"""Rotation archives the log instead of eating it.

The old roll renamed the full log to one `.jsonl.1`, so the house kept at
most two files of history and the third rotation silently destroyed a month
of evidence. Learning reads the long tail (LEARNING.md capture holes), so
rotation now lands stamped files in `var/archive/` and never overwrites:
append-only history, rotation included.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import convo


class LogRotationTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.var = Path(tmp.name)
        for target, attr, value in [
                (convo, "FILE", self.var / "conversation.jsonl"),
                (convo, "MAX_BYTES", 300)]:
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)

    def _fill(self, rows: int) -> None:
        for i in range(rows):
            convo._append({"t": float(i), "kind": "turn", "session": "s",
                           "heard": f"row number {i}", "said": "ok",
                           "tools": [], "errors": [], "flags": []})

    def _archives(self) -> list[Path]:
        return sorted((self.var / "archive").glob("conversation-*.jsonl")) \
            if (self.var / "archive").exists() else []

    def test_below_the_cap_nothing_rolls(self) -> None:
        self._fill(2)
        self.assertEqual(self._archives(), [])
        self.assertFalse((self.var / "conversation.jsonl.1").exists())

    def test_the_roll_lands_a_stamped_archive(self) -> None:
        self._fill(6)                      # ~120 bytes a row; crosses 300
        got = self._archives()
        self.assertTrue(got, "the roll never reached var/archive/")
        self.assertFalse((self.var / "conversation.jsonl.1").exists(),
                         "the old one-backup roll is back")
        # The triggering row starts the fresh log, so nothing is lost.
        last = json.loads(convo.FILE.read_text().splitlines()[-1])
        self.assertEqual(last["heard"], "row number 5")

    def test_a_second_roll_keeps_the_first(self) -> None:
        self._fill(20)
        got = self._archives()
        self.assertGreaterEqual(len(got), 2,
                                "the second roll overwrote the first")
        # Every archived row still exists somewhere: history is append-only.
        kept = sum(len(p.read_text().splitlines()) for p in got)
        kept += len(convo.FILE.read_text().splitlines())
        self.assertEqual(kept, 20)


if __name__ == "__main__":
    unittest.main()
