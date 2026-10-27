"""The volume is a slider, and it sets a number.

Chris, 2026-10-04: "For the volume, it shouldn't be the plus or minus. It
should actually be a slider that pops up when I hit the volume button. Focus
on increasing the speed between the slider and the volume button."

What these hold. The phone's dock has one volume key and a slider, no plus
and no minus. The bedroom takes the volume as a number, answers at once, and
sends only the newest number to the TV. The quick way to the TV (0.07 s, not
1 s) is used only after it was checked against the slow way on the firmware
the TV runs, and a set that does not take is never trusted again. A TV where
a number cannot be set at all still moves, by its key. A locked TV is left
alone.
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
from homectl import devmode, firetv, livingroom_gateway as gw, tvos, tvlock

ROOT = Path(__file__).resolve().parent.parent


class Level(unittest.TestCase):
    """A fresh pretend TV at volume 20, and a volume file of this test's own."""

    def setUp(self) -> None:
        devmode.reset()
        firetv.volume_settle()
        folder = Path(tempfile.mkdtemp())
        for p in (patch.object(firetv, "VOLUME_FILE", folder / "tv_volume.json"),
                  patch.dict(firetv._LEVEL, {"level": None, "low": 0, "high": 100, "at": 0.0,
                                             "fast": None, "set_missed": 0}),
                  patch.object(devmode, "AUDIO_SHIFT", 0)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(firetv.volume_settle)

    @staticmethod
    def tv() -> int:
        return devmode._TV["volume"]

    @staticmethod
    def calls(word: str) -> int:
        """How many adb calls with this word the pretend TV has had."""
        return sum(1 for e in list(devmode._EVENTS) if word in str(e.get("adb", "")))


class TheBedroomTakesANumberTests(Level):
    def test_it_reads_the_tv(self) -> None:
        self.assertIsNone(firetv.volume_known(), "nothing is known before the first read")
        self.assertEqual(firetv.volume_level(), {"ok": True, "level": 20, "max": 100})
        known = firetv.volume_known()
        self.assertEqual((known["level"], known["max"]), (20, 100))
        self.assertLess(known["age"], 2)

    def test_a_level_is_answered_at_once_and_lands(self) -> None:
        t0 = time.time()
        got = firetv.volume_set_soon(37)
        self.assertLess(time.time() - t0, 0.2)
        self.assertEqual(got, {"ok": True, "volume": 37, "max": 100})
        firetv.volume_settle()
        self.assertEqual(self.tv(), 37)
        self.assertEqual(firetv.volume_known()["level"], 37)

    def test_out_of_range_is_held_to_the_range(self) -> None:
        self.assertEqual(firetv.volume_set_soon(250)["volume"], 100)
        self.assertEqual(firetv.volume_set_soon(-4)["volume"], 0)
        firetv.volume_settle()
        self.assertEqual(self.tv(), 0)

    def test_only_the_newest_level_goes(self) -> None:
        # A call to the TV takes a second. While one is on its way, the
        # levels of a slide replace each other, and one more call ends it.
        sent, gate = [], threading.Event()
        real = firetv._volume_send

        def slow(level: int) -> None:
            sent.append(level)
            gate.wait(2)
            real(level)

        with patch.object(firetv, "_volume_send", side_effect=slow):
            firetv.volume_set_soon(21)
            time.sleep(0.1)                      # the first is on its way
            for level in range(22, 60):
                firetv.volume_set_soon(level)
            gate.set()
            firetv.volume_settle()
        self.assertEqual(sent, [21, 59])
        self.assertEqual(self.tv(), 59)

    def test_a_locked_tv_is_left_alone(self) -> None:
        with patch.object(tvlock, "locked", return_value=True):
            got = firetv.volume_set_soon(80)
        self.assertFalse(got.get("ok"))
        firetv.volume_settle()
        self.assertEqual(self.tv(), 20)

    def test_a_key_shows_the_level_the_tv_reads_after(self) -> None:
        shown = []
        with patch.object(firetv, "on_level", shown.append):
            firetv.volume_soon("up")
            deadline = time.time() + 3
            while not shown and time.time() < deadline:
                time.sleep(0.02)
        self.assertEqual(shown, [21], "the bar shows what the TV said, not what was asked")

    @patch.object(firetv, "on_level", None)
    def test_a_key_makes_the_known_level_old(self) -> None:
        firetv.volume_level()
        firetv.volume_soon("up")
        deadline = time.time() + 3
        while self.tv() != 21 and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.tv(), 21)
        deadline = time.time() + 2
        while firetv.volume_known()["age"] < 60 and time.time() < deadline:
            time.sleep(0.02)
        self.assertGreater(firetv.volume_known()["age"], 60, "the phone will ask again before it trusts this")


