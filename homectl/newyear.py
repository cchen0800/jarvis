"""The New Year countdown: what every light does, worked out from the clock.

Chris, 2026-12-31: "build a very special NYE countdown for jarvis at home,
make sure its synced perfectly".

The countdown is a screensaver theme (design/screensavers/99-new-year.html,
made by tools/new_year.py). Nothing sends "now" to anything. The page, the
strips, the bulbs and the lamps each work out the same picture from the time
of day, so a slow message or a lost network cannot make one of them late.

- The page draws from its own machine's clock.
- A strip wears colour(), which the page works out too (tools/new_year.html,
  `glow`). Change a number here and change it there: a test compares them.
- A bulb on the local network takes colour() on the whole and half seconds.
- A lamp bulb gets a Script: every program of the night with the moment each
  one starts, queued on the living room PC ahead of time. The PC starts each
  one on its own clock, the clock the page beside it reads.

The practice theme (99-new-year-practice) is the same page and the same
lights with a midnight at every whole minute: 20 seconds of count, 40 of
party, and again. So the night can be watched before it happens, with no wait
(Chris, 2026-12-31: "make it just count down from like 20 for the test").

This is the one theme that flashes a whole room, and only for its last ten
seconds and at midnight. Chris asked for it. Do not copy it to another theme.
"""
from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from . import config, devmode, lampprog

ID, PRACTICE = "99-new-year", "99-new-year-practice"
EVERY_S = 60                # practice: a midnight this often
PRACTICE_S = 20             # and the count before it begins here
PRACTICE_TIMES = 10         # the lamps are given this many of them
AFTER_S = 12 * 3600         # this long past midnight, the page still shows the new year
MINUTE_S, TEN_S = 60, 10    # the seconds are counted from here, and strongly from here
PARTY_S, PARTY_PRACTICE_S = 600, EVERY_S - PRACTICE_S
SALVO_S = 10                # after midnight a volley of fireworks this often
DARK_OK_S = (-2 * 3600, 3600)   # near midnight a dark room may be lit: he picked a countdown
# The TV shows a picture this long after the page draws it, and the strip waits
# as long (lead_s in data/strips.json). So the bulbs wait too. Without it all
# six hit before the picture (Chris, 2026-12-31: "lights are not synced").
PICTURE_LATE_S = 0.4
LAN_LEAD_S = 0.04           # a bulb on the network is told this much early
LIGHT_FOR_S = 7200          # a lamp's script runs this long past its last part's start

# Plain colours, by height on the wall: top, middle, bottom.
CALM = ((150, 86, 24), (120, 62, 20), (92, 40, 22))
GOLD = (255, 176, 64)
WHITE = (255, 244, 220)
PARTY = ((255, 190, 70), (255, 70, 130), (60, 190, 255))
CALM_ROUND = 20


def practice(theme_id: str | None) -> bool:
    return theme_id == PRACTICE


def covers(theme_id: str | None) -> bool:
    return theme_id in (ID, PRACTICE)


def midnight(now: float, is_practice: bool = False) -> float:
    """The midnight the countdown is about at this moment: the next one, or
    the last one while its party is on."""
    if is_practice:
        last = math.floor(now / EVERY_S) * EVERY_S
        return float(last if now - last < PARTY_PRACTICE_S else last + EVERY_S)
    year = datetime.fromtimestamp(now).year
    last = datetime(year, 1, 1).timestamp()
    return last if now - last < AFTER_S else datetime(year + 1, 1, 1).timestamp()


def dark_ok(theme_id: str | None, now: float | None = None) -> bool:
    """May this theme light a dark room now? Only near its midnight."""
    if not covers(theme_id):
        return False
    now = time.time() if now is None else now
    d = now - midnight(now, practice(theme_id))
    return DARK_OK_S[0] <= d <= DARK_OK_S[1]


