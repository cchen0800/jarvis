"""The living room's idle rule puts up the screensaver Chris picked, not
"auto" (Smiski first). 2026-12-02: "I specifically chose a theme for the
living room and I don't like it when ... what I chose gets taken down"."""
import unittest

from tests import support  # noqa: F401  dev profile before actuator imports
import server


class KeepsHisPick(unittest.TestCase):
    def test_the_tvs_own_pick_wins(self):
        got = server._kept_standby({"saver": "99-letter-clouds", "saverWallpaper": None},
                                   {"saver": "75-under-the-sky"})
        self.assertEqual(got, {"type": "standby", "scene": "99-letter-clouds"})

    def test_a_photo_pick_keeps_its_photo(self):
        got = server._kept_standby({"saver": "landscape", "saverWallpaper": "3c480674dc99290b"}, None)
        self.assertEqual(got, {"type": "standby", "scene": "landscape", "wallpaper": "3c480674dc99290b"})

    def test_a_p3_that_did_not_answer_uses_this_machines_pick(self):
        got = server._kept_standby(None, {"saver": "99-letter-clouds"})
        self.assertEqual(got, {"type": "standby", "scene": "99-letter-clouds"})

    def test_never_a_bare_standby(self):
        self.assertEqual(server._kept_standby(None, None), {"type": "standby", "scene": "auto"})
        self.assertNotIn('[{"type": "standby"}]', open(server.__file__).read())

    def test_the_rule_sends_the_kept_one(self):
        src = open(server.__file__).read()
        self.assertIn("standby=lambda: _living_actions([_living_kept_standby()], via=\"idle\")", src)


if __name__ == "__main__":
    unittest.main()
