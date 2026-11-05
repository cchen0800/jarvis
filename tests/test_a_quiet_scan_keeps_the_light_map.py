"""A LAN scan that hears no light keeps the map of the lights it has.

The map of which light answers on the local network, and at which address,
costs a three second scan. It is kept for six hours and refreshed behind the
request after ten minutes. Until 2026-10-21 a refresh that heard nothing (a
quiet radio for a moment) saved an empty map, and every later inventory then
waited for a scan of its own (audit). No radio here: a pretend socket stands
in for the network.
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
from homectl import lan

STRIP = {"ip": "192.0.2.5", "sku": "H6168"}


class Radio:
    """The scan socket: hears the lights in `answers`, once each."""

    def __init__(self, answers=()) -> None:
        self.answers = list(answers)
        self.opened = 0

    def socket(self):
        self.opened += 1
        left = list(self.answers)
        radio = self

        class Sock:
            def settimeout(self, t):
                pass

            def sendto(self, *a):
                pass

            def recvfrom(self, n):
                if left:
                    device, info = left.pop(0)
                    reply = {"msg": {"data": {"device": device, "ip": info["ip"], "sku": info["sku"]}}}
                    return json.dumps(reply).encode(), (info["ip"], lan.LISTEN_PORT)
                time.sleep(0.01)
                raise socket.timeout()

            def close(self):
                pass
        return Sock()


class TheMapStaysTests(unittest.TestCase):

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        was = (lan._cache, lan._cache_at, lan._scanned_at)
        self.addCleanup(lambda: setattr(lan, "_cache", was[0]) or setattr(lan, "_cache_at", was[1])
                        or setattr(lan, "_scanned_at", was[2]))
        for p in (mock.patch.object(lan, "CACHE_FILE", Path(folder.name) / "lan.cache.json"),
                  mock.patch.object(lan, "LAN_SCAN_LOCK_FILE", Path(folder.name) / "lan.scan.lock")):
            p.start()
            self.addCleanup(p.stop)
        self.radio = Radio()
        p = mock.patch.object(lan, "_socket", side_effect=self.radio.socket)
        p.start()
        self.addCleanup(p.stop)
        # A map from eleven minutes ago: old enough for a refresh behind the request.
        lan._cache, lan._cache_at, lan._scanned_at = {"S": dict(STRIP)}, time.time() - lan.REFRESH_AFTER - 60, 0.0

    def test_a_refresh_that_hears_nothing_keeps_the_map(self) -> None:
        got = lan.discover(timeout=0.2, refresh=True)
        self.assertEqual(got, {"S": STRIP}, "the caller gets the lights it had")
        self.assertEqual(lan._cache, {"S": STRIP})
        self.assertFalse(lan.CACHE_FILE.exists(), "and nothing empty is written to disk")

    def test_after_a_quiet_refresh_the_map_is_served_and_not_scanned_for_again(self) -> None:
        lan.discover(timeout=0.2, refresh=True)
        with mock.patch.object(lan, "_rescan_soon") as rescan:
            self.assertEqual(lan.discover(), {"S": STRIP})
        rescan.assert_not_called()
        self.assertEqual(self.radio.opened, 1)

    def test_a_refresh_that_hears_a_light_takes_its_answer(self) -> None:
        self.radio.answers = [("T", {"ip": "192.0.2.9", "sku": "H6008"})]
        self.assertEqual(lan.discover(timeout=0.5, refresh=True), {"T": {"ip": "192.0.2.9", "sku": "H6008"}})
        self.assertEqual(json.loads(lan.CACHE_FILE.read_text())["map"], {"T": {"ip": "192.0.2.9", "sku": "H6008"}})

    def test_with_no_map_a_quiet_scan_is_not_run_again_for_every_caller(self) -> None:
        lan._cache, lan._cache_at = {}, 0.0
        self.assertEqual(lan.discover(timeout=0.2), {})
        began = time.time()
        self.assertEqual(lan.discover(timeout=0.2), {})
        self.assertLess(time.time() - began, 0.1)
        self.assertEqual(self.radio.opened, 1)


if __name__ == "__main__":
    unittest.main()