def _mix(a, b, f: float):
    f = max(0.0, min(1.0, f))
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _at_height(row, y: float):
    """A row of three colours read at a height (0 the screen's top, 1 its foot)."""
    p = max(0.0, min(1.0, y)) * 2
    i = min(1, int(p))
    return _mix(row[i], row[i + 1], p - i)


def colour(y: float, d: float, party_s: float = PARTY_S) -> tuple[float, float, float]:
    """The plain colour (0 to 255, brightness in it) of a light at height y,
    d seconds after midnight (before it is below 0)."""
    calm = _mix(_at_height(CALM, y), (0, 0, 0), 0.18 - 0.18 * math.cos(2 * math.pi * d / CALM_ROUND))
    if d < -MINUTE_S or d >= party_s:
        return calm
    if d < 0:
        f = d - math.floor(d)
        if d < -TEN_S:
            return _mix(tuple(c * 0.22 for c in GOLD), tuple(c * 0.62 for c in GOLD), math.exp(-3.5 * f))
        # The last ten: each second hits, whiter each time, and falls to black.
        hit = _mix(GOLD, WHITE, (d + TEN_S) / TEN_S)
        return tuple(c * math.exp(-4.0 * f) * (1 - f ** 6) for c in hit)
    f = (d % SALVO_S)
    own = _at_height(PARTY, y)
    if f < 0.5:
        return _mix(WHITE, own, f / 0.5)
    return tuple(c * (0.34 + 0.66 * math.exp(-(f - 0.5) / 1.6)) for c in own)


def paint(is_practice: bool):
    """The picture for homectl/wallshow.py: (x, y, a moment since 1970)."""
    party = PARTY_PRACTICE_S if is_practice else PARTY_S

    def at(x: float, y: float, moment: float):
        moment -= PICTURE_LATE_S        # what the TV shows now, not what the page draws now
        return colour(y, moment - midnight(moment, is_practice), party)
    at.absolute = True          # it wants the whole time, and its own brightness
    at.steady = CALM[1]         # a light on Govee's cloud keeps one colour for the whole show: a warm one
    return at


def bulb_gap(theme_id: str | None, now: float) -> float | None:
    """How often a bulb on the local network takes a colour now, or None for
    the usual. Twice a second for two minutes round midnight and no longer:
    Govee called ten a second all day "abnormal requests"."""
    if not covers(theme_id):
        return None
    d = now - midnight(now, practice(theme_id))
    return 0.5 if -MINUTE_S - 1 <= d <= MINUTE_S else 1.0


# ---------------------------------------------------------------- the lamps
# The six bulbs count (Chris, 2026-12-31: "you should make the lamps countdown
# for new years"). In the last minute the lit bulbs are the tens of seconds
# left: one goes dark every ten seconds, from the top down, left then right.
# At ten all six come back and hit every second. From six on, the lit bulbs
# are the seconds left: 6, 5, 4, 3, 2, 1, and at midnight all six burst.
BULBS = 6
DARK = (4, 2, 0)


def lit(d: float) -> int:
    """How many lamp bulbs are lit, d seconds after midnight."""
    if d < -MINUTE_S or d >= 0:
        return BULBS
    left = math.ceil(-d)
    return min(BULBS, left if left <= TEN_S else math.ceil(-d / 10))


def _rank(height: int, side: int) -> int:
    """A bulb's place in the count: 0 goes dark first."""
    return height * 2 + side


