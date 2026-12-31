"""The New Year countdown (homectl/newyear.py, tools/new_year.html).

Chris, 2026-12-31: "make sure its synced perfectly". The page, the strips,
the bulbs and the lamps never talk to each other: each works from the clock.
So the tests hold the sums together: the page's against Python's, and the
lamps' queued starts against the seconds."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from homectl import lampble, newyear, themebeats, themelights, wallshow

ROOT = Path(__file__).resolve().parents[1]
NEW_YEAR = datetime(2027, 1, 1).timestamp()
EVE = datetime(2026, 12, 31, 21, 0).timestamp()
LATE = round(newyear.PICTURE_LATE_S * 1000)


def starts(lines, last=None):
    """Every moment (ms) the PC starts a program, with the program's line."""
    out, load = [], None
    for line in lines:
        w = line.split()
        if w[0] == "load":
            load = line
        elif w[0] == "beat":
            at, every, until = map(int, w[1:])
            while at <= until and (last is None or at <= last):
                out.append((at, load))
                at += every
    return out


class TheClock(unittest.TestCase):
    def test_it_counts_to_the_next_midnight_and_stays_for_the_party(self):
        self.assertEqual(newyear.midnight(EVE), NEW_YEAR)
        self.assertEqual(newyear.midnight(NEW_YEAR - 0.001), NEW_YEAR)
        self.assertEqual(newyear.midnight(NEW_YEAR + 3600), NEW_YEAR)
        self.assertEqual(newyear.midnight(NEW_YEAR + 13 * 3600), datetime(2028, 1, 1).timestamp())

    def test_practice_is_the_last_20_seconds_again_every_minute(self):
        self.assertEqual(newyear.midnight(NEW_YEAR - 20, True), NEW_YEAR)
        self.assertEqual(newyear.midnight(NEW_YEAR + 39, True), NEW_YEAR)
        self.assertEqual(newyear.midnight(NEW_YEAR + 40, True), NEW_YEAR + 60)

    def test_the_practice_page_keeps_the_lights_times(self):
        text = (ROOT / "design" / "screensavers" / f"{newyear.PRACTICE}.html").read_text()
        self.assertIn(f"EVERY = {newyear.EVERY_S}, PARTY = PRACTICE ? {newyear.PARTY_PRACTICE_S} :", text)
        self.assertNotIn("{{", text)

    def test_a_dark_room_is_lit_only_near_midnight(self):
        self.assertTrue(newyear.dark_ok(newyear.ID, NEW_YEAR - 60))
        self.assertFalse(newyear.dark_ok(newyear.ID, NEW_YEAR + 7200))
        self.assertFalse(newyear.dark_ok(newyear.ID, NEW_YEAR - 9000))
        self.assertFalse(newyear.dark_ok("99-soft-knots", NEW_YEAR))


