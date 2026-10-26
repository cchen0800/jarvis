"""TJ's food: the Tuya feeder in the apartment, over the home Wi-Fi.

The feeder is a PFD-001 Pro (IPF-W100). It takes orders on the LAN with no
cloud in the way, but only from someone who knows its local key. The key came
out of Chris's Tuya developer account once, through tools/tuya_key.py, and
lives in var/tuya/devices.json. var/ never deploys, so the file is copied to
the Mini by hand, and again every time the feeder is re-paired, because a
re-pair gives it a new key.

Data point 3 is "drop N portions now". That is the whole feed command.

A false wake must never empty the hopper, so the cap is here, in code, where
no prompt can talk past it: a few portions per command and a daily total. The
log of every feed Jarvis sends is var/feeder.jsonl, and the daily count is
read from it, so a restart does not reset the day.

One portion is the least the feeder can drop: data point 3 takes whole
numbers from 1 to 36 and nothing sets the size of a portion (read from the
Tuya cloud on 2026-10-03). There is no half portion to ask for.

Every drop the feeder makes, scheduled meals included, is in
var/feeder_history.jsonl. See "Every drop" below.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta

from . import config, devmode

DEVICES_FILE = config.APP_DIR / "var" / "tuya" / "devices.json"
IP_FILE = config.APP_DIR / "var" / "tuya" / "feeder_ip"
LOG_FILE = config.APP_DIR / "var" / "feeder.jsonl"

NAME = "PFD-001 Pro(IPF-W100)"
FEED_DP = "3"
STATE_DP = "4"
BATTERY_DP = "10"
VERSION = 3.5
TIMEOUT = 5


def _int_env(name: str, default: int) -> int:
    try:
        return int(config.ENV.get(name, default))
    except (TypeError, ValueError):
        return default


# Per command and per day. Chris sets the daily number in .env once he says
# how much TJ eats; until then it stays low on purpose.
MAX_PER_FEED = _int_env("FEEDER_MAX_PORTIONS", 3)
DAILY_CAP = _int_env("FEEDER_DAILY_CAP", 6)

_lock = threading.Lock()


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _log() -> list[dict]:
    try:
        lines = LOG_FILE.read_text().splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _append(rec: dict) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def given_today() -> int:
    """Portions that went out today. A send the feeder never confirmed still
    counts: food may have fallen, and the cap has to err towards less."""
    day = _today()
    return sum(int(r.get("portions", 0)) for r in _log()
               if r.get("day") == day and r.get("sent"))


def _device():
    import tinytuya  # lazily, so a laptop without it can still run the suite
    devices = json.loads(DEVICES_FILE.read_text())
    d = next((x for x in devices if x.get("name") == NAME), devices[0])
    ip = config.ENV.get("FEEDER_IP", "").strip()
    if not ip:
        try:
            ip = IP_FILE.read_text().strip()
        except FileNotFoundError:
            ip = ""
    if not ip:
        found = tinytuya.find_device(dev_id=d["id"]) or {}
        ip = found.get("ip") or ""
        if not ip:
            raise RuntimeError("the feeder is not answering on the Wi-Fi")
        IP_FILE.parent.mkdir(parents=True, exist_ok=True)
        IP_FILE.write_text(ip)
    dev = tinytuya.Device(d["id"], ip, d["key"], version=VERSION)
    dev.set_socketTimeout(TIMEOUT)
    return dev


def _forget_ip() -> None:
    """The router may hand the feeder a new address. Forget the cached one
    so the next try looks for it again."""
    try:
        IP_FILE.unlink()
    except FileNotFoundError:
        pass


def _read(dev) -> dict:
    s = dev.status() or {}
    if "Error" in s:
        raise RuntimeError(s.get("Error"))
    return s.get("dps") or {}


def feed(portions: int = 1, by: str = "voice") -> dict:
    """Drop portions into TJ's bowl, inside the caps, and report what the
    feeder said back, not what was asked."""
    try:
        n = int(portions)
    except (TypeError, ValueError):
        n = 0
    if n < 1:
        return {"ok": False, "said": "How many portions?"}
    with _lock:
        today = given_today()
        if n > MAX_PER_FEED:
            return {"ok": False, "refused": "per_feed", "today": today,
                    "cap": DAILY_CAP, "max_per_feed": MAX_PER_FEED,
                    "said": f"I only drop up to {MAX_PER_FEED} at a time."}
        if today + n > DAILY_CAP:
            left = max(0, DAILY_CAP - today)
            return {"ok": False, "refused": "daily_cap", "today": today,
                    "cap": DAILY_CAP, "left": left,
                    "said": (f"TJ already had {today} today, the limit is "
                             f"{DAILY_CAP}." + (f" I can give {left} more."
                                                if left else ""))}
        rec = {"at": time.time(), "day": _today(), "portions": n, "by": by}
        if devmode.faking("feeder"):
            rec.update(sent=True, faked=True, state="done")
            _append(rec)
            return {"ok": True, "faked": True, "portions": n,
                    "today": today + n, "cap": DAILY_CAP,
                    "said": f"Fed TJ {n}."}
        try:
            dev = _device()
            # nowait: one send, then the reads below confirm it. Waiting for
            # the answer let tinytuya send "drop n" again on every 5 s
            # timeout, up to five more times, while the log counted one.
            # raw_sent is set by tinytuya only once a whole command went out.
            dev.raw_sent = None
            got = dev.set_value(int(FEED_DP), n, nowait=True)
            went = getattr(dev, "raw_sent", "unknown") is not None
            if not went:
                # tinytuya answers an unreachable feeder with an error, not
                # a raise. Before this an offline feeder read as fed, used
                # up the day's cap and kept its stale address.
                raise RuntimeError((got or {}).get("Error") if isinstance(got, dict)
                                   else "nothing reached the feeder")
        except Exception as e:
            _forget_ip()
            rec.update(sent=False, error=str(e))
            _append(rec)
            return {"ok": False, "error": str(e),
                    "said": "The feeder is not answering."}
        rec["sent"] = True
        state = None
        for _ in range(6):
            time.sleep(1)
            try:
                state = _read(dev).get(STATE_DP)
            except Exception:
                continue
            if state in ("feeding", "done"):
                break
        rec["state"] = state
        _append(rec)
        _history_is_old()
        confirmed = state in ("feeding", "done")
        return {"ok": True, "portions": n, "today": today + n,
                "cap": DAILY_CAP, "observed": state, "confirmed": confirmed,
                "said": (f"Fed TJ {n}." if confirmed else
                         f"Sent {n} to the feeder, but it did not confirm.")}


# --- The feeder's own schedule ----------------------------------------------
#
# Data point 1 is the meal plan, and the feeder runs it by itself, so TJ eats
# on time even on a day Jarvis is down. It is raw bytes, five per meal:
#   days (a bit per weekday), hour, minute, portions, on (1) or off (0).
# Read on 2026-10-01 as 7f 06 1e 06 01 | 7f 13 08 04 01: every day, 06:30,
# 6 portions, on; every day, 19:08, 4 portions, on.
#
# The weekday bit order is not proven yet. Bit 0 is taken as Monday, the
# usual Tuya order; 0x7f (every day) reads the same either way.
#
# The feeder never reports this data point to a local status read, only when
# it changes. So Jarvis keeps its own copy (var/feeder_schedule.json), writes
# the whole plan on every save, and checks the feeder's echo of the write.
# A change made in the Smart Life app is picked up from the Tuya cloud when
# TUYA_ACCESS_ID and TUYA_ACCESS_SECRET are in .env.

SCHEDULE_FILE = config.APP_DIR / "var" / "feeder_schedule.json"
PLAN_DP = "1"
MAX_MEALS = 10
MAX_MEAL_PORTIONS = 12
SCHEDULE_DAILY_MAX = _int_env("FEEDER_SCHEDULE_DAILY_MAX", 24)
EVERY_DAY = 0x7F


def decode_plan(raw: str) -> list[dict]:
    import base64
    b = base64.b64decode(raw or "")
    meals = []
    for i in range(0, len(b) - len(b) % 5, 5):
        days, hour, minute, portions, on = b[i:i + 5]
        meals.append({"time": f"{hour:02d}:{minute:02d}", "portions": portions,
                      "days": days & EVERY_DAY, "on": bool(on)})
    return meals


def encode_plan(meals: list[dict]) -> str:
    import base64
    out = bytearray()
    for m in meals:
        hour, minute = (int(x) for x in m["time"].split(":"))
        out += bytes([m["days"], hour, minute, m["portions"],
                      1 if m["on"] else 0])
    return base64.b64encode(bytes(out)).decode()


def check_plan(meals) -> tuple[list[dict], str | None]:
    """The plan as the feeder will store it, or the reason it is refused."""
    if not isinstance(meals, list):
        return [], "The schedule must be a list of meals."
    if len(meals) > MAX_MEALS:
        return [], f"The feeder holds up to {MAX_MEALS} meals."
    clean = []
    for m in meals:
        try:
            hour, minute = (int(x) for x in str(m.get("time", "")).split(":"))
            portions = int(m.get("portions"))
            days = int(m.get("days", EVERY_DAY))
        except (TypeError, ValueError, AttributeError):
            return [], "Each meal needs a time like 07:30 and a portion count."
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return [], f"{m.get('time')} is not a time of day."
        if not 1 <= portions <= MAX_MEAL_PORTIONS:
            return [], f"A meal is 1 to {MAX_MEAL_PORTIONS} portions."
        if not 1 <= days <= EVERY_DAY:
            return [], "Pick at least one day for each meal."
        clean.append({"time": f"{hour:02d}:{minute:02d}", "portions": portions,
                      "days": days, "on": bool(m.get("on", True))})
    clean.sort(key=lambda m: m["time"])
    total = sum(m["portions"] for m in clean if m["on"])
    if total > SCHEDULE_DAILY_MAX:
        return [], (f"That is {total} portions a day. The limit is "
                    f"{SCHEDULE_DAILY_MAX}.")
    return clean, None


def _cloud():
    """The Tuya cloud and the feeder's id there, or None without keys."""
    key_id = config.ENV.get("TUYA_ACCESS_ID", "").strip()
    secret = config.ENV.get("TUYA_ACCESS_SECRET", "").strip()
    if not key_id or not secret:
        return None
    import tinytuya
    devices = json.loads(DEVICES_FILE.read_text())
    d = next((x for x in devices if x.get("name") == NAME), devices[0])
    cloud = tinytuya.Cloud(apiRegion=config.ENV.get("TUYA_REGION", "us"),
                           apiKey=key_id, apiSecret=secret)
    return cloud, d["id"]


