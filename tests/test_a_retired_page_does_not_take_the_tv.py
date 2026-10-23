"""Opening a page asks the kiosk first, and a model never moves the input.

`tv page` moved the TV to the Mini's input and only then found the kiosk
retired, which it is every time now: BurseStage.app owns the screen. So it
took the television off whatever Chris was watching to say it could not do
the thing (2026-10-21 audit). The MCP tool also passed asked=True, the flag
that means a person asked for the input, when a model was the one asking.
"""
from __future__ import annotations

import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import mcp_server
from homectl import firetv, kiosk


class TheKioskIsAskedFirstTests(unittest.TestCase):

    def test_a_retired_kiosk_leaves_the_input_alone(self) -> None:
        with mock.patch.object(kiosk, "ENABLED", False), \
             mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv, "switch_input") as moved:
            out = firetv.show_page("https://example.com", asked=True)
        moved.assert_not_called()
        self.assertFalse(out["ok"])
        self.assertIn("retired", out["why"])

    def test_the_pretend_tv_says_the_same(self) -> None:
        """The dev room must not claim a page the real room refuses."""
        with mock.patch.object(kiosk, "ENABLED", False), \
             mock.patch.object(firetv.devmode, "tv") as pretend:
            out = firetv.show_page("https://example.com")
        pretend.assert_not_called()
        self.assertFalse(out["ok"])

    def test_a_live_kiosk_still_moves_it(self) -> None:
        with mock.patch.object(kiosk, "ENABLED", True), \
             mock.patch.object(firetv.devmode, "faking", return_value=False), \
             mock.patch.object(firetv, "switch_input", return_value={"ok": True}) as moved, \
             mock.patch.object(firetv, "_launch_kiosk", return_value=True):
            out = firetv.show_page("https://example.com")
        moved.assert_called_once_with("mini", asked=False)
        self.assertTrue(out["ok"])


class AModelDoesNotNameTheInputTests(unittest.TestCase):

    def test_the_mcp_page_is_not_asked(self) -> None:
        with mock.patch.object(firetv, "show_page",
                               return_value={"ok": False}) as page:
            mcp_server.tv("page", "https://example.com")
        page.assert_called_once_with("https://example.com", asked=False)

    def test_naming_an_input_still_is(self) -> None:
        """Unchanged: "input" is a person's word for the input."""
        with mock.patch.object(firetv, "switch_input",
                               return_value={"ok": True}) as moved:
            mcp_server.tv("input", "mini")
        moved.assert_called_once_with("mini", asked=True)


if __name__ == "__main__":
    unittest.main()
