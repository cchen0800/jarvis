"""The screensaver has a forecast panel and a "For you" panel.

Chris, 2026-10-12: "in the themes, there should be another bigger panel for
weather in the weather forecast for the next few days. There should also be
smart AI suggestions, you know, what a proactive agent would be able to send
to me on my TV."

Three things can go wrong without anybody seeing them, and each has a test:

1. The panel goes empty because a model is down. The rules' lines are the
   floor (homectl/suggest.py), and what the agent sent on purpose shows
   whatever the model writes.
2. The model puts something on a screen a guest can see. The rules that
   matter are in code: no amount of money, three lines at most, no dashes.
3. The forecast has one day in it. The home screen used to ask for one day
   and the file on disk kept that, so every other reader got one day too.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import suggest, weather

ROOT = Path(__file__).resolve().parent.parent

DAYS = [
    {"date": "2026-10-12", "high": 75, "low": 58, "sky": "clear", "rain": 0},
    {"date": "2026-10-13", "high": 66, "low": 55, "sky": "overcast", "rain": 20},
    {"date": "2026-10-14", "high": 63, "low": 54, "sky": "rain", "rain": 70},
    {"date": "2026-10-15", "high": 65, "low": 53, "sky": "showers", "rain": 55},
    {"date": "2026-10-16", "high": 70, "low": 55, "sky": "clear", "rain": 5},
]
FACTS = {
    "day": "2026-10-12", "weekday": "Monday", "time": "6:40 PM", "part": "evening",
    "weather": {"now": {"temp": 68, "sky": "clear", "wind": 4}, "days": DAYS},
    "notices": ["Kalshi moved against you. The Fed market is down 12 points since noon."],
    "reminders": [], "plan": {"what": "Day B: lower body", "extra": "Slow reps."},
    "sleep": {"hours": 5.9, "week_avg": 7.1}, "tasks": ["Buy lamp bulbs", "Return the splitter"],
    "bills": ["Spectrum"], "dates": [], "queue": ["How skateboards are made"],
}


class Kept(unittest.TestCase):
    """Each test gets its own file on disk and its own state."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.object(suggest, "CACHE", Path(tmp.name) / "suggestions.json"),
                      mock.patch.object(suggest, "_STATE", None),
                      mock.patch.object(suggest, "facts", return_value=dict(FACTS))):
            patch.start()
            self.addCleanup(patch.stop)


class TheRulesAreTheFloor(unittest.TestCase):
    def test_what_the_agent_sent_comes_first(self) -> None:
        rows = suggest.rules(FACTS)
        self.assertEqual(rows[0], {"title": "Kalshi moved against you", "kind": "notice", "pinned": True,
                                   "body": "The Fed market is down 12 points since noon."})

    def test_rain_on_the_way_names_its_day(self) -> None:
        titles = [r["title"] for r in suggest.rules(FACTS)]
        self.assertIn("Rain on Wednesday", titles)
        self.assertIn("Tomorrow is 9° cooler", titles)

    def test_a_quiet_day_still_says_the_weather(self) -> None:
        calm = {"day": "2026-10-12", "part": "afternoon",
                "weather": {"now": {"temp": 64, "sky": "overcast"}, "days": [dict(DAYS[0], rain=10)] * 3}}
        self.assertEqual([r["title"] for r in suggest.rules(calm)], ["Overcast, 64°"])

    def test_no_facts_is_no_lines(self) -> None:
        self.assertEqual(suggest.rules({"day": "2026-10-12", "part": "night"}), [])

    def test_drinks_and_the_knee_score_never_reach_the_model(self) -> None:
        health = {"plan": {"found": True, "what": "Day B", "extra": ""},
                  "sleep": {"logged": True, "hours": 7.2},
                  "drinks": {"used": 6, "cap": 7, "left": 1},
                  "knee": {"logged": True, "during": 4, "next_am": 5, "day": "2026-10-11"},
                  "lines": ["Drinks this week: 6 of 7, 1 left.", "Last knee score: 4 during."]}
        money = {"owed_to_chris": 340.0, "unpaid_bills": [{"name": "Spectrum", "amount": 81.5}], "unpaid_total": 81.5}
        with mock.patch("homectl.today.facts", return_value={"health": health, "money": money, "tasks": [], "calendar": []}):
            day = suggest._day()
        text = json.dumps(day)
        for private in ("drink", "knee", "340", "81.5"):
            self.assertNotIn(private, text.lower())
        self.assertEqual(day["bills"], ["Spectrum"])


