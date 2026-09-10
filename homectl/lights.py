"""One light API over two transports: LAN when available, cloud otherwise."""
from __future__ import annotations

import json
import os
import re
import threading
import time

from . import cloud, config, devmode, lan

# The room's own colours, tuned for these bulbs. They win over the CSS name of
# the same word on purpose: CSS yellow is 255,255,0, which reads sickly green
# on a Govee, and "warm" is not a CSS colour at all.
NAMED_COLOURS = {
    "red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
    "white": (255, 255, 255), "warm": (255, 170, 90), "coolwhite": (200, 220, 255),
    "orange": (255, 120, 0), "amber": (255, 150, 20), "yellow": (255, 210, 0),
    "purple": (150, 40, 240), "violet": (120, 60, 230), "pink": (255, 90, 160),
    "cyan": (0, 220, 255), "magenta": (255, 0, 180), "teal": (0, 150, 140),
    "lime": (140, 255, 40), "crimson": (200, 20, 40),
}

# Every CSS colour name, so any colour word Chris reaches for resolves without
# a code change. He says "turquoise" as readily as "red", and the model reaches
# for this same vocabulary when it fills in the tool call.
CSS_COLOURS = {
    "aliceblue": 0xF0F8FF, "antiquewhite": 0xFAEBD7, "aqua": 0x00FFFF,
    "aquamarine": 0x7FFFD4, "azure": 0xF0FFFF, "beige": 0xF5F5DC,
    "bisque": 0xFFE4C4, "black": 0x000000, "blanchedalmond": 0xFFEBCD,
    "blue": 0x0000FF, "blueviolet": 0x8A2BE2, "brown": 0xA52A2A,
    "burlywood": 0xDEB887, "cadetblue": 0x5F9EA0, "chartreuse": 0x7FFF00,
    "chocolate": 0xD2691E, "coral": 0xFF7F50, "cornflowerblue": 0x6495ED,
    "cornsilk": 0xFFF8DC, "crimson": 0xDC143C, "cyan": 0x00FFFF,
    "darkblue": 0x00008B, "darkcyan": 0x008B8B, "darkgoldenrod": 0xB8860B,
    "darkgray": 0xA9A9A9, "darkgreen": 0x006400, "darkgrey": 0xA9A9A9,
    "darkkhaki": 0xBDB76B, "darkmagenta": 0x8B008B,
    "darkolivegreen": 0x556B2F, "darkorange": 0xFF8C00,
    "darkorchid": 0x9932CC, "darkred": 0x8B0000, "darksalmon": 0xE9967A,
    "darkseagreen": 0x8FBC8F, "darkslateblue": 0x483D8B,
    "darkslategray": 0x2F4F4F, "darkslategrey": 0x2F4F4F,
    "darkturquoise": 0x00CED1, "darkviolet": 0x9400D3, "deeppink": 0xFF1493,
    "deepskyblue": 0x00BFFF, "dimgray": 0x696969, "dimgrey": 0x696969,
    "dodgerblue": 0x1E90FF, "firebrick": 0xB22222, "floralwhite": 0xFFFAF0,
    "forestgreen": 0x228B22, "fuchsia": 0xFF00FF, "gainsboro": 0xDCDCDC,
    "ghostwhite": 0xF8F8FF, "gold": 0xFFD700, "goldenrod": 0xDAA520,
    "gray": 0x808080, "green": 0x008000, "greenyellow": 0xADFF2F,
    "grey": 0x808080, "honeydew": 0xF0FFF0, "hotpink": 0xFF69B4,
    "indianred": 0xCD5C5C, "indigo": 0x4B0082, "ivory": 0xFFFFF0,
    "khaki": 0xF0E68C, "lavender": 0xE6E6FA, "lavenderblush": 0xFFF0F5,
    "lawngreen": 0x7CFC00, "lemonchiffon": 0xFFFACD, "lightblue": 0xADD8E6,
    "lightcoral": 0xF08080, "lightcyan": 0xE0FFFF,
    "lightgoldenrodyellow": 0xFAFAD2, "lightgray": 0xD3D3D3,
    "lightgreen": 0x90EE90, "lightgrey": 0xD3D3D3, "lightpink": 0xFFB6C1,
    "lightsalmon": 0xFFA07A, "lightseagreen": 0x20B2AA,
    "lightskyblue": 0x87CEFA, "lightslategray": 0x778899,
    "lightslategrey": 0x778899, "lightsteelblue": 0xB0C4DE,
    "lightyellow": 0xFFFFE0, "lime": 0x00FF00, "limegreen": 0x32CD32,
    "linen": 0xFAF0E6, "magenta": 0xFF00FF, "maroon": 0x800000,
    "mediumaquamarine": 0x66CDAA, "mediumblue": 0x0000CD,
    "mediumorchid": 0xBA55D3, "mediumpurple": 0x9370DB,
    "mediumseagreen": 0x3CB371, "mediumslateblue": 0x7B68EE,
    "mediumspringgreen": 0x00FA9A, "mediumturquoise": 0x48D1CC,
    "mediumvioletred": 0xC71585, "midnightblue": 0x191970,
    "mintcream": 0xF5FFFA, "mistyrose": 0xFFE4E1, "moccasin": 0xFFE4B5,
    "navajowhite": 0xFFDEAD, "navy": 0x000080, "oldlace": 0xFDF5E6,
    "olive": 0x808000, "olivedrab": 0x6B8E23, "orange": 0xFFA500,
    "orangered": 0xFF4500, "orchid": 0xDA70D6, "palegoldenrod": 0xEEE8AA,
    "palegreen": 0x98FB98, "paleturquoise": 0xAFEEEE,
    "palevioletred": 0xDB7093, "papayawhip": 0xFFEFD5, "peachpuff": 0xFFDAB9,
    "peru": 0xCD853F, "pink": 0xFFC0CB, "plum": 0xDDA0DD,
    "powderblue": 0xB0E0E6, "purple": 0x800080, "rebeccapurple": 0x663399,
    "red": 0xFF0000, "rosybrown": 0xBC8F8F, "royalblue": 0x4169E1,
    "saddlebrown": 0x8B4513, "salmon": 0xFA8072, "sandybrown": 0xF4A460,
    "seagreen": 0x2E8B57, "seashell": 0xFFF5EE, "sienna": 0xA0522D,
    "silver": 0xC0C0C0, "skyblue": 0x87CEEB, "slateblue": 0x6A5ACD,
    "slategray": 0x708090, "slategrey": 0x708090, "snow": 0xFFFAFA,
    "springgreen": 0x00FF7F, "steelblue": 0x4682B4, "tan": 0xD2B48C,
    "teal": 0x008080, "thistle": 0xD8BFD8, "tomato": 0xFF6347,
    "turquoise": 0x40E0D0, "violet": 0xEE82EE, "wheat": 0xF5DEB3,
    "white": 0xFFFFFF, "whitesmoke": 0xF5F5F5, "yellow": 0xFFFF00,
    "yellowgreen": 0x9ACD32
}

