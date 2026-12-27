"""One light API over three drivers, in two rooms.

Govee over the LAN when it answers, Govee over the cloud when it does not,
and the TP-Link plug in the living room, which speaks neither and gets its
own module. A caller names a light and a room; nothing above here needs to
know which wire the command goes down.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from . import cloud, config, devmode, fade, kasa, lamps, lan, matter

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
    import fcntl
    now = time.time()
    look = {k: v for k, v in (look or {}).items() if v is not None}
    keys = [_norm(str(n)) for n in names]
    if not keys:
        return
    with _CLAIMED_LOCK:
        CLAIMS_FILE.parent.mkdir(parents=True, exist_ok=True)
        lock_path = CLAIMS_FILE.with_suffix(".lock")
        try:
            with open(lock_path, "w") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                try:
                    data = {}
                    try:
                        loaded = json.loads(CLAIMS_FILE.read_text())
                        if isinstance(loaded, dict):
                            data = loaded
                    except Exception:
                        pass
                    for key in keys:
                        data[key] = {"at": now, "look": look}
                    # A pid in the temp name: four daemons write this file, and a
                    # shared temp path would let one clobber another mid-write.
                    tmp = CLAIMS_FILE.with_name(f"{CLAIMS_FILE.name}.{os.getpid()}.tmp")
                    tmp.write_text(json.dumps(data))
                    tmp.replace(CLAIMS_FILE)
                finally:
                    fcntl.flock(lock_file, fcntl.LOCK_UN)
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


def _plug_entries() -> list[dict]:
    """The living room lamp's smart plug, which is not on the Govee account
    and so has to be added to the catalogue by hand. No network call here:
    this is the catalogue, and reading the plug is snapshot()'s job."""
    if config.light_hidden(kasa.ALIAS):
        return []
    return [{"name": kasa.ALIAS, "id": f"kasa:{kasa.MAC}", "model": kasa.MODEL,
             "transport": "lan", "ip": None, "supports": ["turn"],
             "driver": "kasa"}]


def inventory(refresh: bool = False, room: str | None = None) -> list[dict]:
    """Every light Jarvis controls, with its room and the wire it answers on.

    A light in no room is dropped here, and here only. Everything downstream
    reads this list, so one filter keeps such a light out of scenes, out of
    "all lights", out of room state, and out of anything he can say.

    Nothing said means the bedroom, the same as every command. That default
    is not a convenience, it is the safety rule: ambient, echo, express,
    lightshow, voicelight and presets all read this list and then drive what
    is in it, so a catalogue that quietly reached the whole apartment would
    animate a living room Chris is sitting in. Pass config.EVERYWHERE to
    really mean every room.
    """
    if devmode.faking("lights"):
        out = [dict(d) for d in devmode.inventory()]
    else:
        on_lan = lan.discover(refresh=refresh)
        out = []
        for d in cloud.devices(refresh=refresh):
            if config.light_hidden(d["deviceName"]):
                continue
            lan_info = on_lan.get(d["device"])
            item = {
                "name": d["deviceName"],
                "id": d["device"],
                "model": d["model"],
                "transport": "lan" if lan_info else "cloud",
                "ip": lan_info["ip"] if lan_info else None,
                "supports": d.get("supportCmds", []),
                "driver": "govee",
            }
            # A light with no LAN Control that is paired over Matter
            # (homectl/matter.py) is still a "cloud" light to code that only
            # knows two ways to a light. apply() and get_state() take the
            # local way first when "matter" is here.
            node = None if lan_info else matter.node_for(d["device"])
            if node:
                item["matter"] = node
            out.append(item)
        out.extend(_plug_entries())
    for item in out:
        item.setdefault("driver", "govee")
        item["room"] = config.room_of(item["name"]) or config.DEFAULT_ROOM
        # A bulb in one of the floor lamps says which lamp (homectl/lamps.py),
        # so a page can show the lamp as one light.
        lamp = lamps.lamp_of(item["name"])
        if lamp:
            item["group"] = lamp
    want = config.resolve_room(room)
    if want != config.EVERYWHERE:
        out = [d for d in out if d["room"] == want]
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
    # The living room, added 2026-09-19. These words are safe to leave in one
    # flat table because a name is looked up inside a room first: "lamp" in
    # the bedroom is the bulb, and "lamp" in the living room is the Govee one,
    # with no argument between them.
    # Not "floor lamp": since 2026-10-09 the plug is the floor lamps' power,
    # and "turn off the floor lamp" cut it, taking the bulbs off the Wi-Fi.
    # Nothing switches the plug off but a press on it (lamps._BOTH_WORDS
    # now has the floor lamp, which means its bulbs).
    "Living room ikea lamp": ("ikea lamp", "the ikea lamp", "ikea", "plug",
                              "the plug", "smart plug"),
    "Living room lamp": ("living room lamp", "the living room lamp",
                         "arch lamp", "the arch lamp"),
    "living room TV light": ("living room tv", "living room tv light",
                             "living room backlight", "living room strip"),
}


