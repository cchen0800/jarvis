"""Named room scenes. A scene is a per-light look, applied together.

A scene can also take over the TV: "stage" pushes a stage kind to the kiosk
page, "tv_brightness" moves the panel backlight, and "tv": "standby" drops the
TV into standby. Leaving such a scene puts the stage and the backlight back,
but never wakes the TV: that stays Chris's call.
"""
from __future__ import annotations

import json
import time
import urllib.request

from . import config, firetv, lights

# Values are matched loosely against light names, so "*" means every light.
SCENES: dict[str, dict] = {
    "deep_work": {
        "desc": "bright neutral light for focus",
        "lights": {"*": {"on": True, "brightness": 85, "color_temp": 5000}},
    },
    "trading": {
        "desc": "cool blue-white, alert but not harsh",
        "lights": {"*": {"on": True, "brightness": 70, "color": "coolwhite"}},
    },
    "wind_down": {
        "desc": "low warm light for the end of the day",
        "lights": {"*": {"on": True, "brightness": 22, "color_temp": 2200}},
    },
    "movie": {
        "desc": "backlight only, everything else off",
        "lights": {"RGBIC TV Backlight": {"on": True, "brightness": 30, "color": "6020ff"},
                   "*": {"on": False}},
    },
    "workout": {
        "desc": "bright and cold, high energy",
        "lights": {"*": {"on": True, "brightness": 100, "color_temp": 6000}},
    },
    "evening": {
        "desc": "warm and easy, the day winding out",
        "lights": {"*": {"on": True, "brightness": 55, "color_temp": 2700}},
    },
    "sleep": {
        "desc": "everything off",
        "lights": {"*": {"on": False}},
    },
    "night": {
        "desc": "lights off, TV in standby over a black screen",
        "lights": {"*": {"on": False}},
        "stage": "black",
        "tv": "standby",
        "tv_brightness": firetv.BRIGHT_MIN,
    },
}


def _stage(kind: str, wake: bool = True) -> dict:
    """Push a stage kind to the running server, which owns the stage state.
    wake=False leaves a sleeping TV asleep: the frame is still repainted, so
    that is what shows when the TV comes back."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}/tv/show",
        data=json.dumps({"kind": kind, "wake": wake}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.ENV.get('HOMECTL_TOKEN', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def _tv_part(name: str, st: dict) -> dict:
    """Apply the TV half of a scene. The TV is never a reason for a scene to
    fail, so every step here swallows its own error."""
    spec, prev = SCENES[name], SCENES.get(st.get("scene") or "", {})
    out: dict = {}
    want = spec.get("tv_brightness")
    try:
        if want is not None:
            if "tv_brightness_saved" not in st:
                st["tv_brightness_saved"] = firetv.brightness()["brightness"]
            out["brightness"] = firetv.brightness(want)
        elif "tv_brightness_saved" in st:
            out["brightness"] = firetv.brightness(st.pop("tv_brightness_saved"))
    except Exception as e:
        out["brightness"] = {"ok": False, "error": str(e)}
    standby = spec.get("tv") == "standby"
    try:
        if spec.get("stage"):
            # Paint the frame before the TV sleeps, and never wake it to do so.
            out["stage"] = _stage(spec["stage"], wake=not standby)
        elif prev.get("stage"):
            out["stage"] = _stage("clear")
    except Exception as e:
        out["stage"] = {"ok": False, "error": str(e)}
    try:
        if standby:
            out["power"] = firetv.power(False)
    except Exception as e:
        out["power"] = {"ok": False, "error": str(e)}
    return out


def list_scenes() -> list[dict]:
    return [{"name": k, "desc": v["desc"]} for k, v in SCENES.items()]


def apply_scene(name: str) -> dict:
    if name not in SCENES:
        raise ValueError(f"Unknown scene {name!r}. Known: {', '.join(SCENES)}")
    spec = SCENES[name]["lights"]
    inv = lights.inventory()
    results = []
    for light in inv:
        # A light-specific entry wins over the "*" default.
        settings = next((v for k, v in spec.items() if k != "*" and k.lower() in light["name"].lower()),
                        spec.get("*"))
        if settings is None:
            continue
        results.append(lights.apply(light, **settings))
    st = config.read_state()
    tv = _tv_part(name, st)          # reads the scene we are leaving, so run it first
    st["scene"] = name
    st["last_manual_at"] = time.time()
    config.write_state(st)
    return {"ok": all(r["ok"] for r in results), "scene": name,
            "desc": SCENES[name]["desc"], "results": results, "tv": tv}


def current() -> str | None:
    return config.read_state().get("scene")
