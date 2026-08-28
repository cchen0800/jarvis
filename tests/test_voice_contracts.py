from __future__ import annotations

import statistics
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede server/actuator imports
import server
from homectl import devmode, firetv, live, stage
from homectl.voice_intents import is_go_home_command


class VoiceFastPathContractTests(unittest.TestCase):
    HOME_PHRASES = (
        "jarvis go home",
        "go back home",
        "show the home screen",
        "open jarvis ui on the tv",
        "please load the interface",
    )

    def test_home_phrases_are_deterministic_fast_lane_commands(self) -> None:
        with patch.object(server.threading, "Thread") as thread_cls:
            for phrase in self.HOME_PHRASES:
                with self.subTest(phrase=phrase):
                    self.assertEqual(server._fast_intent(phrase, speak=False), "Home.")
                    state = stage.state()
                    self.assertEqual(state["kind"], "os")
                    self.assertEqual(state["payload"], {"screen": "home"})
            self.assertEqual(thread_cls.return_value.start.call_count,
                             len(self.HOME_PHRASES))

    def test_exact_go_home_request_never_calls_the_model(self) -> None:
        with (patch.object(server.threading, "Thread"),
              patch.object(server.config, "update_state"),
              patch.object(server, "_schedule_room_snapshot_refresh"),
              patch.object(server.speech, "say_cached")):
            result = server.ask("Jarvis, go home", speak=False)
        self.assertEqual(result["source"], "fast-path")
        self.assertEqual(result["answer"], "Home.")

    def test_home_state_dispatch_has_an_instant_latency_budget(self) -> None:
        timings = []
        with patch.object(server.threading, "Thread"):
            for _ in range(100):
                started = time.perf_counter()
                server._fast_intent("jarvis go home", speak=False)
                timings.append(time.perf_counter() - started)
        p95 = statistics.quantiles(timings, n=20)[18]
        self.assertLess(p95, 0.025, f"home dispatch p95 was {p95:.3f}s")

    def test_home_acknowledgement_is_prewarmed(self) -> None:
        self.assertIn("Home.", server.FAST_SPEECH_PREWARM)

    def test_zero_percent_voice_command_means_off(self) -> None:
        with patch.object(server.lights, "set_light") as set_light:
            answer = server._fast_intent("set the lights to zero percent",
                                         speak=False)
        self.assertEqual(answer, "Lights off.")
        set_light.assert_called_once_with("all", on=False)

    def test_one_through_100_percent_voice_commands_are_exact(self) -> None:
        with patch.object(server.lights, "set_light") as set_light:
            for level in range(1, 101):
                with self.subTest(level=level):
                    set_light.reset_mock()
                    answer = server._fast_intent(
                        f"set the lights to {level} percent", speak=False)
                    self.assertEqual(answer, f"Brightness {level}.")
                    set_light.assert_called_once_with(
                        "all", on=True, brightness=level)

    def test_spoken_brightness_numbers_stay_on_the_fast_lane(self) -> None:
        examples = {"one": 1, "eleven": 11, "twenty": 20,
                    "twenty one": 21, "fifty": 50,
                    "ninety nine": 99, "one hundred": 100}
        with patch.object(server.lights, "set_light") as set_light:
            for words, level in examples.items():
                with self.subTest(words=words):
                    set_light.reset_mock()
                    answer = server._fast_intent(
                        f"set the lights to {words} percent", speak=False)
                    self.assertEqual(answer, f"Brightness {level}.")
                    set_light.assert_called_once_with(
                        "all", on=True, brightness=level)

    def test_unrelated_home_word_does_not_trigger_navigation(self) -> None:
        self.assertIsNone(server._fast_intent("how far is home", speak=False))

    def test_live_go_home_is_a_dedicated_immediate_tool(self) -> None:
        tools = live.Tools()
        expected = {"ok": True, "screen": "home"}
        with patch.object(tools, "_server_post",
                          return_value=expected) as post:
            self.assertEqual(tools.run("go_home", {}), {"result": expected})
        post.assert_called_once_with("/home", {}, timeout=5)

    def test_live_tv_schema_cannot_confuse_home_with_fire_home(self) -> None:
        declarations = live.TOOLS[1]["function_declarations"]
        by_name = {item["name"]: item for item in declarations}
        self.assertIn("go_home", by_name)
        actions = by_name["tv"]["parameters"]["properties"]["action"]["enum"]
        self.assertNotIn("home", actions)
        self.assertIn("fire_home", actions)

    def test_legacy_live_tv_home_routes_to_the_dedicated_action(self) -> None:
        tools = live.Tools()
        expected = {"ok": True, "screen": "home"}
        with patch.object(tools, "_go_home", return_value=expected) as go_home:
            self.assertEqual(tools._tv({"action": "home"}), expected)
        go_home.assert_called_once_with({})

    def test_fire_tv_launcher_requires_the_explicit_fire_home_action(self) -> None:
        tools = live.Tools()
        with (patch.object(firetv, "jarvis_home") as jarvis,
              patch.object(firetv, "home", return_value={"ok": True}) as fire_home):
            self.assertEqual(tools._tv({"action": "fire_home"}), {"ok": True})
        fire_home.assert_called_once_with()
        jarvis.assert_not_called()

    def test_room_api_tv_home_uses_the_same_jarvis_home_contract(self) -> None:
        expected = {"ok": True, "screen": "home"}
        with patch.object(server, "_go_home_action",
                          return_value=expected) as go_home:
            self.assertEqual(server._tv_action({"action": "home"}), expected)
        go_home.assert_called_once_with()

    def test_go_home_action_publishes_before_starting_tv_work(self) -> None:
        events = []
        shown = {"version": 42}
        with (patch.object(server.stage, "show",
                           side_effect=lambda *a: events.append("show") or shown),
              patch.object(server, "_tv_acted",
                           side_effect=lambda: events.append("acted")),
              patch.object(server.threading, "Thread") as thread_cls):
            thread_cls.return_value.start.side_effect = lambda: events.append("start")
            out = server._go_home_action()
        self.assertEqual(events, ["show", "acted", "start"])
        self.assertEqual(out, {"ok": True, "screen": "home",
                               "stage_version": 42, "started": True})
        # The off-thread half is _home_offthread, not _ensure_stage alone:
        # publishing state does not reach a kiosk tab that has navigated away
        # to a full page, so the browser has to be driven home as well.
        thread_cls.assert_called_once_with(target=server._home_offthread,
                                           daemon=True)

    def test_home_offthread_shows_the_tab_before_the_slow_hardware(self) -> None:
        """Order matters, and it is browser first. Swapping the tab over CDP is
        instant and is what "go home" means to Chris; the panel wake and input
        switch can take ~20 s on a cold picker walk, and usually have nothing
        to do. Doing the hardware first left the video up and read as broken."""
        order = []
        with (patch.object(server, "_ensure_stage",
                           side_effect=lambda: order.append("panel")),
              patch.object(server.kiosk, "go_home",
                           side_effect=lambda url: order.append(f"tab:{url}"))):
            server._home_offthread()
        self.assertEqual(order, [f"tab:http://127.0.0.1:{server.PORT}/os", "panel"])

    def test_home_still_fixes_the_panel_even_if_the_browser_step_fails(self) -> None:
        """The kiosk can be down or CDP can refuse. The wake and input switch
        must still run, or "go home" leaves a dark TV on the wrong input."""
        order = []
        with (patch.object(server, "_ensure_stage",
                           side_effect=lambda: order.append("panel")),
              patch.object(server.kiosk, "go_home",
                           side_effect=RuntimeError("kiosk down"))):
            server._home_offthread()
        self.assertEqual(order, ["panel"])

    def test_one_breath_home_survives_a_mangled_wake_word(self) -> None:
        self.assertTrue(is_go_home_command("trevor burrus, go home."))
        self.assertTrue(is_go_home_command("Jarvis, take me back home"))
        self.assertTrue(is_go_home_command("open the Jarvis home screen"))
        self.assertFalse(is_go_home_command("how far is home"))


