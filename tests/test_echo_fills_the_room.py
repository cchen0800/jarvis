"""/echo Steven 🔥: the screen, the voice and the lights, all at once.

Chris, 2026-09-02: a slash command to the Burse Telegram bot, a word and
maybe an emoji, "spammed all across the screen like the echo effect in
iMessage", the word said at different octaves, the lights synced to each one.

What these hold: the text after /echo splits into a word and an emoji; the
stage gets an echo overlay with a fresh seed each time; the performance says
the word once per step, hits the lights once per take, and hands the room
back; and every door (the room route, the brain tool, the Telegram skill)
reaches the same function.
"""
from __future__ import annotations

import math
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, echo, lights, stage


def bedroom() -> list[dict]:
    """The lights an echo plays on. Rooms arrived 2026-09-19 and the
    simulator gained a living room; an echo correctly leaves it dark, so
    "every light is on" has to mean every light in here."""
    return [d for d in devmode.snapshot()["lights"]
            if config.room_of(d["name"]) == config.DEFAULT_ROOM]

ROOT = Path(__file__).resolve().parent.parent


def tone(seconds: float = 0.3, rate: int = 24000):
    """A stand-in for the voice, so the tests never call a speech engine."""
    import numpy as np
    t = np.arange(int(rate * seconds)) / rate
    return (0.5 * np.sin(2 * math.pi * 220 * t)).astype(np.float32), rate


class WhatHeTypedTests(unittest.TestCase):

    def test_the_command_word_comes_off(self):
        self.assertEqual(echo.parse("/echo Steven 🔥"),
                         {"word": "Steven", "emoji": "🔥"})
        self.assertEqual(echo.parse("echo Steven"), {"word": "Steven", "emoji": ""})

    def test_emoji_anywhere_and_several(self):
        self.assertEqual(echo.parse("🔥 Steven 🔥")["emoji"], "🔥🔥")
        self.assertEqual(echo.parse("🔥 Steven 🔥")["word"], "Steven")
        self.assertEqual(echo.parse("👍🏽")["emoji"], "👍🏽")
        self.assertEqual(echo.parse("👍🏽")["word"], "")

    def test_a_short_phrase_but_not_a_paragraph(self):
        self.assertEqual(echo.parse("/echo let's go boys tonight")["word"],
                         "let's go boys")

    def test_nothing_is_nothing(self):
        self.assertEqual(echo.parse("/echo"), {"word": "", "emoji": ""})
        with self.assertRaises(ValueError):
            echo.start("", "")


class ThePitchesTests(unittest.TestCase):

    def test_every_take_is_the_same_length(self):
        """"Some of the voices sound really disjointed": the first version
        resampled, so an octave up was half the length. Pitch moves, the
        length does not."""
        pcm, rate = tone(0.4)
        for semis in (12, -12, 7, -7):
            with self.subTest(semis=semis):
                out = echo._pitch(pcm, rate, semis)
                self.assertAlmostEqual(len(out) / len(pcm), 1.0, delta=0.02)

    def test_an_octave_up_really_is_an_octave(self):
        import numpy as np
        pcm, rate = tone(0.5)
        up = echo._pitch(pcm, rate, 12)
        spectrum = np.abs(np.fft.rfft(up * np.hanning(len(up))))
        peak = np.fft.rfftfreq(len(up), 1 / rate)[int(np.argmax(spectrum))]
        self.assertAlmostEqual(peak, 440, delta=15)

    def test_the_fallback_still_says_the_word(self):
        pcm, rate = tone(0.4)
        self.assertAlmostEqual(len(echo._resample(pcm, 2.0)) / len(pcm), 0.5, places=2)

    def test_the_steps_cover_octaves_both_ways(self):
        self.assertIn(12, echo.STEPS)
        self.assertIn(-12, echo.STEPS)
        self.assertEqual(echo.STEPS[0], 0, "the first take is his own voice")
        takes = echo._takes(tone(0.2)[0], 24000)
        self.assertEqual(len(takes), len(echo.STEPS))
        self.assertEqual(len(takes[1][1].result()), len(tone(0.2)[0]))

    def test_trim_cuts_the_padding(self):
        import numpy as np
        pcm, rate = tone(0.2)
        padded = np.concatenate([np.zeros(rate), pcm, np.zeros(rate)]).astype(np.float32)
        cut = echo._trim(padded, rate)
        self.assertLess(len(cut), len(pcm) + int(rate * 0.2))
        self.assertGreater(len(cut), len(pcm) * 0.9)


class ThePerformanceTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # The server does this at start. Without it the first pitch shift
        # compiles for a few seconds and the timing below means nothing.
        echo.prewarm()

    def setUp(self):
        devmode.reset()
        lights.clear_claims()
        lights.set_light("all", on=True, brightness=30, color="warm")
        lights.clear_claims()
        self.before = {d["name"]: (d["on"], tuple(d["rgb"]), d["brightness"])
                       for d in bedroom()}

    def test_it_says_the_word_once_per_step_and_hits_the_lights(self):
        with mock.patch.object(echo, "_render", return_value=tone(0.3)):
            out = echo.start("Steven", "🔥")
            self.assertEqual(out["takes"], len(echo.STEPS))
            time.sleep(0.25)
            mid = bedroom()
            self.assertTrue(all(d["on"] for d in mid))
            self.assertNotEqual(
                {d["name"]: tuple(d["rgb"]) for d in mid},
                {n: v[1] for n, v in self.before.items()},
                "the first hit changed the colour")
            echo.wait()
        said = [s for s in devmode.snapshot()["said"] if s.get("via") == "echo"]
        self.assertEqual(len(said), len(echo.STEPS))
        self.assertTrue(all("Steven" in s["text"] for s in said))
        st = echo.status()
        self.assertFalse(st["running"])
        self.assertTrue(st.get("spoke"))
        self.assertEqual(st["takes_done"], len(echo.STEPS))

    def test_the_room_comes_back_after(self):
        with mock.patch.object(echo, "_render", return_value=tone(0.2)):
            echo.start("hey", "")
            echo.wait()
        after = {d["name"]: (d["on"], tuple(d["rgb"]), d["brightness"])
                 for d in bedroom()}
        self.assertEqual(after, self.before)

    def test_an_emoji_alone_still_beats_the_lights(self):
        with mock.patch.object(echo, "_render") as render:
            echo.start("", "🔥")
            time.sleep(0.2)
            self.assertTrue(all(d["on"] for d in bedroom()))
            echo.wait()
        render.assert_not_called()
        self.assertEqual([s for s in devmode.snapshot()["said"]
                          if s.get("via") == "echo"], [])

    def test_a_dead_voice_engine_does_not_kill_the_show(self):
        with mock.patch.object(echo, "_render", side_effect=RuntimeError("no voice")):
            echo.start("Steven", "")
            echo.wait()
        st = echo.status()
        self.assertFalse(st["running"])
        self.assertFalse(st["spoke"])
        self.assertIn("no voice", st["error"])


class TheScreenTests(unittest.TestCase):

    def test_the_stage_gets_an_echo_with_a_seed(self):
        import server
        with mock.patch.object(server, "_ensure_stage"):
            out = server._stage_show({"kind": "echo", "word": "Steven",
                                      "emoji": "🔥"})
        s = stage.state()
        self.assertEqual(s["kind"], "echo")
        self.assertEqual(s["payload"]["word"], "Steven")
        self.assertEqual(s["payload"]["emoji"], "🔥")
        self.assertGreaterEqual(s["payload"]["count"], 8)
        self.assertGreater(s["payload"]["hold"], 2)
        first = s["payload"]["seed"]
        time.sleep(0.002)
        with mock.patch.object(server, "_ensure_stage"):
            server._stage_show({"kind": "echo", "word": "Steven", "emoji": "🔥"})
        self.assertNotEqual(stage.state()["payload"]["seed"], first,
                            "the same echo twice scatters twice")
        self.assertTrue(out.get("version"))

    def test_an_echo_has_a_lease(self):
        self.assertIn("echo", stage.LEASE)
        self.assertLessEqual(stage.LEASE["echo"], 60)

    def test_the_page_knows_the_kind(self):
        src = (ROOT / "ui" / "src" / "stage.jsx").read_text()
        self.assertIn("export function EchoOverlay", src)
        main = (ROOT / "ui" / "src" / "main.jsx").read_text()
        self.assertIn("EchoOverlay", main)
        self.assertIn("'echo'", main)
        built = (ROOT / "web" / "os.html").read_text()
        self.assertIn("stage-echo", built, "web/os.html was not rebuilt")


class EveryDoorTests(unittest.TestCase):

    def test_the_room_route_does_all_three(self):
        import server
        with mock.patch.object(server, "_ensure_stage"), \
             mock.patch.object(server.echo_mod, "start",
                               return_value={"takes": 8, "seconds": 7.9}) as start:
            out = server.ROUTES["POST"]["/echo"]({}, {"text": "/echo Steven 🔥"})
        self.assertTrue(out["ok"])
        self.assertEqual((out["word"], out["emoji"]), ("Steven", "🔥"))
        start.assert_called_once_with("Steven", "🔥")
        self.assertEqual(stage.state()["kind"], "echo")
        self.assertIn("Steven", out["said"])

    def test_nothing_to_echo_is_a_question_not_a_crash(self):
        import server
        out = server.ROUTES["POST"]["/echo"]({}, {"text": "/echo"})
        self.assertFalse(out["ok"])
        self.assertEqual(out["said"], "Echo what?")

    def test_the_brain_tool_posts_the_raw_text(self):
        import re
        src = (ROOT / "mcp_server.py").read_text()
        m = re.search(r"@mcp\.tool\(\)\s*\ndef echo\((.*?)\n\n\n", src, re.S)
        self.assertIsNotNone(m, "echo is not an MCP tool")
        self.assertIn('_homectl_post("/echo"', m.group(0))

    def test_the_telegram_skill_names_the_tool_for_the_model(self):
        """`command-dispatch: tool` would have skipped the model, and it was
        tried first: OpenClaw answered "Tool not available: room__echo",
        because its dispatcher builds only core and plugin tools and the MCP
        tools are materialised inside an agent run. So the command goes to
        the model, and the skill has to hand it the exact tool name. OpenClaw
        prefixes every MCP tool with its server key (`burse mcp probe room`
        lists room__set_light, room__say, and so on)."""
        skill = (ROOT / "burse" / "skills" / "echo" / "SKILL.md").read_text()
        frontmatter = skill.split("---")[1]
        self.assertNotIn("command-dispatch", frontmatter)
        self.assertIn("user-invocable: true", frontmatter)
        self.assertIn("room__echo(text=", skill)


if __name__ == "__main__":
    unittest.main()
