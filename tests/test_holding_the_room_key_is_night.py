"""Hold the room key and that room goes to night. In the bedroom, night is dark.

Chris, 2026-10-14: "if I long hold [the room key] it turns everything off and
puts it in night mode". A tap on the key still changes room.

The same day he asked for night to show the screensaver, and it did (presets
store version 7). On 2026-10-16 he took that back: "night should be the
screen goes black because everything needs to go dark in the room". So the
bedroom's Night is a black frame at the panel's dimmest again (version 8).
A Night he picks brings the TV over from a Fire TV app, so the black is what
he sees. A Night the clock picks never takes a screen he is watching. The
next press on the remote lifts the black and gives the brightness back.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, firetv, presets, stage, tvos

WEB = Path(__file__).resolve().parent.parent / "web"
DARK = {"stage": "black", "brightness": firetv.BRIGHT_MIN}


def _store(version: int, night_tv: dict) -> dict:
    return {"version": version, "presets": [
        {"name": "night", "label": "Night", "desc": "old words",
         "lights": {"*": {"on": False}}, "tv": night_tv,
         "builtin": True, "updated_at": 1.0},
        {"name": "reading_dark", "label": "Reading dark", "desc": "my own",
         "lights": {"*": {"on": False}}, "tv": {"ambient": True},
         "builtin": False, "updated_at": 1.0},
    ]}


class NightGoesDark(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._store = presets.STORE
        self._dir = tempfile.TemporaryDirectory()
        presets.STORE = Path(self._dir.name) / "presets.json"
        presets.STORE.write_text(json.dumps(_store(7, {"ambient": True})))
        self.stages, self.acts, self.inputs = [], [], []
        for target, fake in (
                (mock.patch.object(presets, "_stage"),
                 lambda kind, wake=True, chosen=True: self.stages.append(kind) or {"ok": True}),
                (mock.patch.object(presets, "_tvos_act"),
                 lambda a: self.acts.append(a) or {"ok": True}),
                (mock.patch.object(firetv, "switch_input"),
                 lambda which="mini", asked=False: self.inputs.append((which, asked)) or {"ok": True})):
            target.start().side_effect = fake
            self.addCleanup(target.stop)
        config.mutate_state(lambda s: (s.pop("tv_brightness_saved", None), s.pop("scene", None)))

    def tearDown(self) -> None:
        presets.STORE = self._store
        self._dir.cleanup()

    def _preset(self, name: str) -> dict:
        return next(p for p in presets.all_presets() if p["name"] == name)

    def test_the_screensaver_night_goes_back_to_black(self) -> None:
        night = self._preset("night")
        self.assertEqual(night["tv"], DARK)
        self.assertIn("black", night["desc"])
        self.assertEqual(json.loads(presets.STORE.read_text())["version"], presets.STORE_VERSION)

    def test_an_older_store_lands_on_black_too(self) -> None:
        presets.STORE.write_text(json.dumps(_store(6, {"stage": "black", "brightness": 10})))
        self.assertEqual(self._preset("night")["tv"], DARK)

    def test_a_look_chris_made_keeps_what_he_gave_it(self) -> None:
        self.assertEqual(self._preset("reading_dark")["tv"], {"ambient": True})

    def test_a_fresh_seed_makes_night_dark(self) -> None:
        presets.STORE.unlink()
        self.assertEqual(self._preset("night")["tv"], DARK)

    def test_night_paints_black_at_the_dimmest_and_keeps_the_tv_on(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", return_value=False):
            out = presets.apply("night")
        self.assertEqual(self.stages, ["black"])
        self.assertEqual(self.acts, [])
        self.assertEqual(out["tv"]["brightness"]["brightness"], firetv.BRIGHT_MIN)
        self.assertTrue(devmode.snapshot()["tv"]["power"])
        self.assertEqual(self.inputs, [])

    def test_a_night_he_picks_brings_the_tv_to_the_black(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", return_value=True):
            presets.apply("night", chosen=True)
        self.assertEqual(self.inputs, [("mini", True)])

    def test_a_night_the_clock_picks_leaves_his_programme_alone(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", return_value=True):
            presets.apply("night", chosen=False)
        self.assertEqual(self.inputs, [])

    def test_night_never_wakes_a_dark_tv(self) -> None:
        firetv.power(False)
        with mock.patch.object(firetv, "his_screen", return_value=True):
            presets.apply("night")
        self.assertEqual(self.inputs, [])
        self.assertFalse(devmode.snapshot()["tv"]["power"])

    def test_a_tv_that_does_not_answer_never_fails_the_lights(self) -> None:
        firetv.power(True)
        with mock.patch.object(firetv, "his_screen", side_effect=OSError("refused")):
            out = presets.apply("night")
        self.assertFalse(out["tv"]["input"]["ok"])
        self.assertIn("scene", out)


class ThePressAfterNight(unittest.TestCase):
    """The next press on the bedroom remote lifts the black first."""

    def _remote(self, lifted: list) -> tvos.Remote:
        rec = lambda *a: {"ok": True}
        hands = tvos.Hands(
            show_page=rec, home=rec, launcher=rec, panel=lambda: {"open": False},
            keys=rec, type_text=rec, click_at=rec, pointer=rec, scroll=rec,
            media=rec, nav=rec, fill=rec, volume=rec,
            lift_black=lambda: lifted.append(True))
        return tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))

    def test_a_press_lifts_the_black(self) -> None:
        lifted: list = []
        self._remote(lifted).run_all([{"type": "home"}])
        self.assertEqual(lifted, [True])

    def test_the_volume_changes_in_the_dark(self) -> None:
        lifted: list = []
        self._remote(lifted).run_all([{"type": "volume", "level": 10}])
        self.assertEqual(lifted, [])

    def test_the_server_lifts_black_and_gives_the_brightness_back(self) -> None:
        import server
        stage.show("black")
        config.mutate_state(lambda s: s.update(tv_brightness_saved=168))
        with mock.patch.object(server, "_stage_home") as home, \
                mock.patch.object(firetv, "brightness") as level, \
                mock.patch.object(server.threading, "Thread") as thread:
            thread.side_effect = lambda target, args, daemon: mock.Mock(start=lambda: target(*args))
            server._tvos_lift_black()
        home.assert_called_once_with()
        level.assert_called_once_with(168)
        self.assertNotIn("tv_brightness_saved", config.read_state())

    def test_the_server_leaves_any_other_screen_alone(self) -> None:
        import server
        stage.show("idle")
        with mock.patch.object(server, "_stage_home") as home:
            server._tvos_lift_black()
        home.assert_not_called()


class TheHoldOnThePhone(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()

    def test_a_hold_runs_night_for_the_room_on_the_key(self) -> None:
        # Since 2026-10-28 the bedroom's hold is its own Night (POST /night,
        # the same as the Night chip on Home). The living room keeps its look.
        self.assertIn("const NIGHT_LOOK = {living: 'living_room_off'};", self.js)
        self.assertIn("roomHold = setTimeout(() => { roomHeld = true; haptic('strong'); goodNight(room); }, 600);", self.js)
        night = self.js[self.js.index("async function goodNight(r)"):]
        self.assertTrue(night.split("\n")[1].strip().startswith("if (r.key === 'bedroom') return night();"))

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
        for a TV that is off. The bedroom's night is black, so the phone
        does not call it the screensaver."""
        night = self.js[self.js.index("async function goodNight(r)"):]
        night = night[:night.index("\n  }\n")]
        self.assertIn("if (r.key === 'living' && tvAt() !== 'off')", night)
        self.assertIn("a?.saver ? {type: 'standby', scene: a.saver,", night)
        self.assertIn(": {type: 'standby'}]", night)
        self.assertIn("call('/presets/apply', {name: NIGHT_LOOK[r.key], room: r.lights}", night)
        self.assertIn("if (s.status && r.key === 'living') saverSaid(true, s);", night)



class TheTvPageStaysDark(unittest.TestCase):
    """2026-10-16, 02:04: Night painted its black frame under a screensaver
    that was already up. The screensaver draws above everything, so Chris
    saw a bright TV: "so I can go to sleep without this bright TV facing me"."""

    def setUp(self) -> None:
        self.js = (WEB.parent / "tvos" / "os.js").read_text()

    def test_the_black_closes_the_screensaver(self) -> None:
        stage = self.js[self.js.index("      stage(s) {"):]
        stage = stage[:stage.index("\n      },")]
        self.assertIn("dark=s.kind==='black';", stage)
        self.assertIn("if((dark || morningUp) && standbyOn) {standbyOn=false;", stage)
        self.assertIn("saver?.hide();", stage)

    def test_the_screensaver_never_starts_in_the_dark(self) -> None:
        start = self.js[self.js.index("function startStandby("):]
        self.assertTrue(start[:start.index("\n")].startswith("function startStandby(fresh=false) {"))
        self.assertIn("if(dark || standbyOn", start[:start.index("\n  }")])


if __name__ == "__main__":
    unittest.main()