def _cloud_plan() -> str | None:
    """The meal plan as the Tuya cloud last saw it, or None without keys."""
    link = _cloud()
    if link is None:
        return None
    cloud, dev_id = link
    for item in (cloud.getstatus(dev_id) or {}).get("result") or []:
        if item.get("code") == "meal_plan":
            return item.get("value")
    return None


def _save_copy(meals: list[dict], raw: str, confirmed: bool, by: str) -> dict:
    rec = {"meals": meals, "raw": raw, "confirmed": confirmed,
           "saved_at": time.time(), "by": by}
    SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SCHEDULE_FILE.write_text(json.dumps(rec, indent=1))
    return rec


def schedule(refresh: bool = False) -> dict:
    """TJ's meals as the feeder holds them. With refresh, ask the cloud
    first, so a change made in the Smart Life app shows up here."""
    try:
        rec = json.loads(SCHEDULE_FILE.read_text())
    except (FileNotFoundError, ValueError):
        rec = None
    if (refresh or rec is None) and not devmode.faking("feeder"):
        try:
            raw = _cloud_plan()
        except Exception:
            raw = None
        if raw is not None and (rec is None or raw != rec.get("raw")):
            rec = _save_copy(decode_plan(raw), raw, True, "cloud")
    if rec is None:
        return {"known": False, "meals": [], "daily_total": 0}
    meals = rec.get("meals") or []
    return {"known": True, "meals": meals, "confirmed": rec.get("confirmed"),
            "daily_total": sum(m["portions"] for m in meals if m.get("on")),
            "max_meals": MAX_MEALS, "max_portions": MAX_MEAL_PORTIONS}


