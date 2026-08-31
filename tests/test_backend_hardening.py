"""Contracts for the quiet failures that only show up after days of uptime."""
from __future__ import annotations

import asyncio
import io
import multiprocessing
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from tests import support  # dev profile before actuator imports  # noqa: F401

import server
from homectl import cloud, config, costs, live, speech


def _increment_state(path: str, rounds: int) -> None:
    """A separate daemon process contending for the shared state file."""
    from homectl import config as child_config

    child_config.STATE_FILE = Path(path)
    for _ in range(rounds):
        def increment(state: dict) -> None:
            state["count"] = int(state.get("count", 0)) + 1

        child_config.mutate_state(increment)


class SpeakingGateRecoveryTests(unittest.TestCase):
    def test_a_dead_server_does_not_leave_the_room_deaf_for_two_minutes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "speaking_until"
            flag.write_text("1120")
            with (mock.patch.object(speech, "SPEAK_FLAG", flag),
                  redirect_stderr(io.StringIO())):
                self.assertTrue(speech.clear_stale_speaking_flag(now=1000))
            self.assertEqual(float(flag.read_text()), 0.0)

    def test_a_broken_speaking_stamp_reports_once_instead_of_disappearing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "missing" / "speaking_until"
            stderr = io.StringIO()
            with (mock.patch.object(speech, "SPEAK_FLAG", flag),
                  mock.patch.object(speech, "_SPEAK_WRITE_ERROR_REPORTED", False),
                  redirect_stderr(stderr)):
                self.assertFalse(speech._mark_speaking(time.time() + 1))
                self.assertFalse(speech._mark_speaking(time.time() + 1))
            self.assertEqual(stderr.getvalue().count(
                "speech: cannot write speaking flag"), 1)


class SharedStateTransactionTests(unittest.TestCase):
    def test_two_daemons_do_not_overwrite_each_others_updates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            with mock.patch.object(config, "STATE_FILE", state_file):
                config.write_state({"count": 0, "kept": "yes"})
            ctx = multiprocessing.get_context("spawn")
            processes = [ctx.Process(target=_increment_state,
                                     args=(str(state_file), 30))
                         for _ in range(4)]
            for process in processes:
                process.start()
            for process in processes:
                process.join(10)
                self.assertEqual(process.exitcode, 0)
            with mock.patch.object(config, "STATE_FILE", state_file):
                state = config.read_state()
            self.assertEqual(state["count"], 120)
            self.assertEqual(state["kept"], "yes")

    def test_the_last_govee_call_cannot_be_spent_twice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            with (mock.patch.object(config, "STATE_FILE", state_file),
                  mock.patch.object(config, "CLOUD_DAILY_BUDGET", 7),
                  mock.patch.object(config, "CLOUD_RESERVE", 0)):
                def spend() -> bool:
                    try:
                        cloud._budget_check_and_count()
                        return True
                    except RuntimeError:
                        return False

                with ThreadPoolExecutor(max_workers=12) as pool:
                    outcomes = list(pool.map(lambda _: spend(), range(20)))
                self.assertEqual(sum(outcomes), 7)
                self.assertEqual(cloud.usage_today()["count"], 7)


class RoomSnapshotTruthTests(unittest.TestCase):
    def test_an_old_snapshot_names_its_age_and_refreshes(self) -> None:
        with (mock.patch.object(server, "_ROOM_SNAPSHOT_VALUE",
                               "bed lamp: on"),
              mock.patch.object(server, "_ROOM_SNAPSHOT_AT", 100.0),
              mock.patch.object(server.time, "time", return_value=200.0),
              mock.patch.object(server, "_schedule_room_snapshot_refresh") as refresh):
            value = server._room_snapshot()
        self.assertIn("STALE room snapshot (100s old", value)
        self.assertIn("bed lamp: on", value)
        refresh.assert_called_once_with()


class LiveCostCeilingTests(unittest.TestCase):
    def test_the_monthly_ceiling_refuses_another_live_session(self) -> None:
        with (mock.patch.dict(config.ENV,
                              {"LIVE_MONTHLY_CEILING_USD": "10"}),
              mock.patch.object(costs, "gemini",
                                return_value={"spent": 10.25})):
            status = costs.live_budget()
            self.assertTrue(status["blocked"])
            with self.assertRaisesRegex(RuntimeError,
                                        "monthly ceiling reached"):
                costs.require_live_budget()

    def test_live_checks_the_ceiling_before_opening_audio_or_the_sdk(self) -> None:
        session = object.__new__(live.LiveSession)
        with mock.patch.object(
                costs, "require_live_budget",
                side_effect=RuntimeError("using the local voice path")):
            with self.assertRaisesRegex(RuntimeError, "local voice path"):
                asyncio.run(session.run())


if __name__ == "__main__":
    unittest.main()
