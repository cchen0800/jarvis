"""Named room scenes. A scene is a per-light look, applied together."""
from __future__ import annotations

from . import config, lights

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
    "sleep": {
        "desc": "everything off",
        "lights": {"*": {"on": False}},
    },
}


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
    st["scene"] = name
    config.write_state(st)
    return {"ok": all(r["ok"] for r in results), "scene": name,
            "desc": SCENES[name]["desc"], "results": results}


def current() -> str | None:
    return config.read_state().get("scene")
