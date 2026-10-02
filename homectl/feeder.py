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
log of every feed is var/feeder.jsonl, and the daily count is read from it,
so a restart does not reset the day.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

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
            dev.set_value(int(FEED_DP), n)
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


def _cloud_plan() -> str | None:
    """The meal plan as the Tuya cloud last saw it, or None without keys."""
    key_id = config.ENV.get("TUYA_ACCESS_ID", "").strip()
    secret = config.ENV.get("TUYA_ACCESS_SECRET", "").strip()
    if not key_id or not secret:
        return None
    import tinytuya
    devices = json.loads(DEVICES_FILE.read_text())
    d = next((x for x in devices if x.get("name") == NAME), devices[0])
    cloud = tinytuya.Cloud(apiRegion=config.ENV.get("TUYA_REGION", "us"),
                           apiKey=key_id, apiSecret=secret)
    for item in (cloud.getstatus(d["id"]) or {}).get("result") or []:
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
