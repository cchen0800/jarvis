"""The distill pass learns out loud before it is allowed to teach.

LEARNING.md build order step 2: the 03:30 pass gains a lessons step,
report-only. The brain reads the day's evidence and proposes directives; the
code lands them through `lessons.observe`/`retire`, which enforce the caps;
the journal's `## Lessons` section shows Chris what happened. Nothing injects
into the live room yet, so the only thing at stake tonight is a file.

These tests hold the mechanical promises: a proposal lands and the journal
reports it, a downed brain skips without noise, a hallucinating spray stops
at the nightly cap, a retirement of a real line works while a retirement of
an invented one is ignored, and a clean day never wakes the lessons brain at
all.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import ambient, convo, journal, lessons

JOURNAL_BODY = """## Summary
A quiet day in the bedroom.

## Facts to file
- none

## Open threads
- none

## Jarvis state
Nothing carried."""


class NightLessonsTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for target, attr, value in [
                (convo, "FILE", root / "conversation.jsonl"),
                (journal, "STATE", root / "journal.state.json"),
                (journal, "CORE", root / "persona.core.txt"),
                (journal, "PERSONA", root / "persona.txt")]:
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(journal, "_root", lambda: root / "jarvis")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(lessons, "_dir", lambda: root / "lessons")
        p.start()
        self.addCleanup(p.stop)
        self.root = root
        # Noon today, so every synthetic turn shares one calendar day even
        # when the suite runs at 03:30.
        self.day = time.strftime("%Y-%m-%d")
        self.noon = time.mktime(time.strptime(f"{self.day} 12:00",
                                              "%Y-%m-%d %H:%M"))
        self.lesson_prompts: list[str] = []

    def _turn(self, t: float, heard: str, said: str, tools: list) -> None:
        convo.FILE.parent.mkdir(parents=True, exist_ok=True)
        with convo.FILE.open("a") as f:
            f.write(json.dumps({"t": t, "kind": "turn", "session": "s",
                                "heard": heard, "said": said,
                                "tools": tools, "errors": [],
                                "flags": []}) + "\n")

    def _seed_failure(self) -> None:
        self._turn(self.noon, "play some jazz", "on it",
                   [{"name": "music", "ok": False, "ms": 900,
                     "error": "SpotifyError: 403 Restriction violated"}])
        self._turn(self.noon + 20, "play jazz please", "trying again",
                   [{"name": "music", "ok": True, "ms": 400}])

    def _brain(self, directives: str):
        """The two brain calls answer differently: the transcript ask gets a
        journal, the evidence ask gets directives (and is recorded)."""
        def fake(prompt: str, timeout: float = 60.0, **kw) -> str:
            if "TRANSCRIPT" in prompt:
                return JOURNAL_BODY
            self.lesson_prompts.append(prompt)
            return directives
        return fake

    def _journal_text(self) -> str:
        return (self.root / "jarvis" / "journal"
                / f"{self.day}.md").read_text()

    def test_a_proposal_lands_and_the_journal_reports_it(self) -> None:
        self._seed_failure()
        fake = self._brain("LEARN music: Songs opened outside their album "
                           "kill the queue after one track.")
        with mock.patch.object(ambient, "brain", fake):
            out = journal.distill(day=self.day)
        self.assertEqual(out.get("lessons"), 1, out)
        self.assertIn("kill the queue", lessons.lines("music")[0])
        text = self._journal_text()
        self.assertIn("## Lessons", text)
        self.assertIn("learned music", text)
        self.assertIn("evidence today", text)

    def test_a_downed_brain_skips_without_noise(self) -> None:
        self._seed_failure()
        with mock.patch.object(ambient, "brain",
                               lambda prompt, timeout=60.0, **kw: ""):
            out = journal.distill(day=self.day)
        self.assertEqual(out.get("lessons"), 0, out)
        self.assertNotIn("## Lessons", self._journal_text())
        self.assertEqual(lessons.catalog(), {})

    def test_a_spray_of_proposals_stops_at_the_cap(self) -> None:
        self._seed_failure()
        spray = "\n".join(f"LEARN tool{i}: Rule number {i} about nothing."
                          for i in range(20))
        with mock.patch.object(ambient, "brain", self._brain(spray)):
            out = journal.distill(day=self.day)
        self.assertEqual(out.get("lessons"), journal.LESSON_CAP, out)
        landed = sum(len(v) for v in lessons.catalog().values())
        self.assertEqual(landed, journal.LESSON_CAP)
        self.assertIn("dropped", self._journal_text())

    def test_a_real_retire_works_and_an_invented_one_is_ignored(self) -> None:
        lessons.observe("music", "An old rule about the queue.", day=self.day)
        self._seed_failure()
        fake = self._brain("RETIRE music: an old rule about the queue\n"
                           "RETIRE tv: a rule that never existed")
        with mock.patch.object(ambient, "brain", fake):
            out = journal.distill(day=self.day)
        self.assertEqual(out.get("lessons"), 1, out)
        self.assertEqual(lessons.lines("music"), [])
        text = self._journal_text()
        self.assertIn("retired music", text)
        self.assertNotIn("retired tv", text)

    def test_a_clean_day_never_wakes_the_lessons_brain(self) -> None:
        self._turn(self.noon, "lights off", "done",
                   [{"name": "set_light", "ok": True, "ms": 300}])
        self._turn(self.noon + 400, "play some jazz", "on it",
                   [{"name": "music", "ok": True, "ms": 400}])
        fake = self._brain("LEARN music: A lesson nobody asked for.")
        with mock.patch.object(ambient, "brain", fake):
            out = journal.distill(day=self.day)
        self.assertEqual(self.lesson_prompts, [],
                         "the lessons brain ran on a clean day")
        self.assertEqual(out.get("lessons"), 0, out)
        self.assertNotIn("## Lessons", self._journal_text())

    def test_nothing_still_reports_the_evidence_count(self) -> None:
        """Report-only week is about visibility: Chris should see that
        evidence existed and the brain declined it."""
        self._seed_failure()
        with mock.patch.object(ambient, "brain", self._brain("NOTHING")):
            out = journal.distill(day=self.day)
        self.assertEqual(out.get("lessons"), 0, out)
        text = self._journal_text()
        self.assertIn("## Lessons", text)
        self.assertIn("nothing durable today", text)


if __name__ == "__main__":
    unittest.main()
