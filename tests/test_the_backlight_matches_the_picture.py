"""TV glow: the light behind the TV wears the colour of the picture.

Chris, 2026-09-02, choosing the next feature: "The TV backlight matches
whatever is on the stage." A screen capture is what made the TV lag, so the
page samples the photo it is drawing and sends one colour with its ack; the
glow module paints it.

What these hold: it is a setting, off by default; it tints a light that is
on and never wakes one; a light Chris set himself is left alone; it waits for
a light show or the voice lights; switching it off puts the light back; and
every door flips the same setting.
"""
from __future__ import annotations

import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import (ambient, config, devmode, express, glow, keys, lights,
                     lightshow, presets, scenes, settings, stage)

ROOT = Path(__file__).resolve().parent.parent
BACKLIGHT = "RGBIC TV Backlight"


def light(name: str) -> tuple:
    d = next(x for x in devmode.snapshot()["lights"] if x["name"] == name)
    return (d["on"], tuple(d["rgb"]), d["brightness"])


class GlowTestCase(unittest.TestCase):
    def setUp(self):
        self._glow_before = settings.get("glow")
        devmode.reset()
        glow.reset()
        # The glow defers to a light show and to the voice lights, and both
        # are left warm by other tests. Without this the class passes alone
        # and fails in the suite with "deferred" for "painted", which reads
        # as a broken feature and is actually a stale flag from something
        # that ran an hour of tests ago.
        #
        # Patched, NOT deleted. The first version unlinked the files behind
        # `_VOICE_FLAGS`, one of which is var/speaking_until -- shared with
        # speech, the ear and stage.busy() -- and the suite went flaky in a
        # different file on every run.
        lightshow._flag(None)
        quiet = mock.patch.object(express, "_voice_flag_fresh",
                                  return_value=False)
        quiet.start()
        self.addCleanup(quiet.stop)
        lights.clear_claims()
        lights.set_light("all", on=True, brightness=40, color="warm")
        lights.clear_claims()
        settings.update({"glow": True})

    def tearDown(self):
        settings.update({"glow": self._glow_before})
        glow.reset()
        lightshow._flag(None)


class ItIsASettingTests(GlowTestCase):

    def test_off_by_default_and_in_the_schema(self):
        row = settings.BY_NAME["glow"]
        self.assertEqual(row["kind"], "toggle")
        self.assertFalse(row["default"])

    def test_off_means_nothing_moves(self):
        settings.update({"glow": False})
        before = light(BACKLIGHT)
        out = glow.on_ack("ff0000")
        self.assertEqual(out["glow"], "off")
        self.assertEqual(light(BACKLIGHT), before)


class ItTintsTheBacklightTests(GlowTestCase):

    def test_the_picture_colour_lands_on_the_backlight(self):
        out = glow.on_ack("ff0000")
        self.assertEqual(out["glow"], "painted")
        self.assertEqual(out["lights"], [BACKLIGHT])
        on, rgb, bright = light(BACKLIGHT)
        self.assertTrue(on)
        self.assertEqual(rgb, (255, 0, 0))
        self.assertEqual(bright, glow.BRIGHT)
        # The other lights are not the TV's.
        self.assertEqual(light("Chris Light Bars")[1], lights.NAMED_COLOURS["warm"])

    def test_the_same_colour_twice_is_one_paint(self):
        glow.on_ack("00ff00")
        n = len(devmode.snapshot()["events"])
        self.assertEqual(glow.on_ack("00ff00")["glow"], "held")
        self.assertEqual(len(devmode.snapshot()["events"]), n)

    def test_a_new_picture_is_a_new_colour(self):
        glow.on_ack("00ff00")
        glow.on_ack("#0000ff")
        self.assertEqual(light(BACKLIGHT)[1], (0, 0, 255))

    def test_no_picture_holds_the_last_colour(self):
        glow.on_ack("00ff00")
        self.assertEqual(glow.on_ack(None)["glow"], "waiting")
        self.assertEqual(glow.on_ack("")["glow"], "waiting")
        self.assertEqual(glow.on_ack("not a colour")["glow"], "waiting")
        self.assertEqual(light(BACKLIGHT)[1], (0, 255, 0))


