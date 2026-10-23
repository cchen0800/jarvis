"""Every door that speaks reads the off switch, and quiet hours too.

ambient.announce has always read both. Three doors went straight to the
speaker and read neither (2026-10-21 audit): POST /say, the MCP say tool,
and the pilot's narration. So a browser job started from Telegram could
narrate in the bedroom at 3 AM, and a model could talk with Jarvis off.

The rule, in speech.hush:
- off is off for every voice, asked or not;
- quiet hours hold back what nobody asked for;
- an answer to Chris speaks at any hour. The ear marks its own lines
  `asked`, and so does the pilot for a question it put to him and its
  outcome, because that question needs his answer in seconds.
"""
from __future__ import annotations

import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import mcp_server
import server
from homectl import ambient, speech, standby
from homectl.pilot import act, ceremony, job, room


class TheRuleTests(unittest.TestCase):

    def _hush(self, asked: bool, off: bool = False, quiet: bool = False) -> str:
        with mock.patch.object(standby, "is_off", return_value=off), \
             mock.patch.object(ambient, "is_quiet", return_value=quiet):
            return speech.hush(asked=asked)

    def test_off_silences_everything(self) -> None:
        self.assertEqual(self._hush(asked=False, off=True), "Jarvis is off")
        self.assertEqual(self._hush(asked=True, off=True), "Jarvis is off")

    def test_quiet_hours_hold_what_nobody_asked_for(self) -> None:
        self.assertEqual(self._hush(asked=False, quiet=True), "quiet hours")

    def test_an_answer_speaks_at_any_hour(self) -> None:
        self.assertEqual(self._hush(asked=True, quiet=True), "")

    def test_the_day_is_open(self) -> None:
        self.assertEqual(self._hush(asked=False), "")


class TheSayRouteTests(unittest.TestCase):

    def setUp(self) -> None:
        p = mock.patch.object(speech, "announce", return_value={"ok": True, "said": "x"})
        p.start()
        self.addCleanup(p.stop)

    def _say(self, body: dict, **when) -> dict:
        with mock.patch.object(speech, "hush",
                               side_effect=lambda asked=False: (
                                   "Jarvis is off" if when.get("off") else
                                   "quiet hours" if when.get("quiet") and not asked else "")):
            return server.ROUTES["POST"]["/say"]({}, body)

    def test_the_route_asks_first(self) -> None:
        out = self._say({"text": "Opening Amazon."}, quiet=True)
        self.assertFalse(out["spoken"])
        self.assertEqual(out["reason"], "quiet hours")
        speech.announce.assert_not_called()

    def test_off_wins_over_asked(self) -> None:
        out = self._say({"text": "Yes?", "asked": True}, off=True)
        self.assertFalse(out["spoken"])
        speech.announce.assert_not_called()

    def test_the_ears_answer_speaks_at_night(self) -> None:
        self._say({"text": "It's Tuesday.", "asked": True}, quiet=True)
        speech.announce.assert_called_once()

    def test_the_ear_marks_its_lines(self) -> None:
        """Every /say the ear posts is an answer to his voice."""
        from pathlib import Path
        src = (Path(server.__file__).parent / "ears.py").read_text()
        posts = src.split('_post("/say"')[1:]
        self.assertEqual(len(posts), 4)
        for body in posts:
            self.assertIn('"asked": True', body.split("30)")[0])


class TheMcpSayTests(unittest.TestCase):

    def test_it_takes_the_announcement_door(self) -> None:
        with mock.patch.object(ambient, "announce",
                               return_value={"ok": True, "spoken": False,
                                             "reason": "quiet hours"}) as door, \
             mock.patch.object(speech, "announce") as straight:
            out = mcp_server.say("The laundry is done.", volume=0.4)
        straight.assert_not_called()
        door.assert_called_once()
        self.assertEqual(door.call_args.kwargs.get("volume"), 0.4)
        self.assertIn("quiet hours", out)

    def test_the_announcement_door_holds_it_at_night(self) -> None:
        with mock.patch.object(standby, "is_off", return_value=False), \
             mock.patch.object(ambient, "announce_enabled", return_value=True), \
             mock.patch.object(ambient, "is_quiet", return_value=True), \
             mock.patch.object(ambient, "hold") as hold, \
             mock.patch.object(ambient.config, "update_state"), \
             mock.patch.object(speech, "announce") as straight:
            out = ambient.announce("The laundry is done.", signal="")
        straight.assert_not_called()
        hold.assert_called_once()
        self.assertTrue(out["held"])


class ThePilotTests(unittest.TestCase):

    def setUp(self) -> None:
        self.posts: list[dict] = []
        p = mock.patch.object(room, "post",
                              side_effect=lambda path, body, timeout=0: self.posts.append(body) or {"ok": True})
        p.start()
        self.addCleanup(p.stop)

    def test_narration_is_not_asked(self) -> None:
        act.say("Opening Amazon.")
        self.assertEqual(self.posts, [{"text": "Opening Amazon.", "asked": False}])

    def test_its_question_to_him_is(self) -> None:
        j = job._new("buy batteries", "amazon")
        with mock.patch.object(act, "silence", return_value={"ok": True}), \
             mock.patch.object(job, "_bar", lambda t: None):
            ceremony.ask(j, "Place it?", wait_s=0.1)
        said = [b for b in self.posts if b.get("text") == "Place it?"]
        self.assertEqual(said, [{"text": "Place it?", "asked": True}])


if __name__ == "__main__":
    unittest.main()
