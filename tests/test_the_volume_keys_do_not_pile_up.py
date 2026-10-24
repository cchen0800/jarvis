"""The bedroom's volume keys answer at once, and the link to the TV stays up.

Chris, 2026-10-02, after trying the TV himself: "sound is very buggy."

Two faults, both measured on the Mini that night.

1. A volume key costs the TV about a second (Fire OS starts a Java process
   for every `input` call). Each tap was sent by itself and waited for, with
   every other press of the remote waiting behind it. Five quick taps took
   five seconds. Taps are now collected and sent together in the background.

2. The room asks the TV "which input is on" every few seconds. That is a
   grep, and grep exits 1 when the TV shows one of its own apps. The exit
   code counted as a dead link, so the adb server was killed and started
   again on every poll: about every seven seconds while he watched the TV's
   own YouTube, 54,000 times in five weeks. A volume key sent during a
   restart was late, lost or sent twice.
"""
from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import firetv, tvlock


class OnlyADeadLinkIsRepaired(unittest.TestCase):
    def test_a_grep_that_found_nothing_is_an_answer(self) -> None:
        # Measured on the TV: exit 1, and no words at all.
        self.assertFalse(firetv._link_down(1, "", ""))

    def test_a_clean_answer_is_an_answer(self) -> None:
        self.assertFalse(firetv._link_down(0, "mScreenState=ON\n", ""))

    def test_what_adb_says_when_it_cannot_reach_the_tv(self) -> None:
        for err in ("adb: device offline", "adb: device '192.168.1.125:5555' not found",
                    "error: no devices/emulators found",
                    "* daemon not running; starting now at tcp:5037",
                    "cannot connect to daemon at tcp:5037: Connection refused"):
            with self.subTest(err=err):
                self.assertTrue(firetv._link_down(1, "", err))

    def test_the_tvs_own_answer_is_never_mistaken_for_adbs_trouble(self) -> None:
        # An app with "offline" in its name on the screen is not a dead link.
        top = "mResumedActivity: ActivityRecord{1 u0 com.example.offline/.NotFoundActivity t1}"
        self.assertFalse(firetv._link_down(0, top, ""))

    def test_a_call_cut_off_by_a_dying_server(self) -> None:
        # Measured the same night: exit 255, no words.
        self.assertTrue(firetv._link_down(255, "", ""))

    def run_adb(self, code: int, out: str = "", err: str = "", on_network: bool = True):
        done = mock.Mock(returncode=code, stdout=out, stderr=err)
        with mock.patch.object(firetv.devmode, "faking", lambda what: False), \
             mock.patch.object(firetv, "_on_network", lambda timeout=1.0: on_network), \
             mock.patch.object(firetv.subprocess, "run", return_value=done) as run, \
             mock.patch.object(firetv.time, "sleep"):
            firetv._REPAIRED.update(at=0.0, killed=0.0)
            try:
                return firetv._adb("shell", "x"), run
            except RuntimeError as e:
                return e, run

    def test_asking_which_input_is_on_never_restarts_the_server(self) -> None:
        got, run = self.run_adb(1)
        self.assertEqual(got, "")
        self.assertEqual(run.call_count, 1, "a grep with no match restarted adb")
        self.assertNotIn("kill-server", str(run.call_args_list))

    def test_a_dead_link_is_still_repaired_once(self) -> None:
        # The TV answers, and adb cannot reach it: the macOS fault.
        got, run = self.run_adb(1, err="adb: device offline")
        self.assertIsInstance(got, RuntimeError)
        calls = [c.args[0] for c in run.call_args_list]
        self.assertEqual(sum("kill-server" in c for c in calls), 1)
        self.assertEqual(sum("connect" in c for c in calls), 2)

    def test_a_tv_off_the_network_never_restarts_the_server(self) -> None:
        # 2026-10-23: the bedroom TV had been off the network for six days,
        # and every poll restarted the server the living room TV shares.
        got, run = self.run_adb(1, err="adb: device '192.168.1.125:5555' not found",
                                on_network=False)
        self.assertIsInstance(got, RuntimeError)
        self.assertEqual(run.call_count, 1, "a TV off the network got a repair")
        self.assertNotIn("kill-server", str(run.call_args_list))

    def test_a_fresh_connect_that_works_leaves_the_server_alone(self) -> None:
        def answer(cmd, **kw):
            if "connect" in cmd:
                return mock.Mock(returncode=0, stdout="connected to 192.168.1.125:5555", stderr="")
            return mock.Mock(returncode=1, stdout="", stderr="adb: device offline")
        with mock.patch.object(firetv, "_on_network", lambda timeout=1.0: True), \
             mock.patch.object(firetv.subprocess, "run", side_effect=answer) as run, \
             mock.patch.object(firetv.time, "sleep"):
            firetv._REPAIRED.update(at=0.0, killed=0.0)
            self.assertTrue(firetv._repair())
        self.assertNotIn("kill-server", str(run.call_args_list))

    def test_the_server_restarts_at_most_once_a_minute(self) -> None:
        failed = mock.Mock(returncode=1, stdout="", stderr="failed to connect")
        with mock.patch.object(firetv, "_on_network", lambda timeout=1.0: True), \
             mock.patch.object(firetv.subprocess, "run", return_value=failed) as run, \
             mock.patch.object(firetv.time, "sleep"):
            firetv._REPAIRED.update(at=0.0, killed=0.0)
            firetv._repair()
            firetv._REPAIRED["at"] = 0.0     # past the two-second guard
            firetv._repair()
        self.assertEqual(sum("kill-server" in c.args[0] for c in run.call_args_list), 1)

    def test_two_threads_do_not_both_restart_it(self) -> None:
        # Two servers started in the same moment fight over the port, and one
        # aborts: the adb crash reports on the Mini.
        failed = mock.Mock(returncode=1, stdout="", stderr="failed to connect")
        with mock.patch.object(firetv, "_on_network", lambda timeout=1.0: True), \
             mock.patch.object(firetv.subprocess, "run", return_value=failed) as run, \
             mock.patch.object(firetv.time, "sleep"):
            firetv._REPAIRED.update(at=0.0, killed=0.0)
            firetv._repair()
            firetv._repair()
        self.assertEqual(sum("kill-server" in c.args[0] for c in run.call_args_list), 1)


