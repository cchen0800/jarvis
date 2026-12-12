"""The phone remote while the TV sleeps.

Chris, 2026-11-03: "remove the tap to wake, allow the menu bar in the bottom
of the screen so that way we can change the lights to either room". From
2026-10-26 the phone showed only the theme's picture and "Double tap to
wake" while a TV slept, with no top row and no bar, so with both TVs asleep
he could not reach Lights or the other room.

Chris, 2026-11-06: "Bring back the tab to wake and just add a feature that
allows me to use the menu bar at the bottom still." So the wake page is
back, and the bar lies on it and works.

What these hold:
- The wake page: the picture and one line, "Double tap to wake" (or to
  turn on). The top row and Home's page step away. The bar stays.
- A double tap anywhere above the bar wakes the TV or turns it on. Its
  click is eaten, so no app opens under the finger.
- The bar opens Lights, TJ and Settings, and the room key changes room,
  with the TV asleep. Another screen covers the wake page.
- The power key still turns an off TV on in one tap, and Hands off says
  why it cannot.
- The background never falls to black: the room's last picture, kept small
  on the phone, lies under the poster, and a poster that does not come or
  is blank gives way to the next picture.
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


class TheWakePage(unittest.TestCase):
    def test_the_page_is_back_after_main_and_before_the_bar(self) -> None:
        self.assertIn('<section class="rest" id="rest" aria-label="TV asleep">', HTML)
        # The bar comes after it in the page, so it lies on top and takes
        # its own taps.
        self.assertLess(HTML.index("</main>"), HTML.index('id="rest"'))
        self.assertLess(HTML.index('id="rest"'), HTML.index('<div class="foot" id="foot">'))
        self.assertIn('<script src="/motion.js?v=__REMOTE_VERSION__" defer></script>', HTML)

    def test_the_bar_stays_and_the_rest_steps_away(self) -> None:
        self.assertIn(".resting :is(.top > :not(#power), .panel.tv) { visibility: hidden; }", CSS)
        self.assertNotIn(".resting .foot", CSS)
        self.assertNotIn(":not(.bar)", CSS)
        # Nothing on the wake page closes the screens menu or the volume.
        rest_at = _block(JS, "function restAt(kind) {", 300)
        self.assertNotIn("setMenu(false)", rest_at)

    def test_only_the_tv_screen_rests(self) -> None:
        fn = _block(JS, "function paintRest() {", 400)
        self.assertIn("const open = tvOpen(), sleeping = face === 'off' || face === 'screensaver';", fn)
        self.assertIn("const next = !open || !sleeping || shown ? 'awake' : face === 'off' ? 'off' : 'saver';", fn)
        # Opening Lights from the bar, or coming back, repaints it.
        show = _block(JS, "function show(next) {", 1800)
        self.assertIn("paintRest();", show)
        self.assertIn("    faceWant = want;\n    paintRest();", JS)

    def test_one_line_says_double_tap(self) -> None:
        note = _block(JS, "function paintNote(kind) {", 1400)
        self.assertIn("const text = kind === 'saver' ? 'Double tap to wake'", note)
        self.assertIn(": 'Double tap to turn on';", note)
        self.assertIn("waking ? 'Turning on…'", note)
        self.assertIn(".rest-note.hint { font-size: 12px; font-weight: 700; letter-spacing: .22em; text-transform: uppercase; }", CSS)
        # Above the bar, not behind it.
        self.assertIn("bottom: calc(var(--bottom) + 92px)", CSS)

    def test_a_double_tap_wakes_and_eats_its_click(self) -> None:
        down = _block(JS, "restBox.addEventListener('pointerdown', e => {", 600)
        self.assertIn("if (!prev || at.t - prev.t > 400 || Math.hypot(at.x - prev.x, at.y - prev.y) > 48) return;", down)
        self.assertIn("eatLift(); haptic();", down)
        self.assertIn("if (rest === 'saver') wakeNow(); else turnOnNow();", down)

    def test_the_moves_are_framer_motion_and_let_go(self) -> None:
        self.assertIn("const Fm = window.Motion;", JS)
        self.assertIn("Fm.animate(n, frames, {...go, opacity: {...go, bounce: 0}}).then(() => { if (gen === restGen) letGo(n); });", JS)

    def test_the_picture_is_sharp_while_asleep(self) -> None:
        self.assertIn('body[data-open="none"] .haze, .resting .haze { opacity: 0; }', CSS)

    def test_off_and_the_screensaver_show_home_under_it(self) -> None:
        self.assertIn("const homeFace = () => face === 'home' || face === 'screensaver' || face === 'off';", JS)
        self.assertIn("const want = shown === 'apps' || homeFace() ? 'home'", JS)
        self.assertIn("body.dataset.face = face;", JS)


class TheTopRowSaysIt(unittest.TestCase):
    def test_off_and_why(self) -> None:
        now = _block(JS, "function paintNow() {", 2600)
        self.assertIn("title = s.pending.on ? 'Waking the TV…' : 'Turning the TV off…';", now)
        self.assertIn("'TV is off'", now)
        self.assertIn("tv && tv.wake === 'failed' ? 'It did not turn on'", now)
        self.assertIn("!(tv.can_wake && room.key === 'bedroom') ? 'The TV is not answering'", now)
        self.assertIn("const lost = room.key === 'living' ? 'Start Jarvis on its desktop' : '';", now)
        self.assertIn("'P3 not answering'", now)
        # The screensaver names its theme.
        self.assertIn("ic = 'moon'; title = 'Screensaver'; sub = saverName();", now)

    def test_a_bedroom_tv_that_cannot_be_woken_says_so_on_every_face(self) -> None:
        fn = _block(JS, "function elsewhereText() {", 700)
        self.assertIn("tv.reachable === false && !tv.can_wake ? 'The TV is not answering'", fn)

    def test_a_turn_on_that_fails_says_what_to_try_once(self) -> None:
        settle = _block(JS, "function settleTv(r) {", 700)
        self.assertIn("return Boolean(was && was.on && !s.pending && !tvIsOn(tv, r));", settle)
        take = _block(JS, "function takeTv(r, tv) {", 600)
        self.assertIn("if (dark) say('The TV did not turn on. Try its own remote once.', true);", take)

    def test_the_power_key_pulses_while_the_tv_turns(self) -> None:
        self.assertIn("p.classList.toggle('waking', Boolean(s.pending));", JS)
        self.assertIn("#power.waking .ic { animation: breathe 1.4s ease-in-out infinite; }", CSS)


class WakingIsOnePress(unittest.TestCase):
    def test_the_power_key_turns_an_off_tv_on(self) -> None:
        off = _block(JS, "function offNow() {", 300)
        self.assertIn("return Boolean(s.tv) && !tvGoing(s) && !tvIsOn(s.tv) && tvOff();", off)
        key = _block(JS, "powerKey.addEventListener('click', () => {", 300)
        self.assertIn("if (offNow()) { turnOn(); return; }", key)
        self.assertIn("openTvSheet();", key)
        self.assertIn("openSheet(tvSheet);", _block(JS, "function openTvSheet() {", 200))
        # A hold opens the sheet even on an off TV, for Everything off.
        self.assertIn("openTvSheet(); }, 500);", _block(JS, "powerKey.addEventListener('pointerdown'", 300))

    def test_an_app_over_the_screensaver_shows_at_once(self) -> None:
        for start in ("function openApp(", "function openLink("):
            fn = _block(JS, start, 900)
            self.assertIn("if (s.status?.ambient?.sleeping) saverSaid(false, s);", fn)
        # Home already did.
        self.assertIn("if (s.status?.ambient) saverSaid(false, s);", _block(JS, "function goHome() {", 400))

    def test_a_stepped_theme_is_forgotten_once_the_tv_wakes(self) -> None:
        self.assertIn("if (!s.status?.ambient?.sleeping) lastTheme[r.key] = null;", _block(JS, "async function poll(", 1400))

    def test_the_pretend_living_room_opens_an_app_over_its_screensaver(self) -> None:
        # As the real P3 does (livingroom/server.mjs): a press that goes
        # somewhere new wakes the screen and goes.
        real = (ROOT / "livingroom" / "server.mjs").read_text()
        self.assertIn("if(['launch','open','ultra','home','game'].includes(action.type)) {woke=null;await browser.wake?.();}", real)
        pretend = (ROOT / "tools" / "remote_preview.py").read_text()
        self.assertIn('if kind not in ("launch", "open", "ultra", "home", "game"):', pretend)


class ThemesOnly(unittest.TestCase):
    # Chris, 2026-11-06: "there should be no more backgrounds, it's just
    # themes nowadays". The bedroom TV had turned through its old scenes to
    # the photo one, and the phone copied it.
    STANDBY = (ROOT / "tvos" / "standby.js").read_text()
    OS = (ROOT / "tvos" / "os.js").read_text()

    def test_the_phone_wears_the_theme_and_never_a_photo(self) -> None:
        cur = _block(JS, "function currentWall() {", 700)
        self.assertIn("const w = posterWall();\n    if (w) return w;", cur)
        self.assertNotIn("photoWall()", cur)
        shown = _block(JS, "function saverShown() {", 400)
        self.assertIn("if (posterId(id)) return id;", shown)
        self.assertNotIn("'photos'", shown)

    def test_settings_has_no_photos_or_art(self) -> None:
        self.assertNotIn('data-source="bing"', HTML)
        self.assertNotIn('data-source="wallhaven"', HTML)
        self.assertIn("if (!source || isPhotos(source)) source = tabOf(c.saver) || 'themes';", JS)

    def test_the_tv_never_turns_to_the_photo_scene(self) -> None:
        self.assertIn("const available=()=>SCENES.filter(s=>s!=='photos');", self.STANDBY)

    def test_the_home_screen_wears_no_photo(self) -> None:
        fn = _block(self.OS, "function showBackdrop() {", 600)
        self.assertIn("const src='';", fn)

    def test_a_theme_the_page_does_not_know_is_read_again(self) -> None:
        self.assertIn("s.src=BASE+'themes.js'+(fresh?'?t='+Date.now():'');", self.STANDBY)
        self.assertIn("if(wanted && themes.length && askedFor!==wanted) {askedFor=wanted;loadThemes(tookThemes,true);}", self.STANDBY)
        self.assertIn("wanted=!pinnedScene && THEME_ID.test(want||'')?want:null;\n        fetchWanted();", self.STANDBY)
        self.assertIn("if(THEME_ID.test(want||'')) {wanted=want;fetchWanted();return;}", self.STANDBY)


class TheRightThemeFromTheFirstPaint(unittest.TestCase):
    # Chris, 2026-11-06: the phone showed Smiski while the TV showed
    # Pinwheel. A page loaded fresh guessed 'smiski' until /wallpapers came
    # back through the public door, seconds later.
    SERVER = (ROOT / "server.py").read_text()

    def test_the_page_brings_each_rooms_pick(self) -> None:
        boot = _block(self.SERVER, "def _remote_boot(", 1800)
        self.assertIn("rooms = wallpapers.chosen()", boot)
        self.assertIn("if k == config.LIVING_ROOM}", boot)
        self.assertIn("choices = BOOT.rooms && typeof BOOT.rooms === 'object' ? BOOT.rooms : {}", JS)

    def test_a_theme_id_shows_before_the_list_comes(self) -> None:
        self.assertIn("(!themes.length && THEME_ID.test(id || ''))", JS)

    def test_the_kept_picture_is_only_the_same_theme(self) -> None:
        wear = _block(JS, "function wearKept() {", 600)
        self.assertIn("posterId(kept.saver) === posterId(saverShown())", wear)


class TheMenuOverTheWakePage(unittest.TestCase):
    def test_the_note_steps_aside_for_the_menu(self) -> None:
        self.assertIn("body:has(#foot.menu-open) .rest-note { opacity: 0; }", CSS)


class NeverBlack(unittest.TestCase):
    def test_the_last_picture_goes_up_before_the_first_paint(self) -> None:
        i = HTML.index('<div class="wall"')
        script = HTML[i:HTML.index("</script>", i)]
        self.assertIn("localStorage.getItem('remote.wallKeep')", script)
        self.assertIn("key = b.dataset.lock || b.dataset.room", script)
        # Never another theme's picture (Chris, 2026-11-06).
        self.assertIn("(!pick || !k.saver || fam(pick) === fam(k.saver))", script)
        self.assertIn(r"/^data:image\/jpeg;base64,[\w+/=]+$/.test(k.keep)", script)
        self.assertIn("style.setProperty('--keep'", script)
        self.assertLess(HTML.index('<div class="wall"'), HTML.index('<script>\n  // The room\'s last picture'))

    def test_it_lies_under_the_poster(self) -> None:
        rule = CSS[CSS.index(".wall { position: fixed;"):]
        rule = rule[:rule.index("\n")]
        self.assertIn("background: var(--keep, none) center / cover no-repeat, radial-gradient(", rule)

    def test_the_phone_keeps_what_it_showed(self) -> None:
        keep = _block(JS, "function keepWall(w, img) {", 1300)
        self.assertIn("if (hi - lo < 6 && hi < 72) return 'blank';", keep)
        self.assertIn("keep: c.toDataURL('image/jpeg', .7)", keep)
        self.assertIn("store.set('wallKeep', keptWalls);", keep)
        self.assertIn("const keptWalls = store.get('wallKeep', {}), wallBox = $('.wall');", JS)
        # With no answer at all, the same picture as last time.
        cur = _block(JS, "function currentWall() {", 700)
        self.assertIn("if (!wallsRead && k?.src && !missing(k.src))", cur)
        self.assertIn("wallsRead = true;", _block(JS, "async function loadWalls() {", 500))

    def test_a_poster_that_does_not_come_gives_way(self) -> None:
        poster = _block(JS, "function posterWall() {", 900)
        self.assertIn("const tile = '/tvos/themes/posters/' + p + '-tile.jpg';", poster)
        self.assertIn("const src = [big, tile, small].find(u => u && !missing(u));", poster)
        paint = _block(JS, "function paintWall() {", 1000)
        self.assertIn("wearKept();", paint)
        # A blank poster shows as it is: never a card with words, never a photo.
        self.assertIn("if (w.own) keepWall(w, next);", paint)
        self.assertNotIn("Infinity", paint)
        # A failure is tried again a minute later, not kept for good.
        self.assertIn("if (w.own) noPoster.set(w.phone, Date.now() + 60000);", paint)
        self.assertIn("const missing = src => (noPoster.get(src) || 0) > Date.now();", JS)

    def test_every_poster_has_its_tile(self) -> None:
        posters = ROOT / "design" / "screensavers" / "posters"
        for big in posters.glob("*-tall.jpg"):
            name = big.name.removesuffix("-tall.jpg")
            self.assertTrue((posters / f"{name}-tile.jpg").is_file(), name)
        self.assertTrue(re.search(r"\(-tall\|-tile\)\?", (ROOT / "server.py").read_text()))


if __name__ == "__main__":
    unittest.main()
