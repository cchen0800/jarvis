"""An effect on the living room TV plays on the two floor lamps too.

Chris, 2026-10-10: "for the effects like fireworks and everything can we
sync those to the living room lights?" Until then only the TV strip played
along: an effect kept to lights on the local network, and a lamp bulb has no
LAN Control. The bulbs are paired over Matter now (homectl/matter.py).

A lamp bulb is slow. One change takes it about 0.4 seconds, and a bulb that
is sent the next change before it answered stops answering at all. These
tests hold the rules that keep a bulb safe: one change at a time, hits that
are too close made one, fast patterns dealt out lamp by lamp, and the room
put back only after every bulb has answered.

No bulb here is real. `Bulbs` stands in for the Matter link and answers
after a wait, as a bulb does.
"""
from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import patch

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import devmode, fxlights, lights

LAMPS = [("Left lamp", n) for n in ("top", "middle", "bottom")] + \
        [("Right lamp", n) for n in ("top", "middle", "bottom")]


def bulbs() -> list[dict]:
    return [{"name": f"{lamp} {place}", "transport": "cloud", "driver": "govee", "group": lamp,
             "matter": {"node": i + 1, "endpoint": 1, "available": True}}
            for i, (lamp, place) in enumerate(LAMPS)]


class Bulbs:
    """The Matter link, with bulbs that take `answer` seconds per change."""

    def __init__(self, answer: float = 0.2) -> None:
        self.answer = answer
        self.sent: list[tuple[float, int, str, tuple]] = []     # (when, node, what, args)
        self.busy: dict[int, int] = {}
        self.piled: list[int] = []          # a node sent a change before it answered
        self.lock = threading.Lock()
        self.began = time.time()

    def _take(self, node: dict, what: str, *args) -> bool:
        n = node["node"]
        with self.lock:
            if self.busy.get(n):
                self.piled.append(n)
            self.busy[n] = self.busy.get(n, 0) + 1
            self.sent.append((time.time() - self.began, n, what, args))
        time.sleep(self.answer)
        with self.lock:
            self.busy[n] -= 1
        return True

    def both(self, node, rgb, pct, fade_s=0.0, colour_first=False) -> bool:
        return self._take(node, "hit", rgb, pct)

    def brightness(self, node, pct, fade_s=0.0, wait=True) -> bool:
        return self._take(node, "fall", pct, fade_s)

    def hits(self, node: int) -> list[tuple]:
        return [s for s in self.sent if s[1] == node and s[2] == "hit"]


class WhatABulbCanPlayTests(unittest.TestCase):
    def test_a_fireworks_flash_and_its_colour_are_one_hit(self) -> None:
        hits = fxlights.bulb_hits(fxlights.PATTERNS["fireworks"])
        self.assertEqual([round(h[0], 2) for h in hits], [0.9, 1.7, 2.5, 3.3])
        self.assertNotIn("ffffff", [h[1] for h in hits], "the rocket's own colour, not the white flash")
        self.assertEqual({h[2] for h in hits}, {100}, "at the flash's brightness")

    def test_a_slow_pattern_goes_to_both_lamps_whole(self) -> None:
        hits = fxlights.bulb_hits(fxlights.PATTERNS["fireworks"])
        dealt = fxlights.deal(hits, ["Left lamp", "Right lamp"])
        self.assertEqual(dealt["Left lamp"], hits)
        self.assertEqual(dealt["Right lamp"], hits)

    def test_a_fast_pattern_is_dealt_out_lamp_by_lamp(self) -> None:
        hits = fxlights.bulb_hits(fxlights.PATTERNS["confetti"])
        dealt = fxlights.deal(hits, ["Left lamp", "Right lamp"])
        self.assertEqual(sorted(dealt["Left lamp"] + dealt["Right lamp"]), hits, "every hit is played once")
        self.assertEqual(dealt["Left lamp"][0], hits[0])
        self.assertEqual(dealt["Right lamp"][0], hits[1])

    def test_no_pattern_asks_a_bulb_for_more_than_it_can_take(self) -> None:
        """A hit and its fall are two changes. Every lamp's hits leave a bulb
        time for the hit, and all but the fastest leave time for the fall."""
        for name, pattern in fxlights.PATTERNS.items():
            for lamp, hits in fxlights.deal(fxlights.bulb_hits(pattern), ["Left lamp", "Right lamp"]).items():
                gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
                with self.subTest(pattern=name, lamp=lamp):
                    self.assertTrue(hits, "each lamp plays in every pattern")
                    self.assertGreaterEqual(min(gaps, default=9), fxlights.BULB_STEP_S)