# Everyday colour words CSS never had. A person says "mint" and "burgundy"
# without thinking; refusing them is the difference between a room that obeys
# and one that argues.
ROOM_COLOURS = {
    "mint": (152, 255, 190), "peach": (255, 185, 140), "rust": (183, 65, 14),
    "burgundy": (128, 0, 32), "mustard": (255, 190, 40), "blush": (255, 175, 175),
    "sand": (226, 202, 150), "cream": (255, 245, 220), "charcoal": (54, 60, 66),
    "rose": (255, 100, 130), "apricot": (255, 175, 110), "emerald": (0, 200, 110),
    "sapphire": (15, 82, 186), "ruby": (215, 20, 60), "amethyst": (155, 90, 200),
    "ochre": (204, 130, 20), "terracotta": (204, 95, 65), "lilac": (200, 160, 230),
    "periwinkle": (150, 160, 235), "taupe": (140, 125, 110),
    "copper": (200, 115, 55), "bronze": (180, 120, 55), "ice": (200, 235, 255),
    "sunset": (255, 120, 60), "ocean": (0, 130, 190), "forest": (30, 110, 60),
}

# Phrases people say that are not colour names.
COLOUR_ALIASES = {
    "warm white": "warm", "soft white": "warm", "cool white": "coolwhite",
    "cold white": "coolwhite", "neutral white": "white",
    "off white": "antiquewhite", "daylight": "coolwhite",
}

