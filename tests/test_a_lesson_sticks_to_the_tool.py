"""What the room teaches him has to survive the night, mechanically.

LEARNING.md rung 1: the nightly distill proposes lesson lines and
`homectl/lessons.py` enforces the mechanics, because prompt text a model
writes for itself is only safe when the caps are code, not judgment. These
tests hold the mechanics: a lesson lands and comes back, a reworded twin
refreshes instead of multiplying, a full file evicts its oldest line, stale
tool lines fall off while the phrasebook holds longer, injection teaches a
copy and never the TOOLS global, and a hostile name cannot leave the
lessons folder.

`evidence()` is the other half: the distiller's raw material, read from the
conversation log rather than from the model's own account of itself. It
must surface a failed tool call and a fast re-ask, and stay quiet about a
repeat that came five minutes later, which is just Chris asking again.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import convo, lessons


class LessonFileTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "lessons"
        patcher = mock.patch.object(lessons, "_dir", lambda: self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_lesson_lands_and_comes_back(self) -> None:
        out = lessons.observe("music", "Play one song inside its album "
                              "context, or the queue dies after it.")
        self.assertTrue(out.get("ok"), out)
        self.assertIn("queue dies", lessons.lines("music")[0])
        self.assertTrue((self.root / "music.md").exists(),
                        "the lesson never reached disk")

    def test_a_reworded_twin_refreshes_instead_of_multiplying(self) -> None:
        lessons.observe("music", "Play one song inside its album context, "
                        "or the queue dies.", day="2026-08-01")
        out = lessons.observe("music", "Play a song inside its album "
                              "context or the queue dies.", day="2026-08-20")
        self.assertIn("refreshed", out, "the twin joined instead")
        # 2026-08-01 plus 30 days is gone by September 5th; only the
        # refreshed date keeps this line alive.
        got = lessons.lines("music", day="2026-09-05")
        self.assertEqual(len(got), 1, got)

    def test_two_rules_sharing_a_frame_both_survive(self) -> None:
        """Distinct rules often share a sentence shape. A loose twin match
        silently evaporates one of them, which is a lesson lost."""
        lessons.observe("chris", "The lamp is the bedroom bulb.")
        lessons.observe("chris", "The strip is the TV backlight.")
        self.assertEqual(len(lessons.lines("chris")), 2)

    def test_a_fifth_lesson_evicts_the_oldest(self) -> None:
        for i, text in enumerate(["Duck to twenty percent while he talks.",
                                  "Play one song inside its album context.",
                                  "Podcasts resume from the saved spot.",
                                  "A 403 means the device is restricted."]):
            lessons.observe("music", text, day=f"2026-08-1{i}")
        lessons.observe("music", "Shuffle needs a playlist, not a track.",
                        day="2026-08-20")
        got = lessons.lines("music", day="2026-08-21")
        self.assertEqual(len(got), lessons.MAX_LINES, got)
        self.assertNotIn("Duck", " ".join(got), "the oldest line survived")
        self.assertIn("Shuffle", " ".join(got), "the new line was dropped")

    def test_a_line_is_capped_at_one_line(self) -> None:
        lessons.observe("tv", "very " * 200 + "long")
        self.assertLessEqual(len(lessons.lines("tv")[0]), lessons.MAX_CHARS)

    def test_stale_tool_lines_fall_off_but_the_phrasebook_holds(self) -> None:
        lessons.observe("music", "An old rule about the queue.",
                        day="2026-07-01")
        lessons.observe(lessons.PHRASEBOOK, "The lamp is the bedroom bulb.",
                        day="2026-07-01")
        # 40 days on: the tool line is noise, the preference is not.
        self.assertEqual(lessons.lines("music", day="2026-08-10"), [])
        self.assertEqual(len(lessons.lines("chris", day="2026-08-10")), 1)
        # 130 days on, even the phrasebook lets go.
        self.assertEqual(lessons.lines("chris", day="2026-11-10"), [])

    def test_the_phrasebook_holds_twelve(self) -> None:
        prefs = ["The lamp is the bedroom bulb.",
                 "Cozy means warm, dim, never the bars.",
                 "Music with no name means Deep Focus.",
                 "My show is Severance on Apple TV.",
                 "Movie night wants the backlight at ten.",
                 "Jazz means the Blue Note playlist.",
                 "Bright means five thousand kelvin.",
                 "The morning news is NBC on YouTube.",
                 "Quiet volume is twenty five percent.",
                 "Skate videos come from Thrasher.",
                 "Dinner scene keeps the strip off.",
                 "Late night caps brightness at thirty.",
                 "Focus blocks want lofi, not playlists."]
        for i, text in enumerate(prefs):
            lessons.observe(lessons.PHRASEBOOK, text,
                            day=f"2026-08-{i + 10:02d}")
        got = lessons.lines("chris", day="2026-08-25")
        self.assertEqual(len(got), lessons.PHRASEBOOK_LINES, got)

    def test_retire_takes_a_contradicted_line_out(self) -> None:
        lessons.observe("chris", "The lamp is the bedroom bulb.")
        out = lessons.retire("chris", "the lamp is the bedroom bulb")
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(lessons.lines("chris"), [])

    def test_a_hostile_name_cannot_leave_the_folder(self) -> None:
        lessons.observe("../../evil", "A line that must stay inside.")
        outside = [p for p in Path(self.root).parent.rglob("*")
                   if p.suffix == ".md" and self.root not in p.parents]
        self.assertEqual(outside, [], "a lesson escaped the lessons folder")
        self.assertIn("error", lessons.observe("", "no home for this"))

    def test_inject_teaches_a_copy_not_the_original(self) -> None:
        lessons.observe("music", "Play inside the album context.")
        decl = {"name": "music", "description": "Spotify in the bedroom.",
                "parameters": {"type": "object"}}
        before = json.dumps(decl)
        out = lessons.inject(decl)
        self.assertIn("Learned in this room:", out["description"])
        self.assertIn("album context", out["description"])
        self.assertEqual(json.dumps(decl), before,
                         "inject taught the TOOLS global by mutation")

    def test_inject_leaves_an_untaught_tool_alone(self) -> None:
        decl = {"name": "timer", "description": "Timers."}
        self.assertIs(lessons.inject(decl), decl)

    def test_inject_all_keeps_the_group_shape(self) -> None:
        lessons.observe("music", "Play inside the album context.")
        groups = [{"google_search": {}},
                  {"function_declarations": [
                      {"name": "music", "description": "Spotify."},
                      {"name": "timer", "description": "Timers."}]}]
        out = lessons.inject_all(groups)
        self.assertIs(out[0], groups[0], "a search group was rebuilt")
        taught = out[1]["function_declarations"][0]["description"]
        self.assertIn("album context", taught)
        self.assertNotIn("Learned",
                         out[1]["function_declarations"][1]["description"])

    def test_the_phrasebook_block_reads_like_a_prompt(self) -> None:
        self.assertEqual(lessons.phrasebook(), "")
        lessons.observe("chris", "The lamp is the bedroom bulb.")
        block = lessons.phrasebook()
        self.assertIn("WHAT HIS WORDS MEAN", block)
        self.assertIn("bedroom bulb", block)


class EvidenceTests(unittest.TestCase):
    """The distiller's raw material comes from the log, not the model."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(convo, "FILE",
                                    Path(tmp.name) / "conversation.jsonl")
        patcher.start()
        self.addCleanup(patcher.stop)
        # Noon today, so every synthetic turn shares one calendar day even
        # when the suite runs at 03:30.
        self.day = time.strftime("%Y-%m-%d")
        self.noon = time.mktime(time.strptime(f"{self.day} 12:00",
                                              "%Y-%m-%d %H:%M"))

    def _turn(self, t: float, heard: str, said: str, tools: list) -> None:
        with convo.FILE.open("a") as f:
            f.write(json.dumps({"t": t, "kind": "turn", "session": "s",
                                "heard": heard, "said": said,
                                "tools": tools, "errors": [],
                                "flags": []}) + "\n")

    def test_a_failure_and_a_fast_reask_both_surface(self) -> None:
        self._turn(self.noon, "play some jazz", "on it",
                   [{"name": "music", "ok": False, "ms": 900,
                     "error": "SpotifyError: 403 Restriction violated"}])
        self._turn(self.noon + 25, "play jazz please", "trying again",
                   [{"name": "music", "ok": True, "ms": 400}])
        self._turn(self.noon + 425, "play jazz", "sure",
                   [{"name": "music", "ok": True, "ms": 400}])
        got = lessons.evidence(day=self.day)
        text = "\n".join(got)
        self.assertIn("music returned an error", text)
        self.assertIn("403", text)
        self.assertEqual(sum("re-asked" in l for l in got), 1,
                         f"the 400-second repeat is not a correction: {got}")
        self.assertIn("within 25s", text)

    def test_a_correction_outranks_a_reask(self) -> None:
        """"No, the other one" is the strongest signal there is, and it
        rarely resembles the first sentence, so the re-ask matcher alone
        would miss it."""
        self._turn(self.noon, "turn on the lamp", "lamp's on",
                   [{"name": "set_light", "ok": True, "ms": 300}])
        self._turn(self.noon + 8, "no, the other one", "got it",
                   [{"name": "set_light", "ok": True, "ms": 300}])
        got = lessons.evidence(day=self.day)
        self.assertEqual(len(got), 1, got)
        self.assertIn("corrected within 8s", got[0])
        self.assertIn("set_light", got[0])

    def test_a_quiet_day_yields_nothing(self) -> None:
        self._turn(self.noon, "lights off", "done",
                   [{"name": "set_light", "ok": True, "ms": 300}])
        self._turn(self.noon + 40, "play some jazz", "on it",
                   [{"name": "music", "ok": True, "ms": 400}])
        self.assertEqual(lessons.evidence(day=self.day), [])


if __name__ == "__main__":
    unittest.main()
