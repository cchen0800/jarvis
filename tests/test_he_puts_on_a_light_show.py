"""Asked for a light show, he puts one on, and the room comes back after.

Chris, 2026-09-01: "add a function for Jarvis to do a wave with the lights,
or put on a really cool light show." Every animation in the room was Jarvis's
own until now (the breathe while he listens, the pulse when a text lands);
none of it was something Chris could ask for.

What these hold: the show paints the room and hands it back exactly; a light
Chris touches mid-show is his and is never painted over or "restored"; a
show has an end; and the same command works through every door, because the
lights and the music each had two implementations tonight and three fixes
landed in the copy the bedroom does not use.
"""
from __future__ import annotations

import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, express, lights, lightshow


def room() -> dict:
    """What the room looks like. An off light is just off: a real bulb keeps
    whatever colour it last wore, and nobody can see it.

    The bedroom, because that is the room a show plays in. Rooms arrived on
    2026-09-19 and the simulator gained a living room, which this used to
    sweep in and then fail on: the show had correctly left it alone.
    """
    return {d["name"]: ((True, tuple(d["rgb"]), d["brightness"]) if d["on"]
                        else (False,))
            for d in devmode.snapshot()["lights"]
            if config.room_of(d["name"]) == config.DEFAULT_ROOM}


def settle():
    """Wait for the show thread to finish and hand back."""
    for _ in range(100):
        if not lightshow.status()["running"]:
            return
        time.sleep(0.05)
    raise AssertionError("the show never ended")


class TheRoomPerformsAndComesBackTests(unittest.TestCase):

    def setUp(self):
        lightshow.stop()
        devmode.reset()
        lights.clear_claims()
        # A known look: warm, dim, on. The bulb off, so "off" is restored too.
        lights.set_light("all", on=True, brightness=35, color="warm")
        lights.set_light("Bedroom bulb", on=False)
        lights.clear_claims()
        self.before = room()

    def tearDown(self):
        lightshow.stop()
        settle()

    def test_the_lights_actually_move(self):
        out = lightshow.start("wave", seconds=3)
        self.assertTrue(out["ok"])
        self.assertEqual(out["show"], "wave")
        self.assertEqual(out["said"], "Wave's on.")
        time.sleep(0.4)
        first = room()
        time.sleep(0.35)
        second = room()
        self.assertTrue(all(on for on, *_ in first.values()),
                        "every light is on during the show")
        self.assertNotEqual(first, self.before, "the show painted the room")
        self.assertNotEqual(first, second, "and kept painting it")
        self.assertGreater(lightshow.status()["frames"], 2)

    def test_the_room_comes_back_when_it_ends(self):
        lightshow.start("party", seconds=lightshow.MIN_S)
        time.sleep(0.3)
        self.assertNotEqual(room(), self.before)
        settle()
        self.assertEqual(room(), self.before)

    def test_stop_puts_it_back_at_once(self):
        lightshow.start("rainbow", seconds=60)
        time.sleep(0.3)
        out = lightshow.stop()
        self.assertTrue(out["was_running"])
        self.assertEqual(out["said"], "Show's over.")
        self.assertEqual(room(), self.before)
        self.assertEqual(lightshow.stop()["was_running"], False)

    def test_every_show_runs(self):
        for name in lightshow.SHOWS:
            with self.subTest(show=name):
                lightshow.start(name, seconds=3)
                time.sleep(0.3)
                self.assertGreater(lightshow.status()["frames"], 0)
                self.assertNotEqual(room(), self.before)
                lightshow.stop()
                self.assertEqual(room(), self.before)

    def test_a_show_has_an_end(self):
        """A show that runs until someone stops it is a show he has to
        remember to stop. Thirty seconds by default, ten minutes at most."""
        self.assertEqual(lightshow._seconds(None), lightshow.DEFAULT_S)
        self.assertEqual(lightshow._seconds(""), lightshow.DEFAULT_S)
        self.assertEqual(lightshow._seconds("banana"), lightshow.DEFAULT_S)
        self.assertEqual(lightshow._seconds(99999), lightshow.MAX_S)
        self.assertEqual(lightshow._seconds(0), lightshow.MIN_S)
        out = lightshow.start(seconds=120)
        self.assertEqual(out["seconds"], 120)
        self.assertEqual(out["show"], "medley")
        self.assertEqual(out["said"], "Show's on.")


