"""Texts stay on his phone unless he says otherwise.

Chris, 2026-09-04: "make him stop announcing all messages too." By then the
watcher had read 153 texts into the bedroom: Megan's, a friend's, two
purchase codes and a login code, several of them with his girlfriend in the
room. The switch that existed ("Spoken announcements") also covers missed
calls, so texts get one of their own, and it starts off.

What this file guards:

- A burst of texts never reaches ambient.announce while "Read texts aloud" is
  off: nothing is spoken, nothing pulses, and the phone's "last thing the
  room heard" line never learns the text. The rows are still consumed, so
  turning the switch on later does not replay a backlog.
- Flip it on and the same burst is announced, with the sender's name.
- Missed calls are not texts: they go out on "Spoken announcements" alone,
  whatever the texts switch says.
- The switch defaults to off, has no .env back door, and turning "Spoken
  announcements" on does not turn it on.
"""
from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import settings
import watcher


def _text(who: str, body: str) -> dict:
    return {"handle": "+13105550100", "group": "", "who": who,
            "text": body, "service": False}


def _burst(source: watcher.Source, events: list[dict]) -> None:
    """Feed a burst the way the loop does, past the coalesce and cooldown
    windows, so drain() has to decide now."""
    now = time.time()
    source.pending = list(events)
    source.pending_since = now - watcher.COALESCE_SECONDS - 1
    source.last_fired = now - watcher.COOLDOWN_SECONDS - 1
    watcher.drain(source, now)


class Switches(unittest.TestCase):

    def setUp(self) -> None:
        self.before = {k: settings.get(k) for k in ("announce", "announce_texts")}
        self.said: list[tuple[str, str]] = []
        self.arrived = threading.Event()

        def announce(text, signal="message", **kw):
            self.said.append((text, signal))
            self.arrived.set()
            return {"ok": True, "spoken": True, "text": text}

        p = mock.patch.object(watcher.ambient, "announce", side_effect=announce)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self) -> None:
        settings.update(self.before)


class TextsOff(Switches):

    def setUp(self) -> None:
        super().setUp()
        settings.update({"announce": True, "announce_texts": False})

    def test_a_burst_of_texts_never_reaches_the_room(self) -> None:
        src = watcher.Messages(watcher.CHAT_DB)
        with mock.patch.object(watcher, "log") as log:
            _burst(src, [_text("Kiki", "Oh that's sexy yea I'm down"),
                         _text("Kiki", "Tomorrow? I'm climbing today")])
        self.assertFalse(self.arrived.wait(0.5))
        self.assertEqual(self.said, [])
        # The burst is gone, not parked: the switch going on later must not
        # replay it.
        self.assertEqual(src.pending, [])
        line = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("2 new event(s), not read aloud", line)
        self.assertIn("'Read texts aloud' is off", line)

    def test_a_missed_call_still_goes_out(self) -> None:
        src = watcher.Calls(watcher.CALL_DB)
        _burst(src, [{"who": "Dad", "answered": False}])
        self.assertTrue(self.arrived.wait(2))
        self.assertEqual(self.said, [("Missed call from Dad.", "call")])


class TextsOn(Switches):

    def setUp(self) -> None:
        super().setUp()
        settings.update({"announce": True, "announce_texts": True})

    def test_the_same_burst_is_announced_with_the_name(self) -> None:
        src = watcher.Messages(watcher.CHAT_DB)
        _burst(src, [_text("Megan", "morningg boo")])
        self.assertTrue(self.arrived.wait(2))
        self.assertEqual(self.said, [("Megan texted you: morningg boo", "message")])


class TheDefault(unittest.TestCase):

    def test_texts_start_off_and_have_no_env_back_door(self) -> None:
        row = settings.BY_NAME["announce_texts"]
        self.assertEqual(row["kind"], "toggle")
        self.assertIs(row["default"], False)
        self.assertNotIn("env", row)
        self.assertEqual(row["label"], "Read texts aloud")

    def test_turning_announcements_on_does_not_turn_texts_on(self) -> None:
        before = {k: settings.get(k) for k in ("announce", "announce_texts")}
        try:
            settings.update({"announce": False, "announce_texts": False})
            settings.update({"announce": True})
            self.assertTrue(settings.get("announce"))
            self.assertFalse(settings.get("announce_texts"))
            self.assertFalse(watcher.Messages(watcher.CHAT_DB).enabled())
            self.assertTrue(watcher.Calls(watcher.CALL_DB).enabled())
        finally:
            settings.update(before)


if __name__ == "__main__":
    unittest.main()