def _alias_map() -> dict:
    """Every spoken word, flattened to the light it names."""
    out = {}
    for device, words in ALIASES.items():
        for word in words:
            out[_norm(word)] = _norm(device)
    return out


def resolve(name: str, refresh: bool = False, room: str | None = None,
            strict: bool = False) -> dict:
    """Find one light by any word Chris uses for it.

    `room` is looked in first and the rest of the apartment second, so a word
    that names a light in both rooms means the one he is talking about, and a
    word that names a light in only the other room still works instead of
    being refused.

    `strict` removes that second look. It is for a caller who is only allowed
    one room: the roommate's living room page, where reaching past the room
    is not a helpful convenience but the whole thing the page must not do.
    Asking for "Bedroom bulb" there is refused, not quietly granted.
    """
    if _norm(name) in config.EXCLUDED_LIGHTS:
        raise ValueError(f"{name} is switched out of service in .env, so "
                         "Jarvis cannot reach it.")
    if room is not None and config.resolve_room(room) != config.EVERYWHERE:
        here = _match(name, inventory(refresh=refresh, room=room),
                      or_none=not strict)
        if here is not None:
            return here
        # Nothing of that name in this room. Look at the rest of the
        # apartment rather than refusing: "turn off the ikea lamp" said in
        # bed is a sentence about the living room, and it should work.
        # Unless the caller is confined to this room, in which case the line
        # above has already raised and we never get here.
    hit = _match(name, inventory(refresh=refresh, room=config.EVERYWHERE),
                 or_none=True)
    if hit is not None:
        return hit
    # Only now is it worth asking whether this is a real light with no room.
    # Doing it first treated every spoken word Jarvis does not know, "lamp"
    # included, as a roomless light and refused it with the wrong reason.
    stray = _named_but_roomless(name, refresh=refresh)
    if stray:
        raise ValueError(f"{stray} is in no room, so Jarvis cannot reach it. "
                         "Rooms are set in homectl/config.py.")
    return _match(name, inventory(refresh=refresh, room=config.EVERYWHERE))


def _named_but_roomless(name: str, refresh: bool = False) -> str | None:
    """The real light of this name that no room claims, if there is one."""
    if devmode.faking("lights"):
        return None
    want = _norm(name)
    try:
        catalogue = cloud.devices(refresh=refresh)
    except Exception:
        return None
    for device in catalogue:
        real = device.get("deviceName", "")
        if _norm(real) == want and config.room_of(real) is None:
            return real
    return None


def _match(name: str, items: list[dict], or_none: bool = False) -> dict | None:
    """One light out of these. `or_none` returns None when the name matches
    nothing here, but still raises when it matches more than one: a word that
    is ambiguous in this room must not quietly reach into another."""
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
        if or_none:
            return None
        # The list Jarvis reads back should be the words that work, not the
        # strings a bulb was sold under.
        spoken = ", ".join(f"{d['name']} ({ALIASES[d['name']][0]})"
                           if d["name"] in ALIASES else d["name"]
                           for d in items)
        raise ValueError(f"No light matches {name!r}. Known: " + spoken)
    raise ValueError(f"{name!r} is ambiguous: " + ", ".join(d["name"] for d in hits))


def _lamp(word: str, room: str, strict: bool = False) -> list[dict]:
    """The bulbs of a floor lamp named as one light: "Left lamp" is its three
    bulbs, "the lamps" is all six (homectl/lamps.py). Empty when the word
    names no lamp. This room is looked in first and, unless the caller is
    confined to it, the rest of the apartment second, the way resolve() does.
    """
    here = None if room == config.EVERYWHERE else room
    names = lamps.members(word, here)
    if not names and not strict:
        names = lamps.members(word)
    if not names:
        return []
    found = {d["name"]: d for d in inventory(room=config.EVERYWHERE)}
    bulbs = [found[n] for n in names if n in found]
    if not bulbs:
        raise ValueError(f"{word} has no bulbs on the Govee account yet, so "
                         "Jarvis cannot reach it.")
    return bulbs


