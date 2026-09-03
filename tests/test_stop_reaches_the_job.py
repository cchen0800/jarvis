""""Stop" reaches the active job without waiting on a model (CORE-03).

The light show, the music and a running scroll already stop from a regex in
the fast lane, with no model in the way. A background job is about to be
the longest-running thing Jarvis does, so "stop" has to reach it the same
way: a ledger write and a wake-up, not a plan.

What this file guards:

- `jobs.stop` cancels every live job, by name, in one call, with the brain
  unreachable. A worker thread blocked on its job's stop signal lets go
  within a second.
- A worker in another process sees the cancellation on its next cheap read
  of the ledger; nothing in memory is needed.
- A job that is already over is left alone, and a stop with nothing running
  says so and is not an error.
- One job can be stopped by id without touching the others.
- The words: bare "stop", "cancel that", "stop the search" are stop commands.
  "Stop the music" and "stop following the screen" are not: those lanes
  already exist and mean something else.
"""
from __future__ import annotations

import importlib
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import brain
from homectl import ambient, jobs, voice_intents


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch()

    def _patch(self):
        p = mock.patch.object(jobs, "FILE", Path(self.tmp.name) / "jobs.jsonl")
        p.start()
        self.addCleanup(p.stop)

    def restart(self):
        global jobs
        jobs = importlib.reload(jobs)
        self._patch()

    def running(self, goal: str = "find three cheap monitors") -> dict:
        job = jobs.request("scout", goal, requested_by="chris")
        return jobs.start(job["id"])


def _brain_is_off():
    raise AssertionError("a stop must not ask the model")


class StopReachesTheWorker(Sandbox):

    def test_stop_cancels_the_live_job_and_frees_its_worker_at_once(self):
        job = self.running()
        signal = jobs.watch(job["id"])
        let_go = threading.Event()

        def worker():
            # A real worker blocks on this between steps.
            if signal.wait(timeout=5):
                let_go.set()

        threading.Thread(target=worker, daemon=True).start()
        with mock.patch.object(brain, "ask", _brain_is_off, create=True), \
                mock.patch.object(ambient, "brain", _brain_is_off, create=True):
            t0 = time.monotonic()
            out = jobs.stop(by="chris")
            took = time.monotonic() - t0

        self.assertTrue(let_go.wait(timeout=1.0), "the worker did not let go")
        self.assertLess(took, 1.0)
        self.assertEqual(out["stopped"], [job["id"]])
        again = jobs.get(job["id"])
        self.assertEqual(again["state"], "cancelled")
        self.assertEqual(again["error"], {"reason": "cancelled", "by": "chris"})
        self.assertTrue(jobs.should_stop(job["id"]))

    def test_stop_reaches_every_live_job_and_leaves_finished_ones_alone(self):
        a = self.running("one")
        b = jobs.request("call", "two", requested_by="chris")       # queued
        c = self.running("three")
        jobs.wait_for_chris(c["id"], "which colour?")
        d = self.running("four")
        jobs.complete(d["id"], {"found": 1})
        out = jobs.stop(by="chris")
        self.assertEqual(sorted(out["stopped"]),
                         sorted([a["id"], b["id"], c["id"]]))
        self.assertEqual(jobs.active(), [])
        self.assertEqual(jobs.get(d["id"])["state"], "completed")

    def test_a_stop_with_nothing_running_is_quiet_not_an_error(self):
        out = jobs.stop(by="chris")
        self.assertEqual(out, {"ok": True, "stopped": [], "by": "chris"})

    def test_one_job_can_be_stopped_by_id(self):
        a = self.running("one")
        b = self.running("two")
        out = jobs.stop(by="chris", job_id=a["id"])
        self.assertEqual(out["stopped"], [a["id"]])
        self.assertEqual(jobs.get(b["id"])["state"], "running")
        self.assertFalse(jobs.should_stop(b["id"]))

    def test_stopping_an_unknown_or_finished_job_by_id_stops_nothing(self):
        d = self.running("four")
        jobs.complete(d["id"], {"found": 1})
        self.assertEqual(jobs.stop(by="chris", job_id=d["id"])["stopped"], [])
        self.assertEqual(jobs.stop(by="chris", job_id="nope")["stopped"], [])

    def test_a_worker_in_another_process_sees_the_stop_on_its_next_read(self):
        job = self.running()
        jobs.stop(by="chris")
        # The other process: no module memory, only the file.
        self.restart()
        self.assertTrue(jobs.should_stop(job["id"]))
        self.assertEqual(jobs.get(job["id"])["state"], "cancelled")

    def test_a_watch_on_a_job_already_over_is_already_set(self):
        job = self.running()
        jobs.cancel(job["id"], by="chris")
        self.assertTrue(jobs.watch(job["id"]).is_set())
        self.assertTrue(jobs.should_stop("nope"), "no job means nothing to do")

    def test_a_job_that_finishes_frees_its_watchers_too(self):
        job = self.running()
        signal = jobs.watch(job["id"])
        jobs.complete(job["id"], {"found": 1})
        self.assertTrue(signal.is_set())
        self.assertTrue(jobs.should_stop(job["id"]))


class TheWords(unittest.TestCase):

    def test_these_are_stop_commands(self):
        for said in ("stop", "Stop.", "stop that", "stop it", "cancel",
                     "cancel that", "cancel it", "stop the search",
                     "stop the job", "cancel the call", "stop the scout",
                     "stop looking", "stop calling", "jarvis stop",
                     "hey jarvis, cancel that", "okay stop", "stop please",
                     "never mind", "forget it"):
            with self.subTest(said=said):
                self.assertTrue(voice_intents.is_stop_command(said))

    def test_these_belong_to_other_lanes(self):
        for said in ("stop the music", "stop the song", "pause",
                     "stop following the screen", "stop matching the tv",
                     "stop the light show", "stop scrolling",
                     "stop talking", "stop the video", "be quiet",
                     "stop at the store on the way", "what does stop mean",
                     "don't stop", "stop the lights", ""):
            with self.subTest(said=said):
                self.assertFalse(voice_intents.is_stop_command(said))


if __name__ == "__main__":
    unittest.main()
