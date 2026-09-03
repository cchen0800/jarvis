"""A background job survives a server restart and can be queried (CORE-01).

Jarvis is about to take on work that outlives one answer: a scout run, a
call, a text he is waiting on. Until now the only things that survived the
daemon dying were a timer and the TV queue; everything else lived in the
memory of one process and vanished with it, which is how "I'm still looking"
turns into silence.

What this file guards:

- A job started before the restart is still there afterwards, with the same
  id, state, goal and progress. Truth lives in the ledger on disk, never in
  a module global, so a reload of the module is a fair stand-in for a
  restart.
- "What is running" reads only the live jobs, without a model.
- A job whose deadline passed while nobody was watching does not read as
  `running`. The ledger gets a real `failed` event with the reason
  `deadline`, so the story is honest, not a view-time fudge.
- Every state transition is in a table. The allowed ones move the job; the
  others raise and leave the job exactly as it was.
- Replaying an event with the same id is a no-op, and asking twice for the
  same job id makes one job.
- A corrupt line loses one event, not the ledger. The ledger does not grow
  without bound.
"""
from __future__ import annotations

import importlib
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import jobs

STATES = ("queued", "running", "waiting_for_chris", "completed", "failed",
          "cancelled")
EVENTS = ("started", "progress", "waiting_for_chris", "completed", "failed",
          "cancelled")
# What spec.md and the harness promise. The test owns this copy on purpose:
# if the module's table drifts, this fails rather than agreeing with itself.
ALLOWED = {
    ("queued", "started"): "running",
    ("waiting_for_chris", "started"): "running",
    ("running", "progress"): "running",
    ("running", "waiting_for_chris"): "waiting_for_chris",
    ("running", "completed"): "completed",
    ("queued", "failed"): "failed",
    ("running", "failed"): "failed",
    ("waiting_for_chris", "failed"): "failed",
    ("queued", "cancelled"): "cancelled",
    ("running", "cancelled"): "cancelled",
    ("waiting_for_chris", "cancelled"): "cancelled",
}


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "jobs.jsonl"
        self._patch_file()
        self.now = 1_000_000.0
        p = mock.patch.object(jobs, "now", lambda: self.now)
        p.start()
        self.addCleanup(p.stop)

    def _patch_file(self):
        p = mock.patch.object(jobs, "FILE", self.file)
        p.start()
        self.addCleanup(p.stop)

    def restart(self):
        """The daemon dies and comes back: module globals are gone, the
        ledger on disk is all that is left."""
        global jobs
        jobs = importlib.reload(jobs)
        self._patch_file()
        p = mock.patch.object(jobs, "now", lambda: self.now)
        p.start()
        self.addCleanup(p.stop)

    def bring_to(self, state: str) -> dict:
        job = jobs.request("scout", "find three cheap monitors",
                           requested_by="chris")
        jid = job["id"]
        path = {
            "queued": [],
            "running": ["started"],
            "waiting_for_chris": ["started", "waiting_for_chris"],
            "completed": ["started", "completed"],
            "failed": ["started", "failed"],
            "cancelled": ["started", "cancelled"],
        }[state]
        for event in path:
            job = jobs.apply(jid, event)
        self.assertEqual(job["state"], state)
        return job

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in
                self.file.read_text().splitlines() if line.strip()]


