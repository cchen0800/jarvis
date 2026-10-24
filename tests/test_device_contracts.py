from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports
from homectl import devmode, firetv, lights, microle, stage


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

    def test_all_means_the_bedroom_unless_another_room_is_named(self) -> None:
        """This used to assert the living room was hidden outright. Rooms
        replaced hiding on 2026-09-19: the lights are reachable now, and what
        protects the living room is that a command without a room named means
        the bedroom."""
        default = {item["name"] for item in lights.inventory()}
        self.assertNotIn("Living room lamp", default)
        living = {item["name"] for item in lights.inventory(room="living room")}
        self.assertIn("Living room lamp", living)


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
             patch.object(firetv, "power", return_value={"ok": True}) as power, \
             patch.object(firetv, "_key"), patch.object(firetv, "_keys"), \
             patch.object(firetv, "_settle"):
            result = firetv.switch_input("mini")
        power.assert_called_once_with(True)  # took the real path, not the shortcut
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
             patch.object(firetv, "_direct", return_value=False), \
             patch.object(firetv, "_keys", side_effect=fake_keys), \
             patch.object(firetv, "_key"), \
             patch.object(firetv, "_settle"), \
             patch.object(firetv.time, "sleep"):
            result = firetv.switch_input("mini", asked=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["via"], "picker")
        self.assertEqual(len(seen), 1, "the fast walk should run once, not twice")
        self.assertEqual(seen[0][1], ("KEYCODE_DPAD_UP",) * 6)

    def _a_tv_with_the_switch_service(self, landed, answer="Starting service: Intent { cmp=x }", moves=True):
        """The real path with adb stood in for: the request is written down,
        and the TV moves to the input it names two reads later."""
        sent, reads = [], {"n": 0}

        def adb(*args, **kw):
            sent.append(args)
            if "start-foreground-service" in args and moves and "Error" not in answer:
                landed["next"] = {2: "HW4", 3: "HW5", 4: "HW6"}[int(args[-1])]
                reads["n"] = 0
            return answer

        def current():
            reads["n"] += 1
            if landed.get("next") and reads["n"] > 2:
                landed["now"], landed["next"] = landed["next"], None
            return landed["now"]

        return sent, [patch.object(firetv.devmode, "faking", return_value=False),
                      patch.object(firetv, "_adb", side_effect=adb),
                      patch.object(firetv, "current_input", side_effect=current),
                      patch.object(firetv, "_route_changed"),
                      patch.object(firetv.time, "sleep")]

    def test_a_lit_tv_changes_input_with_one_request_and_no_key(self) -> None:
        """The picker walk cost three starts of `input` and two waits. The
        TV's own switch service takes one request, and no picker opens."""
        landed = {"now": "HW4"}
        sent, patches = self._a_tv_with_the_switch_service(landed)
        with patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "_key") as key, patch.object(firetv, "_keys") as keys, \
             patch.object(firetv, "_settle") as settle:
            for p in patches:
                p.start(); self.addCleanup(p.stop)
            result = firetv.switch_input("mini", asked=True)
        self.assertEqual(result, {"ok": True, "input": "hdmi 2 (the Mac Mini)", "via": "direct"})
        self.assertEqual(sent, [("shell", "am", "start-foreground-service", "-n", firetv.SWITCHER,
                                 "--ei", "inputType", "3")])
        key.assert_not_called()
        keys.assert_not_called()
        settle.assert_not_called()

    def test_each_socket_has_its_own_number_for_the_request(self) -> None:
        for which, number in (("hdmi1", "2"), ("hdmi2", "3"), ("hdmi3", "4")):
            landed = {"now": "HW5" if which != "hdmi2" else "HW4"}
            sent, patches = self._a_tv_with_the_switch_service(landed)
            with patch.object(firetv, "awake", return_value=True), patch.object(firetv, "_key"), \
                 patch.object(firetv, "_keys"), patch.object(firetv, "_settle"):
                for p in patches:
                    p.start()
                try:
                    result = firetv.switch_input(which, asked=True)
                finally:
                    for p in patches:
                        p.stop()
            self.assertEqual((result["via"], sent[0][-1]), ("direct", number), which)

    def test_a_tv_that_refuses_the_request_gets_the_picker(self) -> None:
        landed = {"now": "HW4"}
        sent, patches = self._a_tv_with_the_switch_service(landed, answer="Error: Requires permission")

        def walk(*names):
            landed["now"] = firetv.MINI_HW

        with patch.object(firetv, "awake", return_value=True), patch.object(firetv, "_key") as key, \
             patch.object(firetv, "_keys", side_effect=walk), patch.object(firetv, "_settle") as settle:
            for p in patches:
                p.start(); self.addCleanup(p.stop)
            result = firetv.switch_input("mini", asked=True)
        self.assertEqual(result["via"], "picker")
        settle.assert_called_once()
        self.assertEqual([c.args[0] for c in key.call_args_list], ["KEYCODE_TV_INPUT", "KEYCODE_DPAD_CENTER"])

    def test_a_tv_that_says_yes_and_does_not_move_gets_the_picker(self) -> None:
        landed = {"now": "HW4"}
        sent, patches = self._a_tv_with_the_switch_service(landed, moves=False)

        def walk(*names):
            landed["now"] = firetv.MINI_HW

        with patch.object(firetv, "awake", return_value=True), patch.object(firetv, "_key"), \
             patch.object(firetv, "_keys", side_effect=walk), patch.object(firetv, "_settle"):
            for p in patches:
                p.start(); self.addCleanup(p.stop)
            result = firetv.switch_input("mini", asked=True)
        self.assertEqual(result["via"], "picker")

    def test_a_dark_tv_is_woken_then_asked_at_once(self) -> None:
        """The switch service needs no settle, so the request goes the moment
        the panel is lit. The 7 s settle is for the picker's keys only: it
        came first until 2026-10-23, and cost every cold input change."""
        landed = {"now": "HW4"}
        sent, patches = self._a_tv_with_the_switch_service(landed)
        order = []
        lit = {"now": False}

        def adb_wakes(*args, **kw):
            if "start-foreground-service" in args:
                lit["now"] = True           # the request wakes the panel too
            return adb_real(*args, **kw)
        with patch.object(firetv, "awake", side_effect=lambda: lit["now"]), \
             patch.object(firetv, "power", side_effect=lambda on: order.append(("power", on)) or {"ok": True}), \
             patch.object(firetv, "_key", side_effect=lambda k: order.append(k)), \
             patch.object(firetv, "_keys"), \
             patch.object(firetv, "_settle", side_effect=lambda *a: order.append("settle")):
            for p in patches:
                p.start(); self.addCleanup(p.stop)
            adb_real = firetv._adb.side_effect
            firetv._adb.side_effect = adb_wakes
            result = firetv.switch_input("mini", asked=True)
        self.assertEqual(result["via"], "one request")
        self.assertEqual(order, [], "no key, no wake, no settle: the request did it all")

    def test_a_dark_tv_that_does_not_wake_is_not_switched(self) -> None:
        landed = {"now": "HW4"}
        sent, patches = self._a_tv_with_the_switch_service(landed, moves=False)
        with patch.object(firetv, "awake", return_value=False), \
             patch.object(firetv, "power", return_value={"ok": False, "error": "no"}), \
             patch.object(firetv, "_keys"), patch.object(firetv, "_settle"):
            for p in patches:
                p.start(); self.addCleanup(p.stop)
            result = firetv.switch_input("mini", asked=True)
        self.assertFalse(result["ok"])
        self.assertEqual(len(sent), 1, "one request, then the wake that failed; no picker")

    def test_a_real_switch_still_lands_on_the_wanted_socket(self) -> None:
        """asked=True throughout: a lit TV on HDMI 3 is Chris watching, and
        walking it back to the Mini unasked is the thing that is now refused.
        See test_the_tv_stays_on_what_hes_watching."""
        firetv.on()
        self.assertTrue(firetv.switch_input("hdmi3", asked=True)["ok"])
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.HDMI["hdmi3"])
        self.assertTrue(firetv.switch_input("mini", asked=True)["ok"])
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
        thread_cls.assert_called_once()
        self.assertTrue(thread_cls.call_args.kwargs["daemon"])
        thread_cls.return_value.start.assert_called_once()
        self.assertTrue(result["landing"])
        # The thread's work is firetv.on(), with every phone told it is waking.
        with patch.object(server.firetv, "on") as on:
            thread_cls.call_args.kwargs["target"]()
        on.assert_called_once()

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


