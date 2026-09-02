"""Basis holds Chris's body data and Jarvis could not read a line of it.

On 2026-08-31 Chris asked Jarvis about his ACL rehab plan, and the answer
came from nowhere: the plan is a markdown table in ~/health/training and the
sleep, drinks, knee and lift data are in Basis's SQLite on the same Mini.
This is the read side (from the database, read-only) and the write side
(through Basis's own HTTP endpoints, so its safety checks run).

Every read here runs against a throwaway database and a throwaway plan file.
The dev profile must never open the real ones, and no test may either.
"""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import tests.support  # noqa: F401
from homectl import config, health

SCHEMA = """
CREATE TABLE sleep (day TEXT PRIMARY KEY, hours REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual', score INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE drinks (id INTEGER PRIMARY KEY, day TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    logged_at TEXT NOT NULL DEFAULT (datetime('now')), plan INTEGER);
CREATE TABLE knee (day TEXT PRIMARY KEY, during INTEGER, next_am INTEGER,
    note TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE sessions (id INTEGER PRIMARY KEY, day TEXT NOT NULL,
    workout TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
    sets_target INTEGER NOT NULL DEFAULT 3);
CREATE TABLE weights (id INTEGER PRIMARY KEY, measured_at TEXT NOT NULL,
    day TEXT NOT NULL, weight_lb REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL DEFAULT (datetime('now')));
"""

TODAY = "2026-09-02"          # a Wednesday
PLAN = """# This week: Mon Aug 31 to Sun Sep 6

| Day | What you do | Extra for the left leg |
|---|---|---|
| **Mon Aug 31** | Day A | Do the test below first. |
| **Tue Sep 1** | Off | Wall-sit style holds only. 5 holds, 45 seconds each. |
| **Wed Sep 2** | Day B | Single-leg leg press: 2 extra sets, left leg only. |
| **Sat Sep 5** | Skate | Your one skate this week. No leg work that day. |
"""


