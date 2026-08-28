from __future__ import annotations

import statistics
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede server/actuator imports
import server
from homectl import firetv, live, stage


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

    def test_live_tv_home_means_jarvis_home_not_fire_os_home(self) -> None:
        tools = live.Tools()
        with (patch.object(firetv, "jarvis_home", return_value={"ok": True}) as jarvis,
              patch.object(firetv, "home") as fire_home):
            self.assertEqual(tools._tv({"action": "home"}), {"ok": True})
        jarvis.assert_called_once_with()
        fire_home.assert_not_called()

    def test_fire_tv_launcher_requires_the_explicit_fire_home_action(self) -> None:
        tools = live.Tools()
        with (patch.object(firetv, "jarvis_home") as jarvis,
              patch.object(firetv, "home", return_value={"ok": True}) as fire_home):
            self.assertEqual(tools._tv({"action": "fire_home"}), {"ok": True})
        fire_home.assert_called_once_with()
        jarvis.assert_not_called()

    def test_room_api_tv_home_uses_the_same_jarvis_home_contract(self) -> None:
        expected = {"ok": True, "screen": "home"}
        with (patch.object(server, "_tv_acted"),
              patch.object(firetv, "jarvis_home",
                           return_value=expected) as jarvis,
              patch.object(firetv, "home") as fire_home):
            self.assertEqual(server._tv_action({"action": "home"}), expected)
        jarvis.assert_called_once_with()
        fire_home.assert_not_called()


if __name__ == "__main__":
    unittest.main()
