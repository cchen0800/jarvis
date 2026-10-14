"""The room key is at the bottom right, and one tap goes to the next room.

Chris, 2026-10-12, with a picture of the "Living room" button at the top
left: "add this as a toggle that cycles room rooms at the bottom left of
the screen and dont make it a popup, make it cycle rooms when i hit it". Then, on seeing it: "put it on the
right side not left".

The button used to open a menu: the two rooms, and a link to the old
Jarvis app. Now the key sits beside the tabs and takes turns through the
rooms. The room's name stays at the top as plain words, and the link to
the old app is a row in Settings.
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

    def test_no_menu_is_left(self) -> None:
        self.assertNotIn('id="menu"', self.page)
        self.assertNotIn("data-room-pick", self.page)
        self.assertNotIn("aria-haspopup=\"menu\"", self.page)
        for gone in ("toggleMenu", "paintMenu", "menuOpen", "roomPick"):
            self.assertNotIn(gone, self.js)
        self.assertNotIn(".menu ", self.css)

    def test_one_tap_goes_to_the_next_room(self) -> None:
        self.assertIn("changeRoom(nextRoom().key);", self.js)
        nxt = self.js[self.js.index("function nextRoom()"):]
        self.assertIn("ROOMS[keys[(keys.indexOf(room.key) + 1) % keys.length]]", nxt[:300])

    def test_the_key_sits_in_the_foot_after_the_tabs(self) -> None:
        foot = self.page[self.page.index('<div class="foot">'):]
        self.assertLess(foot.index('<nav id="bar"'), foot.index('id="room-button"'))
        self.assertLess(foot.index('id="room-button"'), foot.index('</div>', foot.index('</nav>')))
        line = next(l for l in self.css.splitlines() if l.startswith(".foot {"))
        self.assertIn("position: fixed; left: 16px; right: 16px; bottom: var(--bottom); display: flex", line)
        # The tabs stand in the middle of the room the key leaves.
        self.assertIn(".bar { margin: 0 auto; display: flex;", self.css)

    def test_the_key_and_the_widest_tab_fit_a_small_phone(self) -> None:
        """375 wide: 343 between the margins, 54 for the key and 8 for the
        gap leave 281 for the tabs. With Settings open they need about 260
        once each closed tab is 46 wide."""
        narrow = self.css[self.css.index("@media (max-width: 389px) {"):]
        self.assertIn(".bar button { min-width: 46px; }", narrow[:300])

    def test_the_key_says_where_it_is_and_where_a_tap_goes(self) -> None:
        self.assertIn("setAttribute('aria-label', room.name + '. Change to ' + nextRoom().name + '. Hold for night');", self.js)
        self.assertIn("setIcon($('#room-icon'), {bedroom: 'bed', living: 'sofa'}[room.key] || 'home');", self.js)
        for icon in ("i-bed", "i-sofa"):
            self.assertIn(f'<symbol id="{icon}"', self.page)

    def test_the_name_stays_at_the_top_as_plain_words(self) -> None:
        top = self.page[self.page.index('<header class="top">'):self.page.index("</header>")]
        self.assertIn('<span class="room-title">', top)
        self.assertNotIn('id="room-button"', top)

    def test_a_page_fixed_to_one_room_has_no_key(self) -> None:
        self.assertIn(".one-room .room-key { display: none; }", self.css)
        self.assertIn("if (LOCK) return;\n    haptic();\n    changeRoom(nextRoom().key);", self.js)
        self.assertIn("if (LOCK) $('#app-link').hidden = true;", self.js)

    def test_both_dots_say_the_room_is_up(self) -> None:
        """One by the name (a phone), one on the key (a laptop)."""
        self.assertEqual(len(re.findall(r'<i class="alive"', self.page)), 2)
        self.assertIn("for (const dot of $$('.alive')) {", self.js)

    def test_the_old_app_is_a_row_in_settings(self) -> None:
        settings = self.page[self.page.index('data-panel="settings"'):self.page.index('data-panel="typing"')]
        self.assertIn('<a class="row link" id="app-link" href="/app">', settings)


if __name__ == "__main__":
    unittest.main()
