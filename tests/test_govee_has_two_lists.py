"""Govee keeps two lists of the account's lights, and a newer bulb is only
on the newer one.

On 2026-10-10 Chris put six H600B bulbs in the living room floor lamps. They
were on his Govee account, and Jarvis could not see them: every light had
always been read from Govee's old list, and that list does not carry the
H600B. So the old list is still read first, a light that is missing from it
is added from the newer list, and a command or a read for such a light goes
through the newer API and comes back in the old API's shape. Nothing that
calls this module has to know which list a light came from.

Every Govee light also has moving scenes of its own on the newer API
("Aurora", "Fire"). A light show starts one on a bulb that cannot take fast
colour changes.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import cloud, config, lights

CMDS = ["turn", "brightness", "color", "colorTem"]
# The bulb's id is a pretend one: a real bulb's id has a place in
# data/lamps.json, and that place would give it a lamp's name here.
STRIP, ARCH, BULB = "2B:BA:CC:AC:81:C6:53:40", "0B:76:D4:13:68:47:CC:2E", "AA:00:68:EE:8F:18:90:C4"
OLD = [{"deviceName": "RGBIC TV Backlight", "model": "H6168", "device": STRIP, "supportCmds": CMDS},
       {"deviceName": "Living room lamp", "model": "H6008", "device": ARCH, "supportCmds": CMDS}]


def cap(instance: str) -> dict:
    return {"type": "x", "instance": instance}


# What the newer list answered that day, cut down: the same two lights, one
# of the six bulbs, and a group that is not a light.
NEWER = [{"sku": "H6168", "device": STRIP, "deviceName": "RGBIC TV Backlight", "type": "devices.types.light",
          "capabilities": [cap("powerSwitch")]},
         {"sku": "H6008", "device": ARCH, "deviceName": "Living room lamp", "type": "devices.types.light",
          "capabilities": [cap("powerSwitch")]},
         {"sku": "H600B", "device": BULB, "deviceName": "Govee Smart Bulb", "type": "devices.types.light",
          "capabilities": [cap(i) for i in ("powerSwitch", "brightness", "colorRgb", "colorTemperatureK",
                                            "lightScene", "diyScene")]},
         {"sku": "DreamViewScenic", "device": 26120056, "deviceName": "General Group", "type": None,
          "capabilities": [cap("powerSwitch")]}]


class _Account(unittest.TestCase):

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.sent: list[tuple[str, dict | None]] = []
        self.answers: dict[str, dict] = {"/user/devices": {"code": 200, "data": NEWER}}

        def v2(path, body):
            self.sent.append((path, body))
            return self.answers.get(path, {"code": 200, "msg": "success"})

        for p in (patch.object(config, "CACHE_FILE", self.folder / "devices.json"),
                  patch.object(cloud, "SCENES_FILE", self.folder / "scenes.json"),
                  patch.object(cloud, "call", return_value={"data": {"devices": OLD}}),
                  patch.object(cloud, "_call_v2", side_effect=v2),
                  patch.dict(cloud._scenes, clear=True),
                  patch.dict(cloud._newer, clear=True),
                  patch.object(cloud, "_newer_read", False)):
            p.start()
            self.addCleanup(p.stop)

    def capability(self) -> dict:
        path, body = self.sent[-1]
        self.assertEqual(path, "/device/control")
        self.assertEqual((body["payload"]["sku"], body["payload"]["device"]), ("H600B", BULB))
        return body["payload"]["capability"]


class TheBulbIsOnTheAccountTests(_Account):

    def test_a_light_only_the_newer_list_has_is_added(self) -> None:
        rows = {r["device"]: r for r in cloud.devices(refresh=True)}
        self.assertEqual(sorted(rows), sorted([STRIP, ARCH, BULB]))
        self.assertEqual((rows[BULB]["model"], rows[BULB]["deviceName"], rows[BULB]["supportCmds"]),
                         ("H600B", "Govee Smart Bulb", CMDS))
        self.assertNotIn("newer", rows[ARCH], "a light on both lists is read from the old one")

    def test_the_saved_list_gives_the_same_and_asks_nobody(self) -> None:
        cloud.devices(refresh=True)
        self.sent.clear()
        with patch.object(cloud, "call", side_effect=AssertionError("the saved list was fresh")):
            self.assertIn(BULB, {r["device"] for r in cloud.devices()})
        self.assertEqual(self.sent, [])

    def test_a_list_saved_before_this_day_is_read_again(self) -> None:
        import time
        config.CACHE_FILE.write_text(json.dumps({"fetched": time.time(), "devices": OLD}))
        self.assertIn(BULB, {r["device"] for r in cloud.devices()})

    def test_one_failed_call_does_not_take_the_bulbs_out_of_the_room(self) -> None:
        cloud.devices(refresh=True)
        self.answers["/user/devices"] = {"error": "HTTP 503", "message": "busy"}
        self.assertIn(BULB, {r["device"] for r in cloud.devices(refresh=True)})

    def test_no_internet_past_the_hour_keeps_every_light(self) -> None:
        # An outage once raised here, and every light failed, LAN ones too.
        import urllib.error
        cloud.devices(refresh=True)
        saved = json.loads(config.CACHE_FILE.read_text())
        saved["fetched"] -= 7200          # the hour is up
        config.CACHE_FILE.write_text(json.dumps(saved))
        with patch.object(cloud, "_list_failed_at", 0.0), \
                patch.object(cloud, "call", side_effect=urllib.error.URLError("no route")) as asked:
            got = {r["device"] for r in cloud.devices()}
            self.assertEqual(got, {STRIP, ARCH, BULB})
            # The saved list stands for a while: a room read does not ask
            # Govee again on every light.
            for _ in range(5):
                self.assertEqual({r["device"] for r in cloud.devices()}, got)
            self.assertEqual(asked.call_count, 1)

    def test_an_error_answer_keeps_the_old_list_too(self) -> None:
        cloud.devices(refresh=True)
        with patch.object(cloud, "_list_failed_at", 0.0), \
                patch.object(cloud, "call", return_value={"error": "HTTP 429", "message": "slow down"}):
            self.assertIn(ARCH, {r["device"] for r in cloud.devices(refresh=True)})

    def test_the_spent_budget_is_not_a_crash(self) -> None:
        cloud.devices(refresh=True)
        with patch.object(cloud, "_list_failed_at", 0.0), \
                patch.object(cloud, "call", side_effect=RuntimeError("Govee daily budget spent")):
            self.assertIn(STRIP, {r["device"] for r in cloud.devices(refresh=True)})

    def test_the_bulb_takes_the_name_its_place_in_a_lamp_gives_it(self) -> None:
        lamp = {"name": "Left lamp", "room": config.LIVING_ROOM, "x": -0.5,
                "bulbs": [{"name": "Left lamp top", "y": 0.3, "device": BULB}]}
        with patch.dict(config.DEVICE_NAMES), patch.dict(config.ROOMS), \
                patch.object(lights.devmode, "faking", return_value=False), \
                patch.object(lights.lan, "discover", return_value={}), \
                patch.object(lights, "_plug_entries", return_value=[]):
            config._place_lamps([lamp])
            with patch.dict(config._ROOM_BY_LIGHT, {config._norm_light("Left lamp top"): config.LIVING_ROOM}):
                living = {d["name"]: d for d in lights.inventory(refresh=True, room=config.LIVING_ROOM)}
        self.assertEqual((living["Left lamp top"]["id"], living["Left lamp top"]["transport"]), (BULB, "cloud"))


class ACommandForTheBulbTests(_Account):

    def setUp(self) -> None:
        super().setUp()
        cloud.devices(refresh=True)
        self.sent.clear()

    def test_each_old_word_becomes_the_newer_command(self) -> None:
        for name, value, instance, sent in (("turn", "on", "powerSwitch", 1), ("turn", "off", "powerSwitch", 0),
                                            ("brightness", 40, "brightness", 40),
                                            ("color", {"r": 255, "g": 0, "b": 200}, "colorRgb", 0xFF00C8),
                                            ("colorTem", 2700, "colorTemperatureK", 2700)):
            self.assertEqual(cloud.control(BULB, "H600B", name, value), {"code": 200, "message": "Success"})
            got = self.capability()
            self.assertEqual((got["instance"], got["value"]), (instance, sent), name)

    def test_a_bulb_that_is_off_the_wifi_says_so(self) -> None:
        self.answers["/device/control"] = {"code": 400, "msg": "Device is offline. Please check the Wi-Fi connection."}
        got = cloud.control(BULB, "H600B", "turn", "on")
        self.assertEqual(got["code"], 400)
        self.assertIn("offline", got["message"])

    def test_a_light_on_the_old_list_still_goes_the_old_way(self) -> None:
        with patch.object(cloud, "call", return_value={"code": 200, "message": "Success"}) as old:
            cloud.control(ARCH, "H6008", "turn", "on")
        old.assert_called_once()
        self.assertEqual(self.sent, [])

    def test_what_the_bulb_reports_reads_like_any_other_light(self) -> None:
        def reported(**values):
            return {"code": 200, "payload": {"capabilities": [
                {"instance": k, "state": {"value": v}} for k, v in values.items()]}}

        self.answers["/device/state"] = reported(online=True, powerSwitch=1, brightness=100,
                                                 colorRgb=0xFF00C8, colorTemperatureK=0)
        props = cloud.state(BULB, "H600B")["data"]["properties"]
        self.assertEqual(props, [{"online": True}, {"powerState": "on"}, {"brightness": 100},
                                 {"color": {"r": 255, "g": 0, "b": 200}}])

        self.answers["/device/state"] = reported(online=True, powerSwitch=0, brightness=55,
                                                 colorRgb=0, colorTemperatureK=2700)
        props = cloud.state(BULB, "H600B")["data"]["properties"]
        self.assertEqual(props[1:], [{"powerState": "off"}, {"brightness": 55}, {"colorTemInKelvin": 2700}])

        self.answers["/device/state"] = reported(online=False, powerSwitch="", brightness="",
                                                 colorRgb="", colorTemperatureK="")
        self.assertEqual(cloud.state(BULB, "H600B")["data"]["properties"][0], {"online": False})

    def test_after_a_restart_the_bulb_is_still_known_from_the_saved_list(self) -> None:
        with patch.dict(cloud._newer, clear=True), patch.object(cloud, "_newer_read", False):
            cloud.control(BULB, "H600B", "turn", "on")
        self.assertEqual(self.capability()["instance"], "powerSwitch")


class TheBulbsOwnScenesTests(_Account):

    def setUp(self) -> None:
        super().setUp()
        self.answers["/device/scenes"] = {"code": 200, "payload": {"capabilities": [{
            "type": "devices.capabilities.dynamic_scene", "instance": "lightScene",
            "parameters": {"options": [{"name": "Aurora", "value": {"paramId": 3275, "id": 3125}},
                                       {"name": "Fire", "value": {"paramId": 3278, "id": 3128}}]}}]}}

    def test_a_scene_is_started_by_its_name(self) -> None:
        self.assertEqual(cloud.scene(BULB, "H600B", "aurora")["code"], 200)
        path, body = self.sent[-1]
        got = body["payload"]["capability"]
        self.assertEqual((path, got["type"], got["instance"], got["value"]),
                         ("/device/control", "devices.capabilities.dynamic_scene", "lightScene",
                          {"paramId": 3275, "id": 3125}))

    def test_the_list_is_asked_for_once_for_a_model(self) -> None:
        cloud.scene(BULB, "H600B", "Aurora")
        cloud.scene("72:19:E0:72:A1:5B:5D:C0", "H600B", "Fire")
        with patch.dict(cloud._scenes, clear=True):        # and a restart reads it from the file
            cloud.scene(BULB, "H600B", "Fire")
        self.assertEqual([p for p, _ in self.sent].count("/device/scenes"), 1)

    def test_a_scene_the_model_does_not_have_sends_nothing(self) -> None:
        self.assertEqual(cloud.scene(BULB, "H600B", "Lava")["code"], 404)
        self.assertNotIn("/device/control", [p for p, _ in self.sent])

    def test_no_answer_is_not_remembered_as_no_scenes(self) -> None:
        self.answers["/device/scenes"] = {"code": 429, "msg": "Too many requests"}
        self.assertEqual(cloud.scenes(BULB, "H600B"), {})
        del self.answers["/device/scenes"]
        self.assertEqual(cloud.scenes(BULB, "H600B"), {})   # the stand-in answers 200 with no scenes
        self.assertEqual([p for p, _ in self.sent].count("/device/scenes"), 2)


if __name__ == "__main__":
    unittest.main()
