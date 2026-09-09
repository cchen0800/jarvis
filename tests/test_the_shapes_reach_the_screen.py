"""The shapes have a way in, and it is the only way in.

Twice now a drawing feature shipped with no door for the model: the grammar
validated, the page rendered, the route branched, and the one tool that
reached the route offered a schema from a different feature. Nothing looked
broken and nothing could be asked for. So this file pins the door itself: a
`shape` tool exists, every enum in its schema is asserted against the
server's own tuples (a kind added to shape.py can never again be a kind the
model is not offered), the body builder keeps every key, and both transports
post the same request to the same route.

It also pins what is gone. Chris, 2026-09-02: "i hate this new feature" (the
Manim scenes) and "this replaces the doodling as well". Neither tool may come
back quietly.
"""
from __future__ import annotations

import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import live as live_mod
from homectl import shape


def declarations():
    return [t for block in live_mod.TOOLS
            for t in block.get("function_declarations", [])]


def tool():
    return next(t for t in declarations() if t["name"] == "shape")


class TheModelIsOfferedAShapeTests(unittest.TestCase):
    def test_a_shape_tool_exists_and_the_old_ones_do_not(self):
        names = [t["name"] for t in declarations()]
        self.assertIn("shape", names)
        # The freehand doodle came back on 2026-09-08 at Chris's ask, as the
        # other hand rather than as a replacement. The 2D scene did not.
        self.assertIn("doodle", names, "the freehand doodle went again")
        self.assertNotIn("scene", names, "the 2D scene is back")

    def test_it_asks_for_objects_and_a_reason(self):
        self.assertEqual(sorted(tool()["parameters"]["required"]),
                         ["because", "objects"])

    def test_every_enum_matches_the_server(self):
        """An enum that drifts from the grammar is a value the model sends
        and the server drops, or a value the server takes and the model is
        never told about. Both are silent."""
        props = tool()["parameters"]["properties"]
        item = props["objects"]["items"]["properties"]
        self.assertEqual(sorted(item["kind"]["enum"]), sorted(shape.KINDS))
        self.assertEqual(sorted(item["color"]["enum"]), sorted(shape.PALETTE))
        self.assertEqual(sorted(item["spin"]["enum"]), sorted(shape.SPINS))
        self.assertEqual(sorted(item["form"]["enum"]), sorted(shape.FORMS))
        self.assertEqual(sorted(props["place"]["enum"]), sorted(shape.PLACES))
        for side in ("from", "to"):
            self.assertEqual(sorted(item[side]["properties"]["kind"]["enum"]),
                             sorted(shape.MORPHABLE))

    def test_every_field_the_grammar_reads_is_offered(self):
        """The grammar reads these off an object; a field the schema does
        not name is a field the model cannot send."""
        item = tool()["parameters"]["properties"]["objects"]["items"]["properties"]
        for key in ("fn", "xrange", "yrange", "x", "y", "z", "trange", "n",
                    "tube", "height", "turns", "p", "q", "count", "form",
                    "rings", "sides", "from", "to", "at", "size", "speed",
                    "pulse", "faces", "rainbow"):
            self.assertIn(key, item, key)

    def test_no_caption_anywhere(self):
        props = tool()["parameters"]["properties"]
        self.assertNotIn("caption", props)
        self.assertNotIn("caption", props["objects"]["items"]["properties"])


class BothDoorsCarryTheObjectsTests(unittest.TestCase):
    OBJECTS = [{"kind": "torus", "color": "magenta", "faces": True},
               {"kind": "grid", "n": 10}]

    def test_the_body_keeps_every_key(self):
        """The old bug: a body builder that dropped everything but strokes."""
        body = live_mod._shape_body({"objects": self.OBJECTS, "because": "why",
                                     "place": "center", "hold": 90})
        self.assertEqual(body, {"objects": self.OBJECTS, "because": "why",
                                "place": "center", "hold": 90})
        self.assertEqual(live_mod._shape_body({})["hold"], 60)

    def test_the_bedroom_door_posts_the_drawing(self):
        sent = {}

        class Fake(live_mod.Tools):
            def _server_post(self, path, body, timeout=30):
                sent.update({"path": path, "body": body})
                return {"ok": True}

        Fake().run("shape", {"objects": self.OBJECTS, "because": "why"})
        self.assertEqual(sent["path"], "/tv/mark")
        self.assertEqual(sent["body"]["objects"], self.OBJECTS)

    def test_the_laptop_door_posts_the_drawing(self):
        sent = {}

        class Fake(live_mod.HTTPTools):
            def _req(self, method, path, body=None):
                sent.update({"method": method, "path": path, "body": body})
                return {"ok": True}

        Fake("http://x", "t").run("shape", {"objects": self.OBJECTS,
                                            "because": "why"})
        self.assertEqual((sent["method"], sent["path"]), ("POST", "/tv/mark"))
        self.assertEqual(sent["body"]["objects"], self.OBJECTS)


class WhatTheRouteMakesOfItTests(unittest.TestCase):
    """The tool is only useful if what it sends survives the grammar."""

    def test_a_tool_call_becomes_a_drawable_picture(self):
        body = live_mod._shape_body({
            "objects": [{"kind": "surface", "fn": "sin(x) * cos(y)", "n": 16},
                        {"kind": "grid", "n": 12, "at": [0, -1, 0]},
                        {"kind": "knot", "p": 3, "q": 5, "rainbow": True}],
            "place": "center", "because": "showing him the saddle"})
        out = shape.normalize(body)
        self.assertEqual(out["shape"], "shapes")
        self.assertEqual(len(out["objects"]), 3)
        self.assertEqual(out["place"], "center")
        self.assertEqual(out["about"],
                         "a surface in cyan, a floor grid in cyan and a torus knot in rainbow")

    def test_a_drawing_with_nothing_drawable_is_refused(self):
        with self.assertRaises(ValueError):
            shape.normalize(live_mod._shape_body(
                {"objects": [{"kind": "nonsense"}], "because": "why"}))


if __name__ == "__main__":
    unittest.main()
