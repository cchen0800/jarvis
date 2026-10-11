"""Chris, 2026-10-10: "remove the rain from the game".

No night picks rain or a storm, an island saved on a wet day reads as sun,
and the night's news never tells of rain.
"""
import datetime as dt
import json
import unittest

from homectl import island

TZ = dt.timezone(dt.timedelta(hours=-7))
START = dt.datetime(2026, 10, 5, 9, 0, tzinfo=TZ)


class NoRain(unittest.TestCase):
    def a_year(self, seed):
        isl = island.new(seed, START)
        isl = island.act(isl, "owner", {"action": "start", "name": "Pip", "house": 1}, START)
        seen = []
        for day in range(1, 366):
            now = START + dt.timedelta(days=day)
            island.catch_up(isl, now)
            seen.append(isl["weather"])
        return isl, seen

    def test_no_night_picks_rain_or_a_storm(self):
        for seed in (1, 7, 2026):
            _, seen = self.a_year(seed)
            self.assertFalse(set(seen) & set(island.WET), seed)
            self.assertEqual(set(seen), {"sun", "fog", "rainbow"}, seed)

    def test_most_days_are_sunny(self):
        _, seen = self.a_year(3)
        self.assertGreater(seen.count("sun"), len(seen) / 2)

    def test_an_island_saved_on_a_wet_day_reads_as_sun(self):
        for wet in island.WET:
            isl = island.new(1, START)
            isl = island.act(isl, "owner", {"action": "start", "name": "Pip", "house": 1}, START)
            isl["weather"] = wet
            self.assertEqual(island.tv(json.loads(json.dumps(isl)), START)["weather"], "sun")

    def test_the_nights_news_never_tells_of_rain(self):
        isl = island.new(5, START)
        isl = island.act(isl, "owner", {"action": "start", "name": "Pip", "house": 1}, START)
        isl["weather"] = "storm"
        p, told = isl["players"]["owner"], 0
        for day in range(200):
            news = island._event(isl, "owner", p, (START.date() + dt.timedelta(days=day)).isoformat())
            if news["kind"] == "weather":
                told += 1
                self.assertEqual(news["weather"], "sun")
        self.assertGreater(told, 10)

if __name__ == "__main__":
    unittest.main()