class TheRulesAModelCannotBreak(unittest.TestCase):
    def test_an_amount_of_money_stays_off_the_screen(self) -> None:
        rows = suggest._clean([{"title": "Aaron owes you", "body": "He owes $340 for the lamps."},
                               {"title": "Skate today", "body": "Rain lands Wednesday."}])
        self.assertEqual([r["title"] for r in rows], ["Skate today"])

    # Lines the 2026-10-21 audit put through the old filter onto the TV.
    PRIVATE = ["Aaron still owes you 340 for the lamps", "Your knee was 5 out of 10 this morning",
               "Drinks are at 4 of 5 this week", "Net worth is 81,500",
               "Pay rent, 2,450 to Bilt", "USD 340", "fifty bucks", "two hundred dollars",
               "1.2k left", "5€", "¥500", "$.50", "Knee pain 4 today", "No drinks tonight",
               "Knee 6/10", "Spent 120 on groceries", "The Spectrum bill is 89.99"]
    # Lines that are his day and must still show.
    PLAIN = ["Tomorrow is 9° warmer", "91° tomorrow", "Rain lands Wednesday at 70%", "Payday",
             "Rent day in 3 days", "Sherwood pays today", "Easy 5k run",
             "Single-leg balance, 3 x 30 s", "Terminal knee extensions, 3 sets of 12",
             "Spectrum is due Friday", "Due Friday 9:30 PM", "Leg day: 4 sets of squats",
             "Rent is due on the 1st", "Lakers at 7:30"]

    def test_no_amount_no_drink_and_no_knee_score_however_it_is_written(self) -> None:
        for line in self.PRIVATE:
            self.assertEqual(suggest._clean([{"title": "Today", "body": line}]), [], line)
            self.assertEqual(suggest._clean([{"title": line, "body": ""}]), [], line)

    def test_his_plain_day_still_shows(self) -> None:
        for line in self.PLAIN:
            self.assertEqual(len(suggest._clean([{"title": line, "body": ""}])), 1, line)

    def test_an_amount_cut_short_is_still_an_amount(self) -> None:
        # Cut at the body's limit, "1,200 dollars" became "1,200…" and passed.
        body = "He owes about " + "very " * 20 + "much, 1,200 dollars for the trip."
        self.assertEqual(suggest._clean([{"title": "Aaron", "body": body}]), [])

    def test_a_private_notice_never_reaches_the_model_either(self) -> None:
        rows = [{"text": "Your knee was 5 out of 10 this morning"},
                {"text": "Skate park opens at 9"}]
        with mock.patch("homectl.initiative.noticing", return_value=rows):
            self.assertEqual(suggest._notices(), ["Skate park opens at 9"])

    def test_three_lines_at_most_and_each_one_short(self) -> None:
        rows = suggest._clean([{"title": f"Line {i} " + "word " * 30, "body": "b " * 100} for i in range(6)])
        self.assertEqual(len(rows), suggest.MAX)
        for r in rows:
            self.assertLessEqual(len(r["title"]), suggest.TITLE_MAX)
            self.assertLessEqual(len(r["body"]), suggest.BODY_MAX)

    def test_a_dash_is_taken_out(self) -> None:
        row = suggest._clean([{"title": "Skate today", "body": "Rain lands Wednesday — today is dry."}])[0]
        self.assertNotIn("—", row["body"])

    def test_an_answer_wrapped_in_words_is_still_read(self) -> None:
        answer = 'Here you go.\n```json\n[{"title": "Skate today", "body": "It is dry."}]\n```'
        self.assertEqual(suggest._parse(answer), [{"title": "Skate today", "body": "It is dry."}])
        self.assertEqual(suggest._parse("I would rather not."), [])

    def test_a_dev_run_asks_nobody(self) -> None:
        with mock.patch("urllib.request.urlopen") as net:
            self.assertEqual(suggest._ask("anything"), "")
        net.assert_not_called()

    def test_the_brain_is_asked_with_no_room_in_reach(self) -> None:
        """The `personal` profile has no light, speaker or TV behind it."""
        sent = {}

        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"answer": "[]"}).encode()

        def urlopen(req, timeout=0):
            sent.update(json.loads(req.data), url=req.full_url)
            return Answer()

        with mock.patch.object(suggest.devmode, "ACTIVE", False), \
                mock.patch("urllib.request.urlopen", side_effect=urlopen):
            suggest._ask("write them")
        self.assertEqual((sent["url"], sent["profile"], sent["background"]),
                         ("http://127.0.0.1:18134/ask", "personal", True))