class VolumeTapsRideTogether(unittest.TestCase):
    def setUp(self) -> None:
        with firetv._VOLUME_COND:
            firetv._VOLUME_TAPS.clear()
        self.sent: list[tuple] = []
        self.gate = threading.Event()

        def slow_keys(*names):
            self.sent.append(names)
            self.gate.wait(2)           # the TV is busy with this call

        p = mock.patch.object(firetv, "_keys", slow_keys)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.gate.set)

    def settle(self, calls: int) -> None:
        deadline = time.time() + 3
        while len(self.sent) < calls and time.time() < deadline:
            time.sleep(0.01)

    def test_a_tap_answers_before_the_tv_does(self) -> None:
        t0 = time.time()
        got = firetv.volume_soon("up")
        self.assertLess(time.time() - t0, 0.2, "the tap waited for the TV")
        self.assertEqual(got, {"ok": True, "volume": "up"})

    def test_the_first_tap_leaves_at_once_and_the_rest_ride_in_one_call(self) -> None:
        firetv.volume_soon("up")
        self.settle(1)
        for _ in range(4):
            firetv.volume_soon("up")
        self.gate.set()
        self.settle(2)
        self.assertEqual(self.sent[0], ("KEYCODE_VOLUME_UP",))
        self.assertEqual(self.sent[1], ("KEYCODE_VOLUME_UP",) * 4)

    def test_an_up_and_a_down_that_have_not_left_cancel(self) -> None:
        firetv.volume_soon("up")
        self.settle(1)                  # the worker is busy with the first
        for tap in ("up", "up", "down", "mute", "mute"):
            firetv.volume_soon(tap)
        self.gate.set()
        self.settle(2)
        self.assertEqual(self.sent[1], ("KEYCODE_VOLUME_UP",))

    def test_a_stuck_finger_cannot_queue_a_hundred_steps(self) -> None:
        firetv.volume_soon("up")
        self.settle(1)
        for _ in range(100):
            firetv.volume_soon("up")
        with firetv._VOLUME_COND:
            self.assertLessEqual(len(firetv._VOLUME_TAPS), firetv.VOLUME_WAITING)

    def test_a_locked_tv_is_still_refused(self) -> None:
        with mock.patch.object(tvlock, "locked", lambda: True), \
             mock.patch.object(tvlock, "refuse", lambda what: {"ok": False, "locked": True}):
            self.assertTrue(firetv.volume_soon("up")["locked"])
        self.assertEqual(self.sent, [])

    def test_the_remote_uses_the_quick_way(self) -> None:
        with mock.patch.object(firetv, "volume_soon", return_value={"ok": True}) as soon, \
             mock.patch.object(firetv, "volume") as slow:
            server._tvos_volume("down")
        soon.assert_called_once_with("down")
        slow.assert_not_called()


if __name__ == "__main__":
    unittest.main()
