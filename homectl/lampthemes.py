"""Themes for the two floor lamps: what the six bulbs wear, kept by name.

Chris, 2026-10-11, about the Lamps menu on the living room TV: "add the
ability to save presets as themes too". A theme holds the two lamps only (his
choice). It is not a look: a look sets the whole room, and a theme leaves the
TV strip, the Arch lamp and the plug as they are.

The TV has no keyboard, so there a theme takes its name from NAMES. The phone
may send any short name. A save under a name that exists replaces it.

Themes are in var/lamp_themes.json on the Mini. var/ is not in git, so a push
does not carry them and a new machine starts with none.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import config, devmode, fade, lamps, lights, presets

# A dev run keeps its own file, so a test never reads as a real theme.
STORE = config.APP_DIR / "var" / ("lamp_themes.dev.json" if devmode.ACTIVE else "lamp_themes.json")
# The names the TV offers, in the order it shows them.
NAMES = ("Cozy", "Focus", "Night", "Party", "Movie", "Morning", "Dinner", "Chill")
MOST = 12          # the row on the TV holds this many beside its Save button


def _read() -> list[dict]:
    try:
        themes = json.loads(STORE.read_text()).get("themes")
        return [t for t in themes if isinstance(t, dict) and t.get("name") and isinstance(t.get("bulbs"), dict)]
    except Exception:
        return []


def _write(themes: list[dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"themes": themes}, indent=1))
    tmp.replace(STORE)


def _bulbs() -> list[str]:
    return [b["name"] for b in lamps.bulbs(config.LIVING_ROOM)]


def all_themes() -> list[dict]:
    """Every theme, oldest first, with each bulb's entry in the lamps' order."""
    order = _bulbs()
    return [{"name": t["name"], "label": t.get("label") or t["name"],
             "bulbs": {n: t["bulbs"][n] for n in order if n in t["bulbs"]}} for t in _read()]


def wearing() -> dict:
    """What each lamp bulb looks like right now, in a look's shape. A bulb
    that does not answer is left out, never written down as off. Each bulb
    is asked itself: the Matter server's copy can be two minutes old, and a
    theme saved from it kept colours the lamps wore before (2026-10-21 audit)."""
    def one(name: str):
        try:
            state = lights.get_state(name, room=config.LIVING_ROOM, live=True)
        except Exception:
            return None
        if not (state.get("reachable", True) and state.get("online", True)):
            return None
        if not state.get("on"):
            return {"on": False}
        entry: dict = {"on": True}
        if state.get("brightness") is not None:
            entry["brightness"] = int(state["brightness"])
        if state.get("colorTemInKelvin"):
            entry["color_temp"] = int(state["colorTemInKelvin"])
        elif state.get("color"):
            c = state["color"]
            entry["color"] = f"{int(c.get('r', 0)):02x}{int(c.get('g', 0)):02x}{int(c.get('b', 0)):02x}"
        return entry
    names = _bulbs()
    if not names:
        return {}
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        return {n: e for n, e in zip(names, pool.map(one, names)) if e}


def save(label: str) -> dict:
    """Keep what the lamps wear now under this name."""
    label = " ".join(str(label or "").split())[:20]
    name = presets.slug(label)
    body = wearing()
    if not body:
        raise ValueError("No lamp bulb answered, so there is nothing to save.")
    if not any(e.get("on") for e in body.values()):
        raise ValueError("The lamps are off. Turn them on, then save.")
    themes = _read()
    theme = {"name": name, "label": label, "updated_at": time.time(),
             "bulbs": {n: presets._clean_entry(e) for n, e in body.items()}}
    if any(t["name"] == name for t in themes):
        themes = [theme if t["name"] == name else t for t in themes]
    elif len(themes) >= MOST:
        raise ValueError(f"There are {MOST} themes already. Delete one on the phone first.")
    else:
        themes.append(theme)
    _write(themes)
    return {"ok": True, "name": name, "label": label, "message": f"Saved as {label}.",
            "themes": all_themes()}


def delete(name: str) -> dict:
    themes = _read()
    left = [t for t in themes if t["name"] != str(name)]
    if len(left) == len(themes):
        raise ValueError("There is no theme by that name.")
    _write(left)
    return {"ok": True, "themes": all_themes()}


def apply(name: str) -> dict:
    """Put a theme on the lamps. Nothing else in the room changes."""
    theme = next((t for t in _read() if t["name"] == str(name)), None)
    if theme is None:
        raise ValueError("There is no theme by that name.")
    where = config.LIVING_ROOM
    plan = [(light, theme["bulbs"][light["name"]]) for light in lights.inventory(room=where)
            if light.get("group") and light["name"] in theme["bulbs"]]
    if not plan:
        raise ValueError("None of this theme's bulbs is in the room.")
    # A theme ends the room's light show on the lamps, as a look does.
    from . import wallshow
    if where in wallshow.rooms():
        wallshow.stop(where, leave=[light["name"] for light, _ in plan])
    woke = any(s.get("on") is not False for _, s in plan) and lights.power_lamps(where)
    with ThreadPoolExecutor(max_workers=len(plan)) as pool:
        # A theme is a tap like a look, so it glides like one (homectl/fade.py).
        results = list(pool.map(lambda pair: lights.apply(
            pair[0], **pair[1], fade_s=fade.OFF_S if pair[1].get("on") is False else fade.LOOK_S), plan))
    for light, settings in plan:
        lights.claim([light["name"]], look=settings)
    # A tap on the remote: the screensaver's theme leaves the lamps alone
    # until a theme is picked again (themelights, "the remote is the master").
    config.hand_on_lights(where)
    if woke:
        lights.again_soon(plan)
    out = {"ok": all(r.get("ok") for r in results), "name": theme["name"],
           "label": theme.get("label") or theme["name"], "results": results}
    if woke:
        out["note"] = lights.LAMPS_WAKING
    return out
