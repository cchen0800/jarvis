"""The bedroom's Night and Morning on the phone, and its Alarms.

Chris, 2026-10-28: "make it so that it is very obvious and stands out,
maybe its fully shaded blue with stars and a moon". The build contract is
in design/WAKE_AND_SLEEP.md, "How the pieces talk":

- The bedroom's first chip in Home's Lights row is Night, deep blue with a
  moon and stars, and the alarm's time ("8:35") when GET /wake has a `next`
  within a day. A tap sends POST /night.
- While the bedroom sleeps, or a sunrise runs, the same chip is Morning,
  warm amber with a sun. A tap sends POST /wake/start.
- Holding the room key in the bedroom sends POST /night too. The living
  room's hold is as before.
- Alarms (2026-12-25) is a card on Lights and a row in Settings. Both open
  one screen: every alarm with its days and a switch, through POST /wake.
  Not on a guest's page.

The phone reads /wake when Home, Lights, Settings or Alarms opens and after
each press, never on a clock of its own. tools/remote_rpa.mjs --only wake
taps all of it against a pretend room.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "remote.js").read_text()
HTML = (ROOT / "web" / "remote.html").read_text()
CSS = (ROOT / "web" / "remote.css").read_text()


def cut(start: str) -> str:
    """One function out of remote.js, from its first line to its last."""
    at = JS.index(start)
    return JS[at:JS.index("\n  }\n", at) + 4]


class ThePage(unittest.TestCase):
    def test_night_is_first_and_the_plain_night_look_steps_out(self) -> None:
        body = cut("  function paintHomeLooks() {")
        self.assertIn("const n = nightChip(), looks = n ? s.looks.filter(p => p.name !== 'night') : s.looks;", body)
        self.assertIn("refill($('#home-looks'), [first, ...looks.map(", body)
        self.assertIn("onclick: () => n.kind === 'night' ? night() : morning()", body)

    def test_night_is_the_bedrooms_alone_and_never_a_guests(self) -> None:
        body = cut("  function nightChip() {")
        self.assertIn("if (LOCK || room.key !== 'bedroom') return null;", body)

    def test_the_chips_are_drawn_to_stand_out(self) -> None:
        self.assertIn('<symbol id="i-night"', HTML)
        self.assertIn('<symbol id="i-sun"', HTML)
        night = CSS[CSS.index(".chips button.night {"):]
        night = night[:night.index("\n")]
        self.assertIn("linear-gradient(", night)
        self.assertIn("border: 1px solid #8ea6ff", night)
        self.assertIn(".chips button.morning {", CSS)

    def test_each_tap_sends_its_route(self) -> None:
        self.assertIn("call('/night', {}, {timeout: 30000})", cut("  async function night() {"))
        self.assertIn("call('/wake/start', {}, {timeout: 30000})", cut("  async function morning() {"))

    def test_the_bedrooms_hold_is_night_and_the_living_rooms_is_not(self) -> None:
        good = cut("  async function goodNight(r) {")
        self.assertIn("if (r.key === 'bedroom') return night();", good)
        self.assertIn("call('/presets/apply', {name: NIGHT_LOOK[r.key], room: r.lights}", good)

    def test_a_press_on_the_tv_ends_the_phones_word(self) -> None:
        # tvos.py run_all lifts the black for any press but the volume.
        self.assertIn("if (path === ROOMS.bedroom.api + '/actions' && payload?.actions?.some(a => a.type !== 'volume')) "
                      "st.bedroom.nightSaid = null;", cut("  async function call("))

    def test_alarms_are_the_owners_alone(self) -> None:
        # server.py cuts everything between these marks from a guest's page.
        guest = re.sub(r"<!--owner-->.*?<!--/owner-->", "", HTML, flags=re.S)
        for name in ("open-alarms", "wake-row", "alarms", "alarm-sheet"):
            with self.subTest(id=name):
                self.assertIn(f'id="{name}"', HTML)
                self.assertNotIn(f'id="{name}"', guest)
        self.assertIn("if (!alarmsBox) return;", cut("  function paintAlarms() {"))

    def test_the_card_stands_above_the_shows_on_lights(self) -> None:
        lights = HTML[HTML.index('data-panel="lights"'):]
        self.assertLess(lights.index('id="open-alarms"'), lights.index('id="shows-block"'))

    def test_every_change_goes_through_one_door_in_order(self) -> None:
        self.assertIn("alarmTurn = alarmTurn.then(", cut("  function alarmDo("))

    def test_wake_is_read_on_no_clock_of_its_own(self) -> None:
        read = cut("  async function readWake() {")
        self.assertIn("if (LOCK) return;", read)
        home = cut("  function paintHome() {")
        self.assertIn("if (room.key === 'bedroom' && (faceWant !== 'home' || !wakeAsked || (wakeDue && Date.now() >= wakeDue))) "
                      "readWake();", home)
        for body in (read, cut("  function takeWake("), cut("  function paintWake(")):
            self.assertNotIn("setInterval", body)
            self.assertNotIn("setTimeout", body)
        clocks = [line for line in JS.splitlines() if "setInterval" in line]
        self.assertTrue(clocks)
        self.assertFalse([line for line in clocks if "Wake" in line], "no clock reads /wake")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TheRules(unittest.TestCase):
    """alarmSoon, takeWake and nightOn, run in node with a pretend clock."""

    def run_js(self, setup: str, expr: str):
        script = ("const failed = (o, d) => o.error || d;\n"
                  "let wake = null, wakeDue = 0;\n"
                  "const st = {bedroom: {}};\n"
                  + cut("  function alarmSoon(") + cut("  function takeWake(") + cut("  function nightOn(")
                  + setup
                  + f"\nconsole.log(JSON.stringify({expr}));\n")
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        return json.loads(done.stdout)

    @staticmethod
    def at(hours: float, wall: str = "08:35") -> str:
        """An ISO time `hours` from now whose wall clock reads `wall`, with
        whatever offset makes both true. The phone takes the moment from the
        whole string and the time it shows from the wall clock alone."""
        moment = (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(second=0, microsecond=0)
        hour, minute = map(int, wall.split(":"))
        off = ((hour * 60 + minute) - (moment.hour * 60 + moment.minute)) % 1440
        off = off - 1440 if off > 720 else off
        return moment.astimezone(timezone(timedelta(minutes=off))).isoformat()

    def soon(self, nxt: str | None, on: bool = True) -> str:
        return self.run_js(f"const w = {json.dumps({'on': on, 'next': nxt})};", "alarmSoon(w)")

    def test_the_time_shows_within_a_day(self) -> None:
        self.assertEqual(self.soon(self.at(10)), "8:35")

    def test_no_time_past_a_day_or_in_the_past_or_with_none(self) -> None:
        self.assertEqual(self.soon(self.at(25)), "")
        self.assertEqual(self.soon(self.at(-1)), "")
        self.assertEqual(self.soon(None), "")

    def test_no_time_with_the_alarm_off(self) -> None:
        self.assertEqual(self.soon(self.at(10), on=False), "")

    def test_an_afternoon_alarm_is_twelve_hour_with_no_am_or_pm(self) -> None:
        self.assertEqual(self.soon(self.at(3, "13:05")), "1:05")

    def test_a_broken_answer_is_refused(self) -> None:
        got = self.run_js("let why = ''; try { takeWake({ok: true}); } catch (e) { why = e.message; }", "[why, wake]")
        self.assertEqual(got, ["The wake up did not answer.", None])

    def test_the_answer_goes_stale_when_the_sunrise_starts(self) -> None:
        got = self.run_js("const next = Date.now() + 3600e3;"
                          "takeWake({ok: true, on: true, next: new Date(next).toISOString(), sunrise: 20, state: 'idle'});",
                          "Math.round((wakeDue - Date.now()) / 60000)")
        self.assertEqual(got, 40)

    def test_a_morning_press_goes_stale_after_its_minute(self) -> None:
        got = self.run_js("takeWake({ok: true, on: true, next: null, state: 'sunrise'});",
                          "Math.round((wakeDue - Date.now()) / 1000)")
        self.assertEqual(got, 65)

    def test_the_phones_word_holds_six_seconds_then_the_status_counts(self) -> None:
        got = self.run_js(
            "const out = [];"
            "st.bedroom = {nightSaid: {on: true, until: Date.now() + 6000}, status: {night: false}}; out.push(nightOn());"
            "st.bedroom.nightSaid.until = Date.now() - 1; out.push(nightOn());"
            "st.bedroom.status = {}; out.push(nightOn());"
            "st.bedroom.nightSaid = null; st.bedroom.status = {night: true}; out.push(nightOn());",
            "out")
        self.assertEqual(got, [True, False, True, True])


if __name__ == "__main__":
    unittest.main()
