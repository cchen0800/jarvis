"""A sentence the regex lanes miss by one word gets a guess, not a wait.

Every lane in test_a_room_command_does_not_wait_on_the_model.py was a
sentence that already had a lane and missed it by a word, and each one cost
nine to twenty-four seconds through the brain. Regex cannot chase every
phrasing. Jev (homectl/jev.py) is a tenth-of-a-second guess at which lane
Chris meant; lanepick.py turns the guess into a decision; server.py runs a
sure decision the way the regex lane would have.

The contracts here are the ones that make it safe to have in the room:

- No key, or the toggle off, and nothing is called. The room is unchanged.
- A failure of any kind falls through to the brain. Nothing raises.
- Only a SURE guess about the lights, music or TV is acted on.
- It never silences him. "Not for Jarvis" is written down and nothing more.
- The guess is capped far below the brain, so it cannot eat the budget.
"""
from __future__ import annotations

import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import config, devmode, jev, lanepick, settings


def wire(lane: str, lane_conf: float = 0.9, for_jarvis: float = 0.9,
         **subs) -> dict:
    """A Jev reply shaped the way jev.ask() returns it. `subs` are the
    sub-questions: light_action=("dimmer", 0.9) and so on."""
    a = {"lane": {"type": "choice", "choice": lane,
                  "probabilities": {lane: lane_conf}, "confidence": lane_conf},
         "for_jarvis": {"type": "noul", "noul": for_jarvis}}
    for name, spec in subs.items():
        if len(spec) == 3:
            # (choice, confidence, full probability split)
            choice, conf, probs = spec
        else:
            choice, conf = spec
            probs = {choice: conf}
        a[name] = {"type": "choice", "choice": choice,
                   "probabilities": probs, "confidence": conf}
    return {"answers": a, "model": "jev-test", "ms": 90,
            "usage": {"input_tokens": 200, "output_tokens": 12}}


_REAL_FAKING = devmode.faking


class Keyed(unittest.TestCase):
    """Jev on, with a key, the panel at its defaults, and a scratch log."""

    def setUp(self) -> None:
        devmode.reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "jev.jsonl"
        patches = [
            # The laptop's own .env pins JEV_MODEL; the tests assert the
            # defaults, so they must not read it.
            mock.patch.dict(config.ENV, {"TYPESAFE_API_KEY": "test-key",
                                         "JEV_MODEL": "", "JEV_TIMEOUT_S": ""}),
            mock.patch.object(settings, "_stored", return_value={}),
            mock.patch.object(lanepick, "LOG", self.log),
            # The simulator keeps Jev off; these tests supply a fake Jev.
            # Only Jev: every other part of the room stays simulated.
            mock.patch.object(lanepick.devmode, "faking",
                              side_effect=lambda part: False if part == "jev"
                              else _REAL_FAKING(part)),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def logged(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(l) for l in self.log.read_text().splitlines() if l]


class TheWireTests(Keyed):

    def _fake_open(self, reply: bytes, seen: dict):
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=None):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["body"] = json.loads(req.data)
            seen["timeout"] = timeout
            return Resp(reply)
        return opener

    def test_the_request_is_the_documented_one(self) -> None:
        seen: dict = {}
        reply = json.dumps({"model": "jev-1.13.0", "answers": {
            "lane": {"type": "choice", "choice": "lights",
                     "probabilities": {"lights": 0.9}, "confidence": 0.88}},
            "usage": {"input_tokens": 50, "output_tokens": 3}}).encode()
        with mock.patch.object(jev, "_open", self._fake_open(reply, seen)):
            out = jev.ask({"heard": "darker"}, {"lane": jev.choice("?", {"lights": None})})
        self.assertEqual(seen["url"], "https://api.typesafe.ai/v1/systemone")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertEqual(seen["body"]["model"], "jev-latest")
        self.assertEqual(seen["body"]["state"], {"heard": "darker"})
        self.assertEqual(seen["body"]["questions"]["lane"]["type"], "choice")
        self.assertEqual(out["answers"]["lane"]["choice"], "lights")
        self.assertEqual(out["model"], "jev-1.13.0")
        self.assertEqual(out["usage"]["input_tokens"], 50)
        self.assertIsInstance(out["ms"], int)

    def test_the_guess_is_capped_far_below_the_brain(self) -> None:
        """A guess that could take longer than the brain is not a guess."""
        seen: dict = {}
        with mock.patch.object(jev, "_open", self._fake_open(b'{"answers":{}}', seen)):
            jev.ask("x", {})
        self.assertLessEqual(seen["timeout"], 2.0)
        self.assertLessEqual(jev.timeout_s(), 2.0)

    def test_every_failure_is_one_exception(self) -> None:
        def denied(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 401, "nope", None,
                                         io.BytesIO(b'{"error":"bad key"}'))

        def gone(req, timeout=None):
            raise TimeoutError("timed out")

        def garbage(req, timeout=None):
            return io.BytesIO(b"<html>")

        for opener, word in ((denied, "HTTP 401"), (gone, "unreachable"),
                             (garbage, "JSON")):
            with self.subTest(word=word), \
                    mock.patch.object(jev, "_open", opener), \
                    self.assertRaises(jev.JevError) as caught:
                jev.ask("x", {})
            self.assertIn(word, str(caught.exception))

    def test_no_key_means_no_call(self) -> None:
        with mock.patch.dict(config.ENV, {"TYPESAFE_API_KEY": ""}), \
                mock.patch.dict("os.environ", {"TYPESAFE_API_KEY": ""}), \
                mock.patch.object(jev, "_open") as opener:
            with self.assertRaises(jev.JevError):
                jev.ask("x", {})
            self.assertFalse(lanepick.enabled())
            self.assertIsNone(lanepick.decide("make it darker in here"))
            opener.assert_not_called()

    def test_the_simulator_keeps_it_off(self) -> None:
        """A test run must never leave the machine. With a real key in the
        laptop's .env, a timing test paid 250 ms for a network call."""
        called = mock.MagicMock()
        with mock.patch.object(lanepick.devmode, "faking",
                               side_effect=lambda part: True if part == "jev"
                               else _REAL_FAKING(part)):
            self.assertFalse(lanepick.enabled())
            self.assertIsNone(lanepick.decide("make it darker", ask=called))
        called.assert_not_called()

    def test_the_panel_toggle_turns_it_off(self) -> None:
        with mock.patch.object(settings, "_stored", return_value={"jev": False}):
            called = mock.MagicMock()
            self.assertIsNone(lanepick.decide("make it darker", ask=called))
            called.assert_not_called()