class WhenTheModelIsAsked(Kept):
    T0 = 1_800_000_000.0
    ANSWER = '[{"title": "Skate today, not Wednesday", "body": "Rain lands Wednesday at 70%."}]'

    def test_its_lines_follow_what_the_agent_sent(self) -> None:
        with mock.patch.object(suggest, "_ask", return_value=self.ANSWER):
            got = suggest.refresh(watching=True)
        self.assertEqual(got["by"], "model")
        self.assertEqual([r["title"] for r in got["suggestions"]],
                         ["Kalshi moved against you", "Skate today, not Wednesday"])

    def test_a_brain_that_is_down_leaves_the_rules_lines(self) -> None:
        with mock.patch.object(suggest, "_ask", side_effect=OSError("refused")):
            got = suggest.refresh(watching=True)
        self.assertEqual(got["by"], "rules")
        self.assertEqual(len(got["suggestions"]), suggest.MAX)
        self.assertEqual(got["suggestions"][0]["title"], "Kalshi moved against you")

    def test_words_instead_of_lines_leave_the_rules_lines(self) -> None:
        # Read as [], prose emptied the panel until the facts changed.
        for answer in ("Sorry, I cannot see anything worth saying.", '[{"title": "x",]',
                       '[{"title": "Aaron owes you 340"}]'):
            with self.subTest(answer), mock.patch.object(suggest, "_ask", return_value=answer):
                suggest._STATE = None
                if suggest.CACHE.exists():
                    suggest.CACHE.unlink()
                got = suggest.refresh(watching=True)
            self.assertEqual(got["by"], "rules")
            self.assertEqual(len(got["suggestions"]), suggest.MAX)

    def test_an_empty_list_is_still_an_answer(self) -> None:
        with mock.patch.object(suggest, "_ask", return_value="[]"):
            got = suggest.refresh(watching=True)
        self.assertEqual(got["by"], "model")

    def test_nobody_watching_means_nobody_is_asked(self) -> None:
        with mock.patch.object(suggest, "_ask") as ask:
            suggest.refresh(watching=False)
        ask.assert_not_called()

    def test_the_same_facts_are_not_asked_about_twice(self) -> None:
        with mock.patch.object(suggest, "_ask", return_value=self.ANSWER) as ask:
            suggest.refresh(watching=True, now=self.T0)
            suggest.refresh(watching=True, now=self.T0 + suggest.MIN_GAP_S + 1)
        self.assertEqual(ask.call_count, 1)

    def test_new_facts_wait_out_the_gap_then_ask_again(self) -> None:
        later = dict(FACTS, part="night")
        with mock.patch.object(suggest, "_ask", return_value=self.ANSWER) as ask:
            suggest.refresh(watching=True, now=self.T0)
            with mock.patch.object(suggest, "facts", return_value=later):
                soon = suggest.refresh(watching=True, now=self.T0 + 60)
                self.assertEqual(ask.call_count, 1)
                # Lines about the evening do not stay up at night.
                self.assertEqual(soon["by"], "rules")
                suggest.refresh(watching=True, now=self.T0 + suggest.MIN_GAP_S + 1)
        self.assertEqual(ask.call_count, 2)

    def test_the_clock_alone_is_not_new_facts(self) -> None:
        self.assertEqual(suggest.signature(FACTS), suggest.signature(dict(FACTS, time="6:55 PM")))
        self.assertNotEqual(suggest.signature(FACTS), suggest.signature(dict(FACTS, part="night")))

    def test_the_tv_page_never_waits(self) -> None:
        """`current` hands back what is kept and reads behind it."""
        started = []
        with mock.patch.object(suggest.threading, "Thread", side_effect=lambda **k: started.append(k) or mock.Mock()):
            got = suggest.current(watching=True)
        self.assertEqual(got["suggestions"], [])
        self.assertEqual(len(started), 1)


