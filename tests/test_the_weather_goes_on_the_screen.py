"""Asked to SHOW the weather, he shows it.

Chris, 2026-09-01: "If I ask him to show the weather, I want him to pull up a
forecast, you know what I mean, not just tell me. I want him to show and use
the stage."

He had no weather at all, so the question fell through to the brain and came
back as a paragraph to read out. A week of weather spoken is forty words
nobody can hold, and it is the wall of speech `CLAUDE.md` names: a screen was
right there.

No new stage kind. `eyebrow`/`headline`/`body`/`meta` is the whole card
vocabulary the deck already draws, and a day of weather fits it exactly, so
this reaches the television by the path that is already tested.
"""
import unittest
from unittest import mock

import server
from homectl import live, weather


SAMPLE = {
    "ok": True, "place": "West LA", "fresh": True, "age_s": 0,
    "now": {"temp": 68, "sky": "partly cloudy", "wind": 2},
    "days": [
        {"date": "2026-09-01", "high": 76, "low": 61, "sky": "partly cloudy",
         "rain": 0},
        {"date": "2026-09-02", "high": 77, "low": 58, "sky": "clear",
         "rain": 0},
        {"date": "2026-09-06", "high": 81, "low": 70, "sky": "clear",
         "rain": 25},
    ],
}


class TheCardsSayItWithoutSpeakingTests(unittest.TestCase):

    def setUp(self):
        self.deck = weather.cards(SAMPLE)

    def test_now_comes_first_because_that_is_what_he_asked(self):
        self.assertEqual(self.deck[0]["headline"], "68°")
        self.assertEqual(self.deck[0]["eyebrow"], "West LA")

    def test_every_day_gets_a_card(self):
        self.assertEqual(len(self.deck), 1 + len(SAMPLE["days"]))

    def test_the_first_day_is_called_today_not_a_date(self):
        self.assertEqual(self.deck[1]["eyebrow"], "today")

    def test_the_rest_are_weekdays_a_person_says(self):
        self.assertEqual(self.deck[3]["eyebrow"], "sunday")

    def test_rain_worth_planning_around_is_on_the_card(self):
        self.assertIn("25%", self.deck[3]["meta"])

    def test_a_dry_day_does_not_carry_an_empty_rain_line(self):
        self.assertNotIn("meta", self.deck[1])

    def test_the_cards_fit_the_vocabulary_the_stage_draws(self):
        for card in self.deck:
            self.assertLessEqual(set(card), {"eyebrow", "headline", "body",
                                             "meta", "accent"})
            self.assertTrue(card["headline"])


class TheVoiceSaysOneThingTests(unittest.TestCase):
    """The half he was complaining about."""

    def test_it_is_one_short_sentence(self):
        said = weather.spoken(SAMPLE)
        self.assertLessEqual(len(said.split()), 14)

    def test_it_answers_the_question_he_asked(self):
        said = weather.spoken(SAMPLE)
        self.assertIn("68", said)
        self.assertIn("76", said)

    def test_it_does_not_read_the_week_out(self):
        said = weather.spoken(SAMPLE)
        for later in ("77", "81", "58", "70"):
            self.assertNotIn(later, said)

    def test_rain_worth_knowing_is_mentioned(self):
        wet = {**SAMPLE, "days": [{**SAMPLE["days"][0], "rain": 60}]}
        self.assertIn("60", weather.spoken(wet))

    def test_no_forecast_says_so_rather_than_inventing_one(self):
        self.assertIn("cannot", weather.spoken({"days": []}))


class ItReachesTheScreenTests(unittest.TestCase):

    def _act(self):
        shown = {}
        with mock.patch.object(weather, "forecast", return_value=SAMPLE), \
             mock.patch.object(server, "_stage_show",
                               side_effect=lambda b: shown.update(b) or {"ok": True}):
            out = server._weather_action({})
        return out, shown

    def test_it_draws_a_deck(self):
        out, shown = self._act()
        self.assertEqual(shown["kind"], "cards")
        self.assertTrue(shown["cards"])

    def test_it_returns_the_sentence_to_say(self):
        out, _ = self._act()
        self.assertEqual(out["said"], weather.spoken(SAMPLE))

    def test_a_rainy_day_is_marked_on_the_screen(self):
        _, shown = self._act()
        wet = [c for c in shown["cards"] if c.get("accent") == "warn"]
        self.assertEqual(len(wet), 1)

    def test_a_dead_forecast_still_says_something(self):
        with mock.patch.object(weather, "forecast",
                               return_value={"days": [], "why": "offline"}):
            out = server._weather_action({})
        self.assertFalse(out["ok"])
        self.assertTrue(out["said"])


class EveryWayHeAsksTests(unittest.TestCase):
    """He asked to SEE it even when he did not use the word."""

    def _fast(self, said: str):
        with mock.patch.object(server, "_weather_action",
                               return_value={"said": "68, clear, high of 76."}) as act:
            out = server._fast_intent(said, speak=False)
        return out, act

    def test_the_phrasings_all_land(self):
        for said in ("show me the weather", "show the weather",
                     "what's the weather", "whats the weather today",
                     "the weather", "weather", "what is the weather like",
                     "hey jarvis show me the forecast"):
            with self.subTest(said=said):
                out, act = self._fast(said)
                self.assertTrue(act.called, f"{said!r} missed the fast lane")
                self.assertEqual(out, "68, clear, high of 76.")

    def test_it_does_not_swallow_a_different_question(self):
        for said in ("what's the weather in tokyo",
                     "turn on the lights"):
            with self.subTest(said=said):
                _, act = self._fast(said)
                self.assertFalse(act.called, f"{said!r} was eaten")


class BothDoorsTests(unittest.TestCase):
    """Six capabilities in this house were written twice with the bedroom
    running the copy nobody fixed. Not this one."""

    def test_the_model_can_reach_it(self):
        names = [f["name"] for g in live.tools_here()
                 for f in g.get("function_declarations", [])]
        self.assertIn("weather", names)

    def test_the_bedroom_goes_through_the_room_not_the_library(self):
        """Calling weather.forecast from live.Tools would hand the model
        numbers to read out, which is the habit Chris asked to break."""
        sent = {}
        t = live.Tools()
        t._server_post = lambda p, b, timeout=None: sent.update(path=p, body=b) or {}
        t._weather({})
        self.assertEqual(sent["path"], "/weather")

    def test_the_third_copy_sends_the_same_thing(self):
        got = {}
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: got.update(path=p, body=b or {}) or {}
        h._weather({})
        self.assertEqual(got["path"], "/weather")

    def test_the_tool_tells_the_model_not_to_read_it_out(self):
        for group in live.tools_here():
            for f in group.get("function_declarations", []):
                if f["name"] == "weather":
                    self.assertIn("screen", f["description"].lower())
                    self.assertIn("said", f["description"])
                    return
        self.fail("no weather tool")


if __name__ == "__main__":
    unittest.main()