def set_schedule(meals, by: str = "app") -> dict:
    """Write the whole plan to the feeder and report its echo."""
    clean, why = check_plan(meals)
    if why:
        return {"ok": False, "said": why}
    raw = encode_plan(clean)
    with _lock:
        if devmode.faking("feeder"):
            _save_copy(clean, raw, True, by)
            return dict(schedule(), ok=True, faked=True, said="Schedule saved.")
        try:
            reply = _device().set_value(int(PLAN_DP), raw) or {}
        except Exception as e:
            _forget_ip()
            return {"ok": False, "error": str(e),
                    "said": "The feeder is not answering. Nothing changed."}
        echoed = (reply.get("dps") or {}).get(PLAN_DP)
        confirmed = echoed == raw
        _save_copy(clean, raw, confirmed, by)
        return dict(schedule(), ok=True, confirmed=confirmed,
                    said=("Schedule saved on the feeder." if confirmed else
                          "Sent the schedule, but the feeder did not confirm it."))


# --- Every drop, whoever asked for it ----------------------------------------
#
# The feeder reports each drop on data point 14: the portions that fell. A
# scheduled meal, the button on the feeder, the Smart Life app and Jarvis all
# end in that one report. A local status read never shows it, but the Tuya
# cloud keeps every report for seven days. So Jarvis reads the cloud and
# copies each drop into var/feeder_history.jsonl, which keeps it for good.
#
# Read on 2026-10-03, a scheduled meal looks like this in the cloud:
#   06:30:01 feed_state feeding | 06:30:24 feed_report 3 | feed_state done
# The time shown is the "feeding" line, when the food starts to fall.
#
# Who asked is worked out here, because the feeder does not say: a feed in
# Jarvis's own log (var/feeder.jsonl) just before the drop, then a meal of
# the plan at that minute, and otherwise the feeder's button or the app.

