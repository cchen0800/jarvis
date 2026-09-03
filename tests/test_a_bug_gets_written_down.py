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
        # ...and it names the real reason. It used to say "the database would
        # not open" for every failure in the insert path, which sent me
        # hunting a SQLite problem that was a NameError.
        self.assertIn("locked", out["say"])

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


class TheRollingTape(unittest.TestCase):
    """Chris, 2026-09-02: "rolling buffer, so the audio before I complain is
    there too."

    A recorder that starts when he asks records the silence after the
    failure. So the tape runs, and everything older than the window is
    thrown away: at any moment there are the last two minutes of the bedroom
    and nothing else.
    """

    def setUp(self):
        from homectl import tape
        self.tape = tape
        self.keep = (tape.SEGMENT_S, tape.KEEP_S, tape.FLUSH_S)
        tape.SEGMENT_S, tape.KEEP_S, tape.FLUSH_S = 1.0, 4.0, 0.0
        self._wipe()

    def tearDown(self):
        self.tape.SEGMENT_S, self.tape.KEEP_S, self.tape.FLUSH_S = self.keep
        self._wipe()
        _clean()

    def _wipe(self):
        import shutil
        with self.tape._LOCK:
            if self.tape._file is not None:
                self.tape._close(time.time())
            self.tape._pending, self.tape._pending_n = [], 0
            self.tape._flushed_at = 0.0
            self.tape._broken = ""
        shutil.rmtree(self.tape.DIR, ignore_errors=True)

    def _feed(self, seconds: float, level: int = 8000, start: int = 0) -> int:
        import numpy as np
        rate, chunk = self.tape.RATE, 1280
        n = int(seconds * rate / chunk)
        for i in range(n):
            ph = np.arange((start + i) * chunk, (start + i + 1) * chunk) / rate
            self._last = (np.sin(2 * 3.14159 * 220 * ph) * level).astype(np.int16)
            self.tape.feed(self._last)
        return start + n

    def _clip(self, **kw):
        from pathlib import Path
        dest = Path(str(self.tape.DIR)) / "test-clip.wav"
        return dest, self.tape.clip(dest, **kw)

    def test_the_tape_throws_away_everything_past_the_window(self):
        """Two minutes of room and nothing else. It is not an archive."""
        self._feed(8.0)
        st = self.tape.status()
        self.assertLessEqual(st["seconds"],
                             self.tape.KEEP_S + self.tape.SEGMENT_S)
        self.assertGreater(st["segments"], 1)

    def test_the_cap_is_counted_in_samples_not_wall_clock(self):
        """A stalled microphone catches up in a burst: eight seconds of audio
        arrived inside one wall-clock second, and a tape measured by the
        clock then holds far more of the room than it is allowed to."""
        self._feed(8.0)                       # as fast as the loop can go
        held = sum(s["samples"] for s in self.tape._segments())
        self.assertLessEqual(held / self.tape.RATE,
                             self.tape.KEEP_S + self.tape.SEGMENT_S)

    def test_two_segments_in_one_millisecond_do_not_eat_each_other(self):
        """The segment name carries the millisecond it started, and two can
        open inside the same one when a stalled microphone catches up in a
        burst: `open("wb")` then TRUNCATES the earlier segment. Silent loss
        of the audio this module exists to keep. It showed up as a tape
        holding under two seconds of a six-second room, one run in four."""
        at = time.time()
        first, stamp_one = self.tape._free_seg_path(at)
        first.parent.mkdir(parents=True, exist_ok=True)
        first.write_bytes(b"\x01\x02" * 8000)
        second, stamp_two = self.tape._free_seg_path(at)
        self.assertNotEqual(first, second)
        self.assertGreater(stamp_two, stamp_one)
        second.write_bytes(b"\x03\x04" * 8000)
        self.assertEqual(len(first.read_bytes()), 16000)
        self.assertEqual(len(self.tape._segments()), 2)

    def test_the_tape_is_spliced_in_the_order_it_was_recorded(self):
        """Sorted by the stamp, not the string. A clip spliced out of order
        is a bug report that makes the room sound insane."""
        segs = []
        for at in (time.time() - 5, time.time() - 30, time.time() - 12):
            path, _ = self.tape._free_seg_path(at)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x00" * 320)
            segs.append(path)
        stamps = [s["at"] for s in self.tape._segments()]
        self.assertEqual(stamps, sorted(stamps))

    def test_the_clip_is_the_END_of_the_tape(self):
        """It mapped a timestamp onto a segment through the sample rate and
        cut the wrong seconds the moment the two disagreed: asked for the
        last three seconds of an eight-second tape it returned the first
        eighty milliseconds. Hearing the wrong half minute is worse than
        hearing nothing."""
        import numpy as np
        import wave
        i = self._feed(2.0, level=4000)
        for _ in range(6):                    # a loud marker, last
            self.tape.feed((np.ones(1280) * 30000).astype(np.int16))
        dest, out = self._clip(before_s=3.0)
        self.assertTrue(out["ok"], out)
        with wave.open(str(dest)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        self.assertGreater(int(np.abs(pcm[-2000:]).max()), 25000)
        self.assertLess(int(np.abs(pcm[:2000]).max()), 25000)

    def test_a_clip_is_as_long_as_it_was_asked_for(self):
        self._feed(6.0)
        _, out = self._clip(before_s=3.0)
        self.assertAlmostEqual(out["seconds"], 3.0, delta=0.2)
        self.assertNotIn("short_by_s", out)

    def test_a_short_tape_says_how_short_instead_of_pretending(self):
        self._feed(1.0)
        _, out = self._clip(before_s=60.0)
        self.assertTrue(out["ok"])
        self.assertIn("short_by_s", out)
        self.assertIn("only held", out["why"])

    def test_a_silent_microphone_is_named_as_the_answer(self):
        """A mic can report healthy and send pure zeros, and it looks exactly
        like a quiet room everywhere else in the system."""
        import numpy as np
        for _ in range(40):
            self.tape.feed(np.zeros(1280, dtype=np.int16))
        _, out = self._clip(before_s=2.0)
        self.assertTrue(out["ok"])
        self.assertTrue(out["silent"])
        self.assertIn("dead input", out["why"])

    def test_a_tape_that_stopped_before_he_complained_says_so(self):
        self._feed(3.0)
        _, out = self._clip(at=time.time() + 40, before_s=2.0)
        self.assertTrue(out["stale"])
        self.assertIn("already stopped delivering", out["why"])

    def test_an_empty_tape_says_where_the_microphone_is(self):
        _, out = self._clip()
        self.assertFalse(out["ok"])
        self.assertIn("nothing is listening", out["why"])

    def test_the_switch_stops_the_writing_entirely(self):
        from homectl import settings
        try:
            settings.update({"room_audio": False})
            self.assertFalse(self.tape.on())
            self._feed(2.0)
            self.assertEqual(self.tape._segments(), [])
            self.assertIn("off in settings", self.tape.clip(
                self.tape.DIR / "x.wav")["why"])
        finally:
            settings.update({"room_audio": True})

    def test_it_never_raises_into_the_audio_loop(self):
        """It runs in the callback beside the wake model and the speaker. A
        bug report is worth less than hearing him, so a broken tape turns
        itself off instead of taking the ears down."""
        with mock.patch.object(self.tape, "_flush",
                               side_effect=OSError("disk full")):
            try:
                self._feed(2.0)
            except Exception as e:
                self.fail(f"the tape raised into the ears: {e}")
        self.assertTrue(self.tape._broken)
        self.assertFalse(self.tape.on())
        self.assertIn("disk full", self.tape.status()["why"])

    def test_the_ears_tap_it_below_the_standby_check(self):
        """The switch that turns Jarvis off has to stop the recording too,
        and there is exactly one funnel every chunk passes through."""
        src = (config.APP_DIR / "ears.py").read_text()
        self.assertIn("tape.feed(chunk)", src)
        body = src[src.index("async def on_chunk"):]
        self.assertLess(body.index("standby.is_off()"),
                        body.index("tape.feed(chunk)"))
        self.assertEqual(src.count("tape.feed("), 1)

    def test_the_audio_does_not_leave_the_machine(self):
        """This is the room's audio: gitignored, machine-local, and never in
        the folder Syncthing carries."""
        self.assertIn("var", str(self.tape.DIR))
        self.assertNotIn("context", str(self.tape.DIR))
        ignored = (config.APP_DIR / ".gitignore").read_text()
        self.assertIn("var/", ignored)


class TheBugKeepsTheAudio(unittest.TestCase):
    """The clip cut when the bug is filed is the only copy that outlives the
    two-minute window."""

    def setUp(self):
        _clean()
        _no_shot()

    def tearDown(self):
        _clean()

    def test_the_report_carries_the_room_from_before_he_complained(self):
        _shot()
        with mock.patch.object(bugs, "_audio", return_value={
                "ok": True, "path": "room.wav", "seconds": 44.8,
                "peak": 0.31, "bytes": 1433600, "asked_for_s": 45.0,
                "ends_s_before": 0.1}):
            out = bugs.report("you did not hear me that time")
        self.assertTrue(out["audio"]["ok"])
        self.assertIn("44 seconds of room before you said it", out["say"])
        got = bugs.get(out["id"])
        self.assertTrue(got["bug"]["has_audio"])
        self.assertEqual(got["bug"]["audio_s"], 44.8)
        self.assertTrue(got["bug"]["audio_path"].endswith("room.wav"))
        self.assertIn("44s of room audio", got["screen"]["body"])

    def test_a_silent_room_becomes_the_answer_not_a_caveat(self):
        """"He didn't hear me" is solved the moment the clip is silence: it
        is the input, and no amount of reading the transcript says that."""
        with mock.patch.object(bugs, "_audio", return_value={
                "ok": True, "path": "room.wav", "seconds": 45.0, "peak": 0.0,
                "silent": True, "why": "a dead input, not a quiet room"}):
            out = bugs.report("he did not hear me at all")
        self.assertTrue(out["silent_room"])
        self.assertIn("sent silence", out["say"])
        self.assertIn("it is the input, not you", out["say"])
        got = bugs.get(out["id"])
        self.assertTrue(got["bug"]["silent_room"])
        self.assertIn("microphone sent silence", got["screen"]["body"])

    def test_a_missing_screenshot_does_not_hide_the_audio_he_does_have(self):
        """It said "No screenshot" and stopped, dropping the one piece of
        evidence that had actually landed."""
        _no_shot()
        with mock.patch.object(bugs, "_audio", return_value={
                "ok": True, "path": "room.wav", "seconds": 44.0, "peak": 0.3}):
            out = bugs.report("the wake word missed me twice in a row")
        self.assertIn("No screenshot", out["say"])
        self.assertIn("44 seconds of room audio", out["say"])

    def test_no_tape_does_not_cost_the_report(self):
        with mock.patch.object(bugs, "_audio", return_value={
                "ok": False, "why": "the tape is empty"}):
            out = bugs.report("the panel would not close")
        self.assertTrue(out["ok"])
        self.assertFalse(bugs.get(out["id"])["bug"]["has_audio"])
        self.assertIn("Logged as", out["say"])

    def test_a_tape_that_explodes_does_not_cost_the_report(self):
        with mock.patch.object(bugs, "_audio",
                               side_effect=RuntimeError("wave blew up")):
            try:
                out = bugs.report("everything went wrong at once")
            except Exception as e:
                self.fail(f"the audio slot lost the report: {e}")
        self.assertTrue(out["ok"])

    def test_the_clip_has_a_route_of_its_own(self):
        src = (config.APP_DIR / "server.py").read_text()
        self.assertIn('"/bug/audio"', src)
        self.assertIn("audio/wav", src)

    def test_a_column_added_later_is_alter_ed_in(self):
        """CREATE TABLE IF NOT EXISTS is silent about a table that already
        exists with fewer columns, so an older database would take every
        insert and drop the audio fields on the floor."""
        old = bugs.SCHEMA.replace("    audio        TEXT,\n", "") \
                         .replace("    audio_s      REAL,\n", "") \
                         .replace("    audio_peak   REAL,\n", "")
        self.assertNotIn("audio", old)
        with mock.patch.object(bugs, "SCHEMA", old):
            bugs.report("filed by a jarvis that had never heard of audio")
        with mock.patch.object(bugs, "_audio", return_value={
                "ok": True, "path": "room.wav", "seconds": 12.0, "peak": 0.2}):
            out = bugs.report("filed by this one, which has")
        self.assertEqual(bugs.get(out["id"])["bug"]["audio_s"], 12.0)
