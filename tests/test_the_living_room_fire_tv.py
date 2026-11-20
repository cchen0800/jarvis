"""The living room TV is a Fire TV, worked over adb (homectl/livingtv.py).

A pretend TV stands in for adb here: it keeps a panel, a live input, its
switch service, its input panel and a list of the keys it got, and answers
the reads the module makes.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
from homectl import livingtv


class PretendFireTv:
    ROWS = [("HDMI2", "HW3"), ("HDMI3", "HW4"), ("HDMI1", "HW2"), ("Cable/Antenna", None)]

    def __init__(self, on=True, hw="HW3", state="device", app=False):
        self.on, self.hw, self.state, self.app = on, hw, state, app
        self.keys, self.silent = [], False
        # The TV's own switch service: the inputs it was asked for, and how
        # it answers. "refused" says no, and "deaf" says yes and does
        # nothing. `slow` is how many reads pass before the TV moves.
        self.asks, self.direct, self.slow, self.pending = [], "works", 0, None
        # The input panel: closed, and it opens with focus on its top row.
        self.panel, self.focus = False, 0
        # Faults a real TV has shown: reads that come back empty while the
        # panel slides in, keys it drops, and a panel that will not open.
        self.empty_reads, self.drops, self.no_panel = 0, 0, False
        # The panel closes by itself: on this count of "is it open" reads.
        self.closes_on_check, self.checks = None, 0

    def woken(self):
        """A wake packet: a TV asleep past adb comes back on the network,
        its panel still dark. It may take `deep` packets."""
        if getattr(self, "deep", 0):
            self.deep -= 1
        if not getattr(self, "deep", 0):
            self.silent = False
            # adb keeps the old link marked "offline" until it is dropped.
            self.stale = getattr(self, "sticky", False)
        return True

    def key(self, name):
        self.keys.append(name)
        if name == "KEYCODE_SLEEP":
            self.on = False
        elif name == "KEYCODE_WAKEUP":
            self.on = True
        elif name == "KEYCODE_TV_INPUT":
            self.panel, self.focus = not self.no_panel, 0
        elif name == "KEYCODE_BACK":
            self.panel = False
        elif self.panel and name in ("KEYCODE_DPAD_DOWN", "KEYCODE_DPAD_UP"):
            if self.drops:
                self.drops -= 1
            else:
                step = 1 if name.endswith("DOWN") else -1
                self.focus = min(len(self.ROWS) - 1, max(0, self.focus + step))
        elif self.panel and name == "KEYCODE_DPAD_CENTER":
            hw = self.ROWS[self.focus][1]
            self.panel = False
            if hw:
                self.hw, self.app = hw, False

    def dump(self):
        if not self.panel:
            return '<hierarchy><node text="" package="com.amazon.tv.inputpreference.service" /></hierarchy>'
        if self.empty_reads:
            self.empty_reads -= 1
            return ""
        rows = "".join(f'<node index="{i}" text="{name}" focused="{str(i == self.focus).lower()}" />'
                       for i, (name, _) in enumerate(self.ROWS))
        return ('<hierarchy><node text="" resource-id="com.amazon.tv.quicksettings:id/root_view">'
                '<node text="INPUTS" focused="false" />'
                f'<node resource-id="com.amazon.tv.quicksettings:id/list_container">{rows}</node></node></hierarchy>')

    def run(self, *args, timeout=8):
        if args[0] == "devices":
            return 0, f"List of devices attached\n{livingtv.ADDR}\t{self.state}\n" if self.state else ""
        if args[0] == "disconnect":
            self.dropped = getattr(self, "dropped", 0) + 1
            self.stale = False
            return 0, f"disconnected {livingtv.ADDR}"
        if args[0] == "connect":
            return 0, f"already connected to {livingtv.ADDR}" if getattr(self, "stale", False) else "connected"
        if self.silent or getattr(self, "stale", False):
            return 1, "error: device offline"
        cmd = " ".join(args[2:])
        if "start-foreground-service" in cmd:
            want = int(args[args.index("inputType") + 1])
            self.asks.append(want)
            if self.direct == "refused" or livingtv.SWITCHER not in cmd:
                return 0, "Error: Requires permission not exported from uid 1000"
            if getattr(self, "ignore", 0):
                # Says yes and drops it: seen 2026-11-20, a TV short of memory.
                self.ignore -= 1
            elif self.direct == "works":
                self.pending = [{2: "HW2", 3: "HW3", 4: "HW4"}[want], self.slow]
                # The real TV's request wakes a dark panel too (2026-10-23).
                self.on = True
            return 0, "Starting service: Intent { cmp=%s (has extras) }" % livingtv.SWITCHER
        if "keyevent" in cmd:
            for name in args[args.index("keyevent") + 1:]:
                self.key(name)
            return 0, ""
        if "uiautomator dump" in cmd:
            return 0, self.dump()
        if "mCurrentFocus" in cmd:
            self.checks += 1
            if self.checks == self.closes_on_check:
                self.panel = False
            return 0, f"  mCurrentFocus=Window{{1 u0 {livingtv.PANEL if self.panel else livingtv.PLAYER}}}\n"
        if self.pending:
            if self.pending[1] == 0:
                self.hw, self.app, self.pending = self.pending[0], False, None
            else:
                self.pending[1] -= 1
        top = "com.netflix.ninja/.MainActivity" if self.app else livingtv.PLAYER
        return 0, (f"  mScreenState={'ON' if self.on else 'OFF'}\n"
                   f"    mResumedActivity: ActivityRecord{{1 u0 {top} t1}}\n"
                   f"      inputId: {livingtv.SERVICE}{self.hw}\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tv = PretendFireTv()
        self.dir = tempfile.TemporaryDirectory()
        # A real wake packet from a test would wake the real living room TV.
        self.packets = []
        for p in (patch.object(livingtv, "wake_packet", lambda: self.packets.append(1) or self.tv.woken()),
                  patch.object(livingtv, "_learn_mac", lambda: None),
                  # Nor may a test knock on the real TV's door.
                  patch.object(livingtv, "_on_network", lambda timeout=1.0: not self.tv.silent),
                  # Nor look for it at another address on the real network.
                  patch.object(livingtv, "_follow", lambda: False),
                  patch.object(livingtv, "LINK_LOG", Path(self.dir.name) / "tvlink.jsonl"),
                  patch.object(livingtv, "_faked", lambda: False),
                  patch.object(livingtv, "_run", lambda *a, **k: self.tv.run(*a, **k)),
                  patch.object(livingtv, "STORE", Path(self.dir.name) / "firetv.json"),
                  patch.object(livingtv.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)
        livingtv._allowed.update(at=0.0, ok=False)
        livingtv._seen.clear()
        livingtv._wake.update(at=0.0, ok=None)
        livingtv._link.update(up=None, since=0.0, why="")
        livingtv._restarted.update(at=0.0)
        livingtv._failed_connects.update(n=0)
        self.addCleanup(self.dir.cleanup)


class WhatTheTvSays(Base):
    def test_a_lit_tv_on_hdmi_2_shows_jarvis(self):
        got = livingtv.status()
        self.assertTrue(got["on"])
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(got["showing"], "Jarvis")

    def test_the_ps5_is_hdmi_3_by_name(self):
        with patch.object(livingtv, "CAN_SWITCH", True):
            names = {i["id"]: i["name"] for i in livingtv.status()["inputs"]}
        self.assertEqual(names, {"HDMI_1": "HDMI 1", "HDMI_2": "Jarvis", "HDMI_3": "PS5"})

    def test_the_phone_is_offered_the_three_hdmi_inputs(self):
        self.assertEqual([i["id"] for i in livingtv.status()["inputs"]], ["HDMI_1", "HDMI_2", "HDMI_3"])

    def test_a_tv_that_takes_no_input_offers_none(self):
        with patch.object(livingtv, "CAN_SWITCH", False):
            got = livingtv.status()
        self.assertEqual(got["inputs"], [])
        self.assertEqual(got["showing"], "Jarvis")

    def test_an_app_on_the_tv_is_no_input(self):
        self.tv.app = True
        got = livingtv.status()
        self.assertIsNone(got["input"])
        self.assertEqual(got["showing"], "an app on the TV")

    def test_a_dark_panel_is_off(self):
        self.tv.on = False
        self.assertIs(livingtv.status()["on"], False)

    def test_a_silent_tv_is_not_called_off(self):
        livingtv.status()
        self.tv.silent = True
        got = livingtv.status()
        self.assertIs(got["reachable"], False)
        self.assertIsNone(got["on"])

    def test_a_tv_that_went_quiet_after_it_went_dark_is_off(self):
        # 2026-10-23: turned off with its own remote, it left the Wi-Fi ten
        # seconds later, and the phone showed a paused film on a dark TV.
        self.tv.on = False
        livingtv.status()
        self.tv.silent = True
        livingtv._seen.clear()
        got = livingtv.status()
        self.assertIs(got["on"], False)
        self.assertEqual(got["said"], "The living room TV is off.")

    def test_a_tv_lit_again_is_not_remembered_dark(self):
        self.tv.on = False
        livingtv.status()
        self.tv.on = True
        livingtv.status()
        self.tv.silent = True
        self.assertIsNone(livingtv.status()["on"])

    def test_a_read_during_an_input_change_gets_the_last_answer(self):
        livingtv.status()
        self.tv.hw = "HW4"
        with livingtv._lock, patch.object(livingtv, "BUSY_WAIT", 0.01):
            got = livingtv.status()
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(livingtv.status()["input"], "HDMI_3")

    def test_a_tv_that_has_not_allowed_us_gets_no_command(self):
        self.tv.state = "unauthorized"
        self.assertIs(livingtv.status()["paired"], False)
        livingtv.off()
        livingtv.on()
        livingtv.switch("ps5")
        self.assertEqual(self.tv.keys, [])
        self.assertEqual(self.tv.asks, [])


class Presses(Base):
    def test_off_sends_sleep_and_reads_the_panel(self):
        got = livingtv.off()
        self.assertEqual(self.tv.keys, ["KEYCODE_SLEEP"])
        self.assertIs(got["on"], False)

    def test_off_on_a_dark_tv_sends_no_key(self):
        self.tv.on = False
        livingtv.off()
        self.assertEqual(self.tv.keys, [])

    def test_an_off_the_fast_program_lost_goes_again_the_sure_way(self):
        # The fast program takes the key and the TV does not press it.
        with patch.object(livingtv._FAST, "send", return_value=True):
            got = livingtv.off()
        self.assertFalse(got["on"])
        self.assertEqual(self.tv.keys, ["KEYCODE_SLEEP"], "the sure way, once")

    def test_a_tv_silent_after_our_off_reads_off(self):
        livingtv.off()
        self.tv.silent = True
        self.assertIs(livingtv.status()["on"], False)

    def test_on_wakes_it_onto_jarvis_with_one_request_and_no_key(self):
        """The switch service's request wakes the panel onto the input: lit
        in 0.6 s, on Jarvis in 1.0 s (2026-10-23). The wake key costs this TV
        2 to 5 s before it even lands."""
        self.tv.on, self.tv.hw = False, "HW4"
        got = livingtv.on()
        self.assertEqual(self.tv.keys, [])
        self.assertEqual(self.tv.asks, [3])
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(livingtv.wake_state(), "woke")

    def test_a_deaf_switch_service_still_wakes_with_the_key(self):
        self.tv.on, self.tv.hw, self.tv.direct = False, "HW3", "deaf"
        got = livingtv.on()
        self.assertEqual(self.tv.keys[0], "KEYCODE_WAKEUP")
        self.assertTrue(got["on"])

    def test_on_already_on_jarvis_sends_nothing(self):
        livingtv.on()
        self.assertEqual(self.tv.keys, [])
        self.assertEqual(self.tv.asks, [])

    def test_a_tv_that_never_answers_fails_the_wake(self):
        livingtv.status()
        self.tv.silent = True
        got = livingtv.on(wait=0)
        self.assertIs(got["ok"], False)
        self.assertEqual(livingtv.wake_state(), "failed")

    def test_a_tv_asleep_past_adb_gets_a_wake_packet_then_shows_jarvis(self):
        """2026-10-15 22:03: Turn on failed because the TV answered nothing.
        One wake packet at 22:05 brought it back."""
        self.tv.on, self.tv.hw, self.tv.silent = False, "HW4", True
        got = livingtv.on()
        self.assertEqual(self.packets, [1])
        self.assertEqual(self.tv.keys, [])
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(livingtv.wake_state(), "woke")

    def test_a_dead_link_is_dropped_when_the_tv_is_back(self):
        """2026-10-23 23:19: back on the Wi-Fi 9.5 s after Turn on, lit at
        22.3 s. adb kept its old link "offline", and a plain connect only
        says "already connected"."""
        self.tv.on, self.tv.silent, self.tv.sticky = False, True, True
        got = livingtv.on(wait=2)
        self.assertIs(got["ok"], True)
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(self.tv.dropped, 1)

    def test_a_tv_that_answers_gets_no_wake_packet(self):
        self.tv.on = False
        livingtv.on()
        self.assertEqual(self.packets, [])

    def test_the_packets_stop_when_the_wait_runs_out(self):
        self.tv.silent, self.tv.deep = True, 10 ** 6
        got = livingtv.on(wait=0)
        self.assertIs(got["ok"], False)
        self.assertEqual(len(self.packets), 1)

    def test_switch_asks_the_tv_once_and_opens_no_list(self):
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.asks, [4])
        self.assertEqual(self.tv.keys, [])

    def test_each_input_has_its_own_number(self):
        for to in ("HDMI_1", "pc", "ps5"):
            livingtv.switch(to)
        self.assertEqual(self.tv.asks, [2, 3, 4])

    def test_switch_waits_for_a_tv_that_is_slow_to_move(self):
        self.tv.slow = 15
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.keys, [])

    def _ticking(self):
        """A clock that moves one second with each read the code waits on."""
        now = [0.0]
        p = patch.object(livingtv, "_clock", lambda: now[0])
        p.start()
        self.addCleanup(p.stop)
        q = patch.object(livingtv.time, "sleep", lambda s: now.__setitem__(0, now[0] + 1.0))
        q.start()
        self.addCleanup(q.stop)

    def test_a_tv_that_drops_the_request_is_asked_again_not_walked(self):
        self._ticking()
        self.tv.ignore = 1
        got = livingtv.switch("HDMI_1")
        self.assertEqual(got["input"], "HDMI_1")
        self.assertEqual(self.tv.asks, [2, 2])
        self.assertEqual(self.tv.keys, [])

    def test_a_tv_that_moves_in_time_is_asked_once(self):
        self._ticking()
        self.tv.slow = 4
        self.assertEqual(livingtv.switch("ps5")["input"], "HDMI_3")
        self.assertEqual(self.tv.asks, [4])

    def test_a_tv_that_drops_both_requests_gets_the_list(self):
        self._ticking()
        self.tv.ignore = 2
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.asks, [4, 4])
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_DOWN", "KEYCODE_DPAD_CENTER"])

    def test_switch_on_the_input_it_shows_sends_nothing(self):
        self.assertEqual(livingtv.switch("pc")["input"], "HDMI_2")
        self.assertEqual(self.tv.keys, [])
        self.assertEqual(self.tv.asks, [])

    def test_switch_leaves_an_app_of_the_tv_for_the_input(self):
        self.tv.app = True
        self.assertEqual(livingtv.switch("pc")["input"], "HDMI_2")
        self.assertEqual(self.tv.keys, [])

    def test_a_tv_that_says_yes_and_does_nothing_gets_the_list(self):
        self.tv.direct = "deaf"
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_DOWN", "KEYCODE_DPAD_CENTER"])

    def test_an_unknown_input_is_refused(self):
        self.assertIs(livingtv.switch("HDMI_9")["ok"], False)
        self.assertEqual(self.tv.asks, [])

    def test_pair_remembers_the_first_yes(self):
        got = livingtv.pair()
        self.assertTrue(got["paired"])
        self.assertTrue(livingtv._read()["allowed"])


class TheListWhenTheTvRefuses(Base):
    """The old way: the TV's own input list, walked one read at a time."""

    def setUp(self):
        super().setUp()
        self.tv.direct = "refused"

    def test_switch_walks_the_panel_to_the_row_and_presses_ok(self):
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.asks, [4])
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_DOWN", "KEYCODE_DPAD_CENTER"])

    def test_switch_to_the_top_row_needs_no_move(self):
        self.tv.hw = "HW4"
        got = livingtv.switch("pc")
        self.assertEqual(got["input"], "HDMI_2")
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_CENTER"])

    def test_switch_moves_two_rows_for_hdmi_1(self):
        self.assertEqual(livingtv.switch("HDMI_1")["input"], "HDMI_1")
        self.assertEqual(self.tv.keys.count("KEYCODE_DPAD_DOWN"), 2)

    def test_switch_leaves_an_app_of_the_tv_for_the_input(self):
        self.tv.app = True
        self.assertEqual(livingtv.switch("pc")["input"], "HDMI_2")
        self.assertIn("KEYCODE_DPAD_CENTER", self.tv.keys)

    def test_a_panel_that_reads_empty_at_first_is_read_again(self):
        self.tv.empty_reads = 2
        self.assertEqual(livingtv.switch("ps5")["input"], "HDMI_3")

    def test_a_dropped_key_costs_a_read_and_not_a_wrong_press(self):
        self.tv.drops = 1
        got = livingtv.switch("HDMI_1")
        self.assertEqual(got["input"], "HDMI_1")
        self.assertEqual(self.tv.keys.count("KEYCODE_DPAD_CENTER"), 1)

    def test_a_panel_already_open_is_not_opened_again(self):
        self.tv.panel, self.tv.focus = True, 2
        self.assertEqual(livingtv.switch("ps5")["input"], "HDMI_3")
        self.assertEqual(self.tv.keys, ["KEYCODE_DPAD_UP", "KEYCODE_DPAD_CENTER"])

    def test_a_tv_that_drops_every_key_gets_no_ok_and_its_panel_closed(self):
        self.tv.drops = 99
        got = livingtv.switch("ps5")
        self.assertIs(got["ok"], False)
        self.assertEqual(got["input"], "HDMI_2")
        self.assertNotIn("KEYCODE_DPAD_CENTER", self.tv.keys)
        self.assertEqual(self.tv.keys[-1], "KEYCODE_BACK")

    def test_a_panel_that_never_opens_says_so(self):
        self.tv.no_panel = True
        got = livingtv.switch("ps5")
        self.assertIs(got["ok"], False)
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT"] * 3)

    def test_a_dropped_input_key_is_sent_again_at_once(self):
        real = self.tv.key
        def key(name):
            if name == "KEYCODE_TV_INPUT" and name not in self.tv.keys:
                return self.tv.keys.append(name)
            real(name)
        with patch.object(self.tv, "key", key):
            got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.keys.count("KEYCODE_TV_INPUT"), 2)

    def test_a_panel_that_closed_by_itself_gets_no_ok_and_a_second_try(self):
        self.tv.closes_on_check = 2
        got = livingtv.switch("ps5")
        self.assertEqual(got["input"], "HDMI_3")
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_DOWN",
                                        "KEYCODE_TV_INPUT", "KEYCODE_DPAD_DOWN", "KEYCODE_DPAD_CENTER"])

    def test_an_input_the_panel_does_not_list_gets_no_ok(self):
        with patch.object(self.tv, "ROWS", [("HDMI2", "HW3"), ("PlayStation 5", "HW4")]):
            got = livingtv.switch("ps5")
        self.assertIs(got["ok"], False)
        self.assertEqual(self.tv.keys, ["KEYCODE_TV_INPUT", "KEYCODE_BACK"])

