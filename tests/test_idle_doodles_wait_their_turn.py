"""He doodles on his own, and he knows whose screen it is.

The idle doodle is the first thing Jarvis does purely for fun without being
asked, so the rules around it are the whole feature: at most once an hour;
only in a lit room; only over his own idle deck, never a page Chris is
reading; never with the TV locked, the ceiling at memory, or in quiet hours;
and every drawing logged with the `because` written at the time, so "what
are you doing?" has something true to read back. The brain draws; the code
decides whether it is his turn, and a brain that answers junk costs nothing
but the hour.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import ambient, config, initiative, journal, tvlock

CAT = json.dumps({
    "strokes": [{"d": "M50 35 C30 35 25 55 30 68 C35 80 65 80 70 68 Z"},
                {"d": "M33 44 L28 26 L44 36"}, {"d": "M67 44 L72 26 L56 36"},
                {"d": "M48 62 L52 62 L50 65 Z", "color": "coral"}],
    "caption": "a cat, allegedly",
    "because": "the room was quiet and the deck looked lonely"})


def _room(lit: bool = True, showing: str = "idle", still_up: bool = False,
          ambient: bool = False):
    screen = {"showing": showing, "for_s": 40, "doodle": {"still_up": still_up}}
    if ambient:
        screen["ambient"] = True
    return {"lights": [{"name": "Bedroom bulb", "on": lit}], "screen": screen}


class IdleDoodleTests(unittest.TestCase):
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
        self.prompts: list[str] = []
        self.asked_with: list[dict] = []
        self.answer = CAT
        self.room = _room()

        def fake_brain(prompt: str, timeout: float = 60.0, **kw) -> str:
            # **kw so the double keeps the real signature. The doodle asks in
            # the background and with no tools now, and a stand-in that
            # cannot be called the way the caller calls it proves nothing.
            self.prompts.append(prompt)
            self.asked_with.append(kw)
            return self.answer

        # The world feeds are network calls; a unit test gets quiet ones and
        # the world test below substitutes its own.
        from homectl import dashboard, weather
        from homectl import spotify as sp
        for target, attr, value in [
                (dashboard, "news", lambda force=False: {"items": []}),
                (weather, "forecast", lambda **kw: {"days": []}),
                (sp, "current", lambda: {"playing": False}),
                (ambient, "brain", fake_brain),
                (ambient, "_get", lambda path, timeout=10.0: self.room),
                (ambient, "_post", lambda path, body, timeout=15.0:
                    self.posted.append((path, body)) or {"ok": True}),
                (ambient, "is_quiet", lambda now=None: False),
                (ambient, "DOODLE_ENABLED", True),
                (tvlock, "locked", lambda: False),
                (journal, "_yesterday_state", lambda: "## Jarvis state\n"
                                                      "Quiet day.")]:
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        # Two in the afternoon, well clear of quiet hours either side.
        day = time.strftime("%Y-%m-%d")
        self.now = time.mktime(time.strptime(f"{day} 14:00", "%Y-%m-%d %H:%M"))

    def test_he_draws_once_when_it_is_his_turn(self) -> None:
        out = ambient.doodle_tick(self.now)
        self.assertTrue(out and out.get("ok"), out)
        self.assertEqual(len(self.posted), 1)
        path, body = self.posted[0]
        self.assertEqual(path, "/tv/mark")
        self.assertEqual(len(body["strokes"]), 4)
        self.assertEqual(body["because"],
                         "the room was quiet and the deck looked lonely")
        self.assertEqual(body["hold"], ambient.DOODLE_HOLD_S)
        rows = initiative.recent()
        self.assertEqual(rows[0]["kind"], "doodle")
        self.assertEqual(rows[0]["because"], body["because"])
        self.assertEqual(config.read_state().get("last_doodle_at"), self.now)
        self.assertEqual(initiative.noticing(), [],
                         "a doodle caption leaked onto the home screen as news")

    def test_he_draws_on_his_own_connection(self) -> None:
        """A drawing nobody asked for must not make the room unanswerable.

        The brain holds ONE session behind a lock, and this ask measured 20
        to 85 seconds on the Mini, every ten minutes, all day. For all of it
        a question asked out loud queued behind a picture of a cat. It goes
        to a session of its own now, and with no tools: the prompt already
        says answer from this text and open nothing, so taking them away
        costs the drawing nothing and makes that true rather than asked for.
        """
        ambient.doodle_tick(self.now)
        self.assertEqual(len(self.asked_with), 1)
        self.assertTrue(self.asked_with[0].get("background"),
                        "the doodle still holds the session Chris needs")
        self.assertFalse(self.asked_with[0].get("tools", True))

    def test_once_a_turn_means_once(self) -> None:
        # The cadence is a knob (ten minutes by day since 2026-09-01, so he is
        # always drawing); what must hold is that half a turn later he waits.
        ambient.doodle_tick(self.now)
        self.assertIsNone(ambient.doodle_tick(self.now + ambient.DOODLE_EVERY_S / 2))
        self.assertEqual(len(self.prompts), 1, "the brain was asked twice")
        self.assertTrue(ambient.doodle_tick(self.now + ambient.DOODLE_EVERY_S
                                            + 1).get("ok"))

    def test_he_never_draws_over_a_page_he_is_reading(self) -> None:
        for showing in ("panel", "text", "cards", "face", "url"):
            self.room = _room(showing=showing)
            self.assertIsNone(ambient.doodle_tick(self.now), showing)
        self.room = _room(still_up=True)
        self.assertIsNone(ambient.doodle_tick(self.now),
                          "he drew over his own unfinished doodle")
        self.assertEqual(self.prompts, [], "the brain was woken for nothing")

    def test_the_rooms_own_card_deck_counts_as_idle(self) -> None:
        """The Mini rests on the ambient deck most of the day, and it is
        kind `cards`. Without this the hourly doodle never gets a turn."""
        self.room = _room(showing="cards", ambient=True)
        self.assertTrue(ambient.doodle_tick(self.now).get("ok"))
        self.room = _room(showing="cards")
        self.assertIsNone(ambient.doodle_tick(self.now + ambient.DOODLE_EVERY_S
                                              + 1),
                          "he drew over a deck Chris asked for")

    def test_a_dark_room_a_locked_tv_and_quiet_hours_hold_his_hand(self) -> None:
        self.room = _room(lit=False)
        self.assertIsNone(ambient.doodle_tick(self.now))
        self.room = _room()
        with mock.patch.object(tvlock, "locked", lambda: True):
            self.assertIsNone(ambient.doodle_tick(self.now))
        with mock.patch.object(ambient, "is_quiet", lambda now=None: True):
            self.assertIsNone(ambient.doodle_tick(self.now))
        with mock.patch.object(ambient, "DOODLE_ENABLED", False):
            self.assertIsNone(ambient.doodle_tick(self.now))
        self.assertEqual(self.prompts, [])
        self.assertNotIn("last_doodle_at", config.read_state(),
                         "a held hand still spent the hour")

    def test_a_ceiling_at_memory_keeps_him_off_the_screen(self) -> None:
        initiative.set_ceiling(0, by="test")
        self.assertIsNone(ambient.doodle_tick(self.now))
        self.assertEqual(self.prompts, [])

    def test_a_silent_brain_gets_a_retry_and_junk_spends_the_hour(self) -> None:
        """An empty answer means the brain is down or cold (a deploy just
        restarted it), so he tries again in a few minutes. A drawing that
        cannot be drawn is the brain's own doing and costs the hour."""
        self.answer = "I would rather not draw today."
        self.assertIn("skipped", ambient.doodle_tick(self.now))
        self.assertIsNone(ambient.doodle_tick(self.now + 60),
                          "a silent brain was asked again a minute later")
        self.answer = json.dumps({"strokes": ["<script>alert(1)</script>"],
                                  "because": "mischief"})
        out = ambient.doodle_tick(self.now + ambient.DOODLE_RETRY_S + 1)
        self.assertIn("undrawable", out.get("skipped", ""),
                      "the retry never came")
        self.assertIsNone(ambient.doodle_tick(self.now + ambient.DOODLE_RETRY_S
                                              + 400),
                          "junk did not spend the hour")
        self.assertEqual(len(self.prompts), 2)
        self.assertEqual(self.posted, [])
        self.assertEqual(initiative.recent(), [], "junk was logged as a doodle")

    def test_recent_doodles_ride_the_prompt(self) -> None:
        initiative.log({"kind": "doodle", "rung": 1, "caption": "a lonely sock",
                        "because": "laundry day"})
        ambient.doodle_tick(self.now)
        self.assertIn("a lonely sock", self.prompts[0])
        self.assertIn("Quiet day.", self.prompts[0],
                      "yesterday's thread never reached the drawing hand")

    def test_the_world_reaches_his_hand(self) -> None:
        """A flood in the news should be able to become a wave, so the
        headlines, the forecast and the song ride the prompt."""
        from homectl import dashboard, weather
        from homectl import spotify as sp
        with mock.patch.object(dashboard, "news", lambda force=False: {
                "items": [{"title": "Floods sweep through Valencia",
                           "source": "Reuters"}]}), \
             mock.patch.object(weather, "forecast", lambda **kw: {
                "days": [{"high": 81, "low": 64, "sky": "clear", "rain": 0}],
                "now": {"temp": 78, "sky": "clear", "wind": 5}}), \
             mock.patch.object(sp, "current", lambda: {
                "playing": True, "track": "Blue in Green",
                "artist": "Miles Davis"}):
            self.assertTrue(ambient.doodle_tick(self.now).get("ok"))
        prompt = self.prompts[0]
        self.assertIn("Floods sweep through Valencia", prompt)
        self.assertIn("weather in Los Angeles: 78, clear", prompt)
        self.assertIn("playing: Blue in Green by Miles Davis", prompt)
        self.assertIn("A flood in the news is a", prompt)
        self.assertIn("like an illustrator", prompt)
        self.assertIn('"fill"', prompt, "the hand was never told it can fill")

    def test_a_dead_feed_costs_a_line_not_the_doodle(self) -> None:
        from homectl import dashboard

        def boom(force=False):
            raise OSError("the feed is down")

        with mock.patch.object(dashboard, "news", boom):
            self.assertTrue(ambient.doodle_tick(self.now).get("ok"))
        self.assertNotIn("news (", self.prompts[0])

    def test_a_typo_in_one_stroke_costs_that_stroke_not_the_picture(self) -> None:
        """The brain hand-writes a hundred stroke objects; on the TV one of
        them carried `0.15"` and the whole drawing was thrown away."""
        self.answer = ('```json\n{\n  "strokes": [\n'
                       '    {"d": "M10 10 L90 90", "color": "ink", "width": 7},\n'
                       '    {"d": "M10 90 L90 10", "color": "azure", "fill": '
                       '"azure", "opacity": 0.15"},\n'
                       '    {"d": "M50 10 L50 90", "color": "coral", "width": 3,}\n'
                       '  ],\n  "caption": "Pipe Down",\n'
                       '  "because": "Drake on the speakers, drew the moment."\n'
                       '}\n```')
        out = ambient.doodle_tick(self.now)
        self.assertTrue(out.get("ok"), out)
        path, body = self.posted[0]
        self.assertEqual([s["d"] for s in body["strokes"]],
                         ["M10 10 L90 90", "M10 90 L90 10", "M50 10 L50 90"])
        self.assertEqual(body["strokes"][1]["opacity"], 0.15)
        self.assertEqual(body["caption"], "Pipe Down")
        self.assertEqual(body["because"], "Drake on the speakers, drew the moment.")

    def test_the_ambient_tick_carries_the_doodle(self) -> None:
        from homectl import standby
        quiet = {name: mock.patch.object(ambient, name, lambda now=None: None)
                 for name in ("mood_tick", "wake_tick", "brief_tick",
                              "screen_tick")}
        with mock.patch.object(standby, "is_off", lambda: False):
            for p in quiet.values():
                p.start()
                self.addCleanup(p.stop)
            out = ambient.tick(self.now, force=True)
        self.assertTrue(out.get("doodle", {}).get("ok"), out)


if __name__ == "__main__":
    unittest.main()
