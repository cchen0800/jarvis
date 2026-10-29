"""Fast TV keys: the key message, the link, and the fall back to the old way.

A pretend TV program listens on a local socket the way the scrcpy server
answers through an adb forward. No TV and no adb are touched.
"""
import socket
import struct
import threading
import time
import unittest
from unittest import mock

from homectl import firetv, keysend, livingtv


class PretendTV:
    """Takes connections the way adb plus the scrcpy server do: the first
    `refuse` connections close at once (the program is not listening yet),
    the next one gets the one byte and then every key sent."""

    def __init__(self, refuse=0, answer=True):
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.refuse = refuse
        self.answer = answer
        self.got = bytearray()
        self.conn = None
        self.accepted = 0
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.accepted += 1
            if self.refuse > 0:
                self.refuse -= 1
                c.close()
                continue
            self.conn = c
            if self.answer:
                c.sendall(b"\x00")
            threading.Thread(target=self._read, args=(c,), daemon=True).start()

    def _read(self, c):
        while True:
            try:
                b = c.recv(4096)
            except OSError:
                return
            if not b:
                return
            self.got += b

    def keys(self, n, wait=1.0):
        deadline = time.time() + wait
        while len(self.got) < n * 28 and time.time() < deadline:
            time.sleep(0.01)
        out = []
        for i in range(0, len(self.got), 14):
            t, action, code, repeat, meta = struct.unpack(">BBiii", bytes(self.got[i:i + 14]))
            out.append((action, code))
        return out

    def hang_up(self):
        if self.conn:
            self.conn.close()

    def close(self):
        self.srv.close()


class FakeProc:
    def __init__(self):
        self.done = None

    def poll(self):
        return self.done

    def terminate(self):
        self.done = 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.done = -9


