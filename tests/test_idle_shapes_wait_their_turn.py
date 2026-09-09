"""He draws on his own, and he knows whose screen it is.

The idle drawing is the one thing Jarvis does purely for fun without being
asked, so the rules around it are the whole feature: on the cadence and not
before; only in a lit room; only over his own idle deck, never a page Chris
is reading; never with the TV locked, the ceiling at memory, or in quiet
hours; and every drawing logged with the `because` written at the time, so
"what are you doing?" has something true to read back.

What changed on 2026-09-02: no brain draws it. The deep brain used to write a
hundred SVG strokes by hand every ten minutes, 20 to 85 seconds a time on a
connection of its own, and a typo in one stroke cost the picture. A 3D shape
is a name and a few numbers, so a seeded recipe picks one for free, and the
room is never asked to wait for a cat.
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import ambient, config, initiative, tvlock


def _room(lit: bool = True, showing: str = "idle", still_up: bool = False,
          ambient: bool = False):
    screen = {"showing": showing, "for_s": 40, "drawing": {"still_up": still_up}}
    if ambient:
        screen["ambient"] = True
    return {"lights": [{"name": "Bedroom bulb", "on": lit}], "screen": screen}


class IdleShapeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for target, attr, value in [
                (config, "STATE_FILE", root / "state.json"),
                (initiative, "LOG_FILE", root / "initiative.jsonl"),
                (initiative, "CEILING_FILE", root / "rung-ceiling")]:
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        self.posted: list[tuple] = []
        self.room = _room()
        self.headlines = ["SpaceX launches 60 satellites into orbit",
                          "Heavy rain expected across Los Angeles"]

        def no_brain(*a, **kw):
            raise AssertionError("the idle drawing asked the brain")

        for target, attr, value in [
                (ambient, "brain", no_brain),
                (ambient, "_brain", no_brain),
                (ambient, "_get", lambda path, timeout=10.0: self.room),
                (ambient, "_post", lambda path, body, timeout=15.0:
                    self.posted.append((path, body)) or {"ok": True}),
                (ambient, "is_quiet", lambda now=None: False),
                # The topical doodle reads the news. Four RSS feeds is not
                # something a test of the idle rules should touch, so the
                # headlines are handed over instead.
                (ambient, "_headlines", lambda: list(self.headlines)),
                (ambient, "SHAPES_ENABLED", True),
                (tvlock, "locked", lambda: False)]:
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        # Two in the afternoon, well clear of quiet hours either side.
        day = time.strftime("%Y-%m-%d")
        self.now = time.mktime(time.strptime(f"{day} 14:00", "%Y-%m-%d %H:%M"))

    def test_he_draws_once_when_it_is_his_turn(self) -> None:
        out = ambient.shape_tick(self.now)
        self.assertTrue(out and out.get("ok"), out)
        self.assertEqual(len(self.posted), 1)
        path, body = self.posted[0]
        self.assertEqual(path, "/tv/mark")
        self.assertTrue(body.get("objects") or body.get("strokes"),
                        "an empty drawing was posted")
        self.assertEqual(body["hold"], ambient.SHAPES_HOLD_S)
        # Whichever hand drew, the line reads back as an answer to "what
        # are you doing?": nobody asked, or here is what today is about.
        self.assertTrue(body["because"].startswith(("nobody asked", "today's news")),
                        body["because"])
        self.assertNotIn("caption", body)
        rows = initiative.recent()
        self.assertEqual(rows[0]["kind"], "drawing")
        self.assertEqual(rows[0]["because"], body["because"])
        self.assertEqual(rows[0]["about"], out["about"])
        self.assertTrue(rows[0]["recipe"])
        self.assertEqual(config.read_state().get("last_drawing_at"), self.now)
        self.assertEqual(initiative.noticing(), [],
                         "a drawing leaked onto the home screen as news")

    def test_every_hand_comes_round(self) -> None:
        """Three hands share the idle screen: a doodle about today's news, a
        doodle from a recipe, and a turning 3D shape. A tick that could only
        ever draw one of them is the bug Chris reported as "bring back
        doodling"."""
        drew = set()
        for i in range(40):
            self.posted.clear()
            out = ambient.shape_tick(self.now + i * ambient.SHAPES_EVERY_S)
            if out and out.get("ok"):
                drew.add(out["hand"])
                body = self.posted[0][1]
                self.assertEqual("strokes" in body, out["hand"] != "shapes")
        self.assertEqual(drew, {"today", "freehand", "shapes"},
                         "one of the three hands never drew")

    def test_a_day_with_no_drawable_news_still_draws(self) -> None:
        """Half the headlines are about a council vote or somebody's name and
        hold nothing a pen can draw. That is a recipe, never a blank TV."""
        self.headlines = ["He said she said and they all agreed",
                          "Council approves the motion after long debate"]
        drew = set()
        for i in range(20):
            out = ambient.shape_tick(self.now + i * ambient.SHAPES_EVERY_S)
            if out and out.get("ok"):
                drew.add(out["hand"])
        self.assertTrue(drew, "nothing drew at all")
        self.assertNotIn("today", drew, "it drew a headline with nothing in it")

    def test_the_news_never_reaches_the_room_over_the_wire(self) -> None:
        """The idle doodle must stay free and instant. It reads the feed the
        deck already caches; it does not ask a model what today is about."""
        def boom():
            raise RuntimeError("the news feed was unreachable")
        with mock.patch.object(ambient, "_headlines", boom):
            out = ambient.shape_tick(self.now)
        self.assertTrue(out and out.get("ok"), "a dead feed stopped him drawing")

    def test_it_is_free_and_instant(self) -> None:
        """No model call: the brain doubles above raise if touched, and the
        whole tick is over inside a second."""
        t0 = time.monotonic()
        self.assertTrue(ambient.shape_tick(self.now).get("ok"))
        self.assertLess(time.monotonic() - t0, 1.0)

    def test_once_a_turn_means_once(self) -> None:
        ambient.shape_tick(self.now)
        self.assertIsNone(ambient.shape_tick(self.now + ambient.SHAPES_EVERY_S / 2))
        self.assertEqual(len(self.posted), 1, "he drew twice in one turn")
        self.assertTrue(ambient.shape_tick(self.now + ambient.SHAPES_EVERY_S
                                           + 1).get("ok"))

    def test_he_never_draws_over_a_page_he_is_reading(self) -> None:
        for showing in ("panel", "text", "cards", "face", "url"):
            self.room = _room(showing=showing)
            self.assertIsNone(ambient.shape_tick(self.now), showing)
        self.room = _room(still_up=True)
        self.assertIsNone(ambient.shape_tick(self.now),
                          "he drew over his own unfinished drawing")
        self.assertEqual(self.posted, [])

    def test_the_rooms_own_card_deck_counts_as_idle(self) -> None:
        """The Mini rests on the ambient deck most of the day, and it is
        kind `cards`. Without this the drawing never gets a turn."""
        self.room = _room(showing="cards", ambient=True)
        self.assertTrue(ambient.shape_tick(self.now).get("ok"))
        self.room = _room(showing="cards")
        self.assertIsNone(ambient.shape_tick(self.now + ambient.SHAPES_EVERY_S
                                             + 1),
                          "he drew over a deck Chris asked for")

    def test_a_dark_room_a_locked_tv_and_quiet_hours_hold_his_hand(self) -> None:
        self.room = _room(lit=False)
        self.assertIsNone(ambient.shape_tick(self.now))
        self.room = _room()
        with mock.patch.object(tvlock, "locked", lambda: True):
            self.assertIsNone(ambient.shape_tick(self.now))
        with mock.patch.object(ambient, "is_quiet", lambda now=None: True):
            self.assertIsNone(ambient.shape_tick(self.now))
        with mock.patch.object(ambient, "SHAPES_ENABLED", False):
            self.assertIsNone(ambient.shape_tick(self.now))
        self.assertEqual(self.posted, [])
        self.assertNotIn("last_drawing_at", config.read_state(),
                         "a held hand still spent the turn")

    def test_a_ceiling_at_memory_keeps_him_off_the_screen(self) -> None:
        initiative.set_ceiling(0, by="test")
        self.assertIsNone(ambient.shape_tick(self.now))
        self.assertEqual(self.posted, [])

    def test_the_last_drawing_does_not_come_round_again(self) -> None:
        """Ten minutes apart, the same recipe twice reads as a stuck screen."""
        seen = []
        for i in range(4):
            out = ambient.shape_tick(self.now + i * (ambient.SHAPES_EVERY_S + 1))
            self.assertTrue(out.get("ok"), out)
            seen.append(initiative.recent()[0]["recipe"])
        for a, b in zip(seen, seen[1:]):
            self.assertNotEqual(a, b, seen)

    def test_a_stage_that_refuses_is_reported_not_hidden(self) -> None:
        def boom(path, body, timeout=15.0):
            raise OSError("the stage is down")

        with mock.patch.object(ambient, "_post", boom):
            out = ambient.shape_tick(self.now)
        self.assertIn("refused", out.get("error", ""))
        self.assertEqual(initiative.recent(), [], "a refused drawing was logged")

    def test_the_ambient_tick_carries_the_drawing(self) -> None:
        from homectl import standby
        quiet = {name: mock.patch.object(ambient, name, lambda now=None: None)
                 for name in ("mood_tick", "wake_tick", "brief_tick",
                              "screen_tick")}
        with mock.patch.object(standby, "is_off", lambda: False):
            for p in quiet.values():
                p.start()
                self.addCleanup(p.stop)
            out = ambient.tick(self.now, force=True)
        self.assertTrue(out.get("drawing", {}).get("ok"), out)
        self.assertNotIn("doodle", out)

    def test_status_names_the_knobs(self) -> None:
        st = ambient.status(self.now)
        self.assertIn("shapes_enabled", st)
        self.assertIn("shapes_every_s", st)
        self.assertIn("last_drawing_at", st)
        self.assertNotIn("doodle_enabled", st)


if __name__ == "__main__":
    unittest.main()