# Words that modify a colour instead of naming one, so "dark red" and "pale
# green" work without a table entry each.
_LIGHTEN = {"light", "pale", "soft", "faint", "pastel", "washed"}
_DARKEN = {"dark", "deep", "rich", "muted", "dull"}
_PUNCH = {"bright", "vivid", "neon", "hot", "electric", "intense", "strong"}


def _named(v: str) -> tuple[int, int, int] | None:
    """One colour word: the room's table, the everyday words, then CSS. Spaces
    are dropped for the CSS lookup, so "sky blue" finds "skyblue"."""
    v = COLOUR_ALIASES.get(v, v)
    if v in NAMED_COLOURS:
        return NAMED_COLOURS[v]
    if v in ROOM_COLOURS:
        return ROOM_COLOURS[v]
    packed = CSS_COLOURS.get(v.replace(" ", ""))
    if packed is None:
        return None
    return (packed >> 16) & 0xFF, (packed >> 8) & 0xFF, packed & 0xFF


def _lighten(rgb, amount: float = 0.45) -> tuple[int, int, int]:
    return tuple(round(c + (255 - c) * amount) for c in rgb)  # type: ignore


def _darken(rgb, amount: float = 0.55) -> tuple[int, int, int]:
    return tuple(round(c * amount) for c in rgb)  # type: ignore


def _punch(rgb) -> tuple[int, int, int]:
    """Full saturation and full value. A bulb has no "bright red" pigment; the
    nearest thing it can do is the purest red it has."""
    import colorsys
    h, _, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    if s < 0.05:                       # a grey has no hue to punch up
        return tuple(min(255, round(c * 1.3)) for c in rgb)  # type: ignore
    r, g, b = colorsys.hls_to_rgb(h, 0.5, 1.0)
    return round(r * 255), round(g * 255), round(b * 255)


