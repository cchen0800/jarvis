"""User-owned room presets: what the lights look like, saved by name.

A preset is one named look: a setting per light, and optionally what the TV
does. The phone panel writes them, voice applies them, and the agent chooses
between them by reading `desc`. This file is the source of truth. The SCENES
in scenes.py only seed it the first time, after which Chris owns every one.

Lives in var/presets.json, which is outside git, so a deploy never overwrites
a preset Chris made from his phone.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request

from . import config, firetv, lights

STORE = config.APP_DIR / "var" / "presets.json"
FIELDS = ("on", "brightness", "color", "color_temp")
MIN_KELVIN, MAX_KELVIN = 2000, 9000


# ------------------------------------------------------------------ helpers

def slug(text: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")
    if not out:
        raise ValueError("A preset needs a name with letters or digits in it.")
    return out[:40]


def _clean_entry(entry: dict) -> dict:
    """One light's half of a preset, normalised and clamped."""
    if not isinstance(entry, dict):
        raise ValueError("Each light needs an object of settings.")
    out: dict = {}
    if "on" in entry:
        out["on"] = bool(entry["on"])
    if entry.get("brightness") is not None:
        out["brightness"] = max(1, min(100, int(entry["brightness"])))
    if entry.get("color"):
        r, g, b = lights.parse_colour(entry["color"])
        out["color"] = f"{r:02x}{g:02x}{b:02x}"
    if entry.get("color_temp") is not None:
        out["color_temp"] = max(MIN_KELVIN, min(MAX_KELVIN, int(entry["color_temp"])))
    # A light shows a colour or a white temperature, never both.
    if "color" in out and "color_temp" in out:
        out.pop("color_temp")
    if out.get("on") is False:
        return {"on": False}
    if not out:
        raise ValueError("A light entry cannot be empty.")
    return out


def _clean_tv(tv) -> dict:
    if not tv:
        return {}
    out: dict = {}
    if tv.get("stage"):
        out["stage"] = str(tv["stage"]).strip().lower()[:20]
    if tv.get("brightness") is not None:
        # The panel scale is 10-255 (firetv clamps it), not a 0-100 percentage.
        out["brightness"] = max(0, min(255, int(tv["brightness"])))
    if tv.get("standby"):
        out["standby"] = True
    return out


def clean(preset: dict) -> dict:
    """Validate anything arriving from the phone before it reaches the store."""
    name = slug(preset.get("name") or preset.get("label") or "")
    body = preset.get("lights") or {}
    if not isinstance(body, dict) or not body:
        raise ValueError("A preset needs at least one light.")
    return {
        "name": name,
        "label": (str(preset.get("label") or name.replace("_", " ")).strip())[:40],
        "desc": (str(preset.get("desc") or "").strip())[:160],
        "lights": {str(k)[:60]: _clean_entry(v) for k, v in body.items()},
        "tv": _clean_tv(preset.get("tv")),
        "builtin": bool(preset.get("builtin")),
        "updated_at": time.time(),
    }


# -------------------------------------------------------------------- store

def _read() -> dict:
    try:
        data = json.loads(STORE.read_text())
        if isinstance(data.get("presets"), list):
            return data
    except Exception:
        pass
    return {"version": 1, "presets": []}


def _write(data: dict) -> dict:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(STORE)
    return data


def seed(force: bool = False) -> list[dict]:
    """First run: turn the hardcoded scenes into editable presets."""
    data = _read()
    if data["presets"] and not force:
        return data["presets"]
    from . import scenes
    seeded = []
    for name, spec in scenes.SCENES.items():
        tv = {}
        if spec.get("stage"):
            tv["stage"] = spec["stage"]
        if spec.get("tv_brightness") is not None:
            tv["brightness"] = spec["tv_brightness"]
        if spec.get("tv") == "standby":
            tv["standby"] = True
        seeded.append(clean({"name": name, "label": name.replace("_", " ").title(),
                             "desc": spec.get("desc", ""), "lights": spec["lights"],
                             "tv": tv, "builtin": True}))
    _write({"version": 1, "presets": seeded})
    return seeded


def all_presets() -> list[dict]:
    presets = _read()["presets"]
    return presets or seed()


def find(name: str) -> dict | None:
    want = slug(name) if name else ""
    for preset in all_presets():
        if preset["name"] == want:
            return preset
    return None


def get(name: str) -> dict:
    preset = find(name)
    if preset is None:
        known = ", ".join(p["name"] for p in all_presets())
        raise ValueError(f"Unknown preset {name!r}. Known: {known}")
    return preset


def upsert(preset: dict) -> dict:
    cleaned = clean(preset)
    data = _read()
    if not data["presets"]:
        data = {"version": 1, "presets": seed()}
    for i, existing in enumerate(data["presets"]):
        if existing["name"] == cleaned["name"]:
            cleaned["builtin"] = existing.get("builtin", False)
            data["presets"][i] = cleaned
            break
    else:
        data["presets"].append(cleaned)
    _write(data)
    return cleaned


