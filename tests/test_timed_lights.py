"""Timed lights: a look, a lamp theme, a show or lights off at a time
(Chris, 2026-12-08: "lights on at a certain time"). Labs, off by default.

What works means, with a fake clock and fake presses:
- a row fires once at its minute, and not a minute before
- it skips its days off
- a restart (a fresh tick on the same file) never fires it twice
- a row more than 10 minutes late is skipped, never fired late
- nothing fires while the Labs switch is off, and the switch starts off
- sunset on 2026-12-09 in West LA is 16:45, give or take 3 minutes
- each kind of row reaches the phone's own function, and none reaches a TV
- /routines is the owner's only
"""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import server
from homectl import routines, settings


def at(y, mo, d, h, mi, s=0) -> float:
    return datetime(y, mo, d, h, mi, s).timestamp()


class TimedLights(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.calls: list[dict] = []
        patches = [
            mock.patch.object(routines, "FILE", self.tmp / "routines.json"),
            mock.patch.object(settings, "_stored", lambda: {"timed_lights": True}),
            mock.patch.dict(routines._doers, {
                w: (lambda row, w=w: self.calls.append({"what": w, **row}) or {"ok": True})
                for w in routines.WHATS}, clear=True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def add(self, now=None, **row) -> str:
        # Added at 09:00 on the test day, so a row's own minute is ahead.
        base = {"at": "18:00", "days": [0, 1, 2, 3, 4], "room": "bedroom",
                "what": "look", "name_of": "Evening"}
        base.update(row)
        out = routines.change({"action": "add", "row": base},
                              now=now or at(2026, 12, 9, 9, 0))
        return out["rows"][-1]["id"]

    # 2026-12-09 is a Wednesday (2), 2026-12-12 a Saturday (5).

    def test_fires_once_at_its_minute(self):
        self.add()
        self.assertEqual(routines.tick(at(2026, 12, 9, 17, 59, 30)), [])
        self.assertEqual(self.calls, [])
        did = routines.tick(at(2026, 12, 9, 18, 0, 5))
        self.assertEqual([d["fired"] for d in did], [True])
        self.assertEqual([c["name_of"] for c in self.calls], ["Evening"])
        routines.tick(at(2026, 12, 9, 18, 0, 25))
        routines.tick(at(2026, 12, 9, 18, 5))
        self.assertEqual(len(self.calls), 1)
        routines.tick(at(2026, 12, 10, 18, 0, 10))    # the next day, again
        self.assertEqual(len(self.calls), 2)

    def test_skips_its_days_off(self):
        self.add()
        self.assertEqual(routines.tick(at(2026, 12, 12, 18, 0, 5)), [])
        self.assertEqual(self.calls, [])

    def test_restart_never_fires_twice(self):
        self.add()
        routines.tick(at(2026, 12, 9, 18, 0, 5))
        # A restart: nothing in memory, only the file.
        routines.tick(at(2026, 12, 9, 18, 1))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(routines._load()["fired"].popitem()[1], "2026-12-09")

    def test_a_late_row_is_skipped_never_fired_late(self):
        self.add()
        did = routines.tick(at(2026, 12, 9, 18, 11))
        self.assertEqual(did[0]["fired"], False)
        self.assertEqual(self.calls, [])
        routines.tick(at(2026, 12, 9, 18, 12))
        self.assertEqual(self.calls, [])

    def test_nothing_while_the_labs_switch_is_off(self):
        self.add()
        with mock.patch.object(settings, "_stored", lambda: {}):
            self.assertIs(settings.get("timed_lights"), False)
            self.assertEqual(routines.tick(at(2026, 12, 9, 18, 0, 5)), [])
        self.assertEqual(self.calls, [])

    def test_a_row_switched_off_stays_quiet(self):
        rid = self.add()
        routines.change({"action": "set", "id": rid, "on": False})
        routines.tick(at(2026, 12, 9, 18, 0, 5))
        self.assertEqual(self.calls, [])

    def test_sunset_in_west_la(self):
        s = routines.sunset(date(2026, 12, 9))
        minutes = s.hour * 60 + s.minute
        self.assertLessEqual(abs(minutes - (16 * 60 + 45)), 3, s)

    def test_a_sunset_row_fires_at_sunset_with_its_offset(self):
        self.add(at="sunset", offset=-15, days=list(range(7)))
        due = routines.due_at(routines._load()["rows"][0], date(2026, 12, 9))
        before = due.timestamp() - 30
        self.assertEqual(routines.tick(before), [])
        routines.tick(due.timestamp() + 5)
        self.assertEqual(len(self.calls), 1)
        sun = routines.sunset(date(2026, 12, 9)).replace(second=0, microsecond=0)
        self.assertEqual((sun - due).total_seconds(), 15 * 60)

    def test_bad_rows_are_refused_with_a_reason(self):
        for row in ({"at": "25:00"}, {"days": []}, {"room": "kitchen"},
                    {"what": "tv"}, {"name_of": ""},
                    {"what": "lamp_theme", "room": "bedroom"}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.add(**row)
        self.assertEqual(routines._load()["rows"], [])

    def test_a_row_added_after_its_minute_waits_for_tomorrow(self):
        # Chris adds "18:00" at 18:05: the room must not change at once.
        self.add(now=at(2026, 12, 9, 18, 5))
        self.assertEqual(routines.tick(at(2026, 12, 9, 18, 5, 20)), [])
        self.assertEqual(self.calls, [])
        routines.tick(at(2026, 12, 10, 18, 0, 5))
        self.assertEqual(len(self.calls), 1)

    def test_a_row_switched_back_on_after_its_minute_waits_too(self):
        rid = self.add()
        routines.change({"action": "set", "id": rid, "on": False},
                        now=at(2026, 12, 9, 17, 0))
        routines.change({"action": "set", "id": rid, "on": True},
                        now=at(2026, 12, 9, 18, 3))
        self.assertEqual(routines.tick(at(2026, 12, 9, 18, 3, 20)), [])
        self.assertEqual(self.calls, [])

    def test_delete(self):
        rid = self.add()
        routines.change({"action": "delete", "id": rid})
        self.assertEqual(routines.status()["rows"], [])


class TheServerWiring(unittest.TestCase):
    def test_labs_switch_starts_off(self):
        row = settings.BY_NAME["timed_lights"]
        self.assertIs(row["default"], False)
        self.assertEqual(row["group"], "labs")

    def test_each_row_kind_calls_the_phones_own_function(self):
        doers = server._ROUTINE_DOERS
        self.assertEqual(set(doers), set(routines.WHATS))
        with mock.patch.object(server.scenes, "apply_scene", return_value={"ok": True}) as look, \
             mock.patch.object(server.lampthemes, "apply", return_value={"ok": True}) as theme, \
             mock.patch.object(server, "_wallshow", return_value={"ok": True}) as show, \
             mock.patch.object(server, "_room_lights_off", return_value={"ok": True}) as off, \
             mock.patch.object(server, "_room_tv_off") as tv_off, \
             mock.patch.object(server, "_living_tv_action") as tv:
            doers["look"]({"room": "living", "name_of": "Evening"})
            doers["lamp_theme"]({"room": "living", "name_of": "Dusk"})
            doers["show"]({"room": "living", "name_of": "aurora"})
            doers["off"]({"room": "bedroom", "name_of": ""})
        look.assert_called_once_with("Evening", room=server.config.LIVING_ROOM)
        theme.assert_called_once_with("Dusk")
        show.assert_called_once_with({"show": "aurora", "room": "living"})
        off.assert_called_once_with("bedroom")
        tv_off.assert_not_called()
        tv.assert_not_called()

    def test_routes_are_the_owners_only(self):
        self.assertIn("/routines", server.ROUTES["GET"])
        self.assertIn("/routines", server.ROUTES["POST"])
        for role in (None, "guest", server.LIVING_ROOM_AND_TV,
                     server.LIVING_ROOM_REMOTE, server.ISLAND_GUEST):
            with self.subTest(role=role):
                self.assertNotIn("/routines", server.allowed_paths(role))


if __name__ == "__main__":
    unittest.main()