class TheQuickWayTests(Level):
    def test_it_is_not_used_before_it_was_checked(self) -> None:
        firetv.volume_set_soon(30)
        firetv.volume_settle()
        self.assertEqual(self.tv(), 30)
        self.assertGreater(self.calls("media volume"), 0)
        self.assertEqual(self.calls("service call audio"), 0)

    def test_the_check_reads_three_numbers_and_changes_nothing(self) -> None:
        got = firetv.volume_calibrate()
        self.assertEqual((got["ok"], got["fast"], got["level"], got["range"]), (True, True, 20, [0, 100]))
        self.assertEqual(self.tv(), 20)
        saved = json.loads(firetv.VOLUME_FILE.read_text())
        self.assertEqual((saved["fast"], saved["firmware"]), (True, devmode.TV_FIRMWARE))

    def test_once_checked_a_level_goes_the_quick_way(self) -> None:
        firetv.volume_calibrate()
        devmode._EVENTS.clear()
        firetv.volume_set_soon(44)
        firetv.volume_settle()
        self.assertEqual(self.tv(), 44)
        self.assertGreater(self.calls("service call audio 7 "), 0)
        self.assertEqual(self.calls("media volume"), 0, "the slow way was not needed")
        self.assertEqual(firetv.volume_level()["level"], 44)
        self.assertEqual(self.calls("media volume"), 0)

    def test_a_firmware_that_numbers_them_another_way_is_found_on_a_read(self) -> None:
        with patch.object(devmode, "AUDIO_SHIFT", 1):
            got = firetv.volume_calibrate()
            self.assertFalse(got["ok"])
            self.assertIn("slow way", got["why"])
            self.assertFalse(firetv.VOLUME_FILE.exists())
            self.assertEqual(self.tv(), 20, "the check changed nothing")
            firetv.volume_set_soon(33)
            firetv.volume_settle()
        self.assertEqual(self.tv(), 33, "the slow way carried it")

    def test_a_server_already_running_takes_up_a_check_run_beside_it(self) -> None:
        firetv.volume_set_soon(25)
        firetv.volume_settle()
        self.assertFalse(firetv._LEVEL["fast"], "this server has already asked, and the answer was no")
        # The check, run from a shell on the Mini: all this server sees of
        # it is the file.
        firetv.VOLUME_FILE.write_text(json.dumps({"fast": True, "firmware": devmode.TV_FIRMWARE,
                                                  "codes": firetv._AUDIO}))
        devmode._EVENTS.clear()
        firetv.volume_set_soon(26)
        firetv.volume_settle()
        self.assertEqual(self.tv(), 26)
        self.assertGreater(self.calls("service call audio 7 "), 0)
        self.assertEqual(self.calls("media volume"), 0)

    def test_a_firmware_update_ends_the_quick_way(self) -> None:
        firetv.volume_calibrate()
        firetv._LEVEL["fast"] = None             # a restart of the room
        with patch.object(devmode, "TV_FIRMWARE", "pretend/tv/tv:9/NEWER/2:user/release-keys"):
            devmode._EVENTS.clear()
            firetv.volume_set_soon(41)
            firetv.volume_settle()
        self.assertEqual(self.tv(), 41)
        self.assertEqual(self.calls("service call audio"), 0)

    def test_a_quick_set_that_does_not_take_is_never_trusted_again(self) -> None:
        firetv.volume_calibrate()
        real = devmode.adb

        def deaf(args):
            cmd = " ".join(args)
            if "service call audio 7 " in cmd:
                return "Result: Parcel(00000000    '....')"      # it answers, and sets nothing
            return real(args)

        with patch.object(devmode, "adb", side_effect=deaf):
            firetv.volume_set_soon(52)
            firetv.volume_settle()
            self.assertEqual(self.tv(), 52, "the slow way set it in the same go")
            self.assertFalse(firetv._LEVEL["fast"])