class TheServerUsesIt(unittest.TestCase):
    def test_the_power_key_goes_to_the_fire_tv_module(self):
        import server
        self.assertIs(server.livingtv, livingtv)
        self.assertFalse(hasattr(server, "lgtv"))


if __name__ == "__main__":
    unittest.main()


class TheWakePacket(unittest.TestCase):
    def test_it_is_six_ff_and_the_card_number_sixteen_times(self):
        sent = []

        class Sock:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def setsockopt(self, *a): pass
            def sendto(self, data, target): sent.append((data, target))

        with patch.object(livingtv.socket, "socket", lambda *a: Sock()), \
                patch.object(livingtv, "_read", lambda: {}):
            self.assertTrue(livingtv.wake_packet())
        mac = bytes.fromhex("0c795520a417")
        self.assertEqual({d for d, _ in sent}, {b"\xff" * 6 + mac * 16})
        host = livingtv.ADDR.rsplit(":", 1)[0]
        # Three of each, since one packet over the air can be lost.
        self.assertEqual([t for _, t in sent], [(host, 9), (host.rsplit(".", 1)[0] + ".255", 9), ("255.255.255.255", 9)] * 3)

    def test_no_card_number_no_packet(self):
        with patch.object(livingtv, "_read", lambda: {"mac": "nonsense"}):
            self.assertFalse(livingtv.wake_packet())