class TheRealNetworkIsSparedTests(unittest.TestCase):
    """2026-10-21 audit: every frame sent each light on the local network a
    level and a colour, 20 packets a second. Govee emailed "abnormal
    requests" for the bedroom's bars and bulb at 10 a second (2026-10-18).
    A light there now takes a change once a second at most, and only what
    changed. No real light: pretend wires stand in for the network."""

    def test_a_lan_light_takes_a_change_once_a_second_at_most(self):
        bars = {"name": "Chris Light Bars", "transport": "lan", "ip": "192.0.2.7"}
        bulb = {"name": "Bedroom bulb", "transport": "lan", "ip": "192.0.2.8"}
        sent: list[tuple[float, str, str]] = []
        lights.clear_claims()
        began = time.time()
        with mock.patch.object(lightshow.devmode, "faking", return_value=False), \
                mock.patch.object(lightshow.lan, "turn"), \
                mock.patch.object(lightshow.lan, "color",
                                  side_effect=lambda ip, *rgb, **k: sent.append((time.time() - began, ip, "colour"))), \
                mock.patch.object(lightshow.lan, "brightness",
                                  side_effect=lambda ip, *a, **k: sent.append((time.time() - began, ip, "level"))), \
                mock.patch.object(lightshow, "_flag"), \
                mock.patch.object(lightshow.express, "_restore"):
            lightshow._stop.clear()
            lightshow._run("wave", [bars, bulb], 2.5, {})
        for ip in (bars["ip"], bulb["ip"]):
            times = sorted({round(at, 1) for at, where, _ in sent if where == ip})     # a change is a level and a colour together
            self.assertTrue(times, ip)
            self.assertLessEqual(len(times), 3, (ip, times))
            gaps = [b - a for a, b in zip(times, times[1:])]
            self.assertTrue(all(g >= lightshow.LAN_EACH_S - 0.15 for g in gaps), gaps)
            self.assertLessEqual(len([w for _, where, w in sent if where == ip]), 6)

    def test_a_change_sends_only_what_changed(self):
        light = {"name": "Bedroom bulb", "transport": "lan", "ip": "192.0.2.8"}
        with mock.patch.object(lightshow.lan, "color") as colour, \
                mock.patch.object(lightshow.lan, "brightness") as level:
            lightshow._paint(light, (10, 20, 30), 50, False, ((10, 20, 30), 40, 0.0, 0.0))
        colour.assert_not_called()
        level.assert_called_once_with("192.0.2.8", 50, repeat=1)


class ALightHeTouchesIsHisTests(unittest.TestCase):

    def setUp(self):
        lightshow.stop()
        devmode.reset()
        lights.clear_claims()
        lights.set_light("all", on=True, brightness=35, color="warm")
        lights.clear_claims()

    def tearDown(self):
        lightshow.stop()
        settle()

    def test_his_colour_survives_the_show(self):
        lightshow.start("wave", seconds=3)
        time.sleep(0.3)
        lights.set_light("Bedroom bulb", color="blue")
        time.sleep(0.4)
        self.assertEqual(room()["Bedroom bulb"][1], (0, 0, 255),
                         "the show stopped painting the bulb")
        self.assertIn("Bedroom bulb", lightshow.status().get("yielded", []))
        lightshow.stop()
        self.assertEqual(room()["Bedroom bulb"][1], (0, 0, 255),
                         "and did not put the old look back over his")
        self.assertEqual(room()["Chris Light Bars"][1],
                         lights.NAMED_COLOURS["warm"],
                         "the lights he left alone were restored")

    def test_taking_every_light_ends_the_show(self):
        lightshow.start("wave", seconds=60)
        time.sleep(0.3)
        lights.set_light("all", on=False)
        settle()
        self.assertTrue(all(not on for on, *_ in room().values()))


class SwitchingShowsKeepsTheFirstLookTests(unittest.TestCase):

    def setUp(self):
        lightshow.stop()
        devmode.reset()
        lights.clear_claims()
        lights.set_light("all", on=True, brightness=35, color="warm")
        lights.clear_claims()
        self.before = room()

    def tearDown(self):
        lightshow.stop()
        settle()

    def test_the_room_returns_to_before_the_first_show(self):
        """"Do the wave" halfway through the medley must not snapshot a
        medley frame as the look to put back."""
        lightshow.start("medley", seconds=60)
        time.sleep(0.3)
        out = lightshow.start("wave", seconds=60)
        self.assertEqual(out["switched_from"], "medley")
        time.sleep(0.3)
        self.assertEqual(lightshow.status()["show"], "wave")
        lightshow.stop()
        self.assertEqual(room(), self.before)


