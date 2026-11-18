"""The twenty Future themes (2026-11-18).

Chris: "Make 20 new themes tonight ... futuristic, modernistic ... I want
really cool stuff." Each page carries its own copy of future.js (the words),
so neither TV's server needs a new file. These hold that the copies match
the source, and that each theme keeps the rule for every new theme.
"""
from __future__ import annotations

import json
import unittest

from tools import future_themes

THEMES = future_themes.THEMES
LONG_DASH = chr(0x2014)


def all_rows() -> list[dict]:
    text = (THEMES / "themes.js").read_text()
    return json.loads(text[text.index("["):text.rindex("]") + 1])


def future_rows() -> list[dict]:
    return [r for r in all_rows() if r.get("group") == "Future"]


class FutureThemesTests(unittest.TestCase):

    def test_there_are_twenty_at_the_end_of_the_list(self) -> None:
        self.assertEqual(len(future_rows()), 20)
        self.assertEqual([r["group"] for r in all_rows()[-20:]], ["Future"] * 20)

    def test_each_page_carries_the_current_word_layer(self) -> None:
        code = future_themes.SOURCE.read_text()
        pages = {p.stem for p in future_themes.pages()}
        self.assertEqual(pages, {r["id"] for r in future_rows()})
        for page in future_themes.pages():
            with self.subTest(page.name):
                text = page.read_text()
                self.assertEqual(future_themes.inline(text, code), text, "run tools/future_themes.py")
                self.assertNotIn('src="future.js"', text)

    def test_each_theme_keeps_the_rule_for_new_themes(self) -> None:
        for row in future_rows():
            with self.subTest(row["id"]):
                text = (THEMES / f"{row['id']}.html").read_text()
                self.assertIn('data-for-you="own"', text)
                self.assertIn("Future.words(", text)
                self.assertIn("Frame.loop(", text)
                self.assertNotIn("requestAnimationFrame", text)
                self.assertNotIn(LONG_DASH, text)
                self.assertEqual(len(row["lights"]), 5)
                self.assertTrue((THEMES / "thumbs" / f"{row['id']}.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
