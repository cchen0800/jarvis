"""A look glides to its new colour instead of jumping.

Chris, 2026-10-28: make the lights feel premium, in both rooms. Every look,
every off and every hand-back after a show used to be a cut. Good setups fade
every change (Hue 0.4 s, Lutron 0.75 s up and 2.5 s down). A light on the
local Wi-Fi has no fade of its own, so homectl/fade.py sends it small steps.
A lamp bulb over Matter fades by itself: its level first, then its colour.
"""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import devmode, express, fade, keys, lan, lights, matter, presets, strip

IP = "192.0.2.43"
BULB = {"name": "Bedroom bulb", "ip": IP, "transport": "lan", "driver": "govee",
        "model": "H6008", "id": "AA:BB"}
NODE = {"node": 4, "endpoint": 1, "available": True}
LAMP = {"name": "Left lamp middle", "id": "88:B4", "model": "H600B", "transport": "cloud",
        "ip": None, "driver": "govee", "matter": NODE}


def _wait_for(name: str, timeout: float = 5.0) -> None:
    """Wait for every thread of this name to finish."""
    end = time.time() + timeout
    while time.time() < end:
        if not any(t.name == name and t.is_alive() for t in threading.enumerate()):
            return
        time.sleep(0.02)


class _Wire(unittest.TestCase):
    """Every packet to a light on the local Wi-Fi, kept instead of sent."""

    def setUp(self) -> None:
        self.sent: list[tuple[float, dict]] = []
        p = mock.patch.object(lan, "_send", side_effect=lambda ip, payload, repeat=2:
                              self.sent.append((time.time(), payload)))
        p.start()
        self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(fade, "RESUME_FILE", Path(tmp.name) / "fade_resume.json")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(lan, "status", return_value=None)
        self.status = p.start()
        self.addCleanup(p.stop)
        lan._last.pop(IP, None)

    def levels(self) -> list[int]:
        return [m["data"]["value"] for _, m in self.sent if m["cmd"] == "brightness"]

    def colours(self) -> list[dict]:
        return [m["data"] for _, m in self.sent if m["cmd"] == "colorwc"]

    def start_at(self, **look) -> None:
        lan._last[IP] = dict(look, at=time.time())


