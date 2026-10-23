"""Burse and the warm brain stopped taking turns.

The ear log for 2026-09-01 has the shape of the bug in it. `/ask` tried Burse
first and the warm brain only after he came back empty, so a question Burse
could not answer paid for both:

    'Traditional web, what day is today?'   37.0s
    'Haiti Jarvis, make the lights purple.' 24.4s
    'Turn everything off.'                  24.0s

Burse himself is honestly slow (7.5s to 15.2s in homectl.log) and the warm
brain is another 8s to 10s on top. Nothing was broken; they were queued.

They start together now. Burse still owns the answer, because he is the main
session and the warm daemon is Haiku, so this is a hedge and not a race. What
these tests hold is the shape of that hedge: the brain is already working
while Burse thinks, it never says a word if Burse answers, and the moment
Burse comes back empty its answer is already there.
"""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server


def _timers_stretch() -> float:
    """How far this machine stretches a sleep once two threads are asleep.

    The night of 2026-09-04: a bare `time.sleep(0.15)` took 0.29s in every
    process on the laptop, with no Jarvis code loaded, so the sum-versus-max
    test below read 0.88s for two stages that overlapped exactly as they
    should. Three sessions of work were thrown away on that reading. A
    wall-clock assertion can only judge the code when the clock is honest,
    so the test measures the clock first and steps aside when it is not.
    On a healthy machine this returns about 1.0 and nothing changes.
    """
    import threading
    took: list[float] = []

    def nap() -> None:
        t = time.perf_counter()
        time.sleep(0.05)
        took.append(time.perf_counter() - t)

    th = threading.Thread(target=nap)
    th.start()
    nap()
    th.join()
    return max(took) / 0.05


class FakeResponse:
    """The brain's ndjson stream, paced so a test can put it before or after
    Burse on the clock."""

    def __init__(self, deltas: list[str], final: str | None = None,
                 error: str | None = None, per_line_s: float = 0.0) -> None:
        self.lines = [{"type": "delta", "text": d} for d in deltas]
        if final is not None:
            self.lines.append({"type": "final", "answer": final})
        if error is not None:
            self.lines.append({"type": "error", "error": error})
        self.per_line_s = per_line_s
        self.closed = False
        self.read_lines = 0

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *a) -> None:
        self.closed = True

    def __iter__(self):
        for row in self.lines:
            if self.per_line_s:
                time.sleep(self.per_line_s)
            self.read_lines += 1
            yield (json.dumps(row) + "\n").encode()


class FakeSpeaker:
    """SentenceSpeaker's whole surface, as _WarmStream uses it."""

    made: list["FakeSpeaker"] = []

    def __init__(self, speaker: str | None = None) -> None:
        self.streamed = ""
        self.feeds: list[str] = []
        self.finished: str | None = None
        FakeSpeaker.made.append(self)

    def feed(self, text: str) -> None:
        self.feeds.append(text)
        self.streamed += text

    def finish(self, text: str) -> dict:
        self.finished = text
        return {"ok": True, "said": text}


class RouteTestCase(unittest.TestCase):
    """One spoken question through the router, with both brains faked."""

    def setUp(self) -> None:
        FakeSpeaker.made = []
        self.said: list[str] = []
        for target, kw in ((server, "_schedule_room_snapshot_refresh"),
                           (server, "_room_snapshot"),
                           (server, "_screen_line")):
            p = mock.patch.object(target, kw, return_value="")
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(server.speech, "SentenceSpeaker", FakeSpeaker)
        p.start()
        self.addCleanup(p.stop)
        # The word on Burse goes to the brain on this machine; the brain is
        # faked here, so nothing is sent (test_one_spoken_command_runs_once).
        p = mock.patch.object(server, "_brain_word")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(server.speech, "say",
                              side_effect=lambda t, **k: self.said.append(t))
        p.start()
        self.addCleanup(p.stop)

    def _route(self, burse: str | None, burse_s: float,
               response: FakeResponse) -> tuple[dict, float]:
        opened: list[float] = []

        def urlopen(req, timeout=None):
            opened.append(time.perf_counter())
            return response

        def ask_burse(question, cap=None):
            time.sleep(burse_s)
            self.burse_returned_at = time.perf_counter()
            return burse

        with mock.patch.object(server, "_ask_burse", side_effect=ask_burse), \
             mock.patch.object(server.urllib.request, "urlopen",
                               side_effect=urlopen):
            started = time.perf_counter()
            out = server._ask_route("what day is it", speak=True)
        self.opened_at = opened
        return out, time.perf_counter() - started