HISTORY_FILE = config.APP_DIR / "var" / "feeder_history.jsonl"
CLOUD_KEEPS_DAYS = 7
HISTORY_DAYS = 30
HISTORY_FRESH_S = 60       # ask the cloud at most this often, unless told to
OVERLAP_S = 600            # re-read this much, so a drop keeps its start line
START_WINDOW_S = 300       # "feeding" to the report, for the largest meal
OWN_WINDOW_S = (-15, 120)  # Jarvis's send to the drop
MEAL_WINDOW_S = 120        # the feeder's clock against the plan

_history_lock = threading.Lock()
_history_read_at = 0.0


def _history_is_old() -> None:
    global _history_read_at
    _history_read_at = 0.0


def _stored() -> list[dict]:
    try:
        lines = HISTORY_FILE.read_text().splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _who(at: float, own: list[dict], times: set[str]) -> str:
    for r in own:
        if OWN_WINDOW_S[0] <= at - r.get("at", 0) <= OWN_WINDOW_S[1]:
            return r.get("by") or "jarvis"
    t = datetime.fromtimestamp(at)
    now = t.hour * 3600 + t.minute * 60 + t.second
    for meal in times:
        hour, minute = (int(x) for x in meal.split(":"))
        gap = abs(now - (hour * 3600 + minute * 60))
        if min(gap, 86400 - gap) <= MEAL_WINDOW_S:
            return "schedule"
    return "manual"