class TheServerHandsThemToTheTV(unittest.TestCase):
    def test_the_screensaver_read_carries_the_lines(self) -> None:
        lines = [{"title": "Skate today", "body": "It is dry.", "kind": "idea"}]
        with mock.patch.object(server.suggest, "current", return_value={"ok": True, "suggestions": lines}) as read, \
                mock.patch.object(server, "_tvos_headlines", return_value={"headlines": []}), \
                mock.patch.object(server, "_tvos_standby_now", return_value={"on": True, "view": None, "under": None}):
            self.assertEqual(server._tvos_standby()["suggestions"], lines)
        self.assertEqual(read.call_args.kwargs, {"watching": True})

    def test_a_fault_there_never_empties_the_screensaver(self) -> None:
        with mock.patch.object(server.suggest, "current", side_effect=RuntimeError("no")), \
                mock.patch.object(server, "_tvos_headlines", return_value={"headlines": []}):
            got = server._tvos_standby()
        self.assertTrue(got["ok"])
        self.assertNotIn("suggestions", got)

    def test_a_guest_does_not_reach_them(self) -> None:
        for role in server.GUEST_ROLES:
            self.assertNotIn("/tvos/api/suggestions", server.allowed_paths(role))
            self.assertNotIn("/tvos/api/standby", server.allowed_paths(role))

    def test_the_place_he_stopped_is_the_one_the_queue_kept(self) -> None:
        # tvqueue writes position_s; reading "at" lost the place every time.
        row = {"title": "Dune trailer", "url": "https://youtu.be/x", "position_s": 754.0}
        with mock.patch("homectl.tvqueue.items", return_value=[]), \
                mock.patch("homectl.tvqueue.resumable", return_value=row), \
                mock.patch("homectl.tvqueue.label", return_value="Dune trailer"):
            got = suggest._watching()
        self.assertEqual(got["resume"]["at"], 754.0)
        self.assertEqual(suggest._clock(got["resume"]["at"]), "12:34")

    def test_ten_days_of_weather_are_ten(self) -> None:
        with mock.patch.object(server.weather, "forecast", return_value={"ok": True}) as asked:
            server.ROUTES["GET"]["/weather"]({"days": "10"}, {})
        self.assertEqual(asked.call_args.kwargs["days"], 10)


class TheForecastHasItsDays(unittest.TestCase):
    RAW = {"current": {"temperature_2m": 68, "weather_code": 0, "wind_speed_10m": 4},
           "hourly": {"time": [], "temperature_2m": [], "weather_code": []},
           "daily": {"time": [f"2026-10-{12 + i}" for i in range(7)],
                     "weather_code": [0] * 7, "temperature_2m_max": [70 + i for i in range(7)],
                     "temperature_2m_min": [55] * 7, "precipitation_probability_max": [0] * 7}}

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "weather.json"
        patch = mock.patch.object(weather, "CACHE", self.cache)
        patch.start()
        self.addCleanup(patch.stop)

    def test_one_day_asked_for_still_keeps_the_week(self) -> None:
        with mock.patch.object(weather, "_fetch", return_value=self.RAW) as fetch:
            self.assertEqual(len(weather.forecast(1)["days"]), 1)
            self.assertEqual(len(weather.forecast(5)["days"]), 5)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args.args, (weather.WEEK,))

    def test_a_short_file_from_before_is_read_again(self) -> None:
        self.cache.write_text(json.dumps({"ok": True, "at": time.time(), "now": {"temp": 60},
                                          "days": [{"date": "2026-10-12", "high": 70, "low": 55}]}))
        with mock.patch.object(weather, "_fetch", return_value=self.RAW) as fetch:
            self.assertEqual(len(weather.forecast(5)["days"]), 5)
        self.assertEqual(fetch.call_count, 1)

    def test_a_failed_read_hands_back_the_days_kept(self) -> None:
        with mock.patch.object(weather, "_fetch", return_value=self.RAW):
            weather.forecast(5)
        with mock.patch.object(weather, "_fetch", side_effect=OSError("offline")):
            got = weather.forecast(3, force=True)
        self.assertEqual((len(got["days"]), got["fresh"]), (3, False))