class TheLinkIsWrittenDown(Base):
    """2026-11-03, Chris: "the TV doesn't connect to the remote very often".
    Nothing said when the link went or came back, so it could only be
    guessed. Now each change is one row in var/tvlink.jsonl."""

    def rows(self):
        import json
        path = livingtv.LINK_LOG
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_down_and_back_are_one_row_each(self):
        livingtv.status()
        self.tv.silent = True
        livingtv.status()
        livingtv.status()
        self.tv.silent = False
        livingtv.status()
        self.assertEqual([r["event"] for r in self.rows()], ["up", "down", "up"])
        self.assertIsNotNone(self.rows()[-1]["gone_s"])

    def test_a_wake_says_how_it_ended(self):
        self.tv.on, self.tv.silent, self.tv.deep = False, True, 1
        got = livingtv.on()
        self.assertTrue(got["on"])
        wake = [r for r in self.rows() if r["event"] == "wake"]
        self.assertEqual(len(wake), 1)
        self.assertTrue(wake[0]["ok"])
        self.assertGreaterEqual(wake[0]["packets"], 1)


class AStuckAdbServer(Base):
    def test_two_failed_connects_while_the_port_answers_start_adb_again(self):
        livingtv._write({"allowed": True})
        killed = []
        run = self.tv.run

        def stuck(*args, timeout=8):
            if args[0] == "kill-server":
                killed.append(1)
                self.tv.stale = False
                return 0, ""
            if args[0] == "connect":
                return (0, "connected") if killed else (1, "failed to connect to 192.168.1.161:5555: Operation timed out")
            if not killed:
                return 1, "error: device offline"
            return run(*args, timeout=timeout)
        with patch.object(livingtv, "_run", stuck), \
                patch("homectl.firetv._REPAIRED", {"at": 0.0, "killed": 0.0}):
            for _ in range(3):
                try:
                    livingtv.status()
                except Exception:
                    pass
        self.assertEqual(killed, [1])

    def test_it_is_not_started_again_within_five_minutes(self):
        with patch.object(livingtv, "_run", lambda *a, **k: (0, "")), \
                patch("homectl.firetv._REPAIRED", {"at": 0.0, "killed": 0.0}):
            self.assertTrue(livingtv._restart_adb("test"))
            self.assertFalse(livingtv._restart_adb("test"))


