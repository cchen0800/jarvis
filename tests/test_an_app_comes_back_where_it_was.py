"""An app comes back where Chris left it, at the same second.

Chris, 2026-10-25: "sometimes when I exit an app on accident I go back to it
and it's unable to load what was on there. If I was watching a YouTube video,
I went home, I went back, it just reloads the YouTube page." The audit that
day found why: the saved place had no second, was often the video before
(autoplay changes the video and loads no page), and only a press saved it.
These tests hold the bedroom to the fix (homectl/tvos.py Recent and
Remote._leaving, server.py _before_close).
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import stage, tvos
import server

WATCH = "https://www.youtube.com/watch?v=abcdefghijk"
NEXT = "https://www.youtube.com/watch?v=ZZZZZZZZZZZ&list=RDabc"


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


def recent(clock=None) -> tvos.Recent:
    return tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json", clock=clock or time.time)


class Hands:
    """A pretend stage: an open page, and a video read the room can ask for."""

    def __init__(self, src=WATCH, read=None):
        self.calls: list[tuple] = []
        self.state = {"open": True, "src": src, "url": src, "title": "Old title - YouTube"}
        self.read = read
        self.statuses: list[dict] = []

    def hands(self) -> tvos.Hands:
        def show_page(url):
            self.calls.append(("show_page", url))
            self.state = {"open": True, "src": url, "url": url, "title": ""}
            return {"ok": True}

        def home():
            self.calls.append(("home",))
            self.state = {"open": False}
            return {"ok": True}

        def media(verb, seconds=30, to=None):
            self.calls.append(("media", verb, to))
            if verb == "status":
                return self.statuses.pop(0) if self.statuses else {"ok": False}
            return {"ok": True}

        nothing = lambda *a, **k: {"ok": True}  # noqa: E731
        return tvos.Hands(
            show_page=show_page, home=home, launcher=nothing, panel=lambda: dict(self.state),
            keys=nothing, type_text=nothing, click_at=nothing, pointer=nothing,
            scroll=nothing, media=media, nav=nothing, fill=nothing, volume=nothing,
            place_now=lambda: self.read)


class ThePlaceTests(unittest.TestCase):
    def test_a_video_keeps_its_second_and_youtube_opens_at_it(self) -> None:
        rec = recent()
        rec.place("youtube", NEXT, "(174) Rhiannon - YouTube", at=151, length=260, video=True)
        self.assertEqual(rec.url_for("youtube"),
                         "https://www.youtube.com/watch?v=ZZZZZZZZZZZ&list=RDabc&t=151s")
        row = rec.resume()["youtube"]
        self.assertEqual((row["title"], row["pos"], row["video"]), ("Rhiannon", 151, True))

    def test_an_old_t_in_the_address_is_replaced(self) -> None:
        rec = recent()
        rec.place("youtube", WATCH + "&t=20s", "x", at=300, length=900, video=True)
        self.assertEqual(rec.url_for("youtube"), WATCH + "&t=300s")

    def test_the_first_and_last_ten_seconds_keep_no_second(self) -> None:
        rec = recent()
        rec.place("youtube", WATCH, "x", at=4, length=200, video=True)
        self.assertEqual(rec.url_for("youtube"), WATCH)
        rec.place("youtube", WATCH, "x", at=195, length=200, video=True)
        self.assertEqual(rec.url_for("youtube"), WATCH)
        self.assertNotIn("pos", rec.resume()["youtube"])

    def test_a_search_or_a_menu_is_not_a_place_and_clears_the_old_one(self) -> None:
        rec = recent()
        rec.place("youtube", WATCH, "x", at=60, length=600, video=True)
        rec.place("youtube", "https://www.youtube.com/results?search_query=fox", "fox", video=False)
        self.assertIsNone(rec.url_for("youtube"))
        rec.place("hulu", "https://www.hulu.com/watch/abc", "The Bear", at=600, length=1800, video=True)
        rec.place("hulu", "https://www.hulu.com/hub/home", "Hulu | Home", video=False)
        self.assertIsNone(rec.url_for("hulu"))
        self.assertIn("hulu", rec.ids)               # the app stays in the row

    def test_a_film_over_a_title_page_is_kept(self) -> None:
        # Prime plays a film over its title page (Carrie, 11 Oct).
        rec = recent()
        rec.place("prime", "https://www.primevideo.com/detail/0ABC/", "Carrie", at=766, length=5400, video=True)
        self.assertEqual(rec.url_for("prime"), "https://www.primevideo.com/detail/0ABC/")
        self.assertIsNone(rec.seek_for("prime"))     # Prime brings its own minute back

    def test_a_front_page_that_looks_like_a_video_page_is_not_kept(self) -> None:
        rec = recent()
        rec.place("espn", "https://www.espn.com/watch/", "ESPN", video=False)
        self.assertIsNone(rec.url_for("espn"))

    def test_a_song_or_a_shop_keeps_any_page_but_the_front(self) -> None:
        rec = recent()
        rec.place("spotify", "https://open.spotify.com/album/123", "Rumours")
        self.assertEqual(rec.url_for("spotify"), "https://open.spotify.com/album/123")
        rec.place("spotify", "https://open.spotify.com/", "Spotify")
        self.assertIsNone(rec.url_for("spotify"))

    def test_a_place_older_than_twelve_hours_is_gone(self) -> None:
        clock = Clock()
        rec = recent(clock)
        rec.place("youtube", WATCH, "x", at=60, length=600, video=True)
        clock.t += 11 * 3600
        self.assertIsNotNone(rec.url_for("youtube"))
        clock.t += 2 * 3600
        self.assertIsNone(rec.url_for("youtube"))
        self.assertEqual(rec.resume(), {})

    def test_other_sites_jump_once_the_same_title_plays(self) -> None:
        rec = recent()
        rec.place("hbo", "https://play.hbomax.com/video/watch/abc", "The Pitt", at=1200, length=3000, video=True)
        self.assertEqual(rec.url_for("hbo"), "https://play.hbomax.com/video/watch/abc")
        self.assertEqual(rec.seek_for("hbo"), (1200, "The Pitt"))


class TheRemoteSavesTheLivePageTests(unittest.TestCase):
    def remote(self, fake: Hands, clock=None) -> tvos.Remote:
        return tvos.Remote(fake.hands(), recent(clock))

    def test_home_saves_the_page_the_tv_shows_now_at_its_second(self) -> None:
        # The server's last read is the first video; autoplay moved on.
        fake = Hands(read={"ok": True, "found": True, "url": NEXT, "title": "Billie Jean", "at": 95, "length": 290})
        r = self.remote(fake)
        r.run_all([{"type": "home"}])
        self.assertEqual(r.recent.url_for("youtube"), NEXT + "&t=95s")
        self.assertEqual(r.recent.resume()["youtube"]["title"], "Billie Jean")

    def test_no_read_keeps_the_address_alone(self) -> None:
        fake = Hands(read=None)
        r = self.remote(fake)
        r.run_all([{"type": "home"}])
        self.assertEqual(r.recent.url_for("youtube"), WATCH)

    def test_a_tile_resumes_a_fresh_place_and_continue_an_older_one(self) -> None:
        clock = Clock()
        fake = Hands(read={"ok": True, "found": True, "url": WATCH, "title": "x", "at": 100, "length": 900})
        r = tvos.Remote(fake.hands(), recent(clock))
        r.run_all([{"type": "home"}])
        clock.t += 20 * 60
        r.run_all([{"type": "launch", "service": "youtube"}])
        self.assertEqual(fake.calls[-1], ("show_page", WATCH + "&t=100s"))
        r.run_all([{"type": "home"}])
        clock.t += 40 * 60
        r.run_all([{"type": "launch", "service": "youtube"}])     # a tile: too old
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.youtube.com/"))
        fake.read = None
        r.run_all([{"type": "home"}])                              # the front page clears it
        r.run_all([{"type": "launch", "service": "youtube", "resume": True}])
        self.assertEqual(fake.calls[-1], ("show_page", "https://www.youtube.com/"))

    def test_the_app_on_screen_is_not_opened_again(self) -> None:
        fake = Hands(read=None)
        r = self.remote(fake)
        out = r.run_all([{"type": "launch", "service": "youtube", "resume": True}])
        self.assertEqual(fake.calls, [])
        self.assertTrue(out["same"])
        # A search inside it is a new page, so it goes through.
        r.run_all([{"type": "launch", "service": "youtube", "query": "fox"}])
        self.assertEqual(fake.calls[-1][0], "show_page")

    def test_one_close_through_two_doors_is_read_once(self) -> None:
        reads = []
        fake = Hands()
        fake.read = None
        r = self.remote(fake)
        r.hands.place_now = lambda: reads.append(1)
        r._leaving()
        r._leaving("look")
        self.assertEqual(len(reads), 1)

    def test_another_site_jumps_after_its_ad(self) -> None:
        fake = Hands(src="https://play.hbomax.com/video/watch/abc",
                     read={"ok": True, "found": True, "url": "https://play.hbomax.com/video/watch/abc",
                           "title": "The Pitt", "at": 1200, "length": 3000})
        r = self.remote(fake)
        r.run_all([{"type": "home"}])
        fake.statuses = [{"ok": True, "found": True, "title": "An ad", "at": 3, "length": 15},
                         {"ok": True, "found": True, "title": "The Pitt", "at": 2, "length": 3000}]
        with patch.object(tvos, "SEEK_LOOK_S", 0.01):
            r.run_all([{"type": "launch", "service": "hbo", "resume": True}])
            end = time.time() + 2
            while ("media", "seek", 1200) not in fake.calls and time.time() < end:
                time.sleep(0.01)
        self.assertIn(("media", "seek", 1200), fake.calls)


class EveryCloseSavesTests(unittest.TestCase):
    """The stage calls server._before_close before any close of an app,
    whoever asked, and the close says why."""

    def setUp(self) -> None:
        self.saved = stage.on_close
        self.whys: list[str] = []
        stage.on_close = None
        stage.show("idle")
        stage.on_close = lambda: self.whys.append(getattr(server._CLOSE_WHY, "why", None) or "none")
        stage.show("panel", {"src": WATCH})

    def tearDown(self) -> None:
        stage.on_close = self.saved
        stage.show("idle")

    def test_a_black_frame_or_home_closes_through_the_hook(self) -> None:
        with server._closing_because("look"):
            stage.show("black")
        self.assertEqual(self.whys, ["look"])

    def test_the_same_page_shown_again_is_not_a_close(self) -> None:
        stage.show("panel", {"src": WATCH})
        self.assertEqual(self.whys, [])
        stage.show("panel", {"src": NEXT})
        self.assertEqual(self.whys, ["none"])

    def test_a_close_with_no_reason_names_its_callers(self) -> None:
        stage.on_close = server._before_close
        with patch.object(server, "_tvos") as t:
            stage.show("idle")
        why = t.return_value._leaving.call_args.args[0]
        self.assertTrue(why.startswith("other: "), why)

    def test_no_tv_page_means_no_read_and_no_wait(self) -> None:
        with patch.object(stage, "page_seen", return_value=False), \
                patch.object(server, "_act") as act:
            self.assertIsNone(server._tvos_place_now())
        act.assert_not_called()

    def test_a_slow_page_falls_back_to_a_fresh_read(self) -> None:
        self.addCleanup(server._LAST_VIDEO.update, t=0.0, row=None)
        row = {"ok": True, "found": True, "at": 50, "url": WATCH}
        server._LAST_VIDEO.update(t=time.time() - 6, row=row)
        with patch.object(stage, "page_seen", return_value=True), \
                patch.object(server, "_act", return_value={"ok": False, "answered": False}):
            self.assertEqual(server._tvos_place_now(), row)
        server._LAST_VIDEO.update(t=time.time() - 60)
        with patch.object(stage, "page_seen", return_value=True), \
                patch.object(server, "_act", return_value={"ok": False, "answered": False}):
            self.assertIsNone(server._tvos_place_now())

    def test_a_read_from_a_moment_ago_closes_the_app_with_no_wait(self) -> None:
        # Home is the most pressed button in the room and it used to wait up
        # to 1.5 s here for a read of its own (2026-11-13).
        self.addCleanup(server._LAST_VIDEO.update, t=0.0, row=None)
        stage.show("panel", {"src": WATCH})
        row = {"ok": True, "found": True, "at": 50, "url": WATCH}
        server._LAST_VIDEO.update(t=time.time(), row=row)
        with patch.object(stage, "page_seen", return_value=True), \
                patch.object(server, "_act") as act:
            self.assertEqual(server._tvos_place_now(), row)
        act.assert_not_called()

    def test_a_read_from_the_app_before_is_not_this_app_s_place(self) -> None:
        self.addCleanup(server._LAST_VIDEO.update, t=0.0, row=None)
        server._LAST_VIDEO.update(t=time.time(), row={"ok": True, "at": 50, "url": WATCH})
        stage.show("panel", {"src": NEXT})       # a newer page than the read
        fresh = {"ok": True, "found": True, "at": 3, "url": NEXT}
        with patch.object(stage, "page_seen", return_value=True), \
                patch.object(server, "_act", return_value=fresh) as act:
            self.assertEqual(server._tvos_place_now(), fresh)
        act.assert_called_once()


class NightKeepsTheVideoTests(unittest.TestCase):
    """Night keeps its black frame, but no longer throws the video away."""

    def setUp(self) -> None:
        self.saved = stage.on_close
        stage.on_close = None
        server._NIGHT_PLACE.clear()
        self.addCleanup(lambda: setattr(stage, "on_close", self.saved))
        self.addCleanup(server._NIGHT_PLACE.clear)
        self.addCleanup(stage.show, "idle")

    def test_black_remembers_the_app_and_a_press_brings_it_back(self) -> None:
        r = tvos.Remote(Hands().hands(), recent())
        r.recent.place("youtube", WATCH, "Crooked Grinds", at=163, length=600, video=True)
        stage.show("panel", {"src": WATCH})
        with patch.object(server, "_tvos", return_value=r):
            server._stage_paint({"kind": "black", "why": "look"}, {})
            self.assertEqual(server._NIGHT_PLACE["url"], WATCH + "&t=163s")
            with patch.object(server, "_tvos_show", return_value={"ok": True}) as show:
                out = server._tvos_reopen_after_black()
        show.assert_called_once_with(WATCH + "&t=163s")
        self.assertEqual(out["say"], "Back to Crooked Grinds")
        self.assertEqual(server._NIGHT_PLACE, {})

    def test_black_over_home_reopens_nothing(self) -> None:
        stage.show("idle")
        server._stage_paint({"kind": "black", "why": "look"}, {})
        self.assertIsNone(server._tvos_reopen_after_black())

    def test_a_press_that_opens_its_own_screen_does_not_reopen(self) -> None:
        reopened, lifted = [], []
        fake = Hands()
        hands = fake.hands()
        hands.reopen_after_black = lambda: reopened.append(1) or {"ok": True, "say": "Back to x"}
        hands.lift_black = lambda: lifted.append(1)
        r = tvos.Remote(hands, recent())
        r.run_all([{"type": "launch", "service": "hulu"}])
        self.assertEqual((reopened, lifted), ([], [1]))
        out = r.run_all([{"type": "key", "key": "play_pause"}])
        self.assertEqual(reopened, [1])
        self.assertEqual(out["message"], "Back to x")

    def test_leaving_night_never_closes_an_app_opened_since(self) -> None:
        stage.show("panel", {"src": WATCH})
        with patch.object(server, "_stage_home") as home:
            out = server._stage_paint({"kind": "clear", "why": "look", "chosen": True}, {})
        home.assert_not_called()
        self.assertTrue(out["skipped"])
        self.assertEqual(stage.state()["kind"], "panel")


class TheTvComingOnTests(unittest.TestCase):
    def test_an_app_that_played_lately_survives_the_tv_coming_on(self) -> None:
        stage.show("panel", {"src": WATCH})
        self.addCleanup(stage.show, "idle")
        server._LAST_VIDEO["played"] = time.time()
        self.addCleanup(server._LAST_VIDEO.pop, "played", None)
        # Off, off, then on: one power edge, then the loop is stopped.
        with patch.object(server, "_tv_observe", side_effect=[False, False, True, KeyboardInterrupt]), \
                patch.object(server.time, "sleep"), \
                patch.object(server.firetv, "his_screen", return_value=False), \
                patch.object(server, "_ensure_stage") as ensure, \
                patch.object(server, "_TV_ACT_AT", 0.0):
            with self.assertRaises(KeyboardInterrupt):
                server._tv_wake_worker()
        ensure.assert_not_called()
        self.assertEqual(stage.state()["kind"], "panel")


if __name__ == "__main__":
    unittest.main()
