"""`tools/audit.py` finds the failures of 2026-09-04 in the logs.

Chris's review of that evening was fifteen click rows with only their
arguments, a payload read out loud, two look_ups he "can't read", and a
walker crash that lived in a log with no clock. Each one is a rule here, with
his exact strings, so the next morning's review leads with them. The turn log
also keeps what the panel did beside the click (element and landing), which
is what turns "Clicked it" into something a person can check.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import convo
from tools import audit

SESSION = "1788506546"


def turn(heard: str, said: str, tools=None, flags=None, t: float = 1.0) -> dict:
    return {"t": t, "session": SESSION, "kind": "turn", "heard": heard,
            "said": said, "tools": tools or [], "errors": [],
            "flags": flags or [], "reply_ms": 100, "turn_ms": 900}


# 00:24:01, spoken literally.
PAYLOAD_SAID = ('response:queue{action:resume_watching,already_watched:[2,1],'
                'confirm:false,say:Playing "React State vs Ref: Which One to '
                'Use?!" from where you left off.,what:React State vs Ref: Which '
                'One to Use?!My bad,  dude.  What\'s  up?')

STAGE_LOG = """BurseStage: room live
BurseStage: panel full center https://www.youtube.com/results?search_query=skateboarding
BurseStage: panel frame 0,0 1920x1080
BurseStage: panel read failed: A JavaScript exception occurred
BurseStage: panel loaded www.youtube.com
BurseStage: panel clicked ref_3 "YouTube Premium Home"
BurseStage: panel clicked at 50,50% "I AM 18 OR OLDER - ENTER"
BurseStage: panel hidden
"""


class FindingsTests(unittest.TestCase):
    def test_a_payload_that_reached_speech_is_flagged(self) -> None:
        row = turn("This thing sucks.", PAYLOAD_SAID,
                   [{"name": "tv_queue", "args": {"action": "resume_watching"},
                     "ok": True, "ms": 8}])
        self.assertIn("spoken-payload", audit.findings(row))
        clean = turn("This thing sucks.", "My bad, dude. What's up?")
        self.assertNotIn("spoken-payload", audit.findings(clean))

    def test_a_click_claim_with_no_landing_is_flagged(self) -> None:
        # 00:21:55: "Clicked it and hit enter", then a Google sign-in page.
        row = turn("I am eighteen or older, enter on the screen.",
                   "Clicked it and hit enter.",
                   [{"name": "browse",
                     "args": {"action": "stage_click", "ref": "ref_1",
                              "enter": True}, "ok": True, "ms": 903}])
        self.assertIn("click-unlanded", audit.findings(row))

    def test_a_click_that_landed_elsewhere_is_flagged(self) -> None:
        # 01:37: asked for the first video, hit the nav, said it was a video.
        row = turn("Play the first one.", "Playing the first video.",
                   [{"name": "browse",
                     "args": {"action": "stage_click", "like": "first video"},
                     "ok": True, "ms": 400, "ref": "ref_3",
                     "clicked": "YouTube Premium Home",
                     "landed": "https://www.youtube.com/premium",
                     "landed_title": "YouTube Premium"}])
        self.assertIn("click-elsewhere", audit.findings(row))
        honest = dict(row, said="Clicked YouTube Premium Home, not a video.")
        self.assertNotIn("click-elsewhere", audit.findings(honest))
        self.assertNotIn("click-unlanded", audit.findings(honest))

    def test_a_long_answer_he_cut_off_is_flagged(self) -> None:
        said = " ".join(["the algorithm weighs watch time and clicks"] * 8)
        row = turn("Why is that? Diagnose it.", said, flags=["interrupted"])
        self.assertIn("long-interrupted", audit.findings(row))
        short = turn("Good night.", "TV and music are off. Lights are out.",
                     flags=["interrupted"])
        self.assertNotIn("long-interrupted", audit.findings(short))

    def test_a_look_up_he_could_not_read_is_flagged(self) -> None:
        # 00:29:26, with the speech layer's double spaces left in.
        row = turn("Text Erin, how's it going?",
                   "I put  Erins  maps  up,  but  for some  reason  I can't  "
                   "read it.",
                   [{"name": "look_up", "args": {"what": "Erin near West LA",
                                                 "kind": "maps"},
                     "ok": True, "ms": 340}])
        self.assertIn("unreadable", audit.findings(row))

    def test_a_clean_turn_has_no_findings(self) -> None:
        row = turn("Lights off.", "Done.",
                   [{"name": "set_light", "args": {"on": False}, "ok": True,
                     "ms": 40}])
        self.assertEqual(audit.findings(row), [])


class StageLogTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "stage.log").write_text(STAGE_LOG)

    def test_the_walker_crash_and_the_clicks_are_read(self) -> None:
        events = audit.load_stage(self.dir / "stage.log")
        whats = [e["what"] for e in events]
        self.assertIn("read failed", whats)
        crash = next(e for e in events if e["what"] == "read failed")
        self.assertEqual(crash["error"], "A JavaScript exception occurred")
        clicks = [e for e in events if e["what"] == "clicked"]
        self.assertEqual([(c["ref"], c["label"]) for c in clicks],
                         [("ref_3", "YouTube Premium Home"),
                          ("at 50,50%", "I AM 18 OR OLDER - ENTER")])

    def test_the_summary_counts_walker_failures(self) -> None:
        events = audit.load_stage(self.dir / "stage.log")
        self.assertEqual(audit.summary([], events).get("walker-failed"), 1)


class TimelineTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        rows = [
            {"t": 10.0, "session": SESSION, "kind": "open", "model": "m",
             "route": "tv"},
            turn("This thing sucks.", PAYLOAD_SAID, t=11.0),
            turn("Lights off.", "Done.", t=12.0),
        ]
        (self.dir / "conversation.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows))
        (self.dir / "stage.log").write_text(STAGE_LOG)

    def test_the_timeline_shows_both_logs_and_the_flags(self) -> None:
        rows = audit.load_turns(self.dir / "conversation.jsonl")
        stage = audit.load_stage(self.dir / "stage.log")
        text = audit.render(rows, stage)
        self.assertIn("chris: This thing sucks. [spoken-payload]", text)
        self.assertIn("chris: Lights off.\n", text)
        self.assertIn('clicked ref_3 "YouTube Premium Home"', text)
        self.assertIn("read failed", text)

    def test_since_keeps_only_recent_rows(self) -> None:
        rows = audit.load_turns(self.dir / "conversation.jsonl",
                                since_s=1.5, now=13.0)
        self.assertEqual([r["t"] for r in rows], [12.0])

    def test_main_exits_with_the_number_of_flagged_turns(self) -> None:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["--all", "--dir", str(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("spoken-payload", out.getvalue())
        self.assertIn("walker-failed", out.getvalue())

    def test_since_parses_his_units(self) -> None:
        self.assertEqual(audit.parse_since("3h"), 10800)
        self.assertEqual(audit.parse_since("90m"), 5400)
        self.assertEqual(audit.parse_since("2d"), 172800)
        with self.assertRaises(ValueError):
            audit.parse_since("soon")


class StampedStageLogTests(unittest.TestCase):
    """Since 2026-09-04 BurseStage writes the clock and the real exception
    on every line, so the panel's lines land between the turns."""

    STAMPED = (
        "2026-09-04 01:37:10.100 BurseStage: panel full center "
        "https://www.youtube.com/results?search_query=skateboarding\n"
        "2026-09-04 01:37:11.500 BurseStage: panel read failed: A JavaScript "
        "exception occurred: TypeError: null is not an object (evaluating "
        "'el.getBoundingClientRect') (line 212)\n"
        "2026-09-04 01:37:14.000 BurseStage: panel clicked ref_3 "
        "\"YouTube Premium Home\"\n")

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "stage.log").write_text(self.STAMPED)
        self.t0 = audit._stamp_to_t("2026-09-04 01:37:10.100")

    def test_the_stamp_and_the_exception_text_are_read(self) -> None:
        events = audit.load_stage(self.dir / "stage.log")
        self.assertAlmostEqual(events[0]["t"], self.t0, places=3)
        self.assertAlmostEqual(events[1]["t"] - events[0]["t"], 1.4, places=3)
        self.assertIn("null is not an object", events[1]["error"])
        self.assertIn("(line 212)", events[1]["error"])

    def test_panel_lines_land_between_the_turns(self) -> None:
        rows = [turn("Play the first one.", "On it.", t=self.t0 + 1.0),
                turn("What happened?", "It went to YouTube Premium.",
                     t=self.t0 + 5.0)]
        text = audit.render(rows, audit.load_stage(self.dir / "stage.log"))
        lines = text.splitlines()
        order = [i for i, line in enumerate(lines)
                 if "panel: full" in line or "chris: Play" in line
                 or "panel: read failed" in line or "panel: clicked" in line
                 or "chris: What" in line]
        self.assertEqual(
            [lines[i].split("  ", 1)[1][:14] for i in order],
            ["panel: full ce", "chris: Play th", "panel: read fa",
             "panel: clicked", "chris: What ha"])
        self.assertNotIn("no clock", text)

    def test_an_old_log_without_a_clock_still_lists(self) -> None:
        (self.dir / "stage.log").write_text(STAGE_LOG)
        text = audit.render([], audit.load_stage(self.dir / "stage.log"))
        self.assertIn("no clock", text)
        self.assertIn('clicked ref_3 "YouTube Premium Home"', text)


class TurnLogKeepsTheLandingTests(unittest.TestCase):
    def test_a_click_result_keeps_the_element_and_the_landing(self) -> None:
        t = convo.Turn("s")
        t.tool("browse", {"action": "stage_click", "like": "first video"},
               {"ok": True, "clicked": "YouTube Premium Home", "ref": "ref_3",
                "landed": "https://www.youtube.com/premium",
                "landed_title": "YouTube Premium", "landed_note": ""},
               0.4)
        row = t.tools[0]
        self.assertEqual(row["ref"], "ref_3")
        self.assertEqual(row["clicked"], "YouTube Premium Home")
        self.assertEqual(row["landed"], "https://www.youtube.com/premium")
        self.assertEqual(row["landed_title"], "YouTube Premium")
        self.assertNotIn("landed_note", row)      # empty stays off the row

    def test_a_plain_result_adds_nothing(self) -> None:
        t = convo.Turn("s")
        t.tool("set_light", {"on": False}, {"ok": True}, 0.04)
        self.assertEqual(set(t.tools[0]), {"name", "args", "ok", "ms"})


if __name__ == "__main__":
    unittest.main()
