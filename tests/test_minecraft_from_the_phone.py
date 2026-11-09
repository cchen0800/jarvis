"""Minecraft from the phone (Chris, 2026-11-06).

Minecraft (Java) is a Mac app on the Mini. The phone's pad sends keys,
buttons and looks; the server checks each one and passes it to the TV app
on the loopback (homectl/mcpad.py), which types it into the game only
(BurseStage GameHands.swift). These tests hold the server's half: what a
press may be, that the pad never waits behind the TV, and that leaving the
game lets go of every key.
"""
from __future__ import annotations

import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import activity, mcpad, tvos

PAGE = "http://127.0.0.1:18130/games/minecraft"


class Room:
    """A pretend bedroom with Minecraft: the panel, and what the pad sent."""

    def __init__(self, minecraft=True) -> None:
        self.sent: list[dict] = []
        self.state: dict = {"open": False}
        self.minecraft = minecraft

    def remote(self) -> tvos.Remote:
        def show_page(url):
            self.state = {"open": True, "src": url, "url": url, "title": ""}
            return {"ok": True}

        def home():
            self.state = {"open": False}
            return {"ok": True}

        def game(gid):
            return show_page(PAGE.replace("minecraft", gid or ""))

        nothing = lambda *a, **k: {"ok": True}  # noqa: E731
        hands = tvos.Hands(
            show_page=show_page, home=home, launcher=nothing, panel=lambda: dict(self.state),
            keys=nothing, type_text=nothing, click_at=nothing, pointer=nothing,
            scroll=nothing, media=nothing, nav=nothing, fill=nothing, volume=nothing,
            game=game, minecraft=self.sent.append if self.minecraft else None)
        return tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))


