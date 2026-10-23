"""A theme is what the two floor lamps wear, kept by name.

Chris, 2026-10-11: "add the ability to save presets as themes too". He chose
that a theme holds the two lamps only, takes its name from a short list on
the TV, and that one press puts it on.

No bulb here is real: the dev profile's pretend room stands in.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, lampthemes, lights

LIVING = config.LIVING_ROOM


class LampThemeTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = patch.object(lampthemes, "STORE", Path(folder.name) / "lamp_themes.json")
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(lights, "again_soon")
        p.start()
        self.addCleanup(p.stop)

    def wears(self, name: str) -> dict:
        s = lights.get_state(name, room=LIVING)
        c = s.get("color") or {}
        return {"on": bool(s.get("on")), "brightness": s.get("brightness"),
                "k": s.get("colorTemInKelvin") or None,
                "color": None if s.get("colorTemInKelvin") or not c else f"{c['r']:02x}{c['g']:02x}{c['b']:02x}"}

    def test_a_theme_holds_the_six_bulbs_and_nothing_else(self) -> None:
        lights.set_gradient("the lamps", ["1e5bff", "5cc8ff", "2700k"], room=LIVING)
        lights.set_light("Left lamp top", brightness=40, room=LIVING)
        saved = lampthemes.save("Night")
        self.assertEqual((saved["name"], saved["label"], saved["message"]), ("night", "Night", "Saved as Night."))
        theme = lampthemes.all_themes()[0]
        self.assertEqual(list(theme["bulbs"]), [f"{lamp} {place}" for lamp in ("Left lamp", "Right lamp")
                                                 for place in ("top", "middle", "bottom")])
        self.assertEqual(theme["bulbs"]["Left lamp top"], {"on": True, "brightness": 40, "color": "1e5bff"})
        self.assertEqual(theme["bulbs"]["Right lamp bottom"]["color_temp"], 2700)

    def test_one_press_puts_it_back_and_leaves_the_rest_of_the_room(self) -> None:
        lights.set_gradient("the lamps", ["1e5bff", "5cc8ff", "2700k"], room=LIVING)
        lampthemes.save("Night")
        lights.set_light("the lamps", color="ff0000", brightness=100, room=LIVING)
        lights.set_light("living room TV light", color="00ff00", brightness=33, room=LIVING)
        out = lampthemes.apply("night")
        self.assertTrue(out["ok"])
        self.assertEqual(self.wears("Left lamp top")["color"], "1e5bff")
        self.assertEqual(self.wears("Right lamp middle")["color"], "5cc8ff")
        self.assertEqual(self.wears("Left lamp bottom")["k"], 2700)
        strip = self.wears("living room TV light")
        self.assertEqual((strip["color"], strip["brightness"]), ("00ff00", 33), "a theme is the lamps only")

    def test_a_save_under_a_name_that_exists_replaces_it(self) -> None:
        lights.set_light("the lamps", color="ff0000", room=LIVING)
        lampthemes.save("Cozy")
        lights.set_light("the lamps", color="0000ff", room=LIVING)
        lampthemes.save("cozy")
        themes = lampthemes.all_themes()
        self.assertEqual(len(themes), 1)
        self.assertEqual(themes[0]["bulbs"]["Left lamp top"]["color"], "0000ff")

    def test_lamps_that_are_off_are_not_saved_as_a_theme(self) -> None:
        lights.set_light("the lamps", on=False, room=LIVING)
        with self.assertRaises(ValueError):
            lampthemes.save("Night")
        self.assertEqual(lampthemes.all_themes(), [])

    def test_delete_and_the_names_the_tv_offers(self) -> None:
        lights.set_light("the lamps", color="ff0000", room=LIVING)
        lampthemes.save("Cozy")
        self.assertEqual(lampthemes.delete("cozy")["themes"], [])
        for bad in (lambda: lampthemes.delete("cozy"), lambda: lampthemes.apply("cozy"), lambda: lampthemes.save("  ")):
            with self.assertRaises(ValueError):
                bad()
        self.assertEqual(len(lampthemes.NAMES), 8)

    def test_the_row_has_an_end(self) -> None:
        lights.set_light("the lamps", color="ff0000", room=LIVING)
        for n in range(lampthemes.MOST):
            lampthemes.save(f"Theme {n}")
        with self.assertRaises(ValueError):
            lampthemes.save("One more")
        lampthemes.save("Theme 3")          # a name that exists still saves



class AKeptLookIsReadLiveTests(unittest.TestCase):
    """2026-10-21 audit: a lamp theme and a saved look were read from the
    Matter server's copy of each bulb, which can be two minutes old."""

    def read(self, call) -> list:
        asked = []

        def get_state(name, room=None, live=False):
            asked.append(live)
            return {"reachable": True, "on": True, "brightness": 50}
        with patch.object(lights, "get_state", side_effect=get_state):
            call()
        return asked

    def test_a_lamp_theme_asks_each_bulb(self) -> None:
        asked = self.read(lampthemes.wearing)
        self.assertTrue(asked and all(asked), asked)

    def test_a_saved_look_asks_each_light(self) -> None:
        from homectl import presets
        asked = self.read(lambda: presets.snapshot(config.LIVING_ROOM))
        self.assertTrue(asked and all(asked), asked)


if __name__ == "__main__":
    unittest.main()