class TheDecisionTests(Keyed):

    def test_a_sure_room_command_is_sure(self) -> None:
        d = lanepick.decide("can you make it a little darker in here",
                            ask=lambda s, q: wire("lights", light_action=("dimmer", 0.92)))
        self.assertEqual((d["lane"], d["action"]), ("lights", "dimmer"))
        self.assertTrue(d["sure"])
        self.assertEqual(d["model"], "jev-test")

    def test_an_unsure_guess_is_not_acted_on(self) -> None:
        low_lane = lanepick.decide("turn it down", ask=lambda s, q: wire(
            "lights", lane_conf=0.6, light_action=("dimmer", 0.95)))
        low_action = lanepick.decide("turn it down", ask=lambda s, q: wire(
            "lights", light_action=("dimmer", 0.6)))
        self.assertFalse(low_lane["sure"])
        self.assertFalse(low_action["sure"])

    def test_the_bar_is_the_panel_setting(self) -> None:
        reply = lambda s, q: wire("music", lane_conf=0.7, music_action=("pause", 0.7))
        self.assertFalse(lanepick.decide("shush", ask=reply)["sure"])
        with mock.patch.object(settings, "_stored", return_value={"jev_confidence": 0.6}):
            self.assertTrue(lanepick.decide("shush", ask=reply)["sure"])

    def test_other_is_not_an_action(self) -> None:
        d = lanepick.decide("do the thing with the lights",
                            ask=lambda s, q: wire("lights", light_action=("other", 0.99)))
        self.assertFalse(d["sure"])

    def test_a_question_or_a_website_goes_to_the_brain(self) -> None:
        for lane in ("question", "browse", "other"):
            d = lanepick.decide("what is the capital of peru",
                                ask=lambda s, q: wire(lane, lane_conf=0.99))
            self.assertFalse(d["sure"], lane)
            self.assertIsNone(d["action"])

    def test_a_colour_needs_a_name_he_can_set(self) -> None:
        purple = lanepick.decide("give the room a purple vibe", ask=lambda s, q: wire(
            "lights", light_action=("colour", 0.9), light_colour=("purple", 0.9)))
        self.assertTrue(purple["sure"])
        self.assertEqual(purple["colour"], "purple")
        none = lanepick.decide("make the lights a colour", ask=lambda s, q: wire(
            "lights", light_action=("colour", 0.9), light_colour=("none", 0.9)))
        self.assertFalse(none["sure"])
        unknown = lanepick.decide("make the lights sparkly", ask=lambda s, q: wire(
            "lights", light_action=("colour", 0.9), light_colour=("sparkle", 0.9)))
        self.assertFalse(unknown["sure"])

    def test_a_colour_split_between_twins_still_runs(self) -> None:
        """Purple 0.78, violet 0.19: Jev is 0.76 sure of the pick and 0.98
        sure a colour was named. The second number is the one that counts."""
        d = lanepick.decide("give the room a purple vibe", ask=lambda s, q: wire(
            "lights", light_action=("colour", 0.99),
            light_colour=("purple", 0.76, {"purple": 0.78, "violet": 0.19,
                                           "none": 0.02, "magenta": 0.01})))
        self.assertTrue(d["sure"])
        self.assertEqual(d["colour"], "purple")

    def test_a_colour_jev_doubts_was_named_does_not_run(self) -> None:
        d = lanepick.decide("make the lights nice", ask=lambda s, q: wire(
            "lights", light_action=("colour", 0.9),
            light_colour=("blue", 0.5, {"blue": 0.5, "none": 0.45, "white": 0.05})))
        self.assertFalse(d["sure"])
        self.assertIsNone(d["colour"])

    def test_an_option_jev_invents_is_not_an_action(self) -> None:
        d = lanepick.decide("lights", ask=lambda s, q: wire(
            "lights", light_action=("explode", 0.99)))
        self.assertIsNone(d["action"])
        self.assertFalse(d["sure"])

    def test_a_failed_call_is_none_and_written_down(self) -> None:
        def boom(s, q):
            raise jev.JevError("unreachable: dns")
        self.assertIsNone(lanepick.decide("make it darker", ask=boom))
        rows = self.logged()
        self.assertEqual(len(rows), 1)
        self.assertIn("unreachable", rows[0]["error"])

    def test_the_questions_are_all_asked_in_one_call(self) -> None:
        """Jev prices the input, so one call with six questions costs the
        same as one question. Never make it two round trips."""
        calls = []

        def spy(s, q):
            calls.append((s, q))
            return wire("question")
        lanepick.decide("hello there", ask=spy)
        self.assertEqual(len(calls), 1)
        state, questions = calls[0]
        self.assertEqual(state, {"heard": "hello there"})
        self.assertEqual(set(questions), {"lane", "light_action", "light_colour",
                                          "music_action", "tv_action", "for_jarvis"})
        for name, action in lanepick.SUB_QUESTION.items():
            self.assertEqual(set(questions[action]["criteria"]),
                             set(lanepick.ACTIONS[name]))


