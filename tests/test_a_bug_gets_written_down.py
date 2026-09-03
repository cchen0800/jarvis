"""A bug Chris says out loud, with the evidence around it.

Chris, 2026-09-02: "Create a feature where I can describe a bug and then he
logs it to a database. Even better, there should probably be screenshots and
records associated to the time of the bug."

The bugs that cost this project days had no stack trace. "He didn't hear me",
"the light didn't move", "the TV is showing the wireframe" -- reported from
memory hours later, by which time the frame had been overwritten, the turn had
rolled out of the log and the daemon had restarted.

What this file guards:

- The report always lands. A missing screenshot, a dead daemon, a broken
  Spotify token, even a database that will not open: none of them may lose his
  sentence, and the last one puts it in `unfiled.jsonl` and says so.
- The screenshot is copied out of the stage's one overwritten file, and its
  age rides with it. A frame from after the screen recovered is labelled
  stale, out loud, instead of passing as evidence.
- The turns window looks BACKWARDS: the bug already happened, so the record
  is what was said and which tool failed just before he complained.
- The build is on the row, because a bug filed against yesterday's binary is
  a different bug.
- Said twice in a day it is one bug seen twice; said again a week later it is
  its own row with its own frame.
- Reading them back never claims the screen. That claim belongs to whatever
  actually pushed the card.
- Both live doors carry the tool, and it survives on a machine with no TV,
  because a bug must be reportable from anywhere.
"""
from __future__ import annotations

import json
import sqlite3
import time
import unittest
from unittest import mock

from tests import support  # noqa: F401
from homectl import bugs, config, live


def _clean() -> None:
    root = bugs._root()
    if root.exists():
        for p in sorted(root.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        root.rmdir()


def _shot(age_s: float = 0.0) -> None:
    """The stage's photograph of itself, as the app leaves it."""
    path = config.APP_DIR / "BurseStage" / "shot.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xd8\xff\xe0" + b"pixels" * 40 + b"\xff\xd9")
    when = time.time() - age_s
    import os
    os.utime(path, (when, when))


def _no_shot() -> None:
    path = config.APP_DIR / "BurseStage" / "shot.jpg"
    if path.exists():
        path.unlink()


class TheSentenceAlwaysLands(unittest.TestCase):
    """The one rule: he is annoyed, he said a sentence, and it gets written
    down. Everything else on the record is a bonus."""

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()
        _no_shot()

    def test_a_bug_needs_a_sentence(self):
        out = bugs.report("   ")
        self.assertFalse(out["ok"])
        self.assertIn("what went wrong", out["say"])

    def test_it_lands_with_every_source_of_evidence_broken(self):
        """No screenshot, no conversation log, no lights, no screen, no git.
        The row still exists and still holds his words."""
        with mock.patch.object(bugs, "_turns",
                               side_effect=RuntimeError("no log")), \
             mock.patch.object(bugs, "_room", return_value={}), \
             mock.patch.object(bugs, "_git", return_value=""):
            try:
                out = bugs.report("he did not hear me at all this morning")
            except Exception as e:                # evidence must never raise up
                self.fail(f"a broken room lost the report: {e}")
        self.assertTrue(out["ok"], out)
        self.assertEqual(bugs.get(out["id"])["bug"]["what"],
                         "he did not hear me at all this morning")

    def test_a_database_that_will_not_open_still_keeps_his_words(self):
        with mock.patch.object(bugs, "_connect",
                               side_effect=sqlite3.OperationalError("locked")):
            out = bugs.report("the room went silent halfway through")
        self.assertTrue(out["ok"], out)
        self.assertTrue(out["unfiled"])
        rows = [json.loads(l) for l in
                bugs._unfiled_file().read_text().splitlines()]
        self.assertEqual(rows[0]["what"], "the room went silent halfway through")
        self.assertIn("locked", rows[0]["unfiled_why"])
        self.assertIn("unfiled", out["say"])

    def test_the_words_are_his_and_are_not_reshaped(self):
        out = bugs.report("  you   said the lights were off  and they were not ")
        self.assertEqual(bugs.get(out["id"])["bug"]["what"],
                         "you said the lights were off and they were not")

    def test_a_guessed_area_is_refused_rather_than_kept(self):
        """An area the model invented is worse than none, so anything off the
        list is dropped instead of stored."""
        out = bugs.report("something broke", area="the vibe",
                          severity="catastrophic")
        row = bugs.get(out["id"])["bug"]
        self.assertEqual(row["area"], "")
        self.assertEqual(row["severity"], "")