class TheJobOutlivesTheProcess(Sandbox):

    def test_a_job_started_before_the_restart_is_still_running_after_it(self):
        job = jobs.request("scout", "find three cheap monitors",
                           requested_by="chris", limits={"deadline_s": 600})
        jobs.start(job["id"])
        self.now += 30
        jobs.progress(job["id"], note="called two stores", done=2, total=3)

        self.restart()

        again = jobs.get(job["id"])
        self.assertIsNotNone(again)
        self.assertEqual(again["id"], job["id"])
        self.assertEqual(again["state"], "running")
        self.assertEqual(again["kind"], "scout")
        self.assertEqual(again["goal"], "find three cheap monitors")
        self.assertEqual(again["requested_by"], "chris")
        self.assertEqual(again["progress"],
                         {"note": "called two stores", "done": 2, "total": 3})
        self.assertEqual(again["created_at"], 1_000_000.0)
        self.assertEqual(again["updated_at"], 1_000_030.0)
        self.assertEqual(again["limits"]["deadline_s"], 600)
        self.assertEqual(again["deadline"], 1_000_600.0)
        self.assertIsNone(again["result"])
        self.assertIsNone(again["error"])

    def test_what_is_running_lists_only_the_live_jobs_newest_first(self):
        first = jobs.request("scout", "one", requested_by="chris")
        jobs.start(first["id"])
        self.now += 1
        second = jobs.request("call", "two", requested_by="chris")
        self.now += 1
        third = jobs.request("scout", "three", requested_by="chris")
        jobs.start(third["id"])
        jobs.complete(third["id"], {"found": 0})

        self.restart()

        self.assertEqual([j["id"] for j in jobs.active()],
                         [second["id"], first["id"]])
        self.assertEqual([j["id"] for j in jobs.list_jobs()],
                         [third["id"], second["id"], first["id"]])

    def test_a_missing_job_reads_as_none_not_an_error(self):
        self.assertIsNone(jobs.get("nope"))
        self.assertEqual(jobs.active(), [])

    def test_a_job_past_its_deadline_is_not_silently_running(self):
        job = jobs.request("scout", "slow", requested_by="chris",
                           limits={"deadline_s": 60})
        jobs.start(job["id"])
        self.now += 61

        self.restart()

        again = jobs.get(job["id"])
        self.assertEqual(again["state"], "failed")
        self.assertEqual(again["error"]["reason"], "deadline")
        self.assertEqual(jobs.active(), [])
        # The ledger says so too. A view that lies about the file is the
        # kind of quiet failure this room already has enough of.
        tail = self.rows()[-1]
        self.assertEqual(tail["event"], "failed")
        self.assertEqual(tail["job_id"], job["id"])
        self.assertEqual(tail["payload"]["error"]["reason"], "deadline")
        self.assertEqual(tail["payload"]["by"], "deadline")

    def test_a_queued_job_nobody_started_also_expires(self):
        job = jobs.request("scout", "never picked up", requested_by="chris",
                           limits={"deadline_s": 60})
        self.now += 61
        self.assertEqual(jobs.get(job["id"])["state"], "failed")

    def test_a_job_waiting_on_chris_does_not_expire_by_itself(self):
        job = jobs.request("call", "ask", requested_by="chris",
                           limits={"deadline_s": 60})
        jobs.start(job["id"])
        jobs.wait_for_chris(job["id"], "The price is $240, not $200.")
        self.now += 3600
        again = jobs.get(job["id"])
        self.assertEqual(again["state"], "waiting_for_chris")
        self.assertEqual(again["progress"]["question"],
                         "The price is $240, not $200.")

    def test_a_deadline_is_bounded(self):
        job = jobs.request("scout", "forever", requested_by="chris",
                           limits={"deadline_s": 10 ** 9})
        self.assertEqual(job["limits"]["deadline_s"], jobs.MAX_DEADLINE_S)
        job = jobs.request("scout", "instant", requested_by="chris",
                           limits={"deadline_s": 0})
        self.assertEqual(job["limits"]["deadline_s"], jobs.DEFAULT_DEADLINE_S)
        job = jobs.request("scout", "default", requested_by="chris")
        self.assertEqual(job["limits"]["deadline_s"], jobs.DEFAULT_DEADLINE_S)


