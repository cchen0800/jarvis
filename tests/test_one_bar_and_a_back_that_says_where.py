"""The phone remote's app screens, built 2026-10-26.

Chris, 2026-10-25: "a lot of it is not intuitive. Youtube prime video etc".
Then, on the drawings (https://claude.ai/artifact/AuWje9c4apn5KfRSWCqxZF):
"home button shouldn't be bigger, but it should be prominent like separated
out", "back button is confusing and is hard to expect what it will go back
to", "condense the sliders at the bottom ... maybe one that expands out and
lets you select the mode", and of the Now card "a waste of space".

Then, on three more drawings (https://claude.ai/artifact/523P5AiK4KX5z8aXGu6g9Y):
"hub but make the home button part of it". One strip of glass, Home in the
middle of it, and the screens rising out of their key. Then, 2026-10-27:
"more slim option", icons only: the keys have no names, and a small tag
over Back names the place it goes. Then "a little too slim make it normal
menu bar size": the strip is 56 px.

What these hold:
- One bar: the screen key opens the screens, a pick closes them.
- Back says where it goes, and only what the TV said.
- A video keeps the face it starts on; the small player sits under it.
- Full screen is one key that says what a press does.
- No card at the top: the app's name sits in the top row.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "remote.js").read_text()
HTML = (WEB / "remote.html").read_text()
CSS = (WEB / "remote.css").read_text()


class TheOneBar(unittest.TestCase):
    def test_the_screen_key_steps_through_tv_tj_and_settings(self) -> None:
        # Chris, 2026-12-18: "that left button needs to cycle between TV, TJ
        # and settings". Lights has its own key, so it is not a step, and it
        # is gone from the screens.
        self.assertIn("const CYCLE = ['tv', 'tj', 'settings'];", JS)
        self.assertIn("CYCLE[(CYCLE.indexOf(panel) + 1) % CYCLE.length]", JS)
        self.assertIn("modeKey.addEventListener('click', () => { haptic(); setMenu(false); show(nextScreen()); });", JS)
        bar = HTML[HTML.index('<nav id="bar"'):HTML.index("</nav>", HTML.index('<nav id="bar"'))]
        self.assertNotIn('data-tab="lights"', bar)
        for tab in ("tv", "tj", "settings"):
            self.assertIn(f'data-tab="{tab}"', bar)

    def test_a_laptop_picks_from_the_row(self) -> None:
        self.assertIn("if (panel !== tab) show(tab);", JS)
        self.assertIn("menuTimer = setTimeout(() => setMenu(false), calm.matches ? 0 : 160);", JS)
        self.assertIn(".foot:not(.menu-open) .bar { visibility: hidden;", CSS)
        self.assertIn(".foot:not(.menu-open) .bar button { pointer-events: none;", CSS)

    def test_a_tap_anywhere_else_or_escape_puts_them_away(self) -> None:
        self.assertIn("if (screensOpen() && !e.target.closest('#bar, #mode-key, #lights-key')) setMenu(false);", JS)
        self.assertIn("if (e.key === 'Escape' && screensOpen())", JS)

    def test_the_screen_key_wears_the_open_screen(self) -> None:
        self.assertIn("const TAB_ICONS = {tv: 'tv', lights: 'bulb', tj: 'paw', settings: 'sliders'};", JS)
        self.assertIn("setIcon($('#mode-icon'), on === 'lights' ? 'grid' : TAB_ICONS[on]);", JS)
        # It says the open screen and the next one to a screen reader.
        self.assertIn("modeKey.setAttribute('aria-label', 'On ' + TAB_NAMES[on] + '. Go to ' + TAB_NAMES[nextScreen()]);", JS)
        # A meal TJ missed shows on the key while the screens are shut.
        self.assertIn("$('#mode-key').classList.toggle('alert', on);", JS)

    def test_a_laptop_keeps_the_screens_open_over_the_right_column(self) -> None:
        wide = CSS[CSS.index("@media (min-width: 960px) {\n  :root {"):]
        wide = wide[:wide.index("\n}\n")]
        self.assertIn(".mode-key, .menu-veil { display: none; }", wide)
        self.assertIn("flex-direction: row;", wide)
        self.assertIn("open = Boolean(open) && !wide;", JS)

    def test_back_home_and_the_volume_work_the_tv_from_every_screen(self) -> None:
        # They are in the bar, outside every panel.
        main = HTML[HTML.index("<main"):HTML.index("</main>")]
        for key in ('id="back-key"', 'id="home-key"', 'id="vol-key"'):
            self.assertNotIn(key, main)
            self.assertIn(key, HTML)


class BackSaysWhereItGoes(unittest.TestCase):
    def test_the_words_come_from_the_tv_or_back_says_only_back(self) -> None:
        body = JS[JS.index("function paintBack()"):]
        body = body[:body.index("\n  }\n")]
        self.assertIn("let to = '', name = 'Back';", body)
        self.assertIn("b && b.to && appOpen()", body)
        self.assertIn("to = 'Back to'; name = String(b.to);", body)

    def test_after_a_press_that_can_change_the_page_the_phone_looks_again_soon(self) -> None:
        # Back's words lagged a page change by 3.5 s on the real chain: the
        # phone waited for its next three-second read.
        self.assertIn("(a.key === 'enter' || a.key === 'back')))) pollSoon(700, 1600);", JS)

    def test_with_the_comments_open_back_closes_them(self) -> None:
        self.assertIn("if (commentsOn()) { to = 'Close'; name = 'Close'; }", JS)
        # The arrow turns into a cross.
        self.assertIn("setIcon($('#back-icon'), to === 'Close' ? 'x' : 'back');", JS)
        self.assertIn("if (key === 'back' && commentsOn()) { commentsToggle(); return; }", JS)
        # The words change the moment the comments open or close.
        paint = JS[JS.index("function paintComments()"):]
        self.assertIn("paintBack();", paint[:paint.index("\n  }\n")])

    def test_the_place_is_a_small_tag_over_the_arrow(self) -> None:
        key = HTML[HTML.index('id="back-key"'):]
        key = key[:key.index("</button>")]
        self.assertIn('class="back-tag" id="back-name"', key)
        # The tag shows only when the TV names a place, not for a plain
        # Back and not for Close (the cross says that).
        self.assertIn("k.classList.toggle('says', to === 'Back to');", JS)
        self.assertIn(".back-key.says .back-tag { opacity: 1;", CSS)
        tag = CSS[CSS.index(".back-tag {"):]
        tag = tag[:tag.index("\n")]
        self.assertIn("bottom: calc(100% + 8px);", tag)
        self.assertIn("opacity: 0;", tag)
        self.assertIn("white-space: nowrap; overflow: hidden; text-overflow: ellipsis;", tag)
        # It is not glass: glass inside the strip's glass shows clear.
        self.assertNotIn("backdrop-filter", tag)
        # The open screens cover it, so it steps out while they are up.
        self.assertIn(".foot.menu-open .back-key .back-tag { opacity: 0; }", CSS)


class TheStrip(unittest.TestCase):
    """Chris, 2026-10-26: "hub but make the home button part of it". Then,
    2026-10-27: "more slim option", icons only, then "normal menu bar
    size"."""

    def foot(self) -> str:
        return HTML[HTML.index('<div class="foot" id="foot">'):HTML.index('<nav id="bar"')]

    def test_the_strip_is_menu_bar_size_with_icons_only_and_home_in_the_middle(self) -> None:
        strip = self.foot()
        strip = strip[strip.index('id="key-strip"'):]
        self.assertNotIn("dk-name", strip)
        self.assertNotIn("dk-name", CSS)
        self.assertIn(".strip { flex: 1 1 auto; min-width: 0; height: 56px;", CSS)
        self.assertIn(".dk { flex: 1 1 0; min-width: 0; height: 48px;", CSS)
        # The page above the strip keeps the same air over the bar.
        self.assertIn("bottom: calc(var(--bottom) + 66px); }", CSS)
        order = [strip.index(k) for k in ('class="keys keys-left"', 'id="home-key"', 'id="keys-right"')]
        self.assertEqual(order, sorted(order))
        # Home is part of the strip: no glass of its own, a ring in the room's colour.
        self.assertIn('<button type="button" class="home-key" id="home-key"', strip)
        self.assertIn("color: var(--accent); border: 1.5px solid", CSS)

    def test_the_strip_stays_while_the_tv_sleeps(self) -> None:
        # Until 2026-11-03 the strip folded into Home while the TV slept.
        # Since 2026-11-06 the wake page is back, and the strip stays on it
        # (tests/test_the_remote_stays_awake.py).
        self.assertNotIn("keyStrip", JS)
        self.assertIn(".resting :is(.top > :not(#power), .panel.tv) { visibility: hidden; }", CSS)

    def test_the_two_groups_take_half_the_strip_each(self) -> None:
        # So Home stays in the middle whatever Back's name is, and Back is
        # no bigger than any other key ("the back button is too big").
        self.assertIn(".keys { flex: 1 1 0; min-width: 0;", CSS)
        self.assertIn(".dk { flex: 1 1 0; min-width: 0;", CSS)

    def test_the_screens_rise_out_of_their_key_as_a_column(self) -> None:
        phone = CSS[CSS.index("@media (max-width: 959px) {\n  .bar {"):]
        phone = phone[:phone.index("\n}\n")]
        self.assertIn("flex-direction: column-reverse;", phone)
        self.assertIn("transform: translate(calc(0px - var(--lean)), calc(67px + var(--i) * 62px)) scale(.4);", phone)
        # Each glass disc fades on its own: a fade on a box that holds
        # glass turns the glass clear.
        self.assertIn(".foot:not(.menu-open) .bar :is(.tab-disc, .tab-name) { opacity: 0;", phone)
        self.assertNotIn("opacity", phone[:phone.index(".bar .thumb")])
        # A laptop keeps its row of pills: the disc steps aside.
        wide = CSS[CSS.index("@media (min-width: 960px) {\n  :root {"):]
        self.assertIn(".tab-disc { display: contents; }", wide[:wide.index("\n}\n")])


