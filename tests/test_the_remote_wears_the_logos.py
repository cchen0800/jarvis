"""The phone remote shows each app's logo, and its arrow keys sit in a cross.

Chris, 2026-10-04, with a picture of his phone: "can you add all the logos to
the tv remote ... The remote looks ridiculous. this does not look like a
proper remote."

Two things were wrong in that picture:

- Every app was a letter in a coloured square ("H" for HBO Max). The TV's
  home screen already had a logo for each app (/tvos/logos). The phone now
  shows the same ones, on the tiles and on the card at the top.
- The five arrow keys sat in a row across the pad: Up at the far left, Left
  half off the edge, Down at the far right. The keys were laid out with
  `position: absolute`, and on an iPhone the code that makes a key buzz
  (remote.js, arm) had given them `position: relative`. The pad is now one
  grid cell, which holds a key in the middle whatever its position is.
"""
from __future__ import annotations

import io
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import tvos
import server
from tests.test_the_tv_os_remote import Sink

ROOT = Path(server.config.APP_DIR)
CSS = (ROOT / "web" / "remote.css").read_text()
JS = (ROOT / "web" / "remote.js").read_text()


def rule(selector: str) -> str:
    """The body of the one CSS rule with exactly this selector."""
    found = re.findall(r"(?m)^" + re.escape(selector) + r" \{([^}]*)\}", CSS)
    assert len(found) == 1, (selector, len(found))
    return found[0]


class TheArrowKeysSitInACrossTests(unittest.TestCase):
    def test_the_pad_is_one_grid_cell_with_every_key_in_its_middle(self) -> None:
        self.assertIn("display: grid", rule(".dpad"))
        self.assertIn("place-items: center", rule(".dpad"))
        self.assertIn("grid-area: 1 / 1", rule(".dpad > button"))
        self.assertIn("grid-area: 1 / 1", rule(".dpad::before"), "the ring sits in the same cell")

    def test_no_key_depends_on_being_absolute(self) -> None:
        # arm() writes `position: relative` on a key. A key that needed
        # `absolute` to find its place fell into a row.
        for sel in (".dpad > button", ".dpad .dir", ".dpad .ok", ".dpad::before"):
            self.assertNotIn("position: absolute", rule(sel), sel)

    def test_each_arrow_moves_out_from_the_middle_to_its_own_side(self) -> None:
        self.assertRegex(rule(".dpad .up"), r"translate: 0 calc\(var\(--dp\) \* -\.36\)")
        self.assertRegex(rule(".dpad .down"), r"translate: 0 calc\(var\(--dp\) \* \.36\)")
        self.assertRegex(rule(".dpad .left"), r"translate: calc\(var\(--dp\) \* -\.36\) 0")
        self.assertRegex(rule(".dpad .right"), r"translate: calc\(var\(--dp\) \* \.36\) 0")


class TheRemoteWearsTheLogosTests(unittest.TestCase):
    def test_every_app_has_a_logo_file(self) -> None:
        for app in tvos.APPS:
            self.assertTrue((ROOT / "livingroom" / "public" / "logos" / (app["id"] + ".svg")).is_file(), app["id"])

    def test_a_tile_and_the_top_card_both_wear_the_logo(self) -> None:
        self.assertIn("'/tvos/logos/' + encodeURIComponent(a.id) + '.svg'", JS)
        self.assertRegex(JS, r"class: 'app'[\s\S]{0,400}logoFor\(a\),", "the tile")
        self.assertIn("node.replaceChildren(badgeText(a.name), logoFor(a,", JS, "the card at the top")

    def test_a_logo_that_does_not_load_takes_itself_out(self) -> None:
        # The app's colours and its name are still under it.
        self.assertRegex(JS, r"img\.addEventListener\('error', \(\) => \{ img\.remove\(\);")
        self.assertIn("el('span', {class: 'name'}, a.name)", JS)
        self.assertIn(".app:has(> .logo) .name { display: none; }", CSS)

    def test_the_phone_keeps_a_logo_for_a_day(self) -> None:
        # Up to 32 of them, 800 KB, each time the list of apps is drawn.
        h = object.__new__(server.Handler)
        h.wfile, h.rfile = Sink(), io.BytesIO(b"")
        h.request_version, h.requestline = "HTTP/1.1", "GET /tvos/logos/hbo.svg HTTP/1.1"
        h.command, h.path, h.headers = "GET", "/tvos/logos/hbo.svg", {}
        h.client_address, h.close_connection, h.server = ("127.0.0.1", 5555), False, None
        h._handle("GET")
        head = h.wfile.getvalue().split(b"\r\n\r\n", 1)[0].decode()
        self.assertIn(" 200 ", head.split("\r\n")[0])
        self.assertIn("Cache-Control: public, max-age=86400", head)

    def test_the_server_lets_a_page_of_logos_wait_in_line(self) -> None:
        # The phone asks for 12 logos at once, 32 with "All". socketserver
        # lets 5 connections wait, and a busy Mac reset the rest: on
        # 2026-10-08 prime.svg and apple.svg failed with ERR_CONNECTION_RESET.
        self.assertGreaterEqual(server.QuietHTTPServer.request_queue_size, 32)


if __name__ == "__main__":
    unittest.main()