class BorrowedLightContractTests(unittest.TestCase):
    """voicelight, attention and express all borrow the lights and give them
    back. A colour Chris asks for while they are holding one is his, and the
    hand-back must not undo it: that is why "make the lights yellow" used to
    flick yellow and snap back a second later."""

    YELLOW = {"r": 255, "g": 210, "b": 0}
    WARM = {"r": 255, "g": 170, "b": 90}

    def setUp(self) -> None:
        from homectl import express, voicelight
        devmode.reset()
        self.express, self.voicelight = express, voicelight
        # The room starts warm, and nothing is claimed yet: devmode.reset()
        # clears the registry, and the baseline is set as a hand-back so this
        # setUp's own command does not read as a look Chris chose.
        lights.set_light("all", on=True, color="warm", brightness=60,
                         claim_look=False)
        self.bars = voicelight.DEFAULT_LIGHTS.split(",")[0]

    def _colour(self, name=None):
        return lights.get_state(name or self.bars).get("color")

    def test_a_command_marks_the_light_as_chosen(self) -> None:
        before = time.time()
        lights.set_light(self.bars, on=True, color="yellow")
        self.assertGreater(lights.claimed_at(self.bars), before)

    def test_an_animation_frame_never_marks_a_light(self) -> None:
        # _paint is the per-frame path. If it claimed, every light would look
        # chosen and nothing would ever be handed back.
        light = lights.resolve(self.bars)
        lights.apply(light, on=True, color="0,255,0")
        self.assertEqual(lights.claimed_at(self.bars), 0.0)

    def test_a_hand_back_never_marks_a_light(self) -> None:
        saved = self.express._snapshot([self.bars])
        self.express._restore(saved)
        self.assertEqual(lights.claimed_at(self.bars), 0.0)

    def test_a_colour_set_while_borrowed_survives_the_hand_back(self) -> None:
        saved = self.express._snapshot([self.bars])
        lights.set_light(self.bars, on=True, color="yellow")
        self.express._restore(saved)
        self.assertEqual(self._colour(), self.YELLOW)

    def test_an_untouched_light_is_still_handed_back(self) -> None:
        saved = self.express._snapshot([self.bars])
        light = lights.resolve(self.bars)
        lights.apply(light, on=True, color="0,255,0")     # an orb frame
        self.express._restore(saved)
        self.assertEqual(self._colour(), self.WARM)

    def test_a_scene_counts_as_a_chosen_look(self) -> None:
        from homectl import presets
        before = time.time()
        presets.apply(presets.all_presets()[0]["name"])
        self.assertGreater(lights.claimed_at(self.bars), before)

    def test_a_frame_landing_after_the_command_is_undone(self) -> None:
        # The race: voicelight is already painting when the command lands, so
        # one sweep frame lands on top of the yellow. Nothing restores that
        # light afterwards, so the release has to re-assert what he asked for.
        vl = self.voicelight
        light = lights.resolve(self.bars)
        saved = self.express._snapshot([self.bars])
        lights.set_light(self.bars, on=True, color="yellow")
        lights.apply(light, on=True, color="240,122,82")   # a late orb frame
        self.assertNotEqual(self._colour(), self.YELLOW)
        # One pass of the release branch voicelight runs each frame.
        look = lights.claimed_look(self.bars)
        self.assertTrue(look, "the command's look was not remembered")
        lights.apply(light, **look)
        self.express._restore(saved)
        self.assertEqual(self._colour(), self.YELLOW)

    def test_the_remembered_look_keeps_brightness_too(self) -> None:
        lights.set_light(self.bars, on=True, color="yellow", brightness=35)
        self.assertEqual(lights.claimed_look(self.bars),
                         {"on": True, "color": "yellow", "brightness": 35})

    def test_voicelight_drops_a_light_the_moment_chris_takes_it(self) -> None:
        vl = self.voicelight
        vl.LISTEN_FLAG.parent.mkdir(parents=True, exist_ok=True)
        vl.SPEAK_FLAG.write_text("0")
        vl.LISTEN_FLAG.write_text(str(time.time() + 5))
        vl.start()
        try:
            time.sleep(0.5)                       # it takes over and snapshots
            self.assertNotEqual(self._colour(), self.WARM)   # painting the orb
            lights.set_light("all", on=True, color="yellow")
            time.sleep(0.5)                       # several frames go by
            self.assertEqual(self._colour(), self.YELLOW,
                             "the orb kept painting a light Chris had taken")
            vl.LISTEN_FLAG.write_text("0")
            time.sleep(1.8)                       # GRACE_S, then the hand-back
            self.assertEqual(self._colour(), self.YELLOW,
                             "the hand-back undid the colour Chris asked for")
        finally:
            vl.stop()
            time.sleep(0.3)


