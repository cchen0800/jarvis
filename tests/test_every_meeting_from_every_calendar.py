"""Every meeting Chris has today and tomorrow, from every calendar he keeps.

He asked for his meetings on the bedroom TV when he wakes up, from "both
Sherwood calendars, actually all calendars" (2026-10-28). homectl/agenda.py
reads each calendar's secret ICS link and merges them. These tests hold what
an ICS file can do to a morning:

- a weekly meeting, and one week of it moved or cancelled;
- a meeting called off, and one Chris declined;
- an all-day event, a meeting in another zone, and Outlook's Windows zone
  names ("Pacific Standard Time");
- the same meeting on two calendars, which must be one row;
- a dead link, which must never blank the other calendars.

Every fixture is made up. No real meeting goes in this repo.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import agenda

LA = ZoneInfo("America/Los_Angeles")
HERE = Path(__file__).resolve().parent / "fixtures" / "agenda"
WORK = (HERE / "outlook_work.ics").read_text()
SECOND = (HERE / "outlook_second.ics").read_text()
PERSONAL = (HERE / "personal.ics").read_text()
BUSY_ONLY = (HERE / "busy_only.ics").read_text()
ME = frozenset({"chris@example.com"})
# A Wednesday morning, four days before the clock goes back.
WEDNESDAY = datetime(2026, 10, 28, 8, 0, tzinfo=LA)


def day(answer: dict, which: str) -> list[dict]:
    return answer[which]["meetings"]


def titled(answer: dict, which: str, title: str) -> list[dict]:
    return [m for m in day(answer, which) if m["title"] == title]


def hm(iso: str) -> str:
    return iso[11:16]


def everything(now=WEDNESDAY) -> dict:
    return agenda.from_text([("Sherwood", WORK), ("EisnerAmper", SECOND),
                             ("Home", PERSONAL), ("Busy", BUSY_ONLY)], now, ME)


class AWeekOfMeetings(unittest.TestCase):
    def test_a_weekly_meeting_shows_on_its_day(self) -> None:
        """A series that began in 2019 still lands on this Wednesday, and
        only on Wednesdays."""
        out = everything()
        [one] = titled(out, "today", "Weekly 1:1")
        self.assertEqual((hm(one["start"]), hm(one["end"])), ("10:00", "10:30"))
        self.assertEqual(titled(out, "tomorrow", "Weekly 1:1"), [])

    def test_a_weekly_meeting_keeps_its_hour_when_the_clock_goes_back(self) -> None:
        """9:00 stays 9:00 after 2026-11-01: the hour is the meeting's own
        wall clock, not a fixed number of seconds from the first one."""
        out = everything(datetime(2026, 11, 4, 8, 0, tzinfo=LA))
        [one] = titled(out, "today", "Pipeline review")
        self.assertEqual(one["start"], "2026-11-04T09:00:00-08:00")

    def test_a_moved_week_shows_at_its_new_time_only(self) -> None:
        out = everything()
        moved = titled(out, "tomorrow", "Pipeline review")
        self.assertEqual([hm(m["start"]) for m in moved], ["11:00"])
        self.assertEqual(moved[0]["location"], "Room 4B")

    def test_a_cancelled_week_is_gone(self) -> None:
        """Outlook cancels one week two ways: an EXDATE on the series, or the
        week written out again as CANCELLED, here with its date in UTC."""
        out = everything()
        self.assertEqual(titled(out, "today", "Pipeline review"), [])
        self.assertEqual([hm(m["start"]) for m in titled(out, "today", "Ops sync")], ["16:00"])
        self.assertEqual(titled(out, "tomorrow", "Ops sync"), [])

    def test_a_series_that_ended_stays_ended(self) -> None:
        self.assertEqual(titled(everything(), "today", "Old series"), [])

    def test_the_last_thursday_of_the_month(self) -> None:
        [one] = titled(everything(), "tomorrow", "Month end close")
        self.assertEqual(hm(one["start"]), "07:00")


class WhatIsNotOnHisDay(unittest.TestCase):
    def test_a_meeting_called_off_is_gone(self) -> None:
        """Outlook keeps a meeting its organiser cancelled, renamed."""
        titles = [m["title"] for m in day(everything(), "today")]
        self.assertFalse(any("Lunch and learn" in t for t in titles), titles)

    def test_a_meeting_he_declined_is_gone(self) -> None:
        out = everything()
        self.assertEqual(titled(out, "tomorrow", "Optional all hands"), [])

    def test_without_his_address_the_decline_cannot_be_seen(self) -> None:
        """The decline is only known by his own address (AGENDA_ME)."""
        out = agenda.from_text([("Sherwood", WORK)], WEDNESDAY)
        self.assertEqual(len(titled(out, "tomorrow", "Optional all hands")), 1)

    def test_google_names_its_own_calendar_by_his_address(self) -> None:
        """No AGENDA_ME needed for Google: the calendar's name is the address."""
        out = agenda.from_text([("Home", PERSONAL)], WEDNESDAY)
        self.assertEqual(titled(out, "today", "Party I said no to"), [])