def targets(name: str | None, keep: str | list | None = None,
            room: str | None = None, strict: bool = False) -> list[dict]:
    """A single light by name, or every light in one room when name is 'all'.

    `room` is the room the command was meant for. Nothing means the bedroom,
    because that is where Chris and the microphone are, so a sleepy "turn off
    all the lights" cannot reach a living room he is sitting in. The words
    for the whole apartment are listed in config._EVERYWHERE_WORDS and have
    to be said on purpose.

    `keep` is the exception in a sentence like Chris's own "turn off all the
    other lights but the TV lights". Asked that on 2026-08-31 the room went
    completely dark and Burse said "All the lights are off except for the ones
    behind the TV." He had to make two calls to be right, made one, and had no
    way to know the second was missing.

    One call cannot half-obey. The exception rides with the command.
    """
    room = config.resolve_room(room)
    if strict and room == config.EVERYWHERE:
        raise ValueError("A caller confined to one room cannot ask for every "
                         "room.")
    if name is None or str(name).strip().lower() in ("all", "*", "everything"):
        picked = inventory(room=room)
    else:
        picked = _lamp(name, room, strict) or [resolve(name, room=room, strict=strict)]
    if not keep:
        return picked
    words = [keep] if isinstance(keep, str) else list(keep)
    spared = set()
    for word in words:
        if not str(word).strip():
            continue
        lamp = _lamp(str(word), room, strict)
        if lamp:
            spared.update(_norm(d["name"]) for d in lamp)
            continue
        try:
            spared.add(_norm(resolve(str(word), room=room,
                                     strict=strict)["name"]))
        except ValueError:
            # A name for nothing in this room. Say so rather than turning off
            # the light he was protecting: this is the one argument where
            # ignoring a typo does the exact damage it was there to prevent.
            raise
    return [d for d in picked if _norm(d["name"]) not in spared]


def _found_again(light: dict) -> dict:
    """The light on the wifi, when the LAN map lost it and it still answers
    at its last address (lan.recover). Govee's cloud is no second way for
    every light: on 2026-11-05 it had lost the bedroom's bars and bulb, and
    a map that dropped them left both "not answering" on the wifi they were
    on. The light goes back on the map, so the next look reaches it too."""
    if light.get("transport") == "lan" or light.get("driver", "govee") != "govee":
        return light
    # Read here, not through devmode.faking, which tests switch off: a
    # laptop's var/ holds the bedroom's real addresses, and a test would
    # then send a real light a real command.
    if devmode.ACTIVE and "lights" not in devmode._REAL:
        return light
    try:
        back = lan.recover(light["id"])
    except Exception:
        back = None
    return dict(light, transport="lan", ip=back["ip"]) if back else light