class ColourVocabularyContractTests(unittest.TestCase):
    """Whatever Chris calls a colour is a colour. The old table was 17 words,
    so anything outside it fell through to the model and came back a coin
    flip: understood once, refused the next time."""

    def test_the_room_table_outranks_the_css_name(self) -> None:
        # CSS yellow is 255,255,0, which reads sickly green on these bulbs.
        self.assertEqual(lights.parse_colour("yellow"), (255, 210, 0))
        self.assertEqual(lights.parse_colour("warm"), (255, 170, 90))

    def test_everyday_colour_words_all_resolve(self) -> None:
        for word in ("turquoise", "gold", "lavender", "maroon", "indigo",
                     "salmon", "navy", "olive", "mint", "peach", "burgundy",
                     "mustard", "emerald", "terracotta", "lilac", "charcoal"):
            with self.subTest(word=word):
                self.assertEqual(len(lights.parse_colour(word)), 3)

    def test_two_word_colours_survive_punctuation_stripping(self) -> None:
        self.assertEqual(lights.parse_colour("sky blue"), (135, 206, 235))
        self.assertEqual(lights.parse_colour("hot pink"), (255, 105, 180))

    def test_modifiers_shift_a_colour_the_right_way(self) -> None:
        base = lights.parse_colour("red")
        self.assertLess(sum(lights.parse_colour("dark red")), sum(base))
        self.assertGreater(sum(lights.parse_colour("pale red")), sum(base))

    def test_white_phrases_land_on_the_tuned_whites(self) -> None:
        self.assertEqual(lights.parse_colour("warm white"),
                         lights.NAMED_COLOURS["warm"])
        self.assertEqual(lights.parse_colour("cool white"),
                         lights.NAMED_COLOURS["coolwhite"])

    def test_filler_words_do_not_stop_a_colour_resolving(self) -> None:
        self.assertEqual(lights.parse_colour("a nice blue"), (0, 0, 255))
        self.assertEqual(lights.parse_colour("the color red"), (255, 0, 0))

    def test_rgb_survives_the_voice_lane_stripping_commas(self) -> None:
        # _fast_intent replaces punctuation with spaces before parsing.
        self.assertEqual(lights.parse_colour("255 0 120"), (255, 0, 120))
        self.assertEqual(lights.parse_colour("255,0,120"), (255, 0, 120))

    def test_things_that_are_not_colours_are_still_refused(self) -> None:
        # These must fall through to the brightness rules and the model.
        for word in ("50", "50 percent", "banana", "brighter", "loud", ""):
            with self.subTest(word=word):
                with self.assertRaises(ValueError):
                    lights.parse_colour(word)