class DaysAndZones(unittest.TestCase):
    def test_an_all_day_event(self) -> None:
        out = everything()
        [rehab] = titled(out, "today", "Rehab day")
        self.assertTrue(rehab["all_day"])
        self.assertEqual((rehab["start"], rehab["end"]), ("2026-10-28", "2026-10-29"))
        self.assertEqual(titled(out, "tomorrow", "Rehab day"), [])
        self.assertTrue(rehab["free"], "Google marks an all-day event as free")
        [trip] = titled(out, "tomorrow", "Trip")
        self.assertEqual(day(out, "today")[0]["title"], "Rehab day", "all day comes first")
        self.assertEqual(trip["end"], "2026-11-01")

    def test_a_meeting_in_another_zone(self) -> None:
        """15:00 in New York is noon in LA. A time in UTC lands on the LA day
        it falls in: 02:00 UTC on the 29th is 19:00 on the 28th."""
        out = everything()
        [board] = titled(out, "today", "Board prep")
        self.assertEqual(board["start"], "2026-10-28T12:00:00-07:00")
        [mom] = titled(out, "today", "Call with mom")
        self.assertEqual(hm(mom["start"]), "19:00")

    def test_a_windows_zone_name_is_read(self) -> None:
        for name, iana in (("Pacific Standard Time", "America/Los_Angeles"),
                           ("Eastern Standard Time", "America/New_York"),
                           ("(UTC-08:00) Pacific Time (US & Canada)", "America/Los_Angeles"),
                           ("America/Chicago", "America/Chicago")):
            self.assertEqual(str(agenda._named_zone(name)), iana, name)
        self.assertIsNone(agenda._named_zone("Customized Time Zone"))

    def test_a_zone_only_the_file_knows(self) -> None:
        """Outlook writes "Customized Time Zone" for some meetings. The file's
        own VTIMEZONE block says what it is, summer and winter."""
        out = everything()
        [design] = titled(out, "tomorrow", "Design review")
        self.assertEqual(design["start"], "2026-10-29T14:00:00-07:00")
        root = agenda._tree(WORK)
        block = next(p for p in root.subs[0].subs
                     if p.kind == "VTIMEZONE" and p.text("TZID") == "Customized Time Zone")
        zone = agenda._observed("Customized Time Zone", block)
        self.assertEqual(zone.utcoffset(datetime(2026, 7, 1, 12)), timedelta(hours=-7))
        self.assertEqual(zone.utcoffset(datetime(2026, 12, 1, 12)), timedelta(hours=-8))

    def test_a_time_with_no_zone_is_la_time(self) -> None:
        [stretch] = titled(everything(), "today", "Stretch")
        self.assertEqual(stretch["start"], "2026-10-28T07:30:00-07:00")

    def test_a_meeting_over_midnight_shows_on_both_days(self) -> None:
        out = everything()
        self.assertEqual(len(titled(out, "today", "Late show")), 1)
        self.assertEqual(len(titled(out, "tomorrow", "Late show")), 1)

    def test_the_call_is_named_and_the_room_is_kept(self) -> None:
        out = everything()
        self.assertEqual(titled(out, "today", "Vendor call")[0]["video"], "teams")
        self.assertEqual(titled(out, "today", "Vendor call")[0]["location"], "")
        board = titled(out, "today", "Board prep")[0]
        self.assertEqual((board["video"], board["location"]), ("teams", "Conference Room A"))
        self.assertEqual(titled(out, "tomorrow", "Client call")[0]["video"], "zoom")
        self.assertEqual(titled(out, "tomorrow", "Client call")[0]["location"], "")
        self.assertEqual(titled(out, "tomorrow", "Coffee chat")[0]["video"], "meet")
        self.assertIsNone(titled(out, "today", "Weekly 1:1")[0]["video"])

    def test_the_day_is_in_order(self) -> None:
        starts = [m["start"] for m in day(everything(), "today") if not m["all_day"]]
        self.assertEqual(starts, sorted(starts))


