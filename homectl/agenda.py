"""Every meeting Chris has today and tomorrow, from every calendar he keeps.

Chris wants his meetings on the bedroom TV when he wakes up, from "both
Sherwood calendars, actually all calendars". Until this module the house had
no calendar at all (today.py: "Outlook is work's"). This is the data only.
What the TV draws, and whether it shows the words, is decided elsewhere.

Each calendar arrives as a secret ICS link: Outlook's "Publish a calendar",
Google's "Secret address in iCal format", iCloud's "Public Calendar". A link
needs no token and no refresh at 2am, and Chris can kill it from the
calendar's own settings. The Graph apps on disk cannot read a calendar (no
Calendars.Read, checked 2026-10-05), and asking for that permission now goes
through EisnerAmper IT.

The links are secrets. They live in .env as AGENDA_ICS_<NAME>, never in git,
and no error message or log line here carries one.

What happens, in order:

- A thread fetches each link every ten minutes. A screen never waits on it.
- The ICS is read here, with no library: repeating meetings, a moved or
  cancelled week, and Outlook's Windows zone names ("Pacific Standard Time").
  A requirements pin broke the Mini's deploys once, so this adds none.
- A cancelled meeting, and one Chris declined, are dropped.
- The same meeting on two calendars becomes one row with both names.
- A dead link keeps its last good copy, on disk too, and says it is stale.
  It never blanks the other calendars.

Meeting titles can name a client in a restructuring, and a guest can see a
TV. `times_only()` gives the same rows with the words taken out.
"""
from __future__ import annotations

import calendar
import hashlib
import os
import re
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone, tzinfo
from datetime import time as clock
from zoneinfo import ZoneInfo

from . import config

TZ_NAME = config.ENV.get("AGENDA_TZ", "America/Los_Angeles")
TZ = ZoneInfo(TZ_NAME)

# One line in .env for each calendar: AGENDA_ICS_SHERWOOD=https://...
# The part after the prefix names the calendar. AGENDA_LABEL_<NAME> gives it
# a different name on the screen.
PREFIX = "AGENDA_ICS_"
LABELS = {"sherwood": "Sherwood", "ea": "EisnerAmper", "eisneramper": "EisnerAmper",
          "icloud": "iCloud", "home": "Home", "google": "Google", "gmail": "Google"}

# A meeting added a minute ago shows up within this, plus however late the
# calendar itself updates its link.
FRESH_S = float(config.ENV.get("AGENDA_FRESH_S", "600"))
# A link that failed is tried again sooner than one that worked.
RETRY_S = 120.0
# Older than this, a copy is called stale even with no error to show.
STALE_S = max(1800.0, 3 * FRESH_S)
TIMEOUT_S = 15.0
MAX_BYTES = 25 * 1024 * 1024
# The last good copy of each calendar, so a restart or a dead link still has
# meetings to show. var/ is gitignored and does not deploy.
CACHE_DIR = config.APP_DIR / "var" / "agenda"

# Titles that say nothing about the meeting. A calendar published as "busy
# only" calls every meeting one of these.
GENERIC = frozenset({"", "busy", "tentative", "free", "private", "outofoffice"})
BUSY = "Busy"

_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
# A cap on the weeks or days walked for one repeating meeting.
MAX_STEPS = 200_000


# ------------------------------------------------------------- the config

def sources(env: dict | None = None) -> list[dict]:
    """Every calendar link in .env, in the order of their names."""
    env = config.ENV if env is None else env
    out = []
    for key in sorted(env):
        if not key.startswith(PREFIX):
            continue
        url = str(env.get(key) or "").strip()
        tail = key[len(PREFIX):]
        name = re.sub(r"[^a-z0-9]+", "_", tail.lower()).strip("_")
        if not url or not name:
            continue
        label = (str(env.get("AGENDA_LABEL_" + tail) or "").strip()
                 or LABELS.get(name) or name.replace("_", " ").title())
        out.append({"name": name, "label": label, "url": url})
    return out


def me(env: dict | None = None) -> frozenset:
    """Chris's own addresses (AGENDA_ME), so a meeting he declined is known."""
    env = config.ENV if env is None else env
    return frozenset(a.strip().lower() for a in str(env.get("AGENDA_ME", "")).split(",")
                     if a.strip())


# ------------------------------------------------------------ the zones

