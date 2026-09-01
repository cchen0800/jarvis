"""What the room learned reaches a session only when Chris flips the flag.

LEARNING.md's deal: the nightly pass writes lessons report-only for a week,
and nothing self-written rides a prompt until `LESSONS_INJECT=1`. These tests
hold both states. Off (the default), a stored lesson and a stored phrasebook
line are invisible to `tools_here()` and `persona_context()`. On, the tool
carries its lesson, the system prompt carries the phrasebook, and TOOLS the
module global still never mutates, because a global that learns would teach
every later session whether the flag is on or not.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, kiosk, lessons, live


def _descriptions(groups: list) -> str:
    return " ".join(f.get("description", "")
                    for g in groups if isinstance(g, dict)
                    for f in g.get("function_declarations") or [])


class LessonsFlagTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(lessons, "_dir",
                              lambda: Path(tmp.name) / "lessons")
        p.start()
        self.addCleanup(p.stop)
        lessons.observe("music", "Play one song inside its album context, "
                        "or the queue dies after it.")
        lessons.observe(lessons.PHRASEBOOK, "The lamp is the bedroom bulb.")

    def test_off_by_default_nothing_learned_rides(self) -> None:
        self.assertNotIn("LESSONS_INJECT", config.ENV,
                         "the flag is set; this suite assumes the default")
        with mock.patch.object(kiosk, "present", return_value=True):
            self.assertNotIn("Learned in this room",
                             _descriptions(live.tools_here()))
        self.assertNotIn("WHAT HIS WORDS MEAN", live.persona_context())

    def test_on_the_session_is_taught(self) -> None:
        with mock.patch.dict(config.ENV, {"LESSONS_INJECT": "1"}), \
             mock.patch.object(kiosk, "present", return_value=True):
            self.assertIn("queue dies", _descriptions(live.tools_here()))
            ctx = live.persona_context()
        self.assertIn("WHAT HIS WORDS MEAN", ctx)
        self.assertIn("bedroom bulb", ctx)

    def test_on_the_trimmed_paths_are_taught_too(self) -> None:
        """The Mini has the kiosk; the laptop takes the trimmed paths. A
        lesson that only rides one machine is a lesson half-learned."""
        with mock.patch.dict(config.ENV, {"LESSONS_INJECT": "1"}), \
             mock.patch.object(kiosk, "present", return_value=False), \
             mock.patch.object(live, "_has_a_screen", return_value=False):
            self.assertIn("queue dies", _descriptions(live.tools_here()))

    def test_the_tools_global_never_learns_by_mutation(self) -> None:
        before = json.dumps(live.TOOLS, sort_keys=True)
        with mock.patch.dict(config.ENV, {"LESSONS_INJECT": "1"}), \
             mock.patch.object(kiosk, "present", return_value=True):
            live.tools_here()
        self.assertEqual(json.dumps(live.TOOLS, sort_keys=True), before,
                         "tools_here taught the TOOLS global in place")

    def test_on_with_nothing_learned_stays_silent(self) -> None:
        for name in list(lessons.catalog()):
            for line in lessons.lines(name):
                lessons.retire(name, line)
        with mock.patch.dict(config.ENV, {"LESSONS_INJECT": "1"}), \
             mock.patch.object(kiosk, "present", return_value=True):
            self.assertNotIn("Learned in this room",
                             _descriptions(live.tools_here()))
            self.assertNotIn("WHAT HIS WORDS MEAN", live.persona_context())


if __name__ == "__main__":
    unittest.main()
