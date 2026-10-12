"""A light show on the living room wall, and the room comes back after.

Chris, 2026-10-09, with six colour bulbs for the two floor lamps beside the
living room TV: "These lights will provide the ability for a very beautiful
effect, I want really vivid and cool light animations."

What these hold. A show is one moving picture across the two lamps and the
strip behind the TV. It reads the room first and puts it back after, to the
bulb. A light Chris sets by hand in the middle is his, and so is a look or
All off. It has an end. It stays in the living room and never switches the
plug. Nothing in it flashes fast. And the part the simulator never runs, the
packets a real bulb and a real strip are sent, is checked against pretend
wires, because the first real bulb arrives after this was written.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import (cloud, config, devmode, fxlights, lan, lights, presets,
                     strip, wallshow)

LIVING = config.LIVING_ROOM
LEFT = ["Left lamp top", "Left lamp middle", "Left lamp bottom"]
RIGHT = ["Right lamp top", "Right lamp middle", "Right lamp bottom"]
STRIP, ARCH, PLUG = "living room TV light", "Living room lamp", "Living room ikea lamp"


def room(where: str = LIVING) -> dict:
    """What a room looks like. An off light is just off: a real bulb keeps
    whatever colour it last wore, and nobody can see it."""
    return {d["name"]: ((True, tuple(d["rgb"]), d["brightness"], len(d.get("segments", [])))
                        if d["on"] else (False,))
            for d in devmode.snapshot()["lights"] if d["room"] == where}


class _Wall(unittest.TestCase):

    def setUp(self) -> None:
        wallshow.stop()
        devmode.reset()
        lights.clear_claims()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for p in (mock.patch.object(wallshow, "SAVED_FILE", Path(folder.name) / "wallshow.json"),
                  mock.patch.object(wallshow, "SPEED_FILE", Path(folder.name) / "wallshow_speed.json"),
                  mock.patch.object(presets, "STORE", Path(folder.name) / "presets.json")):
            p.start()
            self.addCleanup(p.stop)
        # A known look: warm and dim, the right lamp off, so "off" comes back too.
        lights.set_light("all", room=LIVING, on=True, brightness=35, color="warm")
        lights.set_light("Right lamp", room=LIVING, on=False)
        lights.set_light("all", on=True, brightness=20, color="blue")
        lights.clear_claims()
        self.before = room()
        self.bedroom = room(config.DEFAULT_ROOM)

    def tearDown(self) -> None:
        wallshow.stop()
        wallshow.wait()

    def ended(self, timeout: float = 5.0) -> None:
        end = time.time() + timeout
        while wallshow.showing() and time.time() < end:
            time.sleep(0.05)
        self.assertFalse(wallshow.showing(), "the show never ended")


class TheWallPerformsAndComesBackTests(_Wall):

    def test_the_wall_moves(self) -> None:
        out = wallshow.start("ocean")
        self.assertTrue(out["ok"] and out["running"])
        self.assertEqual((out["show"], out["label"]), ("ocean", "Ocean"))
        self.assertEqual(out["slow"], [], "every light here can keep up")
        time.sleep(0.6)
        first = room()
        time.sleep(0.4)
        second = room()
        self.assertTrue(all(first[n][0] for n in LEFT + RIGHT + [STRIP, ARCH]),
                        "every light is on during the show, the lamp that was off too")
        self.assertNotEqual(first, self.before, "the show painted the wall")
        self.assertNotEqual(first, second, "and kept painting it")
        self.assertEqual(first[STRIP][3], 15, "the strip wears a colour on each of its pieces")
        self.assertGreater(wallshow.status()["frames"], 5)

    def test_the_room_comes_back_when_he_stops_it(self) -> None:
        wallshow.start("rose")
        time.sleep(0.4)
        out = wallshow.stop()
        self.assertTrue(out["was_running"] and out["restored"])
        self.assertEqual(room(), self.before)
        self.assertFalse(wallshow.status()["running"])

    def test_a_show_has_an_end(self) -> None:
        with mock.patch.object(wallshow, "MIN_MIN", 0.005):
            out = wallshow.start("dusk", minutes=0.005)
        self.assertLessEqual(out["remaining"], 1)
        self.ended(3.0)
        wallshow.wait()
        self.assertEqual(room(), self.before)

    def test_nobody_says_how_long_and_it_is_two_hours(self) -> None:
        out = wallshow.start("aurora")
        self.assertAlmostEqual(out["remaining"], 2 * 3600, delta=5)
        self.assertAlmostEqual(wallshow.start("aurora", minutes=99999)["remaining"],
                               8 * 3600, delta=5)

    def test_the_bedroom_and_the_plug_are_left_alone(self) -> None:
        wallshow.start("aurora")
        time.sleep(0.5)
        self.assertEqual(room(config.DEFAULT_ROOM), self.bedroom)
        self.assertEqual(room()[PLUG], self.before[PLUG])
        self.assertNotIn(PLUG, wallshow.status()["lights"])

    def test_a_lamp_whose_plug_is_off_gets_its_power(self) -> None:
        lights.set_light(PLUG, room=LIVING, on=False)
        lights._power_seen_on = 0.0
        wallshow.start("sunset")
        time.sleep(0.4)
        self.assertTrue(room()[PLUG][0])
        wallshow.stop()
        self.assertTrue(room()[PLUG][0], "and a show never switches it off")

    def test_a_show_is_asked_for_by_its_name_or_its_label(self) -> None:
        self.assertEqual(wallshow.pick("Sunset"), "sunset")
        self.assertEqual(wallshow.pick(None), wallshow.DEFAULT)
        with self.assertRaises(ValueError):
            wallshow.start("no such show")
        with self.assertRaises(ValueError):
            wallshow.start("aurora", room="bedroom")
        self.assertEqual(room(), self.before)


class WhatHeSetsIsHisTests(_Wall):

    def test_a_lamp_he_sets_in_the_middle_is_his(self) -> None:
        wallshow.start("ember")
        time.sleep(0.4)
        lights.set_light("Left lamp", room=LIVING, strict=True, on=True, brightness=7, color="00ff00")
        time.sleep(0.6)
        mine = (True, (0, 255, 0), 7, 0)
        self.assertEqual([room()[n] for n in LEFT], [mine] * 3, "the show stopped painting it")
        self.assertEqual(wallshow.status()["yielded"], sorted(LEFT))
        a = room()[RIGHT[0]]
        time.sleep(0.5)
        self.assertNotEqual(a, room()[RIGHT[1]] and room()[STRIP], "the rest plays on")
        wallshow.stop()
        after = room()
        self.assertEqual([after[n] for n in LEFT], [mine] * 3, "and it is not put back over his colour")
        self.assertEqual({n: after[n] for n in RIGHT + [STRIP, ARCH]},
                         {n: self.before[n] for n in RIGHT + [STRIP, ARCH]})

    def test_all_off_ends_the_show_in_the_dark(self) -> None:
        wallshow.start("rose")
        time.sleep(0.4)
        lights.set_light("all", room=LIVING, strict=True, on=False)
        self.ended()
        wallshow.wait()
        now = room()
        self.assertTrue(all(now[n] == (False,) for n in LEFT + RIGHT + [STRIP, ARCH]), now)

    def test_a_look_ends_the_show_and_the_look_stands(self) -> None:
        wallshow.start("aurora")
        time.sleep(0.4)
        out = presets.apply("game", room=LIVING)
        self.assertTrue(out["ok"])
        self.assertFalse(wallshow.showing())
        now = room()
        self.assertEqual([now[n][:3] for n in LEFT],
                         [(True, (0x7a, 0x35, 0xff), 50), (True, (0x5a, 0x8c, 0xff), 50),
                          (True, tuple(devmode.kelvin_to_rgb(2700)), 50)])      # a white foot
        self.assertEqual(now[STRIP], (True, (0x7a, 0x35, 0xff), 60, 0))

    def test_another_show_fades_in_and_the_first_look_still_comes_back(self) -> None:
        wallshow.start("candle")
        time.sleep(0.4)
        out = wallshow.start("ocean")
        self.assertEqual((out["show"], out["switched_from"]), ("ocean", "candle"))
        time.sleep(0.3)
        wallshow.stop()
        self.assertEqual(room(), self.before)

    def test_a_lamp_he_took_back_joins_the_next_show(self) -> None:
        wallshow.start("candle")
        time.sleep(0.3)
        lights.set_light("Left lamp", room=LIVING, on=True, brightness=7, color="00ff00")
        time.sleep(0.5)
        wallshow.start("dusk")
        time.sleep(0.6)
        self.assertEqual(wallshow.status()["yielded"], [])
        self.assertNotEqual(room()[LEFT[0]], (True, (0, 255, 0), 7, 0), "it plays again")
        wallshow.stop()
        self.assertEqual(room()[LEFT[0]], (True, (0, 255, 0), 7, 0),
                         "and goes back to what he chose, which was the room before this show")

    def test_an_effects_own_pattern_waits_for_the_show(self) -> None:
        wallshow.start("sunset")
        time.sleep(0.3)
        out = fxlights.prepare("living", "confetti")()
        self.assertFalse(out["ok"])
        self.assertIn("light show", out["why"])


class AShowTheServerDiedInTests(_Wall):

    def test_the_look_from_before_is_kept_while_it_plays(self) -> None:
        wallshow.start("glacier")
        time.sleep(0.4)
        kept = json.loads(wallshow.SAVED_FILE.read_text())[LIVING]["saved"]
        self.assertEqual(sorted(kept), sorted(LEFT + RIGHT + [STRIP, ARCH]))
        wallshow.stop()
        self.assertFalse(wallshow.SAVED_FILE.exists(), "and forgotten when the room is back")

    def test_a_show_left_on_the_wall_is_put_back_at_the_next_start(self) -> None:
        names = LEFT + RIGHT + [STRIP, ARCH]
        saved = wallshow._snapshot(names)
        wallshow._remember(LIVING, saved)
        # The server stopped in the middle of a show: the wall wears its last frame.
        for name in names:
            lights.set_light(name, room=LIVING, on=True, brightness=100, color="ff00ff", claim_look=False)
        self.assertNotEqual(room(), self.before)
        self.assertEqual(wallshow.recover()["recovered"], [LIVING])
        self.assertEqual(room(), self.before)
        self.assertFalse(wallshow.SAVED_FILE.exists())
        self.assertEqual(wallshow.recover()["recovered"], [])


class ThePicturesTests(unittest.TestCase):
    """The shows themselves, with no light involved (wallshow.picture)."""

    TIMES = [i * 0.37 for i in range(180)]

    def test_every_show_paints_every_light_in_range(self) -> None:
        for name in wallshow.SHOWS:
            pic = wallshow.picture(name, 12.0)
            self.assertEqual(sorted(pic), sorted(LEFT + RIGHT + [STRIP, ARCH]), name)
            self.assertEqual(len(pic[STRIP]), 15, name)
            for colour in [pic[n] for n in LEFT + RIGHT] + pic[STRIP]:
                self.assertTrue(all(0 <= ch <= 255 for ch in colour), (name, colour))

    def test_the_same_moment_is_the_same_picture(self) -> None:
        self.assertEqual(wallshow.picture("aurora", 71.3), wallshow.picture("aurora", 71.3))

    def test_every_show_is_well_lit(self) -> None:
        for name in wallshow.SHOWS:
            levels = [max(wallshow.picture(name, t)[n]) for t in self.TIMES for n in LEFT + RIGHT]
            self.assertGreaterEqual(min(levels), 254, name)

    # Chris, 2026-10-11, of the first shows: "the colors dont move fluidly, i
    # want the shows to have more of an artistic elegant flow like a gradient
    # where the bulbs on each lamp shift colors up and down. i dont want the
    # lights to flash different colors, its too corny and tacky like the
    # basic RGB setup". And: "sync it with the tv lights as well".

    @staticmethod
    def hue(colour) -> float:
        import colorsys
        return colorsys.rgb_to_hsv(*(ch / 255 for ch in colour))[0]

    @staticmethod
    def apart(a, b) -> int:
        return max(abs(x - y) for x, y in zip(a, b))

    def turn(self, a, b) -> float:
        d = abs(self.hue(a) - self.hue(b))
        return min(d, 1 - d)

    def test_a_lamp_is_a_gradient_and_never_three_unrelated_colours(self) -> None:
        """Each bulb is a neighbour of the one above it."""
        for name in wallshow.SHOWS:
            for t in self.TIMES:
                pic = wallshow.picture(name, t)
                top, middle, bottom = (pic[n] for n in LEFT)
                self.assertLess(self.turn(top, middle), 0.2, (name, t))
                self.assertLess(self.turn(middle, bottom), 0.2, (name, t))

    def test_the_colours_flow_down_each_lamp(self) -> None:
        """Chris, 2026-10-12: "adjust it more so that the transition goes up
        to down for each lamp". What the top bulb wears now, the middle bulb
        wears a few seconds later and the bottom bulb after that. It never
        goes the other way."""
        for name, spec in wallshow.SHOWS.items():
            fn = spec["fn"]
            # How long a colour takes from one bulb to the next.
            gap = wallshow.PASS_S / 2 / spec["pace"]
            self.assertGreater(gap, 2.0, name)
            self.assertLess(gap, 8.0, name + ": slow enough to follow, quick enough to see")
            for t in self.TIMES:
                top = fn(-0.5, 0.3, t)
                for y, later in ((0.8, gap), (1.3, 2 * gap)):
                    self.assertLess(max(abs(a - b) for a, b in zip(top, fn(-0.5, y, t + later))), 0.03, (name, t, y))
            moved = [self.apart(wallshow.picture(name, t)[LEFT[0]], wallshow.picture(name, t + 2 * gap)[LEFT[0]]) for t in self.TIMES]
            self.assertGreater(max(moved), 25, name + ": the top bulb does not keep its colour")

    def test_nothing_jumps(self) -> None:
        """Fluid: in a tenth of a second no light changes by more than a hair,
        and in two seconds by no more than a small step."""
        points = [(-0.5, 0.3), (-0.5, 0.8), (1.46, 1.3), (0.5, -0.03), (0.0, 0.5)]
        for name, spec in wallshow.SHOWS.items():
            for x, y in points:
                for i in range(1200):
                    t = i * 0.1
                    now = spec["fn"](x, y, t)
                    self.assertLess(max(abs(a - b) for a, b in zip(now, spec["fn"](x, y, t + 0.1))), 0.02, (name, x, y, t))
                    self.assertLess(max(abs(a - b) for a, b in zip(now, spec["fn"](x, y, t + 2.0))), 0.3, (name, x, y, t))

    def test_no_show_is_the_whole_rainbow(self) -> None:
        """A show keeps to colours that sit beside each other. Red, green and
        blue in turn is the RGB strip he called tacky."""
        for name in wallshow.SHOWS:
            hues = [self.hue(wallshow.picture(name, t)[n]) for t in self.TIMES for n in LEFT]
            # The widest empty stretch of the colour wheel that the show never enters.
            ring = sorted(hues)
            gap = max([b - a for a, b in zip(ring, ring[1:])] + [ring[0] + 1 - ring[-1]])
            self.assertGreater(gap, 0.4, name)
        self.assertFalse({"rainbow", "party", "neon", "storm"} & set(wallshow.SHOWS))

    def test_both_lamps_wear_the_same_thing(self) -> None:
        for name in wallshow.SHOWS:
            for t in self.TIMES[::5]:
                pic = wallshow.picture(name, t)
                for left, right in zip(LEFT, RIGHT):
                    self.assertLess(self.apart(pic[left], pic[right]), 12, (name, t, left))

    def test_the_tv_strip_moves_with_the_lamps(self) -> None:
        """One picture on the wall: at the same height, the strip behind the
        TV wears what the lamps wear, at the same moment."""
        for name, spec in wallshow.SHOWS.items():
            for t in self.TIMES[::5]:
                for y in (0.3, 0.6, 0.97):
                    lamp = spec["fn"](-0.5, y, t)
                    for x in (0.0, 0.5, 1.0):
                        strip_ = spec["fn"](x, y, t)
                        self.assertLess(max(abs(a - b) for a, b in zip(lamp, strip_)), 0.15, (name, t, x, y))

    def test_no_show_plays_a_scene_of_govees(self) -> None:
        """Govee's own scenes move their own way and flash."""
        for name, spec in wallshow.SHOWS.items():
            self.assertIsNone(spec["scene"], name)

    def test_a_show_that_was_replaced_still_answers_to_its_old_name(self) -> None:
        self.assertEqual([wallshow.pick(n) for n in ("lava", "Fire", "neon", "rainbow", "storm", "party")],
                         ["ember", "candle", "dusk", "aurora", "glacier", "rose"])

    def test_nothing_flashes_fast(self) -> None:
        """No jump in brightness at all, on any light."""
        step, points = 0.05, [(-0.5, 0.3), (-0.5, 1.3), (1.46, 0.8), (0.5, -0.03)]
        for name, spec in wallshow.SHOWS.items():
            for x, y in points:
                level = [max(spec["fn"](x, y, i * step)) for i in range(int(90 / step))]
                self.assertFalse([i for i in range(3, len(level)) if abs(level[i] - level[i - 3]) > 0.05], (name, x, y))


