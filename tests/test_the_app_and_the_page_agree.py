"""The iPhone app (JarvisRemote/) and the remote page (web/remote.js) talk
through one message handler, `jarvis`. Neither side can see the other's
code, so a name that changes on one side fails silently on the phone: a
buzz that never comes, or volume buttons that do nothing. These tests read
both files and hold the names together."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "web" / "remote.js").read_text()
APP = (ROOT / "JarvisRemote" / "JarvisRemote" / "RemoteScreen.swift").read_text()


class TheAppAndThePageAgree(unittest.TestCase):
    def test_every_buzz_the_page_asks_for_is_one_the_app_plays(self):
        default = re.search(r"function haptic\(kind = '(\w+)'\)", PAGE)
        self.assertIsNotNone(default, "haptic() lost its default kind")
        asked = {default.group(1), *re.findall(r"haptic\('(\w+)'\)", PAGE)}
        cases = re.search(r'switch body\["haptic"\] as\? String \{(.*?)default:', APP, re.S)
        self.assertIsNotNone(cases, "the app no longer reads the page's haptic message")
        played = set(re.findall(r'case "(\w+)":', cases.group(1)))
        self.assertEqual(asked - played, set(), "the page asks for buzzes the app does not play")
        self.assertIn("strong", asked, "a long press should feel different from a tap")

    def test_the_page_says_what_the_app_reads(self):
        for key in ("volumeKeys", "room"):
            self.assertRegex(PAGE, r"APP\.postMessage\(\{" + key + r"\b", key)
            self.assertIn(f'body["{key}"]', APP, key)

    def test_the_app_presses_volume_the_way_the_page_takes_it(self):
        self.assertIn("window.jarvisRemote.key(", APP)
        self.assertRegex(PAGE, r"window\.jarvisRemote = \{\s*key\(k\)")



class TheWebsiteBuzz(unittest.TestCase):
    """Since iOS 26.5 (WebKit bug 309082) a page cannot buzz from code: only a
    real tap on a switch's label does. The page used to click a hidden switch
    from code, and on 2026-10-02 Chris found the website silent."""

    CSS = (ROOT / "web" / "remote.css").read_text()

    def test_no_switch_is_clicked_from_code(self):
        self.assertNotIn("tick.click()", PAGE)
        self.assertNotRegex(PAGE, r"label[^\n;]*\.click\(\)")

    def test_every_button_carries_a_label_with_a_switch(self):
        self.assertIn("b.append(key ? sw : el('label', {class: 'buzz'", PAGE)
        self.assertIn("for (const b of node.querySelectorAll('button')) arm(b);", PAGE)
        self.assertIn("label.buzz { position: absolute; inset: 0;", self.CSS)

    def test_a_key_has_the_switch_itself_under_the_finger(self):
        # On iOS a fast second tap often makes no click, so a key's buzz
        # that waited for one went missing. A switch under the finger flips
        # itself on every touch. onPress marks the key before it arms it.
        self.assertRegex(PAGE, r"tapsOnDown\.add\(b\);\s*if \(BUZZ\) arm\(b\);")
        self.assertIn("const key = tapsOnDown.has(b)", PAGE)
        rule = re.search(r"\ninput\.buzz \{([^}]*)\}", self.CSS)
        self.assertIsNotNone(rule, "a key's switch has no rule of its own")
        self.assertIn("inset: 0", rule.group(1))
        for hides in ("visibility: hidden", "pointer-events: none", "display: none"):
            self.assertNotIn(hides, rule.group(1), "a key's switch must take the finger")

    def test_the_button_gets_its_click_after_the_switch_flips(self):
        # A button that redraws itself on a click would take its switch out
        # of the page before it flipped (the light rows' bulbs did).
        self.assertRegex(PAGE, r"sw\.addEventListener\('change', e => \{\s*e\.stopPropagation\(\);\s*if \(handing")


if __name__ == "__main__":
    unittest.main()
