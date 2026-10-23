"""Six bulbs in two floor lamps, read as two lamps.

Chris, 2026-10-09: "I just bought 6 of these Govee lights for the two living
room lamps by the TV." To the Govee account they are six lights. To Chris
they are a left lamp and a right lamp, three bulbs in each, so a name means
the lamp: "Left lamp" is its three bulbs and "the lamps" is all six.

One lamp is on the TP-Link plug. The plug was that lamp's switch while it
held plain bulbs. With smart bulbs in it the plug is their power, so nothing
switches it off but a press on the plug itself, and lighting a lamp switches
it back on.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, lamps, lights, presets

LIVING = config.LIVING_ROOM
LEFT = ["Left lamp top", "Left lamp middle", "Left lamp bottom"]
RIGHT = ["Right lamp top", "Right lamp middle", "Right lamp bottom"]
PLUG = "Living room ikea lamp"


def room(names=None) -> dict:
    return {d["name"]: (d["on"], d["brightness"], tuple(d["rgb"]))
            for d in devmode.snapshot()["lights"]
            if d["name"] in (names or LEFT + RIGHT)}


class _DarkRoom(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        lights._power_seen_on = lights._power_on_at = 0.0


class TwoLampsOfThreeTests(_DarkRoom):

    def test_the_six_bulbs_are_in_the_living_room_and_say_their_lamp(self) -> None:
        living = {d["name"]: d for d in lights.inventory(room=LIVING)}
        self.assertEqual([living[n]["group"] for n in LEFT + RIGHT],
                         ["Left lamp"] * 3 + ["Right lamp"] * 3)
        self.assertNotIn("group", living["Living room lamp"])
        self.assertFalse({d["name"] for d in lights.inventory()} & set(LEFT + RIGHT),
                         "the bedroom's lights are the bedroom's")

    def test_a_lamps_name_means_its_three_bulbs(self) -> None:
        out = lights.set_light("Left lamp", room=LIVING, strict=True,
                               on=True, brightness=40, color="ff0000")
        self.assertTrue(out["ok"])
        self.assertEqual(sorted(r["light"] for r in out["results"]), sorted(LEFT))
        self.assertEqual(set(room(LEFT).values()), {(True, 40, (255, 0, 0))})
        self.assertTrue(all(not on for on, *_ in room(RIGHT).values()))

    def test_the_lamps_means_all_six(self) -> None:
        lights.set_light("the lamps", room=LIVING, on=True, brightness=30)
        self.assertTrue(all(on for on, *_ in room().values()))

    def test_said_from_the_bedroom_it_is_still_found(self) -> None:
        lights.set_light("right lamp", on=True, brightness=55)
        self.assertEqual({b for _, b, _ in room(RIGHT).values()}, {55})

    def test_a_caller_confined_to_the_bedroom_cannot_reach_it(self) -> None:
        with self.assertRaises(ValueError):
            lights.set_light("Left lamp", room="bedroom", strict=True, on=True)
        self.assertTrue(all(not on for on, *_ in room().values()))

    def test_all_but_a_lamp_spares_its_three_bulbs(self) -> None:
        lights.set_light("all", room=LIVING, on=True, brightness=50)
        lights.set_light("all", room=LIVING, on=False, keep="Left lamp")
        self.assertTrue(all(on for on, *_ in room(LEFT).values()))
        self.assertTrue(all(not on for on, *_ in room(RIGHT).values()))

    def test_the_room_readout_carries_the_lamp(self) -> None:
        rows = {r["name"]: r for r in lights.snapshot(room=LIVING)}
        self.assertEqual(rows["Right lamp bottom"]["group"], "Right lamp")

    def test_each_bulb_has_a_place_on_the_wall(self) -> None:
        left, right = lamps.point("Left lamp top"), lamps.point("Right lamp top")
        self.assertLess(left[0], 0, "the left lamp stands left of the TV")
        self.assertGreater(right[0], 1, "and the right lamp right of it")
        self.assertLess(lamps.point("Left lamp top")[1], lamps.point("Left lamp bottom")[1])
        self.assertIsNone(lamps.point("Living room lamp"))

    def test_a_bulb_with_an_id_in_the_file_is_known_by_the_id(self) -> None:
        """Six bulbs added in one sitting arrive under the app's own names."""
        lamp = {"name": "Left lamp", "room": LIVING, "x": -0.5,
                "bulbs": [{"name": "Left lamp top", "y": 0.3, "device": "aa:bb:cc:dd:ee:ff:00:11"}]}
        with mock.patch.dict(config.DEVICE_NAMES), mock.patch.dict(config.ROOMS):
            config._place_lamps([lamp])
            rows = config.own_devices([{"deviceName": "Smart LED Bulb", "model": "H600B",
                                        "device": "AA:BB:CC:DD:EE:FF:00:11"}])
        self.assertEqual(rows[0]["deviceName"], "Left lamp top")

    def test_the_file_and_the_rooms_agree(self) -> None:
        self.assertEqual([b["name"] for b in lamps.bulbs()], LEFT + RIGHT)
        self.assertTrue(all(config.room_of(b["name"]) == LIVING for b in lamps.bulbs()))
        # tools/lamps_setup.py writes a bulb's id once Chris has said where
        # the bulb is. No two places hold one bulb, and each id names its place.
        ids = [b["device"] for b in lamps.bulbs() if b["device"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(lamps.placed(), len(ids) == 6)
        for b in lamps.bulbs():
            if b["device"]:
                self.assertEqual(config.DEVICE_NAMES[b["device"].upper()], b["name"])


class ALampWearsAGradientTests(_DarkRoom):
    """One command gives a lamp a gradient: its bulbs from top to bottom."""

    def test_three_colours_go_to_the_three_bulbs_top_to_bottom(self) -> None:
        out = lights.set_gradient("Left lamp", ["ff0000", "00ff00", "0000ff"], room=LIVING, strict=True, brightness=60)
        self.assertTrue(out["ok"])
        self.assertEqual([room(LEFT)[n] for n in LEFT],
                         [(True, 60, (255, 0, 0)), (True, 60, (0, 255, 0)), (True, 60, (0, 0, 255))])
        self.assertTrue(all(not on for on, *_ in room(RIGHT).values()), "the other lamp is left alone")

    def test_two_colours_put_their_mix_in_the_middle(self) -> None:
        lights.set_gradient("Right lamp", ["ff0000", "0000ff"], room=LIVING)
        self.assertEqual([room(RIGHT)[n][2] for n in RIGHT], [(255, 0, 0), (128, 0, 128), (0, 0, 255)])

    def test_the_lamps_wear_the_same_gradient(self) -> None:
        lights.set_gradient("the lamps", ["ffae54", "ff7a2e", "ff4a1e"], room=LIVING)
        self.assertEqual([room(LEFT)[n][2] for n in LEFT], [room(RIGHT)[n][2] for n in RIGHT])
        self.assertEqual(len({room(LEFT)[n][2] for n in LEFT}), 3)

    def test_the_level_stays_when_none_is_given(self) -> None:
        lights.set_light("Left lamp", room=LIVING, on=True, brightness=33)
        lights.set_gradient("Left lamp", ["ff0000", "0000ff"], room=LIVING)
        self.assertEqual({room(LEFT)[n][1] for n in LEFT}, {33})

    def test_each_bulb_is_his_from_then_on(self) -> None:
        lights.set_gradient("Left lamp", ["ff0000", "0000ff"], room=LIVING)
        self.assertEqual(lights.claimed_look("Left lamp bottom"), {"on": True, "color": "0000ff"})

    def test_a_light_that_is_no_lamp_is_refused(self) -> None:
        out = lights.set_gradient("Living room lamp", ["ff0000"], room=LIVING, strict=True)
        self.assertFalse(out["ok"])

    def test_the_phones_set_route_takes_a_gradient(self) -> None:
        import server
        out = server.ROUTES["POST"]["/set"]({}, {"name": "the lamps", "room": LIVING, "strict": True,
                                                 "gradient": ["3cf0d2", "1e9bff", "2a3cff"]})
        self.assertTrue(out["ok"])
        self.assertEqual(room(LEFT)["Left lamp top"][2], (60, 240, 210))


class ThePhonesLampControlsTests(unittest.TestCase):
    """web/remote.js: the gradient tiles, both lamps as one row, and a light
    that follows a finger when the Mini reaches it directly."""

    def setUp(self) -> None:
        self.js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.html = (config.APP_DIR / "web" / "remote.html").read_text()

    def test_no_two_functions_of_the_page_share_a_name(self) -> None:
        """On 2026-10-10 a new `settle` for the lights took the place of the
        `settle` that shows and hides a tab. The later one wins with no
        error, so no tab opened, and each tab press sent a light command."""
        import re
        from collections import Counter
        names = re.findall(r"^  (?:async )?function ([A-Za-z_$][\w$]*)", self.js, re.M)
        names += re.findall(r"^  (?:const|let) ([A-Za-z_$][\w$]*)", self.js, re.M)
        self.assertGreater(len(names), 300)
        self.assertEqual([n for n, count in Counter(names).items() if count > 1], [])

    def test_every_gradient_on_the_phone_is_two_neighbouring_colours_over_a_white_foot(self) -> None:
        """Chris, 2026-10-10: "start with white at the bottom or a light
        natural lightbulb color and then continue with the gradients at the
        top." A tile's stops run from the top bulb to the bottom one."""
        import colorsys
        import re
        block = self.js[self.js.index("const GRADIENTS = ["):]
        block = block[:block.index("];")]
        self.assertEqual(block.count("label:"), 8)
        found = re.findall(r"label: '(\w+)', stops: \['(\w{6})', '(\w{6})', '(\d{4})k'\]", block)
        self.assertEqual(len(found), 8, "every tile ends in a white")

        def hue(code: str) -> float:
            r, g, b = (int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))
            return colorsys.rgb_to_hsv(r, g, b)[0] * 360

        for label, top, middle, foot in found:
            self.assertLessEqual(abs((hue(middle) - hue(top) + 180) % 360 - 180), 50, label)
            self.assertLessEqual(int(foot), 3000, f"{label}: the white of a light bulb")

    def test_a_white_stop_sets_the_bulb_as_a_white(self) -> None:
        out = lights.set_gradient("the lamps", ["1e5bff", "5cc8ff", "2700k"], room=LIVING, strict=True)
        self.assertTrue(out["ok"])
        state = {d["name"]: d for d in devmode.snapshot()["lights"]}
        for lamp in ("Left lamp", "Right lamp"):
            self.assertEqual(state[f"{lamp} bottom"]["kelvin"], 2700, "the bulb's own white, not a mix of colours")
            self.assertIsNone(state[f"{lamp} middle"]["kelvin"])
            self.assertEqual(tuple(state[f"{lamp} top"]["rgb"]), (0x1e, 0x5b, 0xff))
        self.assertEqual(lights.claimed_look("Left lamp bottom"), {"on": True, "color_temp": 2700})
        # Two stops on three bulbs: the middle bulb is the mix, in colour.
        lights.set_gradient("Left lamp", ["ff0000", "2700k"], room=LIVING)
        state = {d["name"]: d for d in devmode.snapshot()["lights"]}
        self.assertIsNone(state["Left lamp middle"]["kelvin"])
        self.assertEqual(state["Left lamp bottom"]["kelvin"], 2700)

    def test_the_lamps_have_a_screen_of_their_own(self) -> None:
        """Chris, 2026-10-10: "make a whole custom screen for the controls of
        the two light bars". The screen is a dialog with a picture of both
        lamps, two rows that pick, and a control for each thing a bulb does."""
        for mark in ('<dialog id="lamps"', 'id="open-lamps"', 'id="lamps-stage"', 'id="lamps-which"', 'id="lamps-part"',
                     'id="lamps-power"', 'id="lamps-bright"', 'id="lamps-pad"', 'id="lamps-warmth"', 'id="lamps-grads"'):
            self.assertIn(mark, self.html)
        for part in ('data-part="all"', 'data-part="0"', 'data-part="1"', 'data-part="2"'):
            self.assertIn(part, self.html)
        # One name for each thing that can be picked, so a drag is one request.
        self.assertIn("'the lamps'", self.js)
        self.assertIn("'lamp ' + PARTS[Number(lp.part)]", self.js)
        css = (config.APP_DIR / "web" / "remote.css").read_text()
        self.assertIn(".lp-scroll > * { flex: none; }", css, "a column that scrolls would squeeze the controls flat")
        # Every style of the screen has a name of its own. On 2026-10-10 its
        # colour pad was first named "pad", the TV touchpad's name, and the
        # touchpad took the colour pad's size and rainbow.
        import re
        screen = self.html[self.html.index('<dialog id="lamps"'):]
        screen = screen[:screen.index("</dialog>")]
        shared = {"pill", "ic", "s20", "bold", "note", "seg", "sub", "track", "warmth", "gradients", "fill", "knob"}
        for name in {c for found in re.findall(r'class="([^"]+)"', screen) for c in found.split()} - shared:
            self.assertTrue(name == "lamps" or name.startswith("lp-"), f"{name}: a style of the Lamps screen starts with lp-")

    def test_the_page_has_the_gradients_and_both_bars(self) -> None:
        for mark in ('id="gradients"', 'id="hue"', 'id="warmth"'):
            self.assertIn(mark, self.html)
        self.assertIn("gradient: g.stops", self.js, "one request sets a lamp's gradient")
        self.assertIn("name: 'the lamps'", self.js, "both lamps are one row")

    def test_a_light_the_mini_reaches_directly_says_so(self) -> None:
        """Only such a light is sent changes while a finger drags."""
        devmode.reset()
        rows = {r["name"]: r for r in lights.snapshot(room=LIVING)}
        self.assertTrue(rows["Left lamp top"]["local"])
        self.assertIn("if (!l.local) return;", self.js)


class ThePlugIsTheLampsPowerTests(_DarkRoom):

    def setUp(self) -> None:
        super().setUp()
        lights.set_light("all", room=LIVING, on=True, brightness=50)
        lights._power_seen_on = lights._power_on_at = 0.0

    def plug(self) -> bool:
        return devmode._LIGHTS[PLUG]["on"]

    def test_all_off_leaves_the_plug_on(self) -> None:
        out = lights.set_light("all", room=LIVING, on=False)
        self.assertTrue(out["ok"])
        self.assertTrue(self.plug(), "the bulbs keep their power")
        self.assertTrue(all(not on for on, *_ in room().values()), "and are off")

    def test_the_floor_lamp_off_means_its_bulbs_not_its_power(self) -> None:
        # "the floor lamp" named the plug, so a spoken or MCP "turn off the
        # floor lamp" cut the bulbs off the Wi-Fi (2026-10-21 audit).
        for words in ("floor lamp", "the floor lamp"):
            lights.set_light("all", room=LIVING, on=True, brightness=50)
            out = lights.set_light(words, room=LIVING, on=False)
            self.assertTrue(out["ok"], words)
            self.assertTrue(self.plug(), words)
            self.assertTrue(all(not on for on, *_ in room().values()), words)

    def test_a_press_on_the_plug_itself_switches_it(self) -> None:
        lights.set_light(PLUG, room=LIVING, strict=True, on=False)
        self.assertFalse(self.plug())

    def test_a_look_that_says_off_for_the_plug_leaves_it_on(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with mock.patch.object(presets, "STORE", Path(folder.name) / "presets.json"):
            presets.apply("movie", room=LIVING)
        self.assertTrue(self.plug())
        self.assertTrue(all(not on for on, *_ in room().values()), "Movie has the lamps off")

    def test_lighting_a_lamp_switches_the_plug_back_on(self) -> None:
        lights.set_light(PLUG, room=LIVING, on=False)
        with mock.patch.object(lights, "BULB_WAKE_S", 0.05), \
                mock.patch.object(lights, "apply", wraps=lights.apply) as apply:
            out = lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
            time.sleep(0.4)
        self.assertTrue(self.plug())
        self.assertEqual(out["note"], lights.LAMPS_WAKING)
        sent = [c.args[0]["name"] for c in apply.call_args_list if c.args[0]["name"] in LEFT]
        self.assertEqual(len(sent), 6, "each bulb gets its look again once it has had time to wake")

    def test_a_bulb_set_again_in_the_meantime_keeps_the_newer_look(self) -> None:
        lights.set_light(PLUG, room=LIVING, on=False)
        with mock.patch.object(lights, "BULB_WAKE_S", 0.3):
            lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
            lights.set_light("Left lamp top", room=LIVING, on=True, brightness=9)
            time.sleep(0.7)
        self.assertEqual(room(LEFT)["Left lamp top"][1], 9)
        self.assertEqual(room(LEFT)["Left lamp middle"][1], 60)

    def test_a_command_that_asks_for_nothing_leaves_the_room_as_it_is(self) -> None:
        lights.set_light("Left lamp", room=LIVING, on=True, brightness=40, color="ff0000")
        lights.set_light(PLUG, room=LIVING, on=False)
        wore, at = lights.claimed_look("Left lamp top"), lights.claimed_at("Left lamp top")
        out = lights.set_light("all", room=LIVING, strict=True)
        self.assertFalse(out["ok"])
        self.assertEqual(lights.claimed_look("Left lamp top"), wore)
        self.assertEqual(lights.claimed_at("Left lamp top"), at)
        self.assertFalse(self.plug(), "and it does not switch the lamps' power on")

    def test_one_place_in_both_lamps_has_a_name(self) -> None:
        """The phone's Lamps screen sets "the top bulbs" with one request."""
        self.assertEqual(lamps.members("lamp top"), ["Left lamp top", "Right lamp top"])
        self.assertEqual(lamps.members("lamp bottom", LIVING), ["Left lamp bottom", "Right lamp bottom"])
        self.assertEqual(lamps.members("lamp top", config.DEFAULT_ROOM), [], "no lamp stands in the bedroom")
        lights.set_light("the lamps", room=LIVING, on=True, brightness=60, color="ff0000")
        out = lights.set_light("lamp middle", room=LIVING, strict=True, on=True, brightness=33, color="00ff00")
        self.assertTrue(out["ok"])
        now = room(LEFT + RIGHT)
        self.assertEqual({n: now[n][1] for n in now}, {"Left lamp top": 60, "Left lamp middle": 33, "Left lamp bottom": 60,
                                                        "Right lamp top": 60, "Right lamp middle": 33, "Right lamp bottom": 60})

    def test_a_room_that_was_reset_is_not_sent_the_old_look(self) -> None:
        """The second send waits 8 seconds. On 2026-10-10 one left by an
        earlier test landed in the next test's room and failed its check."""
        lights.set_light(PLUG, room=LIVING, on=False)
        with mock.patch.object(lights, "BULB_WAKE_S", 0.3):
            lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
            devmode.reset()
            time.sleep(0.7)
        self.assertFalse(any(on for on, *_ in room(LEFT).values()), "the reset room stays dark")

    def test_every_command_while_the_bulbs_wake_hears_that_they_wake(self) -> None:
        """2026-10-21 audit: only the command that switched the plug on was
        told. One a second later trusted the plug, sent its look once, and
        the look reached bulbs still coming back on the Wi-Fi."""
        lights.set_light(PLUG, room=LIVING, on=False)
        with mock.patch.object(lights, "BULB_WAKE_S", 0.6):
            first = lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
            second = lights.set_light("Right lamp", room=LIVING, on=True, brightness=60)
            time.sleep(0.9)
            third = lights.set_light("Right lamp", room=LIVING, on=True, brightness=40)
        self.assertEqual(first.get("note"), lights.LAMPS_WAKING)
        self.assertEqual(second.get("note"), lights.LAMPS_WAKING, "the second is sent again too")
        self.assertNotIn("note", third, "once they are awake the plug is trusted")

    def test_a_plug_switched_off_is_asked_again(self) -> None:
        """2026-10-21 audit: a plug seen on was trusted for 30 seconds, even
        after a press switched it off. A lamp command in that time went to
        bulbs with no power."""
        lights.set_light("Left lamp", room=LIVING, on=True, brightness=50)     # the plug is seen on
        lights.set_light(PLUG, room=LIVING, strict=True, on=False)
        with mock.patch.object(lights, "BULB_WAKE_S", 0.05):
            out = lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
            time.sleep(0.3)
        self.assertTrue(self.plug(), "switched back on, not trusted as on")
        self.assertEqual(out.get("note"), lights.LAMPS_WAKING)

    def test_a_plug_that_does_not_answer_does_not_hold_the_lamp_up(self) -> None:
        def silent(name, room=None):
            time.sleep(3)
            return {}
        with mock.patch.object(lights, "get_state", side_effect=silent):
            began = time.time()
            out = lights.set_light("Left lamp", room=LIVING, on=True, brightness=60)
        self.assertLess(time.time() - began, 2.0)
        self.assertTrue(out["ok"])
        self.assertNotIn("note", out)

    def test_before_the_bulbs_are_in_the_plug_is_the_lamps_switch(self) -> None:
        """A room with no lamp bulbs: the day before, and any day they are out."""
        with mock.patch.object(lamps, "lamp_of", return_value=None):
            lights.set_light("all", room=LIVING, on=False)
        self.assertFalse(self.plug())


class WhichBulbIsWhereTests(unittest.TestCase):
    """tools/lamps_setup.py: each bulb is lit its own colour, and the colours
    seen in each place are written down as that place's bulb."""

    def setUp(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "lamps_setup", config.APP_DIR / "tools" / "lamps_setup.py")
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)
        self.account = [{"deviceName": f"Smart LED Bulb {i}", "model": "H600B",
                         "device": f"0{i}:AA:BB:CC:DD:EE:FF:00"} for i in (3, 1, 2, 6, 5, 4)]
        self.account.append({"deviceName": "Bedroom bulb", "model": "H6008", "device": "6B:E5"})
        self.account.append({"deviceName": "Bedroom bulb", "model": "H600B", "device": "00:00"})

    def test_only_the_new_bulbs_are_lit_and_always_in_the_same_order(self) -> None:
        found = self.tool.candidates(self.account, "H600B")
        self.assertEqual([r["device"][:2] for r in found], ["01", "02", "03", "04", "05", "06"],
                         "a light that has another room's name is left alone")
        self.assertEqual([word for _, word, _ in self.tool.painted(found)],
                         ["red", "yellow", "green", "cyan", "blue", "magenta"])

    def test_the_colours_seen_place_each_bulb(self) -> None:
        found = self.tool.candidates(self.account, "H600B")
        placed = self.tool.place(found, "red green blue, yellow cyan magenta")
        self.assertEqual(placed["Left lamp top"][:2], "01")
        self.assertEqual(placed["Left lamp bottom"][:2], "05")
        self.assertEqual(placed["Right lamp top"][:2], "02")

    def test_a_bulb_that_did_not_light_is_dark_and_keeps_its_place_empty(self) -> None:
        """2026-10-10: two of the six were off the Wi-Fi on the first evening."""
        found = self.tool.candidates(self.account, "H600B")
        placed = self.tool.place(found, "red dark green, cyan magenta dark")
        self.assertEqual(sorted(placed), ["Left lamp bottom", "Left lamp top", "Right lamp middle", "Right lamp top"])
        self.assertEqual(placed["Right lamp middle"][:2], "06")

    def test_one_dark_bulb_can_only_be_the_one_that_is_left(self) -> None:
        found = self.tool.candidates(self.account, "H600B")
        placed = self.tool.place(found, "red yellow green, cyan dark magenta")
        self.assertEqual(placed["Right lamp middle"][:2], "05", "blue was the colour nobody saw")

    def test_a_wrong_answer_is_refused(self) -> None:
        found = self.tool.candidates(self.account, "H600B")
        for seen in ("red green blue", "red red blue yellow cyan magenta",
                     "red green blue yellow cyan purple"):
            with self.assertRaises(ValueError):
                self.tool.place(found, seen)

    def test_the_ids_are_written_into_the_file_and_nothing_else_moves(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        copy = Path(folder.name) / "lamps.json"
        shutil.copy(config.LAMPS_FILE, copy)
        found = self.tool.candidates(self.account, "H600B")
        with mock.patch.object(config, "LAMPS_FILE", copy):
            self.tool.write(self.tool.place(found, "red green blue, yellow cyan magenta"))
        before, after = json.loads(config.LAMPS_FILE.read_text()), json.loads(copy.read_text())
        self.assertEqual(after["lamps"][1]["bulbs"][2]["device"], "06:AA:BB:CC:DD:EE:FF:00")
        for found in (before, after):
            for lamp in found["lamps"]:
                for bulb in lamp["bulbs"]:
                    bulb["device"] = None
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
