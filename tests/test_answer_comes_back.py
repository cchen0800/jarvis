"""An answer belongs where the question was asked.

Chris asks Burse something from the MacBook. The wake word fires on the Mini,
because that is where the ears live, and the answer is then delivered to
whichever machine the code thinks is "the room". Twice now that has been the
bedroom while Chris was sitting in another one, and both times the symptom was
the same and misleading: the laptop looked like a dead microphone when it was
in fact hearing perfectly and being answered somewhere else.

Two paths carry an answer and both must obey the same rule.

- transcribe and ask: `/ask` returns text, and a client that is not the room
  gets it back on its own socket as `say`.
- live conversation: his voice streams back as audio, and a client that is not
  the room gets it on its own socket instead of on the room speaker.
"""
from __future__ import annotations

import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

import ears


def _session(**hello) -> ears.Session:
    """A session that has said hello, without needing a socket to say it on."""
    sess = ears.Session(ws=None)
    sess.device = {"id": str(hello.get("id", "unknown")),
                   "name": str(hello.get("name", "phone"))}
    if "room" in hello:
        sess.declared_room = bool(hello["room"])
    return sess


class WhoIsTheRoomTests(unittest.TestCase):
    def test_a_client_that_says_it_is_not_the_room_is_believed(self) -> None:
        """The laptop runs the same binary as the appliance. Under the old
        rule it could only be told apart by the name it was launched under,
        which is a setting, not a fact."""
        sess = _session(id="macbook-air", room=False)
        self.assertFalse(sess.in_room)

    def test_a_client_that_says_it_IS_the_room_is_believed(self) -> None:
        sess = _session(id="anything-at-all", room=True)
        self.assertTrue(sess.in_room)

    def test_the_declaration_beats_the_name(self) -> None:
        """Same id as the bedroom appliance, but it says it is not the room.
        What it says wins, or the flag would be decoration."""
        self.assertIn("burse-stage", ears.ROOM_MICS)
        sess = _session(id="burse-stage", room=False)
        self.assertFalse(sess.in_room)

    def test_a_client_that_says_nothing_still_works(self) -> None:
        """Every phone page predates the flag and none of them send it. The
        name list has to keep answering for them."""
        self.assertTrue(_session(id="local-mic").in_room)
        self.assertTrue(_session(id="burse-stage").in_room)
        self.assertFalse(_session(id="some-phone").in_room)

    def test_an_anonymous_client_is_not_the_room(self) -> None:
        """A socket that has not said hello yet gets an `anon-N` id. Guessing
        that it is the room would answer a stranger out loud in the bedroom."""
        self.assertFalse(ears.Session(ws=None).in_room)


class LiveVoiceRouteTests(unittest.TestCase):
    """`LIVE_VOICE_ROUTE` says where the ROOM's voice goes, not everyone's."""

    def test_a_live_session_starts_with_no_route_claimed(self) -> None:
        """False until a session actually opens. The half-duplex guard reads
        this on every audio chunk, and a default of True would gag a laptop
        microphone for as long as the bedroom speaker happened to be busy."""
        self.assertFalse(ears.Session(ws=None).live_to_room)

    def test_the_room_setting_cannot_send_a_laptop_answer_to_the_tv(self) -> None:
        """The setting is one half of the decision and the session is the
        other. Asserted on the real setting rather than a stubbed one, because
        the bug was believing the setting on its own."""
        self.assertTrue(ears.LIVE_TV, "the standing route is the TV")
        room = _session(id="burse-stage")
        laptop = _session(id="macbook-air", room=False)
        # The room, with that setting: out loud on the TV.
        self.assertTrue(ears.LIVE_TV and room.in_room)
        # The laptop, with the same setting: back down its own socket.
        self.assertFalse(ears.LIVE_TV and laptop.in_room)


if __name__ == "__main__":
    unittest.main()