class ScreenTruthContractTests(unittest.TestCase):
    """The line that rides with every question must describe the panel Chris
    is looking at, not just the stage the Mini is painting into it."""

    def setUp(self) -> None:
        devmode.reset()
        stage.show("text", {"title": "Rent", "body": "due friday"})

    def test_a_dark_panel_is_never_described_as_showing_the_stage(self) -> None:
        firetv.power(False)
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("off", line)
        self.assertNotIn("The TV is on", line)
        self.assertIn("Rent", line)          # the stage is still reported

    def test_night_mode_reads_as_one_state_not_two(self) -> None:
        stage.show("black")
        firetv.power(False)
        server._tv_observe()
        self.assertEqual(server._screen_line(),
                         "The TV is off and blacked out for night mode.")

    def test_a_live_mini_input_names_the_stage(self) -> None:
        firetv.on()
        stage.show("text", {"title": "Rent", "body": "due friday"})
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("The TV is on and showing the Mac Mini", line)
        self.assertIn("Rent", line)

    def test_another_input_says_chris_cannot_see_the_stage(self) -> None:
        firetv.on()
        firetv.switch_input("hdmi1")
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("HDMI 1", line)
        self.assertIn("cannot see your stage", line)

    def test_an_unreachable_tv_reports_unknown_rather_than_guessing(self) -> None:
        with patch.object(server.firetv, "awake", return_value=None):
            server._tv_observe()
        line = server._screen_line()
        self.assertIn("unknown", line)
        self.assertNotIn("The TV is on", line)

    def test_a_stale_poll_expires_instead_of_freezing_on_old_news(self) -> None:
        firetv.on()
        server._tv_observe()
        server._TV_SEEN.update(at=time.time() - server.TV_SEEN_MAX_AGE - 1)
        self.assertIn("unknown", server._screen_line())

    def test_the_wake_watcher_is_what_keeps_the_cache_warm(self) -> None:
        firetv.power(False)
        server._TV_SEEN.update(awake=None, input=None, at=0.0)
        with patch.object(server.time, "sleep", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                server._tv_wake_worker()
        self.assertIs(server._tv_seen()["awake"], False)


if __name__ == "__main__":
    unittest.main()
