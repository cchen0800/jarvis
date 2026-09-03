"""Replaying the same completion event does not send or store a result twice
(CORE-02).

A job that finishes has two effects: the ledger stores the result, and Chris
gets one written message. Both arrive through the same door,
`results.finish`, whatever finished the job: a worker thread, a retried
webhook, a process that restarted and replayed its last step. Two of those
must not become two texts. Nothing in this room retries an external effect
because it is unsure whether the first one landed; it records that it is
unsure and says so.

What this file guards:

- The same finish twice, by event id, stores one result and sends one
  message. A finish with a fresh event id on a finished job is refused, and
  still sends nothing.
- A crash between the ledger and the outbox replays cleanly: one message.
- A transport that fails leaves a `failed` record that never reads as sent,
  and is retryable with the same key. A transport that times out is a
  failure with that reason. A transport that may or may not have delivered
  leaves `uncertain`, and a replay does not send again.
- The outbox is on disk; a fresh process reads the same records.
- Dev mode loads only the fake transport. A real transport name is refused,
  and none exists to load: spec.md defers that decision to Chris.
- The written result is complete, in the house style, and the message
  carries the job's id so "that result" can be found again.
"""
from __future__ import annotations

import importlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import devmode, jobs, messaging, results


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 2_000_000.0
        self.fake = messaging.FakeTransport()
        self._patch()

    def _patch(self):
        for target, name, value in (
                (jobs, "FILE", Path(self.tmp.name) / "jobs.jsonl"),
                (jobs, "now", lambda: self.now),
                (messaging, "FILE", Path(self.tmp.name) / "outbox.jsonl"),
                (messaging, "now", lambda: self.now),
                (messaging, "_TRANSPORT", self.fake)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def restart(self):
        global jobs, messaging, results
        jobs = importlib.reload(jobs)
        messaging = importlib.reload(messaging)
        results = importlib.reload(results)
        self._patch()

    def running_job(self) -> dict:
        job = jobs.request("scout", "find three cheap monitors",
                           requested_by="chris")
        return jobs.start(job["id"])

    def outbox_rows(self) -> list[dict]:
        path = Path(self.tmp.name) / "outbox.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]

    def completed_events(self, job_id: str) -> list[dict]:
        path = Path(self.tmp.name) / "jobs.jsonl"
        return [r for r in (json.loads(l) for l in path.read_text().splitlines())
                if r["job_id"] == job_id and r["event"] == "completed"]


class OneFinishOneMessage(Sandbox):

    def test_the_same_finish_twice_sends_once_and_stores_once(self):
        job = self.running_job()
        first = results.finish(job["id"], {"found": 3, "cheapest": 189},
                               event_id="evt-7")
        self.now += 5
        again = results.finish(job["id"], {"found": 3, "cheapest": 189},
                               event_id="evt-7")

        self.assertEqual(first["job"]["state"], "completed")
        self.assertEqual(again["job"], first["job"])
        self.assertEqual(again["message"], first["message"])
        self.assertTrue(again["replayed"])
        self.assertFalse(first["replayed"])
        self.assertEqual(len(self.fake.sent), 1)
        self.assertEqual(len(messaging.outbox()), 1)
        self.assertEqual(len(self.completed_events(job["id"])), 1)
        self.assertEqual(jobs.get(job["id"])["result"],
                         {"found": 3, "cheapest": 189})

    def test_a_fresh_finish_on_a_finished_job_is_refused_and_sends_nothing(self):
        job = self.running_job()
        results.finish(job["id"], {"found": 3}, event_id="evt-7")
        with self.assertRaises(jobs.InvalidTransition):
            results.finish(job["id"], {"found": 99}, event_id="evt-8")
        self.assertEqual(len(self.fake.sent), 1)
        self.assertEqual(jobs.get(job["id"])["result"], {"found": 3})

    def test_a_crash_between_the_ledger_and_the_outbox_replays_cleanly(self):
        job = self.running_job()
        # The worker wrote the ledger and died before reporting.
        jobs.complete(job["id"], {"found": 3}, event_id="evt-7")
        self.restart()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(out["job"]["state"], "completed")
        self.assertEqual(out["message"]["state"], "sent")
        self.assertEqual(len(self.fake.sent), 1)
        # And a second replay after that is quiet.
        results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(len(self.fake.sent), 1)

    def test_the_message_names_the_job_and_carries_the_whole_result(self):
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3, "cheapest": "$189 at Best Buy"},
                             event_id="evt-7")
        msg = out["message"]
        self.assertEqual(msg["to"], "chris")
        self.assertEqual(msg["kind"], "job_result")
        self.assertEqual(msg["job_id"], job["id"])
        self.assertIn("find three cheap monitors", msg["body"])
        self.assertIn("$189 at Best Buy", msg["body"])
        self.assertIn("found: 3", msg["body"])
        self.assertEqual(self.fake.sent[0]["body"], msg["body"])
        self.assertNotIn("—", msg["body"])

    def test_a_failed_job_reports_its_failure_once_too(self):
        job = self.running_job()
        out = results.finish(job["id"], None, error="the store hung up",
                             event_id="evt-9")
        self.assertEqual(out["job"]["state"], "failed")
        self.assertIn("the store hung up", out["message"]["body"])
        results.finish(job["id"], None, error="the store hung up",
                       event_id="evt-9")
        self.assertEqual(len(self.fake.sent), 1)