def parse_colour(value: str) -> tuple[int, int, int]:
    """Any reasonable way to say a colour. Whatever Chris says is the law, so
    this leans towards understanding him rather than towards being strict."""
    v = " ".join(str(value).strip().lower().split())
    v = re.sub(r"\s+colou?red?$", "", v)          # "a bluish colour" -> "bluish"
    v = re.sub(r"^(?:a|an|the)\s+", "", v)
    hit = _named(v)
    if hit:
        return hit
    m = re.fullmatch(r"#?([0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    # Spaces as well as commas: the voice fast lane strips punctuation before
    # it gets here, so "255,0,120" reaches this as "255 0 120".
    m = re.fullmatch(r"(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})", v)
    if m:
        return tuple(min(255, int(m.group(i))) for i in (1, 2, 3))  # type: ignore
    # "dark red", "pale sky blue", "a nice blue". English puts the colour last,
    # so take the longest ending that names one and apply whatever modifiers
    # sit in front of it. Words that are neither are ignored rather than
    # refused: understanding him matters more than being strict.
    words = v.split()
    for i in range(1, len(words)):
        base = _named(" ".join(words[i:]))
        if base is None:
            continue
        for head in reversed(words[:i]):
            if head in _LIGHTEN:
                base = _lighten(base)
            elif head in _DARKEN:
                base = _darken(base)
            elif head in _PUNCH:
                base = _punch(base)
        return base
    raise ValueError(
        f"Cannot read colour {value!r}. Use a colour name (red, turquoise, "
        "warm white), #RRGGBB, or R,G,B.")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ------------------------------------------------------------------- claims
# When a deliberate room command last set each light: a thing Chris said, a
# tool call, a scene. Animation frames go through apply() and never stamp it.
#
# This is what tells a borrowed look from a chosen one. voicelight, attention
# and express all snapshot the lights, paint over them, and put the old look
# back. Without it that hand-back also undoes any colour Chris asked for
# mid-conversation, so "make all the lights blue" turned the bulb blue and
# left the two lights at the TV cycling Jarvis's own colours.
#
# It MUST be a file, not a dict. voicelight runs inside the watcher daemon,
# while the command that sets a light runs in the server (voice fast lane, the
# phone) or the brain (MCP tool). Those are separate processes with separate
# memory, so an in-process registry is invisible to the exact subsystem that
# has to read it, and the whole mechanism silently does nothing. Same reason
# speaking_until is a file.
CLAIMS_FILE = config.APP_DIR / "var" / "light_claims.json"
_CLAIMED_LOCK = threading.Lock()
# Re-parsed only when the file changes: voicelight asks ~20 times a second.
_CLAIMS_CACHE: dict = {"stamp": None, "data": {}}


def _claims_on_disk() -> dict:
    try:
        st = CLAIMS_FILE.stat()
    except OSError:
        return {}
    stamp = (st.st_mtime_ns, st.st_size)
    with _CLAIMED_LOCK:
        if stamp == _CLAIMS_CACHE["stamp"]:
            return _CLAIMS_CACHE["data"]
    try:
        data = json.loads(CLAIMS_FILE.read_text())
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    with _CLAIMED_LOCK:
        _CLAIMS_CACHE.update(stamp=stamp, data=data)
    return data


def claim(names, look: dict | None = None) -> None:
    """Mark these lights as deliberately set, now, and remember the look asked
    for. Animation must not call this."""
    now = time.time()
    look = {k: v for k, v in (look or {}).items() if v is not None}
    keys = [_norm(str(n)) for n in names]
    if not keys:
        return
    with _CLAIMED_LOCK:
        data = {}
        try:
            loaded = json.loads(CLAIMS_FILE.read_text())
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
        for key in keys:
            data[key] = {"at": now, "look": look}
        try:
            CLAIMS_FILE.parent.mkdir(parents=True, exist_ok=True)
            # A pid in the temp name: four daemons write this file, and a
            # shared temp path would let one clobber another mid-write.
            tmp = CLAIMS_FILE.with_name(f"{CLAIMS_FILE.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data))
            tmp.replace(CLAIMS_FILE)
        except Exception:
            return
        _CLAIMS_CACHE.update(stamp=None, data={})     # force the next re-read


def claimed_at(name: str) -> float:
    """When a room command last set this light. 0.0 if one never has."""
    entry = _claims_on_disk().get(_norm(str(name))) or {}
    try:
        return float(entry.get("at", 0.0))
    except (TypeError, ValueError):
        return 0.0


def claimed_look(name: str) -> dict:
    """What that command asked for, so a borrower letting go can re-assert it.
    An animation frame can land on top of the command in the moment between
    the two, and the light must end where Chris put it, not mid-sweep."""
    entry = _claims_on_disk().get(_norm(str(name))) or {}
    look = entry.get("look")
    return dict(look) if isinstance(look, dict) else {}


def clear_claims() -> None:
    """Forget every claim. For the simulated room and the tests."""
    with _CLAIMED_LOCK:
        CLAIMS_FILE.unlink(missing_ok=True)
        _CLAIMS_CACHE.update(stamp=None, data={})


def inventory(refresh: bool = False) -> list[dict]:
    """Every light Jarvis controls, with the transport that will be used.

    Lights outside the bedroom are dropped here, and here only. Everything
    downstream reads this list, so one filter keeps them out of scenes, out of
    "all lights", out of room state, and out of anything he can say.
    """
    if devmode.faking("lights"):
        return devmode.inventory()
    on_lan = lan.discover(refresh=refresh)
    out = []
    for d in cloud.devices(refresh=refresh):
        if config.light_hidden(d["deviceName"]):
            continue
        lan_info = on_lan.get(d["device"])
        out.append({
            "name": d["deviceName"],
            "id": d["device"],
            "model": d["model"],
            "transport": "lan" if lan_info else "cloud",
            "ip": lan_info["ip"] if lan_info else None,
            "supports": d.get("supportCmds", []),
        })
    return out


# What Chris calls each light out loud, which is not what Govee calls it.
#
# "Turn just the lamp on", 2026-08-27 08:23. It failed with "No light matches
# 'lamp'" and his next sentence was "The lamp didn't turn on." Four days later
# the same words got a politer version of the same nothing: "I'm not seeing a
# light called 'lamp'. I can turn on the light bars, the backlight, or the
# bulb, which one?" Reading the catalogue back at him is not an answer. He is
# standing in the room; there is one lamp in it.
#
# Only words that name exactly one of these three go here. "room light" and
# "the light" are left out on purpose: those could mean any of them or all of
# them, and an alias that guesses wrong is worse than a question.
ALIASES = {
    "Bedroom bulb": ("lamp", "the lamp", "bulb", "the bulb",
                     "bedside", "bedside lamp", "bed lamp"),
    "Chris Light Bars": ("light bar", "light bars", "bars", "bar",
                         "the bars", "lightbar"),
    "RGBIC TV Backlight": ("tv", "tv light", "tv lights", "tv backlight",
                           "backlight", "back light", "tv strip",
                           "behind the tv"),
}


def _alias_map() -> dict:
    """Every spoken word, flattened to the light it names."""
    out = {}
    for device, words in ALIASES.items():
        for word in words:
            out[_norm(word)] = _norm(device)
    return out


def resolve(name: str, refresh: bool = False) -> dict:
    if config.light_hidden(name):
        # Say why, rather than "no light matches" followed by a list. Jarvis
        # reads this back, and the reason is the useful half.
        raise ValueError(f"{name} is not in the bedroom, so it is not one of "
                         "the lights Jarvis controls.")
    items = inventory(refresh=refresh)
    want = _norm(name)
    exact = [d for d in items if _norm(d["name"]) == want]
    if len(exact) == 1:
        return exact[0]
    aliased = _alias_map().get(want)
    if aliased:
        named = [d for d in items if _norm(d["name"]) == aliased]
        if len(named) == 1:
            return named[0]
    hits = [d for d in items if want in _norm(d["name"])]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        # The list Jarvis reads back should be the words that work, not the
        # strings a bulb was sold under.
        spoken = ", ".join(f"{d['name']} ({ALIASES[d['name']][0]})"
                           if d["name"] in ALIASES else d["name"]
                           for d in items)
        raise ValueError(f"No light matches {name!r}. Known: " + spoken)
    raise ValueError(f"{name!r} is ambiguous: " + ", ".join(d["name"] for d in hits))


def targets(name: str | None, keep: str | list | None = None) -> list[dict]:
    """A single light by name, or every light when name is None/'all'.

    `keep` is the exception in a sentence like Chris's own "turn off all the
    other lights but the TV lights". Asked that on 2026-08-31 the room went
    completely dark and Burse said "All the lights are off except for the ones
    behind the TV." He had to make two calls to be right, made one, and had no
    way to know the second was missing.

    One call cannot half-obey. The exception rides with the command.
    """
    if name is None or str(name).strip().lower() in ("all", "*", "everything"):
        picked = inventory()
    else:
        picked = [resolve(name)]
    if not keep:
        return picked
    words = [keep] if isinstance(keep, str) else list(keep)
    spared = set()
    for word in words:
        if not str(word).strip():
            continue
        try:
            spared.add(_norm(resolve(str(word))["name"]))
        except ValueError:
            # A name for nothing in this room. Say so rather than turning off
            # the light he was protecting: this is the one argument where
            # ignoring a typo does the exact damage it was there to prevent.
            raise
    return [d for d in picked if _norm(d["name"]) not in spared]


def apply(light: dict, on: bool | None = None, brightness: int | None = None,
          color: str | None = None, color_temp: int | None = None) -> dict:
    """Push a change to one light. LAN is fire-and-forget; cloud reports errors."""
    # Govee accepts brightness 1..100. Expose the room-scale contract users
    # expect: zero is fully dark, so translate it to power-off instead of
    # clamping it up to a visible one percent.
    if brightness is not None and int(brightness) <= 0:
        on, brightness = False, None
    if devmode.faking("lights"):
        return devmode.apply_light(light["name"], on=on, brightness=brightness,
                                   color=color, color_temp=color_temp)
    use_lan = light["transport"] == "lan"
    applied, errors = [], []

    if not use_lan:
        # Govee accepts commands for offline lights and returns Success, so check
        # first rather than reporting a change that never happened.
        probe = cloud.state(light["id"], light["model"])
        offline = any(p.get("online") is False
                      for p in probe.get("data", {}).get("properties", []))
        if offline:
            return {"light": light["name"], "via": "cloud", "applied": [],
                    "errors": ["light is offline (Govee reports it disconnected); "
                               "commands would be silently dropped"],
                    "ok": False, "offline": True}

    def cloud_cmd(cmd, value, label):
        res = cloud.control(light["id"], light["model"], cmd, value)
        if res.get("code") == 200 or res.get("message") == "Success":
            applied.append(label)
        else:
            errors.append(f"{label}: {res.get('message', 'failed')}")

    turning_on = on is True or (on is None and (brightness is not None or color or color_temp))
    try:
        if turning_on:
            if use_lan:
                lan.turn(light["ip"], True); applied.append("on")
            else:
                cloud_cmd("turn", "on", "on")
        if brightness is not None:
            b = max(1, min(100, int(brightness)))
            if use_lan:
                lan.brightness(light["ip"], b); applied.append(f"brightness={b}")
            else:
                cloud_cmd("brightness", b, f"brightness={b}")
        if color:
            r, g, bl = parse_colour(color)
            if use_lan:
                lan.color(light["ip"], r, g, bl); applied.append(f"color={color}")
            else:
                cloud_cmd("color", {"r": r, "g": g, "b": bl}, f"color={color}")
        if color_temp is not None:
            if use_lan:
                lan.color_temp(light["ip"], int(color_temp)); applied.append(f"{color_temp}K")
            else:
                cloud_cmd("colorTem", int(color_temp), f"{color_temp}K")
        if on is False:
            if use_lan:
                lan.turn(light["ip"], False); applied.append("off")
            else:
                cloud_cmd("turn", "off", "off")
    except Exception as e:
        errors.append(str(e))

    return {"light": light["name"], "via": light["transport"],
            "applied": applied, "errors": errors, "ok": not errors}


def _read_back(light: dict, want: dict) -> dict:
    """Read the one bulb just set and say whether the room matches the ask.

    `applied` is the adapter's claim; this is the room's answer, which is
    what "verified" means in LEARNING.md's evidence grades. Compares only
    what was requested, with slack for bulbs that round (a few counts of
    colour, 50 K of temperature). Never raises: a failed read is itself an
    observation, reported instead of hidden."""
    try:
        if light["transport"] == "lan" and not devmode.faking("lights"):
            # LAN commands are fire-and-forget UDP; an instant read races
            # the bulb applying them and reports the old look as a lie.
            time.sleep(0.2)
        state = get_state(light["name"])
        on = want.get("on")
        brightness = want.get("brightness")
        if brightness is not None and int(brightness) <= 0:
            on, brightness = False, None      # mirror apply()'s translation
        turning_on = on is True or (on is None and (
            brightness is not None or want.get("color")
            or want.get("color_temp") is not None))
        checks: list[bool] = []
        if on is False:
            checks.append(not state.get("on"))
        elif turning_on:
            checks.append(bool(state.get("on")))
        if brightness is not None:
            b = max(1, min(100, int(brightness)))
            checks.append(state.get("brightness") == b)
        if want.get("color"):
            r, g, bl = parse_colour(want["color"])
            c = state.get("color") or {}
            checks.append(all(abs(int(c.get(k, -999)) - v) <= 5
                              for k, v in (("r", r), ("g", g), ("b", bl))))
        if want.get("color_temp") is not None and not want.get("color"):
            kt = state.get("colorTemInKelvin")
            checks.append(kt is not None
                          and abs(int(kt) - int(want["color_temp"])) <= 50)
        out = {"read": True, "on": bool(state.get("on")),
               "matched": all(checks) if checks else True}
        if state.get("brightness") is not None:
            out["brightness"] = state["brightness"]
        return out
    except Exception as e:
        return {"read": False, "note": f"read-back failed: {e}"[:160]}


def set_light(name: str | None, claim_look: bool = True,
              keep: str | list | None = None, **kw) -> dict:
    """Set one light or every light, sparing any named in `keep`.

    claim_look=False marks this as a hand-back rather than a command:
    express._restore passes it so putting a borrowed look back does not read
    as Chris choosing that look."""
    picked = targets(name, keep)
    if not picked:
        return {"ok": False, "error": f"{name!r} minus {keep!r} is no lights "
                                      "at all, so nothing changed"}
    observed = None
    if len(picked) == 1:
        results = [apply(picked[0], **kw)]
        # One light: cheap to read back what the room actually did. "All"
        # stays unverified for now; a probe per bulb would slow the slowest
        # path further, and one bulb is where the lies were caught.
        observed = _read_back(picked[0], kw)
    else:
        # "all" used to walk the room one light at a time, so the slowest
        # light (the cloud one, which pays a probe and a control call) set the
        # pace for every other. They are independent devices; treat them so.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(picked)) as pool:
            results = list(pool.map(lambda t: apply(t, **kw), picked))
    if claim_look:
        claim((t["name"] for t in picked), look=kw)
        # Chris moving a light by hand pauses the ambient mood schedule.
        config.update_state(last_manual_at=time.time())
    out = {"ok": all(r["ok"] for r in results), "results": results}
    if observed is not None:
        out["observed"] = observed
    return out


def snapshot() -> list[dict]:
    """Every light and how it looks right now: on, brightness, colour.

    `inventory()` is the catalogue. It names the bulbs and says nothing about
    what they are doing, and for a while that catalogue was what the live
    session's `room_state` handed the model. Asked "are any lights on" with
    three lights on at 85%, he answered "nah, looks like everything's off",
    because there was nothing in front of him to read and a guess reads
    exactly like an answer. Anything that reports the room reads this.
    """
    out = []
    for target in inventory():
        entry = {"name": target["name"], "id": target["id"],
                 "transport": target["transport"],
                 "supports": target.get("supports", [])}
        try:
            state = get_state(target["name"])
        except Exception as e:
            entry.update(reachable=False, error=str(e))
            out.append(entry)
            continue
        entry["reachable"] = bool(state.get("reachable", True)
                                  and state.get("online", True))
        entry["on"] = bool(state.get("on"))
        entry["brightness"] = state.get("brightness")
        if state.get("colorTemInKelvin"):
            entry["color_temp"] = state["colorTemInKelvin"]
        colour = state.get("color") or {}
        if colour:
            entry["color"] = (f"{int(colour.get('r', 0)):02x}"
                              f"{int(colour.get('g', 0)):02x}"
                              f"{int(colour.get('b', 0)):02x}")
        out.append(entry)
    return out


def get_state(name: str) -> dict:
    light = resolve(name)
    if devmode.faking("lights"):
        return devmode.light_state(light["name"])

    # A LAN device must be read over LAN. Govee's cloud never sees LAN commands,
    # so its /devices/state keeps reporting the last cloud-set value forever.
    if light["transport"] == "lan":
        st = lan.status(light["ip"])
        if st is not None:
            out = {"name": light["name"], "transport": "lan", "reachable": True,
                   "online": True, "on": bool(st.get("onOff")),
                   "brightness": st.get("brightness")}
            colour = st.get("color") or {}
            if st.get("colorTemInKelvin"):
                out["colorTemInKelvin"] = st["colorTemInKelvin"]
            if colour:
                out["color"] = colour
            return out
        # Fall through to cloud if the device did not answer.

    res = cloud.state(light["id"], light["model"])
    if res.get("code") != 200:
        return {"name": light["name"], "reachable": False, "online": False,
                "error": res.get("message", "unreachable")}
    # "reachable" means the light will actually act on a command. Over cloud that
    # needs Govee's online flag to be true as well: the API happily returns 200
    # Success for an offline light and the command simply vanishes.
    out = {"name": light["name"], "transport": light["transport"],
           "reachable": True, "online": True}
    for prop in res.get("data", {}).get("properties", []):
        for k, v in prop.items():
            if k == "powerState":
                out["on"] = v == "on"
            elif k == "online":
                out["online"] = v in (True, "true")
                out["reachable"] = out["online"]
            elif k in ("brightness", "color", "colorTemInKelvin"):
                out[k] = v
    return out


# ---------------------------------------------------------------- the keys
# The lights, numbered, for a keyboard.
#
# Chris asked on 2026-09-10 for ctrl+option+1, 2, 3, 4 on the laptop to flip
# the room's lights without saying a word. The numbers follow the inventory,
# which is the order the room is laid out in from his desk: the bars behind
# the monitor, the strip behind the TV, the lamp. "all" takes the number after
# the last light, so a fourth bulb some day pushes it to 5 rather than
# stealing 4. JarvisKeys on the laptop reads this list and knows nothing else.

def keyed() -> list[dict]:
    """Every light with the number that reaches it, and "all" last."""
    out = [{"key": i + 1, "name": t["name"]}
           for i, t in enumerate(inventory())]
    out.append({"key": len(out) + 1, "name": "all"})
    return out


def toggle(key) -> dict:
    """Flip one numbered light, or every light, and say what happened.

    One light: on becomes off, anything else becomes on, at whatever look it
    had. All: every light off when every reachable light is on, otherwise
    every light on, so a half-lit room is lit before it is darkened. The
    number is looked up in `keyed()`, and a name or the word "all" works too.
    """
    keys = keyed()
    want = str(key).strip().lower()
    hit = next((k for k in keys
                if str(k["key"]) == want or k["name"].lower() == want), None)
    if hit is None:
        raise ValueError(f"No light on key {key!r}. Keys: " + ", ".join(
            f"{k['key']} {k['name']}" for k in keys))
    if hit["name"] == "all":
        states = [get_state(t["name"]) for t in inventory()]
        reachable = [s for s in states
                     if s.get("reachable", True) and s.get("online", True)]
        lit = [s for s in reachable if s.get("on")]
        turn_on = len(lit) < len(reachable)
        res = set_light("all", on=turn_on)
        return {"ok": bool(res.get("ok")), "key": hit["key"], "name": "all",
                "on": turn_on, "results": res.get("results", [])}
    before = get_state(hit["name"])
    turn_on = not before.get("on")
    res = set_light(hit["name"], on=turn_on)
    out = {"ok": bool(res.get("ok")), "key": hit["key"], "name": hit["name"],
           "on": turn_on}
    # What the room actually did, not what was asked of it.
    if res.get("observed") is not None:
        out["observed"] = res["observed"]
    return out
