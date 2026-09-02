"""A dropped answer must not become the next answer.

server.py runs the warm brain alongside Burse now and drops the connection
the moment Burse answers first, so an abandoned round is normal traffic and
not an accident. The daemon holds ONE Claude session behind a lock, which
makes two things true at once:

- generating the rest of an answer nobody will hear holds the lock, and the
  next question queues behind it, and
- abandoning `receive_response` part-way leaves messages unread in the
  transport, so question two would be answered with the tail of question one.

So a cancelled round drops the session rather than keeping it warm. A
reconnect costs a few seconds once; the wrong answer is wrong every time.
"""
from __future__ import annotations

import asyncio
import sys
import types
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)


def _stub_sdk() -> mock._patch:
    """brain.py imports the agent SDK inside its methods, and this laptop has
    no copy of it. Only the three message classes are touched here."""
    mod = types.ModuleType("claude_agent_sdk")
    for name in ("AssistantMessage", "StreamEvent", "TextBlock",
                 "ClaudeSDKClient", "ClaudeAgentOptions"):
        setattr(mod, name, type(name, (), {}))
    return mock.patch.dict(sys.modules, {"claude_agent_sdk": mod})


class ACancelledRoundTests(unittest.IsolatedAsyncioTestCase):

    async def _hung_brain(self):
        import brain
        b = brain.Brain()
        self.reset_calls = []

        async def fake_ensure() -> None:
            pass

        async def fake_reset() -> None:
            self.reset_calls.append(True)
            b.client = None

        class HungClient:
            async def query(self, text):
                await asyncio.sleep(30)

        b._ensure, b._reset = fake_ensure, fake_reset
        b.client = HungClient()
        return b

    async def test_the_session_is_dropped_and_the_lock_released(self) -> None:
        b = await self._hung_brain()
        with _stub_sdk():
            task = asyncio.create_task(b.ask("what day is it"))
            await asyncio.sleep(0.05)
            self.assertTrue(b.lock.locked(), "the round never started")
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(self.reset_calls,
                        "a cancelled round kept its session")
        self.assertFalse(b.lock.locked(),
                         "the lock outlived the round it was holding")

    async def test_the_next_question_can_get_in(self) -> None:
        """The point of releasing the lock. Burse answering question one must
        not make question two wait on a round nobody wanted."""
        b = await self._hung_brain()
        with _stub_sdk():
            first = asyncio.create_task(b.ask("one"))
            await asyncio.sleep(0.05)
            first.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await first
            got = await asyncio.wait_for(b.lock.acquire(), timeout=1.0)
        self.assertIsNot(got, False)
        b.lock.release()


class TheHandlerHangsUpTests(unittest.TestCase):

    def test_a_broken_pipe_cancels_the_round(self) -> None:
        """The write that fails is the only signal the room has gone. Without
        the cancel, `_stream` returned and the round carried on generating."""
        import inspect

        import brain
        body = inspect.getsource(brain.Handler._stream)
        self.assertIn("fut = asyncio.run_coroutine_threadsafe", body)
        broken = body.split("except (BrokenPipeError, ConnectionResetError):")[1]
        self.assertIn("fut.cancel()", broken.split("return")[0])


if __name__ == "__main__":
    unittest.main()