class WhichLightsPlayTests(unittest.TestCase):
    def room(self, **bulb) -> list[dict]:
        lamp = dict({"name": "Left lamp top", "transport": "cloud", "driver": "govee", "group": "Left lamp",
                     "matter": {"node": 14, "endpoint": 1, "available": True}}, **bulb)
        return [lamp,
                {"name": "Living room lamp", "transport": "cloud", "driver": "govee"},
                {"name": "living room TV light", "transport": "lan", "ip": "192.0.2.9", "driver": "govee"},
                {"name": "Living room ikea lamp", "transport": "lan", "driver": "kasa"}]

    def playing(self, room: list[dict]) -> list[str]:
        with patch.object(devmode, "faking", return_value=False), \
                patch.object(lights, "inventory", return_value=room):
            return [t["name"] for t in fxlights.targets("living")]

    def test_a_lamp_bulb_paired_over_matter_plays(self) -> None:
        self.assertEqual(self.playing(self.room()), ["Left lamp top", "living room TV light"])

    def test_a_bulb_that_is_off_the_wifi_does_not(self) -> None:
        away = {"node": 14, "endpoint": 1, "available": False}
        self.assertEqual(self.playing(self.room(matter=away)), ["living room TV light"])

    def test_a_bulb_that_is_not_paired_does_not(self) -> None:
        self.assertEqual(self.playing(self.room(matter=None)), ["living room TV light"])


class TheLampsPlayTests(unittest.TestCase):
    """fxlights._run with six bulbs, on the real clock."""

    def setUp(self) -> None:
        devmode.reset()
        self.link = Bulbs()
        self.chosen = bulbs()
        self.saved = {t["name"]: {"reachable": True, "on": True, "brightness": 50, "_claimed_at": 0.0}
                      for t in self.chosen}
        self.back: list[tuple[float, str]] = []
        self.given: list[str] = []
        for target, stand_in in ((fxlights, "matter"), ):
            p = patch.object(target, stand_in, self.link)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(fxlights.express, "_restore",
                         side_effect=lambda saved: self.back.extend((time.time() - self.link.began, n) for n in saved))
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(fxlights, "_give_back", side_effect=lambda t: self.given.append(t["name"]))
        p.start()
        self.addCleanup(p.stop)

    def play(self, name: str, halt: threading.Event | None = None) -> threading.Thread:
        pattern = fxlights.PATTERNS[name]
        th = threading.Thread(target=fxlights._run, daemon=True,
                              args=("living", self.chosen, self.saved, fxlights.timeline(pattern), False, halt, pattern))
        self.link.began = time.time()
        th.start()
        return th

    def test_confetti_reaches_every_bulb_one_change_at_a_time(self) -> None:
        self.play("confetti").join(10)
        self.assertEqual(self.link.piled, [], "no bulb was sent a change before it answered the last")
        for node in range(1, 7):
            self.assertGreaterEqual(len(self.link.hits(node)), 2, f"bulb {node} played")
        left, right = self.link.hits(1), self.link.hits(4)
        self.assertNotEqual(left[0][3][0], right[0][3][0], "the two lamps take turns, so their colours differ")
        self.assertEqual({s[3][0] for s in self.link.sent if s[1] in (1, 2, 3) and s[2] == "hit" and s[0] < 0.3},
                         {left[0][3][0]}, "a lamp's three bulbs wear one colour at a time")

    def test_a_hit_is_followed_by_a_fall_the_bulb_plays_by_itself(self) -> None:
        support.skip_if_the_clock_stretches(self)
        self.play("fireworks").join(10)
        kinds = [s[2] for s in self.link.sent if s[1] == 1]
        self.assertEqual(kinds, ["hit", "fall"] * 4)
        fall = next(s for s in self.link.sent if s[1] == 1 and s[2] == "fall")
        self.assertEqual(fall[3][0], fxlights.FLOOR)
        self.assertGreater(fall[3][1], 0.0, "the bulb is given the time to fade over")

    def test_the_room_is_put_back_after_every_bulb_has_answered(self) -> None:
        self.link.answer = 0.4
        self.play("chime").join(10)
        self.assertEqual(sorted(n for _, n in self.back), sorted(self.saved))
        last = max(s[0] for s in self.link.sent) + self.link.answer
        self.assertGreaterEqual(min(at for at, _ in self.back), last - 0.02,
                                "a late change must not land on top of the look put back")

    def test_stop_in_the_middle_puts_the_lamps_back_at_once(self) -> None:
        support.skip_if_the_clock_stretches(self)
        halt = threading.Event()
        th = self.play("confetti", halt)
        time.sleep(0.6)
        halt.set()
        began = time.time()
        th.join(5)
        self.assertFalse(th.is_alive())
        self.assertLess(time.time() - began, 1.0)
        self.assertEqual(len(self.back), 6)
        self.assertEqual(self.link.piled, [])
        self.assertLess(max(s[0] for s in self.link.sent), 0.6 + 0.05, "nothing more was sent after the stop")

    def test_a_bulb_he_sets_in_the_middle_stays_his(self) -> None:
        th = self.play("fireworks")
        time.sleep(1.3)                               # after the first rocket
        lights.claim(["Left lamp top"], look={"on": True, "brightness": 77})
        th.join(10)
        self.assertEqual(len(self.link.hits(1)), 1, "his bulb took no more of the pattern")
        self.assertEqual(len(self.link.hits(2)), 4, "the bulb below it played on")
        self.assertIn("Left lamp top", self.given, "and his look was sent to it once more")

    def test_a_bulbs_first_hit_waits_for_its_own_answer(self) -> None:
        """One question to a bulb at a time: its look is asked live before
        the pattern sends it anything (fxlights._snapshot)."""
        answered = []
        ask = threading.Thread(target=lambda: (time.sleep(0.5), answered.append(time.time())), daemon=True)
        fxlights._asking["Left lamp top"] = ask
        ask.start()
        self.play("chime").join(10)
        first = min(s[0] for s in self.link.sent if s[1] == 1) + self.link.began
        self.assertGreaterEqual(first, answered[0])
        self.assertNotIn("Left lamp top", fxlights._asking)

    def test_a_bulb_that_stops_answering_is_left_alone(self) -> None:
        real = self.link._take
        self.link._take = lambda node, what, *a: real(node, what, *a) and node["node"] != 3
        self.play("fireworks").join(10)
        self.assertEqual(len([s for s in self.link.sent if s[1] == 3]), fxlights.BULB_MISSES)
        self.assertEqual(len(self.link.hits(2)), 4)


