"""A command gets one short sentence out loud, and nothing more.

Chris, 2026-09-04 08:49: "Jarvis talks too much. I asked him to turn on the
lights and he did, but then he was like 'Done, I have turned on the lights for
you.' That's way too excessive." The log from that morning:

    08:48:47 "Can you put on the work lights, please?"
             -> set_light, apply_scene
             jarvis: Done. Lights are on.
    08:48:51 (nothing heard)
             jarvis: Work lights are on.

and on Amazon every act came with three sentences and a question. The prompt
already said all of this; the budget is code now. A turn that ran only room
or panel tools speaks its first sentence and drops the rest, including a
second generation before Chris speaks again. A failure earns one sentence
more, because the failure is the one thing worth hearing. A conversation
(no tools, or a look_up) is not capped at all.
"""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import live


class _Speaker:
    def cancel(self) -> None:
        pass


class _Sink:
    def flush(self) -> None:
        pass


def _session():
    s = object.__new__(live.LiveSession)
    s.route = "tv"
    s.sink = _Sink()
    s.events: list[tuple[str, str]] = []
    s.on_event = lambda kind, text: s.events.append((kind, text))
    s.fed: list[str] = []
    s._tv_feed = s.fed.append
    s._tv_sp, s._tv_last_sp, s._tv_text = _Speaker(), None, ""
    s._end_at = None
    s._heard_buf = ""
    s._asked = False
    s._last_voice = 0.0
    s._turn_row = None
    s._closing = False
    s.session_id = "test"
    s.transcript = []
    s._heard_him()
    s._reset_said()
    return s


def _piece(text: str) -> SimpleNamespace:
    return SimpleNamespace(text=text)


def _say(s, *pieces: str, log_to: list[str] | None = None) -> None:
    lines = [] if log_to is None else log_to
    with patch.object(live, "log", lines.append):
        for p in pieces:
            s._on_said(_piece(p))


class ACommandGetsOneSentence(unittest.TestCase):

    def test_the_lights_earn_done_and_nothing_else(self) -> None:
        s = _session()
        s._turn_tools = {"set_light"}
        lines: list[str] = []
        _say(s, "Done. ", "I have turned on the ", "lights for you.", log_to=lines)
        self.assertEqual("".join(s.fed).strip(), "Done.")
        self.assertTrue(any("cut chatter" in x for x in lines), lines)

    def test_a_second_generation_before_he_speaks_is_silent(self) -> None:
        # 08:48:51: "(nothing heard)" and then "Work lights are on."
        s = _session()
        s._turn_tools = {"set_light", "apply_scene"}
        _say(s, "Done. Lights are on.")
        s._reset_said()                      # the model starts a new turn
        _say(s, "Work lights ", "are on.")
        self.assertEqual("".join(s.fed).strip(), "Done.")

    def test_his_next_words_open_a_fresh_budget(self) -> None:
        s = _session()
        s._turn_tools = {"go_home"}
        _say(s, "Done.")
        s._heard_him()                       # Chris said something new
        s._reset_said()
        s._turn_tools = {"set_light"}
        _say(s, "Lights are on.")
        self.assertEqual([x.strip() for x in s.fed], ["Done.", "Lights are on."])

    def test_the_browser_speaks_one_sentence_and_no_question(self) -> None:
        # 08:53:35: "Amazon results for scissors are up. Which ones are you
        # thinking?" The question held the microphone open for a reply he
        # never asked to give.
        s = _session()
        s._turn_tools = {"browse"}
        _say(s, "Amazon results for scissors are up. ",
             "Which ones are you ", "thinking?")
        self.assertEqual("".join(s.fed).strip(),
                         "Amazon results for scissors are up.")
        self.assertFalse(s._asked, "a question that was never spoken is not owed an answer")

    def test_a_failure_is_heard(self) -> None:
        s = _session()
        s._turn_tools = {"music"}
        s._cmd_extra = 1                     # the tool row recorded an error
        _say(s, "Tried. ", "Spotify is not signed in on the Mini.")
        self.assertEqual("".join(s.fed).strip(),
                         "Tried. Spotify is not signed in on the Mini.")

    def test_a_run_on_with_no_full_stop_is_cut(self) -> None:
        s = _session()
        s._turn_tools = {"browse"}
        words = ["word%d " % i for i in range(30)]
        _say(s, *words)
        spoken = "".join(s.fed).split()
        self.assertLessEqual(len(spoken), live.COMMAND_WORDS)
        self.assertGreater(len(spoken), 0)

    def test_a_conversation_is_not_capped(self) -> None:
        # 08:15:35 "How do wall sits help patellofemoral tendinitis?" is a
        # look_up, and the answer is the point.
        s = _session()
        s._turn_tools = {"look_up"}
        long = ("Holding that position strengthens your quads without stressing "
                "the tendon. It is about endurance in the quad. How is your "
                "knee this morning?")
        _say(s, long[:40], long[40:90], long[90:])
        self.assertEqual("".join(s.fed), long)
        self.assertTrue(s._asked)

    def test_no_tools_at_all_is_a_conversation(self) -> None:
        s = _session()
        _say(s, "Yeah, what's up?")
        self.assertEqual("".join(s.fed), "Yeah, what's up?")


class _FakeSession:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_client_content(self, turns, turn_complete) -> None:
        self.sent.append(turns.parts[0].text)


_types = SimpleNamespace(
    Content=lambda role, parts: SimpleNamespace(role=role, parts=parts),
    Part=lambda text: SimpleNamespace(text=text))


def _done(value):
    fut = asyncio.get_event_loop().create_future()
    fut.set_result(value)
    return fut


class ALandingIsNotNews(unittest.TestCase):

    def _deliver(self, s, name, out):
        fake = _FakeSession()
        lines: list[str] = []
        with patch.object(live, "log", lines.append):
            asyncio.get_event_loop().run_until_complete(
                s._finish_later(fake, _types, name, _done(out)))
        return fake.sent, lines

    def setUp(self) -> None:
        asyncio.set_event_loop(asyncio.new_event_loop())

    def test_a_light_that_landed_after_on_it_says_nothing(self) -> None:
        # 08:45: "Got some videos of mokies coming up." then "Monkeys are on
        # the TV." The second line is the same news twice.
        s = _session()
        s._cmd_spoken = 1
        sent, lines = self._deliver(s, "set_light", {"ok": True})
        self.assertEqual(sent, [])
        self.assertTrue(any("saying nothing more" in x for x in lines), lines)

    def test_a_click_still_reports_where_it_landed(self) -> None:
        # README: report what happened. What the click landed on is the
        # answer, so the panel keeps its one landing sentence.
        s = _session()
        s._cmd_spoken = 1
        sent, _ = self._deliver(s, "browse", {"ok": True, "landed": "Home"})
        self.assertEqual(len(sent), 1)
        self.assertEqual(s._cmd_extra, 1, "the landing earns exactly one sentence")

    def test_a_failure_is_always_delivered(self) -> None:
        s = _session()
        s._cmd_spoken = 1
        sent, _ = self._deliver(s, "set_light", {"error": "Govee timed out"})
        self.assertEqual(len(sent), 1)

    def test_a_landing_with_nothing_said_yet_is_the_answer(self) -> None:
        s = _session()
        s._cmd_spoken = 0
        sent, _ = self._deliver(s, "set_light", {"ok": True})
        self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()