class ItKnowsItsPlaceTests(GlowTestCase):

    def test_it_never_wakes_a_light(self):
        lights.set_light(BACKLIGHT, on=False)
        lights.clear_claims()
        out = glow.on_ack("ff0000")
        self.assertEqual(out["glow"], "nothing to tint")
        self.assertEqual(out["skipped"], {BACKLIGHT: "off"})
        self.assertFalse(light(BACKLIGHT)[0])

    def test_a_light_chris_just_set_is_his(self):
        lights.set_light(BACKLIGHT, color="blue")       # a claim, now
        out = glow.on_ack("ff0000")
        self.assertEqual(out["skipped"], {BACKLIGHT: "Chris set it"})
        self.assertEqual(light(BACKLIGHT)[1], (0, 0, 255))

    def test_it_waits_for_a_light_show(self):
        lightshow._flag(time.time() + 5)
        out = glow.on_ack("ff0000")
        self.assertEqual(out["glow"], "deferred")
        self.assertEqual(out["because"], "light show")
        self.assertNotEqual(light(BACKLIGHT)[1], (255, 0, 0))
        lightshow._flag(None)
        # When the show is over, refresh paints the colour it was holding.
        self.assertEqual(glow.refresh()["glow"], "painted")
        self.assertEqual(light(BACKLIGHT)[1], (255, 0, 0))

    def test_it_waits_for_the_voice_lights(self):
        with mock.patch.object(express, "_voice_flag_fresh", return_value=True):
            out = glow.on_ack("ff0000")
        self.assertEqual(out["because"], "voice lights")


class SwitchingItOffPutsTheLightBackTests(GlowTestCase):

    def test_off_restores_the_look_from_before(self):
        before = light(BACKLIGHT)
        glow.on_ack("ff0000")
        self.assertNotEqual(light(BACKLIGHT), before)
        settings.update({"glow": False})
        out = glow.refresh()
        self.assertEqual(out["glow"], "off")
        self.assertEqual(out["restored"], [BACKLIGHT])
        self.assertEqual(light(BACKLIGHT), before)

    def test_the_clock_moving_the_room_becomes_the_new_baseline(self):
        glow.on_ack("ff0000")
        # The mood scene repaints everything (no claim: the clock, not Chris).
        lights.apply(lights.resolve(BACKLIGHT), on=True, brightness=22, color_temp=2200)
        out = glow.after_clock_scene()
        self.assertEqual(out["glow"], "painted")
        self.assertEqual(light(BACKLIGHT)[1], (255, 0, 0))
        settings.update({"glow": False})
        glow.refresh()
        self.assertEqual(light(BACKLIGHT)[2], 22, "back to the clock's look")