class ATvThatTakesNoNumberTests(Level):
    def test_the_key_carries_it(self) -> None:
        real = devmode.adb

        def no_set(args):
            words = " ".join(args).split()
            if "media" in words and "--set" in words:       # says its level, sets nothing
                words = [w for i, w in enumerate(words) if w != "--set" and words[i - 1] != "--set"]
                return real(tuple(words))
            return real(args)

        with patch.object(devmode, "adb", side_effect=no_set):
            for target in (24, 27, 30):
                firetv.volume_set_soon(target)
                firetv.volume_settle()
            self.assertEqual(self.tv(), 30, "the third went by the key alone")
            self.assertEqual(firetv._LEVEL["set_missed"], firetv.SET_MISSES)

    def test_one_move_of_the_slider_is_never_a_flood_of_keys(self) -> None:
        with patch.dict(firetv._LEVEL, {"set_missed": firetv.SET_MISSES}):
            firetv.volume_set_soon(100)
            firetv.volume_settle()
        self.assertEqual(self.tv(), 20 + firetv.KEYS_AT_MOST)


class FakeHands:
    def __init__(self, numbered: bool = True) -> None:
        self.calls: list[tuple] = []
        self.numbered = numbered
        self.level: int | None = 21

    def hands(self) -> tvos.Hands:
        def rec(name):
            def call(*args):
                self.calls.append((name, *args))
                return {"ok": True}
            return call

        def set_level(level: int) -> dict:
            self.calls.append(("volume_set", level))
            self.level = level
            return {"ok": True, "volume": level, "max": 100}

        extra = ({"volume_set": set_level,
                  "volume_known": lambda: None if self.level is None else {"level": self.level, "max": 100, "age": 4.0}}
                 if self.numbered else {})
        return tvos.Hands(
            show_page=rec("show_page"), home=rec("home"), launcher=rec("launcher"),
            panel=lambda: {"open": False}, keys=rec("keys"), type_text=rec("type_text"),
            click_at=rec("click_at"), pointer=rec("pointer"), scroll=rec("scroll"),
            media=rec("media"), nav=rec("nav"), fill=rec("fill"), volume=rec("volume"), **extra)


def remote(fake: FakeHands) -> tvos.Remote:
    return tvos.Remote(fake.hands(), tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))


class TheRemoteProtocolTests(unittest.TestCase):
    def test_a_level_is_checked_before_anything_moves(self) -> None:
        self.assertEqual(tvos.validate({"type": "volume", "level": 34.6}), {"type": "volume", "level": 35})
        for bad in ({"type": "volume"}, {"type": "volume", "level": "40"}, {"type": "volume", "level": True},
                    {"type": "volume", "level": -1}, {"type": "volume", "level": 101},
                    {"type": "volume", "level": float("nan")}):
            with self.assertRaises(ValueError, msg=bad):
                tvos.validate(bad)

    def test_the_tv_gets_the_number_and_the_phone_gets_it_back(self) -> None:
        fake = FakeHands()
        got = remote(fake).run_all([{"type": "volume", "level": 40}])
        self.assertEqual(fake.calls, [("volume_set", 40)])
        self.assertEqual((got["ok"], got["message"], got["volume"]), (True, "Volume 40", {"level": 40, "max": 100}))

    def test_the_status_says_the_room_has_a_number_and_what_it_last_was(self) -> None:
        fake = FakeHands()
        status = remote(fake).status()
        self.assertIn("volume_level", status["features"])
        self.assertEqual(status["volume"], {"level": 21, "max": 100, "age": 4.0})
        fake.level = None
        self.assertNotIn("volume", remote(fake).status(), "nothing known yet is not a zero")

    def test_a_room_with_keys_only_says_so(self) -> None:
        fake = FakeHands(numbered=False)
        r = remote(fake)
        status = r.status()
        self.assertIn("volume", status["features"])
        self.assertNotIn("volume_level", status["features"])
        got = r.run_all([{"type": "volume", "level": 40}])
        self.assertFalse(got["ok"])
        self.assertEqual(r.run_all([{"type": "key", "key": "volume_up"}])["ok"], True, "the keys still work")

    def test_a_level_never_waits_behind_a_slow_press(self) -> None:
        # An app that is opening holds the remote's lock for seconds. The
        # slider must not wait for it.
        fake = FakeHands()
        r = remote(fake)
        done = []
        with r.lock:
            t = threading.Thread(target=lambda: done.append(r.run_all([{"type": "volume", "level": 12}])), daemon=True)
            t.start()
            t.join(1.5)
            self.assertTrue(done and done[0]["ok"], "the level went while a press held the lock")

    def test_a_slide_does_not_fill_the_log(self) -> None:
        with patch.dict(tvos.config.ENV, {"JARVIS_PROFILE": "prod"}), patch("sys.stderr") as err:
            tvos._journal([{"type": "volume", "level": n} for n in range(20, 30)])
            err.write.assert_not_called()
            tvos._journal([{"type": "key", "key": "mute"}])
            self.assertTrue(err.write.called)

    def test_a_slide_is_not_a_row_for_each_level_in_the_record_of_presses(self) -> None:
        from homectl import activity
        self.assertEqual(activity.press_names([{"type": "volume", "level": n} for n in range(20, 30)]), [])
        self.assertEqual(activity.press_names([{"type": "key", "key": "mute"}]), ["mute"])

    def test_the_living_room_can_be_asked_its_volume(self) -> None:
        self.assertEqual(gw.remote_path("/living-room/api/volume", "GET"), "/api/volume")
        self.assertIsNone(gw.remote_path("/living-room/api/volume", "POST"))


class ThePhonePageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.page = (ROOT / "web" / "remote.html").read_text()
        self.code = (ROOT / "web" / "remote.js").read_text()

    def test_one_volume_key_on_the_bar_and_plus_and_minus_on_the_slider(self) -> None:
        dock = self.page[self.page.index('<div class="foot" id="foot">'):]
        dock = dock[:dock.index("</nav>")]
        self.assertIn('id="vol-key"', dock)
        self.assertNotIn('data-key="volume_up"', self.page)
        self.assertNotIn('data-key="volume_down"', self.page)
        pop = self.page[self.page.index('id="vol-pop"'):]
        pop = pop[:pop.index("</div>\n<div")]
        for part in ('id="vol-track"', 'role="slider"', 'id="vol-mute"', 'id="vol-more"', 'id="vol-less"'):
            self.assertIn(part, pop)
        self.assertNotIn("vol-more", dock)
        # Plus sits over the track and minus under it.
        self.assertLess(pop.index('id="vol-more"'), pop.index('id="vol-track"'))
        self.assertLess(pop.index('id="vol-track"'), pop.index('id="vol-less"'))

    def test_plus_and_minus_do_not_start_a_slide(self) -> None:
        self.assertIn("closest('#vol-mute, .vol-step')", self.code)
        self.assertIn("onPress($('#vol-more'), () => volNudge(1), true)", self.code)
        self.assertIn("onPress($('#vol-less'), () => volNudge(-1), true)", self.code)

    def test_the_levels_up_to_30_get_most_of_the_track(self) -> None:
        import json, re
        knots = json.loads(re.search(r"const VOL_CURVE = (\[\[.*?\]\]);", self.code).group(1).replace(" .", " 0."))
        self.assertEqual(knots[0], [0, 0])
        self.assertEqual(knots[-1], [100, 1])
        for a, b in zip(knots, knots[1:]):
            self.assertLess(a[0], b[0])
            self.assertLess(a[1], b[1])
        share = dict(map(tuple, knots))
        self.assertGreaterEqual(share[30], 0.7)

    def test_the_slider_sits_outside_the_glass(self) -> None:
        # A blurred panel is the box a fixed element is placed in, so a
        # slider inside the dock's glass would be cut off by it.
        main = self.page[self.page.index("<main"):self.page.index("</main>")]
        self.assertNotIn('id="vol-pop"', main)

    def test_the_slider_opens_when_the_finger_goes_down(self) -> None:
        self.assertIn("volKey.addEventListener('pointerdown'", self.code)
        self.assertIn("tapsOnDown.add(volKey)", self.code)

    def test_the_phone_sends_a_level_and_the_old_keys_where_there_is_none(self) -> None:
        self.assertIn("{type: 'volume', level}", self.code)
        self.assertIn("features().has('volume_level')", self.code)
        self.assertIn("key: 'volume_up'", self.code)


if __name__ == "__main__":
    unittest.main()