class ClaimsCrossDaemonContractTests(unittest.TestCase):
    """The claim registry has to be readable from another process.

    voicelight runs inside the watcher daemon; the command that sets a light
    runs in the server (voice fast lane, phone) or the brain (MCP tool). While
    the registry was a module-level dict, the claim was written in one process
    and read in another, so it was always absent and the whole mechanism did
    nothing in production: "make all lights blue" turned the bulb blue and
    left the two lights at the TV cycling Jarvis's colours. Every earlier test
    passed because pytest runs it all in one process.
    """

    def setUp(self) -> None:
        devmode.reset()
        self.addCleanup(lights.clear_claims)

    def _in_a_fresh_process(self, code: str) -> str:
        import subprocess
        import sys
        from homectl import config
        return subprocess.run(
            [sys.executable, "-c", "import os\n"
             "os.environ['JARVIS_PROFILE'] = 'dev'\n" + code],
            capture_output=True, text=True, timeout=60,
            cwd=str(config.APP_DIR)).stdout.strip()

    def test_a_claim_written_here_is_visible_in_another_process(self) -> None:
        lights.set_light("Chris Light Bars", on=True, color="blue")
        seen = self._in_a_fresh_process(
            "from homectl import lights\n"
            "print(lights.claimed_at('Chris Light Bars'))")
        self.assertNotEqual(seen, "0.0",
                            "the claim did not survive the process boundary")
        self.assertGreater(float(seen), 0.0)

    def test_the_look_survives_the_process_boundary_too(self) -> None:
        # voicelight re-asserts this look when it lets a light go, so it has
        # to cross the boundary as well, not just the timestamp.
        lights.set_light("Chris Light Bars", on=True, color="blue",
                         brightness=40)
        seen = self._in_a_fresh_process(
            "from homectl import lights\n"
            "print(sorted(lights.claimed_look('Chris Light Bars').items()))")
        self.assertIn("'color', 'blue'", seen)
        self.assertIn("'brightness', 40", seen)

    def test_a_claim_written_elsewhere_is_visible_here(self) -> None:
        self._in_a_fresh_process(
            "from homectl import lights\n"
            "lights.set_light('Chris Light Bars', on=True, color='blue')\n"
            "print('done')")
        self.assertGreater(lights.claimed_at("Chris Light Bars"), 0.0)

    def test_a_hand_back_in_another_process_still_claims_nothing(self) -> None:
        seen = self._in_a_fresh_process(
            "from homectl import lights\n"
            "lights.set_light('Chris Light Bars', on=True, color='blue',\n"
            "                 claim_look=False)\n"
            "print(lights.claimed_at('Chris Light Bars'))")
        self.assertEqual(seen, "0.0")
        self.assertEqual(lights.claimed_at("Chris Light Bars"), 0.0)

    def test_the_cache_notices_a_write_by_someone_else(self) -> None:
        lights.set_light("Chris Light Bars", on=True, color="blue")
        first = lights.claimed_at("Chris Light Bars")
        self._in_a_fresh_process(
            "from homectl import lights\n"
            "lights.set_light('Chris Light Bars', on=True, color='red')\n")
        self.assertGreater(lights.claimed_at("Chris Light Bars"), first,
                           "a stale cache hid another daemon's claim")

    def test_one_daemons_claim_does_not_erase_anothers(self) -> None:
        lights.set_light("Chris Light Bars", on=True, color="blue")
        self._in_a_fresh_process(
            "from homectl import lights\n"
            "lights.set_light('Bedroom bulb', on=True, color='red')\n")
        self.assertGreater(lights.claimed_at("Chris Light Bars"), 0.0)
        self.assertGreater(lights.claimed_at("Bedroom bulb"), 0.0)


