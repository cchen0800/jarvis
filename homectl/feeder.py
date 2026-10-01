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


def status() -> dict:
    """What the feeder and the log say right now."""
    log = _log()
    last = next((r for r in reversed(log) if r.get("sent")), None)
    out = {"today": given_today(), "cap": DAILY_CAP,
           "max_per_feed": MAX_PER_FEED,
           "last_fed": (datetime.fromtimestamp(last["at"]).isoformat(
               timespec="minutes") if last else None),
           "last_portions": last.get("portions") if last else None}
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
