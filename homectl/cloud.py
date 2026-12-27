"""Govee cloud API. Capped at 10,000 calls a day, so every call is counted."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import config

BASE = "https://developer-api.govee.com/v1"
_RATE_LOCK = threading.Lock()
_RATE_LOG: dict[str, list[float]] = {}
_PER_DEVICE_PER_MIN = 10


def _rate_allow(device: str | None) -> bool:
    """Guard Govee's 10 req/min per-device limit so bursts do not trigger 429 bans."""
    if not device:
        return True
    key = str(device).upper()
    now = time.monotonic()
    with _RATE_LOCK:
        hits = [t for t in _RATE_LOG.get(key, ()) if now - t < 60.0]
        if len(hits) >= _PER_DEVICE_PER_MIN:
            _RATE_LOG[key] = hits
            return False
        hits.append(now)
        _RATE_LOG[key] = hits
    return True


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
    dev = body.get("device") if isinstance(body, dict) else None
    if dev and not _rate_allow(dev):
        return {"error": "rate_limit", "message": "Govee per-device limit (10/min) reached."}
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
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {"error": f"{type(e).__name__}", "message": str(e)[:300]}


# Govee's newer API: segments, scenes, and the models the old API does not
# list. Same key, same daily budget.
V2 = "https://openapi.api.govee.com/router/api/v1"


def _call_v2(path: str, body: dict | None) -> dict:
    """POST a body, or GET when there is none."""
    payload = body.get("payload") if isinstance(body, dict) else None
    dev = payload.get("device") if isinstance(payload, dict) else None
    if dev and not _rate_allow(dev):
        return {"error": "rate_limit", "message": "Govee per-device limit (10/min) reached."}
    _budget_check_and_count()
    req = urllib.request.Request(f"{V2}{path}",
                                 data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST")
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
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {"error": f"{type(e).__name__}", "message": str(e)[:300]}


def segment_colours(device: str, model: str,
                    colours: dict[int, tuple[int, int, int]]) -> list[dict]:
    """Paint segments through the cloud. One call per distinct colour, so a
    picture with twelve different colours costs twelve calls. Too slow to
    animate (a second each); fine for a still calibration picture."""
    by_colour: dict[tuple[int, int, int], list[int]] = {}
    for seg, rgb in sorted(colours.items()):
        by_colour.setdefault(tuple(int(c) for c in rgb), []).append(int(seg))
    out = []
    for (r, g, b), segs in by_colour.items():
        out.append(_call_v2("/device/control", {
            "requestId": f"strip-{segs[0]}-{int(time.time() * 1000)}",
            "payload": {"sku": model, "device": device, "capability": {
                "type": "devices.capabilities.segment_color_setting",
                "instance": "segmentedColorRgb",
                "value": {"segment": segs, "rgb": (r << 16) | (g << 8) | b}}}}))
    return out


# When the old list last failed to come back, and how long the saved list
# then stands before Govee is asked again. Each ask is a counted call, and a
# room read asks about ten times.
LIST_RETRY_S = 300.0
_list_failed_at = 0.0


def _failed_list(failed: bool = True) -> None:
    global _list_failed_at
    _list_failed_at = time.time() if failed else 0.0


def devices(refresh: bool = False) -> list[dict]:
    """Device inventory, cached for an hour. The cache holds what Govee said;
    what comes back is Jarvis's reading of it (config.own_devices).

    Govee has two lists. The old one is the one every light here was read
    from. A newer model (the H600B bulbs in the living room lamps) is only on
    the newer list, so its lights are added from there, in the old list's
    shape and marked "newer"."""
    cache = config.CACHE_FILE
    kept: dict = {}
    if cache.exists():
        try:
            kept = json.loads(cache.read_text())
            # A cache from before the newer list was read has no "newer"
            # key. It is read again, or the lamps wait an hour to appear.
            if (not refresh and "newer" in kept
                    and time.time() - kept.get("fetched", 0) < 3600):
                _note_newer(kept.get("newer") or [])
                return config.own_devices(kept["devices"] + (kept.get("newer") or []))
        except (ValueError, KeyError, TypeError):
            kept = {}
    # The old list did not answer lately: the saved one stands, and Govee is
    # not asked again on every read while it is away.
    if (not refresh and kept.get("devices")
            and time.time() - _list_failed_at < LIST_RETRY_S):
        _note_newer(kept.get("newer") or [])
        return config.own_devices(kept["devices"] + (kept.get("newer") or []))
    try:
        res = call("/devices")
        found = (res.get("data") or {}).get("devices") or []
    except Exception as e:      # no internet, a timeout, the day's budget spent
        res, found = {"error": f"{type(e).__name__}: {e}"}, []
    if not found and kept.get("devices"):
        # No list came back. The lights did not leave the room: keep the ones
        # Govee gave last time. Before this an outage past the hour's cache
        # raised here, and every light failed, the LAN and Matter ones too.
        _failed_list()
        _note_newer(kept.get("newer") or [])
        return config.own_devices(kept["devices"] + (kept.get("newer") or []))
    try:
        newer = _newer_lights({str(d.get("device", "")).upper() for d in found})
    except Exception:
        newer = None
    if newer is None:
        # The newer list did not answer. Keep the lights it gave last time:
        # a bulb must not leave the room because of one failed call.
        newer = kept.get("newer") or []
    if found:
        _failed_list(False)
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps({"fetched": time.time(), "devices": found, "newer": newer}))
        tmp.replace(cache)
    _note_newer(newer)
    return config.own_devices(found + newer)