def apply(light: dict, on: bool | None = None, brightness: int | None = None,
          color: str | None = None, color_temp: int | None = None,
          fade_s: float | None = None) -> dict:
    """Push a change to one light. LAN is fire-and-forget; cloud reports errors.

    `fade_s` glides the change over that many seconds instead of jumping
    (homectl/fade.py). A light on Govee's cloud and the plug still jump."""
    # Govee accepts brightness 1..100. Expose the room-scale contract users
    # expect: zero is fully dark, so translate it to power-off instead of
    # clamping it up to a visible one percent.
    if brightness is not None and int(brightness) <= 0:
        on, brightness = False, None
    if light.get("driver") != "kasa":
        if brightness is not None:
            fade.forget(light["name"])
        elif on is not False and (on is True or color or color_temp is not None):
            # A light that glided off sits at its lowest level. An "on" that
            # names no level brings back the level it had.
            back = fade.resume_level(light["name"])
            if back:
                brightness = back
                fade.forget(light["name"])
    if on is False and light.get("driver") == "kasa":
        # The lamps' power goes off. power_lamps trusted "on" for 30 s after
        # it last looked, so a lamp command in that time went to bulbs with
        # no power (2026-10-21 audit).
        _power_cut()
    if devmode.faking("lights"):
        return devmode.apply_light(light["name"], on=on, brightness=brightness,
                                   color=color, color_temp=color_temp)
    if light.get("driver") == "kasa":
        return _apply_plug(light, on=on, brightness=brightness,
                           color=color, color_temp=color_temp)
    light = _found_again(light)
    use_lan = light["transport"] == "lan"
    applied, errors = [], []

    if use_lan and fade_s and fade_s > 0 and light.get("ip"):
        try:
            rgb = parse_colour(color) if color else None
            done = fade.glide(light, on=on, brightness=brightness, rgb=rgb,
                              kelvin=int(color_temp) if color_temp is not None and not rgb else None,
                              seconds=fade_s)
            return {"light": light["name"], "via": "lan", "applied": done,
                    "errors": [], "ok": True, "fade_s": fade_s}
        except Exception as e:
            return {"light": light["name"], "via": "lan", "applied": [],
                    "errors": [str(e)], "ok": False}

    if not use_lan and light.get("matter"):
        settle = False
        for let_go in _feeders:
            try:
                settle = bool(let_go(light["name"])) or settle
            except Exception:
                pass
        done = _apply_matter(light, on, brightness, color, color_temp, settle=settle,
                             fade_s=fade_s)
        if done is not None:
            return done
        # The bulb did not answer over Matter. Govee's cloud is still a way.

    if not use_lan:
        # Govee accepts commands for offline lights and returns Success, so check
        # first rather than reporting a change that never happened.
        try:
            probe = cloud.state(light["id"], light["model"])
        except Exception:
            # No internet, a timeout, the day's budget spent. Raised here it
            # ended a whole look after its other lights were sent, with no
            # claims, no TV half and a 500 (2026-10-21 audit). The commands
            # below report their own failure.
            probe = {}
        offline = any(p.get("online") is False
                      for p in (probe.get("data") or {}).get("properties", []))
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


# Whoever feeds a Matter bulb a moving colour (a light show) says so here, so
# that a change from anyone else finds the bulb at rest. A bulb in a show is
# always in the middle of a fade, and a level sent into a fade is lost: on
# the six lamp bulbs, 2026-10-12, a level and a colour sent into a fade came
# out right 3 times of 30, and 30 of 30 once the fade was stopped first.
_feeders: list = []


def before_matter(let_go) -> None:
    """Call `let_go(name)` before a change goes to a Matter bulb. It must
    stop feeding that bulb, end its fade, and send it nothing more. It
    answers True when it stopped a fade on that bulb a moment ago: the
    colour is then sent twice (see _apply_matter)."""
    if let_go not in _feeders:
        _feeders.append(let_go)


def _apply_matter(light: dict, on, brightness, color, color_temp, settle: bool = False,
                  fade_s: float | None = None) -> dict | None:
    """One change over Matter, the local way to a bulb with no LAN Control.
    None when the bulb did not take it, so the caller can use the cloud.

    The parts of one change go out one after the other, level first, with
    matter.GAP_S between them. Sent side by side, the bulb answers "ok" to
    both and draws only the second (homectl/matter.py, GAP_S): a look left a
    lamp at the wrong brightness that way.

    `settle` is for a bulb whose fade was stopped a moment ago. Such a bulb
    can take a colour's hue and keep the saturation it had, and still
    answer "ok" (2026-10-12: one bulb of 36 after a show). The same colour
    again is no change to the bulb, so it does nothing. A colour one step
    off, and then the colour, are two real changes: right 30 times of 30.

    `fade_s` uses the bulb's own fade. The level fades first, and the colour
    is sent once the level has landed, in a thread: a colour sent into a
    level's fade is a change of another kind sent before the first is drawn
    (GAP_S). A glide to off fades the level down and then switches off."""
    node = light["matter"]
    turn_no = fade.take(light["name"])
    if fade_s and fade_s > 0:
        return _fade_matter(light, node, turn_no, on, brightness, color, color_temp, settle, fade_s)
    turning_on = on is True or (on is None and (brightness is not None or color or color_temp))
    jobs: list[tuple[str, object]] = []
    if on is False:
        jobs.append(("off", lambda: matter.turn(node, False)))
    else:
        if brightness is not None:
            b = max(1, min(100, int(brightness)))
            jobs.append((f"brightness={b}", lambda: matter.brightness(node, b)))    # switches it on too
        elif turning_on:
            jobs.append(("on", lambda: matter.turn(node, True)))
        if color:
            rgb = parse_colour(color)
            if settle:
                hue, sat = matter.hue_sat(*rgb)
                near = sat - 3 if sat >= 3 else sat + 3
                jobs.append(("", lambda: matter.color_hs(node, hue, near)))
            jobs.append((f"color={color}", lambda: matter.color(node, *rgb)))
        elif color_temp is not None:
            jobs.append((f"{color_temp}K", lambda: matter.color_temp(node, int(color_temp))))
    for i, (label, send) in enumerate(jobs):
        if i:
            time.sleep(matter.GAP_S)
        try:
            if not send():
                return None
        except Exception:
            return None
    applied = (["on"] if turning_on and brightness is not None else []) + [label for label, _ in jobs if label]
    return {"light": light["name"], "via": "matter", "applied": applied, "errors": [], "ok": True}


