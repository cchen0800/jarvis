"""Saying his name should chime at once and then wait.

Chris, 2026-09-02, three complaints in one breath:

  "When I say hey Jarvis the circle appears, and when I say exit the circle
   is still there. When I say exit it should go home."
  "The circle appears immediately, which I know means it registers it, but
   the little confirmation sound takes about three-four seconds."
  "After the confirmation sound he starts talking immediately. I would
   rather him not talk. I would rather the confirmation sound play and then
   I get to say whatever I want and then it's the regular exchange."

Three separate causes.

The chime came from the live session's FIRST TRANSCRIPT, so it needed the
socket open and Gemini to transcribe before it could sound: three to four
seconds behind a circle that was already up. It is a millisecond of local
sine, so it belongs on the frame that fired.

He talked because the 1.6 s wake window is handed to the model, which is
right for "hey Jarvis, lights off" and wrong for a bare "hey Jarvis": the
model answered the name. Both are the same sound to the wake model, so
Parakeet reads the window and only a request gets handed over.

And the circle stayed because /tv/pop shows kind "os", which is not a
takeover, so the circle owns the frame and the deck is gone. Nothing put the
deck back: the ear published `idle`, which is about the microphone and says
nothing about the screen.
"""
from __future__ import annotations

import asyncio
import unittest

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import live as live_mod

import ears
from tests.test_the_words_that_woke_him_reach_the_session import (
    WakeHandoffTests, _Wake, frame)


class ChimeTestCase(WakeHandoffTests):
    """The wake harness, plus a record of the chime, the session's kwargs and
    every call the ear makes back to the server.

    Only the harness is wanted from the parent, not its two tests, and a
    subclass inherits both. Naming them away keeps them from running once per
    subclass; they still run on their own class.
    """

    test_the_command_spoken_while_the_session_opens_is_kept = None
    test_the_ear_is_not_left_waking_when_a_session_is_already_open = None

    def setUp(self) -> None:
        super().setUp()
        # The chime goes to whoever asked. This session is the bedroom, which
        # is the case Chris is describing; the phone route has its own test.
        self.sess.declared_room = True
        self.selves: list[dict] = []

        async def send_self(**kw):
            self.selves.append(kw)

        self.sess.send_self = send_self
        self.chimes: list[str] = []
        self.ends_by_phrase = False
        self.posts: list[tuple[str, dict]] = []
        self.session_kw: list[dict] = []

        real_earcon, real_post = ears._earcon, ears._post
        real_get = ears._get
        self.addCleanup(setattr, ears, "_earcon", real_earcon)
        self.addCleanup(setattr, ears, "_post", real_post)
        self.addCleanup(setattr, ears, "_get", real_get)
        ears._earcon = lambda kind="heard": self.chimes.append(kind)
        ears._post = lambda path, body, timeout: (
            self.posts.append((path, body)), {"ok": True})[1]
        # What the stage says it is showing. `_go_home` reads this before it
        # does anything, because a page Chris asked to see is his to keep.
        self.showing = "os"
        ears._get = lambda path, timeout=8: {"kind": self.showing}

        # The harness already swapped LiveSession for a double. Wrap it so the
        # kwargs it was built with can be read back.
        double = live_mod.LiveSession
        outer = self

        class Watched(double):
            def __init__(self, **kw):
                outer.session_kw.append(kw)
                super().__init__(**kw)
                # Born with it, not given it afterwards. The double's `run`
                # returns in 0.6s, so a test that woke him and THEN set this
                # was racing `run_live`'s finally block and losing about
                # half the time.
                self.ended_by_phrase = outer.ends_by_phrase

        live_mod.LiveSession = Watched

    def _hears(self, heard: str | None, ready: bool = True) -> None:
        """What Parakeet makes of the wake window. None means it threw."""
        real_ready, real_tr = ears.BRAIN.ready, ears.BRAIN.transcribe
        self.addCleanup(setattr, ears.BRAIN, "ready", real_ready)
        self.addCleanup(setattr, ears.BRAIN, "transcribe", real_tr)

        async def transcribe(pcm):
            if heard is None:
                raise RuntimeError("Parakeet is not loaded")
            return heard

        ears.BRAIN.ready = lambda: ready
        ears.BRAIN.transcribe = transcribe

    async def _wake_and_settle(self, fire_on: int = 4, last: int = 6) -> None:
        ears.BRAIN.wake = _Wake(fire_on=fire_on)
        await self._talk(1, last)
        for _ in range(30):
            if self.session_kw:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.35)     # let the hand-off decision land

    def _session(self):
        made = live_mod.LiveSession.made
        self.assertTrue(made, "no live session was opened")
        return made[-1]


