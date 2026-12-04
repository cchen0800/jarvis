"""Closing an app starts the screensaver's idle clock again.

The audit of 2026-10-25 counted 121 times the screensaver covered the TV's
home screen a median 56 s after an app closed, and 68 Escape presses to lift
it. Presses inside an app never reach the home page, so its idle clock had
run out while the film played.
"""
from __future__ import annotations

import unittest
from pathlib import Path

OS_JS = (Path(__file__).resolve().parent.parent / "tvos" / "os.js").read_text()


class TheIdleClockStartsAgain(unittest.TestCase):
    def test_an_app_opening_or_closing_on_the_bedroom_tv(self) -> None:
        self.assertIn("panelUp=s.kind==='panel';lastActive=Date.now();", OS_JS)
        self.assertIn("if(panelUp) growApp(s.payload?.src || ''); else dropGrown();\n          rest();", OS_JS)

    def test_the_living_room_already_starts_again_when_its_home_tab_is_back(self) -> None:
        app = (Path(__file__).resolve().parent.parent / "livingroom" / "public" / "app.js").read_text()
        self.assertIn("if (document.hidden) return;\n      lastActivity = Date.now();", app)


if __name__ == "__main__":
    unittest.main()
