"""User-owned room presets: what the lights look like, saved by name.

A preset is one named look: a setting per light, and optionally what the TV
does. The phone panel writes them, voice applies them, and the agent chooses
between them by reading `desc`. This file is the source of truth. The SCENES
in scenes.py only seed it the first time, after which Chris owns every one.

Lives in var/presets.json, which is outside git, so a deploy never overwrites
a preset Chris made from his phone. The store carries a version so a deploy
can still correct a builtin: version 2 took standby out of night, because the
TV is the speaker (SPEECH_ROUTE=system rides HDMI), and a TV in standby left
Jarvis mute all night. Night is now a black frame on a TV that stays on.
Version 7 put the screensaver there instead of the black frame (Chris,
2026-10-14: "night mode turns the TV to the ambient state"). Version 8 put
the black frame back (Chris, 2026-10-16: "night should be the screen goes
black because everything needs to go dark in the room"). Version 3 gave the living room looks of its own. Version 4 added the two
floor lamps to those looks, when the lamps got colour bulbs.

Each room has its own looks. A preset with no `room` belongs to the bedroom,
because every preset made before 2026-09-30 was made for it. A living room
look carries `room: "living room"` and shows only there: the bedroom's Movie
switches off every light that is not the bedroom's TV backlight, which in the
living room means every light.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request

from . import config, fade, firetv, lights

STORE = config.APP_DIR / "var" / "presets.json"
STORE_VERSION = 8
FIELDS = ("on", "brightness", "color", "color_temp")
MIN_KELVIN, MAX_KELVIN = 2000, 9000
NIGHT_DESC = "lights off, TV on but black and at its dimmest"
NIGHT_TV = {"stage": "black", "brightness": firetv.BRIGHT_MIN}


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
    if tv.get("ambient"):
        out["ambient"] = True
    return out


def home(room: str | None) -> str:
    """The room whose looks a request means. Nothing said is the bedroom, and
    so is "everywhere": the whole apartment wears the bedroom's looks, which
    is what "make it night everywhere" has always done."""
    where = config.resolve_room(room)
    return config.DEFAULT_ROOM if where == config.EVERYWHERE else where


def room_of(preset: dict) -> str:
    return preset.get("room") or config.DEFAULT_ROOM


def clean(preset: dict) -> dict:
    """Validate anything arriving from the phone before it reaches the store."""
    name = slug(preset.get("name") or preset.get("label") or "")
    body = preset.get("lights") or {}
    if not isinstance(body, dict) or not body:
        raise ValueError("A preset needs at least one light.")
    where = home(preset.get("room"))
    return {
        "name": name,
        **({"room": where} if where != config.DEFAULT_ROOM else {}),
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
            if int(data.get("version") or 1) < STORE_VERSION:
                data = _write(_migrate(data))
            return data
    except Exception:
        pass
    return {"version": STORE_VERSION, "presets": []}


def _migrate(data: dict) -> dict:
    """Bring an older store up to STORE_VERSION. Only builtins move: a preset
    Chris made from his phone is his, whatever it says."""
    if int(data.get("version") or 1) < 2:
        # v2: night keeps the TV on. Standby cut HDMI, and HDMI is his voice.
        for preset in data["presets"]:
            if preset.get("name") == "night" and preset.get("builtin"):
                (preset.get("tv") or {}).pop("standby", None)
                preset["desc"] = "lights off, TV on but black and at its dimmest"
    if int(data.get("version") or 1) < 3:
        # v3: the living room gets its own looks, added beside his own.
        taken = {p.get("name") for p in data["presets"]}
        data["presets"].extend(p for p in _seeded(_living_room_scenes())
                               if p["name"] not in taken)
    if int(data.get("version") or 1) < 4:
        # v4: the two floor lamps got colour bulbs (homectl/lamps.py). Each
        # builtin living room look gains what the lamps do in it, and
        # nothing else in the look moves: it may hold a change of his.
        from . import scenes
        lamp_keys = {key.lower() for key in scenes.LAMP_KEYS}
        fresh = {p["name"]: p for p in _seeded(_living_room_scenes())}
        for preset in data["presets"]:
            seeded = fresh.get(preset.get("name"))
            if not seeded or not preset.get("builtin"):
                continue
            body = preset.setdefault("lights", {})
            have = {key.lower() for key in body}
            for key, entry in seeded["lights"].items():
                if key.lower() in lamp_keys and key.lower() not in have:
                    body[key] = entry
    if int(data.get("version") or 1) < 5:
        # v5: the lamps wear gradients (scenes.BEFORE_GRADIENTS says why).
        # A light in a builtin living room look moves only if it still holds
        # exactly what the look gave it before: a change of his stays.
        from . import scenes
        fresh = {p["name"]: p for p in _seeded(_living_room_scenes())}
        for preset in data["presets"]:
            seeded, before = fresh.get(preset.get("name")), scenes.BEFORE_GRADIENTS.get(preset.get("name"))
            if not seeded or not before or not preset.get("builtin"):
                continue
            body = preset.setdefault("lights", {})
            held = {key.lower(): key for key in body}
            if any(held.get(key.lower()) is None or body[held[key.lower()]] != entry
                   for key, entry in before.items() if key in scenes.LAMP_KEYS):
                continue            # he changed what a lamp does in this look
            for key, entry in before.items():
                if key in scenes.LAMP_KEYS:
                    body.pop(held[key.lower()], None)
                elif body.get(held.get(key.lower(), "")) == entry:
                    body[held[key.lower()]] = seeded["lights"][key]
            for key, entry in seeded["lights"].items():
                if key in scenes.LAMP_KEYS:
                    body[key] = entry
            preset["desc"] = seeded.get("desc", preset.get("desc"))
    if int(data.get("version") or 1) < 6:
        # v6: a lamp's bottom bulb is a plain white and the colour rises
        # above it (scenes._gradient). A look moves only if its three lamp
        # bulbs still hold exactly the first gradient: a change of his stays.
        from . import scenes
        fresh = {p["name"]: p for p in _seeded(_living_room_scenes())}
        for preset in data["presets"]:
            seeded, before = fresh.get(preset.get("name")), scenes.BEFORE_WHITE_FOOT.get(preset.get("name"))
            if not seeded or not before or not preset.get("builtin"):
                continue
            body = preset.setdefault("lights", {})
            held = {key.lower(): key for key in body}
            if any(held.get(key.lower()) is None or body[held[key.lower()]] != entry
                   for key, entry in before.items()):
                continue
            for key in before:
                body[held[key.lower()]] = seeded["lights"][key]
            preset["desc"] = seeded.get("desc", preset.get("desc"))
    if int(data.get("version") or 1) < 8:
        # v7 put night on the screensaver; v8 takes it back to a black frame
        # at the dimmest, because the room must go dark. Both steps land here.
        for preset in data["presets"]:
            if preset.get("name") == "night" and preset.get("builtin"):
                preset["tv"] = dict(NIGHT_TV)
                preset["desc"] = NIGHT_DESC
    data["version"] = STORE_VERSION
    return data


def _write(data: dict) -> dict:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(STORE)
    return data


def _living_room_scenes() -> dict:
    from . import scenes
    return {name: dict(spec, room=config.LIVING_ROOM)
            for name, spec in scenes.LIVING_ROOM_SCENES.items()}


def _seeded(specs: dict) -> list[dict]:
    """Seed specs, in scenes.py's shape, as builtin presets."""
    out = []
    for name, spec in specs.items():
        tv = {}
        if spec.get("stage"):
            tv["stage"] = spec["stage"]
        if spec.get("tv_brightness") is not None:
            tv["brightness"] = spec["tv_brightness"]
        if spec.get("tv") == "standby":
            tv["standby"] = True
        if spec.get("tv") == "ambient":
            tv["ambient"] = True
        out.append(clean({"name": name,
                          "label": spec.get("label") or name.replace("_", " ").title(),
                          "desc": spec.get("desc", ""), "lights": spec["lights"],
                          "room": spec.get("room"), "tv": tv, "builtin": True}))
    return out


