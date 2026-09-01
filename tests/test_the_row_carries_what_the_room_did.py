"""`applied` is the adapter's claim; `observed` is the room's answer.

LEARNING.md's evidence grades: a return value alone never proves the room
changed, so `lights.set_light` now reads back the one bulb it set and
returns `observed` beside `applied`. The convo row carries it, the flags
mark a disagreement, and `lessons.evidence` hands it to the distiller with
graded wording ("the read-back disagrees" is a claim about the room). These
tests hold the chain end to end: a faithful room matches, a lying room is
caught, a failed read is an observation rather than an error, and the "all"
path stays honestly unverified.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import convo, devmode, lessons, lights


class ReadBackTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self.name = lights.inventory()[0]["name"]

    def test_a_faithful_room_reads_back_matched(self) -> None:
        out = lights.set_light(self.name, on=True, brightness=40)
        self.assertTrue(out["ok"], out)
        seen = out.get("observed")
        self.assertTrue(seen and seen["read"], out)
        self.assertTrue(seen["matched"], seen)
        self.assertTrue(seen["on"])
        self.assertEqual(seen["brightness"], 40)

    def test_a_lying_room_is_caught(self) -> None:
        dark = {"name": self.name, "on": False, "brightness": 60}
        with mock.patch.object(lights, "get_state", return_value=dark):
            out = lights.set_light(self.name, on=True, brightness=40)
        self.assertTrue(out["ok"], "the adapter claim is separate")
        self.assertFalse(out["observed"]["matched"], out["observed"])

    def test_brightness_zero_reads_back_as_off(self) -> None:
        lights.set_light(self.name, on=True, brightness=40)
        out = lights.set_light(self.name, brightness=0)
        self.assertTrue(out["observed"]["matched"], out["observed"])
        self.assertFalse(out["observed"]["on"])

    def test_a_failed_read_is_an_observation_not_an_error(self) -> None:
        with mock.patch.object(lights, "get_state",
                               side_effect=OSError("bulb went dark")):
            out = lights.set_light(self.name, on=True)
        self.assertTrue(out["ok"], "a failed read must not fail the command")
        self.assertFalse(out["observed"]["read"])
        self.assertIn("read-back failed", out["observed"]["note"])

    def test_the_all_path_stays_unverified(self) -> None:
        out = lights.set_light(None, on=True)
        self.assertTrue(out["ok"], out)
        self.assertNotIn("observed", out)


class RowAndEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(convo, "FILE",
                              Path(tmp.name) / "conversation.jsonl")
        p.start()
        self.addCleanup(p.stop)
        self.day = time.strftime("%Y-%m-%d")

    def _write_turn(self, observed: dict) -> dict:
        turn = convo.Turn("s")
        noon = time.mktime(time.strptime(f"{self.day} 12:00",
                                         "%Y-%m-%d %H:%M"))
        turn.started = noon
        turn.hear("make it red")
        turn.say("done")
        turn.tool("set_light", {"color": "red"},
                  {"ok": True, "observed": observed}, 0.3)
        turn.write()
        return json.loads(convo.FILE.read_text().splitlines()[-1])

    def test_the_row_carries_the_observation_and_the_flag(self) -> None:
        row = self._write_turn({"read": True, "on": True, "matched": False})
        self.assertEqual(row["tools"][0]["observed"]["matched"], False)
        self.assertIn("mismatch", row["flags"])
        self.assertTrue(row["tools"][0]["ok"],
                        "a mismatch is not an adapter error")

    def test_a_matching_room_raises_no_flag(self) -> None:
        row = self._write_turn({"read": True, "on": True, "matched": True})
        self.assertNotIn("mismatch", row["flags"])

    def test_evidence_hands_the_disagreement_to_the_distiller(self) -> None:
        self._write_turn({"read": True, "on": False, "matched": False})
        got = lessons.evidence(day=self.day)
        text = "\n".join(got)
        self.assertIn("read-back disagrees", text)
        self.assertIn("set_light", text)


if __name__ == "__main__":
    unittest.main()
