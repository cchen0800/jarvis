"""The room key is at the bottom right, and one tap goes to the next room.

Chris, 2026-10-12, with a picture of the "Living room" button at the top
left: "add this as a toggle that cycles room rooms at the bottom left of
the screen and dont make it a popup, make it cycle rooms when i hit it". Then, on seeing it: "put it on the
right side not left".

The button used to open a menu: the two rooms, and a link to the old
Jarvis app. Now the key sits at the right end of the bar and takes turns
through the rooms. The room's name stays at the top as plain words, and
the link to the old app is a row in Settings.

Since 2026-10-26 the bar is one bar ("it's clunky with two at the
bottom"): the screen key and Back, Home on its own, then the volume and
the room key. The only menu on the page is the screens, from the screen
key; the room key still opens nothing.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"


class TheRoomKey(unittest.TestCase):
    def setUp(self) -> None:
        self.js = (WEB / "remote.js").read_text()
        self.css = (WEB / "remote.css").read_text()
        self.page = (WEB / "remote.html").read_text()

    def test_no_room_menu_is_left(self) -> None:
        self.assertNotIn('id="menu"', self.page)
        self.assertNotIn("data-room-pick", self.page)
        for gone in ("toggleMenu", "paintMenu", "menuOpen", "roomPick"):
            self.assertNotIn(gone, self.js)
        self.assertNotIn(".menu ", self.css)
        # One list that opens on the page, and it is the screens: the screen
        # key shows and hides it (aria-expanded). The room key opens nothing.
        self.assertNotIn('aria-haspopup="menu"', self.page)
        key = re.search(r'<button[^>]*id="room-button"[^>]*>', self.page).group(0)
        self.assertNotIn("aria-haspopup", key)
        self.assertNotIn("aria-expanded", key)
        mode = re.search(r'<button[^>]*id="mode-key"[^>]*>', self.page).group(0)
        self.assertIn('aria-expanded="false" aria-controls="bar"', mode)

    def test_one_tap_goes_to_the_next_room(self) -> None:
        self.assertIn("changeRoom(nextRoom().key);", self.js)
        nxt = self.js[self.js.index("function nextRoom()"):]
        self.assertIn("ROOMS[keys[(keys.indexOf(room.key) + 1) % keys.length]]", nxt[:300])

    def test_the_key_sits_at_the_right_end_of_the_one_bar(self) -> None:
        foot = self.page[self.page.index('<div class="foot" id="foot">'):]
        order = [foot.index(k) for k in ('id="mode-key"', 'id="back-key"', 'id="home-key"', 'id="vol-key"', 'id="room-button"')]
        self.assertEqual(order, sorted(order))
        # The screens live in the bar too, so they rise out of it.
        self.assertLess(foot.index('id="room-button"'), foot.index('<nav id="bar"'))
        line = next(l for l in self.css.splitlines() if l.startswith(".foot {"))
        self.assertIn("position: fixed; left: 16px; right: 16px; bottom: var(--bottom); display: flex", line)
        # Home stands on its own between the two groups (Chris, 2026-10-26:
        # "prominent like separated out"), and is no bigger than the bar.
        self.assertIn('<button type="button" class="glass home-key" id="home-key" data-home data-press aria-label="Home">', self.page)
        self.assertIn(".home-key { position: relative; z-index: 1; flex: none; width: 56px; height: 56px;", self.css)
        self.assertIn(".keys { height: 56px;", self.css)

    def test_the_bar_fits_a_small_phone(self) -> None:
        """320 wide (an SE): Back keeps its arrow, and its words step out
        ("B.." was all that fitted). From 375 wide the place shows, cut
        short when long. Back is the one key that gives up room."""
        narrow = self.css[self.css.index("@media (max-width: 359px) {"):]
        self.assertIn(".back-lines { display: none; }", narrow[:300])
        self.assertIn(".back-key { flex: none; width: 48px;", narrow[:300])
        self.assertIn(".back-key { flex: 0 1 auto; min-width: 0;", self.css)
        self.assertIn(".back-name { font-size: 13px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }", self.css)

    def test_back_is_as_wide_as_its_words(self) -> None:
        # Chris, 2026-10-26: "the back button is too big". The left group
        # fits its words; its auto margin keeps Home and the right group
        # where they were, so nothing moves when the words change.
        self.assertIn(".keys-left { flex: 0 1 auto; min-width: 0; margin-right: auto; }", self.css)

    def test_the_key_says_where_it_is_and_where_a_tap_goes(self) -> None:
        self.assertIn("setAttribute('aria-label', room.name + '. Change to ' + nextRoom().name + '. Hold for night');", self.js)
        self.assertIn("setIcon($('#room-icon'), {bedroom: 'bed', living: 'sofa'}[room.key] || 'home');", self.js)
        for icon in ("i-bed", "i-sofa"):
            self.assertIn(f'<symbol id="{icon}"', self.page)

    def test_the_name_stays_at_the_top_as_plain_words(self) -> None:
        top = self.page[self.page.index('<header class="top">'):self.page.index("</header>")]
        self.assertIn('<span id="room-name">Bedroom</span>', top)
        self.assertNotIn('id="room-button"', top)

    def test_a_page_fixed_to_one_room_has_no_key(self) -> None:
        self.assertIn(".one-room .room-key { display: none; }", self.css)
        self.assertIn("if (LOCK) return;\n    haptic();\n    changeRoom(nextRoom().key);", self.js)
        self.assertIn("if (LOCK) $('#app-link').hidden = true;", self.js)

    def test_both_dots_say_the_room_is_up(self) -> None:
        """One by the name (a phone), one on the key (a laptop), and one on
        the page the screen shows while the TV sleeps (#rest)."""
        self.assertEqual(len(re.findall(r'<i class="alive"', self.page)), 3)
        self.assertIn("for (const dot of $$('.alive')) {", self.js)

    def test_the_old_app_is_a_row_in_settings(self) -> None:
        settings = self.page[self.page.index('data-panel="settings"'):self.page.index('data-panel="typing"')]
        self.assertIn('<a class="row link" id="app-link" href="/app">', settings)


if __name__ == "__main__":
    unittest.main()