class TheOutboxIsHonest(Sandbox):

    def test_a_failed_send_never_reads_as_sent_and_can_be_retried(self):
        self.fake.mode = "fail"
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(out["job"]["state"], "completed")
        self.assertEqual(out["message"]["state"], "failed")
        self.assertEqual(out["message"]["attempts"], 1)
        self.assertIn("refused", out["message"]["error"])
        self.assertEqual(self.fake.sent, [])

        self.fake.mode = "ok"
        self.now += 60
        retried = messaging.retry(out["message"]["key"])
        self.assertEqual(retried["state"], "sent")
        self.assertEqual(retried["attempts"], 2)
        self.assertEqual(len(self.fake.sent), 1)
        # The replayed finish sees the sent record and stays quiet.
        results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(len(self.fake.sent), 1)

    def test_a_timeout_is_a_failure_with_its_reason(self):
        self.fake.mode = "timeout"
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(out["message"]["state"], "failed")
        self.assertIn("timeout", out["message"]["error"])

    def test_an_uncertain_delivery_is_not_retried_on_replay(self):
        self.fake.mode = "uncertain"
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(out["message"]["state"], "uncertain")
        self.assertEqual(len(self.fake.sent), 1)
        results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.assertEqual(len(self.fake.sent), 1)
        self.assertEqual(messaging.outbox()[0]["state"], "uncertain")
        # Only a person may decide to try again.
        with self.assertRaises(messaging.NotRetryable):
            messaging.retry(out["message"]["key"])
        self.assertEqual(len(self.fake.sent), 1)

    def test_a_sent_message_is_not_retryable(self):
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        with self.assertRaises(messaging.NotRetryable):
            messaging.retry(out["message"]["key"])
        self.assertEqual(len(self.fake.sent), 1)

    def test_the_outbox_survives_a_restart(self):
        job = self.running_job()
        out = results.finish(job["id"], {"found": 3}, event_id="evt-7")
        self.restart()
        rows = messaging.outbox()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["key"], out["message"]["key"])
        self.assertEqual(rows[0]["state"], "sent")
        self.assertEqual(rows[0]["receipt"], out["message"]["receipt"])

    def test_every_outbox_line_carries_the_envelope(self):
        job = self.running_job()
        results.finish(job["id"], {"found": 3}, event_id="evt-7")
        for row in self.outbox_rows():
            self.assertEqual(set(row), {"key", "to", "kind", "body", "job_id",
                                        "state", "attempts", "receipt",
                                        "error", "at"})
        self.assertEqual([r["state"] for r in self.outbox_rows()],
                         ["sending", "sent"])


class DevModeHasNoRealTransport(unittest.TestCase):

    def test_dev_mode_fakes_messages(self):
        self.assertTrue(devmode.faking("messages"))

    def test_dev_mode_loads_only_the_fake(self):
        with mock.patch.object(messaging, "_TRANSPORT", None):
            self.assertIsInstance(messaging.transport(), messaging.FakeTransport)

    def test_a_real_transport_name_is_refused_in_dev(self):
        for name in ("imessage", "telegram", "twilio", "sms"):
            with self.subTest(name=name):
                with mock.patch.object(messaging, "_TRANSPORT", None), \
                        mock.patch.dict(messaging.config.ENV,
                                        {"MESSAGING_TRANSPORT": name}):
                    with self.assertRaises(messaging.RealTransportRefused):
                        messaging.transport()

    def test_no_real_transport_exists_to_load_yet(self):
        # Deferred decision 1 in spec.md. When Chris picks one, this test is
        # replaced by the one that proves the fake and the real share a door.
        self.assertEqual(messaging.REAL_TRANSPORTS, {})


if __name__ == "__main__":
    unittest.main()