class AVideoKeepsItsFace(unittest.TestCase):
    def test_no_face_swaps_when_a_video_starts(self) -> None:
        now = JS[JS.index("function faceNow()"):]
        now = now[:now.index("\n  }\n")]
        self.assertNotIn("'video'", now)
        self.assertIn("if (s.media && s.media.kind === 'music') return 'music';", now)

    def test_the_small_player_holds_the_keys_used_most(self) -> None:
        # The log, 2026-10-04 to 10-25: back 10 s (Netflix 44), Next
        # (YouTube 73), Pause and Full screen (YouTube 61).
        player = HTML[HTML.index('id="player"'):]
        player = player[:player.index('id="pl-bar"')]
        for key in ('data-media-press="back"', 'data-media-press="toggle"', 'data-media-press="forward"',
                    'data-media="next"', 'data-media="fullscreen"', 'id="player-open"'):
            self.assertIn(key, player)
        # It sits outside the faces, so it stays while the pad or the list does.
        faces = HTML[HTML.index('id="faces"'):HTML.index('id="offers"')]
        self.assertNotIn('id="player"', faces)

    def test_the_whole_player_opens_from_the_small_one_and_goes_with_the_video(self) -> None:
        self.assertIn("$('#player-open').addEventListener('click', () => { under = shown === 'pad' ? 'pad' : ''; shown = 'player';", JS)
        self.assertIn("if (shown === 'player' && !videoOn()) shown = under;", JS)
        self.assertIn("shown === 'player' ? 'video' : face", JS)

    def test_done_goes_back_to_the_pad_the_player_was_opened_over(self) -> None:
        # The real chain, 2026-10-26: a pad opened on YouTube, a look at the
        # whole player, and Done dropped the pad for the list.
        self.assertIn("$('#player-done').addEventListener('click', () => { shown = under;", JS)

    def test_the_pad_opens_over_another_face_and_its_x_puts_it_away(self) -> None:
        self.assertNotIn('id="pad-key"', HTML)
        self.assertEqual(HTML.count("data-pad-open"), 4)   # YouTube, a feed, the music, Spotify's library
        self.assertIn("$('#pad-close').hidden = shown !== 'pad';", JS)


