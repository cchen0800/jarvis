"""The word themes (2026-11-22).

Chris, from a reel of an ASCII game: "make the letters actually say stuff ...
hide the news articles in the letters, the weather, all that", "i want it
always moving", and then more of them, scenic ones and a chrome flower. Each
page carries its own copy of letters.js (the engine), so neither TV's server
needs a new file. These hold that the copies match the source, and that each
theme keeps the rules for a new theme.
"""
from __future__ import annotations

import json
import unittest

from tools import letter_themes

THEMES = letter_themes.THEMES
LONG_DASH = chr(0x2014)


def rows() -> dict[str, dict]:
    text = (THEMES / "themes.js").read_text()
    return {r["id"]: r for r in json.loads(text[text.index("["):text.rindex("]") + 1])}


class LetterThemesTests(unittest.TestCase):

    def test_each_page_carries_the_current_engine(self) -> None:
        code = letter_themes.SOURCE.read_text()
        pages = letter_themes.pages()
        self.assertIn("99-letter-clouds", {p.stem for p in pages})
        for page in pages:
            with self.subTest(page.name):
                text = page.read_text()
                self.assertEqual(letter_themes.inline(text, code), text, "run tools/letter_themes.py")
                self.assertNotIn('src="letters.js"', text)

    def test_each_theme_keeps_the_rules(self) -> None:
        listed = rows()
        for page in letter_themes.pages():
            with self.subTest(page.stem):
                text = page.read_text()
                self.assertIn(page.stem, listed, "add it to themes.js")
                self.assertIn(f'data-id="{page.stem}"', text)
                self.assertIn('data-for-you="own"', text)
                self.assertIn("Letters.run(", text)
                self.assertNotIn("requestAnimationFrame", text)
                self.assertNotIn(LONG_DASH, text)
                self.assertEqual(len(listed[page.stem]["lights"]), 5)
                self.assertTrue((THEMES / "thumbs" / f"{page.stem}.jpg").is_file())

    def test_the_words_keep_clear_of_the_hidden_edge(self) -> None:
        # The screensaver draws a theme 12 px past each screen edge
        # (tvos/standby.css), which cut a letter off each row.
        code = letter_themes.SOURCE.read_text()
        self.assertIn("const side = 1, inner = cols - 2 * side;", code)
        css = (THEMES.parent.parent / "tvos" / "standby.css").read_text()
        self.assertIn("inset:-12px", css)


if __name__ == "__main__":
    unittest.main()