_REAL_FOLLOW = livingtv._follow


class _Open:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ATvThatMoved(Base):
    def test_its_card_number_finds_it_at_a_new_address(self):
        was = livingtv.ADDR
        self.addCleanup(lambda: setattr(livingtv, "ADDR", was))
        self.addCleanup(lambda: setattr(livingtv._FAST, "serial", was))

        class Table:
            stdout = "? (192.168.1.40) at c:79:55:20:a4:17 on en1 ifscope [ethernet]\n"
        with patch.object(livingtv, "_follow", _REAL_FOLLOW), \
                patch.object(livingtv.subprocess, "run", lambda *a, **k: Table()), \
                patch.object(livingtv.socket, "create_connection", lambda *a, **k: _Open()):
            livingtv._followed["at"] = 0.0
            self.assertTrue(livingtv._follow())
            # Looked at once a minute at most.
            self.assertFalse(livingtv._follow())
        self.assertEqual(livingtv.ADDR, "192.168.1.40:5555")
        self.assertEqual(livingtv._FAST.serial, "192.168.1.40:5555")
        self.assertEqual(livingtv._read()["addr"], "192.168.1.40:5555")

    def test_the_same_address_is_no_move(self):
        class Table:
            stdout = f"? ({livingtv.ADDR.split(':')[0]}) at c:79:55:20:a4:17 on en1 ifscope [ethernet]\n"
        with patch.object(livingtv, "_follow", _REAL_FOLLOW), \
                patch.object(livingtv.subprocess, "run", lambda *a, **k: Table()):
            livingtv._followed["at"] = 0.0
            self.assertFalse(livingtv._follow())