class FullScreenIsOneKey(unittest.TestCase):
    def test_one_key_that_says_what_a_press_does(self) -> None:
        self.assertNotIn('data-media="exit_fullscreen"', HTML)
        self.assertIn("mediaPress(verb === 'fullscreen' && here().media?.fullscreen ? 'exit_fullscreen' : verb);", JS)
        self.assertIn("word = full ? 'Exit full screen' : 'Full screen'", JS)
        self.assertIn("setIcon(b.querySelector('use'), full ? 'shrink' : 'expand');", JS)


class NoCardAtTheTop(unittest.TestCase):
    def test_the_app_sits_in_the_top_row(self) -> None:
        top = HTML[HTML.index('<header class="top">'):HTML.index("</header>")]
        for part in ('id="now-badge"', 'id="room-name"', 'id="now-sub"', 'id="now-title"', 'id="power"'):
            self.assertIn(part, top)
        self.assertNotIn("now-bar", HTML + CSS + JS)
        self.assertNotIn('class="glass now"', HTML)

    def test_from_another_screen_the_name_brings_the_tv_back(self) -> None:
        click = JS[JS.index("$('#now').addEventListener('click'"):]
        click = click[:click.index("\n  });")]
        self.assertIn("if (!tvOpen()) {", click)
        self.assertIn("show('tv');", click)


