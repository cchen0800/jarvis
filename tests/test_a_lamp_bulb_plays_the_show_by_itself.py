"""A lamp bulb plays a show as a small program inside the bulb.

Chris, 2026-10-12, after seven ways of feeding the six lamp bulbs colours
("jagged", "flickering kind of", "still looks kinda the same"), of the bulbs
playing a program by themselves: "it looks good".

What these hold. A show's row of colours becomes one loop the bulb can play,
at about the pace of his Speed bar, and it never flashes. Every bulb plays the
same loop from its own place in it, so the colour flows down a lamp, and a
bulb joins the loop anywhere with no jump. The living room PC gives each bulb
its program and starts it again at every round, because a bulb's own clock
drifts. A new speed goes on from the same place. A bulb he sets by hand
leaves the show on one plain colour. When the show ends each bulb gets a
plain colour that ends its program. And when the PC is away, the bulbs are
fed over Matter the old way.

No test here has a radio or a PC: a pretend PC stands in for both.
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import cloud, config, lampble, lampprog, lan, lights, strip, wallshow

LIVING = config.LIVING_ROOM
OCEAN = [(10, 50, 200), (20, 120, 255), (30, 200, 240), (120, 240, 220)]
TOP, MID = "Left lamp top", "Left lamp middle"
TOP_ID, MID_ID = "1B:EA:68:EE:8F:18:90:C4", "88:B4:E0:72:A1:5B:58:8C"
TOP_AT, MID_AT = "68EE8F1890C6", "E072A15B588E"


def stops(show: str) -> list:
    return [tuple(int(code[i:i + 2], 16) for i in (0, 2, 4)) for code in wallshow.SHOWS[show]["codes"]]


def loop_wanted(show: str, speed: float) -> float:
    return 2 * wallshow.PASS_S / (wallshow.SPAN * speed * wallshow.SHOWS[show]["pace"])


def bands(show: str = "northern") -> list:
    """A show of bands: a pair of plain colours for each height, top first."""
    return [[tuple(int(code[i:i + 2], 16) for i in (0, 2, 4)) for code in band] for band in wallshow.SHOWS[show]["bands"]]


class TheProgramTests(unittest.TestCase):
    """homectl/lampprog.py: a row of colours as a loop the bulb plays."""

    def test_a_plain_colour_number_and_a_program_level_are_two_scales(self) -> None:
        self.assertEqual([lampprog.level(p) for p in (0, 64, 128, 255)], [0, 24, 63, 255])
        self.assertEqual([lampprog.plain(v) for v in (0, 24, 63, 255)], [0, 64, 128, 255])
        self.assertEqual(sorted(lampprog.level(p) for p in range(256)), [lampprog.level(p) for p in range(256)])
        for p in range(0, 256, 5):
            self.assertLessEqual(abs(lampprog.plain(lampprog.level(p)) - p), 2, p)

    def test_the_speeds_are_the_ones_the_camera_measured(self) -> None:
        tick = lampprog.TICK_S
        self.assertAlmostEqual(tick, 0.02706)
        self.assertAlmostEqual(lampprog.per_level(0xe9), tick)
        self.assertAlmostEqual(lampprog.per_level(0xe8), 2 * tick)
        self.assertAlmostEqual(lampprog.per_level(0xe7), 3 * tick)
        self.assertAlmostEqual(lampprog.per_level(0xea), tick / 2)
        self.assertAlmostEqual(lampprog.per_level(0xeb), tick / 3)

    def test_a_loop_takes_the_ticks_the_camera_counted(self) -> None:
        """Loops on green that the camera timed on the real bulbs on
        2026-10-12, and the 12 step ocean loop, in ticks of 27.06 ms."""
        def loop(*steps):
            program = lampprog.Program(tuple((0, g, 255) if isinstance(g, int) else g for _, g in steps),
                                       tuple(sp for sp, _ in steps))
            return sum(program.ways()) / lampprog.TICK_S

        for steps, counted in ((((0xe9, 20), (0xe9, 100)), 164.0),
                               (((0xe9, 20), (0xe9, 70), (0xe9, 100), (0xe9, 70)), 168.0),
                               (((0xea, 20), (0xea, 180)), 164.0),
                               (((0xeb, 20), (0xeb, 236)), 148.0),
                               (((0xec, 20), (0xec, 128)), 58.0),
                               (((0xe8, 20), (0xe8, 80)), 246.0),
                               (((0xe8, 20), (0xe8, 60), (0xe8, 80), (0xe8, 60)), 252.0),
                               (((0xe7, 20), (0xe7, 50), (0xe7, 60), (0xe7, 50)), 256.0),
                               (((0xe6, 20), (0xe6, 50)), 249.8),
                               (((0xe8, 20), (0xea, 50), (0xea, 150), (0xe8, 50)), 229.9)):
            self.assertAlmostEqual(loop(*steps), counted, delta=0.25, msg=steps)
        up = [(5, 24, 255), (5, 45, 255), (13, 100, 255), (13, 226, 255), (42, 255, 255), (62, 255, 235), (62, 255, 207)]
        speeds = [0xe9, 0xe9, 0xea, 0xea, 0xea, 0xe9, 0xe9, 0xea, 0xea, 0xea, 0xe9, 0xe9]
        self.assertAlmostEqual(loop(*zip(speeds, up + up[-2:0:-1])), 407.8, delta=0.25)

    def test_every_show_becomes_a_loop_at_every_speed(self) -> None:
        """Up to 4x a bulb plays the loop he asked for. Above it (the bar goes
        to 10x since 2026-10-14) some shows reach the bulb's fastest first:
        the loop then stops getting shorter, and never gets longer. The rest
        of the room follows the loop the bulb really plays (_Run._scored)."""
        for show, spec in wallshow.SHOWS.items():
            if spec["bands"]:
                continue            # a program for each band: the tests below
            last = None
            for speed in (wallshow.SPEED_MIN, 1.0, 4.0, 6.0, wallshow.SPEED_MAX):
                want = loop_wanted(show, speed)
                program = lampprog.compile_show(stops(show), want)
                self.assertLessEqual(len(program.points), lampprog.MOST_STEPS - 1, "one step is kept free")
                if speed <= 4.0:
                    self.assertLess(abs(program.loop_s - want) / want, 0.25, (show, speed, program.loop_s))
                if last is not None:
                    self.assertLessEqual(program.loop_s, last * 1.05, (show, speed, "faster is never slower"))
                last = program.loop_s
                self.assertTrue(all(s <= lampprog.FASTEST for s in program.speeds), (show, speed))
                self.assertEqual(program.points[0], lampprog.levels(lampprog._full(stops(show)[0])))

    def test_a_show_of_bands_has_a_program_for_each_band_and_all_take_the_same_time(self) -> None:
        """Northern lights: each bulb height swings between its own two
        colours. Bulbs that play different programs stay in step only when
        every loop takes the same time, tick for tick."""
        for speed in (wallshow.SPEED_MIN, 0.5, 1.0, 1.7, 2.5, 3.3, wallshow.SPEED_MAX):
            want = loop_wanted("northern", speed)
            each = lampprog.compile_bands(bands(), want)
            self.assertEqual(len(each), 3)
            self.assertEqual(len({tuple(p.ways()) for p in each}), 1, "every way of every band takes the same ticks")
            self.assertEqual(len({p.loop_ms for p in each}), 1)
            self.assertEqual(len({p.speeds for p in each}), 1)
            self.assertLess(abs(each[0].loop_s - want) / want, 0.1, (speed, each[0].loop_s))
            for program in each:
                self.assertLessEqual(len(program.points), lampprog.MOST_STEPS - 1, "one step is kept free")
                self.assertTrue(all(s <= lampprog.FASTEST for s in program.speeds), speed)

    def test_a_band_keeps_its_two_colours_at_full_strength(self) -> None:
        """A band that swings further than the others is pulled back a
        little, along its own line. It starts on its first colour, turns
        near its second one, and never dims on the way."""
        each = lampprog.compile_bands(bands(), 10.0)
        for (first, second), program in zip(bands(), each):
            n = len(program.points)
            self.assertEqual(program.points[0], lampprog.levels(lampprog._full(first)))
            far_end = lampprog.plains(program.points[n // 2])
            self.assertLessEqual(max(abs(a - b) for a, b in zip(far_end, lampprog._full(second))), 6, (second, far_end))
            self.assertTrue(all(max(point) == 255 for point in program.points), "one brightness")
            for k in range(1, n // 2):
                self.assertEqual(program.points[k], program.points[n - k], "back the way it came")
        with self.assertRaises(ValueError):
            lampprog.compile_bands([[(255, 0, 0), (255, 0, 0)]], 10.0)

    def test_a_band_moves_in_small_steps_and_eases_into_its_turns(self) -> None:
        """At the top of his Speed bar a band moves two levels in a tick at
        the most. When the loop needs two speeds, the slower one is at the
        two turns of the swing."""
        program = lampprog.compile_bands(bands(), loop_wanted("northern", 4.0))[0]
        last = program.at(0.0)
        for k in range(1, int(program.loop_s / lampprog.TICK_S) + 3):
            now = program.at(k * lampprog.TICK_S)
            self.assertLessEqual(max(abs(a - b) for a, b in zip(now, last)), 2.01, k)
            last = now
        n = len(program.speeds)
        self.assertEqual(len(set(program.speeds)), 2, program.speeds)
        slow = min(program.speeds)
        self.assertEqual((program.speeds[0], program.speeds[n - 1]), (slow, slow), "the turn at the first colour")
        self.assertEqual((program.speeds[n // 2 - 1], program.speeds[n // 2]), (slow, slow), "the turn at the second colour")
        self.assertEqual(program.speeds[: n // 2], program.speeds[n // 2:][::-1], "out and back alike")
        self.assertGreater(max(program.speeds), slow)

    def test_a_band_program_keeps_its_time_at_every_pace(self) -> None:
        """From a level every few seconds to several levels in a tick."""
        for want in (240.0, 60.0, 20.0, 9.0, 6.0, 4.0, 3.0):
            each = lampprog.compile_bands(bands(), want)
            self.assertEqual(len({p.loop_ms for p in each}), 1, want)
            self.assertLess(abs(each[0].loop_s - want) / want, 0.12, (want, each[0].loop_s))
        quickest = lampprog.compile_bands(bands(), 0.5)[0]
        self.assertEqual(set(quickest.speeds), {lampprog.FASTEST}, "never quicker than the quickest fade")

    def test_a_new_speed_keeps_every_band_at_the_same_place(self) -> None:
        slow, quick = lampprog.compile_bands(bands(), 38.0), lampprog.compile_bands(bands(), 9.5)
        for a, b in zip(slow, quick):
            self.assertEqual(a.points, b.points, "the same path at every speed")
        for k in range(50):
            s = k * slow[0].loop_s / 50
            there = quick[0].when(*slow[0].place(s))        # the first band keeps the time for all three
            for a, b in zip(slow, quick):
                self.assertLessEqual(max(abs(x - y) for x, y in zip(a.at(s), b.at(there))), 0.01, k)

    def test_the_loop_goes_down_the_row_and_comes_back_the_same_way(self) -> None:
        program = lampprog.compile_show(OCEAN, 10.0)
        n = len(program.points)
        self.assertEqual(n % 2, 0)
        for k in range(1, n // 2):
            self.assertEqual(program.points[k], program.points[n - k])
        self.assertEqual(program.points[n // 2], lampprog.levels(lampprog._full(OCEAN[-1])), "the far end of the row")

    def test_nothing_in_the_loop_jumps(self) -> None:
        """Each channel moves at most a few levels in the time of one tick,
        all the way round, and across the seam."""
        for show in ("ocean", "sunset", "candle"):
            program = lampprog.compile_show(stops(show), loop_wanted(show, 4.0))
            most = max(lampprog.TICK_S / lampprog.per_level(s) for s in program.speeds)
            last = program.at(0.0)
            steps = int(program.loop_s / lampprog.TICK_S) + 2
            for k in range(1, steps + 1):
                now = program.at(k * lampprog.TICK_S)
                self.assertLessEqual(max(abs(a - b) for a, b in zip(now, last)), most + 0.01, (show, k))
                last = now

    def test_a_bulb_joins_the_loop_anywhere_with_no_jump(self) -> None:
        program = lampprog.compile_show(OCEAN, 10.0)
        for k in range(200):
            s = k * program.loop_s / 200
            steps, cut = program.steps(s)
            self.assertLessEqual(len(steps), lampprog.MOST_STEPS)
            late = (cut - s + program.loop_s / 2) % program.loop_s - program.loop_s / 2
            self.assertTrue(-0.0001 < late < 0.3, "the bulb starts a moment later, never earlier")
            first = steps[0][3]
            self.assertLessEqual(max(abs(a - b) for a, b in zip(first, program.at(cut))), 1.0, s)
            # The same loop from there on: the same colours in the same order.
            # The same loop from there on, up to the loop's first colour:
            # the same colours at the same moments.
            again = lampprog.Program(tuple(st[3] for st in steps), tuple(st[0] for st in steps))
            left = (program.loop_s - cut) % program.loop_s
            for part in (0.1, 0.5, 0.95):
                ahead = left * part
                self.assertLessEqual(max(abs(a - b) for a, b in zip(again.at(ahead), program.at(cut + ahead))), 1.01, (s, ahead))
            # It has the cut as one step more, so it is the longer loop and must not go on.
            self.assertGreaterEqual(again.loop_s, program.loop_s - 0.002)

    def test_a_place_in_the_loop_has_a_moment_and_the_moment_has_that_colour(self) -> None:
        """The bulb waits a few ticks at each end of a way. So a colour has
        more than one moment, and the place gives back the first."""
        program = lampprog.compile_show(OCEAN, 10.0)
        for k in range(100):
            s = k * program.loop_s / 100
            there = program.when(*program.place(s))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(program.at(there), program.at(s))), 0.01)
            self.assertTrue(-0.002 <= s - there <= 4 * lampprog.TICK_S, (s, there))

    def test_a_new_speed_goes_on_from_the_same_colour(self) -> None:
        slow, quick = lampprog.compile_show(OCEAN, 38.0), lampprog.compile_show(OCEAN, 9.5)
        self.assertEqual(slow.points, quick.points, "the same path at every speed")
        for k in range(50):
            s = k * slow.loop_s / 50
            there = quick.when(*slow.place(s))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(slow.at(s), quick.at(there))), 0.01)

    def test_a_program_is_packets_the_bulb_takes(self) -> None:
        steps, _ = lampprog.compile_show(OCEAN, 10.0).steps(3.3)
        packets = [bytes.fromhex(p) for p in lampprog.packets(steps)]
        self.assertTrue(all(p[0] == 0xa3 and len(p) <= 19 for p in packets))
        self.assertEqual([p[1] for p in packets], list(range(len(packets) - 1)) + [0xff])
        data = b"".join(p[2:] for p in packets)
        self.assertEqual(data[:3], bytes([0x01, len(packets), 0x01]), "01, the packet count, and this bulb's 01")
        self.assertEqual(data[3:], lampprog.blob(steps))
        self.assertEqual(data[3], 0x93)
        self.assertEqual(data[4], len(steps))

    def test_a_program_that_would_flash_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            lampprog.blob([(0xff, 255, 0, (255, 0, 0)), (0xff, 255, 0, (0, 0, 255))])
        with self.assertRaises(ValueError):
            lampprog.Program(((255, 0, 0), (0, 0, 255)), (0xf3, 0xe9))
        with self.assertRaises(ValueError):
            lampprog.check(lampprog.blob([(0xe9, 255, 0, (255, 0, 0)), (0xe9, 255, 0, (0, 0, 255))])[:-3])


class PretendPC:
    """Stands in for the living room PC and the bulbs' senders on it: keeps
    every line a bulb was told, and prints what a real sender prints."""

    def __init__(self, ahead: float = 0.0) -> None:
        self.ahead = ahead              # how far the PC's clock is ahead of this machine's
        self.told: list[tuple[str, str]] = []
        self.rows: dict[str, list] = {}
        self.alive: dict[str, bool] = {}
        self.seq, self.born = 0, 111
        self.deaf: set[str] = set()     # bulbs no link reaches
        self.dull: set[str] = set()     # bulbs that never say they have the program
        self.slow: dict[str, float] = {}        # a bulb, and the seconds its link takes
        self.heavy: dict[str, float] = {}       # a bulb, and the seconds it takes to say it has a program
        self.later: list[tuple[float, str, str]] = []   # (when, bulb, what its sender prints then)
        self.away = False
        self.lock = threading.Lock()

    def say(self, addr: str, text: str) -> None:
        wait = self.heavy.get(addr, 0.0) if text.split()[0] in ("loaded", "started") else 0.0
        if text.startswith("up ") and addr in self.slow:
            wait = self.slow[addr]
        if wait > 0:
            self.later.append((time.time() + wait, addr, text))
            return
        self.seq += 1
        self.rows.setdefault(addr, []).append([self.seq, "%d %s" % ((time.time() + self.ahead) * 1000, text)])

    def tell(self, bulbs=None, since=0):
        with self.lock:
            if self.away:
                return None
            due = [row for row in self.later if row[0] <= time.time()]
            self.later = [row for row in self.later if row[0] > time.time()]
            for _, addr, text in due:
                self.seq += 1
                self.rows.setdefault(addr, []).append([self.seq, "%d %s" % ((time.time() + self.ahead) * 1000, text)])
            for addr, lines in (bulbs or {}).items():
                for line in lines:
                    self.told.append((addr, line))
                    word = line.split()[0]
                    if not self.alive.get(addr):
                        if word in ("quit", "still"):
                            continue
                        self.alive[addr] = True
                        self.say(addr, "gone" if addr in self.deaf else "up turn=15.0")
                        if addr in self.deaf:
                            self.alive[addr] = False
                            self.say(addr, "exit 2")
                            continue
                    if word == "load":
                        self.say(addr, "load-failed tries=5" if addr in self.dull else "loaded tries=1")
                    elif word == "beat" and addr in self.dull:
                        self.say(addr, "beat-refused no program")
                    elif word == "beat":
                        self.say(addr, "started at=%s late=1.2 n=1" % line.split()[1])
                    elif word in ("colour", "white", "still"):
                        self.say(addr, word + " sent")
                    elif word == "quit":
                        self.alive[addr] = False
                        self.say(addr, "end")
            return {"ok": True, "now": (time.time() + self.ahead) * 1000, "born": self.born, "seq": self.seq,
                    "bulbs": {a: {"alive": self.alive.get(a, False), "out": [r for r in rows if r[0] > since]}
                              for a, rows in self.rows.items()}}

    def said_to(self, addr: str, word: str) -> list[str]:
        return [line for a, line in self.told if a == addr and line.split()[0] == word]


def wait_for(ready, seconds: float = 3.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if ready():
            return True
        time.sleep(0.02)
    return False


class ThePlayerTests(unittest.TestCase):
    """homectl/lampble.py: the bulbs of one show, held on the living room PC."""

    def setUp(self) -> None:
        self.pc = PretendPC(ahead=7.5)
        self.lost, self.taken = [], []
        self.player = lampble.Player(self.pc, time.time() + 600, on_lost=self.lost.append, on_taken=self.taken.append)
        self.addCleanup(self.player.stop)
        self.program = lampprog.compile_show(OCEAN, 10.0)

    def test_a_bulbs_address_is_its_govee_id_plus_two(self) -> None:
        self.assertEqual(lampble.address(TOP_ID), TOP_AT)
        self.assertEqual(lampble.address(MID_ID), MID_AT)
        self.assertEqual(lampble.address("EB:19:D4:05:92:C7:FE:68"), "D40592C7FE6A")
        self.assertIsNone(lampble.address("M"))
        self.assertIsNone(lampble.address(None))

    def test_each_bulb_is_linked_given_the_program_and_started(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        began = time.time()
        self.player.play(self.program, {TOP: 0.0, MID: 8.9}, began)
        self.assertTrue(wait_for(lambda: self.player.playing() == sorted([TOP, MID])), self.pc.told)
        for addr in (TOP_AT, MID_AT):
            words = [line.split()[0] for a, line in self.pc.told if a == addr]
            self.assertEqual(words, ["fast", "load", "beat", "then", "load", "beat"])
        self.assertEqual((self.lost, self.taken), ([], []))

    def test_one_lost_request_at_a_new_speed_is_sent_again(self) -> None:
        """2026-10-21 audit: the bulbs were marked "told" before the request
        went, and a lost one left them "told" for good. No later speed, show
        or extend reached them. Now they go back and are told again."""
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 8.9}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == sorted([TOP, MID])), self.pc.told)
        real, dropped = self.pc.tell, []

        def lose_the_first_load(bulbs=None, since=0):
            if not dropped and any(l.startswith("load") for ls in (bulbs or {}).values() for l in ls):
                dropped.append(bulbs)
                return None
            return real(bulbs, since)
        self.pc.tell = lose_the_first_load
        faster = lampprog.compile_show(OCEAN, 30.0)
        self.player.play(faster, {TOP: 0.0, MID: 8.9}, time.time(), at=time.time() + 1.2)
        self.assertTrue(wait_for(lambda: dropped and all(len(self.pc.said_to(a, "load")) == 2 for a in (TOP_AT, MID_AT)), 6.0),
                        "the new program never reached the bulbs")
        self.assertTrue(wait_for(lambda: self.player.playing() == sorted([TOP, MID]), 6.0),
                        {n: b["state"] for n, b in self.player.bulbs.items()})

    def test_a_bulb_linked_before_the_show_gets_its_program_at_once(self) -> None:
        """wallshow.ready links a bulb while the phone shows the shows. A
        show that starts after finds the link up and does not wait for it."""
        self.pc.slow[TOP_AT] = 1.0
        self.pc.tell({TOP_AT: ["fast"]})        # what wallshow.ready sends
        self.assertTrue(wait_for(lambda: any("up" in r[1] for r in self.pc.tell().get("bulbs", {}).get(TOP_AT, {}).get("out", [])), 2.0))
        self.player.add(TOP, TOP_AT)
        began = time.time()
        self.player.play(self.program, {TOP: 0.0}, began)
        self.assertTrue(wait_for(lambda: self.pc.said_to(TOP_AT, "load"), 0.6), "no wait for a link that is up")
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]), self.pc.told)

    def test_a_bulb_can_have_a_program_of_its_own(self) -> None:
        """A show whose colours stay at their own height: the top bulb and
        the middle bulb play two programs that take the same time."""
        top, mid, _ = lampprog.compile_bands(bands(), 10.0)
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(top, {TOP: 0.0, MID: 0.0}, time.time(), each={TOP: top, MID: mid})
        self.assertTrue(wait_for(lambda: self.player.playing() == sorted([TOP, MID])), self.pc.told)
        for addr, program in ((TOP_AT, top), (MID_AT, mid)):
            whole = "load " + " ".join(lampprog.packets(program.steps(0.0)[0]))
            self.assertEqual(self.pc.said_to(addr, "load")[-1], whole)
            self.assertEqual(int(self.pc.said_to(addr, "beat")[-1].split()[2]), top.loop_ms)
        self.assertNotEqual(self.pc.said_to(TOP_AT, "load")[-1], self.pc.said_to(MID_AT, "load")[-1])

    def test_a_second_ask_while_a_bulb_still_links_does_not_give_the_bulb_up(self) -> None:
        """2026-10-13: a show was tapped twice, five seconds apart. Five of
        the six bulbs had no link yet, and all five were sent back to the
        Matter feed for the whole show. A second tap, another show or a move
        of the Speed bar is a new ask, not the end of the wait."""
        self.pc.slow[MID_AT] = 0.9
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]), self.pc.told)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == sorted([TOP, MID])), self.pc.told)
        self.assertEqual(self.lost, [])
        self.assertEqual(self.pc.said_to(MID_AT, "fast"), ["fast"], "it is linked once")

    def test_a_slow_link_is_waited_for(self) -> None:
        """Six links made at once took 1.8 to 9.9 seconds on 2026-10-13, and
        that evening one took a moment more than 10, the limit then. Its bulb
        was fed the jagged way for the whole show. A bulb no link reaches
        says "gone" by itself, so the limit is only for a sender that says
        nothing at all."""
        self.assertGreaterEqual(lampble.LINK_WAIT_S, 2 * 10.3)

    def test_a_bulb_whose_link_never_comes_is_still_given_up(self) -> None:
        self.pc.slow[MID_AT] = 60.0
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        with mock.patch.object(lampble, "LINK_WAIT_S", 0.6):
            self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
            self.assertTrue(wait_for(lambda: self.lost == [MID]), self.pc.told)
        self.assertEqual(self.player.playing(), [TOP])

    def test_a_new_program_reaches_a_bulb_that_still_takes_the_one_before(self) -> None:
        """He taps a show and another one a moment later. A bulb that has
        been sent the first program and has not said so yet must not be left
        on it."""
        self.pc.heavy[TOP_AT] = 0.7
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "load")) == 2), self.pc.told)
        other = lampprog.compile_show(OCEAN, 5.0)
        self.assertNotEqual(other.loop_ms, self.program.loop_ms)
        self.player.play(other, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: int(self.pc.said_to(TOP_AT, "beat")[-1].split()[2]) == other.loop_ms, 4.0), self.pc.told)
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]))
        self.assertEqual(self.lost, [])

    def test_the_start_is_a_moment_on_the_pcs_clock_and_it_comes_again_every_round(self) -> None:
        self.player.add(TOP, TOP_AT)
        began = time.time()
        self.player.play(self.program, {TOP: 0.0}, began)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 2))
        _, at, every, _ = self.pc.said_to(TOP_AT, "beat")[0].split()
        ours = int(at) / 1000 - self.pc.ahead
        self.assertTrue(0.3 < ours - began < lampble.LEAD_S + 1.5, ours - began)
        self.assertEqual(int(every), 0, "the loop written from the middle is started once")
        _, again, every, until = self.pc.said_to(TOP_AT, "beat")[1].split()
        self.assertEqual(int(every), self.program.loop_ms, "again at every round: a bulb's own clock drifts")
        self.assertAlmostEqual(int(until) / 1000 - self.pc.ahead, self.player.until, delta=0.2)
        # The second start is the moment the bulb comes to the loop's first
        # colour. The bulb began on the next whole level, so it is there
        # sooner than the plan, by less than the time one level takes.
        there = (ours - began) + (int(again) - int(at)) / 1000
        early = -there % self.program.loop_s
        self.assertLess(early, max(lampprog.per_level(sp) for sp in self.program.speeds) + 0.11, there)

    def test_a_bulb_joins_with_the_loop_from_its_colour_and_then_gets_the_loop_itself(self) -> None:
        program = self.program
        lines = lampble.Player._lines(program, 3.3, 1000.0, 5000.0)
        self.assertEqual([line.split()[0] for line in lines], ["load", "beat", "then", "load", "beat"])

        def steps(line):
            data = b"".join(bytes.fromhex(p)[2:] for p in line.split()[1:])[3:]
            return [(data[2 + 8 * i + 1], tuple(data[2 + 8 * i + 5: 2 + 8 * i + 8])) for i in range(data[1])]

        first, whole = steps(lines[0]), steps(lines[3])
        self.assertEqual(len(first), len(program.points) + 1)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(first[0][1], program.at(3.3))), 1.5)
        self.assertEqual([c for _, c in whole], list(program.points))
        self.assertEqual([sp for sp, _ in whole], list(program.speeds))
        one, two = int(lines[1].split()[1]) / 1000, int(lines[4].split()[1]) / 1000
        self.assertEqual(one, 1000.0, "the bulb starts at the moment asked for: one that waits moves on and jumps back")
        _, cut = program.steps(3.3)
        self.assertTrue(0 <= cut - 3.3 < 0.2, cut)
        self.assertAlmostEqual(two - one, program.loop_s - cut, delta=0.003)
        self.assertEqual(lines[4].split()[2:], [str(program.loop_ms), "5000000"])
        # A bulb at the loop's first colour needs the loop only.
        self.assertEqual([line.split()[0] for line in lampble.Player._lines(program, 0.0, 1000.0, 5000.0)], ["load", "beat"])
        # A bulb that is about to come to the first colour plays one more round of the first loop.
        late = lampble.Player._lines(program, program.loop_s - 0.4, 1000.0, 5000.0)
        self.assertGreater(int(late[4].split()[1]) / 1000 - int(late[1].split()[1]) / 1000, program.loop_s)

    def test_a_show_that_goes_on_tells_each_bulb_its_new_end_with_the_same_starts(self) -> None:
        """2026-10-15: a screensaver's show is extended a minute at a time.
        The bulbs kept their first end, stopped starting, and two minutes
        later each sender let its bulb go."""
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 2 and self.player.playing() == [TOP]))
        _, first, every, until = self.pc.said_to(TOP_AT, "beat")[1].split()
        self.player.extend(self.player.until + 300)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 3))
        _, first2, every2, until2 = self.pc.said_to(TOP_AT, "beat")[2].split()
        self.assertEqual((first2, every2), (first, every), "the same starts, so nothing jumps")
        self.assertAlmostEqual((int(until2) - int(until)) / 1000, 300, delta=0.5)
        self.assertEqual([w for w in (line.split()[0] for a, line in self.pc.told if a == TOP_AT)].count("load"), 2,
                         "no new program: only the end moved")

    def test_an_end_that_is_not_later_tells_nothing(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]))
        told = len(self.pc.told)
        self.player.extend(self.player.until - 5)
        time.sleep(lampble.POLL_S + 0.3)
        self.assertEqual([line for a, line in self.pc.told[told:] if line.startswith("beat")], [])

    def test_a_bulb_starts_on_the_colour_of_its_place_in_the_loop(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        began = time.time()
        self.player.play(self.program, {TOP: 0.0, MID: 8.9}, began)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(MID_AT, "beat")) == 2))
        for addr, moment in ((TOP_AT, 0.0), (MID_AT, 8.9)):
            packets = [bytes.fromhex(p) for p in self.pc.said_to(addr, "load")[0].split()[1:]]
            data = b"".join(p[2:] for p in packets)[3:]
            first = tuple(data[2 + 5: 2 + 8])
            start = int(self.pc.said_to(addr, "beat")[0].split()[1]) / 1000 - self.pc.ahead
            want = self.program.at(moment + start - began)
            self.assertLessEqual(max(abs(a - b) for a, b in zip(first, want)), 1.5, (addr, first, want))

    def test_a_start_the_show_asked_for_is_kept(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]))
        quick = lampprog.compile_show(OCEAN, 5.0)
        at = time.time() + 1.2
        self.player.play(quick, {TOP: 2.0}, at, at=at)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4))
        self.assertEqual(self.pc.said_to(TOP_AT, "fast"), ["fast"], "the link is kept: no new one")
        asked = int(self.pc.said_to(TOP_AT, "beat")[2].split()[1]) / 1000 - self.pc.ahead
        self.assertTrue(-0.001 <= asked - at < 0.2, asked - at)
        self.assertEqual(int(self.pc.said_to(TOP_AT, "beat")[3].split()[2]), quick.loop_ms)

    def test_a_bulb_no_link_reaches_is_handed_back_to_the_show(self) -> None:
        self.pc.deaf.add(MID_AT)
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: self.lost == [MID] and self.player.playing() == [TOP], 6.0), (self.lost, self.pc.told))
        self.assertEqual(self.pc.said_to(MID_AT, "load"), [], "no program for a bulb that is not there")

    def test_a_bulb_that_never_takes_its_program_is_handed_back_and_let_go(self) -> None:
        self.pc.dull.add(MID_AT)
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: self.lost == [MID] and self.player.playing() == [TOP], 6.0), (self.lost, self.pc.told))
        self.assertTrue(wait_for(lambda: self.pc.said_to(MID_AT, "quit") == ["quit"]), "its sender holds the link no more")
        self.assertEqual(self.pc.said_to(TOP_AT, "quit"), [])

    def test_a_pc_that_does_not_answer_hands_every_bulb_back(self) -> None:
        self.pc.away = True
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.lost == [TOP]))

    def test_a_bulb_somebody_else_set_is_theirs(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]))
        self.pc.say(TOP_AT, "taken power=1 shows=0d2876ff0000")
        with mock.patch.object(lampble, "POLL_S", 0.05):
            self.player.wake.set()
            self.assertTrue(wait_for(lambda: self.taken == [TOP], 4.0))
            self.assertTrue(wait_for(lambda: self.pc.said_to(TOP_AT, "quit") == ["quit"]), "its sender is let go")
        self.assertEqual(self.player.playing(), [])
        self.assertFalse(self.player.freeze(TOP, (1, 2, 3)), "nothing more is sent to it")

    def test_a_bulb_he_sets_by_hand_leaves_on_one_plain_colour(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: len(self.player.playing()) == 2))
        self.assertTrue(self.player.freeze(TOP, (13, 100, 255)))
        self.assertEqual([line for a, line in self.pc.told if a == TOP_AT][-2:], ["colour 13 100 255", "quit"])
        self.assertEqual(self.player.playing(), [MID])
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(MID_AT, "beat")) == 4))
        self.assertEqual(len(self.pc.said_to(TOP_AT, "beat")), 2, "the bulb that left gets no more of the show")

    def test_the_end_gives_each_bulb_its_look_and_lets_it_go(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        self.player.play(self.program, {TOP: 0.0, MID: 1.0}, time.time())
        self.assertTrue(wait_for(lambda: len(self.player.playing()) == 2))
        self.player.stop({TOP: {"on": True, "brightness": 98, "color": {"r": 40, "g": 118, "b": 255}},
                          MID: {"on": False, "brightness": 87, "colorTemInKelvin": 2700}})
        self.assertEqual([line for a, line in self.pc.told if a == TOP_AT][-3:], ["colour 40 118 255", "level 98", "quit"])
        self.assertEqual([line for a, line in self.pc.told if a == MID_AT][-2:], ["white 2700", "quit"],
                         "a bulb that was off gets a plain white, which ends its program, and no level")

    def test_a_pc_that_started_again_gets_every_bulb_again(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]))
        with self.pc.lock:
            self.pc.born, self.pc.rows, self.pc.alive, self.pc.seq = 222, {}, {}, 0
        with mock.patch.object(lampble, "POLL_S", 0.05):
            self.player.wake.set()
            self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4, 5.0), self.pc.told)
        self.assertEqual(len(self.pc.said_to(TOP_AT, "fast")), 2)

    def test_a_sender_that_goes_idle_is_linked_again_and_not_lost(self) -> None:
        """A sender with nothing to do for two minutes prints "idle", then
        "end", and its process exits. Read in one poll, the idle and the exit
        counted twice, and the bulb went back to the Matter feed for good
        (2026-10-21 audit). One ending is one try: it is linked again."""
        self.player.add(TOP, TOP_AT)
        self.player.play(self.program, {TOP: 0.0}, time.time())
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]), self.pc.told)
        with self.pc.lock:
            self.pc.say(TOP_AT, "idle")
            self.pc.say(TOP_AT, "end")
            self.pc.alive[TOP_AT] = False
            self.pc.say(TOP_AT, "exit 0")
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "fast")) == 2, 6.0), self.pc.told)
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP], 6.0),
                        {n: b["state"] for n, b in self.player.bulbs.items()})
        self.assertEqual(self.lost, [])

    def test_a_bulb_let_go_with_no_look_gets_a_white_that_ends_its_program(self) -> None:
        """A bulb plays its program by itself. "still" only stops the PC
        starting it again at every round, so a bulb with no look to go back
        to needs a plain colour, or it plays on for good."""
        with mock.patch.object(lampble, "door", return_value=self.pc):
            self.assertTrue(lampble.let_go([TOP_AT, MID_AT], ends=[MID_AT]))
        self.assertEqual([line for a, line in self.pc.told if a == TOP_AT], ["still", "quit"])
        self.assertEqual([line for a, line in self.pc.told if a == MID_AT], ["white 2700", "quit"])

    def test_a_pretend_room_has_no_door_to_the_pc(self) -> None:
        self.assertIsNone(lampble.door())


class TheShowUsesTheProgramTests(unittest.TestCase):
    """homectl/wallshow.py with a lamp bulb that can play a program."""

    def setUp(self) -> None:
        wallshow.stop()
        lights.clear_claims()
        self.pc = PretendPC(ahead=-3.0)
        self.node = {"node": 4, "endpoint": 1, "available": True}
        self.lamp = {"name": TOP, "ip": None, "transport": "cloud", "id": TOP_ID, "model": "H600B",
                     "room": LIVING, "driver": "govee", "matter": self.node}
        self.strip = {"name": "living room TV light", "ip": "192.0.2.5", "transport": "lan", "id": "S",
                      "model": "H6168", "room": LIVING, "driver": "govee"}
        members = [{"light": self.strip, "name": self.strip["name"], "fast": True, "points": [(-0.5, 0.3), (0.5, 0.6)]},
                   {"light": self.lamp, "name": TOP, "fast": False, "matter": self.node, "point": (-0.5, 0.3)}]
        self.look = {"reachable": True, "on": True, "brightness": 98, "color": {"r": 40, "g": 118, "b": 255},
                     "transport": "matter"}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.wire = {}
        for key, target, attr, kw in (
                ("cast", wallshow, "cast", {"side_effect": lambda room: [dict(m) for m in members]}),
                ("snapshot", wallshow, "_snapshot", {"side_effect": lambda names: {n: dict(self.look) for n in names}}),
                ("restore", wallshow, "_restore", {}),
                ("again", wallshow, "_look_again", {}),
                ("door", lampble, "door", {"side_effect": lambda: self.pc}),
                ("apply", lights, "apply", {"return_value": {"ok": True}}),
                ("begin", strip, "begin", {}), ("frame", strip, "frame", {}), ("end", strip, "end", {}),
                ("turn", lan, "turn", {}), ("color", lan, "color", {}), ("brightness", lan, "brightness", {}),
                ("control", cloud, "control", {"return_value": {"code": 200}}),
                ("usage", cloud, "usage_today", {"return_value": {"remaining": 5000}}),
                ("m_level", wallshow.matter, "brightness", {"return_value": True}),
                ("m_colour", wallshow.matter, "color_hs", {"return_value": True}),
                ("m_stop", wallshow.matter, "stop_colour", {"return_value": True})):
            p = mock.patch.object(target, attr, **kw)
            self.wire[key] = p.start()
            self.addCleanup(p.stop)
        for target, attr, value in ((wallshow, "SAVED_FILE", Path(folder.name) / "wallshow.json"),
                                    (wallshow, "SPEED_FILE", Path(folder.name) / "wallshow_speed.json"),
                                    (wallshow, "FADE_IN_S", 0.0), (wallshow, "MATTER_SETTLE_S", 0.0),
                                    (wallshow, "PACE_SETTLE_S", 0.05), (strip, "BRIGHTNESS", 100)):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(wallshow.stop)

    def begin(self, show: str = "ocean") -> wallshow._Run:
        run = wallshow._Run(LIVING, show, 60.0)
        run.fake = False
        with wallshow._lock:
            wallshow._runs[LIVING] = run
        run.thread.start()
        return run

    def test_the_bulb_plays_the_show_by_itself(self) -> None:
        run = self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        time.sleep(0.4)
        self.assertEqual([line.split()[0] for a, line in self.pc.told if a == TOP_AT],
                         ["fast", "load", "beat", "then", "load", "beat"])
        self.wire["m_level"].assert_called_once_with(self.node, wallshow.MATTER_LEVEL)
        self.wire["m_colour"].assert_not_called()       # no feed of colours
        self.wire["control"].assert_not_called()
        self.assertEqual(run.followers, {})
        every = int(self.pc.said_to(TOP_AT, "beat")[-1].split()[2])
        self.assertLess(abs(every / 1000 - loop_wanted("ocean", 1.0)) / loop_wanted("ocean", 1.0), 0.25)

    def test_a_slow_lamp_bulb_does_not_hold_up_the_strip(self) -> None:
        """Chris, 2026-10-14: "when I click an animation it starts
        immediately". A lamp bulb's read takes up to three seconds, and the
        strip used to wait for it."""
        read = threading.Event()

        def slow(names):
            if TOP in names:
                time.sleep(1.0)
                read.set()
            return {n: dict(self.look) for n in names}

        self.wire["snapshot"].side_effect = slow
        run = self.begin()
        self.assertTrue(wait_for(lambda: self.wire["frame"].called, 0.5), "the strip plays at once")
        self.assertFalse(read.is_set(), "while the lamp bulb is still being read")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP], 4.0), self.pc.told)
        self.assertEqual(len(run.scores), 1, "the strip played the bulbs' program from its first frame")

    def test_a_stop_while_a_lamp_bulb_is_read_sends_it_nothing(self) -> None:
        def slow(names):
            if TOP in names:
                time.sleep(0.6)
            return {n: dict(self.look) for n in names}

        self.wire["snapshot"].side_effect = slow
        self.begin()
        time.sleep(0.15)
        wallshow.stop()
        time.sleep(0.8)
        self.wire["m_level"].assert_not_called()
        self.assertEqual(self.pc.said_to(TOP_AT, "load"), [])

    def test_the_strip_wears_the_programs_colours(self) -> None:
        run = self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        time.sleep(0.3)
        frames = self.wire["frame"].call_args_list
        self.assertGreater(len(frames), 4)
        score = run.scores[-1]
        first = lampprog.plains(score["program"].at(score["base"][(self.strip["name"], 0)] + 0.0))
        self.assertLessEqual(max(abs(a - b) for a, b in zip(frames[0].args[1][0], first)), 3)
        # The strip's first piece sits where the bulb sits: the same place in the loop.
        self.assertAlmostEqual(score["base"][(self.strip["name"], 0)], score["base"][TOP])
        self.assertNotAlmostEqual(score["base"][(self.strip["name"], 1)], score["base"][TOP])

    def test_a_new_speed_is_a_new_program_from_the_same_place(self) -> None:
        run = self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        was = run.scores[-1]
        wallshow.set_speed(4.0, LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4), self.pc.told)
        now = run.scores[-1]
        self.assertEqual(now["program"].points, was["program"].points)
        self.assertLess(now["program"].loop_s, was["program"].loop_s / 2.5)
        at = now["at"]
        before = was["program"].at(was["base"][TOP] + at - was["at"])
        after = now["program"].at(now["base"][TOP])
        self.assertLessEqual(max(abs(a - b) for a, b in zip(before, after)), 0.01, "nothing jumps")
        self.assertEqual(self.pc.said_to(TOP_AT, "fast"), ["fast"])
        self.assertEqual(int(self.pc.said_to(TOP_AT, "beat")[3].split()[2]), now["program"].loop_ms)
        start = int(self.pc.said_to(TOP_AT, "beat")[2].split()[1]) / 1000 - self.pc.ahead
        self.assertTrue(-0.001 <= start - at < 0.3, "the bulb starts the new program when the strip does")

    def test_a_bulb_he_sets_leaves_the_show_on_the_colour_it_wore(self) -> None:
        self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        lights.claim([TOP], look={"on": True, "brightness": 12})
        self.assertTrue(wait_for(lambda: self.pc.said_to(TOP_AT, "quit")), self.pc.told)
        last = [line for a, line in self.pc.told if a == TOP_AT][-2:]
        self.assertEqual(last[0].split()[0], "colour")
        self.assertEqual(last[1], "quit")
        self.assertTrue(wait_for(lambda: self.wire["apply"].call_args_list))
        self.wire["apply"].assert_any_call(self.lamp, on=True, brightness=12)
        self.assertEqual(wallshow.status()["program"], [])
        self.assertEqual(wallshow.status()["yielded"], [TOP])

    def test_a_change_about_to_go_to_the_bulb_ends_its_program_first(self) -> None:
        self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        wallshow._release(TOP)
        self.assertEqual([line.split()[0] for a, line in self.pc.told if a == TOP_AT][-2:], ["colour", "quit"])

    def test_the_end_puts_the_look_back_over_bluetooth_and_then_the_usual_way(self) -> None:
        self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        wallshow.stop()
        self.assertEqual([line for a, line in self.pc.told if a == TOP_AT][-3:], ["colour 40 118 255", "level 98", "quit"])
        saved = self.wire["restore"].call_args.args[0]
        self.assertIn(TOP, saved)
        self.assertTrue(saved[TOP].get("_scene"), "a bulb that is only switched off would start its program again")

    def test_another_show_is_another_program(self) -> None:
        run = self.begin()
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]))
        wallshow.start("ember", LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4), self.pc.told)
        self.assertEqual(run.scores[-1]["show"], "ember")
        self.assertTrue(run.scores[-1]["cross"], "the strip fades from the old picture into the new")
        self.assertEqual(run.scores[-1]["program"].points[0], lampprog.levels(lampprog._full(stops("ember")[0])))

    def wall(self) -> None:
        """A strip with a piece at the left lamp's top bulb, one at its
        bottom bulb, and one at the right lamp's top bulb."""
        members = [{"light": self.strip, "name": self.strip["name"], "fast": True,
                    "points": [(-0.5, 0.3), (-0.5, 1.3), (1.46, 0.3)]},
                   {"light": self.lamp, "name": TOP, "fast": False, "matter": self.node, "point": (-0.5, 0.3)}]
        self.wire["cast"].side_effect = lambda room: [dict(m) for m in members]

    def ahead(self, score: dict, a: int, b: int) -> float:
        """How far strip piece a is ahead of piece b, as a part of the loop."""
        name, loop = self.strip["name"], score["program"].loop_s
        part = ((score["base"][(name, a)] - score["base"][(name, b)]) % loop) / loop
        return part - 1.0 if part > 0.75 else part      # a hair behind is not a whole loop ahead

    def test_in_lava_the_bottom_is_ahead_and_the_other_lamp_is_half_a_loop_behind(self) -> None:
        """Chris, 2026-10-13: "a lava lamp version where colors go up and
        maybe alternate on both lights"."""
        self.wall()
        run = self.begin("lava")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        score = run.scores[-1]
        self.assertAlmostEqual(self.ahead(score, 1, 0), wallshow.SPAN / 2, places=3,
                               msg="the bottom bulb wears a colour before the top bulb does: it rises")
        self.assertAlmostEqual(self.ahead(score, 0, 2), 0.5, places=3, msg="the right lamp is half a loop behind the left one")
        self.assertAlmostEqual(score["base"][TOP], score["base"][(self.strip["name"], 0)])

    def test_every_other_show_flows_down_with_both_lamps_alike(self) -> None:
        self.wall()
        run = self.begin("ocean")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        score = run.scores[-1]
        self.assertAlmostEqual(self.ahead(score, 0, 1), wallshow.SPAN / 2, places=3)
        self.assertAlmostEqual(self.ahead(score, 0, 2), 0.0, places=3)

    def test_in_halo_the_colour_goes_up_the_left_lamp_and_comes_down_the_right_one(self) -> None:
        """Chris, 2026-10-13: "Build the Halo show". One turn of the wheel
        is one loop, and a lamp is a quarter of the turn."""
        self.wall()
        run = self.begin("halo")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        score = run.scores[-1]
        self.assertAlmostEqual(self.ahead(score, 1, 0), 0.25, places=3, msg="the bottom bulb is a quarter turn ahead of the top one")
        self.assertAlmostEqual(self.ahead(score, 0, 2), 0.25, places=3, msg="and the left lamp's top is a quarter ahead of the right lamp's")
        self.assertAlmostEqual(score["base"][TOP], score["base"][(self.strip["name"], 0)])

    def test_in_tide_the_left_lamp_is_ahead_of_the_right_one(self) -> None:
        """Chris, 2026-10-13: "Build the Tide show"."""
        self.wall()
        run = self.begin("tide")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        score = run.scores[-1]
        self.assertAlmostEqual(self.ahead(score, 0, 2), wallshow.ACROSS / 2, places=3, msg="the wave reaches the right lamp later")
        self.assertAlmostEqual(self.ahead(score, 0, 1), wallshow.LEAN / 2, places=3, msg="and a lamp's bottom bulb a little after its top")

    def test_in_northern_lights_a_bulb_plays_the_program_of_its_own_height(self) -> None:
        """Chris, 2026-10-13: "Build the Northern lights show". The top bulb
        gets the top band's program. A piece of strip at the height of a
        lamp's bottom bulb wears the bottom band's colours, and one between
        two heights wears a mix."""
        members = [{"light": self.strip, "name": self.strip["name"], "fast": True,
                    "points": [(-0.5, 0.3), (-0.5, 1.3), (-0.5, 0.55)]},
                   {"light": self.lamp, "name": TOP, "fast": False, "matter": self.node, "point": (-0.5, 0.3)}]
        self.wire["cast"].side_effect = lambda room: [dict(m) for m in members]
        run = self.begin("northern")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        time.sleep(0.3)
        score = run.scores[-1]
        top, mid, bottom = lampprog.compile_bands(bands(), run._loop_s())
        self.assertEqual(self.pc.said_to(TOP_AT, "load")[-1], "load " + " ".join(lampprog.packets(top.steps(0.0)[0])))
        self.assertEqual(int(self.pc.said_to(TOP_AT, "beat")[-1].split()[2]), top.loop_ms)
        name = self.strip["name"]
        moment = score["at"] + 2.0
        for piece, want in ((0, top), (1, bottom)):
            wears = wallshow._bytes(run._scored((name, piece), moment))
            plan = lampprog.plains(want.at(score["base"][(name, piece)] + 2.0))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(wears, plan)), 3, piece)
        # Halfway between the top bulb and the middle one: halfway between their colours.
        s = score["base"][(name, 2)] + 2.0
        between = wallshow._bytes(run._scored((name, 2), moment))
        half = lampprog.plains(tuple((a + b) / 2 for a, b in zip(top.at(s), mid.at(s))))
        self.assertLessEqual(max(abs(a - b) for a, b in zip(between, half)), 3)
        self.assertNotEqual(top.points, bottom.points)

    def test_northern_lights_takes_a_new_speed_and_gives_way_to_another_show(self) -> None:
        run = self.begin("northern")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        was = run.scores[-1]
        wallshow.set_speed(4.0, LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4), self.pc.told)
        now = run.scores[-1]
        before = was["bands"][TOP][0].at(was["base"][TOP] + now["at"] - was["at"])
        after = now["bands"][TOP][0].at(now["base"][TOP])
        self.assertLessEqual(max(abs(a - b) for a, b in zip(before, after)), 0.01, "nothing jumps")
        self.assertLess(now["program"].loop_s, was["program"].loop_s / 2.5)
        wallshow.start("ocean", LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 6), self.pc.told)
        self.assertEqual((run.scores[-1]["show"], run.scores[-1]["bands"]), ("ocean", {}))
        self.assertEqual(run.scores[-1]["program"].points[0], lampprog.levels(lampprog._full(stops("ocean")[0])))

    def test_a_change_to_lava_and_back_lays_the_lights_out_again(self) -> None:
        """A show that follows another keeps each light's part of the loop.
        Lava lays the lights along its row another way, so each light moves
        to its place in that lay, and back when a plain show follows."""
        self.wall()
        run = self.begin("ocean")
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        wallshow.start("lava", LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 4), self.pc.told)
        score = run.scores[-1]
        self.assertEqual(score["show"], "lava")
        self.assertAlmostEqual(self.ahead(score, 1, 0), wallshow.SPAN / 2, places=3)
        self.assertAlmostEqual(self.ahead(score, 0, 2), 0.5, places=3)
        wallshow.start("ember", LIVING)
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 6), self.pc.told)
        score = run.scores[-1]
        self.assertEqual(score["show"], "ember")
        self.assertAlmostEqual(self.ahead(score, 0, 1), wallshow.SPAN / 2, places=3)
        self.assertAlmostEqual(self.ahead(score, 0, 2), 0.0, places=3)

    def test_a_pc_that_is_away_leaves_the_bulb_to_matter(self) -> None:
        self.wire["door"].side_effect = lambda: None
        run = self.begin()
        self.assertTrue(wait_for(lambda: TOP in run.followers))
        self.assertTrue(wait_for(lambda: self.wire["m_colour"].call_count > 0, 4.0))
        self.assertEqual(self.pc.told, [])
        self.assertEqual(wallshow.status()["program"], [])

    def test_a_bulb_the_pc_cannot_reach_is_fed_over_matter(self) -> None:
        self.pc.deaf.add(TOP_AT)
        run = self.begin()
        self.assertTrue(wait_for(lambda: TOP in run.followers, 6.0), self.pc.told)
        self.assertTrue(wait_for(lambda: self.wire["m_colour"].call_count > 0, 4.0))
        self.assertEqual(wallshow.status()["program"], [])

    def test_a_show_with_no_row_of_colours_is_fed_the_old_way(self) -> None:
        still = {"fn": lambda x, y, t: (1.0, 0.2, 0.0), "label": "Still", "colours": ("ff3300",) * 3, "scene": None}
        with mock.patch.dict(wallshow.SHOWS, {"still": still}):
            run = self.begin("still")
            self.assertTrue(wait_for(lambda: TOP in run.followers))
        self.assertEqual(self.pc.told, [])

    def test_a_show_the_last_server_left_lets_the_bulbs_go_first(self) -> None:
        wallshow.SAVED_FILE.write_text('{"living room": {"at": 1, "saved": {"%s": {"on": true}}}}' % TOP)
        with mock.patch.object(lampble, "let_go", return_value=True) as let_go, \
                mock.patch.object(wallshow.devmode, "faking", return_value=False), \
                mock.patch.object(wallshow.lamps, "bulbs", return_value=[{"name": TOP, "device": TOP_ID}]):
            wallshow.recover()
        let_go.assert_called_once_with([TOP_AT], ends=[])
        self.wire["restore"].assert_called_once()

    def test_a_bulb_the_last_server_held_with_no_look_is_ended_too(self) -> None:
        """2026-10-21 audit: after a deploy only the bulbs with a saved look
        were let go. A bulb that did not answer when the show read the room
        has none, and it played its program on for good. A bulb he took back
        in the middle is in neither list, and is left alone."""
        bottom_id = "AA:BB:CC:DD:EE:FF:00:11"
        wallshow.SAVED_FILE.write_text(json.dumps(
            {LIVING: {"at": 1, "saved": {TOP: {"on": True}}, "show": "ocean", "until": time.time() + 60,
                      "lights": [TOP, MID, "living room TV light"]}}))
        bulbs = [{"name": TOP, "device": TOP_ID}, {"name": MID, "device": MID_ID},
                 {"name": "Left lamp bottom", "device": bottom_id}]
        with mock.patch.object(lampble, "let_go", return_value=True) as let_go, \
                mock.patch.object(wallshow.devmode, "faking", return_value=False), \
                mock.patch.object(wallshow.strip, "end"), \
                mock.patch.object(wallshow.lamps, "bulbs", return_value=bulbs):
            wallshow.recover()
        let_go.assert_called_once_with(sorted([TOP_AT, MID_AT]), ends=[MID_AT])

    def theme(self) -> str:
        name = wallshow.theme_show("51-dusk-train", "Dusk train", ["0b2a8c", "4a3cc8", "c85a8c", "ff9a3c"])
        self.addCleanup(wallshow.SHOWS.pop, name, None)
        return name

    def test_a_screensavers_show_never_feeds_a_lamp_bulb_live_colours(self) -> None:
        """2026-10-21 audit: with no sender on the PC, a theme's show fed the
        lamp bulbs colours over Matter, the way Chris called jagged. The bulb
        now stays out of it: not read, not powered, sent nothing. The strip
        plays on its own."""
        self.wire["door"].side_effect = lambda: None
        self.lamp["group"] = "Left lamp"
        with mock.patch.object(lights, "power_lamps") as power:
            run = self.begin(self.theme())
            self.assertTrue(wait_for(lambda: TOP in run.yielded))
            self.assertTrue(wait_for(lambda: self.wire["frame"].called))
            time.sleep(0.4)
        self.assertEqual(run.followers, {})
        self.wire["m_level"].assert_not_called()
        self.wire["m_colour"].assert_not_called()
        power.assert_not_called()
        self.assertNotIn(TOP, run.saved)
        self.assertNotIn(TOP, [m["name"] for m in run.live])
        self.assertFalse(any(TOP in c.args[0] for c in self.wire["snapshot"].call_args_list), "the bulb is not read")
        self.assertTrue(run.thread.is_alive(), "the strip plays on")

    def test_a_screensavers_show_still_gives_a_lamp_bulb_its_program(self) -> None:
        self.begin(self.theme())
        self.assertTrue(wait_for(lambda: wallshow.status()["program"] == [TOP]), self.pc.told)
        self.wire["m_colour"].assert_not_called()

    def test_his_show_after_a_screensavers_takes_the_lamp_bulb_back(self) -> None:
        """A show he starts feeds a bulb over Matter when the PC is away, as
        before. The theme's show left the bulb out, and his takes it."""
        self.wire["door"].side_effect = lambda: None
        run = self.begin(self.theme())
        self.assertTrue(wait_for(lambda: TOP in run.yielded))
        run.switch("ocean", 60.0)
        self.assertTrue(wait_for(lambda: TOP in run.followers, 3.0))
        self.assertIn(TOP, [m["name"] for m in run.live])
        self.assertNotIn(TOP, run.yielded)


if __name__ == "__main__":
    unittest.main()
