"""The phone's volume slider clicks at every level, and blurs the page behind it.

Chris, 2026-10-12: "on the volume slider, I want to hear a click, or I wanna
feel a haptic every time I go up an increment. The same volume slider should
have the same liquid glass effect where the rest of the background is blurred
and when I hit it you know the only the volume slider is in focus."

It used to buzz once in five levels, and only inside the iPhone app. A web
page cannot buzz while a finger slides (iOS buzzes only for a tap of its
own), so the website plays a short click and the app buzzes.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


class TheSliderClicks(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()

    def body(self, name: str) -> str:
        start = self.js.index(f"function {name}(")
        return self.js[start:self.js.index("\n  }\n", start)]

    def test_every_level_ticks_not_one_in_five(self) -> None:
        target = self.body("volTarget")
        self.assertIn("volTick(", target)
        self.assertNotIn("/ 5", target)

    def test_a_room_with_no_number_ticks_for_each_key(self) -> None:
        self.assertEqual(self.body("volSteps").count("volTick()"), 2)

    def test_the_app_buzzes_and_the_website_clicks(self) -> None:
        tick = self.body("volTick")
        self.assertLess(tick.index("if (APP) { haptic(); return; }"), tick.index("createBufferSource"))

    def test_a_fast_slide_does_not_stack_clicks(self) -> None:
        self.assertIn("now - volClick.at < VOL_CLICK_GAP_MS", self.body("volTick"))

    def test_the_sound_starts_on_a_finger_that_lifts(self) -> None:
        """iOS starts sound from a tap that ends, never from a touch that
        begins, and a slide begins with one."""
        line = next(l for l in self.js.splitlines() if "addEventListener(t, volSound" in l)
        for kind in ("'pointerup'", "'touchend'", "'click'"):
            self.assertIn(kind, line)

    def test_it_never_takes_the_phones_sound_from_music(self) -> None:
        """A `playback` audio session would stop Spotify on the phone and
        ignore the silent switch."""
        self.assertNotIn("audioSession", self.js)


class TheRestOfThePageGoesOutOfFocus(unittest.TestCase):
    def setUp(self) -> None:
        self.css = (WEB / "remote.css").read_text()
        self.html = (WEB / "remote.html").read_text()
        self.js = (WEB / "remote.js").read_text()

    def rule(self, selector: str) -> str:
        return next(l for l in self.css.splitlines() if l.startswith(selector + " {"))

    def test_a_veil_blurs_the_page_under_the_slider(self) -> None:
        veil = self.rule(".vol-veil")
        self.assertIn("backdrop-filter: blur(", veil)
        self.assertIn("inset: 0", veil)
        self.assertLess(self.html.index('id="vol-veil"'), self.html.index('id="vol-pop"'))

    def test_the_slider_is_above_the_veil_and_is_glass(self) -> None:
        z = lambda sel: int(re.search(r"z-index: (\d+)", self.rule(sel)).group(1))
        self.assertGreater(z(".vol-pop"), z(".vol-veil"))
        self.assertIn('class="vol-pop glass"', self.html)

    def test_a_tap_under_the_veil_still_reaches_its_key(self) -> None:
        self.assertIn("pointer-events: none", self.rule(".vol-veil"))

    def test_the_veil_comes_and_goes_with_the_slider(self) -> None:
        self.assertIn("volVeil.hidden = false;", self.js)
        self.assertIn("volPop.hidden = volVeil.hidden = true;", self.js)


if __name__ == "__main__":
    unittest.main()