class HeSaysItHisOwnWayTests(unittest.TestCase):

    def test_the_names_and_their_synonyms(self):
        self.assertEqual(lightshow.pick(None), "medley")
        self.assertEqual(lightshow.pick(""), "medley")
        self.assertEqual(lightshow.pick("light show"), "medley")
        self.assertEqual(lightshow.pick("wave"), "wave")
        self.assertEqual(lightshow.pick("the wave one"), "wave")
        self.assertEqual(lightshow.pick("dance"), "party")
        self.assertEqual(lightshow.pick("disco"), "party")
        self.assertEqual(lightshow.pick("fireplace"), "fire")

    def test_a_show_that_does_not_exist_is_named_as_such(self):
        with self.assertRaises(ValueError) as caught:
            lightshow.pick("juggling")
        self.assertIn("wave", str(caught.exception))


class TheFastLaneTests(unittest.TestCase):
    """"Light show" must not wait on a language model, and "put on a light
    show" must not reach the music lane as a song called "a light show"."""

    def said(self, text: str):
        import server
        with mock.patch.object(server.lightshow, "start",
                               return_value={"said": "Show's on."}) as start, \
             mock.patch.object(server.lightshow, "stop",
                               return_value={"said": "Show's over."}) as stop, \
             mock.patch.object(server.spotify, "play") as play:
            out = server._fast_intent(text, speak=False)
        return out, start, stop, play

    def test_his_words(self):
        for text, want in (
                ("put on a really cool light show", "medley"),
                ("light show", "medley"),
                ("jarvis do a light show", "medley"),
                ("give me a lightshow", "medley"),
                ("do a wave with the lights", "wave"),
                ("make the lights wave", "wave"),
                ("make the lights dance", "party"),
                ("put on a party", "party"),
                ("do the rainbow with the lights", "rainbow"),
                ("make the lights flicker", "fire")):
            with self.subTest(text=text):
                out, start, stop, play = self.said(text)
                self.assertEqual(out, "Show's on.")
                got = start.call_args.args[0]
                self.assertEqual(lightshow.pick(got), want)
                play.assert_not_called()

    def test_how_long(self):
        out, start, *_ = self.said("light show for 2 minutes")
        self.assertEqual(start.call_args.kwargs["seconds"], 120)
        out, start, *_ = self.said("do a wave with the lights for 45 seconds")
        self.assertEqual(start.call_args.kwargs["seconds"], 45)

    def test_stop(self):
        for text in ("stop the light show", "stop the show",
                     "jarvis stop the wave", "turn off the light show"):
            with self.subTest(text=text):
                out, start, stop, play = self.said(text)
                self.assertEqual(out, "Show's over.")
                stop.assert_called_once()
                start.assert_not_called()

    def test_a_song_called_fire_is_still_a_song(self):
        """"Play the fire" is music. Only "play a light show" is a show."""
        out, start, stop, play = self.said("play the fire")
        start.assert_not_called()
        play.assert_called_once()
        out, start, stop, play = self.said("play a light show")
        self.assertEqual(out, "Show's on.")
        play.assert_not_called()

    def test_ordinary_light_commands_still_go_where_they_went(self):
        import server
        with mock.patch.object(server.lights, "set_light") as set_, \
             mock.patch.object(server.lightshow, "start") as start:
            server._fast_intent("make the lights blue", speak=False)
            server._fast_intent("turn the lights off", speak=False)
        self.assertEqual(set_.call_count, 2)
        start.assert_not_called()


