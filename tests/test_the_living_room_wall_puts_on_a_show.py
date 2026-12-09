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
import math
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import (cloud, config, devmode, fxlights, lampprog, lan, lights, presets,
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
        wallshow.stop(config.DEFAULT_ROOM)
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
        wallshow.stop(config.DEFAULT_ROOM)
        wallshow.wait(config.DEFAULT_ROOM)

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
        time.sleep(wallshow.BULB_S + 0.3)     # a bulb takes one colour a second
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
        lights._power_seen_on = lights._power_on_at = 0.0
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

    def test_a_show_started_after_a_restart_waits_for_the_room_to_be_put_back(self) -> None:
        # A show asked for in the seconds after a deploy started beside the
        # recovery, whose restores then landed on the new show and whose
        # unlink erased its record (2026-10-21 audit).
        names = LEFT + RIGHT + [STRIP, ARCH]
        wallshow._remember(LIVING, wallshow._snapshot(names))
        order: list[str] = []
        real = wallshow._restore

        def slow_restore(saved):
            time.sleep(0.5)
            real(saved)
            order.append("put back")
        with patch.object(wallshow, "_restore", side_effect=slow_restore):
            wallshow.recover_in_background()
            wallshow.start("glacier")
            order.append("show")
        self.addCleanup(wallshow.stop)
        self.assertEqual(order, ["put back", "show"])
        time.sleep(0.4)
        self.assertIn(LIVING, json.loads(wallshow.SAVED_FILE.read_text()), "the new show's record survives")


    def test_a_show_asked_for_while_the_last_one_ends_waits_for_it(self) -> None:
        """2026-10-21 audit: a start while the last show was still putting
        the room back built a second show beside it. It read half-restored
        colours as the look to go back to, and the old show's end erased the
        new one's record. Now the new show reads the room when the old one
        is over."""
        wallshow.start("ocean")
        time.sleep(0.4)
        order: list[str] = []
        real_restore, real_read = wallshow._restore, wallshow._snapshot

        def slow_restore(saved):
            time.sleep(0.6)
            real_restore(saved)
            order.append("put back")

        def read(names):
            order.append("read")
            return real_read(names)
        with patch.object(wallshow, "_restore", side_effect=slow_restore), \
                patch.object(wallshow, "_snapshot", side_effect=read):
            wallshow.stop(timeout=0.0)          # it is still ending
            old = wallshow._runs[LIVING]
            wallshow.start("rose")
            new = wallshow._runs[LIVING]
            self.assertIsNot(new, old)
            deadline = time.time() + 5
            while "read" not in order and time.time() < deadline:
                time.sleep(0.02)
        self.assertEqual(order[:2], ["put back", "read"])
        time.sleep(0.3)
        kept = json.loads(wallshow.SAVED_FILE.read_text())[LIVING]
        self.assertEqual(kept["show"], "rose", "the new show's record survives the old one's end")
        self.assertEqual(sorted(kept["saved"]), sorted(LEFT + RIGHT + [STRIP, ARCH]))
        wallshow.stop()
        self.assertEqual(room(), self.before, "and the look it saved is the room's own")


class TheClockLeavesHisShowAloneTests(_Wall):
    """2026-10-21 audit: the clock's mood runs in the watcher, where no show
    plays and wallshow.stop does nothing. Its look went on top of a show he
    had started and ended it."""

    def test_the_record_says_a_show_he_started_plays(self) -> None:
        wallshow.start("ocean")
        time.sleep(0.3)
        self.assertEqual(wallshow.his_show(LIVING), "ocean")
        wallshow.start("rose")
        self.assertEqual(wallshow.his_show(LIVING), "rose", "the record follows a switch")
        wallshow.stop()
        self.assertIsNone(wallshow.his_show(LIVING))

    def test_a_screensavers_show_or_a_record_past_its_end_is_not_his(self) -> None:
        wallshow._remember(LIVING, {}, "theme:51-dusk-train", time.time() + 60)
        self.assertIsNone(wallshow.his_show(LIVING))
        wallshow._remember(LIVING, {}, "ocean", time.time() - 1)
        self.assertIsNone(wallshow.his_show(LIVING), "a server that died left it")
        wallshow._remember(LIVING, {}, "ocean", time.time() + 60)
        self.assertEqual(wallshow.his_show(LIVING), "ocean")

    def test_a_show_he_starts_is_his_hand_on_the_lights(self) -> None:
        config.update_state(last_manual_at=0)
        wallshow.start("ocean")
        self.assertGreater(config.read_state().get("last_manual_at", 0), time.time() - 5)
        wallshow.stop()
        config.update_state(last_manual_at=0)
        name = wallshow.theme_show("51-dusk-train", "Dusk train", ["0b2a8c", "4a3cc8", "c85a8c", "ff9a3c"])
        self.addCleanup(wallshow.SHOWS.pop, name, None)
        wallshow.start(name)
        self.assertEqual(config.read_state().get("last_manual_at", 0), 0, "a screensaver's show is not his")

    def test_the_mood_clock_waits_for_his_show(self) -> None:
        from homectl import ambient, scenes
        now = time.time()
        config.update_state(mood_slot=None, last_manual_at=0, room_scenes={}, scene=None)
        with mock.patch.object(ambient, "MOOD_ENABLED", True), \
                mock.patch.object(ambient, "_slot_for", return_value=("evening", now - 5)), \
                mock.patch.object(ambient, "_room_is_lit", return_value=True), \
                mock.patch.object(scenes, "apply_scene", return_value={"ok": True}) as apply:
            with mock.patch.object(wallshow, "his_show", return_value="ocean"):
                self.assertIsNone(ambient.mood_tick(now))
            apply.assert_not_called()
            self.assertIsNotNone(ambient.mood_tick(now), "with no show of his, the clock goes on")
        apply.assert_called_once()


class TheRoomIsReadFromTheBulbsTests(unittest.TestCase):
    """2026-10-12, a bad Wi-Fi hour: three lamp bulbs had stopped reporting,
    so the Matter server's copy of them was 80 s old and still held the
    colours of the show before. The next show read those copies as the
    room's look, and at its end it put the room "back" on a show colour."""

    COPY = {"name": LEFT[1], "transport": "matter", "reachable": True, "online": True, "on": True,
            "brightness": 100, "color": {"r": 255, "g": 81, "b": 209}, "_claimed_at": 5.0}

    def read(self, live, govee=None, faking=False):
        """One look saved. `live` is the bulb's own answer, `govee` is what
        Govee says its light shows."""
        with mock.patch.object(wallshow.express, "_snapshot", side_effect=lambda names: {n: dict(self.COPY, name=n) for n in names}), \
                mock.patch.object(lights, "resolve", return_value={"name": LEFT[1], "matter": {"node": 4, "endpoint": 1}}), \
                mock.patch.object(wallshow.devmode, "faking", return_value=faking), \
                mock.patch.object(wallshow, "_light_look", return_value=govee) as self.govee, \
                mock.patch.object(wallshow.matter, "state", side_effect=live) as state:
            got = wallshow._snapshot([LEFT[1]])
        return got[LEFT[1]], state

    def test_the_bulbs_own_answer_wins_over_the_servers_copy(self) -> None:
        look, state = self.read(lambda node, live=False: {"on": True, "brightness": 92, "color": {"r": 99, "g": 214, "b": 255}})
        self.assertEqual(state.call_args.kwargs, {"live": True})
        self.assertEqual((look["brightness"], look["color"]), (92, {"r": 99, "g": 214, "b": 255}))
        self.assertEqual((look["_claimed_at"], look["reachable"], look["transport"]), (5.0, True, "matter"))

    def test_a_bulb_on_a_white_is_not_left_with_the_copys_colour(self) -> None:
        look, _ = self.read(lambda node, live=False: {"on": True, "brightness": 87, "colorTemInKelvin": 2700})
        self.assertEqual(look["colorTemInKelvin"], 2700)
        self.assertNotIn("color", look)

    def test_a_bulb_that_answers_costs_no_cloud_call(self) -> None:
        self.read(lambda node, live=False: {"on": True, "brightness": 92, "color": {"r": 99, "g": 214, "b": 255}})
        self.govee.assert_not_called()

    def test_a_bulb_that_does_not_answer_is_read_from_govee(self) -> None:
        """16:30 the same day: Left lamp bottom did not answer in time, its
        copy was a show colour at 100 %, and the room was put "back" on it.
        Govee had the bulb right: a warm white at 87 %."""
        look, _ = self.read(lambda node, live=False: None, govee={"on": True, "brightness": 87, "colorTemInKelvin": 2700})
        self.assertEqual((look["brightness"], look["colorTemInKelvin"]), (87, 2700))
        self.assertNotIn("color", look)
        self.assertEqual((look["_claimed_at"], look["reachable"], look["transport"]), (5.0, True, "matter"))

    def test_a_bulb_that_nobody_can_read_keeps_the_copy(self) -> None:
        look, _ = self.read(lambda node, live=False: None, govee=None)
        self.assertEqual(look, dict(self.COPY))
        self.govee.assert_called_once()

    def test_a_pretend_room_does_not_ask_govee(self) -> None:
        look, _ = self.read(lambda node, live=False: None, govee={"on": True, "brightness": 87, "colorTemInKelvin": 2700}, faking=True)
        self.assertEqual(look, dict(self.COPY))
        self.govee.assert_not_called()

    def test_a_slow_read_is_given_the_time_it_needs(self) -> None:
        self.assertGreaterEqual(wallshow.SNAPSHOT_WAIT_S, wallshow.matter.LIVE_WAIT_S + 1.5,
                                "the wait for the bulb, and then a read from Govee")

    def test_what_govee_says_of_a_bulb_it_has_lost_is_not_a_look(self) -> None:
        light = {"id": "M", "model": "H600B"}
        props = [{"powerState": "on"}, {"brightness": 87}, {"colorTemInKelvin": 2700}]
        with mock.patch.object(wallshow.cloud, "state", return_value={"code": 200, "data": {"properties": [{"online": True}] + props}}):
            self.assertEqual(wallshow._light_look(light), {"on": True, "brightness": 87, "colorTemInKelvin": 2700})
        with mock.patch.object(wallshow.cloud, "state", return_value={"code": 200, "data": {"properties": [{"online": False}] + props}}):
            self.assertIsNone(wallshow._light_look(light))
        with mock.patch.object(wallshow.cloud, "state", side_effect=OSError("no route")):
            self.assertIsNone(wallshow._light_look(light))

    def test_a_light_that_is_not_a_matter_bulb_is_not_asked(self) -> None:
        strip_look = {"name": STRIP, "transport": "lan", "reachable": True, "on": True, "brightness": 40}
        with mock.patch.object(wallshow.express, "_snapshot", return_value={STRIP: dict(strip_look)}), \
                mock.patch.object(wallshow.matter, "state") as state:
            self.assertEqual(wallshow._snapshot([STRIP])[STRIP], strip_look)
        state.assert_not_called()


class TheRoomIsLookedAtAgainTests(unittest.TestCase):
    """2026-10-12, 16:13, the same bad Wi-Fi hour: a show ended and Left lamp
    top stayed pink at 100 %. The bulb had answered "ok" to its level and to
    its colour. Its own numbers said blue at 98 %, the look it was given.
    The same look sent again changed nothing: to the bulb that was no
    change. A level one step off and then right fixed the level, and a
    colour one step off and then right fixed the colour."""

    BLUE = {"name": LEFT[0], "transport": "matter", "reachable": True, "online": True, "on": True,
            "brightness": 98, "color": {"r": 38, "g": 112, "b": 255}, "_claimed_at": 5.0}
    WHITE = {"name": LEFT[2], "transport": "matter", "reachable": True, "online": True, "on": True,
             "brightness": 87, "colorTemInKelvin": 2700, "_claimed_at": 5.0}
    PINK = {"brightness": 100, "color": {"r": 255, "g": 81, "b": 209}}

    @staticmethod
    def govee(shows: dict | None) -> dict:
        if shows is None:
            return {"code": 429, "message": "unreachable"}
        return {"code": 200, "data": {"properties": [{"online": True}, {"powerState": "on"}]
                                      + [{k: v} for k, v in shows.items()]}}

    def mend(self, look: dict, says: dict | None, shows: dict | None, claimed: float = 5.0):
        """One check of one bulb. `says` is the bulb's own numbers, `shows`
        is Govee's read of its light. Returns the answer and what was sent."""
        sent: list = []
        with mock.patch.object(lights, "resolve", return_value={"name": look["name"], "id": "M", "model": "H600B",
                                                                 "matter": {"node": 14, "endpoint": 1}}), \
                mock.patch.object(lights, "claimed_at", return_value=claimed), \
                mock.patch.object(wallshow.matter, "GAP_S", 0.0), \
                mock.patch.object(wallshow.matter, "state", return_value=says) as state, \
                mock.patch.object(wallshow.cloud, "state", return_value=self.govee(shows)) as read, \
                mock.patch.object(wallshow.matter, "brightness", side_effect=lambda node, pct, **kw: sent.append(("level", pct))), \
                mock.patch.object(wallshow.matter, "color_hs", side_effect=lambda node, hue, sat, **kw: sent.append(("colour", hue, sat))), \
                mock.patch.object(wallshow.matter, "color_temp", side_effect=lambda node, kelvin, **kw: sent.append(("white", kelvin))):
            answer = wallshow._mend(look["name"], look)
        return answer, sent, state, read

    def numbers(self, look: dict) -> dict:
        return {k: v for k, v in look.items() if k in ("on", "brightness", "color", "colorTemInKelvin")}

    def test_right_numbers_and_the_wrong_light_get_changes_the_bulb_can_see(self) -> None:
        answer, sent, state, _ = self.mend(self.BLUE, self.numbers(self.BLUE), self.PINK)
        hue, sat = wallshow.matter.hue_sat(38, 112, 255)
        self.assertTrue(answer)
        self.assertEqual(state.call_args.kwargs, {"live": True}, "the bulb is asked, not the server's copy")
        self.assertEqual(sent, [("level", 97), ("level", 98), ("colour", hue, sat - 3), ("colour", hue, sat)])

    def test_a_white_is_mended_with_a_white(self) -> None:
        answer, sent, _, _ = self.mend(self.WHITE, self.numbers(self.WHITE), self.PINK)
        self.assertTrue(answer)
        self.assertEqual(sent, [("level", 86), ("level", 87), ("white", 3000), ("white", 2700)])

    def test_a_light_that_wears_the_look_is_left_alone(self) -> None:
        """Govee and the bulb turn one colour into numbers a little apart."""
        near = {"brightness": 98, "color": {"r": 40, "g": 119, "b": 255}}
        answer, sent, _, read = self.mend(self.BLUE, self.numbers(self.BLUE), near)
        self.assertEqual((answer, sent), (False, []))
        read.assert_called_once()

    def test_a_bulb_with_other_numbers_is_somebody_elses(self) -> None:
        """Numbers that are not the look mean a change since the show. The
        cloud is not asked: the answer would change nothing."""
        answer, sent, _, read = self.mend(self.BLUE, {"on": True, "brightness": 60, "color": {"r": 0, "g": 255, "b": 0}}, self.PINK)
        self.assertEqual((answer, sent), (False, []))
        read.assert_not_called()

    def test_a_bulb_he_set_since_is_his(self) -> None:
        answer, sent, state, read = self.mend(self.BLUE, self.numbers(self.BLUE), self.PINK, claimed=9.0)
        self.assertEqual((answer, sent), (False, []))
        state.assert_not_called()
        read.assert_not_called()

    def test_a_bulb_that_was_off_is_left_off(self) -> None:
        answer, sent, state, _ = self.mend(dict(self.BLUE, on=False), {"on": False, "brightness": 98}, self.PINK)
        self.assertEqual((answer, sent), (False, []))
        state.assert_not_called()

    def test_no_answer_mends_nothing(self) -> None:
        for says, shows in ((None, self.PINK), (self.numbers(self.BLUE), None)):
            answer, sent, _, _ = self.mend(self.BLUE, says, shows)
            self.assertEqual((answer, sent), (False, []), (says, shows))

    def again(self, mends: list, showing: bool = False, remaining: int = 5000) -> list:
        """The whole check after a show, with the waits cut short. `mends`
        is what each look of the room finds. Returns the bulbs looked at."""
        saved = {LEFT[0]: dict(self.BLUE), LEFT[2]: dict(self.WHITE),
                 STRIP: {"name": STRIP, "transport": "lan", "reachable": True, "on": True, "brightness": 40}}
        looked: list = []
        found = iter(mends)

        def mend(name, look):
            looked.append(name)
            return name == LEFT[0] and next(found)

        with mock.patch.object(wallshow, "LOOK_AGAIN_S", (0.0, 0.02)), \
                mock.patch.object(wallshow, "showing", return_value=showing), \
                mock.patch.object(wallshow.cloud, "usage_today", return_value={"remaining": remaining}), \
                mock.patch.object(wallshow, "_mend", side_effect=mend):
            wallshow._look_again(LIVING, saved)
        return looked

    def test_a_room_that_is_right_is_looked_at_once(self) -> None:
        self.assertEqual(sorted(self.again([False])), sorted([LEFT[0], LEFT[2]]), "the lamp bulbs, and not the strip")

    def test_a_mended_bulb_is_looked_at_once_more(self) -> None:
        self.assertEqual(self.again([True, False]).count(LEFT[0]), 2)

    def test_another_show_ends_the_check(self) -> None:
        self.assertEqual(self.again([True, True], showing=True), [])

    def test_a_thin_cloud_budget_ends_the_check(self) -> None:
        self.assertEqual(self.again([True, True], remaining=wallshow.CLOUD_FLOOR - 1), [])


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
        """Each bulb is a neighbour of the one above it. Northern lights
        holds its whole picture on a lamp at once, violet to green, so its
        bulbs are a little further apart. They still stand in the order of
        the colour wheel, which is what makes three colours a gradient."""
        for name, spec in wallshow.SHOWS.items():
            near = 0.25 if spec["bands"] else 0.2
            for t in self.TIMES:
                pic = wallshow.picture(name, t)
                top, middle, bottom = (pic[n] for n in LEFT)
                self.assertLess(self.turn(top, middle), near, (name, t))
                self.assertLess(self.turn(middle, bottom), near, (name, t))
                if spec["bands"]:
                    self.assertGreater(self.hue(top), self.hue(middle), (name, t))
                    self.assertGreater(self.hue(middle), self.hue(bottom), (name, t))

    def test_the_colours_flow_down_each_lamp(self) -> None:
        """Chris, 2026-10-12: "adjust it more so that the transition goes up
        to down for each lamp". What the top bulb wears now, the middle bulb
        wears a few seconds later and the bottom bulb after that. It never
        goes the other way. (Lava rises, and three shows lay their colours
        on the wall another way: he asked for each of those by name.)"""
        for name, spec in wallshow.SHOWS.items():
            if spec["up"] or spec["lay"]:
                continue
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

    def test_in_lava_the_colours_rise_and_the_two_lamps_take_turns(self) -> None:
        """Chris, 2026-10-13: "can you make a lava lamp version where colors
        go up and maybe alternate on both lights". What the bottom bulb wears
        now, the middle bulb wears a few seconds later and the top bulb after
        that. And the right lamp wears what the left lamp wears half a loop
        later, so one lamp is warm while the other is cool."""
        spec = wallshow.SHOWS["lava"]
        fn, gap = spec["fn"], wallshow.PASS_S / 2 / spec["pace"]
        half = wallshow.PASS_S / wallshow.SPAN / spec["pace"]      # the row, one way: half the loop
        for t in self.TIMES:
            bottom = fn(-0.5, 1.3, t)
            for y, later in ((0.8, gap), (0.3, 2 * gap)):
                self.assertLess(max(abs(a - b) for a, b in zip(bottom, fn(-0.5, y, t + later))), 0.03, (t, y))
            for y in (0.3, 0.8, 1.3):
                self.assertLess(max(abs(a - b) for a, b in zip(fn(-0.5, y, t), fn(1.46, y, t + half))), 0.03, (t, y))
        # Half a loop apart is as far apart as two lamps can be: at the
        # moment the left lamp's bottom bulb is on the row's first colour,
        # the right lamp's is on its last.
        first, last = (wallshow._full(wallshow._c(code)) for code in (spec["codes"][0], spec["codes"][-1]))
        t = (wallshow._rows(-0.5, 1.3, True, True) % 2.0) / (spec["pace"] * wallshow.SPAN / wallshow.PASS_S)
        self.assertLess(max(abs(a - b) for a, b in zip(fn(-0.5, 1.3, t), first)), 0.01)
        self.assertLess(max(abs(a - b) for a, b in zip(fn(1.46, 1.3, t), last)), 0.01)
        apart = [self.apart(wallshow.picture("lava", t)[LEFT[2]], wallshow.picture("lava", t)[RIGHT[2]]) for t in self.TIMES]
        self.assertGreater(max(apart), 100, "the two lamps never differ")

    def test_in_lava_the_strip_is_the_wall_between_the_two_lamps(self) -> None:
        """One picture still: along the strip each piece is a neighbour of
        the next one (the step is no bigger than in Sunset, and a seam would
        be the whole row, over 200), and the middle of the TV is halfway
        between the two lamps in time."""
        spec = wallshow.SHOWS["lava"]
        fn, half = spec["fn"], wallshow.PASS_S / wallshow.SPAN / spec["pace"]
        for t in self.TIMES[::5]:
            pieces = wallshow.picture("lava", t)[STRIP]
            for a, b in zip(pieces, pieces[1:] + pieces[:1]):
                self.assertLess(self.apart(a, b), 140, (t, a, b))
            # Halfway, less the small lean that every show gives a place far from the TV's middle.
            lean = 0.03 * 0.98 * half
            for y in (0.3, 0.8):
                self.assertLess(max(abs(a - b) for a, b in zip(fn(-0.5, y, t), fn(0.48, y, t + half / 2 - lean))), 0.03, (t, y))
                self.assertLess(max(abs(a - b) for a, b in zip(fn(0.48, y, t), fn(1.46, y, t + half / 2 + lean))), 0.03, (t, y))

    def test_only_the_shows_he_asked_for_go_their_own_way(self) -> None:
        """Every other show flows down with both lamps alike. A new show is a
        row of colours, not a new kind of motion, unless he asks for one. He
        asked for Lava in words, and picked Halo, Tide and Northern lights
        from a moving picture of the wall (2026-10-13)."""
        own = [name for name, spec in wallshow.SHOWS.items()
               if spec["up"] or spec["turns"] or spec["lay"] or spec["bands"]]
        self.assertEqual(own, ["lava", "halo", "tide", "northern"])

    def same(self, a, b, where) -> None:
        self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 0.03, where)

    def test_in_halo_one_wheel_of_colour_turns_round_the_wall(self) -> None:
        """Chris, 2026-10-13: "Build the Halo show". What the left lamp's
        bottom bulb wears now goes up that lamp, over the top of the TV, down
        the right lamp and back under the TV, and is at the start again
        after one loop."""
        spec = wallshow.SHOWS["halo"]
        fn, turn = spec["fn"], 2 * wallshow.PASS_S / wallshow.SPAN / spec["pace"]
        way = [((-0.5, 1.3), 0.0), ((-0.5, 0.8), 0.125), ((-0.5, 0.3), 0.25),      # up the left lamp
               ((0.0, -0.03), 0.25), ((0.5, -0.03), 0.375), ((1.0, -0.03), 0.5),    # over the top of the TV
               ((1.46, 0.3), 0.5), ((1.46, 0.8), 0.625), ((1.46, 1.3), 0.75),       # down the right lamp
               ((1.0, 1.03), 0.75), ((0.5, 1.03), 0.875), ((0.0, 1.03), 1.0)]       # and back under the TV
        for t in self.TIMES[::3]:
            start = fn(-0.5, 1.3, t)
            for (x, y), part in way:
                self.same(fn(x, y, t + part * turn), start, (t, x, y))
            # The strip is a ring: each piece is a neighbour of the next, all
            # the way round. A short side of the TV has two or three pieces
            # for a quarter of the turn, so two of them can be one whole step
            # of the row apart, as two bulbs of a lamp are. A seam would be
            # the whole row, coral to azure: 235.
            pieces = wallshow.picture("halo", t)[STRIP]
            for a, b in zip(pieces, pieces[1:] + pieces[:1]):
                self.assertLess(self.apart(a, b), 170, (t, a, b))
        # The whole row is on the wall at once: when the left lamp's bottom
        # bulb is on the row's first colour, the place opposite is on its last.
        first, last = (wallshow._full(wallshow._c(code)) for code in (spec["codes"][0], spec["codes"][-1]))
        self.same(fn(-0.5, 1.3, 0.0), first, "the start of the wheel")
        self.same(fn(1.46, 0.3, 0.0), last, "the place opposite")

    def test_in_tide_a_wave_crosses_the_wall_from_the_left_lamp_to_the_right_one(self) -> None:
        """Chris, 2026-10-13: "Build the Tide show". What the left lamp
        wears now, the middle of the TV wears a few seconds later and the
        right lamp after that. A lamp's bottom bulb is a little behind its
        top one, so the wave crosses on a slant."""
        spec = wallshow.SHOWS["tide"]
        fn, row = spec["fn"], wallshow.PASS_S / wallshow.SPAN / spec["pace"]     # the row, one way: half the loop
        over = wallshow.ACROSS * row
        for t in self.TIMES[::3]:
            for y in (0.3, 0.8, 1.3):
                self.same(fn(0.48, y, t + over / 2), fn(-0.5, y, t), (t, y))
                self.same(fn(1.46, y, t + over), fn(-0.5, y, t), (t, y))
            for x in (-0.5, 1.46):
                self.same(fn(x, 1.3, t + wallshow.LEAN * row), fn(x, 0.3, t), (t, x))
            pieces = wallshow.picture("tide", t)[STRIP]
            for a, b in zip(pieces, pieces[1:] + pieces[:1]):
                self.assertLess(self.apart(a, b), 140, (t, a, b))
        self.assertGreater(over, 4 * wallshow.LEAN * row, "the wave goes across far more than it goes down")
        apart = [self.apart(wallshow.picture("tide", t)[LEFT[0]], wallshow.picture("tide", t)[RIGHT[0]]) for t in self.TIMES]
        self.assertGreater(max(apart), 100, "the two lamps never differ")

    def test_in_northern_lights_each_height_keeps_its_own_colours(self) -> None:
        """Chris, 2026-10-13: "Build the Northern lights show". Violet high
        and green low, all the time: a bulb swings between the two colours of
        its own height and never wears another height's. The swing drifts
        across the wall, so the right lamp wears what the left one wore."""
        spec = wallshow.SHOWS["northern"]
        fn, row = spec["fn"], wallshow.PASS_S / wallshow.SPAN / spec["pace"]
        self.assertEqual(len(spec["bands"]), 3, "a band for each bulb of a lamp")
        for y, band in zip((0.3, 0.8, 1.3), spec["bands"]):
            ends = sorted(self.hue(wallshow._bytes(wallshow._full(wallshow._c(code)))) for code in band)
            seen = [self.hue(wallshow._bytes(fn(-0.5, y, t))) for t in self.TIMES]
            self.assertGreaterEqual(min(seen), ends[0] - 0.01, y)
            self.assertLessEqual(max(seen), ends[1] + 0.01, y)
            self.assertGreater(max(seen) - min(seen), 0.6 * (ends[1] - ends[0]), "the bulb at %s does not shimmer" % y)
            for t in self.TIMES[::3]:
                self.same(fn(1.46, y, t + wallshow.ACROSS * row), fn(-0.5, y, t), (t, y))
        # A piece of the strip between two heights wears a colour between theirs.
        for t in self.TIMES[::5]:
            top, mid = fn(0.0, 0.3, t), fn(0.0, 0.8, t)
            between = fn(0.0, 0.55, t)
            self.assertTrue(all(min(a, b) - 0.02 <= c <= max(a, b) + 0.02 for a, b, c in zip(top, mid, between)), t)

    def test_nothing_jumps(self) -> None:
        """Fluid: in a tenth of a second no light changes by more than a hair,
        and in two seconds by no more than a small step. The three shows he
        asked to move more ("the colors dont seem to move as much",
        2026-10-13) run one and a half times as fast, so they are held to
        the same steps over that much less time."""
        points = [(-0.5, 0.3), (-0.5, 0.8), (1.46, 1.3), (0.5, -0.03), (0.0, 0.5)]
        for name, spec in wallshow.SHOWS.items():
            quick = max(1.0, spec["pace"])
            for x, y in points:
                for i in range(1200):
                    t = i * 0.1
                    now = spec["fn"](x, y, t)
                    self.assertLess(max(abs(a - b) for a, b in zip(now, spec["fn"](x, y, t + 0.1 / quick))), 0.02, (name, x, y, t))
                    self.assertLess(max(abs(a - b) for a, b in zip(now, spec["fn"](x, y, t + 2.0 / quick))), 0.3, (name, x, y, t))

    def test_the_three_he_asked_to_move_more_are_quicker_and_wider(self) -> None:
        """Chris, 2026-10-13, of Halo, Tide and Northern lights on the real
        lamps: "the colors dont seem to move as much". He picked "All three"
        and "Both": colours that are further apart, and a quicker pace."""
        for name in ("halo", "tide", "northern"):
            self.assertEqual(wallshow.SHOWS[name]["pace"], wallshow.QUICK, name)
        self.assertGreater(wallshow.QUICK, 1.0)
        self.assertEqual([n for n, spec in wallshow.SHOWS.items() if spec["pace"] > 1.0], ["halo", "tide", "northern"])
        # How far round the colour wheel one bulb goes in a loop.
        def swing(name: str, y: float) -> float:
            hues = sorted(self.hue(wallshow._bytes(wallshow.SHOWS[name]["fn"](-0.5, y, i * 0.2))) for i in range(600))
            gap = max([b - a for a, b in zip(hues, hues[1:])] + [hues[0] + 1 - hues[-1]])
            return 1.0 - gap
        self.assertGreater(swing("halo", 0.3), 0.4, "coral to azure")
        self.assertGreater(swing("tide", 0.3), 0.25, "violet to green")
        for y in (0.3, 0.8, 1.3):
            self.assertGreater(swing("northern", y), 0.06, y)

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
        for name, spec in wallshow.SHOWS.items():
            if spec["turns"] or spec["lay"]:
                continue
            for t in self.TIMES[::5]:
                pic = wallshow.picture(name, t)
                for left, right in zip(LEFT, RIGHT):
                    self.assertLess(self.apart(pic[left], pic[right]), 12, (name, t, left))

    def test_the_tv_strip_moves_with_the_lamps(self) -> None:
        """One picture on the wall: at the same height, the strip behind the
        TV wears what the lamps wear, at the same moment."""
        for name, spec in wallshow.SHOWS.items():
            if spec["turns"] or spec["lay"]:
                continue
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
        self.assertEqual([wallshow.pick(n) for n in ("Fire", "neon", "rainbow", "storm", "party")],
                         ["candle", "dusk", "aurora", "glacier", "rose"])
        # "Lava" was an old name for Ember until 2026-10-13. It is a show of its own now.
        self.assertEqual(wallshow.pick("Lava"), "lava")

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
                ("again", wallshow, "_look_again", {}),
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
        # The stream ends once its last picture has glided to the look
        # (2026-10-28): the show hands the strip back with that picture.
        look = self.wire["restore"].call_args.args[0][STRIP]
        ip, cols = look["_glide_from"]
        self.assertEqual((ip, len(cols)), ("192.0.2.5", 15))
        self.wire["end"].assert_not_called()
        with mock.patch.object(wallshow.express, "_restore") as back:
            wallshow._back(STRIP, look)
        self.assertEqual(self.wire["frame"].call_args_list[-1].args[1], [(255, 170, 90)] * 15)
        self.wire["end"].assert_called_with("192.0.2.5")
        self.assertNotIn("_glide_from", back.call_args.args[0][STRIP])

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

    def test_a_cloud_light_with_no_scene_gets_one_colour_and_keeps_it(self) -> None:
        # Chris, 2026-10-28: the Arch lamp was "flickering non-stop". A new
        # colour every 8 seconds, with no fade, is a hop he can see.
        with mock.patch.object(wallshow, "CLOUD_EACH_S", 0.3), mock.patch.object(wallshow, "CLOUD_GAP_S", 0.1):
            self.play("aurora", 1.0)
        time.sleep(0.1)
        calls = self.wire["control"].call_args_list
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0].args[:3], ("C", "H6008", "color"))
        self.assertFalse([c for c in self.wire["color"].call_args_list if c.args[0] is None])

    def test_a_cloud_light_gets_one_colour_of_the_next_show_too(self) -> None:
        run = wallshow._Run(LIVING, "aurora", 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        with mock.patch.object(wallshow, "CLOUD_EACH_S", 0.3), mock.patch.object(wallshow, "CLOUD_GAP_S", 0.1):
            run.thread.start()
            time.sleep(0.6)
            wallshow.start("aurora", LIVING)        # the same show again: nothing new
            time.sleep(0.4)
            same = len(self.wire["control"].call_args_list)
            wallshow.start("ember", LIVING)
            time.sleep(0.6)
            wallshow.stop()
        colours = [c for c in self.wire["control"].call_args_list if c.args[2] == "color"]
        self.assertEqual(same, 1)
        self.assertEqual(len(colours), 2, colours)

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
    picture as a chain of fades that keeps time with the bulb, and no level.

    What the six real bulbs do (2026-10-12, from the bulbs' own reports):
    - A bulb's Wi-Fi sleeps. It wakes every 0.41 s and takes a command only
      then. Nothing sent to it keeps it awake.
    - Inside a fade it moves its colour one step every 0.106 s by itself.
    - A fade that ends before the next colour lands leaves the light still.
    What failed, while the bulbs answered "ok" to every command:
    - A colour and a level sent at the same moment: the bulb draws one and
      drops the other (15 times of 15, against Govee's own read of the bulb).
    - Plain colours, one at each wake: Chris, 2026-10-12, with the speed up,
      "They go like dun dun dun. There's no like flow between the colors".
    - A one second fade once a second by this machine's clock: a bulb stood
      still about eight times in 24 s. Chris: "It looks kind of jagged still.
      Like a much faster dun dun dun."
    So a show sets the level once, waits, and then sends each colour to land
    at a wake, with a fade that is still running when the next one lands."""

    WAKE, TICK, AHEAD = 0.04, 0.0104, 0.015       # the pretend bulb's rhythm: the real one, ten times as fast

    def setUp(self) -> None:
        super().setUp()
        self.node = {"node": 4, "endpoint": 1, "available": True}
        self.lamp = {"name": LEFT[1], "ip": None, "transport": "cloud", "id": "M", "model": "H600B",
                     "room": LIVING, "driver": "govee", "matter": self.node}
        member = {"light": self.lamp, "name": LEFT[1], "fast": False, "matter": self.node, "point": (-0.5, 0.8)}
        self.wire["cast"].side_effect = lambda room: [dict(member)]
        self.sent: list = []            # ("level" | "colour" | "stop", value, fade, when sent, when it landed)
        self.answers = True
        self.busy = 0
        self.most_at_once = 0
        self.woke = time.time() + 0.013     # the pretend bulb wakes at this moment, and every WAKE after it

        def take(kind, value, fade_s):
            self.busy += 1
            self.most_at_once = max(self.most_at_once, self.busy)
            sent = time.time()
            time.sleep((self.woke - sent) % self.WAKE)      # a command waits at the router for the bulb's next wake
            self.sent.append((kind, value, fade_s, sent, time.time()))
            self.busy -= 1
            return self.answers

        for key, attr, kw in (
                ("m_turn", "turn", {"return_value": True}),
                ("m_both", "both", {"return_value": True}),
                ("m_level", "brightness", {"side_effect": lambda node, pct, fade_s=0.0, wait=True: take("level", pct, fade_s)}),
                ("m_rgb", "color", {"return_value": True}),
                ("m_stop", "stop_colour", {"side_effect": lambda node, wait=True: take("stop", None, 0.0)}),
                ("m_colour", "color_hs", {"side_effect": lambda node, hue, sat, fade_s=0.0, wait=True: take("colour", (hue, sat), fade_s)})):
            p = mock.patch.object(wallshow.matter, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)
        for target, attr, value in ((wallshow, "MATTER_SETTLE_S", 0.0), (wallshow, "MATTER_WAKE_S", self.WAKE),
                                    (wallshow, "MATTER_TICK_S", self.TICK), (wallshow, "MATTER_AHEAD_S", self.AHEAD),
                                    (wallshow, "MATTER_ANSWER_S", 0.001), (wallshow.matter, "GAP_S", 0.02)):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)

    # The real ones: setUp cuts them short.
    SETTLE_S, WAKE_S, TICK_S, AHEAD_S = (wallshow.MATTER_SETTLE_S, wallshow.MATTER_WAKE_S,
                                         wallshow.MATTER_TICK_S, wallshow.MATTER_AHEAD_S)
    GAP_S = wallshow.matter.GAP_S

    def colours(self) -> list:
        return [s for s in self.sent if s[0] == "colour"]

    def fades(self) -> list:
        """Every colour that was sent with a fade: (hue and saturation, steps, when sent, when it landed)."""
        return [(c[1], round(c[2] * 10), c[3], c[4]) for c in self.colours() if c[2] > 0]

    QUICK = {"fn": lambda x, y, t: __import__("colorsys").hsv_to_rgb((t / 3) % 1.0, 1.0, 1.0), "label": "Quick",
             "colours": ("ff0000",) * 3, "scene": None}

    def test_it_takes_the_picture_and_never_the_cloud(self) -> None:
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 1.5)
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
        self.assertGreaterEqual(self.SETTLE_S, self.GAP_S, "the real wait is longer than a bulb needs")
        self.wire["m_both"].assert_not_called()     # never the two together
        self.wire["m_turn"].assert_not_called()     # the level switches the bulb on

    def test_the_bulb_glides_from_each_colour_to_the_next(self) -> None:
        """Chris, 2026-10-12: "There needs to be more granular changes
        between the colors." The first colour is plain, so the bulb is
        there at once. Every colour after it is a fade, and the bulb draws
        every shade between the two by itself."""
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 1.5)
        fades = [c[2] for c in self.colours()]
        self.assertEqual(fades[0], 0.0)
        self.assertGreater(len(fades), 4)
        self.assertGreater(min(fades[1:]), 0.0)
        self.assertEqual(self.sent[0][2], 0.0, "the level is plain")

    def test_a_colour_lands_when_the_bulb_wakes(self) -> None:
        """A bulb takes a command only when its Wi-Fi wakes. A colour sent
        at any other moment waits at the router, for up to 0.4 s, and its
        fade starts that much late: the light stands still, or the fade
        before it is cut. So each colour leaves a set time before a wake.
        The first answers say when the bulb wakes."""
        support.skip_if_the_clock_stretches(self)
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 2.0)
        waits = [landed - sent for _, _, sent, landed in self.fades()[2:]]
        self.assertGreater(len(waits), 4)
        on_time = [w for w in waits if abs(w - self.AHEAD) < 0.012]
        self.assertGreaterEqual(len(on_time), len(waits) - 1, waits)
        self.assertEqual(self.most_at_once, 1, "and never two commands at once")

    def test_the_light_never_stands_still(self) -> None:
        """Chris, 2026-10-12: "It looks kind of jagged still." The live feed
        then let a fade end before the next colour landed, about eight times
        in 24 s. Now a fade is still running when the next colour lands,
        with a whole wake to spare: a command that comes a wake late still
        finds the light moving."""
        support.skip_if_the_clock_stretches(self)
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 2.0)
        fades = self.fades()
        self.assertGreater(len(fades), 4)
        for (_, steps, _, landed), (_, _, _, then) in zip(fades, fades[1:]):
            spare = landed + steps * self.TICK - then
            self.assertGreater(spare, self.WAKE * 0.7, "the fade outlasts the wait by about a wake")

    def test_the_real_rhythm_is_the_bulbs(self) -> None:
        """Measured on the six H600B, 2026-10-12: a wake every four beacons
        of the router (4 x 102.4 ms), and 9.4 steps of a fade a second."""
        self.assertAlmostEqual(self.WAKE_S, 0.4096, places=4)
        self.assertAlmostEqual(self.TICK_S, 0.106, delta=0.003)
        self.assertGreater(self.AHEAD_S, 0.1, "longer than this machine's own Wi-Fi can hold a packet")
        self.assertLess(self.AHEAD_S, self.WAKE_S - 0.1, "and not so long that it lands at the wake before")
        self.assertGreaterEqual(min(wallshow.MATTER_WAKES), 2, "a bulb is left alone between its colours")

    def test_a_colour_is_where_the_picture_will_be_when_its_fade_ends(self) -> None:
        """So the bulb is with the strip the whole way, not a fade behind."""
        support.skip_if_the_clock_stretches(self)
        ramp = {"fn": lambda x, y, t: (1.0, min(1.0, max(0.0, t) / 3), 0.0), "label": "Ramp", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"ramp": ramp}):
            run = self.play("ramp", 1.6)
        fades = self.fades()
        self.assertGreater(len(fades), 2)
        for (hue, sat), steps, sent, landed in fades[1:]:
            aimed = hue / 254 * 6 * 3                       # the ramp's own time for this hue
            ends = landed - run.began + steps * self.TICK   # when this fade is over
            self.assertAlmostEqual(aimed, ends, delta=0.09)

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
        """The picture can move a long way between two colours (a new show,
        a late answer). The bulb is sent the colour the picture will have,
        as a fade, never as a plain jump."""
        leap = {"fn": lambda x, y, t: (1.0, 0.0, 0.0) if t < 0.2 else (0.0, 0.0, 1.0), "label": "Leap", "colours": ("ff0000",) * 3}
        with mock.patch.dict(wallshow.SHOWS, {"leap": leap}), mock.patch.object(wallshow, "FADE_IN_S", 0.0):
            self.play("leap", 1.0)
        colours = self.colours()
        self.assertEqual([c[1][0] for c in colours], [0, 169], "red, then blue, and no more")
        self.assertGreater(colours[1][2], 0.0)

    def test_a_fast_show_gets_short_fades_and_a_slow_one_long_fades(self) -> None:
        """A fade aims at where the picture will be when it ends, so a long
        fade in a fast show would turn back before the row's last colour.
        A slow show has room for long fades, and they have fewer joins."""
        run = wallshow._Run(LIVING, "ocean", 60.0)
        seen = []
        with mock.patch.object(wallshow, "MATTER_WAKE_S", self.WAKE_S):     # the real bulb's rhythm
            for speed in (0.25, 1.0, 2.0, 3.0, 4.0):
                run.pace(speed)
                seen.append(run._wakes())
        self.assertEqual(seen[0], max(wallshow.MATTER_WAKES))
        self.assertEqual(seen[-1], min(wallshow.MATTER_WAKES))
        self.assertEqual(seen, sorted(seen, reverse=True), "faster is never longer")
        # Up to 4x. Above it a bulb fed over Matter (the P3 away) rounds off
        # the ends of the row, because a fade is never shorter than three
        # wakes. A bulb playing its own program carries the faster shows.
        for name, spec in wallshow.SHOWS.items():
            out = wallshow.PASS_S / wallshow.SPAN / spec["pace"] / 4.0     # seconds along the row, one way
            fade = math.ceil((min(wallshow.MATTER_WAKES) + 1) * self.WAKE_S / self.TICK_S) * self.TICK_S
            # The three quick shows pass the row in two thirds of the time,
            # and a bulb's shortest fade stays 1.7 seconds. So a bulb the PC
            # cannot reach rounds off more of the row's two ends in them.
            most = 0.4 if spec["pace"] <= 1.0 else 0.6
            self.assertLess(fade, out * most, f"{name}: at the top speed a fade still follows the row")

    def test_a_new_speed_reaches_a_bulb_at_its_next_wake(self) -> None:
        """A slow show sends a bulb a colour every 2.5 s. He must not wait
        that long to see the Speed bar work."""
        support.skip_if_the_clock_stretches(self)
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            run = wallshow._Run(LIVING, "quick", 60.0)
            run.fake = False
            with wallshow._lock:
                wallshow._runs[LIVING] = run
            run.thread.start()
            try:
                deadline = time.time() + 3.0
                while len(self.fades()) < 2 and time.time() < deadline:
                    time.sleep(0.005)
                time.sleep(0.03)
                slow = run._wakes()
                before, at = len(self.colours()), time.time()
                wallshow.set_speed(4.0, LIVING)
                while len(self.colours()) == before and time.time() < deadline:
                    time.sleep(0.005)
                took = self.colours()[-1][4] - at
            finally:
                wallshow.stop()
        self.assertEqual(slow, max(wallshow.MATTER_WAKES), "this pretend show is a slow one")
        self.assertLess(took, 3 * self.WAKE, "the next wake or the one after, not the six it was waiting for")

    def test_the_last_fade_is_stopped_before_the_room_is_put_back(self) -> None:
        """A level or a white sent into a fade is lost, or it cuts the fade
        (2026-10-12: two bulbs kept a show colour after the room was put
        back). A bulb is always in a fade now, so a stop ends the fade
        first, and waits the short time a bulb needs between two kinds of
        change."""
        back: list = []
        self.wire["restore"].side_effect = lambda saved: back.append(time.time())
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}), mock.patch.object(wallshow.matter, "GAP_S", 0.15):
            self.play("quick", 1.1)
        stops = [s for s in self.sent if s[0] == "stop"]
        self.assertEqual(len(stops), 1)
        self.assertEqual(self.sent[-1][0], "stop", "nothing of the show after it")
        self.assertEqual(len(back), 1)
        self.assertGreaterEqual(back[0] - stops[0][4], 0.15 - 0.01)
        self.assertGreaterEqual(self.GAP_S, 0.3, "the real wait is the one measured on the bulbs")

    def test_the_room_is_looked_at_again_after_it_is_put_back(self) -> None:
        """A bulb can answer "ok" and draw nothing (TheRoomIsLookedAtAgainTests).
        So a show that had a lamp bulb checks the lamps after its end."""
        look = {"transport": "matter", "reachable": True, "on": True, "brightness": 98,
                "color": {"r": 38, "g": 112, "b": 255}}
        order: list = []
        self.wire["snapshot"].side_effect = lambda names: {n: dict(look) for n in names}
        self.wire["restore"].side_effect = lambda saved: order.append("back")
        self.wire["again"].side_effect = lambda room, saved: order.append("again")
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 0.6)
        end = time.time() + 2.0
        while len(order) < 2 and time.time() < end:
            time.sleep(0.02)
        self.assertEqual(order, ["back", "again"])
        room, saved = self.wire["again"].call_args.args
        self.assertEqual((room, list(saved)), (LIVING, [LEFT[1]]))

    def test_a_change_by_hand_finds_the_bulb_at_rest(self) -> None:
        """He taps a lamp bulb on the phone in the middle of a show. A level
        sent into a fade is lost nine times in ten. So the show lets the
        bulb go and stops its fade before his change is sent
        (lights.before_matter), and sends that bulb nothing more. The bulb
        is his: the show does not put it back at its end."""
        back: list = []
        self.wire["restore"].side_effect = lambda saved: back.append(dict(saved))
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            run = wallshow._Run(LIVING, "quick", 60.0)
            run.fake = False
            with wallshow._lock:
                wallshow._runs[LIVING] = run
            run.thread.start()
            try:
                deadline = time.time() + 3.0
                while len(self.fades()) < 2 and time.time() < deadline:
                    time.sleep(0.005)
                settle = wallshow._release(LEFT[1])     # what lights.apply calls first
                count = len(self.sent)
                self.assertTrue(settle, "and lights is told the fade was stopped a moment ago")
                self.assertFalse(wallshow._release(LEFT[1]), "once")
                self.assertEqual(self.sent[-1][0], "stop", "the fade is ended before he is let through")
                self.assertGreaterEqual(time.time() - self.sent[-1][4], 0.02 - 0.005, "and the bulb has its short wait")
                self.assertIn(LEFT[1], run.yielded)
                time.sleep(0.4)
                self.assertEqual(len(self.sent), count, "the show sends this bulb nothing more")
            finally:
                wallshow.stop()
        self.assertEqual(back, [{}], "and it is not put back over what he chose")

    def test_a_change_to_a_light_that_is_in_no_show_waits_for_nothing(self) -> None:
        began = time.time()
        self.assertFalse(wallshow._release(LEFT[1]))
        self.assertFalse(wallshow._release("no such light"))
        self.assertLess(time.time() - began, 0.05)

    def test_the_room_is_put_back_with_each_colour_as_two_changes(self) -> None:
        """A show's stop ends every bulb's fade, so the look that goes back
        right after it is sent the careful way too."""
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 0.8)
        self.assertTrue(wallshow._release(LEFT[1]))
        self.assertFalse(wallshow._release(LEFT[1]))

    def test_a_stop_that_gets_no_answer_waits_the_fade_out(self) -> None:
        back: list = []
        self.wire["restore"].side_effect = lambda saved: back.append(time.time())
        self.wire["m_stop"].side_effect = lambda node, wait=True: False
        with mock.patch.dict(wallshow.SHOWS, {"quick": self.QUICK}):
            self.play("quick", 1.1)
        (_, steps, _, landed) = self.fades()[-1]
        self.assertGreaterEqual(back[0], landed + steps * self.TICK - 0.01)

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

    def test_a_question_does_not_start_a_show(self) -> None:
        """2026-10-12: a POST that asked for the status started the first
        show in the list, on top of the show Chris had on."""
        import server
        self.assertFalse(server._wallshow({"action": "status", "room": LIVING})["running"])
        self.assertFalse(wallshow.showing(LIVING))
        server._wallshow({"show": "Ocean", "room": LIVING})
        self.assertEqual(server._wallshow({"action": "status", "room": LIVING})["show"], "ocean")

    def test_a_room_with_no_lamps_and_no_strip_has_no_shows_and_that_is_not_an_error(self) -> None:
        import server
        with mock.patch.object(strip, "layouts", return_value={}):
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


class TheBedroomPlaysTooTests(_Wall):
    """Chris, 2026-10-14: "make sure that the TV backlights for both TVs are
    just as smooth. Actually all lights are just as smooth as what we did for
    living room Govees." The bedroom had no shows. Its strip, light bars and
    bulb now play the same ones, and each room keeps its own show and speed."""

    BED = config.DEFAULT_ROOM
    BED_STRIP, BARS = "RGBIC TV Backlight", "Chris Light Bars"

    def test_the_bedroom_has_the_same_shows(self) -> None:
        out = wallshow.status(self.BED)
        self.assertEqual([w["name"] for w in out["shows"]], list(wallshow.SHOWS))
        self.assertIn(self.BED_STRIP, out["lights"])
        self.assertIn(self.BARS, out["lights"])
        self.assertEqual(wallshow.rooms()[0], LIVING, "a show asked for with no room still plays in the living room")

    def test_the_bedroom_strip_plays_a_colour_on_each_piece_and_comes_back(self) -> None:
        wallshow.start("ocean", room=self.BED)
        time.sleep(0.6)
        now = room(self.BED)
        self.assertEqual(now[self.BED_STRIP][3], 12, "the bedroom strip wears a colour on each of its pieces")
        self.assertNotEqual(now, self.bedroom)
        self.assertEqual(room(), self.before, "the living room is left alone")
        self.assertTrue(wallshow.stop(self.BED)["restored"])
        self.assertEqual(room(self.BED), self.bedroom)

    def test_each_room_has_its_own_show_and_speed(self) -> None:
        wallshow.start("ocean")
        wallshow.start("ember", room=self.BED)
        wallshow.set_speed(3, self.BED)
        self.assertEqual((wallshow.status()["show"], wallshow.status(self.BED)["show"]), ("ocean", "ember"))
        self.assertEqual((wallshow.speed(), wallshow.speed(self.BED)), (1.0, 3.0))
        wallshow.stop(self.BED)
        self.assertTrue(wallshow.status()["running"], "the living room plays on")

    def test_a_look_in_the_bedroom_ends_the_bedroom_show(self) -> None:
        wallshow.start("rose", room=self.BED)
        time.sleep(0.3)
        self.assertTrue(presets.apply("movie", room=self.BED)["ok"])
        self.assertFalse(wallshow.showing(self.BED))

    def test_bedroom_light_sync_ends_the_bedroom_show(self) -> None:
        import server
        wallshow.start("ocean", room=self.BED)
        time.sleep(0.2)
        server._strip_frame({"strips": {self.BED_STRIP: [[255, 0, 0]] * 12}})
        self.assertFalse(wallshow.showing(self.BED), "the one he pressed last wins")
        strip.SYNC.stop()


class ATapIsSeenAtOnceTests(_Wall):
    """Chris, 2026-10-14: "Focus on when I click an animation it starts
    immediately." """

    def test_a_strip_takes_a_frame_at_each_tick_of_a_lamp_bulb(self) -> None:
        self.assertAlmostEqual(wallshow.TICK_S, lampprog.TICK_S)
        self.assertLessEqual(wallshow.TICK_S, strip.MIN_GAP_S * 1.3, "and no faster than a strip takes")
        self.assertGreaterEqual(wallshow.TICK_S, strip.MIN_GAP_S)

    def test_a_show_comes_in_from_what_each_light_wore_not_from_black(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.saved = {STRIP: {"on": True, "brightness": 50, "color": {"r": 255, "g": 0, "b": 0}},
                     ARCH: {"on": False}}
        run.taken = {STRIP, ARCH}
        first = run._colour(0.5, 0.5, 0.0, time.time(), (STRIP, 0))
        self.assertEqual(tuple(round(ch, 3) for ch in first), (0.5, 0.0, 0.0), "the strip starts on its own red, at half")
        self.assertEqual(run._colour(0.5, 0.5, 0.0, time.time(), ARCH), (0.0, 0.0, 0.0), "a light that was off starts dark")
        half = run._colour(0.5, 0.5, wallshow.FADE_IN_S / 2, time.time(), (STRIP, 0))
        self.assertNotEqual(half, first, "and moves toward the picture at once")
        after = run._colour(0.5, 0.5, wallshow.FADE_IN_S, time.time(), (STRIP, 0))
        self.assertEqual(after, run.fn(0.5, 0.5, wallshow.FADE_IN_S))

    def test_a_white_comes_in_as_its_own_white(self) -> None:
        run = wallshow._Run(LIVING, "ocean", 60.0)
        run.saved = {STRIP: {"on": True, "brightness": 100, "colorTemInKelvin": 2700}}
        r, g, b = run._from(STRIP)
        self.assertGreater(r, b, "a warm white is more red than blue")


class TheLampsAreLinkedBeforeTheTapTests(_Wall):
    """The phone shows the shows, and the living room PC links the lamp
    bulbs then: a tap starts them in a second, not in six to ten."""

    def setUp(self) -> None:
        super().setUp()
        wallshow._ready_at.clear()
        self.addCleanup(wallshow._ready_at.clear)
        self.told = []
        door = mock.Mock()
        door.tell.side_effect = lambda bulbs=None, since=0: self.told.append(bulbs) or {"ok": True}
        self.door = door
        node = {"node": 4, "endpoint": 1}
        self.members = [{"light": {"name": "Left lamp top", "id": "1B:EA:68:EE:8F:18:90:C4"}, "name": "Left lamp top",
                         "fast": False, "matter": node, "point": (-0.5, 0.3)},
                        {"light": {"name": STRIP, "id": "S"}, "name": STRIP, "fast": True, "points": [(0.5, -0.03)]}]
        for p in (mock.patch.object(wallshow.lampble, "door", return_value=door),
                  mock.patch.object(wallshow, "cast", side_effect=lambda where: self.members)):
            p.start()
            self.addCleanup(p.stop)

    def wait_told(self) -> None:
        end = time.time() + 2
        while not self.told and time.time() < end:
            time.sleep(0.02)

    def test_the_lamp_bulbs_are_linked_and_sent_nothing_else(self) -> None:
        out = wallshow.ready(LIVING)
        self.wait_told()
        self.assertEqual(out["linking"], ["Left lamp top"])
        self.assertEqual(self.told, [{"68EE8F1890C6": ["fast"]}], "only a link: no colour, no program")

    def test_it_is_asked_once_a_minute_at_most(self) -> None:
        wallshow.ready(LIVING)
        self.wait_told()
        self.assertEqual(wallshow.ready(LIVING)["linking"], [])
        self.assertEqual(len(self.told), 1)

    def test_nothing_is_asked_while_a_show_plays(self) -> None:
        with mock.patch.object(wallshow, "showing", return_value=True):
            self.assertEqual(wallshow.ready(LIVING)["linking"], [])
        self.assertEqual(self.told, [])

    def test_the_phone_asks_through_the_route_and_a_question_starts_no_show(self) -> None:
        import server
        out = server._wallshow({"action": "ready", "room": LIVING})
        self.assertTrue(out["ok"])
        self.assertFalse(wallshow.showing(LIVING))
        self.assertTrue(server._wallshow({"action": "ready", "room": "bedroom"})["ok"])