def _fade_matter(light: dict, node: dict, turn_no: int, on, brightness, color, color_temp,
                 settle: bool, fade_s: float) -> dict | None:
    """A lamp bulb's change with its own fade. The first part is sent before
    this answers, so a bulb that does not take it still falls back to the
    cloud. The rest waits for the first to land."""
    secs = fade_s if fade_s >= fade.LONG_S else min(fade_s, fade.MATTER_MAX_S)
    turning_on = on is True or (on is None and (brightness is not None or color or color_temp))
    first: list[tuple[str, object]] = []
    then: list[tuple[str, object]] = []
    if on is False:
        try:
            fade.remember(light["name"], (matter.state(node) or {}).get("brightness"))
        except Exception:
            pass
        first.append(("", lambda: matter.brightness(node, 1, fade_s=secs)))
        then.append(("off", lambda: matter.turn(node, False)))
    else:
        if brightness is not None:
            b = max(1, min(100, int(brightness)))
            first.append((f"brightness={b}", lambda: matter.brightness(node, b, fade_s=secs)))
        elif turning_on:
            first.append(("on", lambda: matter.turn(node, True)))
        hue: list[tuple[str, object]] = []
        if color:
            rgb = parse_colour(color)
            if settle:
                h, sat = matter.hue_sat(*rgb)
                near = sat - 3 if sat >= 3 else sat + 3
                hue.append(("", lambda: matter.color_hs(node, h, near)))
            hue.append((f"color={color}", lambda: matter.color(node, *rgb, fade_s=secs)))
        elif color_temp is not None:
            hue.append((f"{color_temp}K", lambda: matter.color_temp(node, int(color_temp), fade_s=secs)))
        if first:
            then = hue
        else:
            first = hue
    for i, (_, send) in enumerate(first):
        if i:
            time.sleep(matter.GAP_S)
        try:
            if not send():
                return None
        except Exception:
            return None
    if then:
        wait = secs if first and first[-1][0] != "on" else 0.0

        def rest() -> None:
            time.sleep(wait + matter.GAP_S)
            for i, (_, send) in enumerate(then):
                if not fade.holds(light["name"], turn_no):
                    return
                if i:
                    time.sleep(matter.GAP_S)
                try:
                    if not send():
                        return
                except Exception:
                    return

        threading.Thread(target=rest, daemon=True, name="fade-matter").start()
    labels = [label for label, _ in first + then if label]
    if turning_on and brightness is not None:
        labels.insert(0, "on")
    return {"light": light["name"], "via": "matter", "applied": labels, "errors": [],
            "ok": True, "fade_s": secs}