def seed(force: bool = False) -> list[dict]:
    """First run: turn the hardcoded scenes into editable presets."""
    data = _read()
    if data["presets"] and not force:
        return data["presets"]
    from . import scenes
    seeded = _seeded(scenes.SCENES) + _seeded(_living_room_scenes())
    _write({"version": STORE_VERSION, "presets": seeded})
    return seeded


def all_presets(room: str | None = None) -> list[dict]:
    """One room's looks, in the phone's order. Nothing said is the bedroom."""
    where = home(room)
    presets = _read()["presets"] or seed()
    return [p for p in presets if room_of(p) == where]


# Words that carry no meaning about which look Chris wants. Stripped before
# matching so "put on the movie one" scores against "movie" alone.
# "off" is NOT in here. It looks like a preposition and it is the entire
# description of one of these looks; dropping it made "everything off" a tie
# between sleep and night and Chris got asked which he meant.
_NOISE = {"the", "a", "an", "to", "on", "it", "im", "i", "me", "my", "and",
          "or", "but", "of", "with", "just", "all", "bit", "little", "really",
          "please", "mode", "scene", "preset", "lights", "light", "set",
          "make", "put", "turn", "switch", "go", "get", "into", "for", "some",
          "something", "want", "lets", "let", "us", "can", "you", "we",
          "room", "in", "here", "up", "now", "one", "that", "this", "is"}


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", str(text).lower()) if w} - _NOISE