# Which lights only the newer API knows: device id (upper case) -> model.
_newer: dict[str, str] = {}
_newer_read = False
_newer_lock = threading.Lock()


def _note_newer(rows: list[dict]) -> None:
    global _newer, _newer_read
    fresh = {str(r.get("device", "")).upper(): r.get("model", "") for r in rows}
    with _newer_lock:
        _newer = fresh
        _newer_read = True


def is_newer(device: str) -> bool:
    """True for a light that only Govee's newer API can reach."""
    global _newer_read
    with _newer_lock:
        read = _newer_read
    if not read:
        try:
            _note_newer(json.loads(config.CACHE_FILE.read_text()).get("newer") or [])
        except (OSError, ValueError, AttributeError):
            with _newer_lock:
                _newer_read = True
    with _newer_lock:
        return str(device).upper() in _newer


def _newer_lights(known: set[str]) -> list[dict] | None:
    """The lights on the newer list that the old list lacks, or None when
    the newer list did not answer."""
    res = _call_v2("/user/devices", None)
    rows = res.get("data")
    if not isinstance(rows, list):
        return None
    out = []
    for row in rows:
        device = str(row.get("device", ""))
        if row.get("type") != "devices.types.light" or device.upper() in known:
            continue
        can = {c.get("instance") for c in row.get("capabilities") or []}
        out.append({"device": device, "model": row.get("sku", ""),
                    "deviceName": row.get("deviceName", ""),
                    "controllable": True, "retrievable": True, "newer": True,
                    "supportCmds": [cmd for cmd, need in _OLD_WORDS if need in can]})
    return out


# The old API's word for a command, and the newer API's name for the same.
_OLD_WORDS = (("turn", "powerSwitch"), ("brightness", "brightness"),
              ("color", "colorRgb"), ("colorTem", "colorTemperatureK"))
_NEWER_KINDS = {"powerSwitch": "devices.capabilities.on_off",
                "brightness": "devices.capabilities.range",
                "colorRgb": "devices.capabilities.color_setting",
                "colorTemperatureK": "devices.capabilities.color_setting",
                "lightScene": "devices.capabilities.dynamic_scene"}


def _newer_control(device: str, model: str, instance: str, value) -> dict:
    """One command through the newer API, answered the way the old API
    answers: {"code": 200, "message": "Success"} or the reason it failed."""
    res = _call_v2("/device/control", {
        "requestId": f"{instance}-{int(time.time() * 1000)}",
        "payload": {"sku": model, "device": device, "capability": {
            "type": _NEWER_KINDS[instance], "instance": instance, "value": value}}})
    if res.get("code") == 200:
        return {"code": 200, "message": "Success"}
    return {"code": res.get("code") or res.get("status") or 0,
            "message": res.get("msg") or res.get("message") or "failed"}