class OneMeetingOnTwoCalendars(unittest.TestCase):
    def test_the_same_invite_is_one_row(self) -> None:
        [one] = titled(everything(), "tomorrow", "Interview prep")
        self.assertEqual(one["calendars"], ["Sherwood", "EisnerAmper"])
        self.assertEqual(one["calendar"], "Sherwood", "the first calendar's copy is kept")
        self.assertEqual(one["video"], "teams")

    def test_the_same_title_and_time_from_another_invite_is_one_row(self) -> None:
        """Forwarded to the other address: a new invite, "FW:" and another
        capital letter, the time written in UTC. Still one meeting."""
        [one] = titled(everything(), "tomorrow", "Offsite planning")
        self.assertEqual(one["calendars"], ["Sherwood", "EisnerAmper"])
        self.assertEqual(one["location"], "Lobby", "the room comes from whichever copy has it")

    def test_a_busy_block_folds_into_the_meeting_it_hides(self) -> None:
        """A calendar published as "busy only" has no title to match on."""
        out = everything()
        [vendor] = titled(out, "today", "Vendor call")
        self.assertEqual(vendor["calendars"], ["Sherwood", "Busy"])
        self.assertEqual(len([m for m in day(out, "today") if m["start"].endswith("13:00:00-07:00")]), 1)
        [alone] = titled(out, "today", "Busy")
        self.assertEqual(hm(alone["start"]), "17:00", "a busy block with no twin stays")

    def test_two_meetings_at_one_time_stay_two(self) -> None:
        def one(uid: str, title: str) -> str:
            return ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:" + uid + "\nSUMMARY:" + title
                    + "\nDTSTART;TZID=Pacific Standard Time:20261028T090000"
                    + "\nDTEND;TZID=Pacific Standard Time:20261028T093000\nEND:VEVENT\nEND:VCALENDAR\n")
        out = agenda.from_text([("A", one("a-1", "Standup")), ("B", one("b-1", "Dentist"))], WEDNESDAY)
        self.assertEqual(sorted(m["title"] for m in day(out, "today")), ["Dentist", "Standup"])


class TitlesCanStayOff(unittest.TestCase):
    def test_times_only_takes_the_words_out(self) -> None:
        """A title can name a client in a restructuring, and a guest can see a
        TV. The times and the kind of call stay; the words and rooms go."""
        out = agenda.times_only(everything())
        self.assertFalse(out["titles"])
        for which in ("today", "tomorrow"):
            for m in day(out, which):
                self.assertEqual(m["title"], agenda.BUSY)
                self.assertEqual(m["location"], "")
        self.assertIn("teams", [m["video"] for m in day(out, "today")])
        blob = json.dumps(out)
        for word in ("Vendor call", "Room 4B", "Board prep", "Conference Room A"):
            self.assertNotIn(word, blob)


