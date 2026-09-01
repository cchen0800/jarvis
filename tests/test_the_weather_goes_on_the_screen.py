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
from pathlib import Path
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


class ThePageFitsTheTelevisionTests(unittest.TestCase):
    """The forecast is a page, and a page that needs scrolling on a TV shows
    half an answer to a man who cannot scroll it.

    Measured in the panel at 1280x720: at a fixed pixel scale the layout
    needed 855px and two days of the week were simply cut off, with nothing on
    screen to say they were missing. The whole scale is a fraction of the
    height now, so it fits whatever television it lands on.
    """

    def setUp(self):
        self.page = (Path(__file__).resolve().parent.parent
                     / "web" / "weather.html").read_text()

    def test_the_type_scale_is_a_fraction_of_the_screen(self):
        for token in ("--t-label", "--t-body", "--t-day", "--t-head",
                      "--t-display"):
            line = next(l for l in self.page.splitlines() if token + ":" in l)
            self.assertIn("vh", line, f"{token} is not sized off the screen")

    def test_nothing_is_left_to_scroll(self):
        self.assertIn("overflow: hidden", self.page)

    def test_it_wears_the_stages_own_palette(self):
        """A second visual language on the same screen reads as a different
        machine. These are os.html's values, not new ones."""
        for colour in ("#090822", "#fffce1", "#b9b8d8", "#f07a52", "#1a8ed2"):
            self.assertIn(colour, self.page)
        self.assertIn("Inter Tight", self.page)

    def test_it_draws_the_shape_of_the_day(self):
        """The one thing neither a spoken sentence nor a card deck carries."""
        self.assertIn("scaleY", self.page)
        self.assertIn("track", self.page)

    def test_it_says_when_the_forecast_is_stale(self):
        """A fallback to the last good fetch must not pass for fresh."""
        self.assertIn("min old", self.page)

    def test_it_keeps_the_last_forecast_when_a_fetch_fails(self):
        """This page has nobody to tell, so an error screen is worse than a
        ten minute old number."""
        self.assertIn("forecast fetch failed", self.page)

    def test_it_escapes_what_it_did_not_write(self):
        self.assertIn("const esc =", self.page)
        for field in ("data.place", "now.sky", "d.sky"):
            self.assertIn(f"esc({field}", self.page)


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

    def test_it_puts_a_page_on_the_stage(self):
        """Chris asked twice, and the second time he was specific: "I want him
        to show me like a webpage regarding the weather." A card deck shows
        one card at a time on a timer, so the week is never on the screen at
        once and he cannot glance at it."""
        out, shown = self._act()
        self.assertEqual(shown["kind"], "panel")
        self.assertTrue(shown["src"].endswith("/weather-page"))
        self.assertEqual(shown["size"], "full")

    def test_it_returns_the_sentence_to_say(self):
        out, _ = self._act()
        self.assertEqual(out["said"], weather.spoken(SAMPLE))

    def test_the_page_is_served_where_the_stage_looks_for_it(self):
        self.assertTrue(server.WEATHER_PAGE.endswith("/weather-page"))
        self.assertIn("127.0.0.1", server.WEATHER_PAGE)

    def test_it_says_why_it_took_the_screen(self):
        """The panel's size ceiling lifts on a reason, and taking the TV with
        no reason recorded is how the stage ends up unexplainable."""
        _, shown = self._act()
        self.assertIn("weather", shown["because"].lower())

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