def _score(preset: dict, asked: set[str], raw: str) -> float:
    """How well one preset answers what Chris said.

    The name and the label are what he is naming. The description is what he
    is describing, and it is why this works at all: "wind_down" means nothing
    to someone who has not read the file, but its description says "low warm
    light for the end of the day", so "something warm and low" finds it.
    """
    name = _words(preset.get("name", "")) | _words(preset.get("label", ""))
    desc = _words(preset.get("desc", ""))
    if not asked:
        return 0.0
    on_desc = len(asked & desc)
    hit = len(asked & name) * 3.0 + on_desc * 1.0
    # A name said inside a longer sentence, which no word overlap catches when
    # the name is one word and the sentence is nine: "can you do movie for me".
    if preset.get("name", "") and preset["name"].replace("_", " ") in raw:
        hit += 3.0
    # How much of what he said this look answers, plus how much of the look he
    # actually said. Without the second half, "everything off" tied `sleep`,
    # whose description is those two words exactly, against `movie`, which is
    # "backlight only, everything else off" and means nearly the opposite. Both
    # contained the words; only one of them IS the words.
    recall = hit / len(asked)
    coverage = on_desc / len(desc) if desc else 0.0
    return recall + coverage * 0.5


def find(name: str, room: str | None = None) -> dict | None:
    """The preset Chris means, not only the one he named exactly.

    It used to be an exact slug match and nothing else, so every look had to
    be said verbatim. Chris asked for this to stop: he does not remember that
    the cold bright one is called `workout`, and being told his own room has
    no such scene is a worse answer than picking the obvious one.

    Exact still wins outright. Failing that, the words are scored against each
    preset's name, label and description, and the best is taken if it is
    clearly ahead. "Clearly" matters: a tie means two looks fit and guessing
    between them is how the lights end up wrong, so a tie returns nothing and
    the caller asks him which.
    """
    if not name:
        return None
    everything = all_presets(room)
    try:
        want = slug(name)
    except ValueError:
        want = ""
    for preset in everything:
        if preset["name"] == want:
            return preset
    # A living room look is stored as living_room_movie and shown as Movie,
    # so its label is as exact as its name.
    for preset in everything:
        if want and slug(preset.get("label") or "-") == want:
            return preset

    raw = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()
    asked = _words(name)
    ranked = sorted(((_score(p, asked, raw), p) for p in everything),
                    key=lambda pair: pair[0], reverse=True)
    if not ranked or ranked[0][0] < 0.5:
        return None
    if len(ranked) > 1 and ranked[1][0] >= ranked[0][0]:
        return None
    return ranked[0][1]