def read_drops(events: list[dict], own: list[dict],
               meals: list[dict]) -> list[dict]:
    """The cloud's log lines as one record per drop, oldest first."""
    events = sorted(events, key=lambda e: e.get("event_time", 0))
    times = {m["time"] for m in meals}
    for e in events:
        if e.get("code") == "meal_plan":
            try:
                times |= {m["time"] for m in decode_plan(e.get("value"))}
            except ValueError:
                continue
    out, started = [], None
    for e in events:
        code, value = e.get("code"), e.get("value")
        at = e.get("event_time", 0) / 1000
        if code == "feed_state" and value == "feeding":
            started = at
        elif code == "feed_report":
            try:
                portions = int(value)
            except (TypeError, ValueError):
                continue
            if started is None or not 0 <= at - started <= START_WINDOW_S:
                started = at
            out.append({"id": e["event_time"], "at": started,
                        "day": datetime.fromtimestamp(started).strftime(
                            "%Y-%m-%d"),
                        "portions": portions,
                        "by": _who(started, own, times)})
            started = None
    return out


def _cloud_events(since: float) -> list[dict] | None:
    """The feeder's reports since then, or None without keys."""
    link = _cloud()
    if link is None:
        return None
    cloud, dev_id = link
    reply = cloud.getdevicelog(dev_id, start=since, end=time.time(),
                               evtype="7", size=100, max_fetches=20) or {}
    if not reply.get("success"):
        raise RuntimeError(reply.get("Payload") or reply.get("msg")
                           or reply.get("Error") or "the cloud did not answer")
    return (reply.get("result") or {}).get("logs") or []


def _sync_history(force: bool = False) -> bool:
    """Copy new drops from the cloud into the file. False without keys."""
    global _history_read_at
    with _history_lock:
        if not force and time.time() - _history_read_at < HISTORY_FRESH_S:
            return True
        # A cloud that fails is not asked again on every status read.
        _history_read_at = time.time()
        stored = _stored()
        oldest = time.time() - CLOUD_KEEPS_DAYS * 86400
        since = max([oldest] + [r["id"] / 1000 - OVERLAP_S for r in stored[-1:]])
        events = _cloud_events(since)
        if events is None:
            return False
        own = [r for r in _log() if r.get("sent")]
        have = {r.get("id") for r in stored}
        new = [d for d in read_drops(events, own, schedule()["meals"])
               if d["id"] not in have]
        if new:
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with HISTORY_FILE.open("a") as f:
                for d in new:
                    f.write(json.dumps(d) + "\n")
        return True


def _own_drops() -> list[dict]:
    """Jarvis's own feeds in the shape of a drop, for a room with no cloud."""
    return [{"id": int(r["at"] * 1000), "at": r["at"], "day": r.get("day"),
             "portions": int(r.get("portions", 0)),
             "by": r.get("by") or "jarvis"}
            for r in _log() if r.get("sent") and r.get("at")]


def _drops(refresh: bool = False) -> tuple[list[dict], bool, str | None]:
    """Every known drop, oldest first; whether the feeder's own reports are
    behind it; and why the cloud did not answer, if it did not."""
    if devmode.faking("feeder"):
        drops = _stored() + _own_drops()
        return sorted(drops, key=lambda d: d["at"]), True, None
    error = None
    try:
        synced = _sync_history(force=refresh)
    except Exception as e:
        synced, error = False, str(e)
    stored = _stored()
    if stored or synced:
        return stored, True, error
    return _own_drops(), False, error


def _minute(at: float) -> str:
    """To the nearest minute: the 19:08 meal starts at 19:07:58 by the
    feeder's clock, and it must not read as 19:07."""
    return datetime.fromtimestamp(round(at / 60) * 60).isoformat(
        timespec="minutes")


def history(days: int = HISTORY_DAYS, refresh: bool = False) -> dict:
    """Every drop of the last days, newest first, a day at a time."""
    try:
        days = max(1, min(int(days), 365))
    except (TypeError, ValueError):
        days = HISTORY_DAYS
    drops, complete, error = _drops(refresh)
    first = datetime.fromtimestamp(time.time() - (days - 1) * 86400).strftime(
        "%Y-%m-%d")
    by_day: dict[str, list[dict]] = {}
    for d in drops:
        if d.get("day", "") >= first:
            by_day.setdefault(d["day"], []).append(d)
    out = {"complete": complete, "today": _today(), "days": [
        {"day": day, "portions": sum(d["portions"] for d in feeds),
         "feeds": [{"at": _minute(d["at"]),
                    "portions": d["portions"], "by": d["by"]}
                   for d in sorted(feeds, key=lambda d: -d["at"])]}
        for day, feeds in sorted(by_day.items(), reverse=True)]}
    if error:
        out["error"] = error
    return out