class _Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.db = root / "basis.db"
        conn = sqlite3.connect(self.db)
        conn.executescript(SCHEMA)
        conn.commit()
        conn.close()
        (root / "training").mkdir()
        (root / "training" / "week-2026-08-24.md").write_text("| old |\n")
        (root / "training" / "week-2026-08-31.md").write_text(PLAN)
        self.env = mock.patch.dict(config.ENV, {"BASIS_DB": str(self.db),
                                                "HEALTH_DIR": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def sql(self, q, *args):
        conn = sqlite3.connect(self.db)
        conn.execute(q, args)
        conn.commit()
        conn.close()


class ReadTests(_Sandbox):

    def test_the_dev_profile_never_opens_his_real_files(self):
        with mock.patch.dict(config.ENV, {"BASIS_DB": "", "HEALTH_DIR": ""}):
            self.assertIn("dev-context", str(health._db()))
            self.assertIn("dev-context", str(health._plan_dir()))
            self.assertNotIn("apps/basis", str(health._db()))

    def test_sleep_is_last_night_against_the_week(self):
        for i, hours in enumerate((7.5, 5.0, 6.5)):
            day = (date.fromisoformat(TODAY) - timedelta(days=i + 1)).isoformat()
            self.sql("INSERT INTO sleep (day, hours) VALUES (?, ?)", day, hours)
        self.sql("INSERT INTO sleep (day, hours) VALUES (?, ?)", TODAY, 4.9)
        s = health.sleep(TODAY)
        self.assertEqual(s["hours"], 4.9)
        self.assertTrue(s["logged"])
        self.assertEqual(s["week_avg"], 6.3)
        self.assertEqual(s["week_nights"], 3)

    def test_an_unlogged_night_says_so(self):
        s = health.sleep(TODAY)
        self.assertFalse(s["logged"])
        self.assertIsNone(s["hours"])

    def test_drinks_count_monday_to_sunday(self):
        self.sql("INSERT INTO drinks (day, count) VALUES (?, ?)", "2026-08-30", 4)  # last week
        self.sql("INSERT INTO drinks (day, count) VALUES (?, ?)", "2026-08-31", 2)
        self.sql("INSERT INTO drinks (day, count) VALUES (?, ?)", TODAY, 1)
        d = health.drinks(TODAY)
        self.assertEqual((d["used"], d["left"], d["today"]), (3, 2, 1))
        self.assertEqual(d["week_of"], "2026-08-31")

    def test_the_morning_knee_score_is_owed_until_written(self):
        self.sql("INSERT INTO knee (day, during, next_am, note) VALUES (?, ?, ?, ?)",
                 "2026-08-30", 4, None, "switch felt weak")
        k = health.knee(TODAY)
        self.assertTrue(k["pending"])
        self.sql("UPDATE knee SET next_am = 2 WHERE day = '2026-08-30'")
        self.assertFalse(health.knee(TODAY)["pending"])

    def test_the_rotation_names_the_next_lift_day(self):
        self.assertEqual(health.workout(TODAY)["letter"], "A")
        self.sql("INSERT INTO sessions (day, workout, started_at, finished_at) "
                 "VALUES (?, ?, ?, ?)", "2026-08-31", "A", "x", "y")
        w = health.workout(TODAY)
        self.assertEqual((w["letter"], w["today"]), ("B", False))
        self.sql("INSERT INTO sessions (day, workout, started_at) VALUES (?, ?, ?)",
                 TODAY, "B", "x")
        w = health.workout(TODAY)
        self.assertEqual((w["letter"], w["today"], w["finished"]), ("B", True, False))

    def test_the_plan_finds_todays_row_by_its_date_not_its_position(self):
        p = health.plan(TODAY)
        self.assertTrue(p["found"])
        self.assertEqual(p["what"], "Day B")
        self.assertIn("left leg only", p["extra"])
        self.assertEqual(p["file"], "week-2026-08-31.md")
        gap = health.plan("2026-09-03")           # Thursday has no row
        self.assertFalse(gap["found"])
        self.assertIn("no row", gap["why"])

    def test_the_newest_plan_wins(self):
        (Path(self.tmp.name) / "training" / "week-2026-09-07.md").write_text(
            "| **Wed Sep 2** | Day C | nothing |\n")
        self.assertEqual(health.plan(TODAY)["what"], "Day C")

    def test_today_survives_a_missing_database(self):
        with mock.patch.dict(config.ENV, {"BASIS_DB": str(self.db) + ".gone"}):
            data = health.today(TODAY)
        self.assertIn("error", data["sleep"])
        self.assertTrue(data["plan"]["found"])
        self.assertTrue(any("Day B" in l for l in data["lines"]))
        self.assertFalse(any("slept" in l for l in data["lines"]))

    def test_the_lines_say_the_facts_plainly(self):
        self.sql("INSERT INTO sleep (day, hours) VALUES (?, ?)", TODAY, 5.2)
        self.sql("INSERT INTO drinks (day, count) VALUES (?, ?)", "2026-08-31", 2)
        lines = health.today(TODAY)["lines"]
        text = " ".join(lines)
        self.assertIn("Day B", text)
        self.assertIn("5.2 hours", text)
        self.assertIn("2 of 5, 3 left", text)


class WriteTests(_Sandbox):

    def setUp(self):
        super().setUp()
        self.sent = []
        self.post = mock.patch.object(
            health, "_post", side_effect=lambda p, f: self.sent.append((p, f)) or {})
        self.post.start()

    def tearDown(self):
        self.post.stop()
        super().tearDown()

    def test_a_drink_goes_through_basis_and_comes_back_as_a_fresh_read(self):
        out = health.log_drinks(2)
        self.assertEqual(self.sent, [("/api/drinks", {"count": 2})])
        self.assertTrue(out["ok"])
        self.assertIn("left", out["now"])

    def test_a_knee_score_needs_a_number_out_of_ten(self):
        with self.assertRaises(ValueError):
            health.log_knee()
        with self.assertRaises(ValueError):
            health.log_knee(during=14)
        health.log_knee(next_am=3, note="fine")
        self.assertEqual(self.sent[0][0], "/api/knee")
        self.assertEqual(self.sent[0][1]["next_am"], 3)

    def test_sleep_refuses_a_number_that_is_not_a_night(self):
        with self.assertRaises(ValueError):
            health.log_sleep(0)
        with self.assertRaises(ValueError):
            health.log_sleep(30)
        health.log_sleep(6.5)
        self.assertEqual(self.sent[0], ("/api/sleep", {"hours": 6.5, "day": None}))

    def test_a_set_lands_with_the_letter_he_named(self):
        health.log_set("Leg Press", weight_lb=180, reps=9, rir=2, letter="B")
        path, form = self.sent[0]
        self.assertEqual(path, "/api/sets")
        self.assertEqual(form["letter"], "B")
        self.assertEqual(form["weight_lb"], 180)

    def test_basis_refusal_is_reported_not_swallowed(self):
        self.post.stop()
        import io
        import urllib.error

        def refuse(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 400, "bad", {},
                                         io.BytesIO(b'{"error": "220 reps is a typo"}'))
        with mock.patch("urllib.request.urlopen", refuse):
            with self.assertRaises(RuntimeError) as cm:
                health.log_set("Leg Press", reps=220)
        self.assertIn("typo", str(cm.exception))
        self.post.start()


if __name__ == "__main__":
    unittest.main()
