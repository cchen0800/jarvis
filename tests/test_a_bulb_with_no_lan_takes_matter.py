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

import concurrent.futures
import threading
import time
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

    def test_whoever_feeds_the_bulb_lets_go_before_the_change_is_sent(self) -> None:
        """A bulb in a light show is always in the middle of a fade. A level
        and a colour sent into a fade came out right 3 times of 30 on the
        six lamp bulbs (2026-10-12), and 30 of 30 once the fade was stopped
        first. So the show is told before the change goes."""
        order: list = []
        let_go = lambda name: order.append(("let go", name))
        self.wire["level"].side_effect = lambda *a, **k: order.append(("level",)) or True
        with mock.patch.object(lights, "_feeders", [let_go]):
            lights.apply(BULB, brightness=40)
        self.assertEqual(order, [("let go", BULB["name"]), ("level",)])

    def test_after_a_stopped_fade_a_colour_goes_as_two_changes(self) -> None:
        """A bulb whose fade was stopped a moment ago can take the hue of
        the next colour and keep its old saturation, and answer "ok". The
        same colour again is no change to it. One step off, then the
        colour, are two real changes."""
        order: list = []
        self.wire["colour"].side_effect = lambda node, r, g, b, **k: order.append(("colour", matter.hue_sat(r, g, b))) or True
        with mock.patch.object(lights, "_feeders", [lambda name: True]), \
                mock.patch.object(matter, "color_hs", side_effect=lambda node, hue, sat, **k: order.append(("near", (hue, sat))) or True):
            got = lights.apply(BULB, color="60d2ff")
        hue, sat = matter.hue_sat(0x60, 0xd2, 0xff)
        self.assertEqual(order, [("near", (hue, sat - 3)), ("colour", (hue, sat))])
        self.assertEqual(got["applied"], ["on", "color=60d2ff"], "and it is named once")
        order.clear()
        with mock.patch.object(lights, "_feeders", [lambda name: False]), \
                mock.patch.object(matter, "color_hs", side_effect=lambda *a, **k: order.append(("near",)) or True):
            lights.apply(BULB, color="60d2ff")
        self.assertEqual([o[0] for o in order], ["colour"], "a bulb at rest gets its colour once")

    def test_a_feeder_that_throws_does_not_stop_the_change(self) -> None:
        def broken(name):
            raise RuntimeError("no")
        with mock.patch.object(lights, "_feeders", [broken]):
            self.assertTrue(lights.apply(BULB, brightness=40)["ok"])

    def test_the_light_show_is_such_a_feeder(self) -> None:
        from homectl import wallshow
        self.assertIn(wallshow._release, lights._feeders)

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

    def test_a_live_read_asks_the_bulb_and_never_the_copy(self) -> None:
        """The Matter server's copy can be two minutes old (design/LAMPS.md).
        A look that is kept (a lamp theme, a saved look) is read live."""
        asked = []

        def state(node, live=False):
            asked.append(live)
            return {"on": True, "brightness": 40, "colorTemInKelvin": 3000} if live else {"on": True, "brightness": 99}
        with mock.patch.object(lights, "resolve", return_value=BULB), \
                mock.patch.object(matter, "state", side_effect=state):
            got = lights.get_state("Left lamp middle", live=True)
        self.assertEqual((got["brightness"], got["colorTemInKelvin"], got["transport"]), (40, 3000, "matter"))
        self.assertEqual(asked, [True])
        self.wire["state"].assert_not_called()

    def test_a_bulb_that_does_not_answer_a_live_read_is_read_from_govee(self) -> None:
        asked = []

        def state(node, live=False):
            asked.append(live)
            return None if live else {"on": True, "brightness": 99}
        with mock.patch.object(lights, "resolve", return_value=BULB), \
                mock.patch.object(matter, "state", side_effect=state):
            lights.get_state("Left lamp middle", live=True)
        self.assertEqual(asked, [True], "the copy is never the answer")
        self.wire["state"].assert_called_once()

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

    def test_a_live_read_asks_the_bulb_and_not_the_servers_copy(self) -> None:
        """The server's copy is what the bulb last reported. A bulb on a bad
        Wi-Fi link stops reporting, and the copy stands still for up to two
        minutes. A light show reads the room before it starts, so it asks
        the bulb itself."""
        live = {"result": {"1/6/0": True, "1/8/0": 234, "1/768/8": 0, "1/768/0": 139, "1/768/1": 158, "1/768/7": 370}}
        with mock.patch.object(matter, "ask", return_value=live) as ask:
            got = matter.state(NODE, live=True)
        self.assertEqual(ask.call_args.args[0], "read_attribute")
        self.assertEqual(ask.call_args.args[1]["node_id"], 4)
        self.assertEqual((got["on"], got["brightness"]), (True, 92))
        self.assertGreater(got["color"]["b"], 240)
        with mock.patch.object(matter, "ask", return_value={"error_code": -1, "details": "timeout"}):
            self.assertIsNone(matter.state(NODE, live=True), "a bulb that does not answer has no look to give")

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

    def test_a_fade_can_be_stopped_where_it_is(self) -> None:
        """A level or a white sent into a fade is lost. A light show ends a
        bulb's last fade with this before it gives the bulb back."""
        with mock.patch.object(matter, "ask", return_value={"result": None}) as ask:
            self.assertTrue(matter.stop_colour(NODE))
        sent = ask.call_args.args[1]
        self.assertEqual((sent["node_id"], sent["cluster_id"], sent["command_name"]), (4, 768, "StopMoveStep"))
        with mock.patch.object(matter, "ask", return_value={"error_code": 1}):
            self.assertFalse(matter.stop_colour(NODE))