class WhatAPressMayBe(unittest.TestCase):
    def test_the_pad_presses(self) -> None:
        self.assertEqual(tvos.validate({"type": "mc", "key": "w", "down": True}),
                         {"type": "mc", "key": "w", "down": True})
        self.assertEqual(tvos.validate({"type": "mc", "button": "left", "down": False}),
                         {"type": "mc", "button": "left", "down": False})
        self.assertEqual(tvos.validate({"type": "mc", "look": [12, -3.33]}),
                         {"type": "mc", "look": [12.0, -3.3]})
        self.assertEqual(tvos.validate({"type": "mc", "beat": True}), {"type": "mc", "beat": True})

    def test_anything_else_is_refused(self) -> None:
        for bad in ({"type": "mc", "key": "command", "down": True},   # no Cmd+Q from a phone
                    {"type": "mc", "key": "w"},
                    {"type": "mc", "key": "w", "down": 1},
                    {"type": "mc", "button": "middle", "down": True},
                    {"type": "mc", "look": [9999, 0]},
                    {"type": "mc", "look": [1]},
                    {"type": "mc", "look": [True, 0]},
                    {"type": "mc", "beat": "yes"},
                    {"type": "mc", "key": "w", "down": True, "look": [1, 1]},
                    {"type": "mc", "do": "open"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tvos.validate(bad)

    def test_minecraft_is_a_game_on_this_machine_only(self) -> None:
        self.assertEqual(tvos.game_at(PAGE), "minecraft")
        self.assertIsNone(tvos.game_at("https://example.com/games/minecraft"))
        self.assertEqual(tvos.validate({"type": "game", "id": "minecraft"}),
                         {"type": "game", "id": "minecraft"})


class ThePadInTheRoom(unittest.TestCase):
    def test_opening_it_shows_its_page_and_opens_the_game(self) -> None:
        room = Room()
        out = room.remote().run_all([{"type": "game", "id": "minecraft"}])
        self.assertTrue(out["ok"])
        self.assertEqual(room.state["src"], PAGE)
        self.assertEqual(room.sent[-1], {"do": "open"})

    def test_the_phone_sees_minecraft_and_its_button(self) -> None:
        room = Room()
        r = room.remote()
        r.run_all([{"type": "game", "id": "minecraft"}])
        st = r.status()
        self.assertEqual(st["game"], "minecraft")
        self.assertIn("minecraft", st["features"])
        self.assertNotIn("minecraft", Room(minecraft=False).remote().status()["features"])

    def test_a_room_without_it_says_so(self) -> None:
        r = Room(minecraft=False).remote()
        self.assertFalse(r.run_all([{"type": "game", "id": "minecraft"}])["ok"])
        self.assertFalse(r.run_all([{"type": "mc", "key": "w", "down": True}])["ok"])

    def test_pad_presses_go_straight_through_and_wait_for_nothing(self) -> None:
        room = Room()
        r = room.remote()
        r.lock.acquire()          # a slow press holds the room
        try:
            out = r.run_all([{"type": "mc", "key": "w", "down": True},
                             {"type": "mc", "look": [4, 1]}])
        finally:
            r.lock.release()
        self.assertTrue(out["ok"])
        self.assertEqual(room.sent, [{"type": "mc", "key": "w", "down": True},
                                     {"type": "mc", "look": [4.0, 1.0]}])

    def test_home_leaves_the_game(self) -> None:
        room = Room()
        r = room.remote()
        r.run_all([{"type": "game", "id": "minecraft"}])
        r.run_all([{"type": "home"}])
        self.assertEqual(room.sent[-2:], [{"do": "open"}, {"do": "leave"}])

    def test_home_reaches_the_game_after_the_tv_app_forgot_it(self) -> None:
        # 2026-11-08: the TV app restarted under a running game, its panel
        # said Home, and three Home presses left the game on the TV.
        room = Room()
        room.state = {"open": True, "src": "http://127.0.0.1:18130/", "url": "", "title": "Home"}
        room.remote().run_all([{"type": "home"}])
        self.assertIn({"do": "leave"}, room.sent)

    def test_another_app_leaves_it_too(self) -> None:
        room = Room()
        r = room.remote()
        r.run_all([{"type": "game", "id": "minecraft"}])
        r.run_all([{"type": "launch", "service": "youtube"}])
        self.assertEqual(room.sent[-1], {"do": "leave"})

    def test_pad_presses_are_not_rows_in_the_record(self) -> None:
        self.assertEqual(activity.press_names([{"type": "mc", "look": [1, 1]},
                                               {"type": "mc", "key": "w", "down": True}]), [])


class TheLoopback(unittest.TestCase):
    def test_a_press_is_one_datagram_without_its_type(self) -> None:
        got = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        got.bind(("127.0.0.1", 0))
        got.settimeout(2)
        self.addCleanup(got.close)
        with patch.object(mcpad, "PORT", got.getsockname()[1]):
            mcpad.send({"type": "mc", "key": "space", "down": True})
            mcpad.send({"type": "mc", "let_go": True})
            mcpad.send({"do": "leave"})
            seen = [json.loads(got.recv(512)) for _ in range(3)]
        self.assertEqual(seen, [{"key": "space", "down": True}, {"do": "let_go"}, {"do": "leave"}])

    def test_nobody_listening_is_not_an_error(self) -> None:
        with patch.object(mcpad, "PORT", 9):     # the discard port, closed here
            mcpad.send({"type": "mc", "beat": True})



class TheWifiLine(unittest.TestCase):
    """Pad presses ride the phone's Wi-Fi line with no wait (2026-11-08,
    "too much delay"): the Mini runs them at once, in order, and answers
    nothing; every other press still gets its answer."""

    class Channel:
        readyState = "open"

        def __init__(self) -> None:
            self.said: list[dict] = []

        def send(self, text: str) -> None:
            self.said.append(json.loads(text))

    def hear(self, messages: list[dict]) -> tuple[list, "TheWifiLine.Channel"]:
        import asyncio
        from homectl import rtc
        ran: list = []
        ch = self.Channel()
        line = rtc._Line(None)
        before = dict(rtc._claims)                   # leave the line's memory as it was
        self.addCleanup(lambda: (rtc._claims.clear(), rtc._claims.update(before)))
        run = lambda room, actions: (ran.append((room, actions)), (200, {"ok": True}))[1]  # noqa: E731

        async def go() -> None:
            for i, m in enumerate(messages):
                await rtc._hear(line, ch, json.dumps({"id": f"press{i:05d}x", **m}), run)
        asyncio.run(go())
        return ran, ch

    def test_pad_presses_run_in_order_and_answer_nothing(self) -> None:
        keys = [{"type": "mc", "key": "w", "down": d} for d in (True, False, True, False)]
        ran, ch = self.hear([{"room": "bedroom", "actions": [k]} for k in keys])
        self.assertEqual([a[1][0] for a in ran], keys)
        self.assertEqual(ch.said, [])

    def test_other_presses_still_get_their_answer(self) -> None:
        ran, ch = self.hear([{"room": "bedroom", "actions": [{"type": "home"}]}])
        self.assertEqual(ran, [("bedroom", [{"type": "home"}])])
        self.assertTrue(any(m.get("status") == 200 for m in ch.said))

    def test_the_living_room_takes_no_pad_shortcut(self) -> None:
        ran, ch = self.hear([{"room": "living", "actions": [{"type": "mc", "beat": True}]}])
        self.assertTrue(ch.said)                       # answered the ordinary way


class ItsPage(unittest.TestCase):
    def test_the_tv_app_gets_its_own_page_with_its_style(self) -> None:
        import server
        found = server._game_file("/games/minecraft")
        self.assertEqual(found[0], server.MINECRAFT_PAGE)
        self.assertTrue(found[0].is_file())
        self.assertIn("style-src 'unsafe-inline'", server.MINECRAFT_CSP)
        self.assertIn("script-src 'self'", server.MINECRAFT_CSP)


if __name__ == "__main__":
    unittest.main()