def _apply_plug(light: dict, on: bool | None = None,
                brightness: int | None = None, color: str | None = None,
                color_temp: int | None = None) -> dict:
    """The plug has one knob. A room command that also asks for a colour is
    not an error here: the plug does the part it can and says plainly which
    part it could not, so "make the room warm and dim" still switches it on
    instead of failing the whole room."""
    if on is None and (brightness is not None or color or color_temp):
        on = True
    skipped = [word for word, asked in
               (("brightness", brightness is not None), ("colour", bool(color)),
                ("white", color_temp is not None)) if asked]
    out = {"light": light["name"], "via": "kasa", "applied": [],
           "errors": [], "ok": True}
    if skipped:
        out["ignored"] = skipped
        out["note"] = (f"{light['name']} is a plug: it switches on and off and "
                       f"cannot change {', '.join(skipped)}.")
    if on is None:
        return out
    try:
        kasa.set_on(bool(on))
        out["applied"].append("on" if on else "off")
    except Exception as e:
        out["errors"].append(str(e))
        out["ok"] = False
    return out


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
              keep: str | list | None = None, room: str | None = None,
              strict: bool = False, fade_s: float | None = None, verify: bool = True, **kw) -> dict:
    """Set one light, or every light in one room, sparing any named in `keep`.

    `room` defaults to the bedroom, so "all" never reaches a room Chris did
    not name. claim_look=False marks this as a hand-back rather than a
    command: express._restore passes it so putting a borrowed look back does
    not read as Chris choosing that look.

    verify=False answers without reading the light back. The phone passes it
    (`quick`): it reads the whole room again itself a moment later, and the
    read back held every answer 0.2 s or more, which set the pace of a drag
    (Chris, 2026-12-18: "no latency between a button press and the
    lights")."""
    # A command that asks for nothing changes nothing, and it must not count
    # as Chris choosing a look: on 2026-10-10 a fault in the phone page sent
    # one on every tab press, and each wiped what the room's lights wore.
    if all(v is None for v in kw.values()):
        return {"ok": False, "error": "Nothing to set: say on, a brightness or a colour."}
    picked = targets(name, keep, room=room, strict=strict)
    woke = False
    if len(picked) > 1 and _turns_off(kw):
        # "All off" leaves the lamp's plug on (see feeds_lamps).
        picked = [t for t in picked if not feeds_lamps(t)]
    elif not _turns_off(kw) and any(t.get("group") for t in picked):
        woke = power_lamps(next(t["room"] for t in picked if t.get("group")))
    if not picked:
        where = config.resolve_room(room)
        if keep:
            return {"ok": False, "error": f"{name!r} minus {keep!r} is no "
                                          "lights at all, so nothing changed"}
        return {"ok": False, "error": f"There are no lights in the {where} to "
                                      "change, so nothing changed"}
    observed = None
    glide = {"fade_s": fade_s} if fade_s else {}
    if len(picked) == 1:
        results = [apply(picked[0], **kw, **glide)]
        # One light: cheap to read back what the room actually did. "All"
        # stays unverified for now; a probe per bulb would slow the slowest
        # path further, and one bulb is where the lies were caught. A light
        # still gliding would read as wrong, so it is not read.
        if not fade_s and verify:
            observed = _read_back(picked[0], kw)
    else:
        # "all" used to walk the room one light at a time, so the slowest
        # light (the cloud one, which pays a probe and a control call) set the
        # pace for every other. They are independent devices; treat them so.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(picked)) as pool:
            results = list(pool.map(lambda t: apply(t, **kw, **glide), picked))
    if claim_look:
        claim((t["name"] for t in picked), look=kw)
        # Chris moving a light by hand pauses the ambient mood schedule.
        config.hand_on_lights(picked[0].get("room"))
    out = {"ok": all(r["ok"] for r in results), "results": results}
    if observed is not None:
        out["observed"] = observed
    if woke:
        again_soon([(t, kw) for t in picked if t.get("group")])
        out["note"] = LAMPS_WAKING
    return out


