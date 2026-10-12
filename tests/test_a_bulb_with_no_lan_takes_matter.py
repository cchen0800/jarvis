"""A bulb with no LAN Control is reached over Matter, and the cloud is the
way back.

The six H600B bulbs in the living room lamps answer through Govee's cloud and
have no LAN Control (Chris's screenshot, 2026-10-10). Paired over Matter
(homectl/matter.py) a bulb takes a command from the Mini directly. A light
command goes that way first. A bulb that does not answer there still gets the
command through the cloud, so a Matter server that is down never costs him a
light.
"""
from __future__ import annotations

import unittest
from unittest import mock

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import cloud, devmode, lights, matter

NODE = {"node": 4, "endpoint": 1, "available": True}
BULB = {"name": "Left lamp middle", "id": "88:B4:E0:72:A1:5B:58:8C", "model": "H600B",
        "transport": "cloud", "ip": None, "driver": "govee", "matter": NODE}


class TheLocalWayFirstTests(unittest.TestCase):

    def setUp(self) -> None:
        self.wire = {}
        for key, target, attr, kw in (
                ("faking", devmode, "faking", {"return_value": False}),
                ("turn", matter, "turn", {"return_value": True}),
                ("level", matter, "brightness", {"return_value": True}),
                ("colour", matter, "color", {"return_value": True}),
                ("white", matter, "color_temp", {"return_value": True}),
                ("state", cloud, "state", {"return_value": {"code": 200, "data": {"properties": [{"online": True}]}}}),
                ("control", cloud, "control", {"return_value": {"code": 200, "message": "Success"}})):
            p = mock.patch.object(target, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)

    def test_a_change_goes_over_matter_and_spends_no_cloud_call(self) -> None:
        got = lights.apply(BULB, on=True, brightness=40, color="ff0000")
        self.assertEqual((got["ok"], got["via"], got["applied"]), (True, "matter", ["on", "brightness=40", "color=ff0000"]))
        self.wire["turn"].assert_not_called()       # a level switches the bulb on by itself
        self.wire["level"].assert_called_once_with(NODE, 40)
        self.wire["colour"].assert_called_once_with(NODE, 255, 0, 0)
        self.wire["control"].assert_not_called()
        self.wire["state"].assert_not_called()

    def test_a_level_and_a_colour_go_one_after_the_other(self) -> None:
        """Sent side by side, a bulb answers "ok" to both and draws only the
        second (2026-10-11, measured against Govee's own read of the bulb:
        15 times of 15). A look left a lamp at the wrong brightness that way."""
        import time
        when: list = []
        self.wire["level"].side_effect = lambda *a, **k: when.append(("level", time.time())) or True
        self.wire["colour"].side_effect = lambda *a, **k: when.append(("colour", time.time())) or True
        self.wire["white"].side_effect = lambda *a, **k: when.append(("white", time.time())) or True
        lights.apply(BULB, on=True, brightness=40, color="ff0000")
        lights.apply(BULB, brightness=60, color_temp=2700)
        self.assertEqual([w[0] for w in when], ["level", "colour", "level", "white"])
        self.assertGreaterEqual(when[1][1] - when[0][1], matter.GAP_S - 0.01)
        self.assertGreaterEqual(when[3][1] - when[2][1], matter.GAP_S - 0.01)

    def test_off_and_white(self) -> None:
        lights.apply(BULB, color_temp=2700)
        self.wire["white"].assert_called_once_with(NODE, 2700)
        lights.apply(BULB, on=False)
        self.wire["turn"].assert_called_with(NODE, False)

    def test_on_alone_is_one_command(self) -> None:
        self.assertEqual(lights.apply(BULB, on=True)["applied"], ["on"])
        self.wire["turn"].assert_called_once_with(NODE, True)

    def test_a_bulb_that_does_not_answer_there_gets_it_through_the_cloud(self) -> None:
        self.wire["level"].return_value = False
        got = lights.apply(BULB, on=True, brightness=40)
        self.assertEqual((got["ok"], got["via"]), (True, "cloud"))
        self.assertEqual([c.args[2] for c in self.wire["control"].call_args_list], ["turn", "brightness"])

    def test_its_look_is_read_from_what_it_last_reported(self) -> None:
        with mock.patch.object(lights, "resolve", return_value=BULB), \
                mock.patch.object(matter, "state", return_value={"on": True, "brightness": 58, "colorTemInKelvin": 2700}):
            got = lights.get_state("Left lamp middle")
        self.assertEqual((got["reachable"], got["on"], got["brightness"], got["colorTemInKelvin"], got["transport"]),
                         (True, True, 58, 2700, "matter"))
        self.wire["state"].assert_not_called()

    def test_no_matter_server_and_the_cloud_is_asked(self) -> None:
        with mock.patch.object(lights, "resolve", return_value=BULB), \
                mock.patch.object(matter, "state", return_value=None):
            lights.get_state("Left lamp middle")
        self.wire["state"].assert_called_once()


