"""The health tool, through every door the room has.

Two doors to every tool: live.Tools is what the bedroom runs, HTTPTools is
the laptop's copy, and the MCP server is what the deep brain sees. Four
fixes on 2026-08-31 passed their tests and changed nothing in the room
because they landed on one door only. So the dispatch lives in one function,
health.run, and this file proves each door reaches it.
"""
from __future__ import annotations

import unittest
from unittest import mock

import tests.support  # noqa: F401
from homectl import health, live


def _declared(tools) -> dict:
    return {f["name"]: f for group in tools
            for f in group.get("function_declarations", [])}


class TheToolExistsTests(unittest.TestCase):

    def test_the_live_model_is_offered_it(self):
        tools = _declared(live.TOOLS)
        self.assertIn("health", tools)
        tool = tools["health"]
        actions = tool["parameters"]["properties"]["action"]["enum"]
        for a in ("today", "log_drinks", "log_knee", "log_set", "log_sleep"):
            self.assertIn(a, actions)

    def test_it_survives_the_per_machine_filter(self):
        # No screen needed for a drink, so it must not be stripped as TV-only.
        self.assertIn("health", _declared(live.tools_here()))

    def test_the_persona_knows_where_his_body_lives(self):
        self.assertIn("health tool", live.PERSONA)
        self.assertIn("never comment on it unasked", live.PERSONA)


class OneDoorTests(unittest.TestCase):

    def test_the_bedroom_door_reads_today(self):
        with mock.patch.object(health, "today", return_value={"day": "x"}) as fn:
            out = live.Tools()._health({"action": "today"})
        self.assertEqual(out, {"day": "x"})
        fn.assert_called_once()

    def test_a_drink_is_logged_without_a_confirm_step(self):
        with mock.patch.object(health, "log_drinks",
                               return_value={"ok": True, "now": {"left": 3}}) as fn:
            out = live.Tools().run("health", {"action": "log_drinks", "count": 2})
        fn.assert_called_once_with(2)
        self.assertTrue(out.get("ok") or out.get("result", {}).get("ok"))

    def test_a_bad_number_comes_back_as_words(self):
        with mock.patch.object(health, "log_knee",
                               side_effect=ValueError("14 is not a score out of ten")):
            out = health.run({"action": "log_knee", "during": 14})
        self.assertIn("not a score", out["error"])

    def test_a_missing_database_is_a_fact_not_a_crash(self):
        with mock.patch.object(health, "workout",
                               side_effect=FileNotFoundError("no Basis database")):
            out = health.run({"action": "workout"})
        self.assertIn("no Basis database", out["error"])

    def test_a_made_up_action_names_the_real_ones(self):
        out = health.run({"action": "log_mood"})
        self.assertIn("log_mood", out["error"])
        self.assertIn("log_drinks", out["actions"])

    def test_the_laptop_door_sends_the_same_thing(self):
        got = []
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: got.append((m, p, b)) or {}
        h._health({"action": "today"})
        h._health({"action": "log_sleep", "hours": 6.5})
        self.assertEqual(got[0], ("GET", "/body?what=today", None))
        self.assertEqual(got[1][:2], ("POST", "/body/log"))
        self.assertEqual(got[1][2]["hours"], 6.5)

    def test_the_server_routes_exist_and_end_in_the_same_place(self):
        import server
        with mock.patch.object(health, "run", return_value={"ok": 1}) as fn:
            server.ROUTES["GET"]["/body"]({"what": "plan"}, {})
            server.ROUTES["POST"]["/body/log"]({}, {"action": "log_drinks",
                                                     "count": 1})
        self.assertEqual(fn.call_args_list[0][0][0], {"action": "plan"})
        self.assertEqual(fn.call_args_list[1][0][0]["action"], "log_drinks")

    def test_the_deep_brain_has_both_halves(self):
        src = open("mcp_server.py").read()
        self.assertIn("def health(", src)
        self.assertIn("def health_log(", src)
        self.assertIn('"/body/log"', src)


if __name__ == "__main__":
    unittest.main()
