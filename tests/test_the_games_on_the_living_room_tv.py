"""Five games on the living room TV, played from the phone remote.

Chris, 2026-10-07: "five new mini games for the Jarvis in the living room
that players can play on their remote". Tennis, Golf, Brawl, Rift and Skate
are pages the P3 serves to its own TV (livingroom/public/games). The rules of
each game and the P3's door are checked in livingroom/test/games.test.mjs.

This file is the Mini's half: the phone names a game and never an address,
the remote shows a game pad while one is up, opening a game brings the TV to
the Jarvis screen the way an app does, and the record of presses knows a
game by its name.
"""
from __future__ import annotations

import json
import re
import time
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import activity, lgtv, livingroom_gateway as gw, tvos

ROOT = Path(server.config.APP_DIR)
GAMES = ["tennis", "golf", "brawl", "rift", "skate"]


def page(name: str) -> str:
    return (ROOT / "web" / name).read_text()


class TheFiveNamesAreOneList(unittest.TestCase):
    def test_every_place_that_keeps_the_list_agrees(self) -> None:
        self.assertEqual(sorted(activity.GAMES), sorted(GAMES))
        p3 = (ROOT / "livingroom" / "server.mjs").read_text()
        listed = re.search(r"export const GAMES=\{([^}]+)\}", p3).group(1)
        self.assertEqual(re.findall(r"([a-z]+):'", listed), GAMES)
        self.assertEqual(re.findall(r'data-game="([a-z]+)"', page("remote.html")), GAMES)
        for game in GAMES:
            self.assertTrue((ROOT / "livingroom" / "public" / "games" / f"{game}.js").is_file(), game)

    def test_a_game_is_not_an_app(self) -> None:
        # The app list is public websites only (tests/test_the_tv_os_remote.py
        # holds every address to https). A game is the TV's own page.
        self.assertFalse(set(GAMES) & set(tvos.BY_ID))
        self.assertNotIn("games", {g["id"] for g in tvos.GROUPS})


class ThePhoneHasTheGames(unittest.TestCase):
    def test_games_show_only_where_the_tv_has_them(self) -> None:
        html = page("remote.html")
        self.assertIn('data-go="games" data-needs="games"', html)
        # The bedroom has no games, so its remote never shows the button.
        self.assertNotIn("games", tvos.FEATURES)
        # First in its row: on a phone the row is wider than the screen.
        chips = html[html.index('id="home-chips"'):]
        self.assertLess(chips.index('data-go="games"'), chips.index('data-go="ultra"'))

    def test_the_phone_names_a_game_and_never_an_address(self) -> None:
        js = page("remote.js")
        self.assertIn("tvAction(id ? {type: 'game', id} : {type: 'game'})", js)
        self.assertNotIn("/games/", js)
        self.assertNotIn("/games/", page("remote.html"))

    def test_the_remote_turns_into_a_game_pad_while_a_game_is_up(self) -> None:
        html, js, css = page("remote.html"), page("remote.js"), page("remote.css")
        self.assertIn('data-face="game"', html)
        self.assertEqual(re.findall(r'data-game-key="([a-z]+)"', html), ["up", "left", "enter", "right", "down", "back"])
        self.assertIn("if (x.game) return 'game';", js)
        # A game is played with taps: an arrow held down repeats, OK does not.
        self.assertIn("key !== 'enter' && key !== 'back'", js)
        # The pointer does nothing in a game, so its key is put away.
        self.assertIn('body[data-face="game"] #pad-key', css)
        # The phone stops asking the page for a video while a game is up.
        self.assertIn("!x.ultra && !x.game", js)

    def test_home_leaves_the_game_pad_at_once(self) -> None:
        self.assertIn("ultra: null, game: null}", page("remote.js"))

    def test_the_words_on_the_pad_are_plain(self) -> None:
        html = page("remote.html")
        face = html[html.index('data-face="game"'):html.index("<!-- Screensaver:")]
        self.assertEqual(re.findall(r">([A-Za-z ]+)</button>", face), ["OK", "Pause", "Games"])


class TheMiniPassesAGameThrough(unittest.TestCase):
    def test_the_door_carries_it_on_the_path_every_press_uses(self) -> None:
        # No new path through the public door: a game is one more press.
        self.assertEqual(gw.remote_path("/living-room/api/actions", "POST"), "/api/actions")
        for path in ("/living-room/games/", "/living-room/games/tennis", "/living-room/games/kit.js"):
            self.assertIsNone(gw.remote_path(path, "GET"), path)

    def test_opening_a_game_brings_the_tv_to_jarvis(self) -> None:
        lgtv._FAKE.update(paired=True, on=True, input="HDMI_2")
        self.assertTrue(server._living_tv_follow([{"type": "game", "id": "tennis"}]))
        for _ in range(50):
            if lgtv._FAKE["input"] == "HDMI_1":
                break
            time.sleep(0.01)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_1")

    def test_a_key_in_a_game_asks_nothing_of_the_tv(self) -> None:
        lgtv._FAKE.update(paired=True, on=True, input="HDMI_2")
        for key in ("up", "down", "left", "right", "enter", "back"):
            self.assertFalse(server._living_tv_follow([{"type": "key", "key": key}]), key)
        self.assertEqual(lgtv._FAKE["input"], "HDMI_2")


class TheRecordKnowsAGame(unittest.TestCase):
    def test_a_game_is_named_from_the_closed_list(self) -> None:
        names = activity.press_names([{"type": "game", "id": "golf"}, {"type": "game"},
                                      {"type": "game", "id": "not a game"}, {"type": "game", "id": 7},
                                      {"type": "key", "key": "enter"}])
        self.assertEqual(names, ["game:golf", "game", "other", "other", "enter"])

    def test_the_screen_row_says_which_game(self) -> None:
        status = {"connected": True, "app": None, "title": "Skate", "game": "skate",
                  "url": "http://127.0.0.1:18140/games/skate"}
        row = activity.screen_of(status)
        self.assertEqual(row["game"], "skate")
        # The address is inside the house, so it stays out of the file.
        self.assertNotIn("url", row)
        self.assertEqual(activity.screen_of({**status, "game": "menu"})["game"], "menu")
        self.assertNotIn("game", activity.screen_of({**status, "game": "<script>"}))
        self.assertNotIn("game", activity.screen_of({**status, "game": None}))


class ThePretendLivingRoomPlaysAlong(unittest.TestCase):
    """tools/remote_preview.py is how the phone page is looked at with no
    room behind it. Its pretend P3 answers a game the way the real one does."""

    def test_a_game_shows_in_its_status_and_home_ends_it(self) -> None:
        source = (ROOT / "tools" / "remote_preview.py").read_text()
        self.assertIn('"games"]', source)
        self.assertIn('"game": self.game', source)
        self.assertIn('if kind in ("home", "ultra", "launch", "open", "standby", "lightsync"):', source)


if __name__ == "__main__":
    unittest.main()