class KeepingTheCopies(unittest.TestCase):
    """The fetching and the copies, with no network and no real var/."""

    LINKS = {"AGENDA_ICS_SHERWOOD": "https://outlook.example/secret-one/calendar.ics",
             "AGENDA_ICS_HOME": "webcal://p01.example/secret-two"}

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        listed = agenda.sources(self.LINKS)
        for p in (patch.object(agenda, "CACHE_DIR", Path(self.dir.name) / "agenda"),
                  patch.object(agenda, "sources", lambda env=None: listed),
                  patch.object(agenda, "me", lambda env=None: ME)):
            p.start()
            self.addCleanup(p.stop)
        self._forget()
        self.addCleanup(self._forget)
        self.calls: list[str] = []
        self.down: set[str] = set()

    def _forget(self) -> None:
        """What a restart forgets: everything held in memory."""
        with agenda._LOCK:
            agenda._SLOTS.clear()
            agenda._BOOTED.update(done=False)

    def fetch(self, url: str) -> str:
        self.calls.append(url)
        if url in self.down:
            raise urllib.error.URLError(f"no answer from {url}")
        return WORK if "outlook" in url else PERSONAL

    def test_a_dead_link_never_blanks_the_others(self) -> None:
        self.down.add(self.LINKS["AGENDA_ICS_HOME"])
        agenda.refresh(fetch=self.fetch, now=WEDNESDAY.timestamp())
        out = agenda.agenda(now=WEDNESDAY.timestamp(), kick=False)
        self.assertTrue(titled(out, "today", "Vendor call"))
        state = {c["name"]: c for c in out["calendars"]}
        self.assertTrue(state["sherwood"]["ok"])
        self.assertFalse(state["sherwood"]["stale"])
        self.assertFalse(state["home"]["ok"])
        self.assertTrue(state["home"]["stale"])
        self.assertTrue(out["stale"])

    def test_a_link_that_dies_keeps_its_last_copy(self) -> None:
        t = WEDNESDAY.timestamp()
        agenda.refresh(fetch=self.fetch, now=t)
        self.down.add(self.LINKS["AGENDA_ICS_HOME"])
        agenda.refresh(fetch=self.fetch, now=t + agenda.FRESH_S + 1)
        out = agenda.agenda(now=t + agenda.FRESH_S + 2, kick=False)
        self.assertTrue(titled(out, "today", "Rehab day"), "the last good copy still answers")
        home = next(c for c in out["calendars"] if c["name"] == "home")
        self.assertTrue(home["ok"])
        self.assertTrue(home["stale"])
        self.assertIn("URLError", home["error"])

    def test_the_error_never_carries_the_link(self) -> None:
        self.down.update(self.LINKS.values())
        with patch("sys.stderr") as err:
            agenda.refresh(fetch=self.fetch, now=WEDNESDAY.timestamp())
        logged = "".join(str(c.args[0]) for c in err.write.call_args_list if c.args)
        for c in agenda.status(WEDNESDAY.timestamp()):
            self.assertNotIn("secret", c["error"])
            self.assertIn("<link>", c["error"])
        self.assertNotIn("secret", logged)

    def test_a_link_turned_off_sends_a_web_page(self) -> None:
        """A link Chris stops publishing answers with a page, not an error."""
        t = WEDNESDAY.timestamp()
        agenda.refresh(fetch=self.fetch, now=t)
        agenda.refresh(fetch=lambda url: "<html><body>Not found</body></html>",
                       now=t + agenda.FRESH_S + 1)
        out = agenda.agenda(now=t + agenda.FRESH_S + 2, kick=False)
        self.assertTrue(titled(out, "today", "Vendor call"))
        self.assertTrue(all(c["stale"] for c in out["calendars"]))

    def test_a_restart_reads_the_copy_on_disk(self) -> None:
        agenda.refresh(fetch=self.fetch, now=WEDNESDAY.timestamp())
        files = sorted(p.name for p in agenda.CACHE_DIR.iterdir())
        self.assertEqual(files, ["home.ics", "sherwood.ics"])
        for p in agenda.CACHE_DIR.iterdir():
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600, "the copy is his alone")
        self._forget()
        self.calls.clear()
        out = agenda.agenda(now=WEDNESDAY.timestamp(), kick=False)
        self.assertEqual(self.calls, [])
        self.assertTrue(titled(out, "today", "Vendor call"))
        self.assertTrue(titled(out, "today", "Rehab day"))

    def test_a_link_is_not_asked_again_too_soon(self) -> None:
        t = WEDNESDAY.timestamp()
        agenda.refresh(fetch=self.fetch, now=t)
        agenda.refresh(fetch=self.fetch, now=t + 60)
        self.assertEqual(len(self.calls), 2, "one fetch for each link, then none for ten minutes")
        self.down.add(self.LINKS["AGENDA_ICS_HOME"])
        agenda.refresh(fetch=self.fetch, now=t + agenda.FRESH_S + 1)
        agenda.refresh(fetch=self.fetch, now=t + agenda.FRESH_S + 1 + agenda.RETRY_S + 1)
        self.assertEqual(self.calls.count(self.LINKS["AGENDA_ICS_HOME"]), 3,
                         "a link that failed is tried again after two minutes")
        self.assertEqual(self.calls.count(self.LINKS["AGENDA_ICS_SHERWOOD"]), 2)

    def test_a_screen_never_waits_on_the_network(self) -> None:
        """The TV asks; the answer comes from the copies at once, and the
        fetch runs behind it."""
        gate, entered = threading.Event(), threading.Event()

        def slow(url: str) -> str:
            entered.set()
            gate.wait(5)
            return self.fetch(url)

        with patch.object(agenda, "_fetch", slow):
            began = time.monotonic()
            out = agenda.agenda(now=WEDNESDAY.timestamp())
            took = time.monotonic() - began
            # Wait until the fetch is inside the stand-in, so it can never
            # reach the real _fetch after this patch ends.
            self.assertTrue(entered.wait(5))
            gate.set()
            with agenda._FETCHING:
                pass  # the background fetch has finished
        self.assertLess(took, 1.0)
        self.assertEqual(day(out, "today"), [], "nothing held yet, and nothing waited for")
        later = agenda.agenda(now=WEDNESDAY.timestamp(), kick=False)
        self.assertTrue(titled(later, "today", "Vendor call"))