class WhatTheIdleRuleReads(Base):
    """The one read the idle rule makes, in the shape the real TV answered
    on 2026-11-03."""

    def said(self, out):
        return patch.object(livingtv, "_run", lambda *a, **k: (0, out))

    def test_amazons_screensaver_reads_as_dreaming(self):
        out = ("  mScreenState=ON\n  mWakefulness=Dreaming\n"
               "  mLastUserActivityTime=41821790 (412000 ms ago)\n"
               "    mResumedActivity: ActivityRecord{1 u0 com.amazon.tv.launcher/.ui.HomeActivity t1}\n"
               "      package=com.amazon.vizzini\n      active=false\n")
        with self.said(out):
            got = livingtv.use_read()
        self.assertTrue(got["on"])
        self.assertTrue(got["dreaming"])
        self.assertEqual(got["press_ago"], 412.0)
        self.assertEqual(got["app"], "com.amazon.tv.launcher")
        self.assertFalse(got["playing"])

    def test_a_playing_app_and_the_input_states(self):
        out = ("  mScreenState=ON\n  mWakefulness=Awake\n"
               "  mLastUserActivityTime=1 (5000 ms ago)\n"
               f"    mResumedActivity: ActivityRecord{{1 u0 {livingtv.PLAYER} t1}}\n"
               f"      inputId: {livingtv.SERVICE}HW4\n"
               f"{livingtv.SERVICE}HW2: info: TvInputInfo{{id=x}}; state: 2\n"
               f"{livingtv.SERVICE}HW4: info: TvInputInfo{{id=y}}; state: 0\n"
               "      package=com.netflix.ninja\n"
               "      state=PlaybackState {state=3, position=10}\n")
        with self.said(out):
            got = livingtv.use_read()
        self.assertEqual(got["input"], "HDMI_3")
        self.assertTrue(got["playing"])
        self.assertEqual(got["signal"], {"HDMI_1": 2, "HDMI_3": 0})


