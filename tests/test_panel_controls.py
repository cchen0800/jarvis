"""The browser panel as something Chris uses, not something he watches.

Every test here is a bug that reached him. The panel could open YouTube and
then only stare at it: no pause, no skip, no way back out of a video. Worse,
clicking and typing worked and reported failure, so Burse retried actions he
had already done or invented a way around them.
"""
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, stage


class ActIdTests(unittest.TestCase):
    """One counter, or the room waits on a number nobody will send.

    server.py had its own click counter and stage.act stamped its own over
    the top. They agreed only while every act was a click; the first scroll
    moved one and not the other, and from then on every click and keystroke
    answered "the screen did not answer within 6s" while working perfectly.
    """

    def test_the_id_the_appliance_is_told_is_the_id_the_room_waits_on(self) -> None:
        snap = stage.act({"do": "click", "ref": "ref_1", "expect": "Go"})
        self.assertEqual(server._act_id(snap), snap["act"]["id"])

    def test_a_scroll_between_two_clicks_does_not_desynchronise_them(self) -> None:
        first = server._act_id(stage.act({"do": "click", "ref": "ref_1"}))
        stage.act({"do": "scroll", "to": "down"})
        second = server._act_id(stage.act({"do": "click", "ref": "ref_2"}))
        self.assertGreater(second, first + 1, "the scroll must consume an id too")

    def test_a_payload_id_is_never_trusted(self) -> None:
        # Passing one in and hoping it survives is exactly what broke.
        snap = stage.act({"do": "click", "ref": "ref_1", "id": 999})
        self.assertNotEqual(snap["act"]["id"], 999)


class ActResultTests(unittest.TestCase):
    """What the screen says came back has to survive the trip."""

    def test_the_video_fields_are_carried_through(self) -> None:
        server._act_result({"id": 5, "ok": True, "paused": True,
                            "at": 90, "length": 3600, "muted": False})
        got = server._CLICK["result"]
        self.assertIs(got["paused"], True)
        self.assertEqual(got["at"], 90)
        self.assertEqual(got["length"], 3600)

    def test_a_nonsense_field_does_not_land(self) -> None:
        # It arrives over HTTP, so the shape is not to be trusted.
        server._act_result({"id": 6, "ok": True, "at": "soon"})
        self.assertNotIn("at", server._CLICK["result"])

    def test_a_click_result_still_looks_like_one(self) -> None:
        server._act_result({"id": 7, "ok": False, "why": "changed", "now": "Next"})
        got = server._CLICK["result"]
        self.assertEqual(got["why"], "changed")
        self.assertEqual(got["now"], "Next")


class ClockTests(unittest.TestCase):
    """Times are spoken out loud, so they are said the way a person says them."""

    def test_under_an_hour_has_no_hour(self) -> None:
        self.assertEqual(server._clock(90), "1:30")

    def test_over_an_hour_has_one(self) -> None:
        self.assertEqual(server._clock(3723), "1:02:03")

    def test_nothing_sensible_is_still_a_time(self) -> None:
        self.assertEqual(server._clock(None), "0:00")
        self.assertEqual(server._clock("soon"), "0:00")


class RefusalTests(unittest.TestCase):
    """A refusal names what would have worked."""

    def setUp(self) -> None:
        # The panel check comes first on purpose: "no browser panel is open"
        # is the more useful answer when there is nothing to control.
        stage.show("panel", {"size": "half", "at": "bottom-right",
                             "src": "https://example.com"})

    def test_nothing_to_control_is_said_before_anything_else(self) -> None:
        stage.show("idle", {})
        self.assertIn("no browser panel", server._panel_media({"verb": "play"})["why"])

    def test_an_unknown_verb_lists_the_real_ones(self) -> None:
        out = server._panel_media({"verb": "fast-forward-a-bit"})
        self.assertFalse(out["ok"])
        self.assertIn("pause", out["why"])

    def test_an_unknown_direction_lists_the_real_ones(self) -> None:
        out = server._panel_nav({"how": "sideways"})
        self.assertFalse(out["ok"])
        self.assertIn("back", out["why"])


class OneDispatchTableTests(unittest.TestCase):
    """Two classes route `browse`, and they used to carry a copy each.

    When only one learned a new action, the other fell through to the
    headless browser: the same sentence drove an invisible Chrome on one path
    and the panel on the other. This is the test that would have caught it.
    """

    def _browse_enum(self) -> list:
        for group in live.TOOLS:
            for spec in group.get("function_declarations", []):
                if spec.get("name") == "browse":
                    return spec["parameters"]["properties"]["action"]["enum"]
        self.fail("browse is not in the tool list any more")

    def test_every_stage_action_has_a_route(self) -> None:
        for action in self._browse_enum():
            if not action.startswith("stage_"):
                continue
            with self.subTest(action=action):
                self.assertIsNotNone(
                    live._stage_call({"action": action}),
                    f"{action} is offered to Burse but reaches no route")

    def test_the_headless_actions_are_left_alone(self) -> None:
        for action in ("open", "read", "click", "type", "scroll", "back"):
            self.assertIsNone(live._stage_call({"action": action}),
                              f"{action} is the headless browser, not the panel")

    def test_a_spoken_verb_is_understood(self) -> None:
        # The model says what a person says. "skip" is "forward".
        self.assertEqual(live._media_body({"verb": "skip"})["verb"], "forward")
        self.assertEqual(live._media_body({"verb": "stop"})["verb"], "pause")
