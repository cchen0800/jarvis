"""The living room's idle rule puts up the screensaver Chris picked, not
"auto" (Smiski first). 2026-12-02: "I specifically chose a theme for the
living room and I don't like it when ... what I chose gets taken down"."""
import unittest
from pathlib import Path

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
        self.assertEqual(server._kept_standby(None, None), {"type": "standby"})
        self.assertNotIn('[{"type": "standby"}]', open(server.__file__).read())

    def test_the_rule_sends_the_kept_one(self):
        src = open(server.__file__).read()
        self.assertIn("standby=lambda: _living_actions([_living_kept_standby()], via=\"idle\")", src)



class NothingFallsBackToADefault(unittest.TestCase):
    """Chris, 2026-12-02: the theme anything falls back to is the phone's pick."""

    def read(self, path):
        return (Path(__file__).resolve().parent.parent / path).read_text()

    def test_no_auto_or_smiski_fallback_in_the_senders(self):
        self.assertNotIn("scene: 'auto'", self.read("web/remote.js"))
        self.assertNotIn("saver || 'auto'", self.read("web/remote.js"))
        self.assertNotIn("standby(scene='auto'", self.read("livingroom/browser.mjs"))

    def test_the_living_page_sleeps_on_his_pick(self):
        app = self.read("livingroom/public/app.js")
        self.assertIn('pick && pick !== "auto" ? sleepStage(pick, cycle, wallpaper) : sleepKept()', app)
        self.assertIn("function sleepStage(pick = kept.scene", app)

    def test_the_bedroom_page_remembers_his_pick(self):
        self.assertIn("lastPick() || {scene:'smiski'}", self.read("tvos/os.js"))


if __name__ == "__main__":
    unittest.main()
