"""The living room has looks of its own.

Until 2026-09-30 every look was the bedroom's, and the living room page
offered the same list. Most of them meant nothing there, and some did harm:
the bedroom's Movie switches off every light that is not the bedroom's TV
backlight, so in the living room it switched off everything, and Night
blacked out the bedroom TV from a button on Aaron's page.

The rules these tests hold: each room lists only its own looks, a living
room look moves only living room lights, and it never reaches the bedroom
TV or the glow.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, presets, scenes

LIVING = config.LIVING_ROOM


class _OwnStore(unittest.TestCase):
    """A store of its own, and no TV, for every test here."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        store = mock.patch.object(presets, "STORE", Path(self.dir.name) / "presets.json")
        store.start()
        self.addCleanup(store.stop)
        tv = mock.patch.object(presets, "_tv_part", return_value={"touched": True})
        self.tv = tv.start()
        self.addCleanup(tv.stop)

    def names(self, room=None) -> set[str]:
        return {p["name"] for p in presets.all_presets(room)}


class LivingRoomLooksTests(_OwnStore):
    def test_each_room_lists_only_its_own_looks(self) -> None:
        bedroom, living = self.names(), self.names(LIVING)
        self.assertIn("night", bedroom)
        self.assertIn("living_room_movie", living)
        self.assertFalse(bedroom & living)
        self.assertEqual({s["name"] for s in scenes.list_scenes(LIVING)}, living)

    def test_a_label_is_as_good_as_a_name(self) -> None:
        self.assertEqual(presets.find("Movie", LIVING)["name"], "living_room_movie")
        self.assertEqual(presets.find("movie")["name"], "movie")
        self.assertIsNone(presets.find("night", LIVING))

    def test_a_living_room_look_moves_only_living_room_lights(self) -> None:
        with mock.patch.object(presets.lights, "apply",
                               wraps=presets.lights.apply) as apply:
            out = presets.apply("movie", room=LIVING)
        touched = {c.args[0]["name"] for c in apply.call_args_list}
        self.assertEqual(out["scene"], "living_room_movie")
        self.assertTrue(touched)
        self.assertTrue(all(config.room_of(n) == LIVING for n in touched), touched)

    def test_it_never_reaches_the_bedroom_tv_or_the_glow(self) -> None:
        from homectl import glow
        with mock.patch.object(glow, "stand_down") as stand_down:
            presets.apply("party", room=LIVING)
        self.tv.assert_not_called()
        stand_down.assert_not_called()

    def test_each_room_wears_its_own_look(self) -> None:
        presets.apply("chill", room=LIVING)
        self.assertEqual(scenes.current(LIVING), "living_room_chill")
        self.assertNotEqual(scenes.current(), "living_room_chill")

    def test_movie_dims_the_strip_and_switches_the_lamps_off(self) -> None:
        from homectl import lights
        lights.set_light("all", room=LIVING, on=True, brightness=60)
        presets.apply("movie", room=LIVING)
        strip = devmode._LIGHTS["living room TV light"]
        lamp = devmode._LIGHTS["Living room lamp"]
        ikea = devmode._LIGHTS["Living room ikea lamp"]
        self.assertTrue(strip["on"])
        self.assertEqual(strip["brightness"], 20)
        self.assertFalse(lamp["on"])
        # The two floor lamps hold colour bulbs since 2026-10-09. Movie turns
        # all six off, and leaves on the plug that is now their power.
        self.assertFalse([n for n, d in devmode._LIGHTS.items() if d.get("lamp") and d["on"]])
        self.assertTrue(ikea["on"])

    def test_a_look_can_give_each_bulb_of_a_lamp_its_own_colour(self) -> None:
        presets.apply("game", room=LIVING)
        wearing = {n: tuple(d["rgb"]) for n, d in devmode._LIGHTS.items() if d.get("lamp")}
        self.assertEqual(wearing["Left lamp top"], wearing["Right lamp top"])
        self.assertEqual(len({wearing[n] for n in wearing if n.startswith("Left")}), 3)

    def test_a_lamp_wears_a_gradient_and_never_three_unrelated_colours(self) -> None:
        """Chris, 2026-10-10: "the presets for the lights should be nice
        gradients rather than of variance in colors. It looks dumb." And
        later that day: "start with white at the bottom or a light natural
        lightbulb color and then continue with the gradients at the top."
        So the bottom bulb is a plain warm white, and the two bulbs above it
        wear neighbouring colours."""
        import colorsys

        def hue(code: str) -> float:
            r, g, b = (int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))
            return colorsys.rgb_to_hsv(r, g, b)[0] * 360

        def step(a: float, b: float) -> float:
            return (b - a + 180) % 360 - 180        # the short way round the wheel

        seen = 0
        for name, spec in scenes.LIVING_ROOM_SCENES.items():
            body = spec["lights"]
            if "lamp top" not in body:
                continue
            seen += 1
            foot = body["lamp bottom"]
            self.assertNotIn("color", foot, f"{name}: the bottom bulb is a white, not a colour")
            self.assertLessEqual(foot["color_temp"], 3000, f"{name}: the white of a light bulb")
            self.assertLessEqual(abs(step(hue(body["lamp middle"]["color"]), hue(body["lamp top"]["color"]))), 50, name)
            self.assertEqual(len({body[key]["brightness"] for key in ("lamp top", "lamp middle", "lamp bottom")}), 1, name)
        self.assertEqual(seen, 4, "Hangout, Chill, Game and Party")

    def test_the_first_gradients_move_to_the_white_foot_and_his_changes_stay(self) -> None:
        """A version 5 store holds colour on all three bulbs."""
        old = [json.loads(json.dumps(p)) for p in presets.seed()]
        for p in old:
            before = scenes.BEFORE_WHITE_FOOT.get(p["name"])
            if before:
                p["lights"].update(json.loads(json.dumps(before)))
                p["desc"] = "an older line"
        party = next(p for p in old if p["name"] == "living_room_party")
        party["lights"]["lamp bottom"] = {"on": True, "brightness": 90, "color": "00ff00"}       # his
        presets.STORE.write_text(json.dumps({"version": 5, "presets": old}))
        looks = {p["name"]: p for p in presets.all_presets(LIVING)}
        for name in ("living_room_hangout", "living_room_chill", "living_room_game"):
            self.assertEqual(looks[name]["lights"]["lamp bottom"],
                             {"on": True, "brightness": looks[name]["lights"]["lamp top"]["brightness"],
                              "color_temp": scenes.FOOT_K}, name)
            self.assertIn("white at the foot", looks[name]["desc"])
        self.assertEqual(looks["living_room_game"]["lights"]["lamp top"]["color"], "7a35ff")
        self.assertEqual(looks["living_room_party"]["lights"]["lamp bottom"]["color"], "00ff00",
                         "a bulb he recoloured keeps the whole look as he left it")
        self.assertEqual(looks["living_room_party"]["lights"]["lamp top"]["color"], "8a3cff")
        self.assertEqual(json.loads(presets.STORE.read_text())["version"], presets.STORE_VERSION)

    def test_the_looks_from_before_the_gradients_move_on_and_his_changes_stay(self) -> None:
        """A version 4 store holds the old blocks of colour."""
        old = [json.loads(json.dumps(p)) for p in presets.seed()]
        for p in old:
            before = scenes.BEFORE_GRADIENTS.get(p["name"])
            if not before:
                continue
            p["lights"] = {k: v for k, v in p["lights"].items() if k not in scenes.LAMP_KEYS}
            p["lights"].update(before)
        party = next(p for p in old if p["name"] == "living_room_party")
        party["lights"]["living room TV light"] = {"on": True, "brightness": 33, "color": "00ff00"}     # his
        chill = next(p for p in old if p["name"] == "living_room_chill")
        chill["lights"]["Left lamp"] = {"on": True, "brightness": 5, "color_temp": 2700}                # his
        presets.STORE.write_text(json.dumps({"version": 4, "presets": old}))
        looks = {p["name"]: p for p in presets.all_presets(LIVING)}
        game = looks["living_room_game"]["lights"]
        self.assertEqual((game["lamp top"]["color"], game["lamp bottom"]["color_temp"]), ("7a35ff", 2700))
        self.assertEqual(game["living room TV light"]["color"], "7a35ff", "the strip joins the lamps' colours")
        self.assertNotIn("Left lamp", looks["living_room_hangout"]["lights"])
        self.assertEqual(looks["living_room_hangout"]["lights"]["lamp middle"]["color"], "ffc27a")
        self.assertEqual(looks["living_room_party"]["lights"]["lamp top"]["color"], "b040ff")
        self.assertEqual(looks["living_room_party"]["lights"]["living room TV light"]["color"], "00ff00",
                         "a strip he recoloured is his")
        self.assertEqual(looks["living_room_chill"]["lights"]["Left lamp"]["brightness"], 5,
                         "a lamp he changed keeps the whole look as he left it")
        self.assertNotIn("lamp top", looks["living_room_chill"]["lights"])

    def test_a_store_from_before_the_bulbs_gains_the_lamps_and_keeps_his_changes(self) -> None:
        """Version 3 looks know nothing of the lamps. Each builtin living
        room look gains them, and what he changed in it stays."""
        old = [dict(p) for p in presets.seed()]
        for p in old:
            p["lights"] = {k: v for k, v in p["lights"].items() if k not in scenes.LAMP_KEYS}
        movie = next(p for p in old if p["name"] == "living_room_movie")
        movie["lights"]["living room TV light"] = {"on": True, "brightness": 77, "color": "00ff00"}
        mine = presets.clean({"name": "living room reading", "room": LIVING,
                              "lights": {"Living room lamp": {"on": True, "brightness": 50}}})
        presets.STORE.write_text(json.dumps({"version": 3, "presets": old + [mine]}))
        looks = {p["name"]: p for p in presets.all_presets(LIVING)}
        self.assertEqual(looks["living_room_movie"]["lights"]["Left lamp"], {"on": False})
        self.assertEqual(looks["living_room_movie"]["lights"]["living room TV light"]["brightness"], 77)
        self.assertEqual(looks["living_room_game"]["lights"]["lamp top"]["color"], "7a35ff")
        self.assertEqual(list(looks["living_room_reading"]["lights"]), ["Living room lamp"],
                         "a look he made is his")
        self.assertEqual(json.loads(presets.STORE.read_text())["version"], presets.STORE_VERSION)

    def test_an_old_store_gains_the_living_room_and_keeps_his_own(self) -> None:
        mine = presets.clean({"name": "reading", "lights": {"*": {"on": True}}})
        presets.STORE.write_text(json.dumps({"version": 2, "presets": [mine]}))
        self.assertEqual(self.names(), {"reading"})
        self.assertIn("living_room_hangout", self.names(LIVING))
        self.assertEqual(json.loads(presets.STORE.read_text())["version"],
                         presets.STORE_VERSION)

    def test_a_rename_without_a_room_stays_in_the_living_room(self) -> None:
        look = dict(presets.find("game", LIVING))
        look.pop("room")
        look["label"] = "Gaming"
        presets.upsert(look)
        self.assertIn("living_room_game", self.names(LIVING))

    def test_a_capture_in_the_living_room_does_not_overwrite_the_bedroom(self) -> None:
        saved = presets.capture("Movie", room=LIVING)
        self.assertEqual(saved["room"], LIVING)
        self.assertNotEqual(saved["name"], "movie")
        self.assertTrue(all(config.room_of(n) == LIVING for n in saved["lights"]))
        self.assertIn("movie", self.names())


class SaidOutLoudTests(_OwnStore):
    """ "Living room movie" is a room command, so it does not wait on the model."""

    def said(self, text: str):
        import server
        with mock.patch.object(server.presets, "apply",
                               wraps=presets.apply) as apply:
            answer = server._fast_intent(text, speak=False)
        return answer, apply.call_args_list

    def test_the_room_then_the_look(self) -> None:
        answer, calls = self.said("living room movie")
        self.assertEqual(answer, "Living room, Movie.")
        self.assertEqual(calls[0].kwargs["room"], LIVING)

    def test_the_look_then_the_room(self) -> None:
        answer, _ = self.said("hangout mode in the living room")
        self.assertEqual(answer, "Living room, Hangout.")

    def test_a_near_word_is_left_for_the_model(self) -> None:
        # Fuzzy scoring would call this the Game look.
        _, calls = self.said("living room tv")
        self.assertFalse([c for c in calls if c.kwargs.get("room") == LIVING])


if __name__ == "__main__":
    unittest.main()
