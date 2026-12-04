"""A YouTube video opened on a TV goes full screen as soon as it plays.

Chris, 2026-12-04: "QC all YouTube videos including the news thing not
going to full screen immediately. My guess is that you're hitting the F
... too soon when the video loads."
"""
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import autofull, tvos

ROOT = Path(__file__).resolve().parents[1]
VID = "s3iVFJoxrYc"
URL = "https://www.youtube.com/watch?v=" + VID


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def page(at_t, clock, rows):
    """A read: the last row whose start time has passed."""
    def read():
        row = {}
        for start, r in rows:
            if clock.t >= start:
                row = r
        return dict(row)
    return read


class Follow(unittest.TestCase):
    def setUp(self):
        autofull._RUN.clear()
        self.addCleanup(autofull._RUN.clear)

    def go(self, rows, press_sets_full=True):
        clock, presses = Clock(), []
        full = {"on": False}
        base = page(0, clock, rows)

        def read():
            r = base()
            if full["on"] and r:
                r["fullscreen"] = True
            return r

        def press():
            presses.append(clock.t)
            if press_sets_full:
                full["on"] = True
            return {"ok": True}
        autofull._RUN["bedroom"] = VID
        why = autofull.run("bedroom", VID, read, press, sleep=clock.sleep, now=clock.now)
        return why, presses

    def test_the_press_waits_for_the_video_to_play_not_for_the_page(self):
        old = {"ok": True, "found": True, "url": "https://www.youtube.com/watch?v=oldoldoldol", "paused": False}
        loading = {"ok": True, "found": False, "url": URL}
        playing = {"ok": True, "found": True, "url": URL, "paused": False, "at": 0}
        why, presses = self.go([(0, old), (0.5, loading), (1.5, playing)])
        self.assertEqual(why, "full")
        self.assertEqual(len(presses), 1)
        # Not on the old video, not on a page with no player, and within a
        # second of the video starting.
        self.assertGreaterEqual(presses[0], 1.5 + autofull.FULL_PLAYED_S)
        self.assertLess(presses[0], 1.5 + autofull.FULL_PLAYED_S + 0.5)

    def test_a_live_channel_presses_once_it_plays_whatever_its_clock_says(self):
        live = {"ok": True, "found": True, "url": URL, "paused": False, "at": 46800}
        why, presses = self.go([(0.75, live)])
        self.assertEqual(why, "full")
        self.assertLess(presses[0], 0.75 + autofull.FULL_PLAYED_S + 0.5)

    def test_a_press_that_does_not_hold_is_made_again_three_times_at_most(self):
        playing = {"ok": True, "found": True, "url": URL, "paused": False}
        why, presses = self.go([(0, playing)], press_sets_full=False)
        self.assertEqual(len(presses), autofull.TRIES)
        self.assertEqual(why, "gave up")

    def test_a_video_already_full_is_left_alone(self):
        why, presses = self.go([(0, {"ok": True, "found": True, "url": URL, "fullscreen": True})])
        self.assertEqual((why, presses), ("already", []))

    def test_a_paused_video_is_not_pressed(self):
        why, presses = self.go([(0, {"ok": True, "found": True, "url": URL, "paused": True})])
        self.assertEqual((why, presses), ("gave up", []))

    def test_a_read_with_no_address_is_never_pressed(self):
        # A living room PC from before 2026-12-04 sends no address.
        why, presses = self.go([(0, {"ok": True, "app": "youtube", "paused": False, "title": "x"})])
        self.assertEqual((why, presses), ("gave up", []))

    def test_a_newer_video_takes_over(self):
        clock = Clock()
        autofull._RUN["bedroom"] = "another0vid"
        why = autofull.run("bedroom", VID, lambda: {}, lambda: None, sleep=clock.sleep, now=clock.now)
        self.assertEqual(why, "newer")

    def test_which_links_are_followed(self):
        self.assertEqual(autofull.video_of(URL + "&t=30"), VID)
        self.assertEqual(autofull.video_of("https://youtu.be/" + VID), VID)
        self.assertEqual(autofull.video_of("https://www.youtube.com/live/" + VID), VID)
        self.assertEqual(autofull.video_of("https://www.youtube.com/shorts/" + VID), "")
        self.assertEqual(autofull.video_of("https://www.nbclosangeles.com/watch/"), "")


class Hooks(unittest.TestCase):
    def test_the_bedroom_follows_a_youtube_link_it_opens(self):
        from tests.test_the_tv_os_remote import FakeHands, remote as make
        r = make(FakeHands())
        with mock.patch.object(autofull, "follow") as follow:
            r.run_all([{"type": "open", "url": URL}])
        follow.assert_called_once()
        self.assertEqual(follow.call_args[0][:2], ("bedroom", URL))

    def test_the_tests_never_start_a_real_follow(self):
        self.assertFalse(autofull.ON)
        self.assertFalse(autofull.follow("bedroom", URL, lambda: {}, lambda: None))

    def test_the_living_room_pc_sends_its_address(self):
        mjs = (ROOT / "livingroom/server.mjs").read_text()
        row = mjs[mjs.index("const mediaRow="):][:900]
        self.assertIn("url:typeof got.url==='string'?got.url.slice(0,300):''", row)

    def test_the_phone_waits_for_a_far_clock_to_move(self):
        js = (ROOT / "web/remote.js").read_text()
        self.assertIn("const played = m.at >= 1 && (s.fullFromAt < FULL_FAR_S || m.at > s.fullFromAt);", js)
        self.assertIn("const FULL_FAR_S = 600;", js)


from tests import test_home_holds_the_lights_and_themes as home  # noqa: E402


class PhoneRule(unittest.TestCase):
    run_steps = home.FullScreenTests.run_steps
    video = staticmethod(home.FullScreenTests.video)

    def test_a_live_clock_must_move_before_the_phone_presses(self):
        # The live news, 2026-12-04: 13:00:00 on the first read, and the
        # press came before YouTube had a player ("No video on this page").
        steps = [home.FullScreenTests.HOME, self.video("Live", at=46800), self.video("Live", at=46800),
                 self.video("Live", at=46801)]
        self.assertEqual(self.run_steps(steps), [0, 0, 0, 1])

    def test_an_ordinary_video_a_few_seconds_in_still_goes_at_once(self):
        self.assertEqual(self.run_steps([home.FullScreenTests.HOME, self.video("A", at=5)]), [0, 1])


if __name__ == "__main__":
    unittest.main()