class TheRoomTests(Keyed):
    """server._jev_intent: the guess reaches the room, or it does not."""

    def _bars(self) -> dict:
        return next(x for x in devmode.snapshot()["lights"]
                    if x["name"] == "Chris Light Bars")

    def test_a_sure_dimmer_steps_the_real_simulated_lights(self) -> None:
        with mock.patch.object(lanepick, "jev") as fake, \
                mock.patch.object(server, "_room_brightness", return_value=60):
            fake.key.return_value = "test-key"
            fake.ask.return_value = wire("lights", light_action=("dimmer", 0.9))
            said = server._jev_intent("Jarvis, can you make it a bit darker in here")
        self.assertEqual(said, "Brightness 35.")
        self.assertEqual(self._bars()["brightness"], 35)
        row = self.logged()[-1]
        self.assertTrue(row["acted"])
        self.assertEqual(row["said"], "Brightness 35.")
        # The wake word came off before Jev read it.
        self.assertEqual(row["heard"], "can you make it a bit darker in here")

    def test_an_unsure_guess_returns_none_and_moves_nothing(self) -> None:
        before = self._bars()
        with mock.patch.object(lanepick, "jev") as fake:
            fake.key.return_value = "test-key"
            fake.ask.return_value = wire("lights", lane_conf=0.5,
                                         light_action=("off", 0.5))
            self.assertIsNone(server._jev_intent("turn it off"))
        self.assertEqual(self._bars(), before)
        self.assertFalse(self.logged()[-1]["acted"])

    def test_not_for_me_never_silences_him(self) -> None:
        """The one rule with a floor under it. Jev may think the sentence
        was the television; the brain still hears it."""
        with mock.patch.object(lanepick, "jev") as fake:
            fake.key.return_value = "test-key"
            fake.ask.return_value = wire("not_for_me", lane_conf=0.99,
                                         for_jarvis=0.03)
            self.assertIsNone(server._jev_intent("and then she said no way"))
        row = self.logged()[-1]
        self.assertEqual(row["lane"], "not_for_me")
        self.assertAlmostEqual(row["for_jarvis"], 0.03)
        self.assertFalse(row["acted"])

    def test_a_room_that_fails_falls_through(self) -> None:
        with mock.patch.object(lanepick, "jev") as fake, \
                mock.patch.object(server.spotify, "pause", side_effect=RuntimeError("no player")):
            fake.key.return_value = "test-key"
            fake.ask.return_value = wire("music", music_action=("pause", 0.9))
            self.assertIsNone(server._jev_intent("shush for a second"))
        row = self.logged()[-1]
        self.assertFalse(row["acted"])
        self.assertIn("no player", row["error"])

    def test_every_action_jev_can_be_sure_of_has_hands(self) -> None:
        """Structural: a lane the decider can mark sure must be one the
        executor can run, or a sure guess would answer with silence."""
        with mock.patch.object(server.lights, "set_light") as set_light, \
                mock.patch.object(server.spotify, "pause"), \
                mock.patch.object(server.spotify, "play"), \
                mock.patch.object(server.spotify, "skip", return_value={"ok": True}), \
                mock.patch.object(server.spotify, "music_device", return_value="dev"), \
                mock.patch.object(server.firetv, "power"), \
                mock.patch.object(server.firetv, "volume"), \
                mock.patch.object(server.threading, "Thread"), \
                mock.patch.object(server, "_room_brightness", return_value=None):
            for lane, actions in lanepick.ACTIONS.items():
                for action in actions:
                    if action == "other":
                        continue
                    d = {"lane": lane, "action": action,
                         "colour": "red" if action == "colour" else None}
                    with self.subTest(lane=lane, action=action):
                        said = server._jev_execute(d)
                        self.assertIsInstance(said, str)
                        self.assertTrue(said.endswith("."), said)
            set_light.assert_any_call("all", on=True, color="red")

    def test_the_panel_has_the_two_knobs(self) -> None:
        self.assertEqual(settings.BY_NAME["jev"]["kind"], "toggle")
        self.assertIs(settings.BY_NAME["jev"]["default"], True)
        bar = settings.BY_NAME["jev_confidence"]
        self.assertEqual(bar["kind"], "range")
        self.assertGreaterEqual(bar["default"], 0.5)