class TheLinksInEnv(unittest.TestCase):
    def test_each_link_is_one_line_named_for_its_calendar(self) -> None:
        got = agenda.sources({"AGENDA_ICS_SHERWOOD": "https://a.example/x.ics",
                              "AGENDA_ICS_EA": "webcal://b.example/y",
                              "AGENDA_LABEL_EA": "EA",
                              "AGENDA_ICS_EMPTY": "",
                              "AGENDA_ICS_PERSONAL_GOOGLE": "https://c.example/z.ics",
                              "SOMETHING_ELSE": "https://d.example"})
        self.assertEqual([(s["name"], s["label"]) for s in got],
                         [("ea", "EA"), ("personal_google", "Personal Google"),
                          ("sherwood", "Sherwood")])

    def test_his_addresses(self) -> None:
        self.assertEqual(agenda.me({"AGENDA_ME": "A@x.com, b@y.com,"}),
                         frozenset({"a@x.com", "b@y.com"}))

    def test_no_links_says_so(self) -> None:
        with patch.object(agenda, "sources", lambda env=None: []):
            out = agenda.agenda(now=WEDNESDAY.timestamp())
        self.assertFalse(out["ok"])
        self.assertIn("AGENDA_ICS_", out["why"])
        self.assertEqual(day(out, "today"), [])

    def test_no_links_starts_no_thread(self) -> None:
        with patch.object(agenda, "sources", lambda env=None: []):
            self.assertFalse(agenda.start())


class TheRoute(unittest.TestCase):
    """GET /agenda is the owner's, like /body. No guest list has it."""

    def setUp(self) -> None:
        import server
        from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
        self.server, self.ask, self.chris, self.aaron = server, ask, CHRIS, AARON
        self.friend = "avivbrook@gmail.com"
        self.tv_guest = "tvguest@example.com"
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        listed = agenda.sources({"AGENDA_ICS_SHERWOOD": "https://outlook.example/secret"})
        for p in (patch.object(server, "sso_emails",
                               return_value=frozenset({CHRIS, AARON, self.friend, self.tv_guest})),
                  patch.object(server, "TV_GUEST_EMAILS", frozenset({self.tv_guest})),
                  patch.object(agenda, "CACHE_DIR", Path(self.dir.name) / "agenda"),
                  patch.object(agenda, "sources", lambda env=None: listed)):
            p.start()
            self.addCleanup(p.stop)
        with agenda._LOCK:
            agenda._SLOTS.clear()
            agenda._BOOTED.update(done=False)
        now = time.time()
        agenda.refresh(fetch=lambda url: WORK, now=now)

    def test_it_is_a_route(self) -> None:
        self.assertIn("/agenda", self.server.ROUTES["GET"])

    def test_no_guest_reaches_it(self) -> None:
        for who in (self.aaron, self.friend, self.tv_guest, "stranger@example.com"):
            self.assertFalse(self.server.api_allowed("/agenda", "127.0.0.1", "",
                                                     proxied=True, sso=who), who)
            status, _, body = self.ask("/agenda", who)
            self.assertNotEqual(status, 200, who)
            self.assertNotIn(b"Room 4B", body, who)
        with patch.object(self.server, "REMOTE_GUEST_EMAILS", frozenset()):
            self.assertFalse(self.server.api_allowed("/agenda", "127.0.0.1", "",
                                                     proxied=True, sso=self.aaron))

    def test_the_owner_reads_it_and_can_take_the_words_out(self) -> None:
        status, _, body = self.ask("/agenda", self.chris)
        self.assertEqual(status, 200)
        out = json.loads(body)
        self.assertTrue(out["ok"])
        self.assertTrue(out["titles"])
        self.assertIn("today", out)
        self.assertIn("tomorrow", out)
        status, _, body = self.ask("/agenda?titles=0", self.chris)
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["titles"])
        self.assertNotIn(b"Room 4B", body)


if __name__ == "__main__":
    unittest.main()