class KeySendTest(unittest.TestCase):
    def setUp(self):
        keysend._state["enabled"] = True
        self.addCleanup(keysend._state.update, enabled=False)
        self.tv = PretendTV()
        self.addCleanup(self.tv.close)
        self.sender = keysend.Sender("/no/adb", "tv:5555", "test")
        self.addCleanup(self.sender.close)
        self.adb_calls = []

        def adb(*args, timeout=8):
            self.adb_calls.append(args)
            if args[0] == "forward" and args[1] == "tcp:0":
                return f"{self.tv.port}\n"
            return ""
        mock.patch.object(self.sender, "_adb", side_effect=adb).start()
        mock.patch.object(self.sender, "_push").start()
        self.popen = mock.patch.object(keysend.subprocess, "Popen",
                                       side_effect=lambda *a, **k: FakeProc()).start()
        self.addCleanup(mock.patch.stopall)

    def test_message_is_the_servers_layout(self):
        self.assertEqual(keysend.message(224, 0), bytes([0, 0, 0, 0, 0, 224]) + bytes(8))
        self.assertEqual(keysend.press(4), keysend.message(4, 0) + keysend.message(4, 1))
        self.assertEqual(len(keysend.message(1, 1)), 14)

    def test_the_command_starts_no_picture_sound_or_power(self):
        cmd = keysend.command(0x1234)
        for part in ("video=false", "audio=false", "control=true", "power_on=false",
                     "cleanup=false", "clipboard_autosync=false", "scid=00001234",
                     f"Server {keysend.VERSION} "):
            self.assertIn(part, cmd)

    def test_off_unless_enabled(self):
        keysend._state["enabled"] = False
        self.assertFalse(self.sender.send(["KEYCODE_WAKEUP"]))
        self.popen.assert_not_called()

    def test_a_tv_not_named_keeps_the_old_way(self):
        keysend.enable(["bedroom"])
        self.addCleanup(keysend._state.update, rooms=None)
        self.assertFalse(self.sender.send(["KEYCODE_WAKEUP"]))
        self.popen.assert_not_called()
        self.assertTrue(keysend.enabled("bedroom"))

    def test_an_unlisted_key_goes_the_old_way(self):
        self.assertFalse(self.sender.send(["KEYCODE_NOT_A_KEY"]))
        self.popen.assert_not_called()

    def started(self):
        """Start the program the way the first key does, behind it, and
        wait until it runs."""
        self.sender.warm()
        deadline = time.time() + 3
        while not self.sender._alive() and time.time() < deadline:
            time.sleep(0.01)

    def test_a_key_never_waits_for_the_program_to_start(self):
        # 2026-10-23: a bedroom Off waited 11 s for a start after the TV slept.
        t0 = time.time()
        self.assertFalse(self.sender.send(["KEYCODE_SLEEP"]), "that key goes the old way")
        self.assertLess(time.time() - t0, 0.1)
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_WAKEUP"]))

    def test_a_socket_closed_by_another_thread_is_gone_not_an_error(self):
        # The full suite caught it on 2026-10-23: select() on a closed socket
        # raises ValueError, and firetv._key would have lost the key.
        self.started()
        self.sender._sock.close()
        self.assertFalse(self.sender._alive())
        self.assertFalse(self.sender.send(["KEYCODE_HOME"]))

    def test_keys_arrive_down_then_up_on_one_link(self):
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_WAKEUP"]))
        self.assertTrue(self.sender.send(["KEYCODE_DPAD_UP", "KEYCODE_DPAD_CENTER"]))
        self.assertEqual(self.tv.keys(3), [(0, 224), (1, 224), (0, 19), (1, 19), (0, 23), (1, 23)])
        self.assertEqual(self.sender.starts, 1)
        self.assertEqual(self.popen.call_count, 1)

    def test_waits_through_connections_adb_closes(self):
        self.tv.refuse = 2
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_HOME"]))
        self.assertEqual(self.tv.keys(1), [(0, 3), (1, 3)])
        self.assertEqual(self.tv.accepted, 3)

    def test_a_program_that_hung_up_is_started_again(self):
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_HOME"]))
        self.tv.keys(1)
        self.tv.hang_up()
        time.sleep(0.05)
        self.assertFalse(self.sender.send(["KEYCODE_BACK"]), "the old way, while it starts again")
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_BACK"]))
        self.assertEqual(self.sender.starts, 2)

    def test_a_failed_start_waits_before_the_next_try(self):
        self.tv.answer = False
        with mock.patch.object(keysend, "ANSWER_S", 0.2):
            self.assertFalse(self.sender.send(["KEYCODE_HOME"]))
            deadline = time.time() + 3
            while not self.sender._recently_failed() and time.time() < deadline:
                time.sleep(0.01)
            self.assertFalse(self.sender.send(["KEYCODE_HOME"]))
            time.sleep(0.1)
        self.assertEqual(self.popen.call_count, 1)
        self.assertIn("did not answer", self.sender.error)
        # The forward it made is taken down again.
        self.assertIn(("forward", "--remove", f"tcp:{self.tv.port}"), self.adb_calls)

    def test_a_start_stops_the_copies_left_on_the_tv_first(self):
        # 2026-10-28: 33 copies on the living room TV ate its memory, and the
        # TV dropped the PS5 every half minute.
        order = []
        self.sender._adb.side_effect = lambda *a, timeout=8: (
            order.append(a[:2]), self.adb_calls.append(a),
            f"{self.tv.port}\n" if a[:2] == ("forward", "tcp:0") else "")[-1]
        self.popen.side_effect = lambda *a, **k: (order.append("start"), FakeProc())[-1]
        self.started()
        self.assertTrue(self.sender._alive())
        sweep = ("shell", f"pkill -f '{keysend.LEFTOVER}'; true")
        self.assertIn(sweep, self.adb_calls)
        self.assertLess(order.index(sweep), order.index("start"))

    def test_the_sweep_matches_the_program_and_not_its_own_shell(self):
        program = ("app_process / com.genymobile.scrcpy.Server 5.0.1 scid=3c65325b"
                   " log_level=warn tunnel_forward=true")
        shell = f"sh -c pkill -f '{keysend.LEFTOVER}'; true"
        self.assertRegex(program, keysend.LEFTOVER)
        self.assertNotRegex(shell, keysend.LEFTOVER)

    def test_a_sweep_that_fails_does_not_stop_the_start(self):
        def adb(*args, timeout=8):
            if args[0] == "shell":
                raise RuntimeError("error: closed")
            return f"{self.tv.port}\n" if args[:2] == ("forward", "tcp:0") else ""
        self.sender._adb.side_effect = adb
        self.started()
        self.assertTrue(self.sender.send(["KEYCODE_HOME"]))

    def test_the_tidy_script_keeps_its_own_copy_and_stops_the_rest(self):
        script = keysend.tidy_script(0x3d09d21e)
        self.assertIn(f"pgrep -f '{keysend.LEFTOVER}'", script)
        self.assertIn("grep -q 'scid=3d09d21e'", script)
        self.assertIn("|| { kill $p && echo stopped $p; }", script)
        self.assertIn("/proc/meminfo", script)
        self.assertTrue(script.rstrip().endswith("true"), "a quiet pgrep is not a failure")

    def tidy_answer(self, out):
        def adb(*args, timeout=8):
            self.adb_calls.append(args)
            if args[0] == "shell" and "pgrep" in args[1]:
                return out
            return f"{self.tv.port}\n" if args[:2] == ("forward", "tcp:0") else ""
        self.sender._adb.side_effect = adb

    def test_tidy_counts_what_it_stopped_and_reads_the_memory(self):
        self.started()
        self.tidy_answer("stopped 16226\nstopped 16228\nMemAvailable:     527632 kB\n"
                         "SwapFree:         477936 kB\n")
        with mock.patch("sys.stderr") as err:
            self.assertEqual(self.sender.tidy(), 2)
        self.assertEqual(self.sender.strays, 2)
        self.assertEqual(self.sender.memory, {"available_mb": 515, "swap_free_mb": 466})
        self.assertIn("stopped 2 leftover", "".join(c.args[0] for c in err.write.call_args_list))
        self.assertTrue(self.sender._alive(), "its own copy keeps running")

    def test_tidy_says_when_the_tv_is_short_of_memory(self):
        self.started()
        self.tidy_answer("MemAvailable: 387236 kB\nSwapFree: 0 kB\n")
        with mock.patch("sys.stderr") as err:
            self.assertEqual(self.sender.tidy(), 0)
        self.assertIn("short of memory", "".join(c.args[0] for c in err.write.call_args_list))

    def test_tidy_before_any_start_asks_nothing(self):
        self.assertIsNone(self.sender.tidy())
        self.assertEqual(self.adb_calls, [])

    def test_a_running_program_tidies_once_per_tidy_s(self):
        self.started()
        self.tidy_answer("MemAvailable: 527632 kB\nSwapFree: 477936 kB\n")
        tidies = lambda: sum(1 for a in self.adb_calls if a[0] == "shell" and "pgrep" in a[1])
        self.sender.warm()
        time.sleep(0.05)
        self.assertEqual(tidies(), 0, "not right after the start: the sweep just ran")
        self.sender._tidied_at -= keysend.TIDY_S
        self.sender.warm()
        deadline = time.time() + 2
        while tidies() == 0 and time.time() < deadline:
            time.sleep(0.01)
        self.sender.warm()
        time.sleep(0.05)
        self.assertEqual(tidies(), 1)

    def test_warm_starts_it_in_the_background(self):
        self.sender.warm()
        deadline = time.time() + 2
        while self.sender.starts == 0 and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.sender.starts, 1)
        self.sender.warm()
        time.sleep(0.05)
        self.assertEqual(self.popen.call_count, 1)