class TheRouteTests(Keyed):
    """_ask_route: the guess sits between the regex lanes and the brain."""

    def _route(self, guessed, burse="From Burse."):
        warm = mock.MagicMock()
        with mock.patch.object(server, "_fast_intent", return_value=None), \
                mock.patch.object(server, "_jev_intent", return_value=guessed) as jev_intent, \
                mock.patch.object(server, "_WarmStream", return_value=warm) as warm_cls, \
                mock.patch.object(server, "_ask_burse", return_value=burse) as ask_burse, \
                mock.patch.object(server, "_room_snapshot", return_value=""), \
                mock.patch.object(server, "_screen_line", return_value=""), \
                mock.patch.object(server, "_today_context", return_value=""), \
                mock.patch.object(server, "_schedule_room_snapshot_refresh"), \
                mock.patch.object(server.config, "update_state"):
            out = server._ask_route("make it a little darker in here", speak=False)
        return out, jev_intent, warm_cls, ask_burse

    def test_a_sure_guess_answers_before_any_brain_starts(self) -> None:
        out, jev_intent, warm_cls, ask_burse = self._route("Brightness 35.")
        self.assertEqual(out["source"], "jev-lane")
        self.assertEqual(out["answer"], "Brightness 35.")
        jev_intent.assert_called_once()
        warm_cls.assert_not_called()
        ask_burse.assert_not_called()
        self.assertIn("jev", out["spent"])

    def test_no_guess_and_the_brain_hears_it_as_before(self) -> None:
        out, jev_intent, warm_cls, ask_burse = self._route(None)
        self.assertEqual(out["source"], "burse")
        self.assertEqual(out["answer"], "From Burse.")
        jev_intent.assert_called_once()
        warm_cls.assert_called_once()
        ask_burse.assert_called_once()
        self.assertIn("jev", out["spent"])

    def test_a_guess_that_blows_up_is_a_miss_not_a_crash(self) -> None:
        with mock.patch.object(server, "_fast_intent", return_value=None), \
                mock.patch.object(lanepick, "decide", side_effect=RuntimeError("boom")), \
                mock.patch.object(server, "_WarmStream", return_value=mock.MagicMock()), \
                mock.patch.object(server, "_ask_burse", return_value="Still here."), \
                mock.patch.object(server, "_room_snapshot", return_value=""), \
                mock.patch.object(server, "_screen_line", return_value=""), \
                mock.patch.object(server, "_today_context", return_value=""), \
                mock.patch.object(server, "_schedule_room_snapshot_refresh"), \
                mock.patch.object(server.config, "update_state"):
            out = server._ask_route("make it darker", speak=False)
        self.assertEqual(out["answer"], "Still here.")

    def test_the_regex_lane_still_goes_first(self) -> None:
        """Jev is for the misses. "Lights off" never pays for a guess."""
        with mock.patch.object(server, "_jev_intent") as jev_intent, \
                mock.patch.object(server, "_schedule_room_snapshot_refresh"), \
                mock.patch.object(server.config, "update_state"):
            out = server._ask_route("lights off", speak=False)
        self.assertEqual(out["source"], "fast-path")
        jev_intent.assert_not_called()


if __name__ == "__main__":
    unittest.main()
