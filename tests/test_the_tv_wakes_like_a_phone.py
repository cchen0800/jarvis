"""The phone remote while the TV sleeps, rebuilt 2026-10-26.

Chris, 2026-10-26, first: "i want the wake to be a full page thing in the
app with the bottom bar hidden". On two versions with a clock and a wide
Wake key: "it still looks too much like the apple ios", then "i want the
whole screen to just be the theme and then a simple double tap to wake up",
and then "the first screen should be nothing but the theme and text "double
tap to wake" no time no items to press, just double tap to wake and have a
nice very smooth animation to wake it". On the next version, a soft ring
of light and a glide with no bounce: "no use a framer motion animation, i
dont like this one".

What these hold:
- The screensaver and the TV off are the theme's picture and one line,
  "Double tap to wake" (or to turn on): no top row, no bar, no clock, no
  card, no button a finger can see.
- A double tap anywhere wakes the TV (or turns it on). It acts when the
  second finger goes down and eats that touch's click, so no app opens.
- One tap does nothing, and neither does a swipe.
- Every move is Framer Motion (web/motion.js, made by tools/motion_build.sh
  and served with the remote): the words gather into Home, Home grows out
  of them, Back and the volume slide out from behind it, and Home's rows
  rise. The sleep plays it the other way. A move gives each node back its
  own styles when it ends.
- The two hidden buttons keep Wake and Turn on for VoiceOver and a keyboard.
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


def _block(src: str, start: str, length: int = 2400) -> str:
    i = src.index(start)
    return src[i:i + length]


REST = HTML[HTML.index('<section class="rest" id="rest"'):HTML.index("</section>", HTML.index('<section class="rest" id="rest"'))]


class ThePageIsTheThemeAlone(unittest.TestCase):
    def test_the_sleeping_faces_are_empty_and_the_page_lies_over_the_stage(self) -> None:
        self.assertIn('<div class="face face-off" data-face="off" hidden></div>', HTML)
        self.assertIn('<div class="face face-saver" data-face="screensaver" hidden></div>', HTML)
        self.assertLess(HTML.index("</main>"), HTML.index('<section class="rest" id="rest"'))
        self.assertIn(".rest { position: fixed; inset: 0; visibility: hidden; pointer-events: none; touch-action: none; }", CSS)
        self.assertIn(".resting .rest { visibility: visible; pointer-events: auto; }", CSS)

    def test_no_clock_no_card_and_no_button_to_see(self) -> None:
        for gone in ('rest-time', 'rest-card', 'rest-head', 'theme-name', 'data-theme-step', 'saver-scenes', 'Turn on and open'):
            self.assertNotIn(gone, HTML)
        # Only the two buttons for VoiceOver and a keyboard, out of sight.
        self.assertEqual(re.findall(r'<button[^>]*>', REST), [
            '<button type="button" class="sr-only" id="wake" data-press>',
            '<button type="button" class="sr-only" id="turn-on">'])
        self.assertNotIn("Jarvis Clock", CSS)
        self.assertNotIn("anton-latin", HTML)

    def test_the_bar_and_the_top_row_are_not_there(self) -> None:
        self.assertIn(".resting :is(.top > *, .foot > :not(.bar)) { visibility: hidden; }", CSS)
        # Nothing of the wide key that once sat in the bar is left.
        for gone in ("rest-key", "foot-resting", "placeRestKey", "homeCut"):
            self.assertNotIn(gone, CSS + HTML + JS)
        self.assertIn("if (kind !== 'awake') { setMenu(false); volClose(); }", JS)

    def test_one_line_says_double_tap_to_wake(self) -> None:
        note = _block(JS, "function paintNote(kind) {", 1700)
        self.assertIn("const text = kind === 'saver' ? 'Double tap to wake'", note)
        self.assertIn(": 'Double tap to turn on';", note)
        self.assertIn("waking ? 'Turning on…'", note)
        self.assertIn("const hint = text.startsWith('Double tap');", note)
        self.assertIn("note.classList.toggle('hint', hint);", note)
        # Awake, it keeps its words so they can leave as the page goes.
        self.assertIn("if (kind === 'awake') return;", note)
        self.assertIn(".rest-note.hint { font-size: 12px; font-weight: 700; letter-spacing: .22em; text-transform: uppercase; }", CSS)
        self.assertIn("paintNote(next);", JS)


class TheDoubleTap(unittest.TestCase):
    def test_two_taps_close_in_time_and_place_wake_or_turn_on(self) -> None:
        down = _block(JS, "restBox.addEventListener('pointerdown', e => {", 600)
        self.assertIn("if (!prev || at.t - prev.t > 400 || Math.hypot(at.x - prev.x, at.y - prev.y) > 48) return;", down)
        self.assertIn("eatLift(); haptic();", down)
        self.assertIn("if (rest === 'saver') wakeNow(); else turnOnNow();", down)

    def test_one_tap_is_only_the_first_and_a_swipe_is_nothing(self) -> None:
        up = _block(JS, "restBox.addEventListener('pointerup', e => {", 600)
        self.assertIn("if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 12 && performance.now() - d.t < 500) {", up)
        self.assertIn("restTap = d;", up)
        self.assertIn("} else restTap = null;", up)
        self.assertNotIn("themeStep", up)
        # The keyboard's left and right still walk the themes.
        self.assertIn("if (key === 'left' || key === 'right') themeStep(key === 'left' ? -1 : 1);", JS)

    def test_the_hidden_buttons_do_the_same(self) -> None:
        self.assertIn("onPress($('#wake'), wakeNow);", JS)
        self.assertIn("$('#turn-on').addEventListener('click', turnOnNow);", JS)


class TheMotion(unittest.TestCase):
    def test_framer_motion_is_served_with_the_remote(self) -> None:
        import server
        self.assertIn("/motion.js", server.REMOTE_ASSETS)
        self.assertLess(HTML.index('src="/motion.js?v=__REMOTE_VERSION__" defer'), HTML.index('src="/remote.js?v='))
        motion = (WEB / "motion.js").read_text()
        self.assertTrue(motion.startswith("/* Framer Motion 11."))
        self.assertIn("var Motion=", motion)
        self.assertLess(len(motion), 30_000)
        self.assertIn("export { animate } from 'framer-motion/dom/mini';", (ROOT / "tools" / "motion_build.sh").read_text())
        # No page of its own is built in, and the island's address does not
        # carry it: without it the page simply arrives whole.
        self.assertIn("if (!Fm || calm.matches || first ||", JS)

    def test_each_move_is_a_framer_spring_and_lets_go_after(self) -> None:
        fm = _block(JS, "function fm(nodes, frames", 900)
        self.assertIn("const go = {type: Fm.spring, bounce: 0, ...how,", fm)
        # A fade never bounces.
        self.assertIn("Fm.animate(n, frames, {...go, opacity: {...go, bounce: 0}})", fm)
        self.assertIn(".then(() => { if (gen === restGen) letGo(n); })", fm)
        still = _block(JS, "function restStill() {", 300)
        self.assertIn("for (const a of n.getAnimations()) a.cancel();", still)
        self.assertIn("[...restHeld.keys()].forEach(letGo);", still)
        self.assertIn("restStill();", _block(JS, "function restAt(kind) {", 200))
        for gone in ("function sprung(", "function springFrame(", "restRing(", "restBurst(", "rest-ring", "GLIDE"):
            self.assertNotIn(gone, JS + CSS)

    def test_wake_gathers_the_words_into_home_and_opens_the_bar_out_of_it(self) -> None:
        wake = _block(JS, "function restWake() {", 2000)
        self.assertIn("const gather = Fm.stagger(.014, {from: 'center'});", wake)
        self.assertIn("`translate(${to[i].x}px, ${to[i].y}px) scale(.2)`", wake)
        self.assertIn("fm([home], {transform: ['scale(.3)', 'none'], opacity: [0, 1]}, {top: true, visualDuration: .5, bounce: .28, delay: .2});", wake)
        self.assertIn("`translateX(${away[i].x}px) scale(.5)`, 'none'", wake)
        self.assertIn("fm([$('.wall')], {transform: ['scale(1.04)', 'none']}, {visualDuration: 1.2});", wake)
        # Home's rows rise out of a blur, but glass never blurs.
        self.assertIn("n.matches('.glass') || n.querySelector('.glass') ? {} : {filter: ['blur(6px)', 'blur(0px)']}", wake)
        self.assertIn("delay: Math.min(.66, .34 + i * .028)", wake)
        self.assertIn(".resting .wall { transform: scale(1.04); }", CSS)

    def test_sleep_folds_the_bar_into_home_and_the_words_come_out(self) -> None:
        sleep = _block(JS, "function restSleep(kind) {", 1600)
        self.assertIn("`translateX(${away[i].x}px) scale(.5)`], opacity: [1, 1, 0]}, {seen: true", sleep)
        self.assertIn("fm([home], {transform: ['none', 'scale(.3)'], opacity: [1, 0]}, {seen: true, top: true", sleep)
        self.assertIn("const out = Fm.stagger(.022, {from: 'center', startDelay: .34});", sleep)
        self.assertIn("`translate(${from[i].x}px, ${from[i].y}px) scale(.2)`, 'none'", sleep)

    def test_the_words_are_a_span_a_letter_and_read_the_same(self) -> None:
        note = _block(JS, "function paintNote(kind) {", 1500)
        self.assertIn("const word = w => el('span', {class: 'word'}, ...[...w].map(c => el('span', {class: 'ch'}, c)));", note)
        self.assertIn("text.split(' ').flatMap((w, i) => i ? [' ', word(w)] : [word(w)])", note)
        self.assertIn(".rest-note .word, .rest-note .ch { display: inline-block; }", CSS)
        # One tap sends a ripple along them.
        up = _block(JS, "restBox.addEventListener('pointerup', e => {", 600)
        self.assertIn("fm(letters(), {transform: ['none', 'translateY(-6px)', 'none']}", up)

    def test_a_new_room_or_the_page_opening_arrives_whole(self) -> None:
        paint = _block(JS, "function paintRest(want) {", 1600)
        self.assertIn("first = !restRoom || !restKnown || performance.now() < 1500", paint)
        self.assertIn("if (!Fm || calm.matches || first || otherRoom || cameBack || document.hidden || (was !== 'awake' && next !== 'awake')) { restAt(next); return; }", paint)

    def test_paint_face_and_show_both_repaint_the_page(self) -> None:
        self.assertIn("    faceWant = want;\n    paintRest(want);\n  }", JS)
        self.assertIn("    paintRest(faceWant);\n    boxes.forEach(arrive);", JS)


if __name__ == "__main__":
    unittest.main()
