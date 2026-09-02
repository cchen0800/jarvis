"""A drawing nobody asked for used to make the room unanswerable.

The warm brain holds ONE Claude session behind a lock, and three slow jobs
went through it. Measured on the Mini, 2026-09-02, from brain.log:

    the idle doodle    20 to 85 s, every ten minutes, all day
    the morning brief  about 75 s
    the nightly journal a whole day of transcript

For every one of those seconds a question asked out loud queued behind work
nobody was waiting for. The doodle is the worst of the three because it is
the only one that runs while Chris is awake and in the room.

They have their own connection now, taken per job and given straight back.
The voice session is never held, never cancelled, and never has to be
rebuilt because of a picture of a cat. The doodle also loses its tools: its
prompt already tells it to answer from its own text and open nothing, so
taking them away costs nothing and makes it true rather than requested.
"""
from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import brain
from homectl import ambient


class _Sent:
    """Captures the one request ambient makes of the brain."""

    def __init__(self, answer: str = "ok") -> None:
        self.payload: dict | None = None
        self.answer = answer

    def urlopen(self, req, timeout=None):
        self.payload = json.loads(req.data.decode())
        body = json.dumps({"answer": self.answer}).encode()

        class R:
            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *a):
                return False

            def read(self_inner, *a):
                return body

        return R()


def _capture(fn, *a, **kw) -> dict:
    sent = _Sent()
    with mock.patch.object(ambient.urllib.request, "urlopen",
                           side_effect=sent.urlopen):
        fn(*a, **kw)
    assert sent.payload is not None, "nothing was asked of the brain"
    return sent.payload


class WhoAsksInTheBackgroundTests(unittest.TestCase):

    def test_a_plain_ask_is_still_the_voice_session(self) -> None:
        """The wake greeting and anything Chris is standing there waiting for
        must not be pushed onto a cold connection."""
        payload = _capture(ambient.brain, "hello")
        self.assertNotIn("background", payload)

    def test_the_flag_carries_when_it_is_asked_for(self) -> None:
        payload = _capture(ambient.brain, "hello", background=True)
        self.assertTrue(payload["background"])
        self.assertTrue(payload["tools"])

    def test_tools_can_be_left_behind(self) -> None:
        payload = _capture(ambient.brain, "hello", background=True, tools=False)
        self.assertFalse(payload["tools"])


class TheSlowJobsAskThatWayTests(unittest.TestCase):
    """Read at the call sites, because a flag that exists and is not passed
    is the same as no flag."""

    def _source(self, fn) -> str:
        import inspect
        return inspect.getsource(fn)

    def test_the_doodle_is_background_and_tool_less(self) -> None:
        body = self._source(ambient.doodle_tick)
        self.assertIn("background=True", body)
        self.assertIn("tools=False", body)

    def test_the_morning_brief_is_background_and_keeps_its_tools(self) -> None:
        """It reads INDEX.md and the branches that matter; that IS the job."""
        import inspect
        body = inspect.getsource(ambient)
        line = next(l for l in body.splitlines()
                    if "_brain(prompt, background=True)" in l)
        self.assertNotIn("tools=False", line)

    def test_the_nightly_journal_is_background(self) -> None:
        from homectl import journal
        for fn in (journal.distill,):
            with self.subTest(fn=fn.__name__):
                self.assertIn("background=True", self._source(fn))


class TheDaemonRoutesItElsewhereTests(unittest.TestCase):

    class _Handler(brain.Handler):
        def __init__(self, body: dict) -> None:   # noqa: D107
            self.path = "/ask"
            self.body = body
            self.sent: tuple | None = None

        def _request_body(self) -> dict:
            return self.body

        def _send(self, code: int, payload: dict) -> None:
            self.sent = (code, payload)

    def _post(self, body: dict) -> tuple[str, tuple]:
        """Which coroutine the handler scheduled, without running it."""
        seen = {}

        def schedule(coro, loop):
            seen["name"] = getattr(coro, "__qualname__", "")
            coro.close()

            class F:
                def result(self, timeout=None):
                    return "answered"

            return F()

        with mock.patch.object(brain.asyncio, "run_coroutine_threadsafe",
                               side_effect=schedule):
            h = self._Handler(body)
            h.do_POST()
        return seen.get("name", ""), h.sent

    def test_a_spoken_question_goes_to_the_warm_session(self) -> None:
        name, sent = self._post({"text": "what day is it"})
        self.assertIn("Brain.ask", name)
        self.assertEqual(sent[0], 200)

    def test_background_work_goes_somewhere_else(self) -> None:
        name, sent = self._post({"text": "draw a cat", "background": True,
                                 "tools": False})
        self.assertIn("ask_background", name)
        self.assertEqual(sent[0], 200)

    def test_it_gets_a_longer_leash(self) -> None:
        """A hundred strokes has taken 85 s and the journal reads a whole
        day. The voice ceiling would cut both off."""
        self.assertGreater(brain.BACKGROUND_TIMEOUT_S,
                           brain.ANSWER_TIMEOUT_S)


class TheVoiceSessionIsLeftAloneTests(unittest.IsolatedAsyncioTestCase):

    async def test_a_doodle_in_flight_does_not_hold_the_voice_lock(self) -> None:
        """The whole point, stated as the thing that used to be false."""
        async with brain.BACKGROUND:
            self.assertFalse(brain.BRAIN.lock.locked(),
                             "background work is still holding the room")

    async def test_two_background_jobs_do_not_overlap(self) -> None:
        """One at a time: two `claude` processes for unwatched work is a
        waste, and the nightly journal and a doodle can collide at 03:30."""
        async with brain.BACKGROUND:
            got = await asyncio.gather(
                asyncio.wait_for(brain.BACKGROUND.acquire(), 0.05),
                return_exceptions=True)
        self.assertIsInstance(got[0], asyncio.TimeoutError)


if __name__ == "__main__":
    unittest.main()
