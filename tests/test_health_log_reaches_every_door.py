"""health_log, through every door the room has.

Nearly every capability in this repo is implemented twice, once as a route
in server.py and once on live.Tools, and the bedroom runs live.Tools. Five
fixes before this one passed their tests and changed nothing in the room
because they landed in the wrong copy (see ARCHITECTURE.md, "Two doors to
every tool"). So this proves health_log exists and dispatches the same way
through server.py, live.Tools (the bedroom) and live.HTTPTools (the laptop).
"""
from __future__ import annotations

import unittest
from unittest import mock

import tests.support  # noqa: F401
from homectl import basislog, live


def _declared(tools) -> dict:
    return {f["name"]: f for group in tools
            for f in group.get("function_declarations", [])}


class TheToolExistsTests(unittest.TestCase):

    def test_the_live_model_is_offered_it(self):
        tools = _declared(live.TOOLS)
        self.assertIn("health_log", tools)
        kinds = tools["health_log"]["parameters"]["properties"]["kind"]["enum"]
        for k in ("weight", "set", "meal", "sleep", "drink", "knee"):
            self.assertIn(k, kinds)

    def test_it_survives_the_per_machine_filter(self):
        # No screen involved in logging a set, so it must not be stripped
        # as TV-only the way `watch` is.
        self.assertIn("health_log", _declared(live.tools_here()))


class OneDoorTests(unittest.TestCase):

    def test_the_bedroom_door_calls_basislog_directly(self):
        with mock.patch.object(basislog, "run",
                               return_value={"ok": True}) as fn:
            out = live.Tools().run("health_log", {"kind": "drink", "count": 2})
        fn.assert_called_once_with({"kind": "drink", "count": 2})
        self.assertTrue(out.get("ok") or out.get("result", {}).get("ok"))

    def test_the_laptop_door_posts_to_body_log_kind(self):
        got = []
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: got.append((m, p, b)) or {}
        h._health_log({"kind": "weight", "weight_lb": 178})
        self.assertEqual(got[0][:2], ("POST", "/body/log_kind"))
        self.assertEqual(got[0][2]["weight_lb"], 178)

    def test_the_server_route_ends_in_the_same_place(self):
        import server
        with mock.patch.object(basislog, "run", return_value={"ok": 1}) as fn:
            server.ROUTES["POST"]["/body/log_kind"]({}, {"kind": "sleep",
                                                          "hours": 6.5})
        self.assertEqual(fn.call_args[0][0], {"kind": "sleep", "hours": 6.5})

    def test_a_report_carries_what_basis_actually_said_not_a_guess(self):
        # House rule: report the observation, not the intent. A refusal
        # must reach the model as the refusal, unmassaged.
        with mock.patch.object(basislog, "run",
                               return_value={"error": "basis is down: timed out"}):
            out = live.Tools().run("health_log", {"kind": "weight",
                                                   "weight_lb": 178})
        self.assertIn("basis is down", out["result"]["error"])


if __name__ == "__main__":
    unittest.main()
