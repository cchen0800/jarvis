"""Every press of the remote is kept, with what the TV showed.

Chris asked on 2026-10-04 for a record of real use: what he pressed, what
the TV was showing, and which presses did nothing. homectl/activity.py
writes it and tools/activity_report.py reads it. These tests hold it to its
rules: it never keeps what was typed, it never breaks a press, it adds no
work to a TV, and its report finds the faults a person would name.
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import activity, tvos
from homectl import livingroom_gateway as gw
from tests.test_the_tv_os_remote import FakeHands
from tools import activity_report
import server

SECRET = "hunter2-swordfish"
HBO = {"connected": True, "app": "hbo", "title": "Dune | HBO Max",
       "url": "https://play.hbomax.com/video/watch/abc?session=" + SECRET}
HOME = {"connected": True, "app": None, "title": "Home", "url": None}
FILM = {"title": "Dune", "at": 600, "length": 9300, "paused": False, "fullscreen": True}


class Clock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


def recorder() -> tuple[activity.Recorder, Clock, Path]:
    path = Path(tempfile.mkdtemp()) / "activity.jsonl"
    clock = Clock()
    return activity.Recorder(path, clock), clock, path


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


class WhatAPressKeepsTests(unittest.TestCase):
    def test_a_press_is_one_row_with_the_screen_it_met(self) -> None:
        rec, clock, path = recorder()
        rec.saw("bedroom", status=HBO)
        clock.t += 3
        press = rec.press("bedroom", [{"type": "key", "key": "down"}], "wifi")
        clock.t += 0.04
        press.done({"ok": True, "message": "Sent"})
        row = rows(path)[-1]
        self.assertEqual((row["kind"], row["room"], row["via"], row["press"]),
                         ("press", "bedroom", "wifi", ["down"]))
        self.assertEqual((row["ok"], row["said"], row["ms"]), (True, "Sent", 40))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(row["screen"]["app"], "hbo")
        self.assertEqual(row["screen"]["title"], "Dune | HBO Max")
        self.assertEqual(row["screen"]["age"], 3.0)

    def test_what_was_typed_never_reaches_the_file(self) -> None:
        rec, _clock, path = recorder()
        rec.saw("bedroom", status=HBO)
        for action in ({"type": "text", "text": SECRET},
                       {"type": "launch", "service": "youtube", "query": SECRET},
                       {"type": "open", "url": "https://example.com/" + SECRET},
                       {"type": "key", "key": SECRET},
                       {"type": SECRET}):
            rec.press("bedroom", [action], "web").done({"ok": True, "message": "Typed"})
        self.assertEqual(len(rows(path)), 6)
        self.assertNotIn(SECRET, path.read_text())
        self.assertEqual([r["press"] for r in rows(path)[1:]],
                         [["text"], ["launch:youtube+search"], ["open"], ["other"], ["other"]])

    def test_an_address_keeps_only_the_page(self) -> None:
        self.assertEqual(activity.clean_url("https://www.youtube.com/watch?v=abc&pp=track#t=4"),
                         "https://www.youtube.com/watch?v=abc")
        self.assertEqual(activity.clean_url("https://me:pw@accounts.google.com/o/oauth2?code=" + SECRET),
                         "https://accounts.google.com/o/oauth2")
        for inside in ("http://192.168.1.20:18140/tv", "http://localhost:18130/", "file:///etc/passwd", ""):
            self.assertIsNone(activity.clean_url(inside), inside)

    def test_the_islands_stick_and_drag_are_not_presses(self) -> None:
        # They come about every 55 ms while a thumb is down, like the pointer.
        stick = {"type": "island", "steer": {"x": 0.4, "y": -0.2}}
        drag = {"type": "island", "look": {"turn": 12.0, "tilt": 3.0, "zoom": 1.0, "drag": True}}
        self.assertEqual(activity.press_names([stick, drag, stick]), [])
        for press in ({"type": "island", "press": True}, {"type": "island", "fly": "pier"},
                      {"type": "island", "let_go": True}, {"type": "island", "look": {"zoom": 1}}):
            self.assertEqual(activity.press_names([press]), ["island"], press)

    def test_the_words_searched_never_reach_the_file(self) -> None:
        # Until 2026-10-21 twelve of these pages kept the words in the
        # address, and the title ("words - YouTube") kept them again.
        words = "my private words"
        searchable = [a for a in tvos.APPS if a.get("search")]
        self.assertGreaterEqual(len(searchable), 15)
        for app in searchable:
            url = tvos.search_url(app, words)
            with self.subTest(app.get("id")):
                kept = activity.clean_url(url) or ""
                for w in ("private", "my+private", "my%20private"):
                    self.assertNotIn(w, kept)
                screen = activity.screen_of({"connected": True, "app": app.get("id"),
                                             "title": f"{words} - {app.get('name')}", "url": url})
                self.assertNotIn("private", json.dumps(screen))
        # A video's own page is still named.
        self.assertEqual(activity.screen_of({"connected": True, "app": "youtube", "title": "Dune trailer",
                                             "url": "https://www.youtube.com/watch?v=abc"})["title"], "Dune trailer")

    def test_the_pointer_and_the_phones_own_looks_are_not_presses(self) -> None:
        rec, _clock, path = recorder()
        rec.saw("bedroom", status=HBO)
        rec.press("bedroom", [{"type": "move", "dx": 4, "dy": 1}], "wifi").done({"ok": True})
        rec.press("bedroom", [{"type": "scroll", "dx": 0, "dy": 90}], "wifi").done({"ok": True})
        rec.press("bedroom", [{"type": "media", "verb": "status"}], "web").done({"ok": True, "media": None})
        self.assertEqual([r["kind"] for r in rows(path)], ["screen"])
        # The pause the Mini sends when a TV goes off has a name of its own.
        self.assertEqual(activity.press_names([{"type": "media", "verb": "pause"}]), ["media:pause"])

    def test_a_fault_in_the_record_never_reaches_the_press(self) -> None:
        rec, _clock, _path = recorder()
        rec.path = Path("/dev/null/nowhere/activity.jsonl")       # cannot be written

        def broken() -> dict:
            raise RuntimeError("the stage is gone")
        rec.look("bedroom", broken)
        press = rec.press("bedroom", [{"type": "home"}], "web")
        press.done({"ok": True, "message": "Home"})
        press.done("not an answer")
        rec.saw("bedroom", status="not a status", media="not a video")


class WhatTheScreenKeepsTests(unittest.TestCase):
    def test_a_change_is_a_row_and_the_same_screen_is_not(self) -> None:
        rec, clock, path = recorder()
        rec.saw("bedroom", status=HBO)
        for _ in range(5):
            clock.t += 5
            rec.saw("bedroom", status=HBO)
        clock.t += 5
        rec.saw("bedroom", status=HOME)
        got = rows(path)
        self.assertEqual([r["changed"] for r in got], [["first"], ["app", "title", "url"]])
        self.assertEqual(got[1]["screen"]["title"], "Home")

    def test_a_press_gets_one_look_after_it_changed_or_not(self) -> None:
        rec, clock, path = recorder()
        rec.saw("bedroom", status=HBO)
        for _ in range(3):                      # three quick presses: one burst
            clock.t += 0.3
            rec.press("bedroom", [{"type": "key", "key": "enter"}], "wifi").done({"ok": True})
        clock.t += 0.5
        rec.saw("bedroom", status=HBO)          # too soon to say anything
        self.assertEqual([r["kind"] for r in rows(path)], ["screen", "press", "press", "press"])
        clock.t += activity.SETTLE_S
        rec.saw("bedroom", status=HBO)
        clock.t += 5
        rec.saw("bedroom", status=HBO)
        looks = [r for r in rows(path) if r["kind"] == "screen"]
        self.assertEqual([r["changed"] for r in looks], [["first"], []])

    def test_the_video_is_kept_when_it_changes_not_while_it_plays(self) -> None:
        rec, clock, path = recorder()
        rec.saw("living", status=HBO)
        rec.saw("living", media=FILM)                               # the video appears
        for n in range(1, 6):                                       # 20 s of plain playing
            clock.t += 4
            rec.saw("living", media=dict(FILM, at=600 + 4 * n))
        clock.t += 4
        rec.saw("living", media=dict(FILM, at=624, paused=True))    # paused
        clock.t += 4
        rec.saw("living", media=dict(FILM, at=4000, paused=True))   # jumped
        self.assertEqual([r["changed"] for r in rows(path)],
                         [["first"], ["video"], ["paused"], ["jumped"]])
        self.assertEqual(rows(path)[-1]["screen"]["video"]["at"], 4000)

    def test_a_press_keeps_the_tvs_own_read_of_the_video(self) -> None:
        rec, clock, path = recorder()
        rec.saw("bedroom", status=HBO, media=FILM)
        clock.t += 2
        rec.press("bedroom", [{"type": "media", "verb": "toggle"}], "web").done(
            {"ok": True, "message": "Paused at 10:02 of 2:35:00", "media": dict(FILM, at=602, paused=True)})
        got = rows(path)
        self.assertEqual([r["kind"] for r in got], ["screen", "press"])     # no second row for the pause
        self.assertFalse(got[1]["screen"]["video"]["paused"])
        self.assertTrue(got[1]["video"]["paused"])

    def test_a_new_page_forgets_the_old_pages_video(self) -> None:
        rec, _clock, path = recorder()
        rec.saw("bedroom", status=HBO, media=FILM)
        rec.saw("bedroom", status=HOME)
        self.assertNotIn("video", rows(path)[-1]["screen"])


class TheSlowClockTests(unittest.TestCase):
    """The bedroom is looked at every few seconds, and once after a press."""

    def until(self, test, seconds: float = 3.0):
        deadline = time.time() + seconds
        while time.time() < deadline:
            got = test()
            if got:
                return got
            time.sleep(0.01)
        self.fail("the slow clock never wrote the row")

    def test_it_sees_a_change_nobody_pressed_and_looks_after_a_press(self) -> None:
        path = Path(tempfile.mkdtemp()) / "activity.jsonl"
        rec = activity.Recorder(path)
        showing = {"now": HBO}
        looks = []

        def look() -> dict:
            looks.append(time.time())
            return showing["now"]
        rec.look("bedroom", look)
        stop = threading.Event()
        with patch.object(activity, "SETTLE_S", 0.15):
            thread = threading.Thread(target=rec.watch, args=("bedroom",),
                                      kwargs={"every": 0.03, "stop": stop}, daemon=True)
            thread.start()
            try:
                self.until(lambda: rows(path))
                showing["now"] = HOME                       # the app closes by itself
                self.until(lambda: [r for r in rows(path) if r.get("changed") == ["app", "title", "url"]])
                rec.press("bedroom", [{"type": "key", "key": "enter"}], "wifi").done({"ok": True})
                look_after = self.until(lambda: [r for r in rows(path) if r.get("changed") == []])[0]
            finally:
                stop.set()
                rec._wake.set()
                thread.join(2)
        self.assertFalse(thread.is_alive())
        pressed = next(r for r in rows(path) if r["kind"] == "press")
        self.assertGreaterEqual(look_after["t"], pressed["t"] + 0.15)
        self.assertEqual(sum(1 for r in rows(path) if r.get("changed") == []), 1)

    def test_a_look_that_throws_does_not_stop_the_clock(self) -> None:
        rec = activity.Recorder(Path(tempfile.mkdtemp()) / "activity.jsonl")
        calls = []

        def look() -> dict:
            calls.append(1)
            raise RuntimeError("the stage is gone")
        rec.look("bedroom", look)
        stop = threading.Event()
        thread = threading.Thread(target=rec.watch, args=("bedroom",),
                                  kwargs={"every": 0.02, "stop": stop}, daemon=True)
        thread.start()
        self.until(lambda: len(calls) >= 3)
        stop.set()
        rec._wake.set()
        thread.join(2)
        self.assertFalse(thread.is_alive())


class TheBedroomRemoteTests(unittest.TestCase):
    def remote(self, fake: FakeHands) -> tuple[tvos.Remote, Path]:
        rec, _clock, path = recorder()
        r = tvos.Remote(fake.hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"), activity=rec)
        rec.look("bedroom", r.status)
        return r, path

    def test_a_press_reads_the_bedroom_fresh(self) -> None:
        r, path = self.remote(FakeHands())
        r.run_all([{"type": "home"}], via="wifi")
        got = rows(path)
        # The app closing is a row of its own, with its reason (2026-10-25).
        self.assertEqual([x["kind"] for x in got], ["screen", "closed", "press"])
        self.assertEqual((got[1]["why"], got[1]["app"], got[1]["room"]), ("remote", "hulu", "bedroom"))
        self.assertEqual((got[2]["press"], got[2]["via"], got[2]["said"]), (["home"], "wifi", "Home"))
        self.assertEqual(got[2]["screen"]["app"], "hulu")
        self.assertEqual(got[2]["screen"]["age"], 0.0)

    def test_a_press_that_throws_is_kept_as_refused(self) -> None:
        fake = FakeHands()
        r, path = self.remote(fake)
        with patch.object(r, "run", side_effect=RuntimeError("the stage is gone")):
            with self.assertRaises(RuntimeError):
                r.run_all([{"type": "home"}])
        self.assertEqual((rows(path)[-1]["ok"], rows(path)[-1]["said"]), (False, "the stage is gone"))

    def test_the_sleep_timer_is_a_row_of_its_own(self) -> None:
        r, path = self.remote(FakeHands())
        r.hands.tv_power = lambda on: {"ok": True}
        r._sleep_now()
        self.assertEqual((rows(path)[-1]["press"], rows(path)[-1]["via"]), (["sleep_timer"], "timer"))

    def test_a_remote_with_no_record_works_as_before(self) -> None:
        r = tvos.Remote(FakeHands().hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
        self.assertEqual(r.run_all([{"type": "home"}])["message"], "Home")


class TheLivingRoomTests(unittest.TestCase):
    """Its presses pass through the Mini on their way to the P3."""

    def setUp(self) -> None:
        self.rec, self.clock, self.path = recorder()
        self.asked: list = []
        test = self

        class Gate:
            answer = (200, b'{"ok":true,"message":"Opened YouTube"}', "application/json", None)

            def request(self, path, method, body=None):
                test.asked.append((path, method))
                return self.answer
        self.gate = Gate()
        self.patches = [patch.object(server, "_ACTIVITY", self.rec),
                        patch.object(gw.Gateway, "from_file", staticmethod(lambda: self.gate))]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(self.patches)])

    def test_a_press_over_the_wifi_line_is_kept(self) -> None:
        code, out = server._rtc_run("living", [{"type": "launch", "service": "youtube", "query": SECRET}])
        self.assertEqual((code, out["message"]), (200, "Opened YouTube"))
        row = rows(self.path)[-1]
        self.assertEqual((row["room"], row["via"], row["press"], row["said"]),
                         ("living", "wifi", ["launch:youtube+search"], "Opened YouTube"))
        self.assertIsNone(row["screen"])                # nobody had looked at this TV yet
        self.assertNotIn(SECRET, self.path.read_text())

    def test_a_p3_that_is_off_reads_as_refused(self) -> None:
        self.gate.answer = (503, b'{"error":"Living-room P3 is offline."}', "application/json", None)
        server._rtc_run("living", [{"type": "home"}])
        self.assertEqual((rows(self.path)[-1]["ok"], rows(self.path)[-1]["said"]),
                         (False, "Living-room P3 is offline."))

    def test_the_phones_status_read_is_the_look_at_the_tv(self) -> None:
        seen = server._living_watch("/api/status", None)
        seen(200, json.dumps(dict(HBO, room="Living room")).encode())
        seen = server._living_watch("/api/actions", json.dumps({"actions": [{"type": "home"}]}).encode())
        seen(200, b'{"ok":true,"message":"Home"}')
        got = rows(self.path)
        self.assertEqual([r["kind"] for r in got], ["screen", "press"])
        self.assertEqual(got[1]["screen"]["app"], "hbo")
        self.assertNotIn(SECRET, self.path.read_text())

    def test_words_typed_to_the_living_room_stay_out(self) -> None:
        server._living_watch("/api/command", json.dumps({"text": SECRET}).encode())(200, b'{"ok":true}')
        self.assertEqual(rows(self.path)[-1]["press"], ["words"])
        self.assertNotIn(SECRET, self.path.read_text())

    def test_the_tvs_own_power_key_is_kept(self) -> None:
        answers = {"off": {"ok": True, "tv": "off"}, "status": {"ok": True, "tv": "on"},
                   "input": {"ok": False, "error": "The TV has no input called that."}}
        with patch.object(server, "_living_tv_action", lambda b, on_end=None: answers[b["action"]]):
            server._living_tv_press({"action": "off"})
            server._living_tv_press({"action": "status"})          # a look, not a press
            server._living_tv_press({"action": "input", "value": SECRET})
        got = rows(self.path)
        self.assertEqual([(r["press"], r["ok"]) for r in got], [(["tv:off"], True), (["tv:input"], False)])
        self.assertNotIn(SECRET, self.path.read_text())

    def test_other_requests_are_not_kept(self) -> None:
        self.assertIsNone(server._living_watch("/api/lights/set", b'{"name":"lamp"}'))
        self.assertIsNone(server._living_watch("/api/shot", None))


# ------------------------------------------------------------- the report

def screen(t: float, status: dict, changed: list, room: str = "bedroom", media=..., **more) -> dict:
    s = dict(activity.screen_of(status), age=0.0)
    if media is not ...:
        s.update(video=activity.video_of(media), video_age=0.0)
    return {"t": t, "kind": "screen", "room": room, "screen": s, "changed": changed, **more}


def press(t: float, name: str, status: dict, room: str = "bedroom", ok: bool = True,
          said: str = "Sent", ms: int = 40, media=..., video=...) -> dict:
    s = dict(activity.screen_of(status), age=0.0)
    if media is not ...:
        s.update(video=activity.video_of(media), video_age=1.0)
    row = {"t": t, "kind": "press", "room": room, "via": "wifi", "press": [name],
           "ok": ok, "said": said, "ms": ms, "screen": s}
    if video is not ...:
        row["video"] = activity.video_of(video)
    return row


def kinds(found: list[dict]) -> list[str]:
    return [f["kind"] for f in found]


class TheReportFindsTheFaultsTests(unittest.TestCase):
    def test_a_quiet_evening_has_none(self) -> None:
        log = [screen(0, HOME, ["first"]),
               press(10, "launch:hbo", HOME, said="Opened HBO Max"), screen(12, HBO, ["app", "title", "url"]),
               press(20, "down", HBO), press(20.4, "down", HBO), press(20.8, "down", HBO), press(21.2, "down", HBO),
               screen(23, HBO, []),
               press(30, "enter", HBO), screen(32, dict(HBO, title="Dune: Part Two | HBO Max"), ["title"]),
               press(40, "home", HBO, said="Home"), screen(42, HOME, ["app", "title", "url"])]
        self.assertEqual(activity.problems(log), [])

    def test_the_tv_said_no(self) -> None:
        found = activity.problems([press(10, "enter", HBO, ok=False, said="The screen did not answer within 6s")])
        self.assertEqual(kinds(found), ["refused"])
        self.assertIn("The screen did not answer within 6s", found[0]["what"])

    def test_home_pressed_and_the_app_stayed(self) -> None:
        found = activity.problems([press(10, "home", HBO, said="Home"), screen(12, HBO, [])])
        self.assertEqual(kinds(found), ["nothing"])
        self.assertEqual(found[0]["what"], "Home pressed. HBO Max stayed open.")

    def test_an_app_that_did_not_open(self) -> None:
        found = activity.problems([press(10, "launch:netflix", HOME, said="Opened Netflix"), screen(12, HOME, [])])
        self.assertEqual(found[0]["what"], "Netflix did not open. The TV showed Home.")

    def test_two_apps_on_one_site_are_not_a_fault(self) -> None:
        youtube = {"connected": True, "app": "youtube", "title": "YouTube TV",
                   "url": "https://tv.youtube.com/"}
        log = [press(10, "launch:youtubetv", HOME, said="Opened YouTube TV"), screen(12, youtube, ["app"])]
        self.assertEqual(activity.problems(log), [])

    def test_a_press_is_not_judged_on_a_look_that_came_too_soon(self) -> None:
        self.assertEqual(activity.problems([press(10, "home", HBO), screen(10.5, HBO, [])]), [])

    def test_a_button_with_nothing_to_work_on(self) -> None:
        found = activity.problems([press(10, "fullscreen", HBO, said="No video on this page")])
        self.assertEqual(kinds(found), ["nothing"])

    def test_play_pause_that_changed_nothing(self) -> None:
        found = activity.problems([press(10, "media:toggle", HBO, media=FILM, video=FILM)])
        self.assertEqual(found[0]["what"], "Play/pause pressed. The video stayed playing.")
        fine = activity.problems([press(10, "media:toggle", HBO, media=FILM, video=dict(FILM, paused=True))])
        self.assertEqual(fine, [])

    def test_one_button_again_and_again_on_a_page_that_stayed(self) -> None:
        log = [press(10 + n, "enter", HBO) for n in range(4)] + [screen(15, HBO, [])]
        found = activity.problems(log)
        self.assertEqual(kinds(found), ["mashed"])
        self.assertEqual(found[0]["what"],
                         'OK pressed 4 times in 3 s on HBO Max "Dune | HBO Max". The page stayed the same.')

    def test_a_button_pressed_again_that_worked_is_fine(self) -> None:
        moved = dict(HBO, url="https://play.hbomax.com/show/next")
        log = [press(10 + n, "enter", HBO) for n in range(4)] + [screen(15, moved, ["url"])]
        self.assertEqual(activity.problems(log), [])
        arrows = [press(10 + n, "down", HBO) for n in range(9)] + [screen(21, HBO, [])]
        self.assertEqual(activity.problems(arrows), [])

    def test_a_slow_press(self) -> None:
        found = activity.problems([press(10, "enter", HBO, ms=2300)])
        self.assertEqual((kinds(found), found[0]["what"]), (["slow"], "OK took 2.3 s on the Mini."))

    def test_an_app_that_closed_by_itself(self) -> None:
        log = [screen(0, HBO, ["first"]), press(10, "enter", HBO), screen(12, HBO, []),
               screen(4000, HOME, ["app", "title", "url"])]
        found = activity.problems(log)
        self.assertEqual(kinds(found), ["alone"])
        self.assertEqual(found[0]["what"], "HBO Max closed with no press from the remote. The TV then showed Home.")

    def test_an_app_he_closed_is_not_by_itself(self) -> None:
        for name in ("home", "sleep_timer", "launch:netflix"):
            after = activity.screen_of(HOME if name != "launch:netflix" else
                                       {"connected": True, "app": "netflix", "title": "Netflix"})
            log = [screen(0, HBO, ["first"]), press(100, name, HBO, said="Home"),
                   {"t": 102, "kind": "screen", "room": "bedroom", "screen": after, "changed": ["app"]}]
            self.assertEqual(activity.problems(log), [], name)

    def test_the_two_rooms_are_judged_apart(self) -> None:
        log = [press(10, "home", HBO, room="living", said="Home"),
               screen(12, HOME, ["app"], room="living"),
               screen(12.5, HBO, [], room="bedroom")]
        self.assertEqual(activity.problems(log), [])

    def test_the_report_leads_with_the_problems(self) -> None:
        log = [screen(0, HOME, ["first"]), press(10, "home", HBO, said="Home"), screen(12, HBO, []),
               press(20, "down", HBO), {"t": 5, "kind": "start"}]
        lines, faults = activity_report.report(sorted(log, key=lambda r: r["t"]), now=60.0, span=3600.0)
        text = "\n".join(lines)
        self.assertEqual(faults, 1)
        self.assertIn("2 presses (Bedroom 2)", text)
        self.assertIn("Problems (1)", text)
        self.assertIn("Home pressed. HBO Max stayed open.", text)
        self.assertLess(text.index("Problems"), text.index("Most pressed"))
        self.assertIn("home 1 · down 1", text)

    def test_an_empty_log_says_so(self) -> None:
        lines, faults = activity_report.report([], now=60.0, span=3600.0)
        self.assertEqual(faults, 0)
        self.assertIn("No rows", "\n".join(lines))

    def test_the_timeline_reads_in_plain_words(self) -> None:
        log = [screen(0, HBO, ["first"], media=FILM), press(10, "home", HBO, said="Home"),
               screen(12, HOME, ["app", "title", "url"])]
        text = "\n".join(activity_report.timeline(log, day=False))
        self.assertIn('HBO Max "Dune | HBO Max", playing at 10:00 of 2:35:00  (start)', text)
        self.assertIn("press   home (wifi, 40 ms)  Home", text)
        self.assertIn("screen  Home  (app, title, url)", text)

    def test_a_broken_line_in_the_file_is_skipped(self) -> None:
        path = Path(tempfile.mkdtemp()) / "activity.jsonl"
        path.write_text('{"t": 5, "kind": "start"}\nnot json\n{"t": 1, "kind": "start"}\n[1]\n')
        self.assertEqual([r["t"] for r in activity.read(path)], [1, 5])
        self.assertEqual([r["t"] for r in activity.read(path, since=3)], [5])


if __name__ == "__main__":
    unittest.main()