class CallersFallBackTest(unittest.TestCase):
    def test_bedroom_key_uses_the_old_way_when_fast_fails(self):
        with mock.patch.object(firetv._FAST, "send", return_value=False), \
                mock.patch.object(firetv, "_adb", return_value="") as adb, \
                mock.patch.object(firetv.devmode, "faking", return_value=False):
            firetv._key("KEYCODE_SLEEP")
        adb.assert_called_once_with("shell", "input", "keyevent", "KEYCODE_SLEEP")

    def test_bedroom_key_skips_the_old_way_when_fast_works(self):
        with mock.patch.object(firetv._FAST, "send", return_value=True) as send, \
                mock.patch.object(firetv, "_adb", return_value="") as adb, \
                mock.patch.object(firetv.devmode, "faking", return_value=False):
            firetv._key("KEYCODE_SLEEP")
            firetv._keys("KEYCODE_DPAD_UP", "KEYCODE_DPAD_UP")
        adb.assert_not_called()
        self.assertEqual(send.call_count, 2)

    def test_living_room_key_falls_back(self):
        with mock.patch.object(livingtv._FAST, "send", return_value=False), \
                mock.patch.object(livingtv, "_adb", return_value="") as adb:
            livingtv._key("KEYCODE_WAKEUP")
        adb.assert_called_once_with("shell", "input", "keyevent", "KEYCODE_WAKEUP")


if __name__ == "__main__":
    unittest.main()