class _Wires(unittest.TestCase):
    """Pretend wires to a real strip, a real bulb and a cloud light. The
    simulator skips all of it."""

    def setUp(self) -> None:
        wallshow.stop()
        lights.clear_claims()
        self.strip = {"name": STRIP, "ip": "192.0.2.5", "transport": "lan", "id": "S", "model": "H6168",
                      "room": LIVING, "driver": "govee"}
        self.bulb = {"name": LEFT[0], "ip": "192.0.2.6", "transport": "lan", "id": "B", "model": "H600B",
                     "room": LIVING, "driver": "govee"}
        self.far = {"name": ARCH, "ip": None, "transport": "cloud", "id": "C", "model": "H6008",
                    "room": LIVING, "driver": "govee"}
        members = [{"light": self.strip, "name": STRIP, "fast": True, "points": [(i / 14, -0.03) for i in range(15)]},
                   {"light": self.bulb, "name": LEFT[0], "fast": True, "point": (-0.5, 0.3)},
                   {"light": self.far, "name": ARCH, "fast": False, "point": (0.5, 0.5)}]
        look = {"reachable": True, "on": True, "brightness": 40, "color": {"r": 255, "g": 170, "b": 90}}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.wire = {}
        for key, target, attr, kw in (
                ("cast", wallshow, "cast", {"side_effect": lambda room: [dict(m) for m in members]}),
                ("snapshot", wallshow, "_snapshot", {"side_effect": lambda names: {n: dict(look) for n in names}}),
                ("restore", wallshow, "_restore", {}),
                ("apply", lights, "apply", {"return_value": {"ok": True}}),
                ("begin", strip, "begin", {}), ("frame", strip, "frame", {}), ("end", strip, "end", {}),
                ("turn", lan, "turn", {}), ("color", lan, "color", {}), ("brightness", lan, "brightness", {}),
                ("control", cloud, "control", {"return_value": {"code": 200}}),
                # This light's model has no scene of the show's name, until a test says it has.
                ("scene", cloud, "scene", {"return_value": {"code": 404}}),
                ("usage", cloud, "usage_today", {"return_value": {"remaining": 5000}})):
            p = mock.patch.object(target, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)
        for target, attr, value in ((wallshow, "SAVED_FILE", Path(folder.name) / "wallshow.json"),
                                    (wallshow, "SPEED_FILE", Path(folder.name) / "wallshow_speed.json"),
                                    (wallshow, "FADE_IN_S", 0.0), (strip, "BRIGHTNESS", 100)):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        # No show names a Govee scene now (Chris, 2026-10-11: the scenes
        # flash). The way a scene is started and ended is still here for a
        # show that may name one, so these tests give four shows a scene.
        for show, scene in (("aurora", "Aurora"), ("ocean", "River"), ("candle", "Fire"), ("glacier", "Thunderstorm")):
            p = mock.patch.dict(wallshow.SHOWS[show], {"scene": scene})
            p.start()
            self.addCleanup(p.stop)

    def play(self, show: str, seconds: float) -> wallshow._Run:
        run = wallshow._Run(LIVING, show, 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(seconds)
        wallshow.stop()
        return run

class OnTheRealNetworkTests(_Wires):
    """What a real strip, a real bulb and a cloud light are sent."""

    def test_the_strip_streams_a_colour_for_each_piece(self) -> None:
        self.play("aurora", 0.6)
        self.wire["begin"].assert_called_once_with("192.0.2.5")
        frames = self.wire["frame"].call_args_list
        self.assertGreater(len(frames), 6)
        self.assertTrue(all(c.args[0] == "192.0.2.5" and len(c.args[1]) == 15 for c in frames))
        self.assertNotEqual(frames[0].args[1], frames[-1].args[1])
        self.wire["end"].assert_called_with("192.0.2.5")

    def test_a_bulb_gets_a_colour_at_full_strength_and_a_level(self) -> None:
        self.play("ember", 0.6)
        self.wire["turn"].assert_called_once_with("192.0.2.6", True)
        colours = [c.args for c in self.wire["color"].call_args_list]
        self.assertTrue(colours and all(a[0] == "192.0.2.6" for a in colours))
        self.assertTrue(all(max(a[1:4]) == 255 for a in colours), "the brightness is the level's job")
        levels = [c.args[1] for c in self.wire["brightness"].call_args_list]
        self.assertTrue(levels and all(1 <= v <= 100 for v in levels))

    def test_a_colour_that_has_not_changed_is_not_sent_again(self) -> None:
        still = {"fn": lambda x, y, t: (1.0, 0.0, 0.0), "label": "Still", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"still": still}):
            self.play("still", 0.7)
        self.assertEqual(self.wire["color"].call_count, 1)
        self.assertEqual(self.wire["brightness"].call_count, 1)

    def test_a_cloud_light_with_no_scene_gets_a_colour_now_and_then_and_never_a_stream(self) -> None:
        with mock.patch.object(wallshow, "CLOUD_EACH_S", 0.3), mock.patch.object(wallshow, "CLOUD_GAP_S", 0.3):
            self.play("aurora", 1.0)
        time.sleep(0.1)
        calls = self.wire["control"].call_args_list
        self.assertTrue(2 <= len(calls) <= 5, len(calls))
        self.assertTrue(all(c.args[:3] == ("C", "H6008", "color") for c in calls))
        self.assertFalse([c for c in self.wire["color"].call_args_list if c.args[0] is None])

    def test_the_cloud_is_left_alone_when_the_day_is_nearly_spent(self) -> None:
        self.wire["usage"].return_value = {"remaining": wallshow.CLOUD_FLOOR - 1}
        run = self.play("aurora", 0.4)
        self.wire["control"].assert_not_called()
        self.assertIn("daily limit", run.cloud_note)

    def test_every_light_is_put_back_and_one_he_set_is_not(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        lights.claim([LEFT[0]], look={"on": True, "brightness": 12})
        time.sleep(0.5)
        wallshow.stop()
        self.wire["apply"].assert_any_call(self.bulb, on=True, brightness=12)
        self.assertEqual(sorted(self.wire["restore"].call_args.args[0]), sorted([STRIP, ARCH]))

    def test_the_status_names_the_light_that_cannot_keep_up(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.fake = False
        run.thread.start()
        try:
            time.sleep(0.2)
            self.assertEqual(wallshow.status()["slow"], [ARCH])
            self.assertEqual(wallshow.status()["own"], [])
        finally:
            wallshow.stop()

    # -- a cloud bulb plays its own moving scene (the six lamp bulbs, 2026-10-10)
    def colours_sent(self) -> list:
        return [c for c in self.wire["control"].call_args_list if c.args[2] == "color"]

    def test_a_cloud_light_plays_its_own_scene_of_the_show(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        with mock.patch.object(wallshow, "CLOUD_EACH_S", 0.2), mock.patch.object(wallshow, "CLOUD_GAP_S", 0.2):
            self.play("glacier", 0.9)
        self.wire["scene"].assert_called_once_with("C", "H6008", "Thunderstorm")
        self.wire["apply"].assert_any_call(self.far, on=True, brightness=100)
        self.assertEqual(self.colours_sent(), [], "a colour would stop the scene")

    def test_another_show_starts_the_other_scene(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        run = wallshow._Run(LIVING, "aurora", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        wallshow.start("candle", LIVING)
        time.sleep(0.4)
        try:
            self.assertEqual([c.args[2] for c in self.wire["scene"].call_args_list], ["Aurora", "Fire"])
            got = wallshow.status()
            self.assertEqual((got["own"], got["scene"], got["slow"]), ([ARCH], "Fire", []))
        finally:
            wallshow.stop()

    def test_a_bulb_that_is_off_the_wifi_is_sent_nothing_more(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        self.wire["apply"].return_value = {"ok": False, "offline": True}
        run = wallshow._Run(LIVING, "aurora", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        with mock.patch.object(wallshow, "CLOUD_EACH_S", 0.2), mock.patch.object(wallshow, "CLOUD_GAP_S", 0.2):
            run.thread.start()
            time.sleep(0.7)
            away = wallshow.status()["away"]
            wallshow.stop()
        self.assertEqual(away, [ARCH])
        self.wire["scene"].assert_not_called()
        self.wire["control"].assert_not_called()

    def test_his_brightness_alone_must_not_leave_the_bulb_moving(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        lights.claim([ARCH], look={"on": True, "brightness": 30})
        time.sleep(0.5)
        wallshow.stop()
        self.wire["apply"].assert_any_call(self.far, on=True, brightness=30, color="255,170,90")

    def test_a_look_that_follows_the_show_does_not_inherit_the_scene(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        with mock.patch.object(wallshow, "_still") as still:
            wallshow.stop(leave=[ARCH])
        self.assertEqual([c.args[0] for c in still.call_args_list], [ARCH])


class ABulbPairedOverMatterTests(_Wires):
    """The lamp bulbs have no LAN Control. Paired over Matter they take the
    picture as a chain of fades: one colour, a fade as long as the wait for
    the next one, no level. The bulb glides between the colours by itself.

    What the real lamps did with the other ways, while the bulbs answered
    "ok" to every command:
    - A colour and a level sent at the same moment: the bulb draws one and
      drops the other (15 times of 15, against Govee's own read of the bulb).
    - Plain colours, three a second: Chris, 2026-10-12, with the speed up,
      "They go like dun dun dun. There's no like flow between the colors".
    - Fades sent faster than they are long: the bulb falls seconds behind
      (2026-10-11, "they sit on one color"; 2026-10-12, by Govee's read).
    So a show sets the level once, waits, and sends one colour for each
    fade, the next only when the fade has ended."""

    def setUp(self) -> None:
        super().setUp()
        self.node = {"node": 4, "endpoint": 1, "available": True}
        self.lamp = {"name": LEFT[1], "ip": None, "transport": "cloud", "id": "M", "model": "H600B",
                     "room": LIVING, "driver": "govee", "matter": self.node}
        member = {"light": self.lamp, "name": LEFT[1], "fast": False, "matter": self.node, "point": (-0.5, 0.8)}
        self.wire["cast"].side_effect = lambda room: [dict(member)]
        self.sent: list = []            # ("level" | "colour", value, fade, when)
        self.answers = True
        self.busy = 0
        self.most_at_once = 0

        def take(kind, value, fade_s):
            self.busy += 1
            self.most_at_once = max(self.most_at_once, self.busy)
            self.sent.append((kind, value, fade_s, time.time()))
            time.sleep(0.05)                    # the bulb takes its time to answer
            self.busy -= 1
            return self.answers

        for key, attr, kw in (
                ("m_turn", "turn", {"return_value": True}),
                ("m_both", "both", {"return_value": True}),
                ("m_level", "brightness", {"side_effect": lambda node, pct, fade_s=0.0, wait=True: take("level", pct, fade_s)}),
                ("m_rgb", "color", {"return_value": True}),
                ("m_colour", "color_hs", {"side_effect": lambda node, hue, sat, fade_s=0.0, wait=True: take("colour", (hue, sat), fade_s)})):
            p = mock.patch.object(wallshow.matter, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)
        for attr, value in (("MATTER_SETTLE_S", 0.0), ("MATTER_FADE_S", 0.1), ("MATTER_LAG_S", 0.02)):
            p = mock.patch.object(wallshow, attr, value)
            p.start()
            self.addCleanup(p.stop)

    # The real ones: setUp cuts them short.
    SETTLE_S, FADE_S, LAG_S = wallshow.MATTER_SETTLE_S, wallshow.MATTER_FADE_S, wallshow.MATTER_LAG_S

    def colours(self) -> list:
        return [s for s in self.sent if s[0] == "colour"]

    QUICK = {"fn": lambda x, y, t: __import__("colorsys").hsv_to_rgb((t / 3) % 1.0, 1.0, 1.0), "label": "Quick",
             "colours": ("ff0000",) * 3, "scene": None}

    def test_it_takes_the_picture_and_never_the_cloud(self) -> None:
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 0.9)
        self.assertGreater(len(self.colours()), 4)
        self.assertGreater(len({c[1] for c in self.colours()}), 2, "the colour moves")
        self.assertTrue(all(0 <= c[1][0] < 254 and 0 <= c[1][1] <= 254 for c in self.colours()), "a hue and a saturation, no level")
        self.wire["scene"].assert_not_called()
        self.wire["control"].assert_not_called()
        self.wire["apply"].assert_not_called()

    def test_the_level_is_set_once_and_before_any_colour(self) -> None:
        """A level sent with a colour makes the bulb drop one of the two. So
        the level goes first, alone, and the show waits before the colours."""
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}), mock.patch.object(wallshow, "MATTER_SETTLE_S", 0.3):
            self.play("quick", 1.0)
        kinds = [s[0] for s in self.sent]
        self.assertEqual(kinds[0], "level")
        self.assertEqual(kinds.count("level"), 1, "no level after the first: the show holds one brightness")
        self.assertEqual(self.sent[0][1], wallshow.MATTER_LEVEL)
        self.assertGreaterEqual(self.sent[1][3] - self.sent[0][3], 0.3, "the bulb has drawn the level before a colour comes")
        self.assertGreaterEqual(self.SETTLE_S, wallshow.matter.GAP_S, "the real wait is longer than a bulb needs")
        self.wire["m_both"].assert_not_called()     # never the two together
        self.wire["m_turn"].assert_not_called()     # the level switches the bulb on

    def test_the_bulb_glides_from_each_colour_to_the_next(self) -> None:
        """Chris, 2026-10-12: "There needs to be more granular changes
        between the colors." The first colour is plain, so the bulb is
        there at once. Every colour after it is a fade, and the bulb draws
        every shade between the two by itself."""
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 0.9)
        fades = [c[2] for c in self.colours()]
        self.assertEqual(fades[0], 0.0)
        self.assertGreater(len(fades), 4)
        self.assertEqual(set(fades[1:]), {wallshow.MATTER_FADE_S})
        self.assertEqual(self.sent[0][2], 0.0, "the level is plain")

    def test_no_fade_is_cut_short(self) -> None:
        """A colour sent into a fade cuts it, and a bulb whose fades are cut
        falls seconds behind (0.5 s fades twice a second, 2026-10-12: up to
        2.8 s behind). The next colour goes when the fade has had its time."""
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}), mock.patch.object(wallshow, "MATTER_FADE_S", 0.2):
            self.play("quick", 1.6)
        sent = self.colours()
        gaps = [b[3] - a[3] for a, b in zip(sent[1:], sent[2:])]
        self.assertGreater(len(gaps), 3)
        self.assertGreaterEqual(min(gaps), 0.2 - 0.01, gaps)
        self.assertEqual(self.most_at_once, 1, "and never two commands at once")

    def test_a_fade_is_a_second_long_and_goes_once_a_second(self) -> None:
        """The pair that was seen to glide on the six real bulbs. Shorter
        and faster fell behind."""
        self.assertEqual(self.FADE_S, 1.0)
        self.assertGreaterEqual(self.LAG_S, wallshow.matter.GAP_S, "the first fade waits for the plain colour to be drawn")

    def test_a_colour_is_where_the_picture_will_be_when_its_fade_ends(self) -> None:
        """So the bulb is with the strip the whole way, not a fade behind."""
        ramp = {"fn": lambda x, y, t: (1.0, min(1.0, max(0.0, t) / 10), 0.0), "label": "Ramp", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"ramp": ramp}), mock.patch.object(wallshow, "MATTER_FADE_S", 0.4), \
                mock.patch.object(wallshow, "MATTER_LAG_S", 0.1):
            run = self.play("ramp", 1.3)
        colours = self.colours()
        self.assertGreater(len(colours), 2)
        for kind, (hue, sat), fade, when in colours[1:]:
            ahead = hue / 254 * 6 * 10 - (when - run.began)       # the ramp's own time for this hue, less the time it was sent
            self.assertAlmostEqual(ahead, 0.5, delta=0.25, msg="a fade and the bulb's own delay ahead")

    def test_nothing_is_sent_while_nothing_changes(self) -> None:
        still = {"fn": lambda x, y, t: (1.0, 0.0, 0.0), "label": "Still", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"still": still}):
            self.play("still", 0.7)
        self.assertEqual([s[:3] for s in self.sent], [("level", wallshow.MATTER_LEVEL, 0.0), ("colour", (0, 254), 0.0)])

    def test_a_colour_the_bulb_cannot_tell_apart_is_not_sent_again(self) -> None:
        """A bulb knows 254 hues. A colour that lands on the same one is no
        change to it, and a command for it is one more chance to stumble."""
        creep = {"fn": lambda x, y, t: (1.0, 0.5 + 0.0005 * t, 0.0), "label": "Creep", "colours": ("ff8000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"creep": creep}):
            self.play("creep", 0.8)
        self.assertEqual(len(self.colours()), 1)

    def test_a_bulb_that_fell_behind_glides_to_where_the_picture_is(self) -> None:
        """A bulb's answer can take most of a second (seen 2 s). The
        picture has moved on by then. The bulb is sent the colour the
        picture has now, as a fade, never as a plain jump."""
        leap = {"fn": lambda x, y, t: (1.0, 0.0, 0.0) if t < 0.3 else (0.0, 0.0, 1.0), "label": "Leap", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"leap": leap}), mock.patch.object(wallshow, "MATTER_LAG_S", 0.0), \
                mock.patch.object(wallshow, "FADE_IN_S", 0.0):
            self.play("leap", 1.0)
        colours = self.colours()
        self.assertEqual([c[1][0] for c in colours], [0, 169], "red, then blue, and no more")
        self.assertEqual(colours[1][2], wallshow.MATTER_FADE_S)

    def test_the_last_fade_ends_before_the_room_is_put_back(self) -> None:
        """A level or a white sent into a fade is lost, or it cuts the fade
        (2026-10-12: two bulbs kept a show colour after the room was put
        back). So a stop waits the last fade out before it restores."""
        back: list = []
        self.wire["restore"].side_effect = lambda saved: back.append(time.time())
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}), mock.patch.object(wallshow, "MATTER_FADE_S", 0.5), \
                mock.patch.object(wallshow, "MATTER_LAG_S", 0.2):
            self.play("quick", 1.1)
        last = self.colours()[-1]
        self.assertEqual(len(back), 1)
        self.assertGreaterEqual(back[0] - last[3], 0.5 + 0.2 - 0.02, "the fade and the bulb's own delay")
        self.assertLess(back[0] - last[3], 2.0)

    def test_the_top_of_the_colour_wheel_is_its_start(self) -> None:
        self.assertEqual(wallshow._hues(255, 0, 1)[0], 0)

    def test_a_show_holds_one_brightness(self) -> None:
        """A pulse in brightness is the flicker he named, and a level is a
        second kind of command. Every show is at full strength, always."""
        for name, spec in wallshow.SHOWS.items():
            for i in range(600):
                for x, y in ((-0.5, 0.3), (1.46, 1.3), (0.5, 0.5)):
                    self.assertAlmostEqual(max(spec["fn"](x, y, i * 0.7)), 1.0, places=6, msg=name)

    def test_a_show_is_not_too_slow_to_see(self) -> None:
        """Chris: a swing of two and a half minutes was "too slow"
        (2026-10-11), and a swing of a minute, 21 s from a lamp's top bulb
        to its bottom one, was "Too slow still" (2026-10-12)."""
        self.assertLessEqual(wallshow.PASS_S, 12)
        self.assertGreaterEqual(wallshow.PASS_S, 5)

    def test_the_fastest_show_still_has_colours_enough(self) -> None:
        """A bulb gets one colour a second. At the top speed a show still
        gives a bulb four or more of them on the way out along its row of
        colours, so the glide follows the row and does not cut across it."""
        for name, spec in wallshow.SHOWS.items():
            out = wallshow.PASS_S / wallshow.SPAN / spec["pace"] / wallshow.SPEED_MAX     # seconds along the row, one way
            self.assertGreaterEqual(out / wallshow.MATTER_FADE_S, 4, name)

    def test_the_status_does_not_call_it_slow(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        try:
            time.sleep(0.3)
            got = wallshow.status()
            self.assertEqual((got["slow"], got["own"], got["away"]), ([], [], []))
        finally:
            wallshow.stop()

    def test_a_bulb_that_stops_answering_plays_govees_scene_through_the_cloud(self) -> None:
        self.answers = False
        self.wire["scene"].return_value = {"code": 200}
        with mock.patch.object(wallshow, "MATTER_MISSES", 2), \
                mock.patch.object(wallshow._Run, "_follow", autospec=True,
                                  side_effect=lambda run, m: _no_wait_follow(run, m)):
            run = wallshow._Run(LIVING, "aurora", 60.0)
            run.fake = False
            with wallshow._lock:
                wallshow._runs[LIVING] = run
            run.thread.start()
            time.sleep(0.8)
            own = wallshow.status()["own"]
            wallshow.stop()
        self.assertEqual(own, [LEFT[1]])
        self.wire["scene"].assert_called_once_with("M", "H600B", "Aurora")

    def test_his_own_colour_waits_for_the_shows_last_command(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        lights.claim([LEFT[1]], look={"on": True, "color": "ff0000"})
        time.sleep(0.6)
        count = len(self.sent)
        time.sleep(0.3)
        wallshow.stop()
        self.assertEqual(len(self.sent), count, "the show sends this bulb nothing more")
        self.wire["apply"].assert_any_call(mock.ANY, on=True, color="ff0000")


_REAL_FOLLOW = wallshow._Run._follow


def _no_wait_follow(run, member):
    """The real follower, with its half second between tries cut short."""
    with mock.patch.object(run.halt, "wait", side_effect=lambda s=0: time.sleep(0.01)):
        _REAL_FOLLOW(run, member)


class AfterASceneTests(unittest.TestCase):
    """A bulb that is only switched off keeps its scene and would start
    moving again at the next plain "on". So it gets one steady colour first."""

    def setUp(self) -> None:
        lights.clear_claims()
        self.far = {"name": ARCH, "ip": None, "transport": "cloud", "id": "C", "model": "H6008",
                    "room": LIVING, "driver": "govee"}
        self.wire = {}
        for key, target, attr, kw in (
                ("resolve", lights, "resolve", {"return_value": self.far}),
                ("faking", devmode, "faking", {"return_value": False}),
                ("control", cloud, "control", {"return_value": {"code": 200}}),
                ("restore", wallshow.express, "_restore", {})):
            p = mock.patch.object(target, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)

    def test_a_bulb_that_was_off_gets_a_steady_white_and_then_goes_off(self) -> None:
        look = {"reachable": True, "on": False, "_scene": True, "_claimed_at": 0.0}
        wallshow._back(ARCH, look)
        self.wire["control"].assert_called_once_with("C", "H6008", "colorTem", 2700)
        self.wire["restore"].assert_called_once_with({ARCH: look})

    def test_it_gets_the_colour_it_wore_before(self) -> None:
        look = {"reachable": True, "on": False, "_scene": True, "_claimed_at": 0.0,
                "color": {"r": 10, "g": 20, "b": 30}}
        wallshow._back(ARCH, look)
        self.wire["control"].assert_called_once_with("C", "H6008", "color", {"r": 10, "g": 20, "b": 30})

    def test_a_bulb_that_was_on_is_put_back_and_needs_no_more(self) -> None:
        look = {"reachable": True, "on": True, "brightness": 40, "_scene": True, "_claimed_at": 0.0,
                "colorTemInKelvin": 2700}
        wallshow._back(ARCH, look)
        self.wire["control"].assert_not_called()
        self.wire["restore"].assert_called_once()

    def test_a_bulb_he_set_since_is_his(self) -> None:
        look = {"reachable": True, "on": False, "_scene": True, "_claimed_at": 0.0}
        lights.claim([ARCH], look={"on": True})
        wallshow._back(ARCH, look)
        self.wire["control"].assert_not_called()


class HowFastItMovesTests(_Wall):
    """Chris, 2026-10-12, of a show that went up a lamp and back in a
    minute: "Too slow still. Put a slider so I can adjust the speed in the
    app for the light lamps." """

    def test_the_plain_speed_is_one(self) -> None:
        self.assertEqual(wallshow.speed(LIVING), 1.0)
        got = wallshow.status(LIVING)
        self.assertEqual((got["speed"], got["speed_min"], got["speed_max"]), (1.0, wallshow.SPEED_MIN, wallshow.SPEED_MAX))

    def test_the_speed_he_sets_is_kept(self) -> None:
        """For the room and for every show, until he moves it again. It is
        on disk, so a deploy does not forget it."""
        self.assertEqual(wallshow.set_speed(2.5, LIVING)["speed"], 2.5)
        self.assertEqual(wallshow.speed(), 2.5)
        self.assertEqual(json.loads(wallshow.SPEED_FILE.read_text()), {LIVING: 2.5})
        wallshow.start("ocean")
        self.assertEqual(wallshow._runs[LIVING].clock[2], 2.5)
        wallshow.start("rose")
        self.assertEqual(wallshow.status()["speed"], 2.5)

    def test_a_speed_out_of_range_is_brought_in(self) -> None:
        self.assertEqual(wallshow.set_speed(99)["speed"], wallshow.SPEED_MAX)
        self.assertEqual(wallshow.set_speed(0)["speed"], wallshow.SPEED_MIN)
        self.assertEqual(wallshow.set_speed("fast")["speed"], 1.0)
        self.assertEqual(wallshow.set_speed(float("nan"))["speed"], 1.0)
        with self.assertRaises(ValueError):
            wallshow.set_speed(2, "bedroom")

    def test_a_file_that_is_not_a_speed_is_the_plain_speed(self) -> None:
        wallshow.SPEED_FILE.write_text("not json")
        self.assertEqual(wallshow.speed(), 1.0)
        wallshow.SPEED_FILE.write_text(json.dumps({LIVING: "quick"}))
        self.assertEqual(wallshow.speed(), 1.0)

    def test_a_show_that_is_playing_takes_the_new_speed_and_nothing_jumps(self) -> None:
        """The picture goes on from where it is, at the new pace."""
        wallshow.start("sunset")
        run = wallshow._runs[LIVING]
        spot = (-0.5, 0.3)
        with mock.patch.object(wallshow, "FADE_IN_S", 0.0):
            t = time.time() - run.began
            before = run._colour(*spot, t, time.time())
            wallshow.set_speed(4)
            after = run._colour(*spot, time.time() - run.began, time.time())
            self.assertLess(max(abs(a - b) for a, b in zip(before, after)), 0.02, "the moment of the change")
            # From here the picture runs four times as fast.
            since, where, pace = run.clock
            self.assertEqual(pace, 4.0)
            self.assertEqual(run._colour(*spot, since + 5.0, time.time()), wallshow.SHOWS["sunset"]["fn"](*spot, where + 20.0))
            wallshow.set_speed(0.25)
            since, where, pace = run.clock
            self.assertEqual(run._colour(*spot, since + 8.0, time.time()), wallshow.SHOWS["sunset"]["fn"](*spot, where + 2.0))
        self.assertTrue(wallshow.status()["running"])

    def test_the_wall_moves_faster_at_a_faster_speed(self) -> None:
        """Seen on the lights themselves: how far the strip's colours get in
        the same time."""
        fade = mock.patch.object(wallshow, "FADE_IN_S", 0.0)     # the fade in is a change too
        fade.start()
        self.addCleanup(fade.stop)

        def travelled(pace: float) -> float:
            wallshow.set_speed(pace)
            wallshow.start("sunset")
            time.sleep(0.5)
            first = [d for d in devmode.snapshot()["lights"] if d["name"] == STRIP][0]["segments"]
            time.sleep(1.2)
            then = [d for d in devmode.snapshot()["lights"] if d["name"] == STRIP][0]["segments"]
            wallshow.stop()
            wallshow.wait()
            return sum(max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(first, then))
        slow, fast = travelled(0.25), travelled(4)
        self.assertGreater(fast, slow * 4, (slow, fast))

    def test_the_phone_slider_sets_it_through_the_server(self) -> None:
        import server
        self.assertEqual(server._wallshow_speed({"speed": 2, "room": LIVING})["speed"], 2.0)
        self.assertEqual(server._wallshow({"action": "speed", "speed": 0.5, "room": LIVING})["speed"], 0.5)
        self.assertEqual(server._wallshow_status(LIVING)["speed"], 0.5)
        out = server._wallshow({"show": "Aurora", "room": LIVING, "speed": 3})
        self.assertEqual((out["running"], out["speed"]), (True, 3.0))


class ThroughTheServerTests(_Wall):

    def test_the_phone_starts_one_and_stops_it(self) -> None:
        import server
        out = server._wallshow({"show": "Aurora", "room": LIVING})
        self.assertTrue(out["running"])
        self.assertEqual(server._wallshow_status(LIVING)["show"], "aurora")
        self.assertTrue(server._wallshow({"action": "stop", "room": LIVING})["was_running"])
        self.assertFalse(server._wallshow_status(LIVING)["running"])

    def test_a_room_with_no_lamps_has_no_shows_and_that_is_not_an_error(self) -> None:
        import server
        out = server._wallshow_status("bedroom")
        self.assertEqual((out["ok"], out["shows"], out["running"]), (True, [], False))
        self.assertEqual(len(server._wallshow_status(LIVING)["shows"]), len(wallshow.SHOWS))

    def test_the_routes_exist_and_aaron_may_use_them(self) -> None:
        import server
        self.assertIn("/wallshow", server.ROUTES["GET"])
        self.assertIn("/wallshow", server.ROUTES["POST"])
        self.assertIn("/wallshow/stop", server.ROUTES["POST"])
        self.assertIn("/wallshow/speed", server.ROUTES["POST"])
        self.assertTrue({"/wallshow", "/wallshow/stop", "/wallshow/speed"} <= server.REMOTE_PATHS)

    def test_light_sync_on_the_living_room_tv_ends_the_show(self) -> None:
        """Both stream to the one strip, and two streams on a strip flicker."""
        import server
        wallshow.start("dusk")
        time.sleep(0.3)
        with mock.patch.object(server, "_living_tv_follow"):
            server._living_after(json.dumps({"actions": [{"type": "key", "key": "ok"}]}))
            time.sleep(0.3)
            self.assertTrue(wallshow.showing(), "any other press leaves it playing")
            server._living_after(json.dumps({"actions": [{"type": "lightsync"}]}))
        self.ended()

    def test_another_claude_session_can_put_one_on(self) -> None:
        import re
        src = (config.APP_DIR / "mcp_server.py").read_text()
        tool = re.search(r"@mcp\.tool\(\)\s*\ndef wall_show\((.*?)\n\n\n", src, re.S)
        self.assertIsNotNone(tool, "wall_show is not an MCP tool")
        for name in wallshow.SHOWS:
            self.assertIn(name, tool.group(1))
        self.assertIn('"/wallshow"', tool.group(1))
        self.assertIn('"/wallshow/stop"', tool.group(1))
        self.assertIn('"/wallshow/speed"', tool.group(1))

    def test_the_phone_page_has_the_shows_and_folds_a_lamp_into_one_row(self) -> None:
        web = config.APP_DIR / "web"
        page, script = (web / "remote.html").read_text(), (web / "remote.js").read_text()
        self.assertIn('id="shows"', page)
        self.assertIn("call('/wallshow'", script)
        self.assertIn("call('/wallshow/stop'", script)
        self.assertIn('id="show-speed"', page)
        self.assertIn("call('/wallshow/speed'", script)
        self.assertIn("function rowsOf(", script)


if __name__ == "__main__":
    unittest.main()