def suggest(name: str, limit: int = 3, room: str | None = None) -> list[str]:
    """The looks that came closest, for a refusal worth reading."""
    asked, raw = _words(name), re.sub(r"[^a-z0-9]+", " ", str(name).lower())
    ranked = sorted(((_score(p, asked, raw), p) for p in all_presets(room)),
                    key=lambda pair: pair[0], reverse=True)
    near = [p["name"] for score, p in ranked if score > 0][:limit]
    return near or [p["name"] for p in all_presets(room)][:limit]


def get(name: str, room: str | None = None) -> dict:
    preset = find(name, room)
    if preset is None:
        known = ", ".join(p["name"] for p in all_presets(room))
        close = ", ".join(suggest(name, room=room))
        raise ValueError(f"Unknown preset {name!r}. Did you mean: {close}? "
                         f"Known: {known}")
    return preset


def upsert(preset: dict) -> dict:
    cleaned = clean(preset)
    data = _read()
    if not data["presets"]:
        data = {"version": STORE_VERSION, "presets": seed()}
    for i, existing in enumerate(data["presets"]):
        if existing["name"] == cleaned["name"]:
            cleaned["builtin"] = existing.get("builtin", False)
            # A rename that does not say which room keeps the room it had.
            if "room" not in preset and existing.get("room"):
                cleaned["room"] = existing["room"]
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

def snapshot(room: str | None = None) -> dict:
    """What every light in one room looks like right now, in preset shape.

    A lamp bulb is asked itself (live): the Matter server's copy of it can
    be two minutes old, and a look saved from it kept colours the room wore
    before (2026-10-21 audit). The lights are read side by side, as a live
    read waits for the bulb's Wi-Fi to wake."""
    targets = lights.inventory(room=home(room))

    def read(target: dict):
        try:
            return lights.get_state(target["name"], live=True)
        except Exception:
            return None

    if targets:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(targets)) as pool:
            states = list(pool.map(read, targets))
    else:
        states = []
    body = {}
    for target, state in zip(targets, states):
        if state is None:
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
            tv: dict | None = None, room: str | None = None) -> dict:
    """Save one room exactly as it looks right now."""
    where = home(room)
    if name is None and where != config.DEFAULT_ROOM:
        # Names are unique across the store, so a living room "Movie" must
        # not overwrite the bedroom's.
        name = f"{where} {label}"
    return upsert({"name": name or label, "label": label, "desc": desc,
                   "room": where, "lights": snapshot(where),
                   "tv": {} if where != config.DEFAULT_ROOM else (tv or {})})


# -------------------------------------------------------------------- apply

def _settings_for(light_name: str, spec: dict) -> dict | None:
    """A light-specific entry wins over the "*" default."""
    low = light_name.lower()
    for key, value in spec.items():
        if key != "*" and key.lower() in low:
            return value
    return spec.get("*")


def _fades(chosen: bool = True, fade_s: float | None = None) -> tuple[float, float]:
    """How long a look glides, for a light it lights and one it puts out
    (homectl/fade.py). A look he picks lands in a second and goes dark more
    slowly. The clock's looks glide for a minute, so the room changes
    without anyone seeing it change."""
    if fade_s is not None:
        return fade_s, fade_s
    if not chosen:
        return fade.CLOCK_S, fade.CLOCK_S
    return fade.LOOK_S, fade.OFF_S