def delete(name: str) -> dict:
    want = slug(name)
    data = _read()
    kept = [p for p in data["presets"] if p["name"] != want]
    if len(kept) == len(data["presets"]):
        raise ValueError(f"No preset named {name!r}.")
    data["presets"] = kept
    _write(data)
    return {"ok": True, "deleted": want, "left": len(kept)}


def reorder(names: list[str]) -> list[dict]:
    """Put the presets in the order the phone shows them."""
    data = _read()
    rank = {slug(n): i for i, n in enumerate(names)}
    data["presets"].sort(key=lambda p: rank.get(p["name"], len(rank)))
    _write(data)
    return data["presets"]


# ------------------------------------------------------------------ capture

def snapshot() -> dict:
    """What every light looks like right now, in preset shape."""
    body = {}
    for target in lights.inventory():
        try:
            state = lights.get_state(target["name"])
        except Exception:
            continue
        # A light that will not answer is left OUT of the preset, never written
        # down as "off": recording a guess would make applying this look switch
        # the light off on purpose the next time it is awake.
        if not (state.get("reachable", True) and state.get("online", True)):
            continue
        if not state.get("on"):
            body[target["name"]] = {"on": False}
            continue
        entry: dict = {"on": True}
        if state.get("brightness") is not None:
            entry["brightness"] = int(state["brightness"])
        if state.get("colorTemInKelvin"):
            entry["color_temp"] = int(state["colorTemInKelvin"])
        elif state.get("color"):
            c = state["color"]
            entry["color"] = (f"{int(c.get('r', 0)):02x}"
                              f"{int(c.get('g', 0)):02x}"
                              f"{int(c.get('b', 0)):02x}")
        body[target["name"]] = entry
    if not body:
        raise ValueError("No lights answered, so there is nothing to capture.")
    return body


def capture(label: str, desc: str = "", name: str | None = None,
            tv: dict | None = None) -> dict:
    """Save the room exactly as it looks right now."""
    return upsert({"name": name or label, "label": label, "desc": desc,
                   "lights": snapshot(), "tv": tv or {}})


# -------------------------------------------------------------------- apply

def _settings_for(light_name: str, spec: dict) -> dict | None:
    """A light-specific entry wins over the "*" default."""
    low = light_name.lower()
    for key, value in spec.items():
        if key != "*" and key.lower() in low:
            return value
    return spec.get("*")


def _stage(kind: str, wake: bool = True) -> dict:
    """Push a stage kind to the running server, which owns the stage state.
    wake=False repaints without waking a sleeping TV, which is what a preset
    that ends in standby wants: the frame is already right when it comes back."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}/tv/show",
        data=json.dumps({"kind": kind, "wake": wake}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.ENV.get('HOMECTL_TOKEN', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def _tv_part(preset: dict) -> dict:
    """Apply the TV half. The TV is never a reason for a preset to fail, so
    every step here swallows its own error."""
    state = config.read_state()
    leaving = find(state.get("scene") or "") or {}
    want, prev = preset.get("tv") or {}, leaving.get("tv") or {}
    out: dict = {}
    try:
        if want.get("brightness") is not None:
            if "tv_brightness_saved" not in state:
                current = firetv.brightness()["brightness"]
                config.mutate_state(
                    lambda latest: latest.setdefault("tv_brightness_saved",
                                                     current))
            out["brightness"] = firetv.brightness(want["brightness"])
        else:
            saved = config.mutate_state(
                lambda latest: latest.pop("tv_brightness_saved", None))
            if saved is not None:
                out["brightness"] = firetv.brightness(saved)
    except Exception as e:
        out["brightness"] = {"ok": False, "error": str(e)}
    standby = bool(want.get("standby"))
    try:
        if want.get("stage"):
            # Paint the frame before the TV sleeps, and never wake it to do so.
            out["stage"] = _stage(want["stage"], wake=not standby)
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


def apply(name: str) -> dict:
    preset = get(name)
    results = []
    for light in lights.inventory():
        settings = _settings_for(light["name"], preset["lights"])
        if settings is None:
            continue
        results.append(lights.apply(light, **settings))
        # apply() is the animation path and does not claim. A scene IS a look
        # Chris chose, so claim it here: otherwise "make it night" said during
        # a conversation gets undone when the voice lights hand back.
        lights.claim([light["name"]], look=settings)
    # Read the preset we are leaving before publishing the new one.
    tv = _tv_part(preset)
    config.update_state(scene=preset["name"], last_manual_at=time.time())
    return {"ok": all(r["ok"] for r in results), "scene": preset["name"],
            "label": preset["label"], "desc": preset["desc"],
            "results": results, "tv": tv}