class TheTransitionTable(Sandbox):

    def test_every_allowed_transition_moves_the_job(self):
        for (state, event), expect in ALLOWED.items():
            with self.subTest(state=state, event=event):
                job = self.bring_to(state)
                self.now += 1
                after = jobs.apply(job["id"], event)
                self.assertEqual(after["state"], expect)
                self.assertEqual(after["updated_at"], self.now)

    def test_every_other_transition_is_refused_and_changes_nothing(self):
        for state, event in itertools.product(STATES, EVENTS):
            if (state, event) in ALLOWED:
                continue
            with self.subTest(state=state, event=event):
                job = self.bring_to(state)
                before = jobs.get(job["id"])
                lines = len(self.rows())
                self.now += 1
                with self.assertRaises(jobs.InvalidTransition):
                    jobs.apply(job["id"], event)
                self.assertEqual(jobs.get(job["id"]), before)
                self.assertEqual(len(self.rows()), lines)

    def test_terminal_states_are_terminal(self):
        for state in ("completed", "failed", "cancelled"):
            with self.subTest(state=state):
                job = self.bring_to(state)
                self.assertTrue(jobs.is_terminal(job))
                for event in EVENTS:
                    with self.assertRaises(jobs.InvalidTransition):
                        jobs.apply(job["id"], event)

    def test_an_unknown_event_or_job_is_refused(self):
        job = self.bring_to("running")
        with self.assertRaises(jobs.InvalidTransition):
            jobs.apply(job["id"], "exploded")
        with self.assertRaises(jobs.InvalidTransition):
            jobs.apply("nope", "started")

    def test_completion_keeps_the_result_and_failure_keeps_the_error(self):
        done = self.bring_to("running")
        jobs.complete(done["id"], {"found": 3, "cheapest": 189})
        self.assertEqual(jobs.get(done["id"])["result"],
                         {"found": 3, "cheapest": 189})
        broke = self.bring_to("running")
        jobs.fail(broke["id"], "the store hung up")
        self.assertEqual(jobs.get(broke["id"])["error"],
                         {"reason": "the store hung up"})
        gone = self.bring_to("running")
        jobs.cancel(gone["id"], by="chris")
        self.assertEqual(jobs.get(gone["id"])["state"], "cancelled")
        self.assertEqual(jobs.get(gone["id"])["error"],
                         {"reason": "cancelled", "by": "chris"})


class TheLedgerIsHonest(Sandbox):

    def test_every_event_carries_the_shared_envelope(self):
        job = self.bring_to("completed")
        for row in self.rows():
            self.assertEqual(set(row), {"event_id", "job_id", "event", "at",
                                        "seq", "payload"})
            self.assertEqual(row["job_id"], job["id"])
        self.assertEqual([r["event"] for r in self.rows()],
                         ["requested", "started", "completed"])
        self.assertEqual([r["seq"] for r in self.rows()], [1, 2, 3])

    def test_replaying_an_event_by_id_changes_nothing(self):
        job = self.bring_to("running")
        first = jobs.apply(job["id"], "progress", {"progress": {"done": 1}},
                           event_id="evt-1")
        lines = len(self.rows())
        self.now += 5
        again = jobs.apply(job["id"], "progress", {"progress": {"done": 99}},
                           event_id="evt-1")
        self.assertEqual(again, first)
        self.assertEqual(len(self.rows()), lines)
        self.assertEqual(jobs.get(job["id"])["progress"], {"done": 1})

    def test_asking_twice_for_the_same_job_id_makes_one_job(self):
        a = jobs.request("scout", "one", requested_by="chris",
                         job_id="msg-42")
        b = jobs.request("scout", "one again", requested_by="chris",
                         job_id="msg-42")
        self.assertEqual(a, b)
        self.assertEqual(len(jobs.list_jobs()), 1)
        self.assertEqual(len(self.rows()), 1)

    def test_a_corrupt_line_loses_one_event_not_the_ledger(self):
        job = self.bring_to("running")
        with self.file.open("a") as fh:
            fh.write("{not json\n")
        jobs.progress(job["id"], done=1)
        self.assertEqual(jobs.get(job["id"])["progress"], {"done": 1})
        self.assertEqual(jobs.get(job["id"])["state"], "running")

    def test_the_ledger_does_not_grow_forever(self):
        for what, value in (("ROTATE_AT", 30), ("KEEP_FINISHED", 4)):
            p = mock.patch.object(jobs, what, value)
            p.start()
            self.addCleanup(p.stop)
        live = self.bring_to("running")
        first_done = self.bring_to("completed")
        for _ in range(40):
            self.now += 1
            self.bring_to("completed")
        self.assertLessEqual(len(self.rows()), jobs.ROTATE_AT)
        self.assertEqual(jobs.get(live["id"])["state"], "running")
        self.assertEqual(len(jobs.active()), 1)
        # The oldest finished job is gone, which is the point of a bound; the
        # most recent ones are still readable.
        self.assertIsNone(jobs.get(first_done["id"]))
        finished = [j for j in jobs.list_jobs() if jobs.is_terminal(j)]
        self.assertGreaterEqual(len(finished), jobs.KEEP_FINISHED)
        self.assertEqual(finished[0]["state"], "completed")


if __name__ == "__main__":
    unittest.main()