class ALightOnTheWifiGlidesTests(_Wire):

    def test_a_dim_down_is_many_small_steps_ending_on_the_look(self) -> None:
        self.start_at(on=True, brightness=80, kelvin=5000, rgb=None)
        fade.glide(BULB, brightness=20, kelvin=2700, seconds=1.0)
        _wait_for("fade-lan")
        levels = self.levels()
        self.assertGreaterEqual(len(levels), 8, "about ten steps a second")
        self.assertEqual(levels[-1], 20)
        steps = [lv for lv in levels[:-1]]
        self.assertEqual(steps, sorted(steps, reverse=True), "a dim-down only goes down")
        self.assertTrue(all(20 <= lv < 80 for lv in steps))
        whites = [c["colorTemInKelvin"] for c in self.colours()]
        self.assertEqual(whites[-1], 2700)
        self.assertTrue(all(c["colorTemInKelvin"] > 0 for c in self.colours()),
                        "two whites glide as whites, never as a mixed colour")

    def test_a_colour_glides_round_the_wheel_not_through_grey(self) -> None:
        self.start_at(on=True, brightness=60, rgb=(0, 60, 255), kelvin=None)
        fade.glide(BULB, rgb=(255, 150, 0), seconds=0.5)
        _wait_for("fade-lan")
        mids = [c["color"] for c in self.colours()[:-1]]
        self.assertGreater(len(mids), 3)
        spread = min(max(c.values()) - min(c.values()) for c in mids)
        self.assertGreater(spread, 60, "a step in the middle went grey")
        self.assertEqual(self.colours()[-1]["color"], {"r": 255, "g": 150, "b": 0})

    def test_any_newer_command_stops_the_glide(self) -> None:
        self.start_at(on=True, brightness=90, kelvin=4000, rgb=None)
        fade.glide(BULB, brightness=10, seconds=1.0)
        time.sleep(0.25)
        lan.brightness(IP, 50)
        stamp = time.time()
        _wait_for("fade-lan")
        after = [m for t, m in self.sent if t > stamp + 0.01]
        self.assertEqual(after, [], "the glide went on after a newer command")

    def test_a_glide_off_ends_dark_and_keeps_the_level(self) -> None:
        self.start_at(on=True, brightness=55, kelvin=2700, rgb=None)
        fade.glide(BULB, on=False, seconds=0.4)
        _wait_for("fade-lan")
        self.assertEqual(self.sent[-1][1], {"cmd": "turn", "data": {"value": 0}})
        self.assertEqual(self.levels()[-1], 1)
        self.assertEqual(fade.resume_level("Bedroom bulb"), 55)

    def test_an_on_with_no_level_brings_the_old_level_back(self) -> None:
        """A light that glided off sits at its lowest level. "On" alone would
        light it at 1 %."""
        fade.remember("Bedroom bulb", 55)
        with mock.patch.object(devmode, "faking", return_value=True), \
                mock.patch.object(devmode, "apply_light", return_value={"ok": True}) as fake:
            lights.apply(BULB, on=True)
        self.assertEqual(fake.call_args.kwargs["brightness"], 55)
        self.assertIsNone(fade.resume_level("Bedroom bulb"))

    def test_a_dark_light_comes_on_in_its_new_colour(self) -> None:
        """Never its old colour first: it lights at its lowest level in the new one."""
        self.start_at(on=False, brightness=70, rgb=(0, 0, 255), kelvin=None)
        fade.glide(BULB, on=True, brightness=60, rgb=(255, 120, 40), seconds=0.4)
        _wait_for("fade-lan")
        cmds = [m["cmd"] for _, m in self.sent]
        on_at = cmds.index("turn")
        self.assertEqual(self.sent[0][1], {"cmd": "brightness", "data": {"value": 1}})
        before = [m["data"]["color"] for _, m in self.sent[:on_at] if m["cmd"] == "colorwc"]
        self.assertEqual(before, [{"r": 255, "g": 120, "b": 40}])
        self.assertEqual(self.levels()[-1], 60)

    def test_with_nothing_known_it_asks_the_light_then_jumps_if_no_answer(self) -> None:
        fade.glide(BULB, brightness=40, seconds=0.3)
        _wait_for("fade-lan")
        self.status.assert_called_once_with(IP)
        self.assertEqual(self.levels(), [40])

    def test_apply_glides_when_asked_and_answers_at_once(self) -> None:
        self.start_at(on=True, brightness=80, kelvin=5000, rgb=None)
        with mock.patch.object(devmode, "faking", return_value=False):
            began = time.time()
            got = lights.apply(BULB, on=True, brightness=30, color_temp=2700, fade_s=0.5)
            took = time.time() - began
        _wait_for("fade-lan")
        self.assertLess(took, 0.2)
        self.assertEqual((got["ok"], got["via"], got["fade_s"]), (True, "lan", 0.5))
        self.assertEqual(self.levels()[-1], 30)