class MicrophoneRoleContractTests(unittest.TestCase):
    """One room, one open microphone, and a loan that always ends.

    These pin homectl/microle.py rather than ears.py, because the rule is
    what matters and it must be testable without numpy, websockets or a
    sound card. Every one of these was a way the room could end up with two
    live microphones, or with none.
    """

    DOCK = "dock-phone"
    GUEST = "guest-phone"

    def claim(self, id_, borrowing=False, ready=True):
        return {"id": id_, "borrowing": borrowing, "ready": ready}

    def test_the_pinned_phone_is_the_ears_and_others_only_watch(self) -> None:
        seen = microle.holder(
            [self.claim(self.DOCK), self.claim(self.GUEST)], self.DOCK)
        self.assertEqual(seen, self.DOCK)

    def test_any_phone_can_borrow_the_microphone_from_the_pinned_one(self) -> None:
        seen = microle.holder(
            [self.claim(self.DOCK), self.claim(self.GUEST, borrowing=True)],
            self.DOCK)
        self.assertEqual(seen, self.GUEST, "a tap must beat the standing pin")

    def test_giving_it_back_returns_the_microphone_to_the_pinned_phone(self) -> None:
        """The whole point of a temporary microphone: nobody has to remember."""
        seen = microle.holder(
            [self.claim(self.DOCK), self.claim(self.GUEST, borrowing=False)],
            self.DOCK)
        self.assertEqual(seen, self.DOCK)

    def test_a_borrower_that_hung_up_leaves_no_trace(self) -> None:
        """Closing the app removes the claim, and that is the only release
        the phone is required to perform."""
        seen = microle.holder([self.claim(self.DOCK)], self.DOCK)
        self.assertEqual(seen, self.DOCK)

    def test_the_newest_borrower_wins_so_two_phones_never_both_listen(self) -> None:
        seen = microle.holder(
            [self.claim("first", borrowing=True),
             self.claim("second", borrowing=True)], self.DOCK)
        self.assertEqual(seen, "second")

    def test_exactly_one_phone_can_ever_hold_the_microphone(self) -> None:
        crowd = [self.claim(self.DOCK), self.claim(self.GUEST, borrowing=True),
                 self.claim("third"), self.claim("fourth", borrowing=True)]
        winner = microle.holder(crowd, self.DOCK)
        holders = [c for c in crowd if c["id"] == winner]
        self.assertEqual(len(holders), 1)

    def test_the_minis_own_microphone_holds_the_room_over_the_pinned_phone(self) -> None:
        seen = microle.holder(
            [self.claim(self.DOCK), self.claim(microle.LOCAL_ID)], self.DOCK)
        self.assertEqual(seen, microle.LOCAL_ID)

    def test_a_borrowing_phone_still_beats_the_minis_own_microphone(self) -> None:
        """Chris taps the button standing in the doorway. The USB mic in the
        bedroom must not out-argue him, and the loan ends on its own."""
        seen = microle.holder(
            [self.claim(microle.LOCAL_ID), self.claim(self.GUEST, borrowing=True)],
            self.DOCK)
        self.assertEqual(seen, self.GUEST)

    def test_a_silent_local_microphone_never_takes_the_room(self) -> None:
        """macOS answers a denied microphone with perfect silence, so an
        unproven local mic must not displace a working phone."""
        seen = microle.holder(
            [self.claim(self.DOCK), self.claim(microle.LOCAL_ID, ready=False)],
            self.DOCK)
        self.assertEqual(seen, self.DOCK)

    def test_a_pin_naming_an_absent_phone_leaves_nobody_listening(self) -> None:
        """Better a deaf room than a bedroom microphone handed to whichever
        page happens to be open."""
        self.assertIsNone(microle.holder([self.claim(self.GUEST)], self.DOCK))

    def test_a_borrower_is_heard_even_when_the_pinned_phone_is_away(self) -> None:
        seen = microle.holder(
            [self.claim(self.GUEST, borrowing=True)], self.DOCK)
        self.assertEqual(seen, self.GUEST)

    def test_with_nothing_pinned_the_first_phone_to_connect_is_the_ears(self) -> None:
        """A fresh install has to work before anyone configures anything."""
        seen = microle.holder([self.claim("first"), self.claim("second")], "")
        self.assertEqual(seen, "first")

    def test_an_empty_room_has_no_ears(self) -> None:
        self.assertIsNone(microle.holder([], self.DOCK))
        self.assertIsNone(microle.holder([], ""))


