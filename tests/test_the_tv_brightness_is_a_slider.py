"""The phone sets each TV's brightness with a slider.

Chris, 2026-10-16: "add a TV brightness slider to the remote for both rooms".
Both TVs are Fire TVs, and both take a level over adb from 10 (the darkest
the backlight goes) to 255. The slider sits in the TV sheet, under the sleep
timer, and sends only its newest level.
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, firetv, livingtv
import server

WEB = Path(__file__).resolve().parent.parent / "web"


class TheBedroomTv(unittest.TestCase):
    def test_no_value_only_reads(self) -> None:
        with mock.patch.object(firetv, "brightness", return_value={"ok": True, "brightness": 168}) as level:
            out = server._tv_action({"action": "brightness"})
        level.assert_called_once_with(None)
        self.assertEqual(out["brightness"], 168)

    def test_a_level_is_set_and_wins_over_nights_saved_one(self) -> None:
        config.mutate_state(lambda s: s.update(tv_brightness_saved=168))
        with mock.patch.object(firetv, "brightness", return_value={"ok": True, "brightness": 40}) as level:
            server._tv_action({"action": "brightness", "value": 40})
        level.assert_called_once_with(40)
        self.assertNotIn("tv_brightness_saved", config.read_state())

    def test_a_bad_level_is_refused_before_the_tv(self) -> None:
        with mock.patch.object(firetv, "brightness") as level:
            for bad in ("bright", 300, -1, True, [5]):
                out = server._tv_action({"action": "brightness", "value": bad})
                self.assertFalse(out["ok"], bad)
        level.assert_not_called()


class TheLivingRoomTv(unittest.TestCase):
    def test_the_fake_tv_keeps_a_level_inside_the_range(self) -> None:
        self.assertEqual(livingtv.brightness(120)["brightness"], 120)
        self.assertEqual(livingtv.brightness()["brightness"], 120)
        self.assertEqual(livingtv.brightness(2)["brightness"], livingtv.BRIGHT_MIN)
        self.assertEqual(livingtv.brightness(999)["brightness"], 255)

    def test_the_route_reads_and_sets(self) -> None:
        with mock.patch.object(livingtv, "brightness", return_value={"ok": True, "brightness": 90}) as level:
            server._living_tv_action({"action": "brightness"})
            server._living_tv_action({"action": "brightness", "value": "90"})
        self.assertEqual(level.call_args_list, [mock.call(None), mock.call(90)])

    def test_a_bad_level_is_refused(self) -> None:
        with mock.patch.object(livingtv, "brightness") as level:
            out = server._living_tv_action({"action": "brightness", "value": "dim"})
        self.assertFalse(out["ok"])
        level.assert_not_called()

    def test_the_real_tv_answers_with_what_it_says_after(self) -> None:
        with mock.patch.object(livingtv, "_faked", return_value=False), \
                mock.patch.object(livingtv, "_adb", return_value="80\n") as adb:
            out = livingtv.brightness(80)
        self.assertEqual(out, {"ok": True, "brightness": 80})
        sent = adb.call_args.args[1]
        self.assertIn("settings put system screen_brightness 80", sent)

    def test_a_tv_that_does_not_answer_says_so(self) -> None:
        with mock.patch.object(livingtv, "_faked", return_value=False), \
                mock.patch.object(livingtv, "_adb", side_effect=livingtv.Unreachable("no answer")):
            out = livingtv.brightness()
        self.assertFalse(out["ok"])


class ThePhone(unittest.TestCase):
    def setUp(self) -> None:
        self.html = (WEB / "remote.html").read_text()
        self.js = (WEB / "remote.js").read_text()

    def test_the_slider_is_in_the_tv_sheet(self) -> None:
        sheet = self.html[self.html.index('<dialog id="tv-sheet"'):]
        sheet = sheet[:sheet.index("</dialog>")]
        self.assertIn('<input type="range" id="tv-bright" min="10" max="255"', sheet)

    def test_both_rooms_use_their_own_tv_route(self) -> None:
        self.assertIn("call(TV_PATH[r.key], {action: 'brightness', value: level}", self.js)
        self.assertIn("call(TV_PATH[r.key], {action: 'brightness'}", self.js)

    def test_the_sheet_reads_the_level_when_it_opens(self) -> None:
        opener = self.js[self.js.index("$('#power').addEventListener('click'"):]
        opener = opener[:opener.index("});")]
        self.assertIn("readBright();", opener)

    def test_only_the_newest_level_is_sent(self) -> None:
        send = self.js[self.js.index("async function sendBright()"):]
        send = send[:send.index("\n  }\n")]
        self.assertIn("if (tvBright.busy || tvBright.want === null) return;", send)


class OneNameOneFunction(unittest.TestCase):
    """On 2026-10-16 a second `_brightness_level` in server.py replaced the
    first, and spoken light levels broke. Python says nothing when that
    happens, so this does."""

    def test_no_file_defines_a_name_twice(self) -> None:
        import ast
        import collections
        root = Path(__file__).resolve().parent.parent
        for path in [root / "server.py", *sorted((root / "homectl").glob("*.py"))]:
            tree = ast.parse(path.read_text())
            names = collections.Counter(
                n.name for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
            self.assertEqual([k for k, v in names.items() if v > 1], [], path.name)


if __name__ == "__main__":
    unittest.main()
