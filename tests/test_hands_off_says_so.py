"""Hands off the TV, after the night it hid for two hours (2026-10-26).

Chris sent a photo of the bedroom TV: YouTube sat in a small window in the
middle, over the TV home ("the youtube app seems to be using the old youtube
from the stage player"). "Hands off the TV" was on. A stray tap on its row's
words in Settings had switched it on at 20:09, between a Back and a Home, and
while it is on every app opened as a card. He said "turn it off and build all
three":

- An app he opens from the remote fills the screen even with Hands off on.
  The lock keeps Jarvis from taking the TV by himself, and Jarvis's own pages
  still stop at half (tests/test_the_tv_os_remote.py holds both).
- Only the switch flips a switch row. A tap on its words does nothing.
- The phone's top row says "Hands off" on every screen while it is on.

tools/remote_rpa.mjs taps all of it ("the phone, Hands off the TV").
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "remote.html").read_text()
JS = (WEB / "remote.js").read_text()


class OnlyTheSwitchFlips(unittest.TestCase):
    def test_no_switch_row_is_a_label(self) -> None:
        # A label passes a tap on its words to the switch inside it.
        self.assertNotIn('<label class="row"', HTML)
        for iid, name in (("hands-off", "Hands off the TV"), ("clock-looks", "Clock looks"),
                          ("reminders", "Reminders"), ("rotate", "Change every 3 minutes")):
            row = re.search(r'<div class="row"[^>]*>(?:(?!</div>).)*id="%s"[^>]*>' % iid, HTML)
            self.assertIsNotNone(row, iid)
            # VoiceOver still reads the switch by its name.
            self.assertIn(f'id="{iid}" aria-label="{name}"', HTML)

    def test_the_switch_still_sends_the_lock(self) -> None:
        self.assertIn("$('#hands-off').addEventListener('change', async e => {", JS)
        self.assertIn("call('/tv/lock', {on, by: 'phone'", JS)


class TheTopRowSaysHandsOff(unittest.TestCase):
    def test_hands_off_reads_the_lock_and_its_end(self) -> None:
        i = JS.index("function handsOff() {")
        fn = JS[i:i + 300]
        self.assertIn("const l = room.key === 'bedroom' ? here().lock : null;", fn)
        self.assertIn("return Boolean(l && l.locked && !(l.until && Date.now() / 1000 >= Number(l.until)));", fn)

    def test_every_screen_of_the_top_row_says_it(self) -> None:
        i = JS.index("function paintNow() {")
        fn = JS[i:JS.index("setText($('#now-sub'), sub || '');", i) + 60]
        self.assertIn("if (x && handsOff()) sub = ['Hands off', sub].filter(Boolean).join(' · ');", fn)
        # Written after every face picked its own line, so none can skip it.
        self.assertLess(fn.index("handsOff()"), fn.index("setText($('#now-sub')"))
        self.assertGreater(fn.index("handsOff()"), fn.rindex("} else {"))

    def test_turn_on_says_why_it_cannot(self) -> None:
        # The lock refuses Turn on. The power key and the sheet's key both
        # go through turnOn, which says why instead of sending a press the
        # Mini would refuse in words he would not follow.
        i = JS.index("function turnOn() {")
        fn = JS[i:i + 300]
        self.assertIn("if (handsOff()) { say('Hands off the TV is on, so the phone cannot turn the TV on. Switch it off in Settings.', true); return; }", fn)
        self.assertLess(fn.index("handsOff()"), fn.index("tvPower(true);"))
        self.assertIn("if (offNow()) { turnOn(); return; }", JS)
        self.assertIn("if (on) turnOn(); else tvPower(false);", JS)

    def test_the_lock_comes_with_each_read_of_the_tv(self) -> None:
        self.assertIn("if (r.key === 'bedroom' && tv.lock) s.lock = tv.lock;", JS)


if __name__ == "__main__":
    unittest.main()