class TheClientTests(unittest.TestCase):

    def test_it_is_off_in_the_dev_profile(self) -> None:
        """A test, or a run on the laptop, never reaches the real controller."""
        self.assertFalse(matter.enabled())
        self.assertIsNone(matter.node_for(BULB["id"]))

    def test_a_bulb_is_matched_by_its_wifi_address(self) -> None:
        """What the real H600B reported on 2026-10-10: the address is the
        last six bytes of its Govee id, sent as base64."""
        node = {"node_id": 4, "available": True, "attributes": {
            "0/51/0": [{"0": "WIFI_STA_DEF", "1": True, "4": "4HKhW1iM"}],
            "1/6/0": True, "1/8/0": 254, "1/768/8": 2, "1/768/7": 370}}
        with mock.patch.object(matter, "enabled", return_value=True), \
                mock.patch.object(matter, "ask", return_value={"result": [node]}), \
                mock.patch.object(matter, "_nodes_at", 0.0):
            self.assertEqual(matter.node_for(BULB["id"], refresh=True), NODE)
            self.assertIsNone(matter.node_for("1B:EA:68:EE:8F:18:90:C4"))

    def test_a_bulb_that_is_off_the_network_is_not_a_way(self) -> None:
        node = {"node_id": 4, "available": False, "attributes": {"0/51/0": [{"4": "4HKhW1iM"}], "1/6/0": True}}
        with mock.patch.object(matter, "enabled", return_value=True), \
                mock.patch.object(matter, "ask", return_value={"result": [node]}):
            self.assertIsNone(matter.node_for(BULB["id"], refresh=True))

    def test_what_a_bulb_reports_reads_like_any_light(self) -> None:
        def reported(**attrs):
            return {"result": {"attributes": {f"1/{k}": v for k, v in attrs.items()}}}

        with mock.patch.object(matter, "ask", return_value=reported(**{"6/0": True, "8/0": 148, "768/8": 2, "768/7": 370})):
            self.assertEqual(matter.state(NODE), {"on": True, "brightness": 58, "colorTemInKelvin": 2700})
        with mock.patch.object(matter, "ask", return_value=reported(**{"6/0": False, "8/0": 254, "768/8": 0, "768/0": 169, "768/1": 254})):
            got = matter.state(NODE)
        self.assertEqual((got["on"], got["brightness"]), (False, 100))
        self.assertGreater(got["color"]["b"], 240)
        self.assertLess(got["color"]["r"], 10)
        with mock.patch.object(matter, "ask", return_value={"error_code": -1}):
            self.assertIsNone(matter.state(NODE))

    def test_both_sends_one_then_the_other(self) -> None:
        import time
        when: list = []
        with mock.patch.object(matter, "brightness", side_effect=lambda *a, **k: when.append(("level", time.time())) or True), \
                mock.patch.object(matter, "color", side_effect=lambda *a, **k: when.append(("colour", time.time())) or True):
            self.assertTrue(matter.both(NODE, (255, 0, 0), 50))
            self.assertTrue(matter.both(NODE, (255, 0, 0), 50, colour_first=True))
            self.assertTrue(matter.both(NODE, (255, 0, 0), None))
        self.assertEqual([w[0] for w in when], ["level", "colour", "colour", "level", "colour"])
        self.assertGreaterEqual(when[1][1] - when[0][1], matter.GAP_S - 0.01)
        self.assertGreaterEqual(when[3][1] - when[2][1], matter.GAP_S - 0.01)

    def test_two_colours_the_bulb_cannot_tell_apart_are_one(self) -> None:
        self.assertEqual(matter.hue_sat(255, 0, 0), matter.hue_sat(255, 1, 0))
        self.assertNotEqual(matter.hue_sat(255, 0, 0), matter.hue_sat(255, 12, 0))

    def test_a_colour_goes_out_as_hue_and_saturation_at_full_strength(self) -> None:
        with mock.patch.object(matter, "ask", return_value={"result": None}) as ask:
            self.assertTrue(matter.color(NODE, 0, 0, 255, fade_s=0.4))
            self.assertTrue(matter.brightness(NODE, 100))
        colour, level = (c.args[1] for c in ask.call_args_list)
        self.assertEqual((colour["node_id"], colour["endpoint_id"], colour["cluster_id"], colour["command_name"]),
                         (4, 1, 768, "MoveToHueAndSaturation"))
        self.assertEqual((colour["payload"]["hue"], colour["payload"]["saturation"], colour["payload"]["transitionTime"]),
                         (169, 254, 4))
        self.assertEqual((level["cluster_id"], level["command_name"], level["payload"]["level"]), (8, "MoveToLevelWithOnOff", 254))


if __name__ == "__main__":
    unittest.main()
