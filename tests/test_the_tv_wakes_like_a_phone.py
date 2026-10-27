"""The phone remote while the TV sleeps, built 2026-10-26.

Chris, 2026-10-26: "lets remake the on and wake buttons, i want beautiful
frame motion animations when i hit wake on both the tv and the remote. i
want the wake to be a full page thing in the app with the bottom bar
hidden, kinda like waking up your iphone or unlocking it". Then, on the
moving drawing (https://claude.ai/artifact/SwuF174sS1iFmdqWonviP5): "you
made it look too much like ios", and "remove the apps suggestions to open
at launch".

What these hold:
- The screensaver and the TV off are one page over the whole screen: the
  room, the TV's own clock, the theme, and one wide key in the bar.
- The bar keeps its two ends (the screens and the room) and drops Back,
  Home and the volume while the page rests.
- Wake draws the wide key in to become Home; sleep opens it out of Home.
- The motion is springs written out a frame at a time, with no WAAPI
  delay (the bedroom TV's engine jumps on one).
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
JS = (WEB / "remote.js").read_text()
HTML = (WEB / "remote.html").read_text()
CSS = (WEB / "remote.css").read_text()
SERVER = (ROOT / "server.py").read_text()


def _block(src: str, start: str, length: int = 2400) -> str:
    i = src.index(start)
    return src[i:i + length]


class ThePageIsTheWholeScreen(unittest.TestCase):
    def test_the_sleeping_faces_are_empty_and_the_page_is_outside_the_stage(self) -> None:
        self.assertIn('<div class="face face-off" data-face="off" hidden></div>', HTML)
        self.assertIn('<div class="face face-saver" data-face="screensaver" hidden></div>', HTML)
        # The page comes after the stage, so it lies over it.
        self.assertLess(HTML.index("</main>"), HTML.index('<section class="rest" id="rest"'))
        self.assertLess(HTML.index('<section class="rest" id="rest"'), HTML.index('<div class="foot" id="foot">'))
        self.assertRegex(CSS, re.compile(r"\.rest \{ position: fixed; top: 0; bottom: 0;"))

    def test_it_holds_the_room_the_clock_and_the_theme(self) -> None:
        rest = HTML[HTML.index('<section class="rest" id="rest"'):HTML.index("</section>", HTML.index('<section class="rest" id="rest"'))]
        for part in ('id="rest-room"', 'id="rest-time"', 'id="rest-ampm"', 'id="rest-date"', 'id="off-note"',
                     'id="saver-scenes"', 'id="theme-name"', 'id="theme-count"', 'id="saver-themes" data-gallery',
                     'data-theme-step="-1"', 'data-theme-step="1"'):
            self.assertIn(part, rest)
        # No app row to open with Turn on.
        self.assertNotIn('class="app', rest)
        self.assertNotIn("Turn on and open", rest)

    def test_the_clock_is_the_tvs_own_and_the_phone_may_load_it(self) -> None:
        self.assertIn('@font-face { font-family: "Jarvis Clock"; src: url(/tvos/fonts/anton-latin.woff2)', CSS)
        self.assertIn('<link rel="preload" href="/tvos/fonts/anton-latin.woff2" as="font"', HTML)
        self.assertIn('"anton", "nunito"', SERVER)
        self.assertIn('font-family: "Jarvis Clock", Impact', CSS)

    def test_the_clock_ticks_only_while_the_page_rests(self) -> None:
        clock = _block(JS, "function paintClock(on) {", 700)
        self.assertIn("clearTimeout(clockTimer);\n    if (!on) return;", clock)
        self.assertIn("paintClock(rest !== 'awake')", clock)
        self.assertIn("(h % 12 || 12)", clock)


class TheBarKeepsItsEnds(unittest.TestCase):
    def test_the_wide_keys_live_in_the_bar(self) -> None:
        foot = HTML[HTML.index('<div class="foot" id="foot">'):HTML.index('<nav id="bar"')]
        self.assertIn('class="glass rest-key" id="wake" data-press', foot)
        self.assertIn('class="glass rest-key" id="turn-on"', foot)
        self.assertIn("left: var(--rest-l, 64px); right: var(--rest-r, 60px);", CSS)
        self.assertIn('body[data-rest="saver"] #wake, body[data-rest="off"] #turn-on { visibility: visible; }', CSS)

    def test_back_home_and_the_volume_go_and_the_top_row_hides_its_name(self) -> None:
        self.assertIn(".foot-resting :is(#back-key, #vol-key, #home-key, .keys .split) { display: none; }", CSS)
        self.assertIn(".resting .now { visibility: hidden; }", CSS)
        # The TV's power stays, at the top right.
        self.assertNotIn(".resting #power", CSS)

    def test_the_room_key_stays_right_when_the_screen_key_is_not_there(self) -> None:
        # A laptop has no screen key: the room key slid left and the wide
        # key was 2 px wide (found 2026-10-26).
        self.assertIn(".foot-resting .keys-right { margin-left: auto; }", CSS)
        self.assertIn(".mode-key, .mode-key + .split, .menu-veil, .foot-resting .keys-left { display: none; }", CSS)
        self.assertIn(".one-room.foot-resting .keys-right { display: none; }", CSS)

    def test_the_key_spans_from_one_end_to_the_other(self) -> None:
        place = _block(JS, "function placeRestKey() {", 1000)
        self.assertIn("l = m.right + (m.left - L.left) - F.left + gap;", place)
        self.assertIn("r = F.right - e.left + (R.right - e.right) + gap;", place)
        self.assertIn("addEventListener('resize', () => { if (rest !== 'awake') placeRestKey(); });", JS)

    def test_home_shows_inside_the_key_as_it_draws_in(self) -> None:
        self.assertIn(".home-key { position: relative; z-index: 1;", CSS)


class TheMotion(unittest.TestCase):
    def test_springs_are_written_out_a_frame_at_a_time_with_no_delay(self) -> None:
        sprung = _block(JS, "function sprung(node, from, to", 1000)
        self.assertIn("n = Math.max(2, Math.ceil((hold + springLength(f)) * 60))", sprung)
        self.assertIn("frames.push({...springFrame(v, keep), offset: i / n});", sprung)
        self.assertIn("easing: 'linear'", sprung)
        self.assertNotIn("delay", sprung)
        # Both ends are in the frames: the last frame is the end itself.
        self.assertIn("p = i === n ? 1 : t <= 0 ? 0 : f(t)", sprung)

    def test_only_transform_opacity_and_a_clip_move(self) -> None:
        frame = _block(JS, "function springFrame(v, keep) {", 600)
        keys = set(re.findall(r"\b(transform|opacity|clipPath|visibility|width|height|left|top)\b", frame))
        self.assertEqual(keys, {"transform", "opacity", "clipPath", "visibility"})

    def test_wake_draws_the_key_into_home_and_home_rises(self) -> None:
        wake = _block(JS, "function restWake(was) {", 1800)
        self.assertIn("restMarks('awake', false);", wake)
        self.assertIn("sprung(key, WHOLE, cut, {duration: .5, bounce: .1, keep: true});", wake)
        self.assertIn("sprung($('#home-key'), {s: .6, o: 0}, {}", wake)
        self.assertIn("if (faceWant === 'home') homeRows().forEach(", wake)
        # The theme card is read before the page lets go of it.
        self.assertLess(wake.index("low = lowParts()"), wake.index("restMarks('awake', false);"))

    def test_sleep_opens_the_key_out_of_home_and_then_drops_the_keys(self) -> None:
        sleep = _block(JS, "function restSleep(kind) {", 1600)
        self.assertIn("restMarks(kind, false);", sleep)
        self.assertIn("sprung(key, homeCut(key), WHOLE,", sleep)
        self.assertIn("body.classList.add('foot-resting');", sleep)
        self.assertIn("if (turn !== restTurn) return;", sleep)

    def test_a_new_room_or_the_page_opening_arrives_whole(self) -> None:
        paint = _block(JS, "function paintRest(want) {", 1800)
        self.assertIn("first = !restRoom || !restKnown || performance.now() < 1500", paint)
        self.assertIn("if (first || otherRoom || cameBack || document.hidden) {", paint)

    def test_paint_face_and_show_both_repaint_the_page(self) -> None:
        self.assertIn("    faceWant = want;\n    paintRest(want);\n  }", JS)
        self.assertIn("    paintRest(faceWant);\n    boxes.forEach(arrive);", JS)

    def test_less_motion_stops_the_sweep(self) -> None:
        calm = CSS[CSS.index("@media (prefers-reduced-motion: reduce) {\n  .look-dialog"):]
        self.assertIn(".rest-key.waking .sweep { animation: none; }", calm)


if __name__ == "__main__":
    unittest.main()