def _today_from_history() -> dict:
    """For status: all the food that fell today, not only Jarvis's share."""
    drops, complete, _ = _drops()
    if not complete:
        return {}
    today = [d for d in drops if d.get("day") == _today()]
    last = drops[-1] if drops else None
    late = missed(schedule()["meals"], drops)
    return {"dropped_today": sum(d["portions"] for d in today),
            "last_drop": ({"at": _minute(last["at"]),
                           "portions": last["portions"], "by": last["by"]}
                          if last else None),
            # A meal that did not drop, for the red line on the TJ tab.
            "missed": ({"time": late["time"], "at": _minute(late["due"])} if late else None)}


# A meal that should have dropped and did not (the audit of 2026-10-25: no
# meal on record from 21 Oct 18:49 for four days, and nothing said so).
MISSED_AFTER_S = 15 * 60          # a meal this late counts as missed
DROP_WINDOW_S = (-5 * 60, 60 * 60)  # a drop this near the meal time is that meal


def missed(meals: list[dict], drops: list[dict], now: float | None = None) -> dict | None:
    """The newest meal of the last day that did not drop, with no drop at
    all since: {"time": "06:30", "due": epoch, "portions": n}. None when
    every meal that was due dropped, or a later one did (TJ ate).
    `meals` are the plan's (bit 0 of `days` is Monday); `drops` the record."""
    now = time.time() if now is None else now
    found = None
    today = datetime.fromtimestamp(now)
    for m in meals:
        if not m.get("on"):
            continue
        try:
            hour, minute = (int(x) for x in str(m["time"]).split(":"))
        except (KeyError, ValueError):
            continue
        for back in (0, 1):
            day = today - timedelta(days=back)
            if not int(m.get("days") or 0) & (1 << day.weekday()):
                continue
            due = day.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()
            if due + MISSED_AFTER_S > now or now - due > 86400:
                continue
            if any(d.get("at", 0) - due >= DROP_WINDOW_S[0] for d in drops):
                continue        # that meal, or a later one, dropped
            if found is None or due > found["due"]:
                found = {"time": f"{hour:02d}:{minute:02d}", "due": due,
                         "portions": m.get("portions")}
    return found


def watch() -> dict:
    """Copy the drop record from the cloud now, and say whether a meal was
    missed. The server runs it on a clock (server.py _feeder_watch), so the
    record and the warning do not wait for someone to open the TJ tab."""
    out: dict = {"at": time.time()}
    try:
        synced = _sync_history(force=True)
    except Exception as e:
        synced, out["error"] = False, str(e)[:200]
    drops = _stored()
    out["synced"] = bool(synced)
    out["last_drop"] = drops[-1]["at"] if drops else None
    # Only a record just copied can say a meal is missing.
    out["missed"] = missed(schedule()["meals"], drops) if synced else None
    return out


def status() -> dict:
    """What the feeder and the log say right now."""
    log = _log()
    last = next((r for r in reversed(log) if r.get("sent")), None)
    out = {"today": given_today(), "cap": DAILY_CAP,
           "max_per_feed": MAX_PER_FEED,
           "last_fed": (datetime.fromtimestamp(last["at"]).isoformat(
               timespec="minutes") if last else None),
           "last_portions": last.get("portions") if last else None,
           "schedule": [m for m in schedule()["meals"] if m.get("on")]}
    out.update(_today_from_history())
    if devmode.faking("feeder"):
        return dict(out, faked=True, online=True, state="standby")
    try:
        dps = _read(_device())
        out.update(online=True, state=dps.get(STATE_DP),
                   battery=dps.get(BATTERY_DP))
    except Exception as e:
        _forget_ip()
        out.update(online=False, error=str(e))
    return out