class TheScreenshotIsEvidenceOrItSaysSo(unittest.TestCase):
    """`BurseStage/shot.jpg` is one file the app overwrites every few
    seconds. It has to be copied now, and its age decides whether it means
    anything."""

    def setUp(self):
        _clean()

    def tearDown(self):
        _clean()
        _no_shot()

    def test_the_frame_is_copied_out_before_it_is_overwritten(self):
        _shot()
        out = bugs.report("the card on the screen was the wrong one")
        kept = bugs.get(out["id"])["bug"]["shot_path"]
        self.assertTrue(kept.endswith(f"{out['id']}/shot.jpg"))
        original = (config.APP_DIR / "BurseStage" / "shot.jpg").read_bytes()
        from pathlib import Path
        self.assertEqual(Path(kept).read_bytes(), original)
        # ...and it survives the app writing a new frame over the source
        _shot()
        self.assertEqual(Path(kept).read_bytes(), original)

    def test_a_stale_frame_is_called_stale_out_loud(self):
        _shot(age_s=bugs.SHOT_FRESH_S + 270)
        out = bugs.report("he showed the wireframe again")
        self.assertTrue(out["stale_shot"])
        self.assertTrue(out["shot"]["stale"])
        self.assertIn("seconds old", out["say"])
        self.assertTrue(bugs.get(out["id"])["screen"]["body"])

    def test_a_fresh_frame_is_not_hedged(self):
        _shot(age_s=1.0)
        out = bugs.report("the lights went the wrong colour")
        self.assertFalse(out["stale_shot"])
        self.assertNotIn("old", out["say"])

    def test_no_frame_at_all_says_why(self):
        _no_shot()
        out = bugs.report("the screen was black when he answered")
        self.assertTrue(out["ok"])
        self.assertFalse(out["shot"]["ok"])
        self.assertIn("No screenshot", out["say"])
        self.assertIsNone(bugs.get(out["id"])["bug"].get("shot_path"))
        self.assertFalse(bugs.get(out["id"])["bug"]["has_shot"])


class TheRecordsAreFromBeforeHeComplained(unittest.TestCase):
    """The bug already happened. So the window looks backwards, and the proof
    is a tool call that failed while Jarvis said it worked."""

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()

    def test_the_failed_tool_call_is_on_the_record(self):
        from homectl import convo
        turn = {"t": time.time() - 30, "kind": "turn", "session": "s1",
                "heard": "turn off the lights", "said": "Lights are off.",
                "tools": [{"name": "set_light",
                           "args": {"name": "all", "on": False},
                           "ok": False, "ms": 4100}],
                "errors": ["Govee 429"], "flags": ["slow_reply"],
                "reply_ms": 3900}
        with mock.patch.object(convo, "read", return_value=[turn]):
            out = bugs.report("you said the lights were off and they were not")
        self.assertEqual(out["turns_kept"], 1)
        rec = bugs.get(out["id"], with_records=True)["records"]["turns"]
        self.assertEqual(rec["window_h"], bugs.TURNS_WINDOW_H)
        self.assertIn("set_light", rec["text"])
        self.assertIn("FAILED", rec["text"])
        self.assertIn("Govee 429", rec["text"])

    def test_the_window_looks_backwards_only(self):
        from homectl import convo
        seen = {}

        def _read(limit, since_hours=None):
            seen.update({"limit": limit, "hours": since_hours})
            return []

        with mock.patch.object(convo, "read", _read):
            bugs.report("he answered a question I did not ask")
        self.assertEqual(seen["hours"], bugs.TURNS_WINDOW_H)
        self.assertGreater(seen["limit"], 0)

    def test_the_build_is_on_the_row(self):
        out = bugs.report("the panel would not go full screen")
        rec = bugs.get(out["id"], with_records=True)
        self.assertEqual(rec["records"]["build"]["profile"], "dev")
        self.assertTrue(rec["records"]["build"]["host"])
        # ...and where a reader will look for it: on the bug itself
        self.assertIn("commit_sha", rec["bug"])

    def test_the_room_and_the_screen_are_read_apart(self):
        """"The light did not turn off" is a different bug when the bulb says
        it is off, and the screen's two halves (what the room asked for, what
        the appliance reports) are the gap that IS the bug."""
        out = bugs.report("the light stayed on")
        rec = bugs.get(out["id"], with_records=True)["records"]
        self.assertIn("lights", rec["room"])
        self.assertIn("wanted", rec["screen"])
        self.assertIn("reported", rec["screen"])

    def test_one_dead_source_does_not_cost_the_others(self):
        from homectl import lights
        with mock.patch.object(lights, "snapshot",
                               side_effect=RuntimeError("govee down")):
            out = bugs.report("everything felt broken at once")
        rec = bugs.get(out["id"], with_records=True)["records"]
        self.assertFalse(rec["room"]["lights"]["ok"])
        self.assertIn("govee down", rec["room"]["lights"]["why"])
        self.assertIn("scene", rec["room"])


