"""The living room's Game look when the PS5 wakes (homectl/ps5look.py).

Chris, 2026-12-18: "when the PS five turns on ... the lights automatically go
into a preset light mode", Game, with the lights from before coming back.
"""
from __future__ import annotations

import unittest

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import config, ps5look


class FakeLook:
    def __init__(self):
        self.on_calls = 0

    def put_on(self):
        self.on_calls += 1
        return {"ok": True, "message": "Movie look"}

    def status(self):
        return {"on": self.on_calls > 0}


class Watch:
    def __init__(self, reads, showing=False):
        self.reads, self.look, self.notes = list(reads), FakeLook(), []
        self.p = ps5look.Ps5Look(self.look, ps5=lambda: self.reads.pop(0),
                                 showing=lambda: showing, note=lambda k, **m: self.notes.append(m))

    def run(self):
        return [self.p.tick() for _ in range(len(self.reads))]


class TheGameLookComesOnAWake(unittest.TestCase):
    def test_rest_to_on_puts_on_game_once(self) -> None:
        w = Watch(["rest", "rest", "on", "on", "on"])
        self.assertEqual(w.run(), ["nothing", "nothing", "Game look", "nothing", "nothing"])
        self.assertEqual(w.look.on_calls, 1)

    def test_off_or_unknown_to_on_counts_too(self) -> None:
        w = Watch([None, "on"])
        self.assertEqual(w.run(), ["nothing", "Game look"])

    def test_a_ps5_already_on_at_start_is_left_alone(self) -> None:
        w = Watch(["on", "on"])
        self.assertEqual(w.run(), ["nothing", "nothing"])
        self.assertEqual(w.look.on_calls, 0)

    def test_each_wake_puts_it_on_again(self) -> None:
        w = Watch(["rest", "on", "rest", "on"])
        w.run()
        self.assertEqual(w.look.on_calls, 2)

    def test_a_light_show_stays(self) -> None:
        w = Watch(["rest", "on"], showing=True)
        self.assertEqual(w.run(), ["nothing", "kept the light show"])
        self.assertEqual(w.look.on_calls, 0)

    def test_a_dev_run_never_starts_it(self) -> None:
        self.assertIsNone(ps5look.start(look=FakeLook(), ps5=lambda: "on"))


class TheServerWiresIt(unittest.TestCase):
    def test_the_living_rooms_game_look_and_the_ps5(self) -> None:
        import server
        self.assertEqual(server._PS5_LOOK.room, config.LIVING_ROOM)
        self.assertEqual(server._PS5_LOOK.look, "living_room_game")
        self.assertIs(server._PS5_LOOK.app_open, server._ps5_on)

    def test_one_lost_packet_does_not_end_the_look(self) -> None:
        import server
        from unittest.mock import patch
        answers = [None, "on"]
        with patch.object(server.livingidle, "ps5_state", lambda: answers.pop(0)):
            self.assertTrue(server._ps5_on())



class AGuestsLineIsTheLivingRoomsOnly(unittest.TestCase):
    def test_a_confined_line_forces_the_room_and_strict(self) -> None:
        import server
        from unittest.mock import patch
        seen = []
        routes = dict(server.ROUTES["POST"])
        routes["/set"] = lambda q, b: seen.append(dict(b)) or {"ok": True, "results": []}
        with patch.dict(server.ROUTES, {"POST": routes}):
            code, _ = server._line_lights("/set", {"name": "all", "on": False, "room": "bedroom"}, config.LIVING_ROOM)
        self.assertEqual(code, 200)
        self.assertEqual(seen[0]["room"], config.LIVING_ROOM)
        self.assertTrue(seen[0]["strict"])

    def test_no_other_path_and_errors_come_back_as_the_door_says_them(self) -> None:
        import server
        self.assertEqual(server._line_lights("/finances", {})[0], 400)
        from unittest.mock import patch
        routes = dict(server.ROUTES["POST"])
        routes["/set"] = lambda q, b: (_ for _ in ()).throw(ValueError("No light called Moon"))
        with patch.dict(server.ROUTES, {"POST": routes}):
            self.assertEqual(server._line_lights("/set", {"name": "Moon"}), (400, {"ok": False, "error": "No light called Moon"}))


class ThePhoneSkipsTheReadBack(unittest.TestCase):
    def test_quick_answers_without_reading_the_light(self) -> None:
        from unittest.mock import patch
        from homectl import lights
        light = {"name": "Bedroom lamp", "room": config.DEFAULT_ROOM}
        with patch.object(lights, "targets", lambda *a, **k: [light]), \
                patch.object(lights, "apply", lambda t, **kw: {"ok": True}), \
                patch.object(lights, "claim", lambda *a, **k: None), \
                patch.object(lights.config, "hand_on_lights", lambda *a: None), \
                patch.object(lights, "_read_back", side_effect=AssertionError("read back")) as rb:
            out = lights.set_light("Bedroom lamp", brightness=40, verify=False)
        self.assertTrue(out["ok"])
        self.assertNotIn("observed", out)
        rb.assert_not_called()

    def test_the_phone_sends_quick_and_the_route_passes_it(self) -> None:
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        js = (root / "web" / "remote.js").read_text()
        self.assertEqual(js.count("strict: true, quick: true"), 2)
        self.assertIn('verify=not b.get("quick")', (root / "server.py").read_text())


if __name__ == "__main__":
    unittest.main()