class RetiredKioskContractTests(unittest.TestCase):
    """The kiosk is retired and BurseStage.app owns the screen.

    There were two independent ways to launch that Chrome, and disabling one
    of them was not enough: firetv.on() relaunched it on top of the appliance,
    the stage page then ran without its native bridge, and the browser panel
    silently degraded to an iframe that real sites refuse to load. Nothing
    about that failure looked like a launched browser, which is why it needed
    a screenshot to find and why it needs a test to stay found.
    """

    def test_no_path_relaunches_the_kiosk_while_it_is_retired(self) -> None:
        from homectl import firetv, kiosk
        self.assertFalse(kiosk.ENABLED,
                         "the kiosk is retired; this suite assumes it")
        with patch.object(firetv.subprocess, "run") as run:
            self.assertFalse(firetv._launch_kiosk("http://127.0.0.1:18130/os"))
        run.assert_not_called()

    def test_show_page_says_so_rather_than_failing_silently(self) -> None:
        from homectl import devmode, firetv
        devmode.reset()
        with (patch.object(firetv, "switch_input"),
              patch.object(firetv.devmode, "faking", return_value=False)):
            out = firetv.show_page("https://example.com")
        self.assertFalse(out["ok"])
        self.assertIn("retired", out["why"])

    def test_the_switch_is_one_switch(self) -> None:
        """Both doors read kiosk.ENABLED, not two copies of an env var."""
        from homectl import firetv
        import inspect
        src = inspect.getsource(firetv._launch_kiosk)
        self.assertIn("kiosk.ENABLED", src)

