"""The living room TV itself, the LG: power, the input and the sleep timer.

Chris, 2026-10-04: "can we set up the tv control in the living room tv just
like my bedroom". The bedroom's power key works its Fire TV over adb. The
living room's works its LG over the Wi-Fi (homectl/lgtv.py), through
`POST /living-tv`. Nothing here touches the real TV.

These tests hold the parts that fail quietly:

- a TV that is off does not answer at all, so a silent TV is "not known",
  never "off", unless the TV said so or this room turned it off itself;
- on is a wake packet to the whole Wi-Fi, because a TV that is off has no
  address to send to;
- a machine the TV does not know never puts "Accept?" on the screen by
  reading status, since the TV is shared; only the Connect button does;
- a switch is reported from what the TV says afterwards, not from the press;
- the sleep timer closes the app on the P3 and then turns the TV off;
- an unknown action does nothing, and a guest cannot reach any of it.
"""
from __future__ import annotations

import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, lgtv

MAC = "b8:41:d9:d3:6b:5c"
# The card number the TV gives for itself: its cable card, not the Wi-Fi one.
OWN_MAC = "b8:41:d9:aa:bb:cc"


class FakeTv:
    """An LG TV with a PC on HDMI 1 and a PS5 on HDMI 2, showing the PC."""

    def __init__(self, stuck=False, power="Active", labels=("PC", "PlayStation 5"), front="com.webos.app.hdmi1"):
        self.front = front
        self.power = power
        self.labels = labels
        self.asked = []
        self.stuck = stuck

    def ask(self, uri, payload=None):
        self.asked.append((uri, payload))
        if uri == "tv/getExternalInputList":
            return {"devices": [
                {"id": "HDMI_1", "label": self.labels[0], "appId": "com.webos.app.hdmi1", "connected": True},
                {"id": "HDMI_2", "label": self.labels[1], "appId": "com.webos.app.hdmi2", "connected": True},
                {"id": "HDMI_3", "label": "HDMI 3", "appId": "com.webos.app.hdmi3", "connected": False}]}
        if uri.endswith("getForegroundAppInfo"):
            return {"appId": self.front}
        if uri.endswith("getPowerState"):
            return {"state": self.power}
        if uri == "tv/switchInput":
            if not self.stuck:
                self.front = "com.webos.app.hdmi" + payload["inputId"][-1]
            return {"returnValue": True}
        if uri == "system/turnOff":
            self.power = "Active Standby"
            return {"returnValue": True}
        if uri.endswith("turnOnScreen"):
            self.power = "Active"
            return {"returnValue": True}
        if uri.endswith("getCurrentSWInformation"):
            return {"returnValue": True, "product_name": "webOSTV 25", "model_name": "55UA7700PUB",
                    "major_ver": "03", "minor_ver": "10.20", "device_id": OWN_MAC.upper()}
        raise AssertionError("unexpected question: " + uri)

    def close(self): pass


class FakeSocket:
    """A Wi-Fi that keeps every packet sent to it."""
    sent: list = []

    def __init__(self, *a, **k): pass
    def setsockopt(self, *a): pass
    def settimeout(self, t): pass
    def close(self): pass

    def sendto(self, packet, addr):
        if addr[0] == "192.168.1.101":
            raise OSError(64, "Host is down")          # a TV that is off, asked directly
        FakeSocket.sent.append((packet, addr))