class SaidTwiceIsOneBug(unittest.TestCase):

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()

    def test_the_same_complaint_today_adds_to_the_first(self):
        first = bugs.report("the bedroom lights did not turn off when I asked")
        again = bugs.report("lights didn't turn off when I asked him")
        self.assertEqual(again["id"], first["id"])
        self.assertTrue(again["again"])
        self.assertEqual(again["seen"], 2)
        self.assertEqual(len(bugs.listing()["bugs"]), 1)
        got = bugs.get(first["id"])
        self.assertEqual(got["bug"]["seen"], 2)
        self.assertIn("happened again", got["notes"][-1]["text"])

    def test_a_different_complaint_is_its_own_bug(self):
        bugs.report("the lights did not turn off")
        second = bugs.report("the music came out at twelve percent")
        self.assertFalse(second.get("again"))
        self.assertEqual(len(bugs.listing()["bugs"]), 2)

    def test_the_same_thing_a_week_later_is_its_own_row(self):
        old = time.time() - 8 * 86400
        bugs.report("he did not hear me", now=old)
        again = bugs.report("he did not hear me")
        self.assertFalse(again.get("again"))
        self.assertEqual(len(bugs.listing()["bugs"]), 2)

    def test_a_closed_bug_is_not_reopened_by_a_new_report(self):
        first = bugs.report("the screen stayed on the old card")
        bugs.resolve(first["id"], fix="stage.summary read the ack")
        again = bugs.report("the screen stayed on the old card")
        self.assertNotEqual(again["id"], first["id"])
        self.assertEqual(bugs.get(first["id"])["bug"]["status"], "fixed")