# Outlook names a zone the way Windows does. These are the zones a meeting
# with Chris is likely to be set in, and every US one.
WINDOWS_ZONES = {
    "Dateline Standard Time": "Etc/GMT+12",
    "UTC-11": "Etc/GMT+11",
    "Hawaiian Standard Time": "Pacific/Honolulu",
    "Alaskan Standard Time": "America/Anchorage",
    "Pacific Standard Time": "America/Los_Angeles",
    "Pacific Standard Time (Mexico)": "America/Tijuana",
    "US Mountain Standard Time": "America/Phoenix",
    "Mountain Standard Time": "America/Denver",
    "Mountain Standard Time (Mexico)": "America/Mazatlan",
    "Central Standard Time": "America/Chicago",
    "Central Standard Time (Mexico)": "America/Mexico_City",
    "Central America Standard Time": "America/Guatemala",
    "Canada Central Standard Time": "America/Regina",
    "Eastern Standard Time": "America/New_York",
    "US Eastern Standard Time": "America/Indiana/Indianapolis",
    "Eastern Standard Time (Mexico)": "America/Cancun",
    "SA Pacific Standard Time": "America/Bogota",
    "Venezuela Standard Time": "America/Caracas",
    "Atlantic Standard Time": "America/Halifax",
    "SA Western Standard Time": "America/La_Paz",
    "Pacific SA Standard Time": "America/Santiago",
    "Newfoundland Standard Time": "America/St_Johns",
    "E. South America Standard Time": "America/Sao_Paulo",
    "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "SA Eastern Standard Time": "America/Cayenne",
    "UTC": "UTC",
    "Coordinated Universal Time": "UTC",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest",
    "Romance Standard Time": "Europe/Paris",
    "Central European Standard Time": "Europe/Warsaw",
    "W. Central Africa Standard Time": "Africa/Lagos",
    "GTB Standard Time": "Europe/Bucharest",
    "E. Europe Standard Time": "Europe/Chisinau",
    "FLE Standard Time": "Europe/Kiev",
    "Israel Standard Time": "Asia/Jerusalem",
    "South Africa Standard Time": "Africa/Johannesburg",
    "Egypt Standard Time": "Africa/Cairo",
    "Turkey Standard Time": "Europe/Istanbul",
    "Russian Standard Time": "Europe/Moscow",
    "Arab Standard Time": "Asia/Riyadh",
    "Arabian Standard Time": "Asia/Dubai",
    "Iran Standard Time": "Asia/Tehran",
    "Pakistan Standard Time": "Asia/Karachi",
    "India Standard Time": "Asia/Kolkata",
    "Sri Lanka Standard Time": "Asia/Colombo",
    "Nepal Standard Time": "Asia/Kathmandu",
    "Bangladesh Standard Time": "Asia/Dhaka",
    "SE Asia Standard Time": "Asia/Bangkok",
    "China Standard Time": "Asia/Shanghai",
    "Singapore Standard Time": "Asia/Singapore",
    "Taipei Standard Time": "Asia/Taipei",
    "W. Australia Standard Time": "Australia/Perth",
    "Tokyo Standard Time": "Asia/Tokyo",
    "Korea Standard Time": "Asia/Seoul",
    "Cen. Australia Standard Time": "Australia/Adelaide",
    "AUS Central Standard Time": "Australia/Darwin",
    "E. Australia Standard Time": "Australia/Brisbane",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "Tasmania Standard Time": "Australia/Hobart",
    "New Zealand Standard Time": "Pacific/Auckland",
}
# Older Outlook files name a zone by what its menu shows:
# "(UTC-08:00) Pacific Time (US & Canada)".
DISPLAY_ZONES = {
    "pacific time (us & canada)": "America/Los_Angeles",
    "mountain time (us & canada)": "America/Denver",
    "central time (us & canada)": "America/Chicago",
    "eastern time (us & canada)": "America/New_York",
    "arizona": "America/Phoenix",
    "alaska": "America/Anchorage",
    "hawaii": "Pacific/Honolulu",
    "coordinated universal time": "UTC",
    "dublin, edinburgh, lisbon, london": "Europe/London",
}


def _named_zone(tzid: str) -> tzinfo | None:
    key = tzid.strip().strip('"')
    if key.lower() in ("tzone://microsoft/utc", "z"):
        return timezone.utc
    tries = [key, WINDOWS_ZONES.get(key, ""),
             DISPLAY_ZONES.get(re.sub(r"^\(UTC[^)]*\)\s*", "", key).lower(), "")]
    for name in tries:
        if not name:
            continue
        try:
            return ZoneInfo(name)
        except Exception:
            continue
    return None


def _offset(v: str) -> timedelta:
    m = re.fullmatch(r"([+-])(\d{2})(\d{2})(\d{2})?", (v or "").strip())
    if not m:
        return timedelta(0)
    sign = -1 if m.group(1) == "-" else 1
    return sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3)),
                            seconds=int(m.group(4) or 0))


class _Observed(tzinfo):
    """A zone read from the calendar's own VTIMEZONE block, for a name none
    of the tables knows (Outlook writes "Customized Time Zone" for some)."""

    def __init__(self, name: str, rules: list) -> None:
        self._name = name
        # (onset wall clock, RRULE dict or None, offset after, UNTIL)
        self._rules = rules
        self._years: dict = {}

    def _onsets(self, year: int) -> list:
        if year not in self._years:
            lo, hi = datetime(year - 1, 1, 1), datetime(year + 1, 1, 1)
            got = []
            for start, rule, after, until in self._rules:
                if rule:
                    got.extend((at, after) for at in _expand(start, rule, lo, hi, until))
                if start < hi:
                    got.append((start, after))
            got.sort(key=lambda x: x[0])
            self._years[year] = got
        return self._years[year]

    def utcoffset(self, dt):
        if not self._rules:
            return timedelta(0)
        if dt is None:
            return self._rules[0][2]
        wall, best = dt.replace(tzinfo=None), None
        for at, after in self._onsets(wall.year):
            if at > wall:
                break
            best = after
        return self._rules[0][2] if best is None else best

    def dst(self, dt):
        return timedelta(0)

    def tzname(self, dt):
        return self._name


