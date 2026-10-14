"""Hold the room key and that room goes to night, with the TV on its screensaver.

Chris, 2026-10-14: "make it so night mode turns the TV to the ambient
state", and "if I long hold [the room key] it turns everything off and puts
it in night mode". A tap on the key still changes room.

Night used to paint a black frame and drop the panel to its dimmest. Now
it shows the screensaver at the TV's own brightness. It never wakes a TV
that is off, and a night the clock picks never takes a screen Chris is
watching.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import devmode, firetv, presets

WEB = Path(__file__).resolve().parent.parent / "web"


def _v6_store() -> dict:
    return {"version": 6, "presets": [
        {"name": "night", "label": "Night",
         "desc": "lights off, TV on but black and at its dimmest",
         "lights": {"*": {"on": False}},
         "tv": {"stage": "black", "brightness": 10},
         "builtin": True, "updated_at": 1.0},
        {"name": "reading_dark", "label": "Reading dark", "desc": "my own",
         "lights": {"*": {"on": False}},
         "tv": {"stage": "black", "brightness": 10},
         "builtin": False, "updated_at": 1.0},
    ]}


class NightShowsTheScreensaver(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._store = presets.STORE
        self._dir = tempfile.TemporaryDirectory()
        presets.STORE = Path(self._dir.name) / "presets.json"
        presets.STORE.write_text(json.dumps(_v6_store()))
        self.acts = []
        patcher = mock.patch.object(presets, "_tvos_act",
                                    side_effect=lambda a: self.acts.append(a) or {"ok": True})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        presets.STORE = self._store
        self._dir.cleanup()

    def _preset(self, name: str) -> dict:
        return next(p for p in presets.all_presets() if p["name"] == name)

    def test_the_builtin_night_moves_to_the_screensaver(self) -> None:
        night = self._preset("night")
        self.assertEqual(night["tv"], {"ambient": True})
        self.assertIn("screensaver", night["desc"])

    def test_a_look_chris_made_keeps_its_black_frame(self) -> None:
        self.assertEqual(self._preset("reading_dark")["tv"], {"stage": "black", "brightness": 10})

    def test_a_fresh_seed_puts_night_on_the_screensaver(self) -> None:
        presets.STORE.unlink()
        self.assertEqual(self._preset("night")["tv"], {"ambient": True})

    def test_night_on_a_lit_tv_asks_for_the_screensaver(self) -> None:
        firetv.power(True)
        out = presets.apply("night")
        self.assertEqual(self.acts, [{"type": "ambient"}])
        self.assertTrue(devmode.snapshot()["tv"]["power"])
        self.assertNotIn("brightness", out["tv"])
        self.assertNotIn("stage", out["tv"])

    def test_night_never_wakes_a_dark_tv(self) -> None:
        firetv.power(False)
        out = presets.apply("night")
        self.assertEqual(self.acts, [])
        self.assertEqual(out["tv"]["ambient"]["skipped"], "the TV is off")
        self.assertFalse(devmode.snapshot()["tv"]["power"])

    def test_a_night_the_clock_picks_leaves_his_programme_alone(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", return_value=True):
            out = presets.apply("night", chosen=False)
        self.assertEqual(self.acts, [])
        self.assertIn("skipped", out["tv"]["ambient"])

    def test_a_night_he_picks_takes_the_screen_he_was_watching(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", return_value=True):
            presets.apply("night", chosen=True)
        self.assertEqual(self.acts, [{"type": "ambient"}])

    def test_a_tv_that_does_not_answer_never_fails_the_lights(self) -> None:
        firetv.power(True)
        with mock.patch.object(presets, "_tvos_act", side_effect=OSError("refused")):
            out = presets.apply("night")
        self.assertFalse(out["tv"]["ambient"]["ok"])
        self.assertIn("scene", out)


class TheHoldOnThePhone(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()

    def test_a_hold_runs_night_for_the_room_on_the_key(self) -> None:
        self.assertIn("const NIGHT_LOOK = {bedroom: 'night', living: 'living_room_off'};", self.js)
        self.assertIn("roomHold = setTimeout(() => { roomHeld = true; haptic('strong'); goodNight(room); }, 600);", self.js)

    def test_the_lift_after_a_hold_changes_no_room(self) -> None:
        click = self.js[self.js.index("roomKey.addEventListener('click'"):]
        self.assertLess(click.index("if (roomHeld) { roomHeld = false; return; }"),
                        click.index("changeRoom(nextRoom().key);"))

    def test_a_guest_page_cannot_hold_for_night(self) -> None:
        down = self.js[self.js.index("roomKey.addEventListener('pointerdown'"):]
        self.assertLess(down.index("if (LOCK) return;"), down.index("roomHold = setTimeout"))

    def test_the_living_room_tv_gets_the_screensaver_from_the_phone(self) -> None:
        """A living room look never reaches the TV (presets.apply), so the
        phone asks the P3 itself, as the Screensaver key does, and never
        for a TV that is off."""
        night = self.js[self.js.index("async function goodNight(r)"):]
        night = night[:night.index("\n  }\n")]
        self.assertIn("if (r.key === 'living' && tvAt() !== 'off')", night)
        self.assertIn("type: 'standby', scene: a?.saver || 'auto'", night)
        self.assertIn("call('/presets/apply', {name: NIGHT_LOOK[r.key], room: r.lights}", night)


if __name__ == "__main__":
    unittest.main()
