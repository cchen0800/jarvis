"""A light that answers late, or not at all to one scan, stays reachable.

On 2026-11-05 the bedroom's light bars read "not answering" while they were on
the wifi. Govee's cloud had lost them and the bedroom bulb, so the local
network was their only way. The map of the lights on the local network came
from a scan that ended 0.6 s after the quick lights answered, and each scan
replaced the whole map. The bulb answered after up to 2.6 s and the bars
after 1.3 s, so one scan in four (3 of 12 timed on the Mini) left a light
out, and that light went to a cloud that could not reach it.

Now a scan waits for the lights it knew, a light the scan did not hear is
asked at its own address before it leaves the map, and a command or a read
for a light the map lost asks that address too. No radio here: a pretend
wifi stands in for the network.
"""
from __future__ import annotations

import json
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import cloud, devmode, lan, lights

BARS = ("D5:BARS", "H6056")
BULB = ("6B:BULB", "H6008")
STRIP = ("32:STRIP", "H6167")


class Wifi:
    """The lights on a pretend wifi. `at` maps an address to (device, sku).

    A scan to the group is answered by every light at once, or `late`
    seconds after it for a slow one. `quiet` lights never answer the group,
    `deaf` ones never answer a scan sent to their own address."""

    def __init__(self, at, late=None, quiet=(), deaf=()) -> None:
        self.at = dict(at)
        self.late = dict(late or {})
        self.quiet, self.deaf = set(quiet), set(deaf)
        self.asked: list[str] = []
        self.opened = 0

    def socket(self):
        self.opened += 1
        wifi = self

        class Sock:
            def __init__(self) -> None:
                self.due: list[tuple[float, str]] = []

            def settimeout(self, t) -> None:
                pass

            def sendto(self, blob, dest) -> None:
                ip = dest[0]
                now = time.time()
                if ip == lan.MCAST:
                    for addr in wifi.at:
                        if addr not in wifi.quiet:
                            self.due.append((now + wifi.late.get(addr, 0.01), addr))
                else:
                    wifi.asked.append(ip)
                    if ip in wifi.at and ip not in wifi.deaf:
                        self.due.append((now + 0.01, ip))
                self.due.sort()

            def recvfrom(self, n):
                if self.due and self.due[0][0] <= time.time():
                    _, addr = self.due.pop(0)
                    device, sku = wifi.at[addr]
                    reply = {"msg": {"cmd": "scan", "data": {"device": device, "ip": addr, "sku": sku}}}
                    return json.dumps(reply).encode(), (addr, lan.SCAN_PORT)
                time.sleep(0.01)
                raise socket.timeout()

            def close(self) -> None:
                pass
        return Sock()


class Base(unittest.TestCase):

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        was = (lan._cache, lan._cache_at, lan._scanned_at, lan._seen, lan._missed)

        def put_back():
            lan._cache, lan._cache_at, lan._scanned_at, lan._seen, lan._missed = was
        self.addCleanup(put_back)
        for p in (mock.patch.object(lan, "CACHE_FILE", Path(folder.name) / "lan.cache.json"),
                  mock.patch.object(lan, "LAN_SCAN_LOCK_FILE", Path(folder.name) / "lan.scan.lock")):
            p.start()
            self.addCleanup(p.stop)
        lan._seen, lan._missed = {}, {}

    def on_the_wifi(self, wifi: Wifi) -> Wifi:
        p = mock.patch.object(lan, "_socket", side_effect=wifi.socket)
        p.start()
        self.addCleanup(p.stop)
        return wifi

    def knew(self, **lights_at) -> None:
        """The map before this scan: {name: ip} for BARS, BULB, STRIP."""
        named = {"bars": BARS, "bulb": BULB, "strip": STRIP}
        lan._cache = {named[k][0]: {"ip": ip, "sku": named[k][1]} for k, ip in lights_at.items()}
        lan._cache_at = time.time() - lan.REFRESH_AFTER - 60
        lan._seen = dict(lan._cache)