class TheChimeIsInstantTests(ChimeTestCase):

    async def test_it_sounds_on_the_frame_that_woke_him(self) -> None:
        self._hears("hey jarvis")
        await self._wake_and_settle()
        self.assertEqual(self.chimes, ["heard"],
                         "the wake did not chime, or chimed twice")

    async def test_it_does_not_wait_for_the_session(self) -> None:
        """The whole complaint. The chime has to be out before the socket
        even exists, because opening it is the three seconds."""
        self._hears("hey jarvis")
        ears.BRAIN.wake = _Wake(fire_on=3)
        await self._talk(1, 3)
        self.assertEqual(self.chimes, ["heard"])
        self.assertEqual(self.session_kw, [],
                         "the session was already open; this proves nothing")

    async def test_the_session_starts_already_acknowledged(self) -> None:
        """Otherwise the model's own transcript fires a second blip a few
        seconds later, which is the sound Chris was complaining about."""
        self._hears("hey jarvis")
        await self._wake_and_settle()
        self.assertTrue(self.session_kw[0].get("acked"),
                        "the session will chime again on its first turn")


class HisNameOpensTheFloorTests(ChimeTestCase):

    async def test_a_bare_name_is_not_handed_to_the_model(self) -> None:
        """"Hey Jarvis" is hello, not a question. Handing it over is what
        made him start talking before Chris had asked anything."""
        self._hears("hey jarvis")
        await self._wake_and_settle()
        self.assertEqual(self._session().fed, b"",
                         "the model was given the name to answer")

    async def test_a_one_breath_command_still_gets_through(self) -> None:
        """The other half, and the reason the hand-off exists at all: he must
        not have to say "turn the lights off" twice."""
        self._hears("hey jarvis turn the lights off")
        await self._wake_and_settle()
        self.assertTrue(self._session().fed,
                        "the command was dropped; he has to repeat himself")

    async def test_a_mangled_hey_is_still_only_his_name(self) -> None:
        """Parakeet writes something where "hey" was and it is never the same
        something. "Haiti Jarvis" is hello too."""
        self._hears("Haiti Jarvis")
        await self._wake_and_settle()
        self.assertEqual(self._session().fed, b"")

    async def test_an_unreadable_breath_is_handed_over(self) -> None:
        """The safe end of the decision. A model given the breath answers the
        room; a model given nothing waits, and waiting is only right when it
        really was just the name."""
        self._hears(None)
        await self._wake_and_settle()
        self.assertTrue(self._session().fed)

    async def test_a_silent_transcript_is_handed_over_too(self) -> None:
        self._hears("")
        await self._wake_and_settle()
        self.assertTrue(self._session().fed)

    async def test_a_room_with_no_parakeet_keeps_the_old_behaviour(self) -> None:
        self._hears("hey jarvis", ready=False)
        await self._wake_and_settle()
        self.assertTrue(self._session().fed)


class ADeviceInHisHandTests(ChimeTestCase):

    async def test_the_chime_goes_down_the_socket_that_asked(self) -> None:
        """A phone has no speaker in this room. Playing the tone on the Mini
        would chime a bedroom nobody is standing in."""
        self.sess.declared_room = False
        self._hears("hey jarvis")
        await self._wake_and_settle()
        self.assertEqual(self.chimes, [], "the bedroom chimed for a phone")
        self.assertIn({"jarvis": "earcon", "tone": "heard"}, self.selves)


class ExitGoesHomeTests(ChimeTestCase):

    async def _end(self, by_phrase: bool) -> None:
        self.ends_by_phrase = by_phrase
        self._hears("hey jarvis")
        await self._wake_and_settle()
        for _ in range(40):
            if self.sess.state == "idle" and self.sess.live is None:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.2)

    def _went_home(self) -> bool:
        return any(p == "/tv/home" for p, _ in self.posts)

    async def test_exit_puts_the_deck_back(self) -> None:
        await self._end(by_phrase=True)
        self.assertTrue(self._went_home(),
                        f"the circle stayed up; posts were {self.posts}")

    async def test_it_asks_for_home_the_quiet_way(self) -> None:
        """/tv/home with no flags. /home means a person asking, which wakes
        the panel, walks the input picker and overrides quiet hours -- three
        things a goodbye should never do."""
        await self._end(by_phrase=True)
        body = next(b for p, b in self.posts if p == "/tv/home")
        self.assertFalse(body.get("wake"))
        self.assertFalse(body.get("asked"))

    async def test_running_out_of_silence_goes_home_too(self) -> None:
        """Both ends leave the same circle on the television, and the phrase
        is the rare one: of the last twenty sessions on the Mini, two ended
        on "exit" and eighteen ran out of silence. Sending only the first
        one home is why he reported it a second time the same evening."""
        await self._end(by_phrase=False)
        self.assertTrue(self._went_home(),
                        f"a silent end left the circle up: {self.posts}")

    async def test_a_page_he_asked_for_is_his_to_keep(self) -> None:
        """The one thing that stops it. Clearing a page because he stopped
        talking throws away the answer he is still reading."""
        self.showing = "panel"
        await self._end(by_phrase=True)
        self.assertFalse(self._went_home(),
                         f"it cleared a page he asked for: {self.posts}")


if __name__ == "__main__":
    unittest.main()