class ReadingThemBack(unittest.TestCase):

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()

    def test_nothing_open_says_so(self):
        self.assertEqual(bugs.listing()["say"], "Nothing open.")

    def test_the_spoken_line_never_claims_the_screen(self):
        """It said "it is on the screen" whether or not the card landed,
        which is the same lie as reporting that a light moved."""
        for what in ("the wake word missed me twice",
                     "the music came out at twelve percent",
                     "the deck stopped rotating overnight"):
            bugs.report(what)
        say = bugs.listing()["say"]
        self.assertNotIn("screen", say.lower())
        self.assertIn("3 open", say)

    def test_open_is_the_default_and_fixed_drops_off_it(self):
        a = bugs.report("the first thing that broke today")
        bugs.report("the second unrelated failure")
        bugs.resolve(a["id"], fix="one line in server.py")
        ids = [b["id"] for b in bugs.listing()["bugs"]]
        self.assertNotIn(a["id"], ids)
        self.assertIn(a["id"], [b["id"] for b in
                                bugs.listing(status="all")["bugs"]])
        self.assertEqual(bugs.listing()["counts"]["fixed"], 1)

    def test_did_i_report_this_already(self):
        bugs.report("the music came out at twelve percent on the television")
        bugs.report("he hung up on me halfway through a sentence")
        hit = bugs.listing(query="music")
        self.assertEqual(len(hit["bugs"]), 1)
        self.assertIn("music", hit["bugs"][0]["what"])

    def test_the_fix_is_kept_because_it_is_the_half_worth_keeping(self):
        one = bugs.report("he read the whole page out loud again")
        bugs.resolve(one["id"], fix="style.no_plumbing was not in the brief")
        got = bugs.get(one["id"])
        self.assertEqual(got["bug"]["status"], "fixed")
        self.assertIn("style.no_plumbing", got["bug"]["fix"])
        self.assertIn("style.no_plumbing", got["screen"]["body"])

    def test_a_note_lands_on_a_bug_already_filed(self):
        one = bugs.report("the wake word missed me three times")
        bugs.note(one["id"], "happens with the TV on, not with it off")
        got = bugs.get(one["id"])
        self.assertIn("TV on", got["notes"][-1]["text"])
        self.assertIn("TV on", got["screen"]["body"])

    def test_a_bug_that_does_not_exist_is_said_plainly(self):
        out = bugs.get("b-9999")
        self.assertFalse(out["ok"])
        self.assertIn("b-9999", out["say"])

    def test_a_number_said_out_loud_finds_the_bug(self):
        one = bugs.report("he turned the wrong light on")
        self.assertEqual(bugs.get("1")["bug"]["id"], one["id"])

    def test_the_card_is_lines_not_a_paragraph(self):
        one = bugs.report("the deck stopped rotating overnight", area="screen",
                          severity="annoying")
        card = bugs.get(one["id"])["screen"]
        self.assertEqual(card["title"], f"Bug {one['id']}")
        self.assertIn("the deck stopped rotating overnight", card["body"])
        self.assertIn("annoying", card["body"])
        self.assertGreater(len(card["body"].splitlines()), 1)

    def test_the_records_blob_stays_out_of_a_list(self):
        """It is kilobytes of flight recorder and it is never wanted in a
        sentence or a card."""
        bugs.report("something small went wrong")
        row = bugs.listing()["bugs"][0]
        self.assertNotIn("records", row)
        self.assertNotIn("records", bugs.get(row["id"]))
        self.assertIn("records", bugs.get(row["id"], with_records=True))


class BothDoorsAndTheRoute(unittest.TestCase):

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()

    def test_the_tool_is_offered_and_survives_a_machine_with_no_tv(self):
        here = [f["name"] for g in live.tools_here()
                for f in g.get("function_declarations", [])]
        self.assertIn("log_bug", here)
        self.assertNotIn("log_bug", live.TV_ONLY)

    def test_both_live_classes_carry_it(self):
        for cls in (live.Tools, live.HTTPTools):
            self.assertTrue(hasattr(cls, "_log_bug"), cls.__name__)

    def test_reporting_does_not_need_the_rooms_server(self):
        """The commonest bug is the room's own server being wedged, and a
        report that needs that server is no report at all."""
        tools = live.Tools()
        with mock.patch.object(live.Tools, "_server_post",
                               side_effect=AssertionError("went to the server")):
            out = tools.run("log_bug", {"action": "report",
                                        "what": "he stopped answering entirely"})
        self.assertTrue(out["result"]["ok"], out)

    def test_the_route_is_there_for_both_verbs(self):
        import server
        self.assertIn("/bug", server.ROUTES["POST"])
        self.assertIn("/bugs", server.ROUTES["GET"])
        out = server.ROUTES["POST"]["/bug"]({}, {
            "action": "report", "what": "the panel would not close",
            "show": False})
        self.assertTrue(out["ok"])
        lst = server.ROUTES["GET"]["/bugs"]({"show": "0"}, {})
        self.assertEqual(len(lst["bugs"]), 1)
        self.assertNotIn("shown", lst)

    def test_the_screenshot_has_a_route_of_its_own(self):
        """Raw bytes cannot ride a JSON route, and a bug report Chris cannot
        look at is half a bug report."""
        src = (config.APP_DIR / "server.py").read_text()
        self.assertIn('"/bug/shot"', src)

    def test_the_mcp_door_carries_it_and_does_not_take_the_tv(self):
        src = (config.APP_DIR / "mcp_server.py").read_text()
        self.assertIn("def log_bug(", src)
        self.assertIn('"show": False', src)

    def test_an_unknown_action_names_the_real_ones(self):
        out = bugs.act({"action": "escalate"})
        self.assertFalse(out["ok"])
        self.assertIn("report", out["the_real_ones"])


if __name__ == "__main__":
    unittest.main()