class TheyStartTogetherTests(RouteTestCase):

    def test_the_brain_is_already_working_while_burse_thinks(self) -> None:
        r = FakeResponse(["Tuesday."], final="Tuesday.", per_line_s=0.05)
        out, _ = self._route(None, 0.30, r)
        self.assertEqual(out["source"], "warm-brain")
        self.assertTrue(self.opened_at, "the brain was never asked")
        self.assertLess(self.opened_at[0], self.burse_returned_at,
                        "the brain waited for Burse, as it used to")

    def test_the_route_costs_the_slower_of_the_two_not_the_sum(self) -> None:
        """The whole point. Burse 0.4s and the brain 0.3s used to be 0.7s."""
        stretch = _timers_stretch()
        if stretch > 1.5:
            self.skipTest(f"this machine stretches a sleep {stretch:.1f}x, "
                          "so the wall clock cannot judge the route now")
        r = FakeResponse(["It is ", "Tuesday."], final="It is Tuesday.",
                         per_line_s=0.15)
        out, elapsed = self._route(None, 0.40, r)
        self.assertEqual(out["answer"], "It is Tuesday.")
        self.assertLess(elapsed, 0.65, "the two stages are still queued")

    def test_the_trail_names_both_stages(self) -> None:
        r = FakeResponse(["Tuesday."], final="Tuesday.")
        out, _ = self._route(None, 0.05, r)
        self.assertIn("burse", out["spent"])
        self.assertIn("warm-brain", out["spent"])


class BurseStillOwnsTheAnswerTests(RouteTestCase):

    def test_burse_wins_and_the_brain_never_says_a_word(self) -> None:
        """Two answers must never reach the room, and Burse is the one that
        should: he is the main session, so voice and the phone stay one
        conversation."""
        r = FakeResponse(["Actually ", "Wednesday."], final="Wednesday.",
                         per_line_s=0.05)
        out, _ = self._route("Tuesday, dude.", 0.10, r)
        self.assertEqual(out["source"], "burse")
        self.assertEqual(out["answer"], "Tuesday, dude.")
        self.assertEqual(self.said, ["Tuesday, dude."])
        self.assertEqual(FakeSpeaker.made, [],
                         "the brain opened its mouth behind Burse")

    def test_a_dropped_answer_lets_go_of_the_connection(self) -> None:
        """The brain holds ONE session behind a lock. Reading an unwanted
        answer to the end would make the next question queue behind it."""
        r = FakeResponse(["one ", "two ", "three ", "four ", "five "],
                         final="one two three four five", per_line_s=0.05)
        self._route("Tuesday.", 0.02, r)
        for _ in range(40):
            if r.closed:
                break
            time.sleep(0.05)
        self.assertTrue(r.closed, "the stream was read to the end anyway")
        self.assertLess(r.read_lines, 6, "it kept reading after being dropped")