class TheLookIsAskedOfTheBulbTests(unittest.TestCase):
    """2026-10-21 audit: an effect read each lamp bulb from the Matter
    server's copy, which can be two minutes old, and put the room back on
    colours from before. The copy answers at once, so the effect starts at
    once, and the bulb's own answer wins when it comes."""

    def test_the_bulbs_own_answer_is_the_look_put_back(self) -> None:
        copy = {"reachable": True, "on": True, "brightness": 100, "color": {"r": 255, "g": 0, "b": 0},
                "transport": "matter", "_claimed_at": 1.0}
        bulb = {"name": "Left lamp top", "matter": {"node": 1, "endpoint": 1}}
        self.addCleanup(fxlights._asking.pop, "Left lamp top", None)
        with patch.object(fxlights.express, "_snapshot", side_effect=lambda names: {n: dict(copy) for n in names}), \
                patch.object(fxlights.devmode, "faking", return_value=False), \
                patch.object(fxlights.lights, "resolve", return_value=bulb), \
                patch.object(fxlights.matter, "state",
                             return_value={"on": True, "brightness": 30, "colorTemInKelvin": 2700}) as state:
            saved = fxlights._snapshot(["Left lamp top"])
            fxlights._asking["Left lamp top"].join(2)
        state.assert_called_once_with(bulb["matter"], live=True)
        look = saved["Left lamp top"]
        self.assertEqual((look["brightness"], look["colorTemInKelvin"], look["_claimed_at"]), (30, 2700, 1.0))
        self.assertNotIn("color", look)

    def test_a_bulb_that_does_not_answer_keeps_the_copy(self) -> None:
        copy = {"reachable": True, "on": True, "brightness": 100, "transport": "matter", "_claimed_at": 1.0}
        self.addCleanup(fxlights._asking.pop, "Left lamp top", None)
        with patch.object(fxlights.express, "_snapshot", side_effect=lambda names: {n: dict(copy) for n in names}), \
                patch.object(fxlights.devmode, "faking", return_value=False), \
                patch.object(fxlights.lights, "resolve", return_value={"name": "Left lamp top", "matter": {"node": 1}}), \
                patch.object(fxlights.matter, "state", return_value=None):
            saved = fxlights._snapshot(["Left lamp top"])
            fxlights._asking["Left lamp top"].join(2)
        self.assertEqual(saved["Left lamp top"]["brightness"], 100)


if __name__ == "__main__":
    unittest.main()
