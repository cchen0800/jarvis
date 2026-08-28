from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports
from homectl import devmode, firetv, lights, stage


class LightContractTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()

    def test_every_integer_brightness_from_zero_through_100(self) -> None:
        name = lights.inventory()[0]["name"]
        with patch.object(lights.config, "update_state"):
            for level in range(101):
                with self.subTest(level=level):
                    result = lights.set_light(name, brightness=level)
                    state = lights.get_state(name)
                    self.assertTrue(result["ok"])
                    self.assertEqual(state["on"], level > 0)
                    if level > 0:
                        self.assertEqual(state["brightness"], level)

    def test_brightness_zero_is_off_not_one_percent(self) -> None:
        name = lights.inventory()[0]["name"]
        with patch.object(lights.config, "update_state"):
            lights.set_light(name, brightness=50)
            result = lights.set_light(name, brightness=0)
        self.assertEqual(result["results"][0]["applied"], ["off"])
        self.assertFalse(lights.get_state(name)["on"])

    def test_brightness_above_100_is_clamped(self) -> None:
        name = lights.inventory()[0]["name"]
        with patch.object(lights.config, "update_state"):
            lights.set_light(name, brightness=999)
        self.assertEqual(lights.get_state(name)["brightness"], 100)

    def test_all_never_includes_hidden_non_bedroom_lights(self) -> None:
        names = {item["name"] for item in lights.inventory()}
        self.assertNotIn("Living room lamp", names)


class FireTVContractTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()

    def test_off_is_idempotent_and_never_wakes_a_sleeping_tv(self) -> None:
        first = firetv.power(False)
        second = firetv.power(False)
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        self.assertFalse(devmode.snapshot()["tv"]["power"])

    def test_on_then_off_tracks_real_firmware_power_keys(self) -> None:
        self.assertTrue(firetv.power(True)["ok"])
        self.assertTrue(devmode.snapshot()["tv"]["power"])
        self.assertTrue(firetv.power(False)["ok"])
        self.assertFalse(devmode.snapshot()["tv"]["power"])

    def test_tv_on_lands_on_the_mini_and_opens_home(self) -> None:
        result = firetv.on()
        tv = devmode.snapshot()["tv"]
        self.assertTrue(result["ok"])
        self.assertTrue(tv["power"])
        self.assertEqual(tv["input"], firetv.MINI_HW)
        self.assertEqual(tv["page"], firetv.HOME_URL)

    def test_jarvis_home_selects_hdmi_and_publishes_the_home_ui(self) -> None:
        before = stage.state()["version"]
        result = firetv.jarvis_home()
        tv = devmode.snapshot()["tv"]
        shown = stage.state()
        self.assertTrue(result["ok"])
        self.assertTrue(tv["power"])
        self.assertEqual(tv["input"], firetv.MINI_HW)
        self.assertEqual(tv["page"], firetv.HOME_URL)
        self.assertGreater(shown["version"], before)
        self.assertEqual(shown["kind"], "os")
        self.assertEqual(shown["payload"], {"screen": "home"})

    def test_fire_home_remains_an_explicit_launcher_action(self) -> None:
        with patch.object(firetv, "_key") as key:
            self.assertTrue(firetv.home()["ok"])
        key.assert_called_once_with("KEYCODE_HOME")

    def test_panel_brightness_is_clamped_to_its_real_range(self) -> None:
        self.assertEqual(firetv.brightness(0)["brightness"], firetv.BRIGHT_MIN)
        self.assertEqual(firetv.brightness(999)["brightness"], 255)


class StageContractTests(unittest.TestCase):
    def test_show_publishes_a_new_version_and_payload(self) -> None:
        before = stage.state()["version"]
        out = stage.show("os", {"screen": "home"})
        self.assertGreater(out["version"], before)
        self.assertEqual(out["kind"], "os")
        self.assertEqual(out["payload"], {"screen": "home"})

    def test_wait_wakes_as_soon_as_content_changes(self) -> None:
        version = stage.state()["version"]
        got = {}

        def waiter() -> None:
            got.update(stage.wait(version, 1.0))

        thread = threading.Thread(target=waiter)
        thread.start()
        time.sleep(0.01)
        stage.show("text", {"title": "QA", "body": "visible"})
        thread.join(0.25)
        self.assertFalse(thread.is_alive())
        self.assertGreater(got["version"], version)


if __name__ == "__main__":
    unittest.main()
