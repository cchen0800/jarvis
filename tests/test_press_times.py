"""tools/press_times.py turns the record of presses into one row per kind of press."""
from __future__ import annotations

import unittest

from tools import press_times


class PressTimes(unittest.TestCase):
    def test_rows_are_slowest_first_and_skip_screens_and_old_rows(self) -> None:
        rows = [{"kind": "press", "t": 100, "room": "bedroom", "via": "wifi", "press": ["back"], "ms": ms}
                for ms in (1200, 1300, 1280, 1290)]
        rows += [{"kind": "press", "t": 100, "room": "bedroom", "via": "wifi", "press": ["up"], "ms": ms}
                 for ms in (80, 90, 70, 85)]
        rows += [{"kind": "screen", "t": 100, "room": "bedroom"},
                 {"kind": "press", "t": 1, "room": "bedroom", "via": "wifi", "press": ["back"], "ms": 99999}]
        out = press_times.table(rows, cut=50, least=4)
        self.assertEqual([r["press"] for r in out], ["back:", "up:"])
        self.assertEqual(out[0]["n"], 4)
        self.assertEqual(out[0]["median"], 1285)

    def test_a_kind_with_too_few_presses_is_left_out(self) -> None:
        rows = [{"kind": "press", "t": 100, "room": "living", "via": "web", "press": ["tv:off"], "ms": 3700}]
        self.assertEqual(press_times.table(rows, cut=0, least=4), [])


if __name__ == "__main__":
    unittest.main()