def _newer_state(device: str, model: str) -> dict:
    res = _call_v2("/device/state", {"requestId": f"state-{int(time.time() * 1000)}",
                                     "payload": {"sku": model, "device": device}})
    caps = (res.get("payload") or {}).get("capabilities")
    if res.get("code") != 200 or not isinstance(caps, list):
        return {"code": res.get("code") or res.get("status") or 0,
                "message": res.get("msg") or res.get("message") or "unreachable"}
    got = {c.get("instance"): (c.get("state") or {}).get("value") for c in caps}
    props: list[dict] = [{"online": bool(got.get("online"))},
                         {"powerState": "on" if got.get("powerSwitch") == 1 else "off"}]
    if isinstance(got.get("brightness"), int):
        props.append({"brightness": got["brightness"]})
    kelvin, rgb = got.get("colorTemperatureK"), got.get("colorRgb")
    if isinstance(kelvin, int) and kelvin > 0:
        props.append({"colorTemInKelvin": kelvin})
    elif isinstance(rgb, int):
        props.append({"color": {"r": (rgb >> 16) & 255, "g": (rgb >> 8) & 255, "b": rgb & 255}})
    return {"code": 200, "message": "Success",
            "data": {"device": device, "model": model, "properties": props}}


def state(device: str, model: str) -> dict:
    if is_newer(device):
        return _newer_state(device, model)
    q = urllib.parse.urlencode({"device": device, "model": model})
    return call(f"/devices/state?{q}")


def control(device: str, model: str, name: str, value) -> dict:
    if is_newer(device):
        if name == "turn":
            return _newer_control(device, model, "powerSwitch", 1 if value == "on" else 0)
        if name == "brightness":
            return _newer_control(device, model, "brightness", int(value))
        if name == "color":
            return _newer_control(device, model, "colorRgb",
                                  (int(value["r"]) << 16) | (int(value["g"]) << 8) | int(value["b"]))
        if name == "colorTem":
            return _newer_control(device, model, "colorTemperatureK", int(value))
        return {"code": 400, "message": f"{name} is not a command for this light"}
    return call("/devices/control", "PUT",
                {"device": device, "model": model, "cmd": {"name": name, "value": value}})


# A light's own moving scenes ("Aurora", "Fire"): the bulb plays one by
# itself after a single call. Every Govee light has them on the newer API,
# also a light that is on the old list. The list is the same for every light
# of one model, so it is read once a week for each model.
SCENES_FILE = config.APP_DIR / "var" / "scenes.cache.json"
SCENES_KEEP_S = 7 * 86400
_scenes: dict[str, dict] = {}


def scenes(device: str, model: str) -> dict[str, dict]:
    """{scene name in lower case: the value that starts it} for this model.
    Empty when Govee did not answer or the model has none."""
    if model in _scenes:
        return _scenes[model]
    try:
        kept = json.loads(SCENES_FILE.read_text())
    except (OSError, ValueError):
        kept = {}
    row = kept.get(model) if isinstance(kept, dict) else None
    if isinstance(row, dict) and time.time() - row.get("at", 0) < SCENES_KEEP_S:
        _scenes[model] = row.get("scenes") or {}
        return _scenes[model]
    res = _call_v2("/device/scenes", {"requestId": f"scenes-{int(time.time() * 1000)}",
                                      "payload": {"sku": model, "device": device}})
    if res.get("code") != 200:
        return {}               # no answer: ask again next time
    found: dict[str, dict] = {}
    for cap in (res.get("payload") or {}).get("capabilities") or []:
        if cap.get("instance") != "lightScene":
            continue
        for option in (cap.get("parameters") or {}).get("options") or []:
            if option.get("name") and option.get("value") is not None:
                found[str(option["name"]).lower()] = option["value"]
    _scenes[model] = found
    try:
        kept = kept if isinstance(kept, dict) else {}
        kept[model] = {"at": time.time(), "scenes": found}
        SCENES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SCENES_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(kept))
        tmp.replace(SCENES_FILE)
    except OSError:
        pass
    return found


def scene(device: str, model: str, name: str) -> dict:
    """Start one of the light's own moving scenes by its name."""
    value = scenes(device, model).get(str(name).lower())
    if value is None:
        return {"code": 404, "message": f"this light has no scene named {name}"}
    return _newer_control(device, model, "lightScene", value)