# --------------------------------------------------------- reading an ICS

class _Part:
    __slots__ = ("kind", "props", "subs")

    def __init__(self, kind: str) -> None:
        self.kind, self.props, self.subs = kind, {}, []

    def all(self, name: str) -> list:
        return self.props.get(name, [])

    def one(self, name: str):
        got = self.props.get(name)
        return got[0] if got else None

    def text(self, name: str) -> str:
        got = self.one(name)
        return _unescape(got[1]) if got else ""


def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw:
            out.append(raw)
    return out


_PARAM = re.compile(r';([A-Za-z0-9-]+)=("[^"]*"|[^;:]*)')


def _line(line: str):
    """One content line as (NAME, {PARAM: value}, value)."""
    quoted = False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == ":" and not quoted:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return None
    name, _, rest = head.partition(";")
    params = {m.group(1).upper(): m.group(2).strip('"')
              for m in _PARAM.finditer(";" + rest)} if rest else {}
    return name.strip().upper(), params, value


def _unescape(v: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def _tree(text: str) -> _Part:
    root = _Part("ROOT")
    stack = [root]
    for raw in _unfold(text):
        got = _line(raw)
        if not got:
            continue
        name, params, value = got
        if name == "BEGIN":
            part = _Part(value.strip().upper())
            stack[-1].subs.append(part)
            stack.append(part)
        elif name == "END":
            kind = value.strip().upper()
            # A missing END is forgiven: close back to the one it names.
            if any(p.kind == kind for p in stack[1:]):
                while stack[-1].kind != kind:
                    stack.pop()
                stack.pop()
        else:
            stack[-1].props.setdefault(name, []).append((params, value))
    return root


def _when(params: dict, value: str, zone_of):
    """A DATE or DATE-TIME value: a date, or an aware datetime."""
    v = value.strip()
    try:
        if params.get("VALUE", "").upper() == "DATE" or len(v) == 8:
            return date(int(v[0:4]), int(v[4:6]), int(v[6:8]))
        at = datetime(int(v[0:4]), int(v[4:6]), int(v[6:8]),
                      int(v[9:11]), int(v[11:13]), int(v[13:15] or 0))
    except (ValueError, IndexError):
        return None
    if v.endswith("Z"):
        return at.replace(tzinfo=timezone.utc)
    return at.replace(tzinfo=zone_of(params.get("TZID")))


def _whens(prop, zone_of) -> list:
    params, value = prop
    return [w for w in (_when(params, v, zone_of) for v in value.split(",") if v.strip()) if w is not None]


_DURATION = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def _duration(v: str) -> timedelta | None:
    m = _DURATION.match((v or "").strip().upper())
    if not m:
        return None
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    out = timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
    return -out if m.group(1) == "-" else out


def _key(x) -> tuple:
    """What two calendars, or a repeat and its exception, agree an instant is."""
    if isinstance(x, datetime):
        return ("t", x.astimezone(timezone.utc).replace(tzinfo=None))
    return ("d", x)


# Where a call link lives in an invite, and what kind of call it is.
_VIDEO = (
    ("teams", re.compile(r"teams\.microsoft\.com/l/meetup-join|teams\.live\.com/meet"
                         r"|\bmicrosoft teams meeting\b", re.I)),
    ("zoom", re.compile(r"\bzoom(gov)?\.us/(j|my|w|s)/", re.I)),
    ("meet", re.compile(r"\bmeet\.google\.com/[a-z]", re.I)),
    ("webex", re.compile(r"\.webex\.com/", re.I)),
)


def _video(ev: _Part) -> str | None:
    if ev.one("X-MICROSOFT-SKYPETEAMSMEETINGURL"):
        return "teams"
    if ev.one("X-GOOGLE-CONFERENCE"):
        return "meet"
    blob = " ".join([ev.text("LOCATION"), ev.text("URL"), ev.text("DESCRIPTION")[:20000]]
                    + [v for _, v in ev.all("CONFERENCE")])
    for kind, pattern in _VIDEO:
        if pattern.search(blob):
            return kind
    return None


def _place(raw: str) -> str:
    """The room, without the parts that only say "this is a call"."""
    parts = [p.strip() for p in raw.replace("\n", " ").split(";") if p.strip()]
    keep = [p for p in parts
            if not re.fullmatch(r"microsoft teams meeting|https?://\S+", p, re.I)]
    return " ".join("; ".join(keep).split())[:160]


def _title(raw: str) -> str:
    return " ".join(raw.split())[:200]


def _norm(title: str) -> str:
    t = re.sub(r"^\s*((fw|fwd|re|updated|update|invitation)\s*:\s*)+", "", title or "", flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _rule(value: str) -> dict:
    out = {}
    for part in value.split(";"):
        k, _, v = part.partition("=")
        if k.strip():
            out[k.strip().upper()] = v.strip()
    return out


def read(text: str, mine: frozenset = frozenset()) -> list[dict]:
    """Every event in one ICS file, with its zones resolved. No window yet:
    a copy is read once and asked about any day after."""
    root = _tree(text)
    cals = [p for p in root.subs if p.kind == "VCALENDAR"] or [root]
    out: list[dict] = []
    for cal in cals:
        own = set(mine)
        name = cal.text("X-WR-CALNAME").strip().lower()
        if "@" in name:
            # Google names a person's main calendar by its address.
            own.add(name)
        blocks = {}
        for tz in (p for p in cal.subs if p.kind == "VTIMEZONE"):
            tzid = tz.text("TZID").strip()
            if tzid:
                blocks[tzid] = tz
        zones: dict = {}

        def zone_of(tzid, blocks=blocks, zones=zones):
            if not tzid:
                return TZ  # a time with no zone is the room's own time
            tzid = tzid.strip().strip('"')
            if tzid not in zones:
                zones[tzid] = (_named_zone(tzid) or _observed(tzid, blocks.get(tzid))
                               or TZ)
            return zones[tzid]

        for ev in (p for p in cal.subs if p.kind == "VEVENT"):
            row = _event(ev, zone_of, own)
            if row:
                out.append(row)
    return out


def _observed(tzid: str, block: _Part | None) -> tzinfo | None:
    if block is None:
        return None
    rules = []
    for obs in block.subs:
        if obs.kind not in ("STANDARD", "DAYLIGHT") or not obs.one("DTSTART"):
            continue
        start = _when({}, obs.one("DTSTART")[1].rstrip("Z"), lambda _t: None)
        if not isinstance(start, datetime):
            continue
        rr = _rule(obs.one("RRULE")[1]) if obs.one("RRULE") else None
        onset = start.replace(tzinfo=None)
        # An old rule ends (the US moved its clock change in 2007). Its
        # UNTIL is in UTC, which is close enough for a clock change.
        until = _until(rr.get("UNTIL"), onset, timezone.utc) if rr else None
        rules.append((onset, rr, _offset(obs.text("TZOFFSETTO")), until))
    rules.sort(key=lambda r: r[0])
    return _Observed(tzid, rules) if rules else None


def _event(ev: _Part, zone_of, own: set) -> dict | None:
    if not ev.one("DTSTART"):
        return None
    params, value = ev.one("DTSTART")
    start = _when(params, value, zone_of)
    if start is None:
        return None
    allday = not isinstance(start, datetime)
    zone = None if allday else start.tzinfo

    end = None
    if ev.one("DTEND"):
        end = _when(*ev.one("DTEND"), zone_of)
    if end is None and ev.one("DURATION"):
        span = _duration(ev.text("DURATION"))
        end = start + span if span is not None else None
    if end is None or type(end) is not type(start) or end < start:
        end = start + timedelta(days=1) if allday else start

    title = _title(ev.text("SUMMARY"))
    status = ev.text("STATUS").strip().upper()
    # Outlook keeps a meeting its organiser called off, renamed "Canceled: ...".
    cancelled = status == "CANCELLED" or bool(re.match(r"\s*cancel+ed\s*:", title, re.I))
    busy = ev.text("X-MICROSOFT-CDO-BUSYSTATUS").strip().upper()
    declined = tentative = False
    for p, v in ev.all("ATTENDEE"):
        who = v.strip().lower().removeprefix("mailto:")
        if who in own:
            part = p.get("PARTSTAT", "").upper()
            declined = declined or part == "DECLINED"
            tentative = tentative or part == "TENTATIVE"

    rid = None
    if ev.one("RECURRENCE-ID"):
        rid = _when(*ev.one("RECURRENCE-ID"), zone_of)
    rule = _rule(ev.text("RRULE")) if ev.one("RRULE") and rid is None else None
    skip = set()
    for prop in ev.all("EXDATE"):
        skip.update(_key(x) for x in _whens(prop, zone_of))
    extra = []
    for prop in ev.all("RDATE"):
        extra.extend(x for x in _whens(prop, zone_of) if type(x) is type(start))

    return {
        "uid": ev.text("UID").strip() or hashlib.sha1(f"{title}{value}".encode()).hexdigest(),
        "start": start, "end": end, "all_day": allday, "zone": zone,
        "rule": rule, "until": rule.get("UNTIL") if rule else None,
        "skip": skip, "extra": extra, "rid": _key(rid) if rid is not None else None,
        "gone": cancelled or declined,
        "title": title, "location": _place(ev.text("LOCATION")), "video": _video(ev),
        "tentative": tentative or status == "TENTATIVE" or busy == "TENTATIVE",
        "free": busy == "FREE" or ev.text("TRANSP").strip().upper() == "TRANSPARENT",
    }


# ---------------------------------------------------------- repeating

def _ints(v: str | None) -> list[int]:
    out = []
    for tok in (v or "").split(","):
        try:
            n = int(tok)
        except ValueError:
            continue
        if n:
            out.append(n)
    return out


def _in_month(y: int, m: int, byday, bymonthday, default_day: int) -> list[date]:
    n = calendar.monthrange(y, m)[1]
    days: set[int] = set()
    for d in bymonthday:
        dd = d if d > 0 else n + d + 1
        if 1 <= dd <= n:
            days.add(dd)
    if byday:
        hit: set[int] = set()
        for nth, wd in byday:
            same = [d for d in range(1, n + 1) if date(y, m, d).weekday() == wd]
            if nth is None:
                hit.update(same)
            elif 0 < nth <= len(same):
                hit.add(same[nth - 1])
            elif nth < 0 and -nth <= len(same):
                hit.add(same[nth])
        days = (days & hit) if bymonthday else hit
    if not bymonthday and not byday and default_day <= n:
        days.add(default_day)
    return [date(y, m, d) for d in sorted(days)]


def _in_year(y: int, byday) -> list[date]:
    days: set[date] = set()
    span = [date(y, 1, 1) + timedelta(days=i) for i in range(366 if calendar.isleap(y) else 365)]
    for nth, wd in byday:
        same = [d for d in span if d.weekday() == wd]
        if nth is None:
            days.update(same)
        elif 0 < nth <= len(same):
            days.add(same[nth - 1])
        elif nth < 0 and -nth <= len(same):
            days.add(same[nth])
    return sorted(days)


def _expand(start, rule: dict, lo, hi, until=None):
    """The starts of a repeating event that fall in [lo, hi).

    Everything is in the event's own wall clock: `start`, `lo`, `hi` and
    `until` are all naive datetimes, or all dates for an all-day event. A
    weekly 9:00 meeting stays at 9:00 across the clock change. The first
    start itself is the caller's to add."""
    freq = rule.get("FREQ", "").upper()
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return
    try:
        step = max(1, int(rule.get("INTERVAL") or 1))
    except ValueError:
        step = 1
    count = int(rule["COUNT"]) if str(rule.get("COUNT", "")).isdigit() else None
    byday = []
    for tok in rule.get("BYDAY", "").upper().split(","):
        m = re.fullmatch(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)", tok.strip())
        if m:
            byday.append((int(m.group(1)) if m.group(1) else None, _DAYS[m.group(2)]))
    bymonthday = _ints(rule.get("BYMONTHDAY"))
    bymonth = _ints(rule.get("BYMONTH"))
    bysetpos = _ints(rule.get("BYSETPOS"))
    wkst = _DAYS.get(rule.get("WKST", "MO").upper(), 0)

    allday = not isinstance(start, datetime)
    first = start if allday else start.date()
    at = (lambda d: d) if allday else (lambda d: datetime.combine(d, start.time()))
    lo_day = lo if allday else lo.date()
    hi_day = hi if allday else hi.date()
    week0 = first - timedelta(days=(first.weekday() - wkst) % 7)
    weekdays = {wd for _, wd in byday}

    def period(k: int):
        if freq == "DAILY":
            d = first + timedelta(days=k * step)
            ok = ((not bymonth or d.month in bymonth)
                  and (not weekdays or d.weekday() in weekdays)
                  and (not bymonthday or d in _in_month(d.year, d.month, [], bymonthday, 0)))
            return d, [d] if ok else []
        if freq == "WEEKLY":
            w = week0 + timedelta(weeks=k * step)
            wanted = sorted(weekdays) if weekdays else [first.weekday()]
            got = sorted(w + timedelta(days=(wd - wkst) % 7) for wd in wanted)
            return w, [d for d in got if not bymonth or d.month in bymonth]
        if freq == "MONTHLY":
            y, m0 = divmod(first.year * 12 + first.month - 1 + k * step, 12)
            if bymonth and m0 + 1 not in bymonth:
                return date(y, m0 + 1, 1), []
            return date(y, m0 + 1, 1), _in_month(y, m0 + 1, byday, bymonthday, first.day)
        y = first.year + k * step
        if bymonth or bymonthday or not byday:
            got = []
            for m in sorted(bymonth or [first.month]):
                got.extend(_in_month(y, m, byday, bymonthday, first.day))
            return date(y, 1, 1), got
        return date(y, 1, 1), _in_year(y, byday)

    def pick(got: list) -> list:
        if not bysetpos or not got:
            return got
        out = {got[p - 1] if p > 0 else got[p] for p in bysetpos if -len(got) <= p <= len(got)}
        return sorted(out)

    # With no COUNT, jump to just before the window: a weekly meeting from
    # 2019 need not walk every week since.
    k = 0
    if count is None and lo_day > first:
        if freq == "DAILY":
            gap = (lo_day - first).days
        elif freq == "WEEKLY":
            gap = ((lo_day - timedelta(days=(lo_day.weekday() - wkst) % 7)) - week0).days // 7
        elif freq == "MONTHLY":
            gap = (lo_day.year - first.year) * 12 + lo_day.month - first.month
        else:
            gap = lo_day.year - first.year
        k = max(0, gap // step - 1)
    seen = 0
    for _ in range(MAX_STEPS):
        try:
            begins, got = period(k)
        except (ValueError, OverflowError):
            return
        k += 1
        for d in pick(got):
            when = at(d)
            if when < start:
                continue
            if until is not None and when > until:
                return
            seen += 1
            if count is not None and seen > count:
                return
            if when >= hi:
                return
            if when >= lo:
                yield when
        if begins > hi_day:
            return


def _until(raw: str | None, start, zone):
    """UNTIL in the same wall clock as the event's start."""
    if not raw:
        return None
    v = raw.strip()
    allday = not isinstance(start, datetime)
    try:
        if len(v) == 8:
            d = date(int(v[0:4]), int(v[4:6]), int(v[6:8]))
            return d if allday else datetime.combine(d, clock(23, 59, 59))
        at = datetime(int(v[0:4]), int(v[4:6]), int(v[6:8]),
                      int(v[9:11]), int(v[11:13]), int(v[13:15] or 0))
    except (ValueError, IndexError):
        return None
    if v.endswith("Z"):
        at = at.replace(tzinfo=timezone.utc)
        if allday:
            return at.date()
        return at.astimezone(zone or TZ).replace(tzinfo=None)
    return at.date() if allday else at


# ------------------------------------------------------------ the window

def _occurrences(events: list[dict], lo: datetime, hi: datetime) -> list[dict]:
    """Every instance of every event that overlaps [lo, hi), with moved and
    cancelled weeks applied."""
    moved: dict[str, set] = {}
    for ev in events:
        if ev["rid"] is not None:
            moved.setdefault(ev["uid"], set()).add(ev["rid"])
    out = []
    lo_day, hi_day = lo.date(), (hi - timedelta(microseconds=1)).date() + timedelta(days=1)
    for ev in events:
        if ev["gone"]:
            continue
        start, end, span = ev["start"], ev["end"], ev["end"] - ev["start"]
        if ev["rule"] is None and ev["rid"] is None:
            starts = [start] + ev["extra"]
        elif ev["rule"] is None:
            starts = [start]
        else:
            if ev["all_day"]:
                base, wlo, whi = start, lo_day - span - timedelta(days=2), hi_day + timedelta(days=2)
            else:
                zone = ev["zone"]
                base = start.replace(tzinfo=None)
                wlo = (lo - span).astimezone(zone).replace(tzinfo=None) - timedelta(days=2)
                whi = hi.astimezone(zone).replace(tzinfo=None) + timedelta(days=2)
            walls = set(_expand(base, ev["rule"], wlo, whi, _until(ev["until"], start, ev["zone"])))
            walls.add(base)
            starts = sorted(w if ev["all_day"] else w.replace(tzinfo=ev["zone"]) for w in walls)
            starts += ev["extra"]
        # A week that was moved is drawn from its own block, not the series.
        taken = moved.get(ev["uid"], set()) if ev["rid"] is None else set()
        for s in starts:
            if ev["rid"] is None:
                keys = {_key(s)} | ({("d", s.date())} if isinstance(s, datetime) else set())
                if keys & (ev["skip"] | taken):
                    continue
            e = s + span
            if ev["all_day"]:
                hit = s < hi_day and e > lo_day
            else:
                hit = s < hi and (e > lo or (e == s and s >= lo))
            if hit:
                out.append({**ev, "start": s, "end": e, "instance": _key(s)})
    return out


def _generic(title: str) -> bool:
    return _norm(title) in GENERIC


def _merge(rows: list[dict]) -> list[dict]:
    """One row for a meeting that sits on two calendars.

    The same meeting is the same invite (its UID) at the same time, or the
    same title at the same start and end. A calendar published as "busy
    only" has no title to match, so its block folds into a titled meeting at
    exactly the same start and end."""
    kept: list[dict] = []
    by_uid: dict = {}
    by_title: dict = {}
    by_time: dict = {}
    for row in rows:
        when = (_key(row["start"]), _key(row["end"]))
        norm = _norm(row["title"])
        twin = (by_uid.get((row["uid"], row["instance"]))
                or (by_title.get((when, norm)) if norm and not _generic(row["title"]) else None))
        if twin is None and _generic(row["title"]):
            twin = next((k for k in by_time.get(when, []) if k["calendar"] != row["calendar"]), None)
        if twin is None and not _generic(row["title"]):
            twin = next((k for k in by_time.get(when, [])
                         if _generic(k["title"]) and k["calendar"] != row["calendar"]), None)
        if twin is not None and row["calendar"] not in twin["calendars"]:
            twin["calendars"].append(row["calendar"])
            if _generic(twin["title"]) and not _generic(row["title"]):
                twin["title"] = row["title"]
                by_title[(when, norm)] = twin
            twin["location"] = twin["location"] or row["location"]
            twin["video"] = twin["video"] or row["video"]
            twin["tentative"] = twin["tentative"] and row["tentative"]
            twin["free"] = twin["free"] and row["free"]
            by_uid.setdefault((row["uid"], row["instance"]), twin)
            continue
        if twin is not None:
            continue  # the same meeting twice in one calendar
        row = dict(row, calendars=[row["calendar"]])
        kept.append(row)
        by_uid[(row["uid"], row["instance"])] = row
        if norm and not _generic(row["title"]):
            by_title[(when, norm)] = row
        by_time.setdefault(when, []).append(row)
    return kept


def _row(r: dict) -> dict:
    """What a screen is handed for one meeting."""
    if r["all_day"]:
        start, end = r["start"].isoformat(), r["end"].isoformat()
    else:
        start, end = r["start"].astimezone(TZ).isoformat(), r["end"].astimezone(TZ).isoformat()
    ident = hashlib.sha1(f"{r['uid']}|{r['instance']}".encode()).hexdigest()[:12]
    return {"id": ident, "start": start, "end": end, "all_day": r["all_day"],
            "title": r["title"] or BUSY, "calendar": r["calendars"][0],
            "calendars": list(r["calendars"]), "video": r["video"],
            "location": r["location"], "tentative": r["tentative"], "free": r["free"]}


def _sort_key(r: dict):
    if r["all_day"]:
        return (0, datetime.combine(r["start"], clock(0), TZ), r["title"].lower())
    return (1, r["start"].astimezone(TZ), r["title"].lower())


def window(calendars: list[tuple[str, list[dict]]], now: float | datetime | None = None) -> dict:
    """Today and tomorrow in LA time, from events already read.

    `calendars` is (label, read(...)) for each calendar, in priority order.
    An event that runs over midnight shows on both days."""
    t = now if isinstance(now, datetime) else datetime.fromtimestamp(now or time.time(), TZ)
    t = t.astimezone(TZ) if t.tzinfo else t.replace(tzinfo=TZ)
    today = t.date()
    days = [today, today + timedelta(days=1)]
    edge = [datetime.combine(d, clock(0), TZ) for d in days + [today + timedelta(days=2)]]
    rows = []
    for label, events in calendars:
        for occ in _occurrences(events, edge[0], edge[2]):
            occ["calendar"] = label
            rows.append(occ)
    # Rows stay in calendar order here: the first calendar's copy of a
    # shared meeting is the one kept.
    merged = sorted(_merge(rows), key=_sort_key)
    out = {"tz": TZ_NAME, "now": t.isoformat()}
    for name, d, lo, hi in (("today", days[0], edge[0], edge[1]),
                            ("tomorrow", days[1], edge[1], edge[2])):
        got = []
        for r in merged:
            if r["all_day"]:
                hit = r["start"] <= d < r["end"]
            else:
                hit = r["start"] < hi and (r["end"] > lo or (r["end"] == r["start"] and r["start"] >= lo))
            if hit:
                got.append(_row(r))
        out[name] = {"date": d.isoformat(), "meetings": got}
    return out


def from_text(calendars: list[tuple[str, str]], now=None, mine: frozenset = frozenset()) -> dict:
    """The whole thing for ICS text in hand: no network, no disk."""
    return window([(label, read(text, mine)) for label, text in calendars], now)


def times_only(answer: dict) -> dict:
    """The same answer with the words taken out. A TV a guest can see then
    shows when Chris is busy, not with whom or where."""
    out = dict(answer, titles=False)
    for day in ("today", "tomorrow"):
        if isinstance(answer.get(day), dict):
            out[day] = dict(answer[day], meetings=[
                dict(m, title=BUSY, location="") for m in answer[day].get("meetings") or []])
    return out


# ---------------------------------------------------- fetching and keeping

_LOCK = threading.Lock()
_FETCHING = threading.Lock()
_SLOTS: dict[str, dict] = {}
_BOOTED = {"done": False, "keeper": False}


def _slot(name: str) -> dict:
    with _LOCK:
        return _SLOTS.setdefault(name, {"text": None, "events": [], "at": None,
                                        "tried": None, "error": None})


def _why(e: Exception, url: str) -> str:
    """A reason fit for a log: never the link, never a meeting."""
    code = getattr(e, "code", None)
    msg = f"HTTP {code}" if isinstance(code, int) else f"{type(e).__name__}: {e}"
    msg = msg.replace(url, "<link>")
    msg = re.sub(r"(https?|webcal|file)://\S+", "<link>", msg)
    return msg[:120]


def _fetch(url: str) -> str:
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    if url.lower().startswith("file://"):
        with open(url[len("file://"):], "rb") as f:
            blob = f.read(MAX_BYTES + 1)
    else:
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis agenda",
                                                   "Accept": "text/calendar, */*"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            blob = r.read(MAX_BYTES + 1)
    if len(blob) > MAX_BYTES:
        raise ValueError("the calendar is too big")
    return blob.decode("utf-8", errors="replace")


def _cache_file(name: str):
    return CACHE_DIR / f"{re.sub(r'[^a-z0-9_]+', '_', name)}.ics"


def _save(name: str, text: str) -> None:
    """The last good copy, readable by this user only."""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CACHE_DIR, prefix=".agenda-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, _cache_file(name))
    except OSError:
        pass


def _boot(mine: frozenset | None = None) -> None:
    """Read the copies on disk once, so the first screen after a restart has
    meetings before any link answers."""
    with _LOCK:
        if _BOOTED["done"]:
            return
        _BOOTED["done"] = True
    mine = me() if mine is None else mine
    for src in sources():
        path = _cache_file(src["name"])
        try:
            text = path.read_text(encoding="utf-8")
            at = path.stat().st_mtime
        except OSError:
            continue
        try:
            events = read(text, mine)
        except Exception:
            continue
        slot = _slot(src["name"])
        with _LOCK:
            if slot["text"] is None:
                slot.update(text=text, events=events, at=at)


def _due(slot: dict, t: float) -> bool:
    if not slot["tried"]:
        return True
    return t - slot["tried"] >= (RETRY_S if slot["error"] else FRESH_S)


def refresh(force: bool = False, fetch=None, now: float | None = None) -> list[dict]:
    """Fetch every calendar that is due. This waits on the network, so only
    a thread calls it. A link that fails keeps the copy it had."""
    fetch = fetch or _fetch
    mine = me()
    with _FETCHING:
        for src in sources():
            slot = _slot(src["name"])
            t = now or time.time()
            if not force and not _due(slot, t):
                continue
            with _LOCK:
                slot["tried"] = t
            try:
                text = fetch(src["url"])
                if "BEGIN:VCALENDAR" not in text[:4096].upper():
                    # A link that was turned off answers with a web page.
                    raise ValueError("the link did not send a calendar")
                events = read(text, mine)
            except Exception as e:
                why = _why(e, src["url"])
                with _LOCK:
                    first = slot["error"] is None
                    slot["error"] = why
                if first:
                    print(f"agenda: {src['name']} failed ({why}); keeping the last copy",
                          file=sys.stderr)
                continue
            with _LOCK:
                slot.update(text=text, events=events, at=t, error=None)
            _save(src["name"], text)
    return status(now)


def _kick() -> None:
    if _FETCHING.locked():
        return
    threading.Thread(target=lambda: _quiet(refresh), daemon=True, name="agenda-fetch").start()


def _quiet(fn) -> None:
    try:
        fn()
    except Exception as e:
        print(f"agenda: refresh failed ({type(e).__name__})", file=sys.stderr)


def start() -> bool:
    """Keep every calendar fresh in the background. False when there are no
    links, so a house with no calendar runs no thread."""
    if not sources():
        return False
    with _LOCK:
        if _BOOTED["keeper"]:
            return False
        _BOOTED["keeper"] = True

    def keep():
        _boot()
        while True:
            _quiet(refresh)
            time.sleep(min(FRESH_S, RETRY_S) / 2)

    threading.Thread(target=keep, daemon=True, name="agenda").start()
    return True


def status(now: float | None = None) -> list[dict]:
    """How each calendar stands: has a copy, how old, and the last error."""
    t = now or time.time()
    out = []
    for src in sources():
        slot = _slot(src["name"])
        with _LOCK:
            at, err, has = slot["at"], slot["error"], slot["text"] is not None
            count = len(slot["events"])
        age = round(t - at) if at else None
        out.append({"name": src["name"], "label": src["label"], "ok": has,
                    "stale": (not has) or bool(err) or (age is not None and age > STALE_S),
                    "age_s": age, "error": err, "events": count})
    return out


def agenda(now: float | None = None, titles: bool = True, kick: bool = True) -> dict:
    """Today's and tomorrow's meetings from every calendar. Never waits on
    the network: it answers from the copies it holds and, when they are
    due, asks for new ones in the background."""
    t = now or time.time()
    _boot()
    srcs = sources()
    if kick and srcs and any(_due(_slot(s["name"]), t) for s in srcs):
        _kick()
    with _LOCK:
        held = [(s["label"], list(_SLOTS.get(s["name"], {}).get("events") or [])) for s in srcs]
    out = {"ok": bool(srcs), **window(held, t), "calendars": status(t), "titles": True}
    out["stale"] = any(c["stale"] for c in out["calendars"])
    if not srcs:
        out["why"] = "No calendar links yet. Put each one in .env as AGENDA_ICS_<NAME>."
    return out if titles else times_only(out)


def _main(argv: list[str]) -> int:
    """python -m homectl.agenda [--times-only] [--check URL]

    --check fetches one link and says whether it reads, before it goes in
    .env. Prints to this terminal only and writes nothing."""
    titles = "--times-only" not in argv
    if "--check" in argv:
        url = argv[argv.index("--check") + 1]
        try:
            text = _fetch(url)
            events = read(text, me())
        except Exception as e:
            print(f"That link did not read: {_why(e, url)}")
            return 1
        print(f"That link reads: {len(events)} events.")
        answer = window([("check", events)])
    else:
        refresh(force=True)
        answer = agenda(titles=titles, kick=False)
        for c in answer["calendars"]:
            print(f"{c['label']}: {'ok' if c['ok'] else 'no copy'}"
                  f"{', stale' if c['stale'] else ''}{', ' + c['error'] if c['error'] else ''}")
        if not answer["ok"]:
            print(answer["why"])
    if not titles:
        answer = times_only(answer)
    for day in ("today", "tomorrow"):
        print(f"\n{day} {answer[day]['date']}")
        for m in answer[day]["meetings"]:
            when = "all day" if m["all_day"] else f"{m['start'][11:16]}-{m['end'][11:16]}"
            extra = f" [{m['video']}]" if m["video"] else ""
            print(f"  {when}  {m['title']}  ({', '.join(m['calendars'])}){extra}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