class AScanKeepsTheLightsItKnewTests(Base):

    def test_the_scan_waits_for_a_light_it_knew_that_answers_late(self) -> None:
        """The bulb answered the group 2.6 s late on the Mini. The scan no
        longer stops 0.6 s after the quick lights. (Deaf to a direct ask,
        and later than the asks after the scan, so only the wait finds it.)"""
        self.on_the_wifi(Wifi({"192.0.2.22": STRIP, "192.0.2.43": BULB},
                              late={"192.0.2.43": 2.0}, deaf={"192.0.2.43"}))
        self.knew(strip="192.0.2.22", bulb="192.0.2.43")
        got = lan.discover(timeout=3.0, refresh=True)
        self.assertEqual(set(got), {STRIP[0], BULB[0]})

    def test_a_light_the_scan_did_not_hear_is_kept_when_it_answers_at_its_address(self) -> None:
        wifi = self.on_the_wifi(Wifi({"192.0.2.22": STRIP, "192.0.2.43": BULB}, quiet={"192.0.2.43"}))
        self.knew(strip="192.0.2.22", bulb="192.0.2.43")
        got = lan.discover(timeout=0.5, refresh=True)
        self.assertEqual(got[BULB[0]], {"ip": "192.0.2.43", "sku": "H6008"})
        self.assertIn("192.0.2.43", wifi.asked)
        saved = json.loads(lan.CACHE_FILE.read_text())
        self.assertIn(BULB[0], saved["map"], "and the map on disk has it, for the next process")

    def test_a_light_that_is_gone_leaves_the_map_and_its_address_is_kept(self) -> None:
        self.on_the_wifi(Wifi({"192.0.2.22": STRIP}))
        self.knew(strip="192.0.2.22", bulb="192.0.2.43")
        got = lan.discover(timeout=0.3, refresh=True)
        self.assertEqual(set(got), {STRIP[0]})
        self.assertEqual(lan._seen[BULB[0]]["ip"], "192.0.2.43")
        self.assertEqual(json.loads(lan.CACHE_FILE.read_text())["seen"][BULB[0]]["ip"], "192.0.2.43")

    def test_a_light_that_moved_is_not_taken_for_what_has_its_address_now(self) -> None:
        """A scan sent to one address answers with the light's own id."""
        self.on_the_wifi(Wifi({"192.0.2.22": STRIP, "192.0.2.43": BARS}))
        self.knew(strip="192.0.2.22", bulb="192.0.2.43")
        got = lan.discover(timeout=0.3, refresh=True)
        self.assertNotIn(BULB[0], got)
        self.assertEqual(got[BARS[0]]["ip"], "192.0.2.43")

    def test_with_everything_heard_the_scan_still_ends_early(self) -> None:
        self.on_the_wifi(Wifi({"192.0.2.22": STRIP, "192.0.2.43": BULB}))
        self.knew(strip="192.0.2.22", bulb="192.0.2.43")
        began = time.time()
        lan.discover(timeout=3.0, refresh=True)
        self.assertLess(time.time() - began, 1.5)

    def test_an_old_map_file_with_no_addresses_still_gives_them(self) -> None:
        lan._cache, lan._cache_at = {}, 0.0
        lan.CACHE_FILE.write_text(json.dumps({"at": time.time(), "map": {BARS[0]: {"ip": "192.0.2.117", "sku": "H6056"}}}))
        lan._load_cache()
        self.assertEqual(lan._seen[BARS[0]]["ip"], "192.0.2.117")