class WhenBurseComesBackEmptyTests(RouteTestCase):

    def test_the_answer_is_already_there(self) -> None:
        r = FakeResponse(["It is ", "Tuesday."], final="It is Tuesday.")
        out, _ = self._route(None, 0.20, r)
        self.assertEqual(out["source"], "warm-brain")
        self.assertEqual(out["answer"], "It is Tuesday.")

    def test_what_it_wrote_while_waiting_goes_out_in_one_flush(self) -> None:
        """Held text is not thrown away and it is not said twice. It leaves
        as one piece the moment the mouth opens."""
        r = FakeResponse(["It is ", "Tuesday."], final="It is Tuesday.")
        self._route(None, 0.20, r)
        self.assertEqual(len(FakeSpeaker.made), 1)
        speaker = FakeSpeaker.made[0]
        self.assertEqual("".join(speaker.feeds), "It is Tuesday.")
        self.assertEqual(speaker.finished, "It is Tuesday.")

    def test_a_fragment_still_reaches_him(self) -> None:
        """A stream that breaks half way is worth more than silence, and it
        is labelled so the log knows it was not a whole answer."""
        r = FakeResponse(["It is Tuesday. "], error="the brain fell over")
        out, _ = self._route(None, 0.05, r)
        self.assertEqual(out["source"], "warm-brain-partial")
        self.assertEqual(out["answer"], "It is Tuesday.")
        self.assertIn("fell over", out["warning"])

    def test_nothing_from_either_falls_through(self) -> None:
        """The cold CLI and the queue below are untouched by any of this, so
        no `claude` is started here: with no binary the question is written
        down, which is the last rung and proves the fall-through happened."""
        r = FakeResponse([], error="brain is down")
        with mock.patch.object(server, "_claude_bin", return_value=None):
            out, _ = self._route(None, 0.05, r)
        self.assertEqual(out["source"], "queued")


class TheHeldTextTests(unittest.TestCase):
    """_WarmStream on its own, without a route around it."""

    def setUp(self) -> None:
        FakeSpeaker.made = []
        p = mock.patch.object(server.speech, "SentenceSpeaker", FakeSpeaker)
        p.start()
        self.addCleanup(p.stop)

    def _stream(self) -> server._WarmStream:
        return server._WarmStream("hello", server._Clock(10.0), 5.0,
                                  speak=True, speaker=None)

    def test_a_shut_mouth_holds_and_says_nothing(self) -> None:
        w = self._stream()
        self.assertTrue(w._feed("held "))
        self.assertEqual(FakeSpeaker.made, [])

    def test_opening_the_mouth_flushes_what_was_held(self) -> None:
        w = self._stream()
        w._feed("held ")
        w._feed("text")
        w.open_mouth()
        self.assertEqual(FakeSpeaker.made[0].feeds, ["held text"])

    def test_a_discarded_stream_will_not_open_its_mouth(self) -> None:
        """Burse answered while the brain was between two deltas. Opening
        after that would put a second answer in the room."""
        w = self._stream()
        w._feed("held ")
        w.discard()
        w.open_mouth()
        self.assertEqual(FakeSpeaker.made, [])
        self.assertFalse(w._feed("more"))

    def test_no_speaking_means_no_speaker_at_all(self) -> None:
        w = server._WarmStream("hello", server._Clock(10.0), 5.0,
                               speak=False, speaker=None)
        w.open_mouth()
        self.assertEqual(FakeSpeaker.made, [])
        self.assertEqual(w.close(), ("", None, False))


class TheClockIsCheckedBeforeItJudgesTests(unittest.TestCase):
    """The sum-versus-max test measures wall time, so it must know whether
    the wall clock is worth reading first."""

    def _run_timing_test(self) -> unittest.TestResult:
        case = TheyStartTogetherTests(
            "test_the_route_costs_the_slower_of_the_two_not_the_sum")
        result = unittest.TestResult()
        case.run(result)
        return result

    def test_the_probe_reads_this_machine(self) -> None:
        stretch = _timers_stretch()
        self.assertGreaterEqual(stretch, 0.9)
        self.assertLess(stretch, 50.0)

    def test_a_stretched_clock_steps_aside_instead_of_lying(self) -> None:
        with mock.patch(__name__ + "._timers_stretch", return_value=2.0):
            result = self._run_timing_test()
        self.assertEqual(len(result.skipped), 1, result.failures)
        self.assertIn("stretches a sleep 2.0x", result.skipped[0][1])
        self.assertEqual(result.failures, [])

    def test_an_honest_clock_still_judges_the_route(self) -> None:
        """With the clock reported honest, the assertion runs as it always
        did: two stages that really overlap pass, and the route is judged."""
        with mock.patch(__name__ + "._timers_stretch", return_value=1.0):
            result = self._run_timing_test()
        self.assertEqual(result.skipped, [])
        self.assertEqual(result.testsRun, 1)


if __name__ == "__main__":
    unittest.main()
