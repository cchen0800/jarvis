"""The phone's Skip skips the ad.

The audit of 2026-10-25 found 23 of 27 Skip presses on 22 Oct left the same
ad playing: tvos/media.js found YouTube's button and clicked it from a
script, which YouTube ignores. Skip is now a real click at the button
(Remote._skip), then a look, and the phone hears when the ad plays on.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import tvos

AD = {"ok": True, "found": True, "title": "Rhiannon", "ad": True, "ad_left": 12, "at": 3, "length": 15}
SONG = {"ok": True, "found": True, "title": "Rhiannon", "ad": False, "at": 0, "length": 260}


class Room:
    def __init__(self, at: dict, after: list[dict], nxt: dict | None = None):
        self.at, self.after, self.calls, self.nxt = at, list(after), [], nxt or {"ok": True}

    def remote(self) -> tvos.Remote:
        def media(verb, seconds=30, to=None):
            self.calls.append(("media", verb))
            if verb == "skip_at":
                return dict(self.at)
            if verb == "status":
                return self.after.pop(0) if self.after else dict(SONG)
            if verb == "next":
                return dict(self.nxt)
            return {"ok": True, "say": "Skipped"}

        def click_at(x, y):
            self.calls.append(("click_at", round(x, 2), round(y, 2)))
            return {"ok": True}
        nothing = lambda *a, **k: {"ok": True}  # noqa: E731
        hands = tvos.Hands(
            show_page=nothing, home=nothing, launcher=nothing,
            panel=lambda: {"open": True, "src": "https://www.youtube.com/watch?v=abcdefghijk"},
            keys=nothing, type_text=nothing, click_at=click_at, pointer=nothing,
            scroll=nothing, media=media, nav=nothing, fill=nothing, volume=nothing)
        return tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))


class SkipTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(tvos.time, "sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def press(self, room: Room, verb: str = "skip") -> dict:
        return room.remote().run_all([{"type": "media", "verb": verb}])

    def test_skip_is_a_real_click_at_the_button_then_a_look(self) -> None:
        room = Room({"ok": True, "click": {"x": 0.9, "y": 0.8}, "say": "Skip"}, [dict(SONG)])
        out = self.press(room)
        self.assertIn(("click_at", 0.9, 0.8), room.calls)
        self.assertNotIn(("media", "skip"), room.calls)
        self.assertEqual(out["message"], "Skipped")
        self.assertFalse(out["media"]["ad"])

    def test_an_ad_that_plays_on_is_said(self) -> None:
        room = Room({"ok": True, "click": {"x": 0.9, "y": 0.8}}, [dict(AD)] * 20)
        with patch.object(tvos, "SKIP_LOOK_S", 0.0):
            out = self.press(room)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "The ad would not skip.")

    def test_no_button_yet_says_when_the_ad_ends(self) -> None:
        room = Room({"ok": False, "ad": True, "why": "The ad ends in 5 s"}, [])
        out = self.press(room)
        self.assertEqual(out, {"ok": False, "error": "The ad ends in 5 s"})
        self.assertFalse([c for c in room.calls if c[0] == "click_at"])

    def test_an_older_page_gets_the_old_press(self) -> None:
        room = Room({"ok": False, "why": "I do not know how to skip_at"}, [])
        out = self.press(room)
        self.assertIn(("media", "skip"), room.calls)
        self.assertEqual(out["message"], "Skipped")

    def test_next_during_an_ad_presses_skip_instead(self) -> None:
        room = Room({"ok": True, "click": {"x": 0.5, "y": 0.5}}, [dict(SONG)],
                    nxt={"ok": False, "ad": True, "skippable": True, "why": "Skip the ad first"})
        out = self.press(room, "next")
        self.assertIn(("media", "skip_at"), room.calls)
        self.assertEqual(out["message"], "Skipped")

    def test_the_card_keeps_the_real_title_during_an_ad(self) -> None:
        row = tvos._media_row(dict(AD))
        self.assertEqual((row["title"], row["ad"], row["ad_left"]), ("Rhiannon", True, 12))


if __name__ == "__main__":
    unittest.main()