class ALampBulbFadesByItselfTests(unittest.TestCase):

    def setUp(self) -> None:
        self.calls: list[tuple[float, str, tuple, dict]] = []
        for attr in ("turn", "brightness", "color", "color_temp", "color_hs"):
            p = mock.patch.object(matter, attr, side_effect=self._log(attr))
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(matter, "state", return_value={"on": True, "brightness": 64})
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(devmode, "faking", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(fade, "RESUME_FILE", Path(tmp.name) / "fade_resume.json")
        p.start()
        self.addCleanup(p.stop)

    def _log(self, name: str):
        def send(*a, **k):
            self.calls.append((time.time(), name, a, k))
            return True
        return send

    def test_the_level_fades_then_the_colour_follows_once_it_has_landed(self) -> None:
        began = time.time()
        got = lights.apply(LAMP, on=True, brightness=40, color="ff0000", fade_s=1.0)
        self.assertEqual([c[1] for c in self.calls], ["brightness"], "the colour waits for the level")
        self.assertEqual(self.calls[0][3].get("fade_s"), fade.MATTER_MAX_S)
        self.assertTrue(got["ok"])
        _wait_for("fade-matter")
        self.assertEqual([c[1] for c in self.calls], ["brightness", "color"])
        colour = self.calls[1]
        self.assertEqual(colour[2], (NODE, 255, 0, 0))
        self.assertEqual(colour[3].get("fade_s"), fade.MATTER_MAX_S)
        self.assertGreaterEqual(colour[0] - began, fade.MATTER_MAX_S + matter.GAP_S - 0.05)

    def test_a_newer_change_cancels_the_colour_still_to_come(self) -> None:
        lights.apply(LAMP, on=True, brightness=40, color="ff0000", fade_s=1.0)
        lights.apply(LAMP, brightness=70)
        _wait_for("fade-matter")
        self.assertNotIn("color", [c[1] for c in self.calls])

    def test_a_short_fade_stays_short_and_a_long_one_keeps_its_length(self) -> None:
        lights.apply(LAMP, brightness=40, fade_s=2.5)
        lights.apply(LAMP, brightness=10, fade_s=60.0)
        self.assertEqual([c[3].get("fade_s") for c in self.calls], [fade.MATTER_MAX_S, 60.0])

    def test_off_fades_the_level_down_then_switches_off(self) -> None:
        with mock.patch.object(fade, "MATTER_MAX_S", 0.2):
            lights.apply(LAMP, on=False, fade_s=2.5)
            _wait_for("fade-matter")
        names = [(c[1], c[2][1:], c[3].get("fade_s")) for c in self.calls]
        self.assertEqual(names, [("brightness", (1,), 0.2), ("turn", (False,), None)])
        self.assertEqual(fade.resume_level(LAMP["name"]), 64)

    def test_a_show_taking_the_bulb_cancels_the_colour_still_to_come(self) -> None:
        lights.apply(LAMP, on=True, brightness=40, color="00ff00", fade_s=1.0)
        fade.cancel([LAMP["name"]])
        _wait_for("fade-matter")
        self.assertNotIn("color", [c[1] for c in self.calls])


class EachKindOfChangeHasItsLengthTests(unittest.TestCase):

    def test_a_look_he_picks_is_a_cut(self) -> None:
        # Chris, 2026-12-18: "lights instant".
        self.assertEqual(presets._fades(), (fade.LOOK_S, fade.OFF_S))
        self.assertEqual((fade.LOOK_S, fade.OFF_S), (0.0, 0.0))
        self.assertEqual(presets._glide({"on": True, "brightness": 40}, presets._fades()), {})
        self.assertEqual(presets._glide({"on": False}, presets._fades()), {})

    def test_the_clocks_looks_glide_for_a_minute(self) -> None:
        self.assertEqual(presets._fades(chosen=False), (fade.CLOCK_S, fade.CLOCK_S))

    def test_each_light_in_a_look_gets_the_length_for_what_it_does(self) -> None:
        plan = [({"name": "Bedroom bulb"}, {"on": True, "brightness": 55, "color_temp": 2700}),
                ({"name": "TV strip"}, {"on": False})]
        with mock.patch.object(lights, "apply", return_value={"ok": True}) as apply, \
                mock.patch.object(lights, "claim"), mock.patch.object(lights, "power_lamps", return_value=False):
            presets._set("bedroom", plan, (0.4, 1.0))
        got = {c.args[0]["name"]: c.kwargs.get("fade_s") for c in apply.call_args_list}
        self.assertEqual(got, {"Bedroom bulb": 0.4, "TV strip": 1.0})

    def test_good_night_dims_for_fifteen_minutes_and_the_night_tile_does_not(self) -> None:
        looks = [{"name": "night", "label": "Night", "desc": ""}]
        with mock.patch.object(presets, "all_presets", return_value=looks), \
                mock.patch.object(presets, "apply", return_value={"ok": True}) as apply:
            keys.press("x")
            keys.press("night")
        self.assertEqual(apply.call_args_list[0].kwargs.get("fade_s"), fade.GOODNIGHT_S)
        self.assertNotIn("fade_s", apply.call_args_list[1].kwargs)

    def test_a_hand_back_glides(self) -> None:
        saved = {"Bedroom bulb": {"reachable": True, "on": True, "brightness": 40,
                                  "color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": 2700}}
        with mock.patch.object(lights, "set_light", return_value={"ok": True}) as set_light, \
                mock.patch.object(lights, "claimed_at", return_value=0.0):
            express._restore(saved)
        self.assertEqual(set_light.call_args.kwargs.get("fade_s"), fade.HANDBACK_S)


class AllOffGlidesLikeALookTests(unittest.TestCase):

    def test_all_off_and_all_on_glide_and_a_tap_on_one_light_does_not(self) -> None:
        import server
        self.assertEqual(server._all_fade({"name": "all", "on": False}), fade.OFF_S)
        self.assertEqual(server._all_fade({"name": "all", "on": True}), fade.LOOK_S)
        self.assertIsNone(server._all_fade({"name": "Bedroom bulb", "on": False}))
        self.assertIsNone(server._all_fade({"name": "all", "on": True, "brightness": 40}))
        self.assertIsNone(server._all_fade({"name": "all", "color": "red"}))


class AWhiteComesBackAsAWhiteTests(unittest.TestCase):

    def test_the_bars_white_is_put_back_as_a_white_not_a_mixed_colour(self) -> None:
        """The light bars report 255,255,255 beside 5000 K in their white mode.
        Put back as a colour, they came back a bluish mixed white after every
        show. Seen on the real bars, 2026-10-28."""
        saved = {"Chris Light Bars": {"reachable": True, "transport": "lan", "on": True, "brightness": 85,
                                      "color": {"r": 255, "g": 255, "b": 255}, "colorTemInKelvin": 5000}}
        with mock.patch.object(lights, "set_light", return_value={"ok": True}) as set_light, \
                mock.patch.object(lights, "claimed_at", return_value=0.0):
            express._restore(saved)
        self.assertEqual(set_light.call_args.kwargs.get("color_temp"), 5000)
        self.assertNotIn("color", set_light.call_args.kwargs)

    def test_a_colour_with_no_white_is_still_a_colour(self) -> None:
        saved = {"Chris Light Bars": {"reachable": True, "transport": "lan", "on": True, "brightness": 60,
                                      "color": {"r": 255, "g": 120, "b": 40}, "colorTemInKelvin": 0}}
        with mock.patch.object(lights, "set_light", return_value={"ok": True}) as set_light, \
                mock.patch.object(lights, "claimed_at", return_value=0.0):
            express._restore(saved)
        self.assertEqual(set_light.call_args.kwargs.get("color"), "255,120,40")


class AStreamEndsSoftlyTests(_Wire):

    def test_the_last_picture_glides_to_the_look_then_the_stream_ends(self) -> None:
        cols = [(0, 0, 255)] * 4
        look = {"on": True, "brightness": 40, "color": {"r": 255, "g": 140, "b": 40}}
        with mock.patch.object(strip, "frame") as frame, mock.patch.object(strip, "end") as end:
            self.assertTrue(strip.glide_out(IP, cols, look, seconds=0.3))
        pictures = [c.args[1] for c in frame.call_args_list]
        self.assertGreater(len(pictures), 3)
        self.assertEqual(pictures[-1], [(255, 140, 40)] * 4)
        self.assertNotEqual(pictures[0], cols)
        end.assert_called_once_with(IP)

    def test_a_strip_that_was_off_glides_to_black_and_is_off_before_the_end(self) -> None:
        with mock.patch.object(strip, "frame") as frame, mock.patch.object(strip, "end") as end:
            strip.glide_out(IP, [(200, 0, 100)] * 2, {"on": False}, seconds=0.2)
        self.assertEqual(frame.call_args_list[-1].args[1], [(0, 0, 0)] * 2)
        self.assertIn({"cmd": "turn", "data": {"value": 0}}, [m for _, m in self.sent])
        end.assert_called_once_with(IP)

    def test_a_newer_stream_keeps_the_strip_and_gets_no_end(self) -> None:
        look = {"on": True, "brightness": 40, "color": {"r": 255, "g": 0, "b": 0}}
        with mock.patch.object(strip, "frame"), mock.patch.object(strip, "end") as end:
            th = threading.Thread(target=strip.glide_out, args=(IP, [(0, 0, 255)], look, 0.5))
            th.start()
            time.sleep(0.15)
            strip.begin(IP)
            th.join(2)
        end.assert_not_called()


if __name__ == "__main__":
    unittest.main()