class OneCommandAtATimeTests(unittest.TestCase):
    """2026-10-12, a bad Wi-Fi hour. A show sent Right lamp top its start
    level (100 %). The bulb was off the air, and after 5 s the wait for its
    answer gave up. Chris's level (60 %) went out a second later. The Matter
    server was still sending the old level. The bulb came back 11 s after
    the first one was sent, took both at the same moment, the old one last,
    and stayed at 100 %. Both were answered "ok"."""

    OTHER = {"node": 13, "endpoint": 1, "available": True}

    def setUp(self) -> None:
        for held in (matter._unanswered, matter._turns):
            held.clear()
            self.addCleanup(held.clear)

    def test_a_command_waits_for_the_one_before_it_to_be_answered(self) -> None:
        old = concurrent.futures.Future()
        matter._unanswered[NODE["node"]] = (old, time.time())
        answered: list = []

        def answer() -> None:
            answered.append(time.time())
            old.set_result({"result": None})

        threading.Timer(0.2, answer).start()
        sent: list = []
        with mock.patch.object(matter, "ask", side_effect=lambda *a, **kw: sent.append(time.time()) or {"result": None}):
            self.assertTrue(matter.brightness(NODE, 60))
        self.assertGreaterEqual(sent[0], answered[0], "his level goes after the old level has landed")

    def test_it_does_not_wait_for_ever(self) -> None:
        """A command the Matter server gave up on is never answered."""
        matter._unanswered[NODE["node"]] = (concurrent.futures.Future(), time.time() - matter.LATE_S + 0.15)
        began = time.time()
        with mock.patch.object(matter, "ask", return_value={"result": None}) as ask:
            self.assertTrue(matter.brightness(NODE, 60))
        ask.assert_called_once()
        self.assertTrue(0.1 <= time.time() - began < 1.0, time.time() - began)
        self.assertGreater(matter.LATE_S, matter.ANSWER_WAIT_S, "longer than this module's own wait, or it waits for nothing")
        self.assertGreaterEqual(matter.LATE_S, 14.2, "the latest answer seen on the real bulbs")

    def test_an_answered_command_and_another_bulbs_command_hold_nothing_up(self) -> None:
        done = concurrent.futures.Future()
        done.set_result({"result": None})
        matter._unanswered[NODE["node"]] = (done, time.time())
        matter._unanswered[self.OTHER["node"]] = (concurrent.futures.Future(), time.time())
        began = time.time()
        with mock.patch.object(matter, "ask", return_value={"result": None}):
            self.assertTrue(matter.color_hs(NODE, 10, 200))
        self.assertLess(time.time() - began, 0.1)

    def test_a_frame_of_an_effect_does_not_wait(self) -> None:
        """An effect sends with no wait for an answer (wait=False)."""
        matter._unanswered[NODE["node"]] = (concurrent.futures.Future(), time.time())
        began = time.time()
        with mock.patch.object(matter, "tell", return_value=True) as tell:
            self.assertTrue(matter.color_hs(NODE, 10, 200, wait=False))
        tell.assert_called_once()
        self.assertLess(time.time() - began, 0.1)

    def test_two_senders_to_one_bulb_take_turns_and_two_bulbs_do_not(self) -> None:
        busy: dict = {}
        most: dict = {}
        together: list = []
        guard = threading.Lock()

        def ask(command, args, timeout=0.0):
            node = args["node_id"]
            with guard:
                busy[node] = busy.get(node, 0) + 1
                most[node] = max(most.get(node, 0), busy[node])
                together.append(sum(busy.values()))
            time.sleep(0.08)
            with guard:
                busy[node] -= 1
            return {"result": None}

        with mock.patch.object(matter, "ask", side_effect=ask):
            jobs = [threading.Thread(target=matter.brightness, args=(node, 50))
                    for node in (NODE, NODE, NODE, self.OTHER, self.OTHER)]
            for j in jobs:
                j.start()
            for j in jobs:
                j.join(5)
        self.assertEqual(most, {NODE["node"]: 1, self.OTHER["node"]: 1})
        self.assertEqual(max(together), 2, "one bulb's turn does not hold another bulb up")

    def test_the_wait_for_an_answer_is_kept_for_the_next_command(self) -> None:
        """With the real `ask`: what it sent and has no answer to yet."""
        pending = concurrent.futures.Future()
        with mock.patch.object(matter, "_connected", return_value=True), \
                mock.patch.object(matter, "_send", new=mock.Mock(return_value=None)), \
                mock.patch.object(matter.asyncio, "run_coroutine_threadsafe", return_value=pending), \
                mock.patch.object(matter, "ANSWER_WAIT_S", 0.05):
            self.assertFalse(matter.brightness(NODE, 100), "no answer in time reads as a miss")
            matter.state(NODE)      # a read is not a command, and is not kept
        self.assertIs(matter._unanswered[NODE["node"]][0], pending)
        self.assertEqual(list(matter._unanswered), [NODE["node"]])


if __name__ == "__main__":
    unittest.main()