def _set(where: str, plan: list, fades: tuple[float, float] | None = None) -> tuple[list, bool]:
    """Send each light its settings and claim it. Returns the results and
    whether the floor lamps' power had to come on first. `fades` is how
    long a light glides on and off (_fades)."""
    woke = (any(light.get("group") and settings.get("on") is not False
                for light, settings in plan) and lights.power_lamps(where))
    # Side by side: the living room has nine lights, and one after another
    # the slowest (a cloud light, a second or more each) sets the pace.
    results = []
    if plan:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(plan)) as pool:
            results = list(pool.map(lambda pair: lights.apply(pair[0], **pair[1], **_glide(pair[1], fades)), plan))
    for light, settings in plan:
        # apply() is the animation path and does not claim. A scene IS a look
        # Chris chose, so claim it here: otherwise "make it night" said during
        # a conversation gets undone when the voice lights hand back.
        lights.claim([light["name"]], look=settings)
    if woke:
        lights.again_soon([pair for pair in plan if pair[0].get("group")])
    return results, woke


def _glide(settings: dict, fades: tuple[float, float] | None) -> dict:
    if not fades:
        return {}
    secs = fades[1] if settings.get("on") is False else fades[0]
    return {"fade_s": secs} if secs else {}


def put_back(body: dict, room: str | None = None, scene: str | None = None) -> dict:
    """Put a room's lights back to a snapshot() of them, light by light, by
    exact name. `scene` is the look the room wore then, so the phone shows
    it again. A light the snapshot left out (it did not answer) is left as
    it is."""
    where = config.resolve_room(room)
    plan = [(light, body[light["name"]]) for light in lights.inventory(room=where)
            if isinstance(body.get(light["name"]), dict)
            and not (body[light["name"]].get("on") is False and lights.feeds_lamps(light))]
    results, _ = _set(where, plan, _fades())
    wearing = dict(config.read_state().get("room_scenes") or {})
    if scene:
        wearing[where] = scene
    else:
        wearing.pop(where, None)
    fields = {"room_scenes": wearing}
    if where == config.DEFAULT_ROOM:
        fields["scene"] = scene
    config.update_state(**fields)
    return {"ok": all(r["ok"] for r in results), "lights": len(plan)}


