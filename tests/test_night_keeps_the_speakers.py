"""Night mode keeps the TV on so Jarvis keeps his voice.

Chris asked for this on 2026-09-01. Jarvis speaks through the Mini's system
output, which is the TV over HDMI (SPEECH_ROUTE=system). Night mode used to
drop the TV into standby for a truly dark panel, and that cut his voice for
the whole night. The trade Chris chose: a black frame on a TV that stays on,
so the room is dark and the speakers still carry him.

The store lives in var/ and does not deploy, so the Mini's night preset was
still the standby one. The migration below is how a push fixes it.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import devmode, firetv, presets


def _old_store(**night_tv) -> dict:
    return {"version": 1, "presets": [
        {"name": "night", "label": "Night",
         "desc": "lights off, TV in standby over a black screen",
         "lights": {"*": {"on": False}},
         "tv": {"stage": "black", "brightness": 10, "standby": True,
                **night_tv},
         "builtin": True, "updated_at": 1.0},
        {"name": "cinema_nap", "label": "Cinema nap", "desc": "my own",
         "lights": {"*": {"on": False}},
         "tv": {"stage": "black", "standby": True},
         "builtin": False, "updated_at": 1.0},
    ]}


class NightKeepsTheSpeakersTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._store = presets.STORE
        self._dir = tempfile.TemporaryDirectory()
        presets.STORE = Path(self._dir.name) / "presets.json"
        presets.STORE.write_text(json.dumps(_old_store()))

    def tearDown(self) -> None:
        presets.STORE = self._store
        self._dir.cleanup()

    def _night(self) -> dict:
        return next(p for p in presets.all_presets() if p["name"] == "night")

    def test_an_old_store_loses_standby_on_night(self) -> None:
        # v8: the black frame at the dimmest (test_holding_the_room_key_is_night).
        self.assertEqual(self._night()["tv"], {"stage": "black", "brightness": firetv.BRIGHT_MIN})
        self.assertEqual(json.loads(presets.STORE.read_text())["version"],
                         presets.STORE_VERSION)

    def test_a_preset_chris_made_keeps_its_standby(self) -> None:
        mine = next(p for p in presets.all_presets() if p["name"] == "cinema_nap")
        self.assertTrue(mine["tv"]["standby"])

    def test_the_seed_never_puts_night_in_standby(self) -> None:
        presets.STORE.unlink()
        self.assertNotIn("standby", self._night()["tv"])

    def test_goodnight_leaves_the_tv_on(self) -> None:
        firetv.power(True)
        with mock.patch.object(presets, "_stage", return_value={"ok": True}), \
                mock.patch.object(firetv, "his_screen", return_value=False):
            out = presets.apply("night")
        self.assertTrue(devmode.snapshot()["tv"]["power"])
        self.assertNotIn("power", out["tv"])
