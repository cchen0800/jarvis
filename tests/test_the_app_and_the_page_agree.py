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


if __name__ == "__main__":
    unittest.main()