class EveryDoorCarriesItTests(unittest.TestCase):

    def test_the_room_api(self):
        import server
        with mock.patch.object(server.lightshow, "start",
                               return_value={"ok": True}) as start:
            server.ROUTES["POST"]["/lightshow"]({}, {"show": "wave",
                                                     "seconds": 20})
        start.assert_called_once_with("wave", seconds=20)
        with mock.patch.object(server.lightshow, "stop",
                               return_value={"ok": True}) as stop:
            server.ROUTES["POST"]["/lightshow"]({}, {"action": "stop"})
            server.ROUTES["POST"]["/lightshow/stop"]({}, {})
        self.assertEqual(stop.call_count, 2)
        self.assertIn("shows", server.ROUTES["GET"]["/lightshow"]({}, {}))

    def test_the_live_session_goes_through_the_room_api(self):
        """The show is a thread. It lives in the server so that "stop the
        light show" spoken to the fast lane finds the show the live session
        started, whichever process the live session is in."""
        from homectl import live
        tools = live.Tools()
        with mock.patch.object(tools, "_server_post",
                               return_value={"ok": True}) as post:
            tools.run("light_show", {"show": "wave", "seconds": 20})
            tools.run("light_show", {"action": "stop"})
        self.assertEqual(post.call_args_list[0].args[:2],
                         ("/lightshow", {"action": "start", "show": "wave",
                                         "seconds": 20}))
        self.assertEqual(post.call_args_list[1].args[1]["action"], "stop")

    def test_the_laptop_harness_too(self):
        from homectl import live
        tools = live.HTTPTools("http://x", "t")
        with mock.patch.object(tools, "_req", return_value={}) as req:
            tools.run("light_show", {"show": "fire"})
        self.assertEqual(req.call_args.args[:2], ("POST", "/lightshow"))

    def test_the_model_is_told_the_tool_exists(self):
        from homectl import live
        for group in live.TOOLS:
            for fn in group.get("function_declarations", []):
                if fn["name"] == "light_show":
                    props = fn["parameters"]["properties"]
                    self.assertIn("show", props)
                    self.assertIn("action", props)
                    self.assertIn("wave", fn["description"])
                    return
        self.fail("light_show is not in the live tool list")

    def test_the_brain_goes_through_the_room_api(self):
        """Read as source, the way tools/qa_actions.py does: the `mcp`
        package is Mini-only and the laptop venv cannot import the file."""
        import re
        from pathlib import Path
        src = (Path(__file__).resolve().parent.parent / "mcp_server.py").read_text()
        m = re.search(r"@mcp\.tool\(\)\s*\ndef light_show\((.*?)\n\n\n", src, re.S)
        self.assertIsNotNone(m, "light_show is not an MCP tool")
        body = m.group(0)
        self.assertIn('_homectl_post("/lightshow"', body)
        self.assertIn('"stop" if stop else "start"', body)


class TheLookBeneathTheVoiceLightsTests(unittest.TestCase):
    """Chris asks for the show out loud, so at that moment the voice lights
    are holding the TV lights in azure. A snapshot that reads the bulbs
    would put azure back when the show ends. voicelight publishes what it
    is holding, and the snapshot prefers that."""

    def setUp(self):
        devmode.reset()
        express.release_beneath()
        for p in express._VOICE_FLAGS:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(time.time() + 30))

    def tearDown(self):
        express.release_beneath()
        for p in express._VOICE_FLAGS:
            p.unlink(missing_ok=True)

    def test_the_snapshot_reads_what_voicelight_saved(self):
        lights.set_light("Chris Light Bars", on=True, brightness=20, color="warm")
        held = express._snapshot(["Chris Light Bars"])
        express.hold_beneath(held)
        # voicelight paints azure over it.
        lights.apply(lights.resolve("Chris Light Bars"), on=True,
                     brightness=48, color="63,158,217")
        snap = express._snapshot(["Chris Light Bars"])
        self.assertEqual(snap["Chris Light Bars"]["brightness"], 20)
        self.assertEqual(snap["Chris Light Bars"]["color"],
                         {"r": 255, "g": 170, "b": 90})

    def test_a_stale_file_is_ignored_once_the_conversation_is_over(self):
        express.hold_beneath({"Chris Light Bars": {"on": True, "brightness": 1,
                                                   "reachable": True}})
        for p in express._VOICE_FLAGS:
            p.write_text(str(time.time() - 60))
        lights.set_light("Chris Light Bars", on=True, brightness=77)
        snap = express._snapshot(["Chris Light Bars"])
        self.assertEqual(snap["Chris Light Bars"]["brightness"], 77)

    def test_the_show_flag_tells_the_voice_lights_to_wait(self):
        lightshow._flag(time.time() + 5)
        try:
            self.assertTrue(lightshow.showing())
        finally:
            lightshow._flag(None)
        self.assertFalse(lightshow.showing())


if __name__ == "__main__":
    unittest.main()
