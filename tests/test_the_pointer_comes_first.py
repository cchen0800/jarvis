"""A video app opens on the pointer, and the playback buttons show only
while a video plays (Chris, 2026-10-02).

Before, both TVs called any video in the page "playing". YouTube's home page
keeps a hidden preview player and Netflix's home plays a trailer, so the
phone showed Pause over a menu.

The rule is in tvos/media.js, which runs inside the TV's page, so Python
cannot run it. tools/remote_rpa.mjs runs it in a real browser on test pages,
and its phone part taps through the remote. The first test here runs the
browser part when this machine has Node, ffmpeg and Playwright. The others
hold each piece in place by name.

The bedroom has one more step that the robot does not pass through: the TV's
answer crosses server.py, which keeps only the fields it knows. It did not
know the video's, so "no video on this page" never reached the phone, and
the bedroom showed the playback buttons over every menu with no title and no
Next, Skip or Captions (Chris, the same night: "playback is very buggy").
TheBedroomHearsThePage holds that step.

The pad's Full screen button is here too. It stretched the app's frame in
the bedroom (which already covered the TV) and sent F11 to Chrome in the
living room (which took the whole window out of full screen). Only the Video
face's button reached the video, so full screen worked "sometimes". Both now
do the video's own full screen."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import stage, tvos

ROOT = Path(__file__).resolve().parent.parent
MEDIA = (ROOT / "tvos" / "media.js").read_text()
BRIDGE = (ROOT / "tvos" / "bridge.js").read_text()
PAGE = (ROOT / "web" / "remote.js").read_text()
LIVING = (ROOT / "livingroom" / "browser.mjs").read_text()


class TheTvTellsAMenuFromAVideo(unittest.TestCase):
    def test_in_a_real_browser(self) -> None:
        if not shutil.which("node"):
            self.skipTest("no Node on this machine")
        run = subprocess.run(["node", "tools/remote_rpa.mjs", "--only", "tv"], cwd=ROOT,
                             capture_output=True, text=True, timeout=240)
        if run.returncode == 2:
            self.skipTest(run.stderr.strip() or "the robot cannot run here")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("every check passed", run.stdout)

    def test_youtube_and_netflix_say_it_in_the_address(self) -> None:
        # Any page but their player is a menu, whatever plays on it.
        self.assertIn(r"var PLAYER = {youtube: /^\/(watch|shorts\/|live\/|embed\/)/, netflix: /^\/watch\//};", MEDIA)
        self.assertIn("if (PLAYER[app]) return PLAYER[app].test(place()) ? film() : null;", MEDIA)

    def test_the_phone_is_told_only_about_a_video_that_is_on(self) -> None:
        self.assertIn("if (seen || !feed) return read(seen);", MEDIA)

    def test_a_press_still_reaches_a_video_on_a_menu(self) -> None:
        # A voice "pause" stops a trailer, as before.
        self.assertIn("var v = watched() || film();", MEDIA)

    def test_a_new_media_script_reaches_the_bedroom_tv_without_a_restart(self) -> None:
        self.assertIn("if(Date.now()-mediaRead>60000) readMediaFile();", BRIDGE)
        # A read that fails must not throw away the copy the TV has.
        self.assertIn("if(t.trim()) MEDIA=t.trim();", BRIDGE)


class ThePhoneOpensOnThePointer(unittest.TestCase):
    def test_each_new_app_starts_on_the_pointer(self) -> None:
        # Every app but two kinds. One that moves its own highlight with the
        # arrow keys (HBO Max) starts on Arrows, in a room that can wake the
        # highlight (tests/test_the_arrows_wake_the_apps_own_highlight.py).
        # A feed of short videos has its own card since 2026-10-26, and its
        # pad starts on the pointer (tests/test_a_feed_keeps_the_arrows.py).
        # A page played with the arrow keys themselves (2048, `keys`) starts
        # on Arrows in every room (tests/test_2048_on_the_tv.py).
        self.assertIn("const first = a && a.arrows && features().has('arrows') ? 'arrows' : 'pointer';", PAGE)
        self.assertIn("const want = a && a.keys ? 'arrows' : first;", PAGE)
        self.assertIn("if (pad !== want) setPad(want);", PAGE)
        self.assertRegex(PAGE, r"face = next;\s*\}[^}]{0,160}padForApp\(\);")

    def test_the_phone_looks_again_soon_after_a_click_ok_or_back(self) -> None:
        # Four presses can start or leave a video: a tap on the pad, a tap
        # on the picture, OK, and Back. OK has two doors since 2026-10-07:
        # the button in the ring of arrows, and Enter on a laptop's keyboard.
        self.assertEqual(PAGE.count("mediaAfterPress();"), 4)
        self.assertEqual(PAGE.count("if (key === 'enter') mediaAfterPress();"), 2)
        self.assertEqual(PAGE.count("mediaAfterPress(true);"), 1)       # Back

    def test_the_phone_keeps_looking_until_the_tv_has_followed(self) -> None:
        # On the real TV app a page takes a moment to load or to go back. One
        # early look left the playback buttons up for six seconds after Back
        # (tools/remote_real.py, 2026-10-02).
        self.assertIn("if (looking(s)) { if (Boolean(s.media) === had) readMediaSoon(1000); else s.lookUntil = 0; }", PAGE)
        self.assertIn("else if (++s.mediaMiss >= (s.left && looking(s) ? 1 : 2) || !s.media) setMedia(null, r);", PAGE)

    def test_one_empty_read_is_checked_again_at_once(self) -> None:
        # Leaving the player brings the pointer back in about two seconds.
        self.assertRegex(PAGE, r"else \{ s\.mediaAt = performance\.now\(\); readMediaSoon\(1500\); return; \}")


# What tvos/media.js answers, the way BurseStage posts it to the room.
MENU = {"ok": True, "found": False, "app": "youtube", "kind": "video", "title": "",
        "at": 0, "length": 0, "paused": True, "muted": False, "skip": None,
        "next": False, "captions": None, "fullscreen": False}
FILM = {"ok": True, "found": True, "app": "youtube", "kind": "video",
        "title": "Big Buck Bunny · Blender", "at": 193, "length": 635, "paused": False,
        "muted": False, "skip": "Skip", "next": True, "captions": False, "fullscreen": True}


class TheBedroomHearsThePage(unittest.TestCase):
    """The whole trip: the TV's answer, server.py, tvos.py, the phone's row."""

    def setUp(self) -> None:
        saved = dict(stage._STATE)
        self.addCleanup(lambda: (stage._STATE.clear(), stage._STATE.update(saved)))
        stage.show("panel", {"src": "https://www.youtube.com/"})

    def ask(self, answer: dict, verb: str = "status") -> dict:
        """One media action through the real server, with the TV's answer
        arriving the way BurseStage sends it (POST /stage/act-result)."""
        def tv(act, timeout=None):
            server._act_result(dict(answer, id=1))
            return dict(server._ACT_RESULTS[1])
        hands = tvos.Hands(
            show_page=None, home=None, launcher=None, panel=lambda: {"open": True},
            keys=None, type_text=None, click_at=None, pointer=None, scroll=None,
            media=lambda v, seconds=30, to=None: server._panel_media(
                {"verb": v, "seconds": seconds, "to": to}),
            nav=None, fill=lambda: {"ok": True}, volume=None)
        remote = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
        with mock.patch.object(server, "_act", tv), \
             mock.patch.object(server, "_person_took_page", lambda body: None):
            return remote.run_all([{"type": "media", "verb": verb}])

    def test_a_menu_reaches_the_phone_as_no_video(self) -> None:
        # Whether comments are open rides beside it (2026-10-25).
        self.assertEqual(self.ask(MENU), {"ok": True, "media": None, "comments": False})

    def test_a_film_reaches_the_phone_whole(self) -> None:
        row = self.ask(FILM)["media"]
        self.assertEqual(row["title"], "Big Buck Bunny · Blender")
        self.assertEqual((row["at"], row["length"], row["paused"]), (193, 635, False))
        self.assertEqual((row["skip"], row["next"], row["captions"], row["fullscreen"]),
                         ("Skip", True, False, True))
        self.assertEqual(row["app"], "youtube")

    def test_a_video_with_no_captions_says_so(self) -> None:
        # Three answers: on, off, and none. None hides the button.
        self.assertIsNone(self.ask(dict(FILM, captions=None))["media"]["captions"])
        self.assertIs(self.ask(dict(FILM, captions=True))["media"]["captions"], True)

    def test_a_song_reaches_the_phone_as_music(self) -> None:
        song = dict(FILM, app="spotify", kind="music", title="So What", artist="Miles Davis",
                    liked=True, shuffle=False)
        row = self.ask(song)["media"]
        self.assertEqual((row["kind"], row["artist"], row["liked"], row["shuffle"]),
                         ("music", "Miles Davis", True, False))

    def test_a_press_says_what_the_page_said(self) -> None:
        got = self.ask(dict(FILM, say="Captions on", verb="captions"), verb="captions")
        self.assertEqual(got["message"], "Captions on")

    def test_the_answer_is_still_not_trusted(self) -> None:
        server._act_result({"id": 2, "ok": True, "found": "yes", "title": "x" * 900,
                            "captions": "maybe", "evil": {"a": 1}})
        got = server._ACT_RESULTS[2]
        self.assertNotIn("found", got)          # not a true or false
        self.assertLessEqual(len(got["title"]), 200)
        self.assertIs(got["captions"], True)
        self.assertNotIn("evil", got)


class FullScreenIsTheVideos(unittest.TestCase):
    def remote(self, answers: dict):
        calls = []

        def media(verb, seconds=30, to=None):
            calls.append(verb)
            return dict(answers.get(verb, {"ok": True}))
        hands = tvos.Hands(
            show_page=None, home=None, launcher=None, panel=lambda: {"open": True},
            keys=None, type_text=None, click_at=None, pointer=None, scroll=None,
            media=media, nav=None, fill=lambda: calls.append("fill") or {"ok": True},
            volume=None)
        return tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json")), calls

    def press(self, answers: dict):
        r, calls = self.remote(answers)
        return r.run_all([{"type": "key", "key": "fullscreen"}]), calls

    def test_the_pads_button_fills_the_screen_with_the_video(self) -> None:
        got, calls = self.press({"status": {"ok": True, "found": True, "fullscreen": False},
                                 "fullscreen": {"ok": True, "say": "Full screen", "found": True}})
        self.assertEqual(calls, ["status", "fullscreen"])
        self.assertEqual(got["message"], "Full screen")

    def test_a_second_press_takes_it_back(self) -> None:
        got, calls = self.press({"status": {"ok": True, "found": True, "fullscreen": True},
                                 "exit_fullscreen": {"ok": True, "say": "Full screen off"}})
        self.assertEqual(calls, ["status", "exit_fullscreen"])
        self.assertEqual(got["message"], "Full screen off")

    def test_with_no_video_it_says_so(self) -> None:
        got, calls = self.press({"status": {"ok": True, "found": False, "fullscreen": False},
                                 "fullscreen": {"ok": False, "why": "Nothing is playing on this page"}})
        self.assertEqual(got, {"ok": True, "message": "No video on this page"})

    def test_with_no_video_the_page_is_left_alone(self) -> None:
        # The bedroom TV, 2026-10-04: the app's frame was stretched here,
        # which loaded the app's first page again (Full screen on an HBO Max
        # title page went back to HBO Max's Home) and cut the app's three
        # hours on screen to one minute.
        got, calls = self.press({"status": {"ok": True, "found": False, "fullscreen": False},
                                 "fullscreen": {"ok": False, "why": "Nothing is playing on this page"}})
        self.assertEqual(calls, ["status", "fullscreen"])

    def test_a_tv_that_does_not_answer_is_said_and_the_page_is_left_alone(self) -> None:
        got, calls = self.press({"status": {"ok": False, "why": "the screen did not answer within 3s"}})
        self.assertEqual(calls, ["status"])
        self.assertEqual(got, {"ok": False, "error": "The screen did not answer within 3s"})

    def test_the_living_room_never_sends_chromes_own_key(self) -> None:
        # F11 took the whole window out of full screen: tabs and the Windows
        # taskbar on the TV.
        self.assertNotIn("'F11'", LIVING)      # the key itself; the comment names it
        self.assertIn("async fullscreenKey()", LIVING)
        self.assertIn("got=await this.media(read.result?.value ? 'exit_fullscreen' : 'fullscreen');", LIVING)


class TheVideoScriptIsHonest(unittest.TestCase):
    def test_a_youtube_video_with_no_captions_has_no_captions_button(self) -> None:
        # Its button stays on the page and a press does nothing; the phone
        # said "Captions on" (seen on real YouTube, 2026-10-02).
        self.assertIn("return !on && none ? null : on;", MEDIA)
        self.assertIn("getOption('captions', 'tracklist')", MEDIA)

    def test_a_video_that_ended_reads_as_stopped(self) -> None:
        # `paused` stays false at the end. The phone showed Pause, and the
        # sweeper would have held the TV on an end screen.
        self.assertIn("paused = v ? v.paused || v.ended : true;", MEDIA)
        self.assertIn("var paused = p ? p.isPaused() : v.paused || v.ended;", MEDIA)


if __name__ == "__main__":
    unittest.main()
