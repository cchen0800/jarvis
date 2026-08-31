"""Govee cloud API. Capped at 10,000 calls a day, so every call is counted."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import config

BASE = "https://developer-api.govee.com/v1"


def _budget_check_and_count() -> None:
    """Track daily spend so ambient features can't silently exhaust the quota."""
    today = date.today().isoformat()

    def count(state: dict) -> None:
        usage = state.get("cloud_usage", {})
        if usage.get("date") != today:
            usage = {"date": today, "count": 0}
        limit = config.CLOUD_DAILY_BUDGET - config.CLOUD_RESERVE
        if usage["count"] >= limit:
            raise RuntimeError(
                f"Govee cloud budget spent for today ({usage['count']}/{limit}). "
                "Enable LAN Control in the Govee app for unlimited local control."
            )
        usage["count"] += 1
        state["cloud_usage"] = usage

    # The check and increment are one transaction. Two daemons arriving on the
    # same remaining call must never both spend it.
    config.mutate_state(count)


def usage_today() -> dict:
    state = config.read_state()
    usage = state.get("cloud_usage", {})
    if usage.get("date") != date.today().isoformat():
        usage = {"date": date.today().isoformat(), "count": 0}
    usage["limit"] = config.CLOUD_DAILY_BUDGET - config.CLOUD_RESERVE
    usage["remaining"] = max(0, usage["limit"] - usage["count"])
    return usage


def call(path: str, method: str = "GET", body: dict | None = None) -> dict:
    _budget_check_and_count()
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, method=method)
    req.add_header("Govee-API-Key", config.api_key())
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        try:
            return json.loads(detail)
        except ValueError:
            return {"error": f"HTTP {e.code}", "message": detail[:300]}


def devices(refresh: bool = False) -> list[dict]:
    """Device inventory, cached for an hour."""
    cache = config.CACHE_FILE
    if not refresh and cache.exists():
        try:
            blob = json.loads(cache.read_text())
            if time.time() - blob.get("fetched", 0) < 3600:
                return blob["devices"]
        except (ValueError, KeyError):
            pass
    res = call("/devices")
    found = res.get("data", {}).get("devices", [])
    if found:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"fetched": time.time(), "devices": found}))
    return found


def state(device: str, model: str) -> dict:
    q = urllib.parse.urlencode({"device": device, "model": model})
    return call(f"/devices/state?{q}")


def control(device: str, model: str, name: str, value) -> dict:
    return call("/devices/control", "PUT",
                {"device": device, "model": model, "cmd": {"name": name, "value": value}})
