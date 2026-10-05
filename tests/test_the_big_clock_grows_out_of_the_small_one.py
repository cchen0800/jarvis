"""The screensaver comes up and goes away as one move in two directions.

Chris, 2026-10-04: "a really nice, beautiful one when I hit the wake button
and get rid of the screensaver and vice versa". The clock is the hinge. The
home screen's small clock and the screensaver's big one are the same clock:
the big one grows out of the small one, and shrinks back onto it on a wake.
tvos/standby.js runs it for both rooms.

What must hold, and what these tests check in a real browser engine:

- the big clock starts and ends exactly on the small one, so no digit jumps
  when one takes over from the other;
- the home screen is never left with a part switched off, under the picture
  or after a wake;
- a press in the middle of either move turns it round from where it is;
- every part of a move starts at the same moment, held on its first frame
  until that frame is drawn, and no part waits with a delay (on the bedroom
  TV a part that started late lost its first frames and jumped);
- a page that says nothing about its home screen still gets a screensaver.
"""
import unittest
from pathlib import Path

from . import support  # noqa: F401
from tools import headless

PAGE = Path(__file__).parent / "fixtures/pages/standby-home.html"

# Every move jumps to its last frame, so a test does not wait a second and a
# half for a picture to dissolve.
FINISH = "moves().forEach(a=>a.finish());await wait(30);"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheClockIsTheHingeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = headless.Chrome(size=(1280, 720)).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)

    def open(self, query=""):
        self.chrome.goto(headless.file_url(PAGE) + query)

    def run_js(self, body):
        return self.chrome.evaluate("(async()=>{await ready;%s})()" % body)

    def assertSameBoxes(self, big, small):
        self.assertEqual(len(big), len(small))
        self.assertGreater(len(big), 3)
        for a, b in zip(big, small):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, delta=0.5)

    def test_the_home_clock_is_drawn_in_cells_of_one_width(self):
        self.open()
        got = self.run_js("return {text:$('#time').textContent,w:$$('#time .jsb-cell').map(n=>n.getBoundingClientRect().width)};")
        self.assertEqual(got["text"], "10:41")
        self.assertEqual(len(got["w"]), 4)
        # A 1 is as wide as a 0, so the clock keeps its width every minute.
        self.assertLess(max(got["w"]) - min(got["w"]), 0.01)

    def test_coming_up_the_big_clock_starts_on_the_small_one(self):
        self.open()
        # Read at once: the move holds on its first frame by itself.
        got = self.run_js("saver.show({scene:'aurora'});return look();")
        self.assertSameBoxes(got["big"], got["small"])
        self.assertEqual(got["digits"], "hidden", "the small digits step aside while the big ones stand in")
        self.assertEqual(got["veil"], 0, "the picture has not started to cover the home screen")

    def test_under_the_picture_the_home_screen_is_whole_again(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + "return look();")
        self.assertEqual(got["veil"], 1)
        self.assertEqual(got["top"], "none")
        self.assertEqual(got["digits"], "visible")
        self.assertEqual(got["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["parts"], [1, 1])
        self.assertEqual(got["moving"], 0, "nothing runs on once the picture is up")

    def test_a_wake_shrinks_the_clock_onto_the_small_one_and_leaves_nothing_behind(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + """saver.hide();
          const first=look();
          moves().forEach(a=>{a.pause();a.currentTime=a.effect.getComputedTiming().endTime;});await wait(30);
          const last=look();
          moves().forEach(a=>a.finish());await wait(1100);
          return {first,last,after:look()};""")
        first, last, after = got["first"], got["last"], got["after"]
        self.assertTrue(first["passes"], "the home screen takes presses from the first moment")
        self.assertEqual(first["digits"], "hidden")
        self.assertSameBoxes(last["big"], last["small"])
        self.assertTrue(after["saverHidden"])
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["tiles"], [1, 1, 1, 1])
        self.assertEqual(after["parts"], [1, 1])
        self.assertEqual(after["moving"], 0)
        # The focused app rose and landed lifted, as its own style has it.
        self.assertEqual(after["lifted"], "matrix(1.08, 0, 0, 1.08, 0, 0)")

    def test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot(self):
        self.open()
        got = self.run_js("""saver.show({scene:'aurora'});await wait(450);
          const before=look();saver.hide();const turned=look();
          await wait(120);const later=look();
          moves().forEach(a=>a.finish());await wait(1100);
          return {before,turned,later,after:look()};""")
        before, turned, later, after = got["before"], got["turned"], got["later"], got["after"]
        self.assertGreater(before["veil"], 0)
        self.assertLess(before["veil"], 1)
        self.assertAlmostEqual(turned["veil"], before["veil"], delta=0.02, msg="the picture does not jump at the turn")
        self.assertEqual(turned["top"], before["top"], "the clock does not jump at the turn")
        self.assertLess(later["veil"], turned["veil"], "and it is on its way out")
        self.assertTrue(after["saverHidden"])
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["tiles"], [1, 1, 1, 1])
        self.assertEqual(after["moving"], 0)

    def test_a_sleep_in_the_middle_of_a_wake_turns_round_too(self):
        self.open()
        got = self.run_js("saver.show({scene:'aurora'});" + FINISH + """saver.hide();await wait(200);
          const before=look();saver.show({scene:'aurora'});const turned=look();
          moves().forEach(a=>a.finish());await wait(1100);
          return {before,turned,after:look(),showing:saver.showing};""")
        before, turned, after = got["before"], got["turned"], got["after"]
        self.assertAlmostEqual(turned["veil"], before["veil"], delta=0.02)
        self.assertEqual(turned["top"], before["top"])
        self.assertFalse(turned["passes"], "it takes the screen back")
        self.assertTrue(got["showing"])
        self.assertFalse(after["saverHidden"], "the wake's own ending does not put it away")
        self.assertEqual(after["veil"], 1)
        self.assertEqual(after["top"], "none")
        self.assertEqual(after["digits"], "visible")
        self.assertEqual(after["moving"], 0)

    def test_every_part_of_a_move_starts_together(self):
        self.open()
        read = """({n:moves().length,
            states:[...new Set(moves().map(a=>a.playState))],
            starts:[...new Set(moves().map(a=>Math.round(a.startTime)))].length,
            delays:moves().filter(a=>a.effect.getTiming().delay).length,
            veil:Number(getComputedStyle($('.jsb-veil')).opacity),tiles:look().tiles})"""
        got = self.run_js("""saver.show({scene:'aurora'});const upHeld=%s;await wait(200);const upRunning=%s;
          moves().forEach(a=>a.finish());await wait(30);
          saver.hide();const awayHeld=%s;await wait(200);const awayRunning=%s;
          return {upHeld,upRunning,awayHeld,awayRunning};""" % (read, read, read, read))
        for way in ("up", "away"):
            held, running = got[way + "Held"], got[way + "Running"]
            self.assertGreater(held["n"], 8, way)
            self.assertEqual(held["states"], ["paused"], "%s: every part waits for the first frame" % way)
            self.assertEqual(held["delays"], 0, "%s: a part's wait is inside its frames, never a delay" % way)
            self.assertEqual(running["states"], ["running"], "%s: then all of them run" % way)
            self.assertEqual(running["starts"], 1, "%s: and they started at the same moment" % way)
        # Held, the picture is as it was: nothing shows before the move starts.
        self.assertEqual(got["upHeld"]["veil"], 0)
        self.assertEqual(got["upHeld"]["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["awayHeld"]["veil"], 1)
        self.assertEqual(got["awayHeld"]["tiles"], [0, 0, 0, 0])
        # The apps still rise one after another: the wait is in the frames.
        rising = got["awayRunning"]["tiles"]
        self.assertGreater(rising[0], rising[-1])

    def test_a_page_that_says_nothing_about_its_home_screen_still_works(self):
        self.open("?bare")
        got = self.run_js("""saver.show({scene:'aurora'});const first=look();""" + FINISH + """const up=look();
          saver.hide();moves().forEach(a=>a.finish());await wait(1100);return {first,up,after:look()};""")
        self.assertEqual(got["first"]["digits"], "visible", "no clock is asked to step aside")
        self.assertEqual(got["up"]["veil"], 1)
        self.assertEqual(got["up"]["top"], "none")
        self.assertTrue(got["after"]["saverHidden"])
        self.assertEqual(got["after"]["tiles"], [1, 1, 1, 1])
        self.assertEqual(got["after"]["moving"], 0)


if __name__ == "__main__":
    unittest.main()
