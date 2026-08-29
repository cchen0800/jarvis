"""The microphone goes to whoever is actually sending audio.

BurseStage was pinned as the room's microphone holding a permission it had
never been granted. It held the role with bytes_in at zero, every other ear in
the house was demoted to viewer and had its audio dropped on the floor, and
nothing anywhere said so. Chris spoke into a laptop that was streaming 3.7 MB
of clean audio and got silence, while every status field read healthy.

A claim is not a capability.
"""
from __future__ import annotations

import unittest

from tests import support  # must precede actuator imports
from homectl import microle


def c(cid, *, ready=True, live=True, borrowing=False):
    return {"id": cid, "ready": ready, "live": live, "borrowing": borrowing}


class MicLivenessTests(unittest.TestCase):
    def test_a_silent_client_loses_to_one_that_is_sending(self) -> None:
        self.assertEqual(
            microle.holder([c("burse-stage", live=False), c("laptop")]),
            "laptop")

    def test_a_silent_client_loses_even_when_it_is_the_pinned_device(self) -> None:
        """The pin is a preference. Hearing is a capability, and a preference
        must not outrank one."""
        self.assertEqual(
            microle.holder([c("burse-stage", live=False), c("laptop")],
                           pinned="burse-stage"),
            "laptop")

    def test_a_silent_borrower_loses_to_a_live_client(self) -> None:
        self.assertEqual(
            microle.holder([c("phone", live=False, borrowing=True), c("laptop")]),
            "laptop")

    def test_a_live_borrower_still_wins(self) -> None:
        """Borrowing is the whole point of the phone page and liveness must not
        quietly repeal it."""
        self.assertEqual(
            microle.holder([c("laptop"), c("phone", borrowing=True)]),
            "phone")

    def test_a_live_viewer_can_take_the_microphone_back(self) -> None:
        """The laptop kept streaming after its tab lost focus and the page
        released the borrow. Still sending is still eligible."""
        self.assertEqual(
            microle.holder([c("burse-stage", live=False), c("laptop")],
                           pinned="burse-stage"),
            "laptop")

    def test_nobody_live_falls_back_rather_than_going_deaf(self) -> None:
        """Choosing nobody is worse than choosing a client that may be quiet
        for an innocent reason. A room with no ear cannot be woken to fix it."""
        self.assertEqual(
            microle.holder([c("burse-stage", live=False)], pinned="burse-stage"),
            "burse-stage")

    def test_the_local_mic_still_wins_when_both_are_live(self) -> None:
        self.assertEqual(
            microle.holder([c("laptop"), c(microle.LOCAL_ID)]),
            microle.LOCAL_ID)

    def test_the_local_mic_loses_when_it_has_gone_quiet(self) -> None:
        """macOS answers a denied microphone with silence, so the Mini's own
        mic reads as present and hears nothing. It must not hold the room."""
        self.assertEqual(
            microle.holder([c("laptop"), c(microle.LOCAL_ID, live=False)]),
            "laptop")

    def test_not_ready_still_outranks_live(self) -> None:
        """ready is a stronger statement than live: it means the device has
        never proved it can hear at all."""
        self.assertEqual(
            microle.holder([c("laptop"), c("half-open", ready=False)]),
            "laptop")

    def test_a_client_missing_the_flag_is_assumed_live(self) -> None:
        """Older callers build claims without it, and the safe reading of an
        absent field is that the client is fine."""
        self.assertEqual(
            microle.holder([{"id": "old", "ready": True, "borrowing": False}]),
            "old")

    def test_a_borrower_takes_the_room_from_a_working_room_microphone(self) -> None:
        """Stated as a test because it is the whole reason the laptop hands
        the microphone back when its window is hidden.

        A borrow outranks everything, including a local microphone that is
        live and audibly working. That is right for a phone somebody picks up
        and puts down: the loan ends when the page closes. It is a trap for an
        app that starts at login and never closes, which would hold the
        bedroom's ear forever while every signal read healthy. The rule is not
        wrong; a permanent borrower is. BurseStage borrows only while its
        window is on screen.
        """
        self.assertEqual(
            microle.holder([c(microle.LOCAL_ID, live=True),
                            c("macbook-air", borrowing=True)]),
            "macbook-air")
        # And the moment it hands the loan back, the room has its ear again.
        self.assertEqual(
            microle.holder([c(microle.LOCAL_ID, live=True),
                            c("macbook-air", borrowing=False)]),
            microle.LOCAL_ID)


if __name__ == "__main__":
    unittest.main()


class ArbitrationMustNotDependOnAudioTests(unittest.TestCase):
    """The deadlock this clock exists to break.

    Liveness is reconsidered inside the audio tick, so a holder that sends
    nothing stops the tick that would notice it is sending nothing. It keeps
    the room's ear forever, and every client reads live and healthy.

    It happened on 2026-08-29. The Mini's stage is pinned as the dock and its
    microphone has never been granted. The laptop handed the loan back when
    its window went behind something, the pin took over, and the room went
    deaf with nothing left to re-evaluate it.
    """

    def test_a_deaf_pin_takes_the_room_when_the_borrower_lets_go(self) -> None:
        """The state the room actually got into, stated so it stays fixed."""
        deaf_pin = c("burse-stage", live=False)
        laptop = c("macbook-air", live=True, borrowing=False)
        self.assertEqual(microle.holder([deaf_pin, laptop], "burse-stage"),
                         "macbook-air",
                         "a pin that cannot hear must yield to one that can")

    def test_the_clock_runs_without_any_audio(self) -> None:
        """`_reassign` must be reachable on a timer, not only from on_chunk."""
        import ears
        self.assertTrue(hasattr(ears, "_arbitration_clock"))
        self.assertLessEqual(ears.ARBITRATION_S, ears.GRACE_S,
                             "it has to fire before the grace window expires "
                             "or nothing notices in time")
