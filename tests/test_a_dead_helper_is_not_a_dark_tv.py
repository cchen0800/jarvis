"""A helper that died is not a TV that is off.

Chris, 2026-11-01: the phone could not turn the bedroom TV on all day, and
he blamed the living room, which was down too. Neither room was the cause.

At 03:18 the Mini's network dropped for a moment. From then on every
program the server started (adb above all) crashed before it ran. Each
call came back with no words and a negative exit code, the read took the
empty answer for "the screen is off", and Turn on failed fourteen times.
A fresh process read the TV as on, playing Netflix.

Three things hold now:

1. adb killed before it ran is a dead link, in both rooms, so the phone
   says the TV is not answering instead of showing a lit TV as off.
2. The TV's own "Failed to write while dumping service" (a grep that stops
   reading early) is not adb's trouble: it made half the reads of a TV on
   Netflix come back as "not answering".
3. The server checks every half minute that it can still start a program,
   and exits for launchd to start it fresh when it cannot, twice in a row.
"""
from __future__ import annotations

import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import firetv, livingtv


class ADeadHelperIsADeadLink(unittest.TestCase):
    def test_bedroom_adb_killed_before_it_ran(self) -> None:
        # SIGSEGV in the child of the fork: code -11, nothing said.
        self.assertTrue(firetv._link_down(-11, "", ""))

    def test_living_room_adb_killed_before_it_ran(self) -> None:
        self.assertTrue(livingtv._down(-11, ""))

    def test_a_dead_helper_reads_as_not_answering_not_off(self) -> None:
        done = mock.Mock(returncode=-11, stdout="", stderr="")
        with mock.patch.object(firetv.devmode, "faking", lambda what: False), \
             mock.patch.object(firetv, "_repair", lambda: False), \
             mock.patch.object(firetv.subprocess, "run", return_value=done):
            got = firetv.read()
        self.assertFalse(got["reachable"])
        self.assertIsNone(got["awake"])


class TheTvsDumpWarningIsNotAdbs(unittest.TestCase):
    # Read from the Mini on 2026-11-01 at 21:07, the TV on Netflix: the
    # input grep found nothing (exit 1) and dumpsys complained on stderr.
    WARN = "Failed to write while dumping service activity: Broken pipe\n"

    def test_the_warning_with_a_grep_that_found_nothing(self) -> None:
        self.assertFalse(firetv._link_down(1, "  mScreenState=ON\n", self.WARN))

    def test_adbs_own_trouble_still_counts_beside_it(self) -> None:
        self.assertTrue(firetv._link_down(1, "", self.WARN + "adb: device offline\n"))


class TheServerChecksItCanStartAHelper(unittest.TestCase):
    def run_check(self, codes: list[int]) -> tuple[list, mock.Mock]:
        runs = iter(mock.Mock(returncode=c) for c in codes)
        slept = []

        def sleep(s: float) -> None:
            slept.append(s)
            if len(slept) > len(codes):
                raise StopIteration     # end the endless loop

        with mock.patch.object(server.time, "sleep", sleep), \
             mock.patch.object(server.subprocess, "run", lambda *a, **k: next(runs)), \
             mock.patch.object(server.config, "ENV", {}), \
             mock.patch.object(server.os, "_exit", side_effect=SystemExit) as exit_:
            try:
                server._spawn_check()
            except (StopIteration, SystemExit):
                pass
        return slept, exit_

    def test_one_crash_is_not_enough(self) -> None:
        _, exit_ = self.run_check([-11, 0, -11, 0])
        exit_.assert_not_called()

    def test_two_crashes_in_a_row_restart_the_server(self) -> None:
        _, exit_ = self.run_check([0, -11, -11])
        exit_.assert_called_once_with(1)

    def test_a_dev_run_only_says_so(self) -> None:
        runs = iter([mock.Mock(returncode=-11)] * 2)
        with mock.patch.object(server.time, "sleep"), \
             mock.patch.object(server.subprocess, "run", lambda *a, **k: next(runs)), \
             mock.patch.object(server.config, "ENV", {"JARVIS_PROFILE": "dev"}), \
             mock.patch.object(server.os, "_exit") as exit_:
            server._spawn_check()
        exit_.assert_not_called()


if __name__ == "__main__":
    unittest.main()