def set_gradient(name: str, colours: list[str], room: str | None = None, strict: bool = False,
                 brightness: int | None = None, fade_s: float | None = None) -> dict:
    """Give a floor lamp a gradient: its bulbs from top to bottom take the
    colours from first to last, spread evenly, so two colours on three bulbs
    put their mix in the middle. "the lamps" gives every lamp the same.

    A stop written as a white, "2700k", is a plain white of that warmth. A
    bulb that lands on it is set as a white, which is the bulb's own white
    light and not a mix of its colours. The phone's gradients end in one,
    so the bottom bulb of a lamp is a natural white (Chris, 2026-10-10).

    A lamp's bulbs shine through one shade, so neighbouring colours read as
    one gradient. This is the one command for it: the bulbs are set side by
    side and each is marked as set by hand, like any light command."""
    whites: dict[int, int] = {}
    stops = []
    for c in colours:
        if not str(c).strip():
            continue
        white = re.fullmatch(r"(\d{4})\s*k", str(c).strip().lower())
        if white:
            whites[len(stops)] = max(2000, min(6500, int(white.group(1))))
            stops.append(tuple(devmode.kelvin_to_rgb(whites[len(stops)])))
        else:
            stops.append(parse_colour(c))
    if not stops:
        return {"ok": False, "error": "A gradient needs at least one colour."}
    picked = _lamp(name, config.resolve_room(room), strict)
    if not picked:
        return {"ok": False, "error": f"{name} is not a floor lamp, so it cannot take a gradient."}
    where = {b["name"]: b for b in lamps.bulbs()}
    by_lamp: dict[str, list[dict]] = {}
    for bulb in picked:
        by_lamp.setdefault(bulb["group"], []).append(bulb)
    looks: list[tuple[dict, dict]] = []
    for bulbs in by_lamp.values():
        every = sorted((b for b in where.values() if b["lamp"] == bulbs[0]["group"]), key=lambda b: b["y"])
        for bulb in bulbs:
            place = next((i for i, b in enumerate(every) if b["name"] == bulb["name"]), 0)
            at = place / (len(every) - 1) * (len(stops) - 1) if len(every) > 1 else 0.0
            lo = min(int(at), len(stops) - 1)
            hi, f = min(lo + 1, len(stops) - 1), at - lo
            rgb = tuple(round(stops[lo][i] + (stops[hi][i] - stops[lo][i]) * f) for i in range(3))
            kw = {"on": True, "color": "%02x%02x%02x" % rgb}
            if f < 1e-6 and lo in whites:
                kw = {"on": True, "color_temp": whites[lo]}
            if brightness is not None:
                kw["brightness"] = max(1, min(100, int(brightness)))
            looks.append((bulb, kw))
    woke = power_lamps(picked[0]["room"])
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=len(looks)) as pool:
        results = list(pool.map(lambda pair: apply(pair[0], **pair[1], fade_s=fade_s), looks))
    for bulb, kw in looks:
        claim([bulb["name"]], look=kw)
    config.hand_on_lights(picked[0].get("room"))
    out = {"ok": all(r["ok"] for r in results), "results": results}
    if woke:
        again_soon(looks)
        out["note"] = LAMPS_WAKING
    return out


# ------------------------------------------------------- the lamps' power
# One floor lamp is plugged into the TP-Link plug ("Living room ikea lamp").
# The plug was that lamp's only switch while it held plain bulbs. With smart
# bulbs in it the plug is the bulbs' power: a bulb behind a plug that is off
# is off the Wi-Fi, takes nothing, and comes back seconds after the power
# does, wearing a look of its own. So once the lamp bulbs are in the room:
#
# - Nothing switches the plug off but a press on the plug itself. "All off"
#   and a look turn the bulbs off and leave the power on.
# - Anything that lights a lamp bulb switches the plug on first if it is off,
#   and sends the bulbs their look again once they have had time to wake.

LAMPS_WAKING = ("The lamp's plug was off. It is on now, and its bulbs take a "
                "few seconds to wake.")
POWER_WAIT_S = 0.7      # how long a command waits to hear from the plug
POWER_TRUST_S = 30.0    # a plug seen on this recently is not asked again
BULB_WAKE_S = 8.0       # power on to a bulb back on the Wi-Fi
_power_seen_on = 0.0
_power_on_at = 0.0      # when this process switched the plug on: its bulbs wake for BULB_WAKE_S after
_power_lock = threading.Lock()      # six bulbs set at once ask the plug once


def _power_cut() -> None:
    """The plug is being switched off: what was seen of it is old."""
    global _power_seen_on, _power_on_at
    with _power_lock:
        _power_seen_on = _power_on_at = 0.0


def _turns_off(kw: dict) -> bool:
    level = kw.get("brightness")
    return kw.get("on") is False or (level is not None and int(level) <= 0)


def feeds_lamps(light: dict) -> bool:
    """True for the plug once smart bulbs are in the room's floor lamps."""
    if light.get("driver") != "kasa":
        return False
    return any(d.get("group") for d in inventory(room=light.get("room")))