class ALookIsLawTests(GlowTestCase):
    """Chris, 2026-09-10: the keys on the laptop "should be law. It should
    override whatever is on the TV." The glow waited ten minutes after a
    look and then painted the photo's colour back over it. Now a look he
    picks switches the glow off and the TV light keeps the look; the clock,
    which is not Chris, leaves the glow on."""

    def _a_look_that_lights_the_backlight(self) -> dict:
        for p in presets.all_presets():
            spec = presets._settings_for(BACKLIGHT, p["lights"]) or {}
            if spec.get("on", True) and (spec.get("color") or spec.get("color_temp")):
                return p
        self.skipTest("no look lights the backlight with a colour")

    def test_a_key_press_switches_the_glow_off_and_keeps_the_look(self):
        look = self._a_look_that_lights_the_backlight()
        glow.on_ack("ff0000")
        self.assertEqual(light(BACKLIGHT)[1], (255, 0, 0))
        out = keys.press(look["name"])
        self.assertEqual(out.get("glow"), "switched off")
        self.assertFalse(settings.get("glow"), "the gear would still say on")
        after = light(BACKLIGHT)
        self.assertNotEqual(after[1], (255, 0, 0), "the glow colour stayed")
        # The next picture, and the next refresh, leave the look alone.
        self.assertEqual(glow.on_ack("00ff00")["glow"], "off")
        glow.refresh()
        self.assertEqual(light(BACKLIGHT), after)

    def test_the_phone_tile_and_the_voice_are_law_too(self):
        import server
        look = self._a_look_that_lights_the_backlight()
        glow.on_ack("ff0000")
        server.ROUTES["POST"]["/presets/apply"]({}, {"name": look["name"]})
        self.assertFalse(settings.get("glow"))
        settings.update({"glow": True})
        glow.on_ack("0000ff")
        scenes.apply_scene(look["name"])
        self.assertFalse(settings.get("glow"))

    def test_off_from_elsewhere_does_not_undo_his_look(self):
        """The live session may put the look on in another process. The
        glow here only sees the setting go off, and must not paint its saved
        colour from before over the light he just set."""
        glow.on_ack("ff0000")
        lights.set_light(BACKLIGHT, on=True, color="blue")   # his, claimed
        settings.update({"glow": False})
        out = glow.on_ack("ff0000")
        self.assertEqual(out["kept"], [BACKLIGHT])
        self.assertEqual(out["restored"], [])
        self.assertEqual(light(BACKLIGHT)[1], (0, 0, 255))

    def test_the_clock_is_not_chris(self):
        look = self._a_look_that_lights_the_backlight()
        glow.on_ack("ff0000")
        presets.apply(look["name"], chosen=False)
        self.assertTrue(settings.get("glow"))
        now = time.time()
        config.update_state(mood_slot=None, last_manual_at=0)
        with mock.patch.object(ambient, "MOOD_ENABLED", True), \
                mock.patch.object(ambient, "_slot_for",
                                  return_value=(look["name"], now - 5)), \
                mock.patch.object(ambient, "_room_is_lit", return_value=True):
            self.assertIsNotNone(ambient.mood_tick(now))
        self.assertTrue(settings.get("glow"), "the clock switched the glow off")

    def test_a_look_with_the_glow_already_off_says_nothing_about_it(self):
        settings.update({"glow": False})
        look = self._a_look_that_lights_the_backlight()
        self.assertNotIn("glow", presets.apply(look["name"]))