def _stage(kind: str, wake: bool = True, chosen: bool = True) -> dict:
    """Push a stage kind to the running server, which owns the stage state.
    wake=False repaints without waking a sleeping TV, which is what a preset
    that ends in standby wants: the frame is already right when it comes back.
    `why` tells the server a look sent it: a black frame saves the app it
    closes, and a "clear" clears only Night's black frame. `chosen` says
    Chris picked the look, so the app Night closed may come back."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}/tv/show",
        data=json.dumps({"kind": kind, "wake": wake, "why": "look", "chosen": chosen}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.ENV.get('HOMECTL_TOKEN', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def _tvos_act(action: dict) -> dict:
    """One act on the bedroom TV, through the running server, which owns
    the TV app's page."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}/tvos/api/actions",
        data=json.dumps({"actions": [action]}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.ENV.get('HOMECTL_TOKEN', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


def _ambient(chosen: bool) -> dict:
    """The screensaver, on a TV that is already lit. Night never wakes a
    dark TV. A look the clock picked (chosen=False) never takes a screen
    Chris is watching; a look he picked does, because he asked."""
    if firetv.awake() is not True:
        return {"ok": True, "skipped": "the TV is off"}
    if not chosen and firetv.his_screen():
        return {"ok": True, "skipped": "the TV is showing something else"}
    return _tvos_act({"type": "ambient"})


def _tv_part(preset: dict, chosen: bool = True) -> dict:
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
            out["stage"] = _stage(want["stage"], wake=not standby, chosen=chosen)
        elif prev.get("stage"):
            out["stage"] = _stage("clear", chosen=chosen)
    except Exception as e:
        out["stage"] = {"ok": False, "error": str(e)}
    try:
        # A black frame on the Mini's input is dark only if the TV shows that
        # input. A look Chris picked brings the TV over from a Fire TV app;
        # one the clock picked leaves his programme alone.
        if (want.get("stage") == "black" and not standby and chosen
                and firetv.awake() is True and firetv.his_screen()):
            out["input"] = firetv.switch_input("mini", asked=True)
    except Exception as e:
        out["input"] = {"ok": False, "error": str(e)}
    try:
        if want.get("ambient"):
            out["ambient"] = _ambient(chosen)
    except Exception as e:
        out["ambient"] = {"ok": False, "error": str(e)}
    try:
        if standby:
            out["power"] = firetv.power(False)
    except Exception as e:
        out["power"] = {"ok": False, "error": str(e)}
    return out


def apply(name: str, chosen: bool = True, room: str | None = None,
          fade_s: float | None = None, tv: bool = True) -> dict:
    """Put on a look, in one room.

    Its lights glide to it (_fades). `fade_s` sets one length for every
    light: good night is fifteen minutes.

    `room` defaults to the bedroom. A look says "*" for "every light", and
    before rooms existed that meant the whole apartment: "make it night"
    would have switched off a living room Chris was sitting in.

    `chosen` says Chris picked it: a key, a tile, a sentence. A look he picks
    is law, so the TV glow stands down and the light behind the TV keeps what
    the look says. The clock's mood passes chosen=False, because the clock is
    not Chris and the glow goes back on top of whatever it picks.

    `tv=False` puts on the lights only: no TV brightness, no stage frame, no
    input. Timed lights (homectl/routines.py) pass it. A timed Night at
    23:00 once would have closed his show and moved the TV to the Mini.
    """
    preset = get(name, room)
    where = config.resolve_room(room)
    plan = []
    for light in lights.inventory(room=where):
        settings = _settings_for(light["name"], preset["lights"])
        if settings is None:
            continue
        # The plug is the floor lamp bulbs' power once they are in: a look
        # turns the bulbs off and leaves the plug on (lights.feeds_lamps).
        if settings.get("on") is False and lights.feeds_lamps(light):
            continue
        plan.append((light, settings))
    # A look ends the room's light show. The lights this look sets are not
    # put back first: they would show the old look for a moment.
    from . import wallshow
    if where in wallshow.rooms():
        wallshow.stop(where, leave=[light["name"] for light, _ in plan])
    results, woke = _set(where, plan, _fades(chosen, fade_s))
    # Read the preset we are leaving before publishing the new one. The TV
    # half is the bedroom's screen and stage, so a living room look never
    # reaches it.
    tv = _tv_part(preset, chosen) if tv and home(room) == config.DEFAULT_ROOM else {}
    # Which look each room is wearing. `scene` stays the bedroom's, because
    # ambient and the TV-restore below have read that one key for months and
    # the bedroom is what they mean. Other rooms go in the map beside it.
    wearing = dict(config.read_state().get("room_scenes") or {})
    wearing[where] = preset["name"]
    fields = {"room_scenes": wearing, "last_manual_at": time.time(),
              "hand_at": {**(config.read_state().get("hand_at") or {}), where: time.time()}}
    if where == config.DEFAULT_ROOM:
        fields["scene"] = preset["name"]
    config.update_state(**fields)
    out = {"ok": all(r["ok"] for r in results), "scene": preset["name"],
           "label": preset["label"], "desc": preset["desc"],
           "results": results, "tv": tv}
    if woke:
        out["note"] = lights.LAMPS_WAKING
    if chosen and where != config.LIVING_ROOM:
        # After the claims above, so the glow sees the look as his. The glow
        # is the bedroom's backlight, so a living room look leaves it alone.
        from . import glow
        try:
            if glow.stand_down(f"the {preset['label']} look").get("was_on"):
                out["glow"] = "switched off"
        except Exception as e:
            out["glow"] = f"could not switch off: {e}"
    return out