def power_lamps(room: str | None = None) -> bool:
    """Switch the lamps' plug on if it is off. True when it had to.

    The plug is asked for its state on the local network and given
    POWER_WAIT_S to answer. A plug that says nothing in that time is left
    alone: a lamp command must not wait eight seconds on a plug that is
    unplugged.

    The plug is trusted for POWER_TRUST_S once it is seen on. A caller in
    the first BULB_WAKE_S after this process switched it on hears True
    too: the bulbs are still coming back on the Wi-Fi, and its command
    needs sending again (again_soon). Before 2026-10-21 only the first
    caller heard it, and the others' commands reached bulbs that were still
    booting (audit)."""
    global _power_seen_on, _power_on_at
    plug = next((d for d in inventory(room=room) if feeds_lamps(d)), None)
    if plug is None:
        return False
    with _power_lock:
        if time.time() - _power_on_at < BULB_WAKE_S:
            return True
        if time.time() - _power_seen_on < POWER_TRUST_S:
            return False
        heard: dict = {}
        ask = threading.Thread(
            target=lambda: heard.update(get_state(plug["name"], room=plug["room"])),
            daemon=True)
        ask.start()
        ask.join(POWER_WAIT_S)
        if not heard.get("reachable", False):
            return False
        if not heard.get("on") and not apply(plug, on=True)["ok"]:
            return False
        _power_seen_on = time.time()
        if not heard.get("on"):
            _power_on_at = _power_seen_on
        return not heard.get("on")


def again_soon(looks: list[tuple[dict, dict]], wait: float | None = None) -> None:
    """Send each bulb its look once more when it has had time to wake.

    A bulb whose power has just come on is not on the Wi-Fi yet, so the
    command that woke it was lost. A bulb that got a newer command in the
    meantime keeps the newer one. A bulb whose claim is gone is left alone
    too: the pretend room was reset, and the next test owns it."""
    stamped = {t["name"]: claimed_at(t["name"]) for t, _ in looks}

    def work() -> None:
        time.sleep(BULB_WAKE_S if wait is None else wait)
        for target, look in looks:
            if claimed_at(target["name"]) != stamped[target["name"]]:
                continue
            try:
                apply(target, **look)
            except Exception:
                pass

    if looks:
        threading.Thread(target=work, daemon=True, name="lamps-wake").start()


def snapshot(room: str | None = None) -> list[dict]:
    """Every light in one room and how it looks right now.

    `room` defaults to every room, because a snapshot is a readout and not a
    command: showing Chris a light he did not ask about is harmless, while
    switching one off is not.

    `inventory()` is the catalogue. It names the bulbs and says nothing about
    what they are doing, and for a while that catalogue was what the live
    session's `room_state` handed the model. Asked "are any lights on" with
    three lights on at 85%, he answered "nah, looks like everything's off",
    because there was nothing in front of him to read and a guess reads
    exactly like an answer. Anything that reports the room reads this.
    """
    out = []
    for target in inventory(room=config.EVERYWHERE if room is None else room):
        entry = {"name": target["name"], "id": target["id"],
                 "transport": target["transport"], "room": target["room"],
                 "supports": target.get("supports", [])}
        if target.get("group"):
            entry["group"] = target["group"]
        # A light the Mini reaches directly (the local network, or Matter)
        # can follow a finger. One on Govee's cloud gets a change when the
        # finger lifts: the cloud allows a light ten changes a minute.
        if target["transport"] != "cloud" or target.get("matter"):
            entry["local"] = True
        try:
            state = get_state(target["name"], room=target["room"])
        except Exception as e:
            entry.update(reachable=False, error=str(e))
            out.append(entry)
            continue
        if state.get("transport") == "lan" and entry["transport"] == "cloud":
            entry.update(transport="lan", local=True)      # found again on the wifi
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


def get_state(name: str, room: str | None = None, live: bool = False) -> dict:
    """What a light shows. A lamp bulb is read from the Matter server's
    copy, which is quick, and can be two minutes old with nothing to say so
    (design/LAMPS.md). `live` asks the bulb itself, and when it does not
    answer, Govee, which says what its light shows: never the copy. For a
    look that is kept (a lamp theme, a saved look), not for a page that
    asks every few seconds."""
    light = resolve(name, room=room)
    if devmode.faking("lights"):
        return devmode.light_state(light["name"])

    if light.get("driver") == "kasa":
        try:
            return kasa.state()
        except Exception as e:
            return {"name": light["name"], "transport": "lan",
                    "reachable": False, "online": False, "error": str(e)}

    # A LAN device must be read over LAN. Govee's cloud never sees LAN commands,
    # so its /devices/state keeps reporting the last cloud-set value forever.
    light = _found_again(light)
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

    if light.get("matter"):
        st = matter.state(light["matter"], live=live)
        if st is not None:
            return dict(st, name=light["name"], transport="matter", reachable=True, online=True)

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