class ThePageDoesTheLookingTests(unittest.TestCase):

    def test_the_photo_comes_through_the_room(self):
        """Never straight from the host. The page samples the picture for the
        TV glow, and a canvas may only read pixels from its own origin."""
        from unittest import mock
        from homectl import ambient, wallpapers
        shot = {"src": "https://w.wallhaven.cc/full/ab/wallhaven-abc123.jpg",
                "credit": "night city neon", "from": "wallhaven"}
        with mock.patch.object(wallpapers, "pick", return_value=shot):
            cards = ambient.ambient_cards({}, time.time())
        photo = next(c for c in cards if c.get("eyebrow") == "photo")
        self.assertTrue(photo["image"].startswith("/photo?src=https%3A%2F%2F"))
        self.assertIn("wallhaven", photo["image"])
        self.assertEqual(photo["about"], "night city neon")

    def test_an_empty_pool_shows_no_photo_rather_than_a_broken_one(self):
        """A first run, or a night with no internet. The rest of the deck is
        still a screen; a frame with a dead image in it is not."""
        from unittest import mock
        from homectl import ambient, wallpapers
        with mock.patch.object(wallpapers, "pick", return_value=None):
            cards = ambient.ambient_cards({}, time.time())
        self.assertEqual([c for c in cards if c.get("eyebrow") == "photo"], [])

    def test_reading_the_pool_never_reaches_the_network(self):
        """`pick` runs while the deck is being painted. It used to refill a
        stale pool inline, which put two HTTP round trips on the path that
        draws the screen; the suite caught it as a latency budget."""
        import inspect
        from homectl import wallpapers
        body = inspect.getsource(wallpapers.pool)
        self.assertNotIn("refresh", body)

    def test_only_the_deck_hosts_are_served(self):
        import server
        with self.assertRaises(ValueError):
            server._fetch_photo("https://example.com/x.jpg")
        with self.assertRaises(ValueError):
            server._fetch_photo("http://picsum.photos/200")
        with self.assertRaises(ValueError):
            server._fetch_photo("")

    def test_the_page_samples_and_reports(self):
        src = (ROOT / "ui" / "src" / "stage.jsx").read_text()
        self.assertIn("export function sampleGlow", src)
        self.assertIn("onGlow", src)
        main = (ROOT / "ui" / "src" / "main.jsx").read_text()
        self.assertIn("onGlow={setGlow}", main)
        self.assertIn("glow: litBy, ok: true", main)   # the drawing outranks the card
        built = (ROOT / "web" / "os.html").read_text()
        self.assertIn("getImageData", built, "web/os.html was not rebuilt")

    def test_the_ack_carries_the_colour_to_the_glow(self):
        import server
        with mock.patch.object(server.glow, "on_ack", return_value={"glow": "painted"}) as on:
            out = server.ROUTES["POST"]["/stage/ack"]({}, {"version": 1, "kind": "cards",
                                                          "glow": "ff0000"})
        on.assert_called_once_with("ff0000")
        self.assertEqual(out["glow"], {"glow": "painted"})


class EveryDoorTests(unittest.TestCase):

    def setUp(self):
        self._before = settings.get("glow")
        glow.reset()

    def tearDown(self):
        settings.update({"glow": self._before})
        glow.reset()

    def test_the_room_route_flips_the_setting_and_acts(self):
        import server
        with mock.patch.object(server.glow, "refresh", return_value={"ok": True, "glow": "waiting"}) as ref:
            out = server.ROUTES["POST"]["/glow"]({}, {"on": True})
            self.assertTrue(settings.get("glow"))
            self.assertEqual(out["said"], "Glow on.")
            out = server.ROUTES["POST"]["/glow"]({}, {"on": False})
            self.assertFalse(settings.get("glow"))
            self.assertEqual(out["said"], "Glow off.")
        self.assertEqual(ref.call_count, 2)
        self.assertIn("enabled", server.ROUTES["GET"]["/glow"]({}, {}))

    def test_the_settings_route_acts_too(self):
        import server
        with mock.patch.object(server.glow, "refresh") as ref:
            server.ROUTES["POST"]["/settings"]({}, {"glow": True})
        ref.assert_called_once()

    def test_the_fast_lane(self):
        import server
        for text, on in (("match the tv", True), ("glow on", True),
                         ("turn the tv glow off", False),
                         ("make the lights follow the screen", True),
                         ("stop matching the tv", False)):
            with self.subTest(text=text):
                with mock.patch.object(server, "_glow_action",
                                       return_value={"said": "Glow."}) as act:
                    self.assertEqual(server._fast_intent(text, speak=False), "Glow.")
                self.assertEqual(act.call_args.args[0], {"on": on})

    def test_the_live_session_and_the_brain(self):
        from homectl import live
        tools = live.Tools()
        with mock.patch.object(tools, "_server_post", return_value={"ok": True}) as post:
            tools.run("tv_glow", {"on": True})
        self.assertEqual(post.call_args.args[:2], ("/glow", {"on": True}))
        names = [fn["name"] for g in live.TOOLS
                 for fn in g.get("function_declarations", [])]
        self.assertIn("tv_glow", names)
        import re
        src = (ROOT / "mcp_server.py").read_text()
        self.assertIsNotNone(re.search(r"@mcp\.tool\(\)\s*\ndef tv_glow\(", src))
        self.assertIn('_homectl_post("/glow"', src)


if __name__ == "__main__":
    unittest.main()
