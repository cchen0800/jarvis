"""Named room scenes. A scene is a per-light look, applied together.

A scene can also take over the TV: "stage" pushes a stage kind to the kiosk
page, and "tv_brightness" moves the panel backlight. Leaving such a scene
puts both back.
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
        "desc": "lights off, TV on but black and at its dimmest",
        "lights": {"*": {"on": False}},
        "stage": "black",
        "tv_brightness": firetv.BRIGHT_MIN,
    },
}


def _stage(kind: str) -> dict:
    """Push a stage kind to the running server, which owns the stage state."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}/tv/show",
        data=json.dumps({"kind": kind}).encode(),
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
    try:
        if spec.get("stage"):
            out["stage"] = _stage(spec["stage"])
        elif prev.get("stage"):
            out["stage"] = _stage("clear")
    except Exception as e:
        out["stage"] = {"ok": False, "error": str(e)}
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