class RealModule(unittest.TestCase):
    """The module with the dev profile's pretend TV switched off and its
    store in a temp folder, so the real code is what runs."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        for target, name, value in (
                (lgtv, "STORE", Path(self.dir.name) / "lgtv.json"),
                (lgtv.devmode, "faking", lambda part: False),
                (lgtv.time, "sleep", lambda s: None),
                (lgtv, "_mac_of", lambda host: MAC),
                (lgtv, "discover", lambda timeout=3.0: None)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        lgtv._wake.update(at=0.0, ok=None)
        lgtv._searched = 0.0

    def tv(self, tv):
        return patch.object(lgtv, "_open", lambda prompt=False, timeout=lgtv.TIMEOUT: tv)

    def silent(self):
        return patch.object(lgtv, "_Line", side_effect=OSError("timed out"))


class WhatTheTvSays(RealModule):
    def test_the_inputs_wear_the_rooms_names(self):
        with self.tv(FakeTv()):
            s = lgtv.status()
        self.assertTrue(s["on"])
        self.assertEqual((s["pc_input"], s["ps5_input"], s["showing"]), ("HDMI_1", "HDMI_2", "Jarvis"))
        self.assertEqual([(i["id"], i["name"]) for i in s["inputs"]],
                         [("HDMI_1", "Jarvis"), ("HDMI_2", "PS5"), ("HDMI_3", "HDMI 3")])

    def test_a_pc_the_tv_did_not_name_is_the_one_other_thing_plugged_in(self):
        with self.tv(FakeTv(labels=("HDMI 1", "PlayStation 5"))):
            s = lgtv.status()
        self.assertEqual(s["pc_input"], "HDMI_1")

    def test_two_unnamed_things_are_not_guessed(self):
        with self.tv(FakeTv(labels=("HDMI 1", "HDMI 2"))):
            s = lgtv.status()
        self.assertIsNone(s["pc_input"])

    def test_a_tv_that_answers_with_its_picture_off_is_off(self):
        with self.tv(FakeTv(power="Active Standby")):
            s = lgtv.status()
        self.assertTrue(s["reachable"])
        self.assertIs(s["on"], False)

    def test_one_of_the_tvs_own_apps_is_not_an_input(self):
        with self.tv(FakeTv(front="netflix")):
            s = lgtv.status()
        self.assertIsNone(s["input"])

    def test_status_never_puts_accept_on_a_shared_tv(self):
        # No key stored: status must refuse before it opens a line at all.
        with patch.object(lgtv, "_Line", side_effect=AssertionError("opened a line")):
            s = lgtv.status()
        self.assertFalse(s["ok"])
        self.assertIs(s["paired"], False)

    def test_a_silent_tv_is_not_called_off(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101"})
        with self.silent():
            s = lgtv.status()
        self.assertFalse(s["reachable"])
        self.assertTrue(s["paired"])
        self.assertIsNone(s["on"])
        self.assertIn("off or not answering", s["said"])

    def test_silent_after_our_own_off_is_off(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101"})
        tv = FakeTv()
        with self.tv(tv):
            out = lgtv.off()
        self.assertTrue(out["ok"])
        self.assertIn(("system/turnOff", None), tv.asked)
        with self.silent():
            s = lgtv.status()
        self.assertIs(s["on"], False)
        self.assertEqual(s["said"], "The living room TV is off.")

    def test_a_tv_still_on_its_way_down_does_not_undo_our_off(self):
        lgtv._write({"key": "k", "off_at": time.time()})
        with self.tv(FakeTv()):
            lgtv.status()
        self.assertTrue(lgtv._read().get("off_at"))

    def test_a_tv_seen_on_later_forgets_our_off(self):
        lgtv._write({"key": "k", "off_at": time.time() - 3600})
        with self.tv(FakeTv()):
            lgtv.status()
        self.assertFalse(lgtv._read().get("off_at"))

    def test_a_dead_address_is_searched_for_once_a_minute_not_on_every_poll(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101"})
        searches = []
        with self.silent(), patch.object(lgtv, "discover", lambda timeout=3.0: searches.append(1)):
            lgtv.status()
            lgtv.status()
            lgtv.status()
        self.assertEqual(len(searches), 1)

    def test_the_card_number_is_kept_for_the_day_the_tv_is_off(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101"})

        class Line(FakeTv):
            def __init__(self, host, timeout=6):
                super().__init__()

            def register(self, key, wait=6):
                return key
        with patch.object(lgtv, "_Line", Line):
            s = lgtv.status()
        self.assertTrue(s["can_wake"])
        self.assertEqual(lgtv._read()["mac"], MAC)

    def test_the_tv_is_asked_for_its_own_card_number_once(self):
        # The laptop's address table came back empty to Python on 2026-10-04.
        lgtv._write({"key": "k"})
        tv = FakeTv()
        with self.tv(tv), patch.object(lgtv, "_mac_of", lambda host: None):
            s = lgtv.status()
            lgtv.status()
        self.assertTrue(s["can_wake"])
        self.assertEqual(lgtv._macs(), [OWN_MAC])
        self.assertEqual(len([u for u, _ in tv.asked if u.endswith("getCurrentSWInformation")]), 1)

    def test_a_tv_that_gives_no_number_is_not_asked_on_every_poll(self):
        lgtv._write({"key": "k"})

        class Mute(FakeTv):
            def ask(self, uri, payload=None):
                if uri.endswith("getCurrentSWInformation"):
                    self.asked.append((uri, payload))
                    raise RuntimeError("401 insufficient permissions")
                return super().ask(uri, payload)
        tv = Mute()
        with self.tv(tv):
            s = lgtv.status()
            lgtv.status()
        self.assertTrue(s["ok"])
        self.assertFalse(s["can_wake"])
        self.assertEqual(len([u for u, _ in tv.asked if u.endswith("getCurrentSWInformation")]), 1)

    def test_the_key_file_is_private(self):
        lgtv._write({"key": "k"})
        self.assertEqual(lgtv.STORE.stat().st_mode & 0o777, 0o600)


class TheCardNumber(unittest.TestCase):
    def test_macos_drops_zeros_and_they_are_put_back(self):
        class Ran:
            stdout = "? (192.168.1.101) at 0:1a:d9:d3:6b:5 on en1 ifscope [ethernet]\n"
        with patch.object(lgtv.subprocess, "run", lambda *a, **k: Ran):
            self.assertEqual(lgtv._mac_of("192.168.1.101"), "00:1a:d9:d3:6b:05")

    def test_no_entry_is_no_number(self):
        class Ran:
            stdout = "? (192.168.1.101) at (incomplete) on en1 ifscope [ethernet]\n"
        with patch.object(lgtv.subprocess, "run", lambda *a, **k: Ran):
            self.assertIsNone(lgtv._mac_of("192.168.1.101"))

    def test_a_piece_of_a_longer_number_is_not_a_card_number(self):
        self.assertEqual(lgtv.MAC_RE.findall('{"id": "00:11:22:33:44:55:66:77", "v": "03:10:20"}'), [])
        self.assertEqual(lgtv.MAC_RE.findall('{"device_id": "B8:41:D9:AA:BB:CC"}'), ["B8:41:D9:AA:BB:CC"])

    def test_the_wake_packet(self):
        packet = lgtv._wake_packet(MAC)
        self.assertEqual(len(packet), 102)
        self.assertEqual(packet[:6], b"\xff" * 6)
        self.assertEqual(packet[6:], bytes.fromhex(MAC.replace(":", "")) * 16)


class Switching(RealModule):
    def test_a_switch_is_read_back_from_the_tv(self):
        tv = FakeTv()
        with self.tv(tv):
            s = lgtv.switch("ps5")
        self.assertTrue(s["ok"])
        self.assertEqual((s["input"], s["showing"]), ("HDMI_2", "PS5"))
        self.assertIn(("tv/switchInput", {"inputId": "HDMI_2"}), tv.asked)

    def test_an_input_by_its_own_id(self):
        with self.tv(FakeTv()):
            s = lgtv.switch("HDMI_3")
        self.assertEqual(s["input"], "HDMI_3")

    def test_a_tv_that_did_not_move_is_not_called_switched(self):
        with self.tv(FakeTv(stuck=True)):
            s = lgtv.switch("ps5")
        self.assertFalse(s["ok"])
        self.assertEqual(s["input"], "HDMI_1")

    def test_already_there_sends_nothing(self):
        tv = FakeTv()
        with self.tv(tv):
            lgtv.switch("pc")
        self.assertFalse([u for u, _ in tv.asked if u == "tv/switchInput"])

    def test_an_input_the_tv_does_not_have(self):
        tv = FakeTv()
        with self.tv(tv):
            s = lgtv.switch("HDMI_9")
        self.assertFalse(s["ok"])
        self.assertFalse([u for u, _ in tv.asked if u == "tv/switchInput"])


class TurningItOn(RealModule):
    def setUp(self):
        super().setUp()
        FakeSocket.sent = []
        p = patch.object(lgtv.socket, "socket", FakeSocket)
        p.start()
        self.addCleanup(p.stop)

    def test_the_wake_goes_to_the_whole_wifi_and_survives_a_dead_address(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101", "mac": MAC})
        with self.tv(FakeTv()):
            out = lgtv.on()
        self.assertTrue(out["on"])
        hosts = {addr[0] for _, addr in FakeSocket.sent}
        self.assertEqual(hosts, {"255.255.255.255", "192.168.1.255"})
        self.assertTrue(all(p == lgtv._wake_packet(MAC) for p, _ in FakeSocket.sent))
        self.assertEqual(lgtv.wake_state(), "woke")

    def test_the_wake_goes_to_every_card_number_on_file(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101", "mac": MAC, "macs": [OWN_MAC, MAC]})
        with self.silent():
            lgtv.on(wait=0)
        self.assertEqual({p for p, _ in FakeSocket.sent}, {lgtv._wake_packet(MAC), lgtv._wake_packet(OWN_MAC)})

    def test_the_tvs_own_number_alone_is_enough_to_knock(self):
        lgtv._write({"key": "k", "macs": [OWN_MAC]})
        with self.silent():
            out = lgtv.on(wait=0)
        self.assertIn("Turn on via Wi-Fi", out["error"])
        self.assertTrue(FakeSocket.sent)

    def test_on_lands_on_the_jarvis_screen(self):
        lgtv._write({"key": "k", "mac": MAC})
        tv = FakeTv(front="com.webos.app.hdmi2")
        with self.tv(tv):
            out = lgtv.on()
        self.assertEqual(out["showing"], "Jarvis")

    def test_on_leaves_the_input_alone_when_the_pc_is_not_known(self):
        lgtv._write({"key": "k", "mac": MAC})
        tv = FakeTv(labels=("HDMI 1", "HDMI 2"), front="com.webos.app.hdmi2")
        with self.tv(tv):
            out = lgtv.on()
        self.assertTrue(out["on"])
        self.assertFalse([u for u, _ in tv.asked if u == "tv/switchInput"])

    def test_a_tv_awake_with_its_picture_off_is_told_to_show_it(self):
        lgtv._write({"key": "k", "mac": MAC})
        tv = FakeTv(power="Screen Off")
        with self.tv(tv):
            out = lgtv.on()
        self.assertTrue(out["on"])
        self.assertTrue([u for u, _ in tv.asked if u.endswith("turnOnScreen")])

    def test_a_tv_that_stays_dark_says_which_setting(self):
        lgtv._write({"key": "k", "ip": "192.168.1.101", "mac": MAC})
        with self.silent():
            out = lgtv.on(wait=0)
        self.assertFalse(out["ok"])
        self.assertIn("Turn on via Wi-Fi", out["error"])
        self.assertEqual(lgtv.wake_state(), "failed")
        self.assertTrue(FakeSocket.sent)

    def test_on_forgets_our_off(self):
        lgtv._write({"key": "k", "mac": MAC, "off_at": time.time()})
        with self.tv(FakeTv()):
            lgtv.on()
        self.assertFalse(lgtv._read().get("off_at"))

    def test_no_pairing_no_wake(self):
        out = lgtv.on(wait=0)
        self.assertFalse(out["ok"])
        self.assertIs(out["paired"], False)
        self.assertFalse(FakeSocket.sent)


class APressThatPutsSomethingOnTheTv(RealModule):
    """`show_jarvis`: what an app opened from the phone asks of the TV."""

    def setUp(self):
        super().setUp()
        FakeSocket.sent = []
        p = patch.object(lgtv.socket, "socket", FakeSocket)
        p.start()
        self.addCleanup(p.stop)
        lgtv._write({"key": "k", "ip": "192.168.1.101", "mac": MAC})

    def test_a_tv_already_on_jarvis_is_left_alone(self):
        tv = FakeTv()
        with self.tv(tv):
            lgtv.show_jarvis()
        self.assertFalse([u for u, _ in tv.asked if u == "tv/switchInput"])
        self.assertFalse(FakeSocket.sent)

    def test_a_tv_on_the_ps5_is_turned_to_jarvis(self):
        tv = FakeTv(front="com.webos.app.hdmi2")
        with self.tv(tv):
            out = lgtv.show_jarvis()
        self.assertEqual(out["showing"], "Jarvis")

    def test_a_tv_that_has_not_said_which_input_is_the_pc_is_not_guessed(self):
        tv = FakeTv(labels=("HDMI 1", "HDMI 2"), front="com.webos.app.hdmi2")
        with self.tv(tv):
            lgtv.show_jarvis()
        self.assertFalse([u for u, _ in tv.asked if u == "tv/switchInput"])

    def test_a_silent_tv_gets_the_wake_packet(self):
        with self.silent():
            out = lgtv.show_jarvis(wait=0)
        self.assertFalse(out["ok"])
        self.assertTrue(FakeSocket.sent)

    def test_a_tv_never_connected_is_never_asked(self):
        lgtv.STORE.unlink()
        with patch.object(lgtv, "_Line", side_effect=AssertionError("opened a line")):
            out = lgtv.show_jarvis()
        self.assertIs(out["paired"], False)
        self.assertFalse(FakeSocket.sent)

    def test_a_second_wake_joins_the_first(self):
        self.assertTrue(lgtv._waking.acquire(blocking=False))
        self.addCleanup(lgtv._waking.release)
        with self.silent():
            out = lgtv.on(wait=0)
        self.assertTrue(out["landing"])
        self.assertFalse(FakeSocket.sent)


class Pairing(RealModule):
    def test_a_status_read_does_not_wait_behind_accept(self):
        seen = {}

        def slow(prompt=False, timeout=lgtv.TIMEOUT):
            seen["during"] = lgtv.status()
            return FakeTv()
        with patch.object(lgtv, "_open", slow):
            out = lgtv.pair()
        self.assertTrue(seen["during"]["pairing"])
        self.assertTrue(out["paired"])
        self.assertFalse(lgtv._pairing)


class ThePhonesPowerKey(unittest.TestCase):
    """The route, on the dev profile's pretend TV."""

    def setUp(self):
        lgtv._FAKE.update(on=True, input="HDMI_1", paired=True, wakes=True, delay=0, silent=False)
        lgtv._wake.update(at=0.0, ok=None)
        server._living_sleep(0)
        self.sent = []
        import inspect
        self.real_living_actions = inspect.getsource(server._living_actions)
        p = patch.object(server, "_living_actions",
                         lambda actions, via="": self.sent.append(actions) or {"ok": True})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(server._living_sleep, 0)

    def test_status_carries_the_sleep_timer_and_the_last_wake(self):
        s = server._living_tv_action({"action": "status"})
        self.assertEqual((s["on"], s["showing"], s["sleep_at"], s["wake"]), (True, "Jarvis", None, ""))
        self.assertEqual(server.ROUTES["GET"]["/living-tv"]({}, {})["showing"], "Jarvis")

    def test_off_turns_it_off_and_pauses_what_plays(self):
        out = server._living_tv_action({"action": "off"})
        self.assertTrue(out["ok"])
        self.assertIs(server._living_tv_state()["on"], False)
        for _ in range(50):
            if self.sent:
                break
            time.sleep(0.01)
        self.assertEqual(self.sent, [[{"type": "media", "verb": "pause"}]])

    def test_the_pause_it_sends_is_one_the_p3_takes(self):
        """The P3 checks every action against its own closed list, and
        "pause" was not on it. The P3 answered "Unsupported video control."
        and the film played on into a dark TV (found 2026-10-04)."""
        from homectl import tvos
        server._living_tv_action({"action": "off"})
        for _ in range(50):
            if self.sent:
                break
            time.sleep(0.01)
        p3 = (config.APP_DIR / "livingroom" / "server.mjs").read_text()
        takes = re.findall(r"'([a-z_]+)'", re.search(r"MEDIA_VERBS\s*=\s*\[([^\]]*)\]", p3).group(1))
        self.assertEqual(len(self.sent), 1)
        for action in self.sent[0]:
            self.assertEqual(action["type"], "media")
            self.assertIn(action["verb"], takes)
            self.assertEqual(tvos.validate(action), action)      # one protocol, both rooms

    def test_on_answers_at_once_and_the_tv_follows(self):
        lgtv._FAKE["on"] = False
        out = server._living_tv_action({"action": "on"})
        self.assertEqual((out["ok"], out["landing"]), (True, True))
        for _ in range(50):
            if lgtv._FAKE["on"]:
                break
            time.sleep(0.01)
        self.assertTrue(server._living_tv_state()["on"])

    def test_a_tv_that_would_not_wake_says_so_in_its_status(self):
        lgtv._FAKE.update(on=False, wakes=False)
        out = server._living_tv_action({"action": "on", "wait": True})
        self.assertFalse(out["ok"])
        self.assertEqual(server._living_tv_state()["wake"], "failed")

    def test_the_input_buttons(self):
        out = server._living_tv_action({"action": "input", "value": "HDMI_2"})
        self.assertEqual((out["ok"], out["showing"]), (True, "PS5"))
        out = server._living_tv_action({"action": "input", "value": "pc"})
        self.assertEqual(out["showing"], "Jarvis")

    def test_an_input_that_is_not_a_name_goes_nowhere(self):
        out = server._living_tv_action({"action": "input", "value": "HDMI_1; rm -rf"})
        self.assertFalse(out["ok"])
        self.assertEqual(lgtv._FAKE["input"], "HDMI_1")

    def test_the_sleep_timer_closes_the_app_and_turns_the_tv_off(self):
        out = server._living_tv_action({"action": "sleep", "minutes": 30})
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(server._living_tv_state()["sleep_at"], time.time() + 1800, delta=5)
        server._LIVING_SLEEP["timer"].cancel()
        server._living_sleep_now()
        self.assertEqual(self.sent, [[{"type": "home"}]])
        self.assertIs(lgtv._FAKE["on"], False)
        self.assertIsNone(server._living_tv_state()["sleep_at"])

    def test_sleep_zero_cancels(self):
        server._living_tv_action({"action": "sleep", "minutes": 60})
        out = server._living_tv_action({"action": "sleep", "minutes": 0})
        self.assertEqual((out["ok"], out["sleep_at"]), (True, None))
        self.assertIsNone(server._LIVING_SLEEP["timer"])

    def test_turning_the_tv_off_or_on_ends_the_sleep_timer(self):
        for action in ("off", "on"):
            server._living_tv_action({"action": "sleep", "minutes": 60})
            server._living_tv_action({"action": action, "wait": True})
            self.assertIsNone(server._living_tv_state()["sleep_at"], action)

    def test_sleep_wants_sane_minutes(self):
        for bad in (-5, 100000, "soon"):
            self.assertFalse(server._living_tv_action({"action": "sleep", "minutes": bad})["ok"], bad)
        self.assertIsNone(server._LIVING_SLEEP["timer"])

    def test_a_tv_that_is_not_connected_takes_no_sleep_timer(self):
        lgtv._FAKE["paired"] = False
        self.assertFalse(server._living_tv_action({"action": "sleep", "minutes": 30})["ok"])
        self.assertFalse(server._living_tv_action({"action": "on"})["ok"])

    def test_connect_is_the_one_thing_that_pairs(self):
        lgtv._FAKE["paired"] = False
        self.assertIs(server._living_tv_action({"action": "status"})["paired"], False)
        self.assertIs(lgtv._FAKE["paired"], False)
        out = server._living_tv_action({"action": "pair"})
        self.assertTrue(out["paired"])

    def test_an_app_opened_from_the_phone_brings_the_tv_to_jarvis(self):
        lgtv._FAKE["input"] = "HDMI_2"
        self.assertTrue(server._living_tv_follow([{"type": "launch", "service": "netflix"}]))
        for _ in range(50):
            if lgtv._FAKE["input"] == "HDMI_1":
                break
            time.sleep(0.01)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_1")

    def test_and_wakes_a_tv_that_is_off(self):
        lgtv._FAKE["on"] = False
        self.assertTrue(server._living_tv_follow(b'{"actions": [{"type": "open", "url": "https://example.com"}]}'))
        for _ in range(50):
            if lgtv._FAKE["on"]:
                break
            time.sleep(0.01)
        self.assertTrue(lgtv._FAKE["on"])

    def test_a_key_or_a_pointer_move_asks_nothing_of_the_tv(self):
        lgtv._FAKE["input"] = "HDMI_2"
        for actions in ([{"type": "key", "key": "down"}], [{"type": "move", "dx": 4, "dy": 0}],
                        [{"type": "media", "verb": "pause"}], [{"type": "home"}], [], None, b"not json", b"[1]"):
            self.assertFalse(server._living_tv_follow(actions), actions)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_2")

    def test_a_tv_never_connected_is_left_out_of_it(self):
        lgtv._FAKE.update(paired=False)
        self.assertFalse(server._living_tv_follow([{"type": "launch", "service": "netflix"}]))

    def test_the_door_the_wifi_line_and_a_scene_all_follow(self):
        import inspect
        from homectl import livingroom_gateway as gw
        # Since 2026-10-07 the door and the Wi-Fi line follow through
        # _living_after, which also sends the P3 the saved island.
        self.assertIn("after_actions=_living_after", inspect.getsource(server.Handler))
        self.assertIn("_living_after(actions)", inspect.getsource(server._rtc_run))
        self.assertIn("_living_tv_follow(actions)", inspect.getsource(server._living_after))
        self.assertIn("_living_tv_follow(actions)", self.real_living_actions)
        self.assertIn("after_actions(body)", inspect.getsource(gw.serve))

    def test_an_unknown_action_does_nothing(self):
        out = server._living_tv_action({"action": "launch"})
        self.assertFalse(out["ok"])
        self.assertEqual((lgtv._FAKE["on"], lgtv._FAKE["input"]), (True, "HDMI_1"))
        self.assertEqual(self.sent, [])

    def test_a_guest_cannot_reach_it(self):
        # The living room remote has it (Aaron, 2026-10-06). The lights
        # page and the bedroom TV guest do not.
        self.assertNotIn("/living-tv", server.GUEST_PATHS | server.TV_PATHS)
        for role in (server.LIVING_ROOM_GUEST, server.LIVING_ROOM_AND_TV):
            self.assertNotIn("/living-tv", server.allowed_paths(role))


class ThePhonePage(unittest.TestCase):
    def setUp(self):
        self.page = (config.APP_DIR / "web" / "remote.html").read_text()
        self.script = (config.APP_DIR / "web" / "remote.js").read_text()

    def test_the_power_key_is_in_both_rooms(self):
        tag = re.search(r'<button[^>]*id="power"[^>]*>', self.page).group(0)
        self.assertNotIn("data-only", tag)
        self.assertNotIn("hidden", tag)

    def test_the_sheet_asks_each_rooms_own_tv(self):
        self.assertIn("{bedroom: '/tv', living: '/living-tv'}", self.script)
        self.assertIn('id="living-inputs"', self.page)
        self.assertIn('id="tv-pair"', self.page)

    def test_a_silent_tv_never_hides_a_films_buttons(self):
        # The rule itself is pressed in tools/remote_rpa.mjs; this holds the
        # line that makes it, so an edit to tvOff() has to face this test.
        self.assertIn("return tv.reachable === false && tv.on == null && !busy;", self.script)


if __name__ == "__main__":
    unittest.main()
