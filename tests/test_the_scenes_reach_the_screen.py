"""The Manim scenes shipped, and nothing could ask for one.

Chris, 2026-09-02, after the deck deploy: "i dont see the new animations and
3d doodling".

Everything was there except the way in. `homectl/scene.py` validated the
grammar, `ui/src/scene.js` was compiled into `web/os.html`, and
`server._stage_mark` already branched on a `steps` key. But the only tool the
model could reach that route with was `doodle`, whose schema offers `strokes`
and nothing else, and whose `_doodle_body` builds a fixed dict that drops
every other key. So a scene was unreachable by voice: the model was never
told the capability existed, and could not have delivered the payload if it
had guessed.

This is the two-doors trap again, one level up. Both doors carried `doodle`
faithfully, so nothing looked missing; the gap was between the route and the
model, not between the transports.

A separate tool rather than another key on `doodle`: the two are different
acts. A doodle is his own hand drawing a cat over whatever is showing; a
scene is mathematics drawing itself in a corner while the deck keeps the
middle. One description cannot honestly ask for both.
"""
from __future__ import annotations

import unittest
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import live as live_mod
from homectl import scene


def declarations():
    return [t for block in live_mod.TOOLS
            for t in block.get("function_declarations", [])]


class TheModelIsOfferedASceneTests(unittest.TestCase):
    def test_a_scene_tool_exists(self):
        self.assertIn("scene", [t["name"] for t in declarations()])

    def test_it_asks_for_steps_and_a_reason(self):
        tool = next(t for t in declarations() if t["name"] == "scene")
        self.assertEqual(sorted(tool["parameters"]["required"]),
                         ["because", "steps"])

    def test_every_kind_the_server_draws_is_offered(self):
        """A kind missing from the schema is a kind the model never sends."""
        tool = next(t for t in declarations() if t["name"] == "scene")
        step = tool["parameters"]["properties"]["steps"]["items"]
        self.assertEqual(sorted(step["properties"]["kind"]["enum"]),
                         sorted(scene.KINDS))

    def test_the_corners_and_colours_match_the_server(self):
        tool = next(t for t in declarations() if t["name"] == "scene")
        props = tool["parameters"]["properties"]
        self.assertEqual(sorted(props["corner"]["enum"]), sorted(scene.ANCHORS))
        step = props["steps"]["items"]["properties"]
        self.assertEqual(sorted(step["color"]["enum"]), sorted(scene.PALETTE))
        self.assertEqual(sorted(step["in"]["enum"]), sorted(scene.ARRIVALS))

    def test_the_doodle_tool_is_left_alone(self):
        """A doodle is still freehand. The two acts stay separate."""
        doodle = next(t for t in declarations() if t["name"] == "doodle")
        self.assertNotIn("steps", doodle["parameters"]["properties"])


class BothDoorsCarryTheStepsTests(unittest.TestCase):
    STEPS = [{"kind": "axes", "x": [-6, 6], "y": [-3, 3]},
             {"kind": "graph", "fn": "sin(x)", "color": "blue"}]

    def test_the_body_keeps_the_steps(self):
        """The bug was a body builder that dropped everything but strokes."""
        body = live_mod._scene_body({"steps": self.STEPS, "because": "why"})
        self.assertEqual(body["steps"], self.STEPS)
        self.assertEqual(body["because"], "why")
        self.assertEqual(body["hold"], 40)

    def test_the_bedroom_door_posts_the_scene(self):
        sent = {}

        class Fake(live_mod.Tools):
            def _server_post(self, path, body, timeout=30):
                sent.update({"path": path, "body": body})
                return {"ok": True}

        Fake().run("scene", {"steps": self.STEPS, "because": "why"})
        self.assertEqual(sent["path"], "/tv/mark")
        self.assertEqual(sent["body"]["steps"], self.STEPS)

    def test_the_laptop_door_posts_the_scene(self):
        sent = {}

        class Fake(live_mod.HTTPTools):
            def _req(self, method, path, body=None):
                sent.update({"method": method, "path": path, "body": body})
                return {"ok": True}

        Fake("http://x", "t").run("scene", {"steps": self.STEPS,
                                            "because": "why"})
        self.assertEqual((sent["method"], sent["path"]), ("POST", "/tv/mark"))
        self.assertEqual(sent["body"]["steps"], self.STEPS)


class WhatTheRouteMakesOfItTests(unittest.TestCase):
    """The tool is only useful if what it sends survives the grammar."""

    def test_a_tool_call_becomes_a_drawable_scene(self):
        body = live_mod._scene_body({
            "steps": [{"kind": "axes", "x": [-6, 6], "y": [-3, 3]},
                      {"kind": "graph", "fn": "sin(x) * exp(-x/4)",
                       "x": [-6, 6], "color": "blue"},
                      {"kind": "label", "at": [3, 2], "text": "damped"}],
            "scene": "damped sine", "because": "showing the curve"})
        out = scene.normalize(body)
        self.assertEqual(out["shape"], "scene")
        self.assertEqual(len(out["steps"]), 3)
        self.assertEqual(out["corner"], scene.DEFAULT_ANCHOR)

    def test_the_expression_is_sampled_here_not_on_the_page(self):
        """An expression is code; points are data. The page gets points."""
        out = scene.normalize(live_mod._scene_body({
            "steps": [{"kind": "graph", "fn": "sin(x)", "x": [-6, 6]}],
            "because": "why"}))
        graph = out["steps"][0]
        self.assertIn("points", graph)
        self.assertNotIn("fn", graph)
        self.assertGreater(len(graph["points"]), 2)

    def test_a_scene_with_no_drawable_step_is_refused(self):
        with self.assertRaises(ValueError):
            scene.normalize(live_mod._scene_body(
                {"steps": [{"kind": "nonsense"}], "because": "why"}))

    def test_an_expression_outside_the_whitelist_is_refused(self):
        """A graph that silently plots the wrong thing is worse than none."""
        with self.assertRaises(ValueError):
            scene.normalize(live_mod._scene_body({
                "steps": [{"kind": "graph", "fn": "__import__('os').system('x')"}],
                "because": "why"}))


if __name__ == "__main__":
    unittest.main()
