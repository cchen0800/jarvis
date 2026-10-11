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
        wallshow.start("party")
        time.sleep(0.4)
        out = wallshow.stop()
        self.assertTrue(out["was_running"] and out["restored"])
        self.assertEqual(room(), self.before)
        self.assertFalse(wallshow.status()["running"])

    def test_a_show_has_an_end(self) -> None:
        with mock.patch.object(wallshow, "MIN_MIN", 0.005):
            out = wallshow.start("neon", minutes=0.005)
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
        wallshow.start("rainbow")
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
        wallshow.start("lava")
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
        wallshow.start("party")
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
        wallshow.start("fire")
        time.sleep(0.4)
        out = wallshow.start("ocean")
        self.assertEqual((out["show"], out["switched_from"]), ("ocean", "fire"))
        time.sleep(0.3)
        wallshow.stop()
        self.assertEqual(room(), self.before)

    def test_a_lamp_he_took_back_joins_the_next_show(self) -> None:
        wallshow.start("fire")
        time.sleep(0.3)
        lights.set_light("Left lamp", room=LIVING, on=True, brightness=7, color="00ff00")
        time.sleep(0.5)
        wallshow.start("neon")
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
        wallshow.start("storm")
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

    def test_every_show_is_bright_and_strong_in_colour(self) -> None:
        """Vivid: on average a bulb is well lit, and its colour is far from grey."""
        for name in wallshow.SHOWS:
            levels, greys = [], []
            for t in self.TIMES:
                for n in LEFT + RIGHT:
                    colour = wallshow.picture(name, t)[n]
                    levels.append(max(colour))
                    if max(colour) > 40:
                        greys.append(min(colour) / max(colour))
            self.assertGreater(sum(levels) / len(levels), 90, name)
            if name != "storm":         # lightning is white on purpose
                self.assertLess(sum(greys) / len(greys), 0.3, name)

    def test_sunset_is_cooler_at_the_top_of_a_lamp_than_at_the_bottom(self) -> None:
        for t in self.TIMES:
            pic = wallshow.picture("sunset", t)
            top, bottom = pic["Left lamp top"], pic["Left lamp bottom"]
            self.assertGreater(bottom[0] - bottom[2], top[0] - top[2], t)

    def test_the_two_lamps_are_not_one_colour(self) -> None:
        """A picture across the wall, not six copies of one light."""
        for name in wallshow.SHOWS:
            apart = 0
            for t in self.TIMES:
                pic = wallshow.picture(name, t)
                left, right = pic["Left lamp middle"], pic["Right lamp middle"]
                apart += sum(abs(a - b) for a, b in zip(left, right)) > 40
            self.assertGreater(apart / len(self.TIMES), 0.6, name)

    def test_nothing_flashes_fast(self) -> None:
        """At most three jumps in brightness in any second, on any light."""
        step, points = 0.05, [(-0.5, 0.3), (-0.5, 1.3), (1.46, 0.8), (0.5, -0.03)]
        for name, spec in wallshow.SHOWS.items():
            for x, y in points:
                level = [max(spec["fn"](x, y, i * step)) for i in range(int(90 / step))]
                jumps = [i for i in range(3, len(level)) if level[i] - level[i - 3] > 0.4]
                # One rise seen at three samples in a row is one jump.
                starts = [i for k, i in enumerate(jumps) if k == 0 or i - jumps[k - 1] > 1]
                for k, i in enumerate(starts):
                    in_a_second = [j for j in starts[k:] if j - i < 1 / step]
                    self.assertLessEqual(len(in_a_second), 3, (name, x, y, i * step))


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
                                    (wallshow, "FADE_IN_S", 0.0), (strip, "BRIGHTNESS", 100)):
            p = mock.patch.object(target, attr, value)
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
        self.play("rainbow", 0.6)
        self.wire["begin"].assert_called_once_with("192.0.2.5")
        frames = self.wire["frame"].call_args_list
        self.assertGreater(len(frames), 6)
        self.assertTrue(all(c.args[0] == "192.0.2.5" and len(c.args[1]) == 15 for c in frames))
        self.assertNotEqual(frames[0].args[1], frames[-1].args[1])
        self.wire["end"].assert_called_with("192.0.2.5")

    def test_a_bulb_gets_a_colour_at_full_strength_and_a_level(self) -> None:
        self.play("lava", 0.6)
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
            self.play("rainbow", 1.0)
        time.sleep(0.1)
        calls = self.wire["control"].call_args_list
        self.assertTrue(2 <= len(calls) <= 5, len(calls))
        self.assertTrue(all(c.args[:3] == ("C", "H6008", "color") for c in calls))
        self.assertFalse([c for c in self.wire["color"].call_args_list if c.args[0] is None])

    def test_the_cloud_is_left_alone_when_the_day_is_nearly_spent(self) -> None:
        self.wire["usage"].return_value = {"remaining": wallshow.CLOUD_FLOOR - 1}
        run = self.play("rainbow", 0.4)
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
            self.play("storm", 0.9)
        self.wire["scene"].assert_called_once_with("C", "H6008", "Thunderstorm")
        self.wire["apply"].assert_any_call(self.far, on=True, brightness=100)
        self.assertEqual(self.colours_sent(), [], "a colour would stop the scene")

    def test_every_show_names_a_scene_the_lamp_bulbs_have(self) -> None:
        """The H600B's own list, read from Govee on 2026-10-10."""
        has = {"aurora", "sunset glow", "river", "desert", "technology", "rainbow", "fire",
               "thunderstorm", "dance party", "party", "candlelight", "karst cave", "dusk"}
        for name, spec in wallshow.SHOWS.items():
            self.assertIn(spec["scene"].lower(), has, name)

    def test_another_show_starts_the_other_scene(self) -> None:
        self.wire["scene"].return_value = {"code": 200}
        run = wallshow._Run(LIVING, "aurora", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        time.sleep(0.4)
        wallshow.start("fire", LIVING)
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
    picture, one change at a time: the next only after the bulb answers."""

    def setUp(self) -> None:
        super().setUp()
        self.node = {"node": 4, "endpoint": 1, "available": True}
        self.lamp = {"name": LEFT[1], "ip": None, "transport": "cloud", "id": "M", "model": "H600B",
                     "room": LIVING, "driver": "govee", "matter": self.node}
        member = {"light": self.lamp, "name": LEFT[1], "fast": False, "matter": self.node, "point": (-0.5, 0.8)}
        self.wire["cast"].side_effect = lambda room: [dict(member)]
        self.sent: list = []
        self.answers = True
        self.busy = 0
        self.most_at_once = 0

        def both(node, rgb, pct, fade_s=0.0):
            self.busy += 1
            self.most_at_once = max(self.most_at_once, self.busy)
            time.sleep(0.05)                    # the bulb takes its time to answer
            self.busy -= 1
            self.sent.append((rgb, pct, fade_s))
            return self.answers

        for key, attr, kw in (("m_turn", "turn", {"return_value": True}), ("m_both", "both", {"side_effect": both})):
            p = mock.patch.object(wallshow.matter, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)

    def test_it_takes_the_picture_and_never_the_cloud(self) -> None:
        self.play("rainbow", 0.9)
        self.wire["m_turn"].assert_called_once_with(self.node, True)
        self.assertGreater(len(self.sent), 4)
        colours = [rgb for rgb, _, _ in self.sent if rgb]
        self.assertGreater(len(set(colours)), 2, "the colour moves")
        self.assertTrue(all(max(rgb) == 255 for rgb in colours), "the brightness is the level's job")
        self.assertTrue(all(fade == wallshow.MATTER_FADE_S for _, _, fade in self.sent), "the bulb fades between")
        self.wire["scene"].assert_not_called()
        self.wire["control"].assert_not_called()
        self.wire["apply"].assert_not_called()

    def test_it_is_sent_one_change_at_a_time(self) -> None:
        """Sent faster than it answers, the real bulb stopped answering at
        all (2026-10-10, 10 a second)."""
        self.play("party", 0.9)
        self.assertEqual(self.most_at_once, 1)
        self.assertLess(len(self.sent), 20)

    def test_nothing_is_sent_while_nothing_changes(self) -> None:
        still = {"fn": lambda x, y, t: (1.0, 0.0, 0.0), "label": "Still", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"still": still}):
            self.play("still", 0.7)
        self.assertEqual(self.sent, [((255, 0, 0), 100, wallshow.MATTER_FADE_S)])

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
        self.assertTrue({"/wallshow", "/wallshow/stop"} <= server.REMOTE_PATHS)

    def test_light_sync_on_the_living_room_tv_ends_the_show(self) -> None:
        """Both stream to the one strip, and two streams on a strip flicker."""
        import server
        wallshow.start("neon")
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

    def test_the_phone_page_has_the_shows_and_folds_a_lamp_into_one_row(self) -> None:
        web = config.APP_DIR / "web"
        page, script = (web / "remote.html").read_text(), (web / "remote.js").read_text()
        self.assertIn('id="shows"', page)
        self.assertIn("call('/wallshow'", script)
        self.assertIn("call('/wallshow/stop'", script)
        self.assertIn("function rowsOf(", script)


if __name__ == "__main__":
    unittest.main()
