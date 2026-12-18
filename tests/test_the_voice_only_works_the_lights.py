"""Chris, 2026-12-18: "No stage please. Just voice commands for light."

With the setting "Voice: lights only" on, saying Jarvis and a light command
changes the lights and does nothing else: nothing on the TV (no wake
screen, no Home), no paused video, no live session, no model, and nothing
said back. Any other sentence is let go. The ear listens even with the
room's switch off, so the morning brief and spoken reminders stay quiet.
"""
from __future__ import annotations

import unittest
from unittest import mock

import numpy as np

from tests import support  # noqa: F401  (dev profile before any actuator import)
import ears
import server
from homectl import devmode, settings, standby


class TheLanes(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def lane(self, text: str):
        return server._fast_intent(text, speak=False, lights_only=True)

    def test_a_light_command_runs(self) -> None:
        with mock.patch.object(server.lights, "set_light") as set_light:
            self.assertEqual(self.lane("turn the lights off"), "Lights off.")
        set_light.assert_called_once()

    def test_nothing_but_the_lights(self) -> None:
        for said in ("turn off the tv", "what time is it", "pause",
                     "play some music", "go home", "previous answer"):
            with self.subTest(said=said):
                self.assertIsNone(self.lane(said))

    def test_the_door_passes_the_switch(self) -> None:
        with mock.patch.object(server, "_fast_intent", return_value=None) as lane:
            server.ask_fast("turn off the tv", speak=False, lights_only=True)
        self.assertIs(lane.call_args.kwargs["lights_only"], True)

    def test_the_setting_is_off_until_he_turns_it_on(self) -> None:
        row = next(r for r in settings.SCHEMA if r["name"] == "voice_lights_only")
        self.assertIs(row["default"], False)


class TheEarLeavesTheTVAlone(unittest.TestCase):

    def test_no_wake_screen_and_no_home(self) -> None:
        with mock.patch.object(ears, "lights_only", return_value=True), \
             mock.patch.object(ears, "_post") as post, \
             mock.patch.object(ears, "_get") as get:
            ears._pop_os()
            ears._go_home("silence")
        post.assert_not_called()
        get.assert_not_called()


class _Socket:
    remote_address = ("127.0.0.1", 5000)

    def __init__(self) -> None:
        self.sent: list = []

    async def send(self, msg) -> None:
        self.sent.append(msg)


class OneSentence(unittest.IsolatedAsyncioTestCase):

    async def said(self, text: str, matched: bool) -> list:
        session = ears.Session(ws=_Socket())
        session.utter = [np.full(ears.RATE, 2000, dtype=np.int16)]
        session.utter_s, session.silence_s = 1.0, 0.0
        brain = mock.Mock()
        brain.ready.return_value = True
        brain.transcribe = mock.AsyncMock(return_value=text)
        calls = []

        def post(path, body, timeout):
            calls.append((path, body))
            return {"ok": True, "matched": matched, "answer": "Lights off." if matched else ""}

        with mock.patch.object(ears, "lights_only", return_value=True), \
             mock.patch.object(ears, "BRAIN", brain), \
             mock.patch.object(ears, "_post", side_effect=post), \
             mock.patch.object(ears, "live_enabled", return_value=True), \
             mock.patch.object(ears.Session, "_heard_voice", return_value={}), \
             mock.patch.object(ears.Session, "run_live") as live:
            await session.finish_utterance()
        live.assert_not_called()
        return calls

    async def test_a_light_command_goes_to_the_lights_lane_only(self) -> None:
        calls = await self.said("Jarvis, turn the lights off", matched=True)
        self.assertEqual([c[0] for c in calls], ["/ask/fast"])
        self.assertEqual(calls[0][1]["lights_only"], True)
        self.assertEqual(calls[0][1]["speak"], False)

    async def test_anything_else_is_let_go(self) -> None:
        calls = await self.said("Jarvis, what is the weather", matched=False)
        self.assertEqual([c[0] for c in calls], ["/ask/fast"],
                         "no model, no live session, nothing said")


class TheSwitchOffStillHearsTheLights(unittest.IsolatedAsyncioTestCase):

    async def test_off_and_lights_only_still_scores(self) -> None:
        session = ears.Session(ws=_Socket())
        chunk = np.zeros(1280, dtype=np.int16)
        with mock.patch.object(standby, "is_off", return_value=True), \
             mock.patch.object(ears, "lights_only", return_value=False):
            await session.on_chunk(chunk)
        self.assertEqual(session.state, "idle")
        with mock.patch.object(standby, "is_off", return_value=True), \
             mock.patch.object(ears, "lights_only", return_value=True), \
             mock.patch.object(ears, "BRAIN") as brain:
            brain.wake.predict.return_value = {"hey_jarvis": 0.0}
            try:
                await session.on_chunk(chunk)
            except Exception:
                pass
        self.assertTrue(brain.method_calls or brain.wake.method_calls,
                        "with lights only, the switch off does not stop the ear")


if __name__ == "__main__":
    unittest.main()