def _programs(height: int, side: int) -> dict[str, lampprog.Program]:
    last = max(1, BULBS - _rank(height, side))
    hit = ((0, WHITE), (0.3, tuple(round(c * 0.3) for c in GOLD)), (0.8, DARK))
    calm = tuple(round(c) for c in CALM[height])
    low = tuple(round(c * 0.64) for c in CALM[height])
    dim = tuple(round(c * 0.22) for c in GOLD)
    own = PARTY[height]
    embers = tuple(round(c * 0.36) for c in own)
    # A second, softer burst inside each round, at another moment for each bulb.
    again = 4.2 + 0.7 * height + 0.35 * side
    return {
        "calm": lampprog.compile_keys(((0, calm), (CALM_ROUND / 2, low), (CALM_ROUND - 0.6, calm)), CALM_ROUND),
        "minute": lampprog.compile_keys(((0, tuple(round(c * 0.62) for c in GOLD)), (0.75, dim)), 1.0),
        "dark": lampprog.compile_keys(((0, DARK), (9.4, DARK)), 10.0),
        "ten": lampprog.compile_keys(hit, 1.0),
        # Its last hit, then dark until midnight. One program, so midnight's
        # has seconds to load.
        "last": lampprog.compile_keys(hit, float(last)),
        "party": lampprog.compile_keys(((0, WHITE), (0.5, own), (2.6, embers), (again, embers), (again + 0.35, own),
                                        (9.4, embers)), SALVO_S),
    }


def parts(now: float, is_practice: bool = False, rank: int = BULBS - 1) -> list[tuple[str, float, float, float]]:
    """What one bulb plays from `now` on: (program, from, until, round)."""
    out_at = min(-TEN_S, -MINUTE_S + 10 * (rank + 1))       # dark from here to ten
    last = BULBS - rank                                     # its last hit
    party = PARTY_PRACTICE_S if is_practice else PARTY_S
    count = PRACTICE_S if is_practice else MINUTE_S
    out_at = max(out_at, -count)                            # practice begins with those bulbs dark
    t, out = midnight(now, is_practice), []
    start = min(now, t - count)
    for _ in range(PRACTICE_TIMES if is_practice else 1):
        out += [("calm", start, t - count, CALM_ROUND), ("minute", t - count, t + out_at, 1),
                ("dark", t + out_at, t - TEN_S, 10), ("ten", t - TEN_S, t - last, 1),
                ("last", t - last, t, last), ("party", t, t + party, SALVO_S)]
        start, t = t + party, t + EVERY_S
    out.append(("calm", start, max(start, now) + LIGHT_FOR_S, CALM_ROUND))
    return [p for p in out if p[2] > now and p[2] > p[1]]


@dataclass(frozen=True)
class Script(lampprog.Program):
    """A lamp bulb's whole night. As a program it is the calm part."""
    is_practice: bool = False
    height: int = 0
    side: int = 0

    def lines(self, at: float, until: float, fresh: bool) -> list[str]:
        """What the bulb's sender is told, from `at` on the PC's clock. Each
        part's starts end half a second before the part does. The sender
        then loads the next program (it does not disturb the one that
        plays) and starts it exactly on time."""
        made, out = _programs(self.height, self.side), []
        at -= PICTURE_LATE_S        # the TV's time from here; the PC is told its own
        late = round(PICTURE_LATE_S * 1000)
        if fresh:
            r, g, b = lampprog.plains(self.points[-1])
            out.append("colour %d %d %d" % (r, g, b))
        said = False
        for name, begins, ends, every in parts(at, self.is_practice, _rank(self.height, self.side)):
            first = max(begins, math.ceil(max(at, begins) / every) * every)
            if first >= ends:
                continue
            if said:
                out.append("then")
            steps, _ = made[name].steps(0.0)
            out += ["load " + " ".join(lampprog.packets(steps)),
                    "beat %d %d %d" % (round(first * 1000) + late, every * 1000, round(ends * 1000) + late - 500)]
            said = True
        return out


def script(is_practice: bool, side: int, height: int) -> Script:
    calm = _programs(height, side)["calm"]
    return Script(calm.points, calm.speeds, calm.cut_ms, is_practice, height, side)


