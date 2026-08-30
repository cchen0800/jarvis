"""He told Chris it was 6:28 in the morning at half past eleven at night.

Twice, to the minute. 23:05 local came back as "6 05 in the morning" and
23:28 as "6 28 AM. You're up early, dude." Both are exactly UTC: the live
model carries its own clock, that clock is seven hours ahead of the bedroom,
and it was handed a bare "The time is Saturday 23:28." A bare number invites
a conversion. It made one, confidently, and then commented on Chris's sleep.

Two fixes, and they are different in kind. The system prompt now names the
place and names the mistake, which is the most a line of prose can do. The
clock also rides in room_state, which he calls on nearly every turn: a time
that arrives in a tool result is fresh and believed, and a time written into
the prompt at session start is neither.
"""
from __future__ import annotations

import datetime
import re
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import ambient, live


class SayingTheTimeTests(unittest.TestCase):

    def test_it_says_where_as_well_as_when(self) -> None:
        self.assertIn("Los Angeles", ambient.now_line())

    def test_it_is_the_bedrooms_clock_not_the_models(self) -> None:
        # 2026-08-30 06:28 UTC is 2026-08-29 23:28 in Los Angeles. The whole
        # bug is the difference between those two sentences.
        t = datetime.datetime(2026, 8, 30, 6, 28,
                              tzinfo=datetime.timezone.utc).timestamp()
        said = ambient.now_line(t)
        self.assertIn("11:28 PM", said)
        self.assertIn("Saturday", said)
        self.assertNotIn("6:28", said)

    def test_it_is_said_the_way_a_person_says_it(self) -> None:
        # Spoken out loud, so twelve hour with AM or PM, never "23:28".
        said = ambient.now_line()
        self.assertRegex(said, r"\d{1,2}:\d{2} (AM|PM)")
        self.assertNotRegex(said, r"\b(1[3-9]|2[0-3]):\d{2}\b")

    def test_the_day_and_the_date_come_with_it(self) -> None:
        # Midnight is where a wrong clock changes the date too, and "what is
        # today" is a question he gets asked.
        said = ambient.now_line()
        self.assertTrue(re.search(r"^\w+day \d{1,2} \w+ \d{4},", said), said)


class WhereHeReadsItTests(unittest.TestCase):

    def test_the_room_carries_the_clock(self) -> None:
        # He calls this on nearly every turn already, and it is always fresh.
        self.assertIn("Los Angeles", server._room().get("now", ""))

    def test_so_does_the_one_that_runs_in_process(self) -> None:
        # Two implementations of room_state, and a fix in one of them is a
        # fix on one machine. This project has been caught by that before.
        out = live.Tools()._room_state({})
        self.assertIn("Los Angeles", out.get("now", ""))

    def test_the_prompt_names_the_clock_not_to_use(self) -> None:
        ctx = live.persona_context()
        self.assertIn("Los Angeles", ctx)
        self.assertIn("UTC", ctx, "naming the wrong answer is what makes "
                                  "a prompt rule stick")

    def test_and_admits_the_prompt_clock_goes_stale(self) -> None:
        # It is written once, when the session opens, and a session can run
        # ten minutes. The tool is the thing that is current.
        self.assertIn("room_state", live.persona_context())