class TheLamps(unittest.TestCase):
    def test_the_lit_bulbs_are_the_count(self):
        """Read back from what the PC is told: at each second, how many bulbs hit."""
        for practice, frm, party in ((False, -60, 110), (True, -20, 40)):
            hits, t = {}, NEW_YEAR
            for side in range(2):
                for height in range(3):
                    own = newyear.script(practice, side, height)
                    dark = "load " + " ".join(newyear.lampprog.packets(newyear._programs(height, side)["dark"].steps(0.0)[0]))
                    runs = starts(own.lines(t + (-170 if not practice else -50), 0, True), (t + party) * 1000 - 1)
                    self.assertEqual([at for at, _ in runs], sorted({at for at, _ in runs}))
                    for at, load in runs:
                        if load != dark:
                            hits.setdefault(round(at / 1000 - t), set()).add((height, side))
                    for d in range(0, party, 10):
                        self.assertIn((height, side), hits[d])
            got = {d: len(hits.get(d, ())) for d in range(-60, 1)}
            for d in range(frm, 0):
                self.assertEqual(got[d], newyear.lit(d), d)
            want = {-60: 6, -51: 6, -50: 5, -40: 4, -30: 3, -20: 2, -11: 2, -10: 6, -7: 6, -6: 6, -5: 5, -4: 4, -3: 3,
                    -2: 2, -1: 1, 0: 6}
            self.assertEqual({d: got[d] for d in want if d >= frm}, {d: n for d, n in want.items() if d >= frm})
            self.assertEqual(hits[-1], {(2, 1)})

    def test_the_practice_counts_again_and_again(self):
        """Ten times, every bulb, with a second to load each program."""
        for side in range(2):
            for height in range(3):
                lines = newyear.script(True, side, height).lines(NEW_YEAR + 5, 0, True)
                runs = starts(lines, (NEW_YEAR + 541) * 1000)
                at = {a for a, _ in runs}
                for n in range(1, 10):
                    self.assertIn((NEW_YEAR + 60 * n) * 1000 + LATE, at)
                    self.assertIn((NEW_YEAR + 60 * n - 10) * 1000 + LATE, at)
                for (a, la), (b, lb) in zip(runs, runs[1:]):
                    if la != lb:
                        self.assertGreaterEqual(b - a, 1000)

    def test_the_next_program_has_time_to_load_before_its_start(self):
        """The sender loads after the last start of the part before."""
        runs = starts(newyear.script(False, 0, 0).lines(EVE, EVE, True), NEW_YEAR * 1000 + 600_000)
        for (a, la), (b, lb) in zip(runs, runs[1:]):
            if la != lb:
                self.assertGreaterEqual(b - a, 1000)

    def test_a_late_join_lands_on_the_seconds_too(self):
        for d in (-59.4, -31.7, -9.2, -1.6, 0.3, 77.7, 599.0, 4000.0):
            lines = newyear.script(False, 1, 1).lines(NEW_YEAR + d, 0, True)
            first = starts(lines, (NEW_YEAR + d + 30) * 1000)[0][0]
            self.assertGreaterEqual(first, (NEW_YEAR + d) * 1000 - 1)
            self.assertEqual(first % 1000, LATE)
            if d < 0:
                self.assertIn(round(NEW_YEAR * 1000) + LATE, [at for at, _ in starts(lines, (NEW_YEAR + 5) * 1000)])

    def test_the_lamps_hit_when_the_tv_shows_it_and_the_strip_does(self):
        """Chris, 2026-12-31: "lights are not synced". The strip waits lead_s
        for the TV's picture, and the lamps did not."""
        strips = json.loads((ROOT / "data" / "strips.json").read_text())["strips"]
        self.assertEqual({-lay["lead_s"] for lay in strips.values()}, {newyear.PICTURE_LATE_S})
        for side in range(2):
            for height in range(3):
                runs = starts(newyear.script(False, side, height).lines(NEW_YEAR - 90, 0, True), (NEW_YEAR + 60) * 1000)
                self.assertIn(round(NEW_YEAR * 1000) + 400, [at for at, _ in runs])
                self.assertEqual({at % 1000 for at, _ in runs}, {400})

    def test_the_pc_takes_every_line(self):
        text = (ROOT / "livingroom" / "lampble.mjs").read_text()
        most = int(re.search(r"lines\.length>(\d+)", text).group(1))
        self.assertLessEqual(lampble.MOST_LINES, most)
        rules = [r"(fast|then|still|read|quit)", r"colour \d{1,3} \d{1,3} \d{1,3}", r"beat \d{13} \d{1,8} \d{1,13}",
                 r"load( a3[0-9a-f]{4,36}){1,24}"]
        for practice in (False, True):
            for line in newyear.script(practice, 0, 2).lines(EVE, 0, True):
                self.assertTrue(any(re.fullmatch(r, line) for r in rules) and len(line) <= 1200, line)

    def test_a_long_script_goes_in_parts_and_a_new_theme_empties_the_queue(self):
        said = []

        class Way:
            def tell(self, bulbs=None, since=0):
                out = {}
                for addr, lines in (bulbs or {}).items():
                    said.append(lines)
                    out[addr] = {"alive": True, "out": [[len(said), "1 up"], [len(said), "2 loaded"], [len(said), "3 started"]]}
                return {"ok": True, "now": EVE * 1000, "born": 1, "seq": len(said), "bulbs": out}

        player = lampble.Player(Way(), EVE + 60, clock=lambda: EVE)
        player.add("a", "112233445566")
        part = newyear.script(True, 0, 0)
        player._run((part, {"a": 0.0}, EVE, None, {"a": part}, {"a": 0.0}))
        sent = [line for lines in said for line in lines if line != "fast"]
        self.assertTrue(all(len(lines) <= lampble.MOST_LINES for lines in said))
        self.assertEqual(sent, part.lines(EVE + lampble.LEAD_S, 0, True))
        self.assertIsNone(player.bulbs["a"]["beat"])        # a longer show never touches the script's ends
        said.clear()
        other = themebeats.bulbs("64-bounce")[(0, 0)]
        player._run((other.program, {"a": 0.0}, EVE, None, {"a": other.program}, {"a": 0.0}))
        self.assertEqual(said[0][0], "still")


class ThePage(unittest.TestCase):
    def test_the_pages_are_written_from_the_source(self):
        import runpy
        for tid, text in runpy.run_path(str(ROOT / "tools" / "new_year.py"))["pages"]().items():
            self.assertEqual((ROOT / "design" / "screensavers" / f"{tid}.html").read_text(), text, "run tools/new_year.py")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_strip_on_the_page_wears_the_lights_colours(self):
        text = (ROOT / "tools" / "new_year.html").read_text()
        sums = text[text.index("  const CALM ="):text.index("  window.NewYear")]
        places = [(y, d) for y in (0, 0.3, 0.5, 0.9, 1) for d in
                  (-300.2, -61, -60, -30.4, -10, -9.6, -1, -0.03, 0, 0.2, 0.6, 7.7, 10, 599.9, 600, 5000)]
        js = ("const TAU=Math.PI*2,PARTY=600,SALVO=10,clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));" + sums
              + f"console.log(JSON.stringify({json.dumps(places)}.map(([y,d])=>glow(y,d))))")
        got = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, timeout=20).stdout)
        for (y, d), page in zip(places, got):
            for a, b in zip(page, newyear.colour(y, d)):
                self.assertAlmostEqual(a, b, places=6, msg=f"y={y} d={d}")


