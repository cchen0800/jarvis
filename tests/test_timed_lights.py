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
from homectl import presence, presets, routines, settings


def at(y, mo, d, h, mi, s=0) -> float:
    return datetime(y, mo, d, h, mi, s).timestamp()


class TimedLights(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.calls: list[dict] = []
        patches = [
            mock.patch.object(routines, "FILE", self.tmp / "routines.json"),
            mock.patch.object(settings, "_stored", lambda: {"timed_lights": True}),
            mock.patch.object(routines, "_was_on", None),
            mock.patch.object(presence, "status", lambda: {"anyone_home": None}),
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

    def test_a_row_that_fired_yesterday_switched_back_on_waits_too(self):
        # The audit of 2026-12-09: setdefault kept yesterday's stamp, so a
        # row that had ever fired fired at once when switched back on.
        rid = self.add()
        routines.tick(at(2026, 12, 8, 18, 0, 5))          # Tuesday: it fires
        self.assertEqual(len(self.calls), 1)
        routines.change({"action": "set", "id": rid, "on": False},
                        now=at(2026, 12, 9, 17, 0))
        routines.change({"action": "set", "id": rid, "on": True},
                        now=at(2026, 12, 9, 18, 3))
        self.assertEqual(routines.tick(at(2026, 12, 9, 18, 3, 20)), [])
        self.assertEqual(len(self.calls), 1)
        routines.tick(at(2026, 12, 10, 18, 0, 5))
        self.assertEqual(len(self.calls), 2)

    def test_the_labs_switch_turned_on_after_a_minute_waits_too(self):
        self.add()
        with mock.patch.object(settings, "_stored", lambda: {"timed_lights": False}):
            routines.tick(at(2026, 12, 9, 17, 0))
        self.assertEqual(routines.tick(at(2026, 12, 9, 18, 5)), [])
        self.assertEqual(self.calls, [])
        routines.tick(at(2026, 12, 10, 18, 0, 5))
        self.assertEqual(len(self.calls), 1)

    def test_a_restart_still_runs_a_row_just_due(self):
        # A restart is not the switch going on: a row due a minute ago runs.
        self.add()
        did = routines.tick(at(2026, 12, 9, 18, 1))
        self.assertEqual([d["fired"] for d in did], [True])

    def test_a_bedroom_row_waits_while_nobody_is_home(self):
        self.add()
        self.add(what="off", at="18:00")
        self.add(room="living", at="18:00")
        with mock.patch.object(presence, "status", lambda: {"anyone_home": False}):
            did = routines.tick(at(2026, 12, 9, 18, 0, 5))
        self.assertEqual(sorted((c["what"], c["room"]) for c in self.calls),
                         [("look", "living"), ("off", "bedroom")])
        self.assertIn("nobody home", [d.get("why") for d in did])

    def test_delete(self):
        rid = self.add()
        routines.change({"action": "delete", "id": rid})
        self.assertEqual(routines.status()["rows"], [])


class AShowOnATimer(unittest.TestCase):
    """FT-04: a timed show can carry an end time. It starts at its minute
    and stops at the end. A show moves lights only, never the TV, and the
    stop never ends a show Chris picked himself."""
    setUp = TimedLights.setUp      # the same fake clock and presses, not the same tests
    add = TimedLights.add

    def show(self, **row):
        return self.add(what="show", name_of="aurora", room="living", **row)

    def kinds(self):
        return [("stop" if c.get("stop") else "start") for c in self.calls]

    def test_starts_at_its_minute_and_stops_at_its_end(self):
        self.show(at="20:00", until="21:30")
        routines.tick(at(2026, 12, 9, 20, 0, 5))
        self.assertEqual(self.kinds(), ["start"])
        routines.tick(at(2026, 12, 9, 21, 29, 40))
        self.assertEqual(self.kinds(), ["start"], "not a minute before its end")
        routines.tick(at(2026, 12, 9, 21, 30, 5))
        routines.tick(at(2026, 12, 9, 21, 31))          # a restart: no second stop
        self.assertEqual(self.kinds(), ["start", "stop"])
        self.assertEqual(self.calls[1]["name_of"], "aurora")

    def test_an_end_after_midnight_stops_the_next_morning(self):
        self.show(at="23:00", until="01:00")
        routines.tick(at(2026, 12, 9, 23, 0, 5))
        routines.tick(at(2026, 12, 10, 0, 59))
        self.assertEqual(self.kinds(), ["start"])
        routines.tick(at(2026, 12, 10, 1, 0, 5))
        self.assertEqual(self.kinds(), ["start", "stop"])

    def test_no_stop_when_the_start_never_ran(self):
        # Added after its minute: today's start is skipped, so is its stop,
        # and a show he put on himself plays on.
        self.show(at="08:00", until="10:00")
        routines.tick(at(2026, 12, 9, 10, 0, 5))
        self.assertEqual(self.calls, [])

    def test_a_show_with_no_end_plays_on(self):
        self.show(at="20:00")
        routines.tick(at(2026, 12, 9, 20, 0, 5))
        routines.tick(at(2026, 12, 9, 23, 59))
        self.assertEqual(self.kinds(), ["start"])

    def test_only_a_show_has_an_end(self):
        rid = self.add(until="21:00")             # a look
        row = next(r for r in routines.status()["rows"] if r["id"] == rid)
        self.assertEqual(row["until"], "")
        with self.assertRaises(ValueError):
            self.show(at="20:00", until="25:00")
        with self.assertRaises(ValueError):
            self.show(at="20:00", until="20:00")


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
        look.assert_called_once_with("Evening", room=server.config.LIVING_ROOM, tv=False)
        theme.assert_called_once_with("Dusk")
        show.assert_called_once_with({"show": "aurora", "room": "living"})
        off.assert_called_once_with("bedroom")
        tv_off.assert_not_called()
        tv.assert_not_called()

    def test_a_timed_look_never_reaches_the_tv(self):
        # The audit of 2026-12-09: a bedroom Night at 23:00 went through the
        # TV half of the look (brightness, a black stage, the input).
        with mock.patch.object(presets, "_set", return_value=([], False)), \
             mock.patch.object(presets, "_tv_part") as tv_part, \
             mock.patch.object(presets.config, "update_state"):
            server._ROUTINE_DOERS["look"]({"room": "bedroom", "name_of": "night"})
        tv_part.assert_not_called()

    def test_a_timed_show_plays_to_its_end_not_two_hours(self):
        row = {"room": "living", "name_of": "aurora", "at": "19:00", "until": "23:00",
               "days": [0, 1, 2, 3, 4, 5, 6], "what": "show"}
        now = datetime(2026, 12, 9, 19, 0, 10)
        with mock.patch.object(server, "_wallshow", return_value={"ok": True}) as show, \
             mock.patch.object(server.time, "time", return_value=now.timestamp()), \
             mock.patch.object(server, "datetime") as dt:
            dt.now.return_value = now
            server._ROUTINE_DOERS["show"](row)
        minutes = show.call_args[0][0]["minutes"]
        self.assertGreater(minutes, 239)
        self.assertLessEqual(minutes, 241)

    def test_a_timed_stop_ends_only_its_own_show(self):
        # FT-04: the stop reads which show plays first. A show Chris picked
        # after the timed one started is his, and plays on.
        stop = {"room": "living", "name_of": "aurora", "stop": True}
        for playing, stops in (("aurora", True), ("lava", False), (None, False)):
            with self.subTest(playing=playing), \
                 mock.patch.object(server, "_wallshow_status",
                                   return_value={"running": playing is not None, "show": playing}), \
                 mock.patch.object(server, "_wallshow", return_value={"ok": True}) as show, \
                 mock.patch.object(server, "_living_tv_action") as tv:
                server._ROUTINE_DOERS["show"](stop)
                if stops:
                    show.assert_called_once_with({"action": "stop", "room": "living"})
                else:
                    show.assert_not_called()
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