# --------------------------------------------------- it shows before midnight
# Chris, 2026-12-31: "turn it on for living room, make sure for the last
# minute of 2026 this is showing". So from KEEP_FROM_S before the real
# midnight until midnight, the living room TV is kept on the countdown,
# whatever was on it: he asked for this one move of the input. After midnight
# nothing is moved. The practice theme never does this.
# `touch var/new-year-off` stops it. var/new_year.jsonl has every act.
KEEP_FROM_S = 240
KEEP_EVERY_S = 5.0
RELINK_S = 45.0         # the lamps get this long to link before they are looked at
RELINK_LAST_S = 75.0    # and nothing about them is changed from here on: the count must not be cut
OFF_FILE = config.APP_DIR / "var" / "new-year-off"
LOG_FILE = config.APP_DIR / "var" / "new_year.jsonl"


def keep_due(now: float) -> bool:
    return -KEEP_FROM_S <= now - midnight(now) < 0


def on_screen(p3: dict | None) -> bool:
    """Does the living room PC show the countdown, with nothing over it?"""
    p3 = p3 or {}
    ambient = p3.get("ambient") or {}
    return bool(p3.get("connected") and ambient.get("sleeping") and ambient.get("view") == ID
                and str(p3.get("url") or "").endswith("/tv"))


class Keeper:
    """Looks every few seconds in the last minutes and puts right what is
    not. The hands come from server.py: p3() and tv() read, show() puts the
    countdown up, tv_on() wakes the TV onto the PC's input, first() runs
    once at the start (the lights are the countdown's from there)."""

    def __init__(self, p3, tv, show, tv_on, first, lamps=None, relink=None, clock=time.time) -> None:
        self.p3, self.tv, self.show, self.tv_on, self.first, self.clock = p3, tv, show, tv_on, first, clock
        self.lamps, self.relink, self.linked_at = lamps, relink, 0.0
        self.began: float | None = None
        self.well = False

    def _do(self, what: str, act) -> None:
        try:
            got = act()
        except Exception as e:
            got = {"ok": False, "error": str(e)}
        self.note(what, got)

    @staticmethod
    def note(what: str, got) -> None:
        try:
            with LOG_FILE.open("a") as f:
                f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "did": what,
                                    "got": got if isinstance(got, (dict, str, bool)) else str(got)}, default=str)[:600] + "\n")
        except OSError:
            pass

    def look(self) -> bool | None:
        """One look. None: not the time. True: it shows."""
        now = self.clock()
        if not keep_due(now) or OFF_FILE.exists():
            return None
        if self.began != midnight(now):
            self.began, self.well, self.linked_at = midnight(now), False, now
            self._do("first", self.first)
        try:
            shows = on_screen(self.p3())
        except Exception:
            shows = False
        if not shows:
            self._do("show", self.show)
        try:
            tv = self.tv() or {}
        except Exception:
            tv = {}
        lit = tv.get("on") is True and tv.get("input") is not None and tv.get("input") == tv.get("pc_input")
        if not lit:
            self._do("tv on", self.tv_on)
        self._lamps(now)
        well = shows and lit
        if well and not self.well:
            self.note("it shows", {"ok": True})
        self.well = well
        return well

    def _lamps(self, now: float) -> None:
        """A lamp that Bluetooth did not reach is out of a show for good. So
        while there is time, the show is begun again and links every lamp.
        The first look at them comes RELINK_S after the keeper began."""
        if self.lamps is None or now - self.linked_at < RELINK_S or midnight(now) - now < RELINK_LAST_S:
            return
        self.linked_at = now
        try:
            missing = self.lamps()
        except Exception as e:
            missing = [str(e)]
        if missing:
            self.note("lamps missing", ", ".join(missing))
            self._do("relink", self.relink)
        else:
            self.note("lamps", {"ok": True})

    def run(self) -> None:
        while True:
            try:
                due = self.look() is not None
            except Exception:
                due = True
            now = self.clock()
            wait = KEEP_EVERY_S if due else min(60.0, max(1.0, midnight(now) - KEEP_FROM_S - now))
            time.sleep(wait)


def start(**hands) -> Keeper | None:
    if devmode.ACTIVE:
        return None
    keeper = Keeper(**hands)
    threading.Thread(target=keeper.run, daemon=True, name="new-year").start()
    return keeper
