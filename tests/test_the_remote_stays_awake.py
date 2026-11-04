"""The phone remote while the TV sleeps, from 2026-11-03.

Chris, 2026-11-03: "remove the tap to wake, allow the menu bar in the bottom
of the screen so that way we can change the lights to either room". From
2026-10-26 the phone showed only the theme's picture and "Double tap to wake"
while a TV was on its screensaver or off, with no top row and no bar. So
with both TVs asleep he could not reach Lights or the other room.

What these hold:
- No resting page: no #rest, no "Double tap", no Framer Motion moves, no
  empty Off and Screensaver faces. The phone shows Home, the top row and
  the bar whatever the TV does.
- The top row says what the resting page used to: "TV is off", "Waking the
  TV…", "It did not turn on", "The TV is not answering", "P3 not answering".
  A Turn on that fails says what to try in a toast, once.
- Waking stays one press: Home or an app wakes a sleeping TV, and the power
  key turns an off TV on. Hands off says why it cannot.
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


class NoRestingPage(unittest.TestCase):
    def test_the_page_and_its_parts_are_gone(self) -> None:
        for gone in ('id="rest"', 'class="rest', 'id="off-note"', 'id="wake"', 'id="turn-on"',
                     'data-face="off"', 'data-face="screensaver"', "rest-shade", "/motion.js"):
            self.assertNotIn(gone, HTML)
        for gone in (".rest", ".resting", "data-rest", "rest-note"):
            self.assertNotIn(gone, CSS)
        for gone in ("paintRest", "restWake", "restSleep", "restBox", "Double tap", "window.Motion",
                     "turnOnNow", "wakeNow", "paintOff(", "data-rest"):
            self.assertNotIn(gone, JS)

    def test_off_and_the_screensaver_show_home(self) -> None:
        self.assertIn("const homeFace = () => face === 'home' || face === 'screensaver' || face === 'off';", JS)
        self.assertIn("const want = shown === 'apps' || homeFace() ? 'home'", JS)
        # The TV's own state stays on the body for the styles and the robot.
        self.assertIn("body.dataset.face = face;", JS)
        # A tap on the top row goes to the search box, as at home.
        self.assertIn("if (homeFace() && !shown) { $('#search').focus(); return; }", JS)

    def test_the_picture_stays_soft_behind_the_glass(self) -> None:
        self.assertIn('body[data-open="none"] .haze { opacity: 0; }', CSS)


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
        key = _block(JS, "$('#power').addEventListener('click', () => {", 300)
        self.assertIn("if (offNow()) { turnOn(); return; }", key)
        self.assertIn("openSheet(tvSheet);", key)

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


class NeverBlack(unittest.TestCase):
    def test_the_last_picture_goes_up_before_the_first_paint(self) -> None:
        i = HTML.index('<div class="wall"')
        script = HTML[i:HTML.index("</script>", i)]
        self.assertIn("localStorage.getItem('remote.wallKeep')", script)
        self.assertIn("[b.dataset.lock || b.dataset.room]", script)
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
        # Until the room's pick is known, the same picture as last time.
        cur = _block(JS, "function currentWall() {", 400)
        self.assertIn("if (!wallsRead && k?.src && !missing(k.src))", cur)
        self.assertIn("wallsRead = true;", _block(JS, "async function loadWalls() {", 500))

    def test_a_poster_that_does_not_come_gives_way(self) -> None:
        poster = _block(JS, "function posterWall() {", 900)
        self.assertIn("const tile = '/tvos/themes/posters/' + p + '-tile.jpg';", poster)
        self.assertIn("const src = [big, tile, small].find(u => u && !missing(u));", poster)
        paint = _block(JS, "function paintWall() {", 1000)
        self.assertIn("wearKept();", paint)
        self.assertIn("if (w.own && keepWall(w, next) === 'blank') { noPoster.set(w.phone, Infinity); shownWall = null; paintWall(); return; }", paint)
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
