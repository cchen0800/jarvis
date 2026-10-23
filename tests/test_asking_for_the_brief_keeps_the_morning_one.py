"""Asking for the brief is an answer, and the morning brief still comes.

Before the 2026-10-21 audit, "what's my brief" at 1 AM did three wrong
things at once:
- it went out as an urgent announcement, which skips the announcements
  setting and quiet hours, and it ignored the asker's own `speak`: the
  phone with "Answer on the TV" off still got it read aloud;
- it marked the day's brief done, so at 8 AM the morning brief never came;
- it used up what the night held back, so the morning had nothing to tell.

Now an asked brief goes out the way every answer does: spoken only if the
asker wants it spoken, and never while Jarvis is off. Asked before the
morning brief is due, it is a look ahead and touches neither the day's mark
nor the night's list. The morning brief itself is unchanged.
"""
from __future__ import annotations

import unittest
from datetime import datetime
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import ambient, config, firetv, speech, standby, today

NIGHT = datetime(2026, 10, 22, 1, 0).timestamp()
MORNING = datetime(2026, 10, 22, 10, 0).timestamp()


class BriefTestCase(unittest.TestCase):

    def setUp(self) -> None:
        self.stamped: list[dict] = []
        self.held_clear: list[bool] = []

        def held(clear: bool = False):
            self.held_clear.append(clear)
            return [{"text": "Dad texted.", "kind": "message", "at": 0}]

        for target, name, kw in (
                (ambient, "_brain", {"return_value": "Big day. Do the review."}),
                (ambient, "held", {"side_effect": held}),
                (ambient, "announce", {"return_value": {"spoken": True}}),
                (config, "update_state",
                 {"side_effect": lambda **k: self.stamped.append(k)}),
                (firetv, "_showing_hdmi", {"return_value": False}),
                (today, "facts", {"return_value": {"lines": []}}),
                (speech, "say", {"return_value": {"ok": True}}),
                (standby, "is_off", {"return_value": False})):
            p = mock.patch.object(target, name, **kw)
            p.start()
            self.addCleanup(p.stop)

    @property
    def marked_done(self) -> bool:
        return any("brief_done_on" in k for k in self.stamped)


class AtNightTests(BriefTestCase):

    def test_it_does_not_cancel_the_morning_brief(self) -> None:
        ambient.deliver_brief(NIGHT, asked=True)
        self.assertFalse(self.marked_done,
                         "asked at 1 AM, it marked the day done")

    def test_it_leaves_the_nights_list_for_the_morning(self) -> None:
        out = ambient.deliver_brief(NIGHT, asked=True)
        self.assertEqual(self.held_clear, [False])
        self.assertTrue(out["brief"])

    def test_it_is_an_answer_not_an_announcement(self) -> None:
        ambient.deliver_brief(NIGHT, asked=True, speaker="TV")
        ambient.announce.assert_not_called()
        speech.say.assert_called_once()
        self.assertEqual(speech.say.call_args.kwargs.get("speaker"), "TV")

    def test_an_asker_who_wants_it_quiet_gets_it_quiet(self) -> None:
        out = ambient.deliver_brief(NIGHT, asked=True, speak=False)
        speech.say.assert_not_called()
        ambient.announce.assert_not_called()
        self.assertIsNone(out["spoken"])
        self.assertTrue(out["brief"], "the words still come back to the asker")

    def test_off_is_off(self) -> None:
        with mock.patch.object(standby, "is_off", return_value=True):
            ambient.deliver_brief(NIGHT, asked=True)
        speech.say.assert_not_called()
        ambient.announce.assert_not_called()


class InTheMorningTests(BriefTestCase):

    def test_asked_when_due_it_is_the_days_brief(self) -> None:
        """At 10 AM it is the brief, so the clock does not give it twice."""
        ambient.deliver_brief(MORNING, asked=True)
        self.assertTrue(self.marked_done)
        self.assertEqual(self.held_clear, [True])

    def test_the_morning_brief_itself_is_unchanged(self) -> None:
        ambient.deliver_brief(MORNING)
        self.assertTrue(self.marked_done)
        self.assertEqual(self.held_clear, [True])
        ambient.announce.assert_called_once()
        self.assertTrue(ambient.announce.call_args.kwargs.get("urgent"))


class TheAskRouteTests(unittest.TestCase):

    def test_the_spoken_ask_passes_its_own_speak(self) -> None:
        with mock.patch.object(ambient, "deliver_brief",
                               return_value={"brief": "Big day.", "spoken": None}) as brief, \
             mock.patch.object(config, "update_state"):
            out = server._ask_route("what's my brief", speak=False, speaker="TV")
        self.assertEqual(out["source"], "brief")
        brief.assert_called_once_with(asked=True, speak=False, speaker="TV")


if __name__ == "__main__":
    unittest.main()
