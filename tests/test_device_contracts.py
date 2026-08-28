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


class FireTVLatencyContractTests(unittest.TestCase):
    """A key costs ~1.3 s on this firmware because Fire OS spawns a Java
    process for it; a dumpsys readback costs ~0.1 s. So the panel must be
    asked before it is told, and work already done must cost nothing.
    """

    def setUp(self) -> None:
        devmode.reset()

    def test_waking_an_already_awake_tv_sends_no_key(self) -> None:
        firetv.power(True)
        with patch.object(firetv, "_key") as key:
            result = firetv.power(True)
        key.assert_not_called()
        self.assertEqual(result["via"], "already on")

    def test_sleeping_an_already_dark_tv_sends_no_key(self) -> None:
        firetv.power(False)
        with patch.object(firetv, "_key") as key:
            result = firetv.power(False)
        key.assert_not_called()
        self.assertEqual(result["via"], "already off")

    def test_switching_to_the_input_already_on_screen_sends_no_key(self) -> None:
        """The 6.8 s no-op turn-on: this check used to sit behind a redundant
        wake key and a 2.5 s settle, so discovering there was nothing to do
        cost more than doing it. Driven against the real hardware path, since
        the simulator answers switch_input before any of this logic runs."""
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "current_input", return_value=firetv.MINI_HW), \
             patch.object(firetv, "_key") as key, \
             patch.object(firetv, "_keys") as keys, \
             patch.object(firetv, "_settle") as settle:
            result = firetv.switch_input("mini")
        key.assert_not_called()
        keys.assert_not_called()
        settle.assert_not_called()
        self.assertEqual(result["via"], "already there")

    def test_a_sleeping_tv_is_never_reported_as_already_on_the_input(self) -> None:
        """current_input() still names the last session while the panel is
        dark, so the fast path must check power too or a switch would be
        skipped on a TV Chris cannot see."""
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "awake", return_value=False), \
             patch.object(firetv, "current_input", return_value=firetv.MINI_HW), \
             patch.object(firetv, "_key"), patch.object(firetv, "_keys"), \
             patch.object(firetv, "_settle") as settle:
            result = firetv.switch_input("mini")
        settle.assert_called_once()          # took the real path, not the shortcut
        self.assertEqual(result["via"], "already there")

    def test_the_picker_walk_batches_first_then_falls_back(self) -> None:
        """Attempt 0 batches the D-pad walk into one call. If the picker drops
        back-to-back keys, attempt 1 repeats it the slow, proven way. Success
        is decided by readback either way."""
        seen = []
        landed = {"now": "HW4"}

        def fake_current_input():
            return landed["now"]

        def fake_keys(*names):
            seen.append(("batched", names))
            landed["now"] = firetv.MINI_HW   # the fast walk worked

        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "current_input", side_effect=fake_current_input), \
             patch.object(firetv, "_keys", side_effect=fake_keys), \
             patch.object(firetv, "_key"), \
             patch.object(firetv, "_settle"), \
             patch.object(firetv.time, "sleep"):
            result = firetv.switch_input("mini")
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "picker")
        self.assertEqual(len(seen), 1, "the fast walk should run once, not twice")
        self.assertEqual(seen[0][1], ("KEYCODE_DPAD_UP",) * 6)

    def test_a_real_switch_still_lands_on_the_wanted_socket(self) -> None:
        firetv.on()
        self.assertTrue(firetv.switch_input("hdmi3")["ok"])
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.HDMI["hdmi3"])
        self.assertTrue(firetv.switch_input("mini")["ok"])
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.MINI_HW)

    def test_batched_keys_deliver_every_key_in_one_call(self) -> None:
        """_keys is an optimisation, not a change in what the panel receives."""
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "_adb") as adb:
            firetv._keys("KEYCODE_DPAD_UP", "KEYCODE_DPAD_UP", "KEYCODE_DPAD_DOWN")
        adb.assert_called_once_with(
            "shell", "input", "keyevent",
            "KEYCODE_DPAD_UP", "KEYCODE_DPAD_UP", "KEYCODE_DPAD_DOWN")

    def test_batched_keys_reach_the_simulator_one_by_one(self) -> None:
        """The simulator reads one keycode per call, so dev mode still sees
        every key rather than silently dropping a batched walk."""
        with patch.object(firetv, "_key") as key:
            firetv._keys("KEYCODE_DPAD_UP", "KEYCODE_DPAD_DOWN")
        self.assertEqual([c.args[0] for c in key.call_args_list],
                         ["KEYCODE_DPAD_UP", "KEYCODE_DPAD_DOWN"])

    def test_batched_keys_never_raise_on_a_dropped_connection(self) -> None:
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "_adb", side_effect=RuntimeError("adb gone")):
            firetv._keys("KEYCODE_DPAD_UP")      # best effort, like _key

    def test_no_keys_is_not_a_call(self) -> None:
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "_adb") as adb:
            firetv._keys()
        adb.assert_not_called()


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


class TVActionLatencyContractTests(unittest.TestCase):
    """Turning on a dark panel is ~20 s of hardware time. No caller should
    sit blocked on it unless it explicitly asks to."""

    def setUp(self) -> None:
        devmode.reset()

    def test_tv_on_returns_before_the_hardware_finishes(self) -> None:
        import server
        with patch.object(server.threading, "Thread") as thread_cls:
            result = server._tv_action({"action": "on"})
        thread_cls.assert_called_once_with(target=firetv.on, daemon=True)
        thread_cls.return_value.start.assert_called_once()
        self.assertTrue(result["landing"])

    def test_a_caller_that_needs_the_answer_can_still_wait(self) -> None:
        import server
        with patch.object(server.threading, "Thread") as thread_cls:
            result = server._tv_action({"action": "on", "wait": True})
        thread_cls.assert_not_called()
        self.assertNotIn("landing", result)
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.MINI_HW)

    def test_tv_off_stays_synchronous(self) -> None:
        """Off is one key and confirms in about a second, and Chris expects
        the room dark when the answer comes back."""
        import server
        firetv.power(True)
        result = server._tv_action({"action": "off"})
        self.assertTrue(result["ok"])
        self.assertFalse(devmode.snapshot()["tv"]["power"])


class HomeScreenContractTests(unittest.TestCase):
    """Every way into the room lands on the same screen. Turning the TV on
    used to open the old /stage page while "go home" opened the OS, so which
    Jarvis Chris got depended on how he asked."""

    def setUp(self) -> None:
        devmode.reset()

    def test_home_is_the_os_not_the_old_stage_page(self) -> None:
        self.assertEqual(firetv.HOME_PATH, "/os")

    def test_turning_the_tv_on_opens_the_os(self) -> None:
        firetv.on()
        self.assertTrue(devmode.snapshot()["tv"]["page"].endswith("/os"))

    def test_the_server_and_firetv_agree_on_one_home_url(self) -> None:
        """Two copies of the URL is what let them drift apart."""
        import server
        self.assertEqual(server.STAGE_URL, firetv.HOME_URL)

    def test_the_kiosk_still_counts_both_pages_as_home(self) -> None:
        """/os hands off to /stage whenever a text card or image is shown, so
        a browser sitting on either one is home and must not be relaunched."""
        from homectl import kiosk
        self.assertTrue(kiosk._is_home("http://127.0.0.1:18130/os"))
        self.assertTrue(kiosk._is_home("http://127.0.0.1:18130/stage"))
        self.assertFalse(kiosk._is_home("https://youtube.com/watch?v=x"))