class ALostLightIsFoundAgainTests(Base):

    def test_recover_asks_the_last_address_and_puts_the_light_back(self) -> None:
        self.on_the_wifi(Wifi({"192.0.2.117": BARS}))
        lan._cache, lan._cache_at = {STRIP[0]: {"ip": "192.0.2.22", "sku": "H6167"}}, time.time()
        lan._seen = {BARS[0]: {"ip": "192.0.2.117", "sku": "H6056"}}
        self.assertEqual(lan.recover(BARS[0]), {"ip": "192.0.2.117", "sku": "H6056"})
        self.assertIn(BARS[0], lan._cache)
        self.assertIn(BARS[0], json.loads(lan.CACHE_FILE.read_text())["map"])

    def test_a_light_that_is_not_there_is_not_asked_again_for_a_minute(self) -> None:
        wifi = self.on_the_wifi(Wifi({}))
        lan._cache, lan._cache_at = {STRIP[0]: {"ip": "192.0.2.22", "sku": "H6167"}}, time.time()
        lan._seen = {BULB[0]: {"ip": "192.0.2.43", "sku": "H6008"}}
        self.assertIsNone(lan.recover(BULB[0]))
        asked = len(wifi.asked)
        began = time.time()
        self.assertIsNone(lan.recover(BULB[0]))
        self.assertEqual(len(wifi.asked), asked)
        self.assertLess(time.time() - began, 0.05)

    def test_a_light_never_heard_on_the_wifi_is_never_asked(self) -> None:
        wifi = self.on_the_wifi(Wifi({}))
        lan._cache, lan._cache_at = {STRIP[0]: {"ip": "192.0.2.22", "sku": "H6167"}}, time.time()
        self.assertIsNone(lan.recover("88:LAMP"))
        self.assertEqual(wifi.asked, [])


LOST_BARS = {"name": "Chris Light Bars", "id": BARS[0], "model": "H6056",
             "transport": "cloud", "ip": None, "driver": "govee", "room": "bedroom"}


class ACommandFindsTheLightTests(unittest.TestCase):
    """The bars off the map, and Govee's cloud saying they are offline."""

    def setUp(self) -> None:
        self.sent: list = []
        offline = {"code": 200, "data": {"properties": [{"online": False}]}}
        for target, attr, kw in (
                (devmode, "ACTIVE", {"new": False}),
                (devmode, "faking", {"return_value": False}),
                (lan, "recover", {"return_value": {"ip": "192.0.2.117", "sku": "H6056"}}),
                (lan, "turn", {"side_effect": lambda ip, on, **k: self.sent.append(("turn", ip, on))}),
                (lan, "brightness", {"side_effect": lambda ip, b, **k: self.sent.append(("level", ip, b))}),
                (lan, "status", {"return_value": {"onOff": 1, "brightness": 40}}),
                (lights, "resolve", {"return_value": dict(LOST_BARS)}),
                (cloud, "state", {"return_value": offline}),
                (cloud, "control", {"side_effect": AssertionError("no cloud command")}),
                (cloud, "call", {"side_effect": AssertionError("no cloud call")}),
                (cloud, "_call_v2", {"side_effect": AssertionError("no cloud call")})):
            p = mock.patch.object(target, attr, **kw)
            p.start()
            self.addCleanup(p.stop)

    def test_a_command_goes_over_the_wifi(self) -> None:
        got = lights.apply(dict(LOST_BARS), on=True, brightness=40)
        self.assertEqual((got["ok"], got["via"]), (True, "lan"))
        self.assertEqual(self.sent, [("turn", "192.0.2.117", True), ("level", "192.0.2.117", 40)])

    def test_a_read_says_the_light_answers(self) -> None:
        got = lights.get_state("Chris Light Bars")
        self.assertEqual((got["reachable"], got["transport"], got["on"]), (True, "lan", True))

    def test_with_no_answer_at_the_address_the_cloud_says_offline_as_before(self) -> None:
        with mock.patch.object(lan, "recover", return_value=None):
            got = lights.apply(dict(LOST_BARS), on=True)
        self.assertEqual((got["ok"], got["via"], got.get("offline")), (False, "cloud", True))

    def test_the_dev_profile_never_asks_the_wifi(self) -> None:
        with mock.patch.object(devmode, "ACTIVE", True), \
             mock.patch.object(lan, "recover", side_effect=AssertionError("asked the wifi")):
            self.assertEqual(lights._found_again(dict(LOST_BARS))["transport"], "cloud")


if __name__ == "__main__":
    unittest.main()