class TheFeedIsACard(unittest.TestCase):
    def test_a_swipe_up_is_the_next_video_and_a_tap_pauses(self) -> None:
        self.assertIn("if (Math.abs(dy) >= 36 && Math.abs(dy) > Math.abs(dx)) {", JS)
        self.assertIn("const next = dy < 0;", JS)
        self.assertIn('id="feed-card" tabindex="0" role="application"', HTML)
        self.assertRegex(CSS, re.compile(r"\.feed-card \{[^}]*touch-action: none;"))


if __name__ == "__main__":
    unittest.main()


class AMovingFingerIsNoHold(unittest.TestCase):
    def test_a_tile_or_chip_hold_ends_when_the_finger_moves(self) -> None:
        # A slow swipe across the apps opened the tile it began on: a touch
        # stays on its tile, and the 0.6 s hold never looked at the finger.
        tile = JS[JS.index("function appTile("):JS.index("function appTile(") + 1600]
        self.assertIn("b.addEventListener('pointermove', e => { if (from && Math.hypot(e.clientX - from.x, e.clientY - from.y) > 10) clearTimeout(hold); });", tile)
        self.assertIn("Math.hypot(e.clientX - from.x, e.clientY - from.y) > 10) clearTimeout(holdTimer); });", JS)


class TheOffFaceIsOneButton(unittest.TestCase):
    def test_no_apps_to_open_with_turn_on(self) -> None:
        # Chris, 2026-10-26: "remove the apps suggestions to open at launch".
        self.assertNotIn('id="wake-apps"', HTML)
        self.assertNotIn("Turn on and open", HTML)
        self.assertNotIn("$('#wake-apps')", JS)
        # The wake page's Turn on is a hidden button for VoiceOver only.
        self.assertIn('<button type="button" class="sr-only" id="turn-on">Turn on</button>', HTML)