class ThePagesDrawThem(unittest.TestCase):
    """What the two pages must keep, read from their text."""

    def setUp(self) -> None:
        self.saver = (ROOT / "tvos" / "standby.js").read_text()
        self.css = (ROOT / "tvos" / "standby.css").read_text()
        self.os = (ROOT / "tvos" / "os.js").read_text()

    def test_the_tv_page_passes_both_to_the_screensaver(self) -> None:
        self.assertIn("suggestions:extras.suggestions || []", self.os)
        self.assertIn("drawForYou();drawCards();", self.saver)

    def test_the_panels_show_over_a_theme_too(self) -> None:
        hidden = next(l for l in self.css.splitlines() if l.startswith(".jsb.themed .jsb-shade"))
        self.assertNotIn(".jsb-side", hidden)

    def test_the_panels_have_no_blur(self) -> None:
        """Two panels this size, blurred again on every picture of a theme
        that moves, is the load that made the bedroom TV lag."""
        for line in self.css.splitlines():
            if line.startswith((".jsb-panel", ".jsb-side", ".jsb-fy")):
                self.assertNotIn("backdrop-filter", line)

    def test_the_panels_stand_clear_of_a_themes_words(self) -> None:
        for part in ("function themeWords()", "function placeSide(", "SIDE_SPOTS"):
            self.assertIn(part, self.saver)
        # Never the middle of the picture.
        spots = next(l for l in self.saver.splitlines() if "const SIDE_SPOTS=" in l)
        self.assertEqual(spots.count("'right'") + spots.count("'left'"), 6)

    def test_every_move_writes_both_of_its_ends(self) -> None:
        """A frame left for the bedroom TV's engine to work out stops and
        jumps. The panels use the screensaver's own `fly`, which writes
        both."""
        self.assertIn("[...side.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(36px)'},true", self.saver)
        self.assertIn("[...side.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(24px)'},false", self.saver)

    def test_for_you_is_the_one_panel(self) -> None:
        """Chris, 2026-10-12, on the forecast and News panels: "I don't like
        the new news page ... there's like two news for a lot of them" and
        "i want the weather integrated with every theme and not covering up
        stuff". A theme says the weather and the news its own way."""
        for gone in ("pNews", "pForecast", "jsb-p-news", "jsb-p-forecast", "drawNews", "drawForecast"):
            self.assertNotIn(gone, self.saver)
        for gone in (".jsb-nw-", ".jsb-fc-"):
            self.assertNotIn(gone, self.css)
        self.assertIn("const list=fyRows.children.length?[pForYou]:[];", self.saver)

    def test_one_story_shows_at_a_time(self) -> None:
        """ "I want just more news in the rotation because I notice you
        rotate three news all at the same time." One card, one story."""
        self.assertEqual(self.saver.count("'jsb-card jsb-c-news'"), 1)
        self.assertIn("story++;", self.saver)
        self.assertNotIn("storyCards", self.saver)

    def test_the_days_stand_in_our_weather_card(self) -> None:
        self.assertIn("const cWeather=el('div','jsb-card jsb-c-weather',el('div','jsb-wx-now',wxOrb,wxWhen,wxTemp,wxLine),wxDays);", self.saver)
        self.assertIn("cWeather.classList.toggle('has-days',days.length>=2);", self.saver)
        self.assertIn("const list=[cWeather];", self.saver)
        # The row of four cards still ends inside the screen:
        # 96 + 560 + 3 * 384 + 3 * 20 = 1868.
        wide = next(l for l in self.css.splitlines() if l.startswith(".jsb-c-weather.has-days{"))
        self.assertIn("width:560px", wide)

    def test_a_theme_gets_the_days_to_show_itself(self) -> None:
        self.assertIn("wind:w.wind,days:nextDays(6),hours:nextHours()}", self.saver)
        frame = (ROOT / "design" / "screensavers" / "frame.js").read_text()
        for part in ("function days(n = 4)", "days, daysLine, dayIcon,", "document.documentElement.dataset.days = '1';"):
            self.assertIn(part, frame)

    def test_the_first_fifty_themes_keep_their_small_card(self) -> None:
        """He asked for the themes of the last week only. The frame's own
        weather card, which the first fifty wear, is as it was."""
        frame = (ROOT / "design" / "screensavers" / "frame.js").read_text()
        self.assertNotIn("fr-wx-days", frame)
        self.assertNotIn("fr-wx-days", (ROOT / "design" / "screensavers" / "frame.css").read_text())

    def test_the_weather_is_not_said_twice(self) -> None:
        """With the days on the screen, For you leaves its line about the
        weather out."""
        self.assertIn("const daysShown=()=>nextDays().length>=2 && (!isTheme(scene) || themeSays('days')==='1');", self.saver)
        self.assertIn("!(said && x.kind==='weather')", self.saver)

    def test_a_theme_names_where_the_panel_may_stand(self) -> None:
        """Words on a canvas cannot be read from the TV page, so the panel
        once stood on a city's news board."""
        self.assertIn("const named=themeSays('forYou')", self.saver)
        self.assertIn("for(const sp of spots) if(hit(sp,k)<=SIDE_CLEAR)", self.saver)
        frame = (ROOT / "design" / "screensavers" / "frame.js").read_text()
        self.assertIn("document.documentElement.dataset.forYou = me?.dataset.forYou || '';", frame)

    def test_the_panel_is_as_wide_as_it_was_before_the_news(self) -> None:
        self.assertIn("const SIDE_W=460,", self.saver)
        side = next(l for l in self.css.splitlines() if l.startswith(".jsb-side{"))
        self.assertIn("right:96px;top:72px;width:460px", side)

    def test_the_rotation_is_long(self) -> None:
        import server
        from homectl import dashboard
        rows = [{"title": f"Story {i}", "source": "Paper", "published_at": 100 - i} for i in range(24)]
        jokes = [{"title": t} for t in ("A joke", "Another", "A third", "A fourth")]
        with mock.patch.object(dashboard, "news", return_value={"items": rows}) as news, \
                mock.patch.object(dashboard, "onion", return_value=jokes):
            got = server._tvos_headlines()["headlines"]
        news.assert_called_with(keep=dashboard.NEWS_POOL)
        self.assertEqual(len(got), 19)
        self.assertEqual(sum(1 for h in got if h["source"] == "Paper"), 16)
        # No two jokes side by side.
        funny = [i for i, h in enumerate(got) if h["source"] != "Paper"]
        self.assertTrue(all(b - a > 1 for a, b in zip(funny, funny[1:])))

    def test_the_briefing_keeps_its_twelve(self) -> None:
        """The longer list is the screensaver's only."""
        from homectl import dashboard
        rows = [{"title": f"Story {i}"} for i in range(24)]
        with mock.patch.object(dashboard, "_NEWS_ITEMS", rows), mock.patch.object(dashboard, "_NEWS_AT", time.time()):
            self.assertEqual(len(dashboard.news()["items"]), 12)
            self.assertEqual(len(dashboard.news(keep=dashboard.NEWS_POOL)["items"]), 24)

    def test_no_debug_hook_is_left_in(self) -> None:
        self.assertNotIn("window.__side", self.saver)


if __name__ == "__main__":
    unittest.main()