class TheRoom(unittest.TestCase):
    def test_the_theme_paints_every_light_with_its_own_brightness(self):
        entry = themelights.themes()[newyear.ID]
        name = wallshow.theme_show(newyear.ID, entry["name"], entry["lights"])
        self.assertTrue(wallshow.SHOWS[name]["paint"].absolute)
        run = wallshow._Run.__new__(wallshow._Run)
        run.name, run.began = name, NEW_YEAR - 100
        self.assertEqual(max(run._colour(0.5, 0.5, 100.4, 0)), 1.0)         # midnight is full, when the TV shows it
        self.assertLess(max(run._colour(0.5, 0.5, 100.37, 0)), 0.02)         # the moment before is dark

    def test_the_network_bulbs_are_quick_for_two_minutes_only(self):
        self.assertEqual(newyear.bulb_gap(newyear.ID, NEW_YEAR), 0.5)
        self.assertEqual(newyear.bulb_gap(newyear.ID, NEW_YEAR + 90), 1.0)
        self.assertIsNone(newyear.bulb_gap("99-soft-knots", NEW_YEAR))


class ItShowsBeforeMidnight(unittest.TestCase):
    """Chris, 2026-12-31: "make sure for the last minute of 2026 this is showing"."""

    def setUp(self):
        self.did, self.now = [], NEW_YEAR - 240
        self.p3 = {"connected": True, "url": "https://www.netflix.com/watch/1", "ambient": {"sleeping": False}}
        self.tv = {"on": False, "input": None, "pc_input": "HW2"}

        def show():
            self.did.append("show")
            self.p3 = {"connected": True, "url": "http://127.0.0.1:18140/tv", "ambient": {"sleeping": True, "view": newyear.ID}}

        def tv_on():
            self.did.append("tv")
            self.tv = {"on": True, "input": "HW2", "pc_input": "HW2"}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in ("OFF_FILE", "LOG_FILE"):
            p = mock.patch.object(newyear, name, Path(tmp.name) / name)
            p.start()
            self.addCleanup(p.stop)
        self.keeper = newyear.Keeper(p3=lambda: self.p3, tv=lambda: self.tv, show=show, tv_on=tv_on,
                                     first=lambda: self.did.append("first"), clock=lambda: self.now)

    def test_a_dark_tv_and_a_film_both_give_way(self):
        self.keeper.look()
        self.assertEqual(self.did, ["first", "show", "tv"])
        self.assertTrue(self.keeper.look())
        self.assertEqual(self.did, ["first", "show", "tv"])        # nothing more once it shows

    def test_something_over_it_at_the_last_minute_is_put_right(self):
        self.keeper.look()
        self.now, self.tv = NEW_YEAR - 40, {"on": True, "input": "HW3", "pc_input": "HW2"}
        self.p3["ambient"]["sleeping"] = False
        self.did.clear()
        self.keeper.look()
        self.assertEqual(self.did, ["show", "tv"])
        self.assertTrue(self.keeper.look())

    def test_it_touches_nothing_before_or_after_or_when_told_off(self):
        for now in (EVE, NEW_YEAR - 241, NEW_YEAR, NEW_YEAR + 30):
            self.now = now
            self.assertIsNone(self.keeper.look())
        self.now = NEW_YEAR - 100
        newyear.OFF_FILE.touch()
        self.assertIsNone(self.keeper.look())
        self.assertEqual(self.did, [])

    def test_a_missing_lamp_is_linked_again_while_there_is_time(self):
        missing = [["Left lamp top"], [], ["Left lamp top"], []]
        self.keeper.lamps, self.keeper.relink = lambda: missing.pop(0), lambda: self.did.append("relink")
        for d in range(-240, 0, 5):
            self.now = NEW_YEAR + d
            self.keeper.look()
        self.assertEqual(self.did.count("relink"), 2)
        missing.append(["x"])
        self.keeper.linked_at, self.now = 0, NEW_YEAR - 74
        self.keeper.look()
        self.assertEqual(self.did.count("relink"), 2)       # never so near the last minute

    def test_a_dev_run_never_starts_it(self):
        with mock.patch.object(newyear.devmode, "ACTIVE", True), mock.patch.object(newyear.threading, "Thread") as thread:
            self.assertIsNone(newyear.start(p3=None, tv=None, show=None, tv_on=None, first=None))
            thread.assert_not_called()
        with mock.patch.object(newyear.devmode, "ACTIVE", False), mock.patch.object(newyear.threading, "Thread") as thread:
            newyear.start(p3=None, tv=None, show=None, tv_on=None, first=None)
            thread.assert_called_once()

    def test_a_read_that_fails_does_not_stop_it(self):
        def broken():
            raise OSError("no answer")
        self.keeper.p3 = self.keeper.tv = broken
        self.assertFalse(self.keeper.look())
        self.assertEqual(self.did, ["first", "show", "tv"])


if __name__ == "__main__":
    unittest.main()
