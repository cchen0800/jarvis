"""A light Chris replaces, and the name its replacement arrives with.

On 2026-10-07 the strip behind the living room TV was replaced with a bigger
one. The Govee app named the new strip "RGBIC TV Backlight", which is the
bedroom strip's name. Until this was fixed the new strip counted as a bedroom
light, and the bedroom's Light sync sent its picture to the living room. These
tests hold the fix down: a light named by its device id keeps that name, and a
light Chris took down is gone.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import cloud, config, lights, strip

BEDROOM_STRIP = "32:00:E3:5F:45:06:52:5A"
OLD_STRIP = "19:08:EF:4C:C3:46:1A:31"
NEW_STRIP = "2B:BA:CC:AC:81:C6:53:40"
CMDS = ["turn", "brightness", "color", "colorTem"]
# What the Govee account answered on the day of the swap.
ACCOUNT = [
    {"deviceName": "Chris Light Bars", "model": "H6056", "device": "D5:F1:CE:F8:05:06:02:56", "supportCmds": CMDS},
    {"deviceName": "RGBIC TV Backlight", "model": "H6167", "device": BEDROOM_STRIP, "supportCmds": CMDS},
    {"deviceName": "Living room lamp", "model": "H6008", "device": "0B:76:D4:13:68:47:CC:2E", "supportCmds": CMDS},
    {"deviceName": "Bedroom bulb", "model": "H6008", "device": "6B:E5:D4:13:68:45:8B:F6", "supportCmds": CMDS},
    {"deviceName": "living room TV light", "model": "H6167", "device": OLD_STRIP, "supportCmds": CMDS},
    {"deviceName": "RGBIC TV Backlight", "model": "H6168", "device": NEW_STRIP, "supportCmds": CMDS},
]
ON_LAN = {BEDROOM_STRIP: {"ip": "192.0.2.22", "sku": "H6167"},
          NEW_STRIP: {"ip": "192.0.2.195", "sku": "H6168"}}


class AReplacedLightKeepsItsNameTests(unittest.TestCase):

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for p in (patch.object(config, "CACHE_FILE", Path(folder.name) / "devices.json"),
                  patch.object(lights.devmode, "faking", return_value=False),
                  patch.object(cloud, "call", return_value={"data": {"devices": ACCOUNT}}),
                  patch.object(cloud, "_call_v2", return_value={"code": 200, "data": []}),
                  patch.object(lights.lan, "discover", return_value=ON_LAN)):
            p.start()
            self.addCleanup(p.stop)

    def _by_name(self, room):
        found = lights.inventory(refresh=True, room=room)
        self.assertEqual(len(found), len({d["name"] for d in found}), "two lights share a name")
        return {d["name"]: d for d in found}

    def test_the_new_strip_is_the_living_room_tv_light(self) -> None:
        tv = self._by_name("living room")["living room TV light"]
        self.assertEqual((tv["id"], tv["model"], tv["ip"]), (NEW_STRIP, "H6168", "192.0.2.195"))
        self.assertEqual(tv["transport"], "lan")

    def test_the_bedroom_keeps_one_strip_and_it_is_its_own(self) -> None:
        bedroom = self._by_name("bedroom")
        self.assertEqual(bedroom["RGBIC TV Backlight"]["id"], BEDROOM_STRIP)
        self.assertNotIn(NEW_STRIP, {d["id"] for d in bedroom.values()})

    def test_the_old_strip_is_gone_from_every_room(self) -> None:
        ids = {d["id"] for d in self._by_name(config.EVERYWHERE).values()}
        self.assertNotIn(OLD_STRIP, ids)
        self.assertIn(NEW_STRIP, ids)

    def test_the_cached_list_reads_the_same(self) -> None:
        cloud.devices(refresh=True)
        with patch.object(cloud, "call", side_effect=AssertionError("the cache was fresh")):
            self.assertNotIn(OLD_STRIP, {d["device"] for d in cloud.devices()})

    def test_light_sync_knows_the_new_strip(self) -> None:
        lay = strip.layouts()["living room TV light"]
        self.assertEqual((lay["device"], lay["segments"]), (NEW_STRIP, 15))
        page = strip.page_layout("living room")["strips"]
        self.assertEqual([(s["name"], s["live"], len(s["points"])) for s in page],
                         [("living room TV light", True, 15)])


if __name__ == "__main__":
    unittest.main()
