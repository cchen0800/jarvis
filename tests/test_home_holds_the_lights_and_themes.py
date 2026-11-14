"""Home on the phone: fewer apps, the lights and the themes, and every
YouTube video full screen.

Chris, 2026-10-28: "when I open a YouTube video, it should automatically
open to full screen in the youtube app. Also the home screen of the app.
Which currently shows all the different apps on TV should include settings
for the lights as well as the themes. minimize the amount of apps shown and
move the lights and themes to this section as these are frequently used and
relatively inaccessible at the moment."

- Home shows the six apps he opens most. The rest wait under "All".
- Under them: the room's looks (one tap sets every light, and All off), then
  a row of screensaver themes (one tap uses it). Each name opens its whole
  screen.
- Every YouTube video goes full screen once it plays, however it opened.
  Before, only a pick from the phone's own list did. In the week before,
  Resume left 7 of 13 videos small.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "remote.js").read_text()
HTML = (ROOT / "web" / "remote.html").read_text()


def full_screen_rule() -> str:
    """fullKey, fullBase and fullWhenPlaying, cut out of remote.js."""
    start = JS.index("  const fullKey = ")
    end = JS.index("\n  }\n", JS.index("  function fullWhenPlaying(")) + 4
    return JS[start:end]


class HomeTests(unittest.TestCase):
    def test_home_shows_the_six_apps_he_opens_most(self) -> None:
        self.assertIn("const FIRST_APPS = ['netflix', 'youtube', 'hbo', 'prime', 'tiktok', 'instagram']", JS)

    def test_the_lights_and_the_themes_sit_under_the_apps(self) -> None:
        at = [HTML.index(f'id="{n}"') for n in ("apps", "home-looks", "home-themes", "own-head")]
        self.assertEqual(at, sorted(at), "apps, then looks, then themes, then Play")
        self.assertIn('id="home-all-lights"', HTML)

    def test_each_name_opens_its_whole_screen(self) -> None:
        self.assertIn("$('#home-lights').addEventListener('click', () => { haptic(); show('lights'); });", JS)
        self.assertIn("if (LOCK) show('settings'); else openGallery();", JS, "a guest has no Themes page")

    def test_a_tap_does_what_it_does_on_the_full_screens(self) -> None:
        self.assertIn("onclick: () => applyLook(p, b)", JS)
        self.assertIn("onclick: () => { haptic(); pickSaver(t); }", JS)
        self.assertIn("for (const b of [$('#all-lights'), $('#home-all-lights')])", JS)

    def test_the_picture_behind_is_soft_while_the_remote_is_awake(self) -> None:
        # Chris, 2026-10-28: "Blur ... background more. a lot of the stuff is
        # not as visible like the icons against the back."
        css = (ROOT / "web" / "remote.css").read_text()
        self.assertIn('<div class="haze" aria-hidden="true"></div>\n<div class="scrim"', HTML)
        rule = css[css.index(".haze {"):css.index("\n", css.index(".haze {"))]
        self.assertIn("backdrop-filter: blur(40px)", rule)
        self.assertIn("var(--scrim)", rule, "a brighter picture gets a darker layer")
        self.assertIn('body[data-open="none"] .haze, .resting .haze { opacity: 0; }', css,
                      "asleep and on the bare picture, the theme is sharp")

    def test_the_themes_row_starts_at_the_theme_in_use(self) -> None:
        body = JS[JS.index("function paintHomeThemes()"):JS.index("$('#home-gallery')")]
        self.assertIn("const on = fresh && box.querySelector('[aria-pressed=\"true\"]');", body)

    def test_home_reads_the_lights_once(self) -> None:
        # A read of the room asks Govee's cloud for some lights, and Govee
        # answers ten calls a minute for a light.
        body = JS[JS.index("function homeLightsRead()"):JS.index("let homeLooksKey")]
        self.assertIn("if (!s.lightsRead && !loading[room.key]) loadLights();", body)
        self.assertNotIn("setInterval", body)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class FullScreenTests(unittest.TestCase):
    """The rule itself, run in node with a pretend room."""

    def run_steps(self, steps: list, looks: bool = False) -> list:
        # `looks`: the quick looks asked for instead of the presses sent.
        script = ("let room = 'bedroom'; const sent = [], soon = [];\n"
                  "const send = a => sent.push(a.verb);\n"
                  "const readMediaSoon = ms => soon.push(ms);\n"
                  + full_screen_rule() +
                  "\nconst s = {}, out = [];\n"
                  f"for (const [kind, x] of {json.dumps(steps)}) {{\n"
                  "  if (kind === 'status') { s.status = x; fullBase(s); }\n"
                  "  else fullWhenPlaying('bedroom', s, x);\n"
                  f"  out.push({'soon' if looks else 'sent'}.length);\n"
                  "}\n"
                  "console.log(JSON.stringify(out));\n")
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        return json.loads(done.stdout)

    @staticmethod
    def video(title: str, full: bool = False, paused: bool = False, at: int = 5) -> list:
        return ["media", {"app": "youtube", "title": title + " · A channel", "fullscreen": full, "paused": paused, "at": at}]

    HOME = ["status", {"app": None, "url": None}]
    YOUTUBE = ["status", {"app": "youtube", "url": "https://www.youtube.com/watch?v=a"}]

    def test_a_video_opened_from_the_tv_home_goes_full_screen_once(self) -> None:
        self.assertEqual(self.run_steps([self.HOME, self.video("A"), self.video("A"), self.video("A")]), [0, 1, 1, 1])

    def test_it_waits_until_the_video_plays(self) -> None:
        self.assertEqual(self.run_steps([self.HOME, self.video("A", paused=True), self.video("A")]), [0, 0, 1])

    def test_it_waits_until_the_video_has_played_a_second(self) -> None:
        # Chris, 2026-10-28: "youtube does not play on full screen". The phone
        # pressed at 0:00, and the bedroom's video stayed small.
        self.assertEqual(self.run_steps([self.HOME, self.video("A", at=0), self.video("A", at=2)]), [0, 0, 1])

    def test_a_starting_video_is_looked_at_again_soon(self) -> None:
        # The four-second read left a new video small for most of its
        # opening (Chris, 2026-11-13). A video that has not reached a second
        # is looked at every 400 ms until it has.
        self.assertEqual(self.run_steps([self.HOME, self.video("A", at=0),
                                         self.video("A", at=0)], looks=True), [0, 1, 2])
        # A paused one is his doing: nothing is waiting for it.
        self.assertEqual(self.run_steps([self.HOME, self.video("A", paused=True)], looks=True), [0, 0])
        # One that plays needs no second look.
        self.assertEqual(self.run_steps([self.HOME, self.video("A", at=5)], looks=True), [0, 0])

    def test_a_video_stuck_at_zero_stops_being_looked_at(self) -> None:
        steps = [self.HOME] + [self.video("A", at=0)] * 60
        self.assertEqual(self.run_steps(steps, looks=True)[-1], 50)

    def test_the_video_on_when_the_phone_opens_is_left_as_it_is(self) -> None:
        self.assertEqual(self.run_steps([self.YOUTUBE, self.video("A"), self.video("A")]), [0, 0, 0])

    def test_the_next_video_after_that_goes_full_screen(self) -> None:
        self.assertEqual(self.run_steps([self.YOUTUBE, self.video("A"), self.video("B")]), [0, 0, 1])

    def test_a_video_taken_out_of_full_screen_stays_out(self) -> None:
        self.assertEqual(self.run_steps([self.HOME, self.video("A"), self.video("A", full=True),
                                         self.video("A")]), [0, 1, 1, 1])

    def test_a_late_read_of_the_video_before_calls_nothing_off(self) -> None:
        # The old rule ended its wait on any read that said full screen.
        self.assertEqual(self.run_steps([self.HOME, self.video("A", full=True), self.video("B")]), [0, 0, 1])

    def test_the_same_video_after_back_is_new_again(self) -> None:
        self.assertEqual(self.run_steps([self.HOME, self.video("A"), ["media", None], self.video("A")]), [0, 1, 1, 2])

    def test_a_short_is_left_alone(self) -> None:
        shorts = ["status", {"app": "youtube", "url": "https://www.youtube.com/shorts/abc"}]
        self.assertEqual(self.run_steps([self.HOME, shorts, self.video("A")]), [0, 0, 0])

    def test_another_app_is_left_alone(self) -> None:
        netflix = ["media", {"app": "netflix", "title": "Severance", "fullscreen": False, "paused": False}]
        self.assertEqual(self.run_steps([self.HOME, netflix]), [0, 0])

    def test_the_ad_and_the_film_after_it_are_one_video(self) -> None:
        # During an ad the title has no channel after it.
        ad = ["media", {"app": "youtube", "title": "A", "fullscreen": False, "paused": False, "at": 3}]
        self.assertEqual(self.run_steps([self.HOME, ad, self.video("A")]), [0, 1, 1])


if __name__ == "__main__":
    unittest.main()