class TheRealInputLines(Base):
    """`dumpsys tv_input` as the living room TV printed it on 2026-11-04
    01:54, asleep: the PC's socket connected (0), the PS5's and HDMI 1's
    devices asleep (1)."""

    LINES = (
        "    com.mediatek.tis/.HdmiInputService/HW3: info: TvInputInfo{id=com.mediatek.tis/.HdmiInputService/HW3, "
        "pkg=com.mediatek.tis, service=com.mediatek.tis.HdmiInputService}; state: 0\n"
        "    com.mediatek.tis/.HdmiInputService/HW4: info: TvInputInfo{id=com.mediatek.tis/.HdmiInputService/HW4, "
        "pkg=com.mediatek.tis, service=com.mediatek.tis.HdmiInputService}; state: 1\n"
        "    com.mediatek.tis/.HdmiInputService/HW2: info: TvInputInfo{id=com.mediatek.tis/.HdmiInputService/HW2, "
        "pkg=com.mediatek.tis, service=com.mediatek.tis.HdmiInputService}; state: 1\n"
        "    com.mediatek.tis/.CompositeInputService/HW5: info: TvInputInfo{id=x}; state: 2\n")

    def test_each_socket_reads_its_state(self):
        out = "  mScreenState=ON\n  mWakefulness=Awake\n" + self.LINES
        with patch.object(livingtv, "_run", lambda *a, **k: (0, out)):
            got = livingtv.use_read()
        self.assertEqual(got["signal"], {"HDMI_1": 1, "HDMI_2": 0, "HDMI_3": 1})
