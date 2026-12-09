"""Named room looks.

This module is now a thin front for `presets`, which owns the real store in
var/presets.json. SCENES below is only the seed: the first time the store is
read it is filled from here, and after that Chris owns every preset from the
phone panel. Nothing else in the codebase needs to know that moved, because
`list_scenes`, `apply_scene`, and `current` still mean what they always did.

A preset can also take over the TV: "stage" pushes a stage kind to the kiosk
page and "tv_brightness" moves the panel backlight. Leaving such a preset puts
both back.
"""
from __future__ import annotations

from . import config, firetv, presets

# Values are matched loosely against light names, so "*" means every light in
# the room the look is applied to, never the whole apartment.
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


# The living room's own looks, seeded once like the bedroom's above. The Arch
# lamp (a colour bulb), the strip behind the TV, the two floor lamps beside
# it with three colour bulbs each (2026-10-09, homectl/lamps.py), and the
# plug one floor lamp is on. Keys name each light in full, because "lamp"
# alone would match all of them. A key is matched inside a light's name, so
# "Left lamp" is that lamp's three bulbs and "lamp top" is the top bulb of
# both lamps.
#
# The plug only switches, and since the bulbs went in it is their power: a
# look that says "off" for it turns nothing off (lights.feeds_lamps).
_LAMP, _STRIP, _IKEA = "Living room lamp", "living room TV light", "Living room ikea lamp"
_LEFT, _RIGHT = "Left lamp", "Right lamp"
_TOP, _MIDDLE, _BOTTOM = "lamp top", "lamp middle", "lamp bottom"
LAMP_KEYS = (_LEFT, _RIGHT, _TOP, _MIDDLE, _BOTTOM)
# A lamp is a tall white shade with three bulbs behind it, so the light of one
# bulb runs into the next. Three neighbouring colours read as one gradient up
# the shade. Three unrelated colours read as three blocks, and Chris called
# that look dumb (2026-10-10). So a look gives the three bulbs colours that
# sit next to each other, both lamps the same, and the strip and the Arch
# lamp a colour from the same family.
FOOT_K = 2700       # the bottom bulb of a lamp: the white of a plain light bulb


def _gradient(top: str, middle: str, brightness: int, foot: int = FOOT_K) -> dict:
    """A lamp's three bulbs. Chris, 2026-10-10: "start with white at the
    bottom or a light natural lightbulb color and then continue with the
    gradients at the top." So the bottom bulb is a plain warm white, and the
    colour begins at the middle bulb and deepens at the top."""
    return {_TOP: {"on": True, "brightness": brightness, "color": top},
            _MIDDLE: {"on": True, "brightness": brightness, "color": middle},
            _BOTTOM: {"on": True, "brightness": brightness, "color_temp": foot}}


def _all_colour(top: str, middle: str, bottom: str, brightness: int) -> dict:
    return {_TOP: {"on": True, "brightness": brightness, "color": top},
            _MIDDLE: {"on": True, "brightness": brightness, "color": middle},
            _BOTTOM: {"on": True, "brightness": brightness, "color": bottom}}


# The first gradients (store version 5) were colour on all three bulbs. A
# store that still holds exactly these moves to the white foot (version 6).
BEFORE_WHITE_FOOT = {
    "living_room_hangout": _all_colour("ffd9a8", "ffbe7a", "ffa04e", 70),
    "living_room_chill": _all_colour("ffae54", "ff7a2e", "ff4a1e", 28),
    "living_room_game": _all_colour("2f7bff", "5a45ff", "9a30ff", 50),
    "living_room_party": _all_colour("8a3cff", "dc32e6", "ff2d7a", 90),
}


# What the lamps, the strip and the Arch lamp wore in the looks before the
# gradients, so a store that still holds exactly these can be moved on
# (presets._migrate, version 5).
BEFORE_GRADIENTS = {
    "living_room_hangout": {_LEFT: {"on": True, "brightness": 65, "color_temp": 2700},
                            _RIGHT: {"on": True, "brightness": 65, "color_temp": 2700}},
    "living_room_chill": {_LEFT: {"on": True, "brightness": 22, "color_temp": 2200},
                          _RIGHT: {"on": True, "brightness": 22, "color_temp": 2200}},
    "living_room_game": {_STRIP: {"on": True, "brightness": 60, "color": "b026ff"},
                         _TOP: {"on": True, "brightness": 45, "color": "3c32ff"},
                         _MIDDLE: {"on": True, "brightness": 45, "color": "b026ff"},
                         _BOTTOM: {"on": True, "brightness": 45, "color": "ff2d95"}},
    "living_room_party": {_LAMP: {"on": True, "brightness": 80, "color": "ff2d95"},
                          _STRIP: {"on": True, "brightness": 80, "color": "00c8ff"},
                          _TOP: {"on": True, "brightness": 85, "color": "ff2d95"},
                          _MIDDLE: {"on": True, "brightness": 85, "color": "00c8ff"},
                          _BOTTOM: {"on": True, "brightness": 85, "color": "b026ff"}},
}

LIVING_ROOM_SCENES: dict[str, dict] = {
    "living_room_movie": {
        "label": "Movie",
        "desc": "a low blue glow behind the TV, lamps off",
        "lights": {_STRIP: {"on": True, "brightness": 20, "color": "3a2cff"},
                   _LAMP: {"on": False}, _IKEA: {"on": False},
                   _LEFT: {"on": False}, _RIGHT: {"on": False}},
    },
    "living_room_hangout": {
        "label": "Hangout",
        "desc": "warm and bright enough to talk, the lamps white at the foot rising to amber",
        "lights": {_LAMP: {"on": True, "brightness": 70, "color_temp": 2700},
                   _STRIP: {"on": True, "brightness": 45, "color": "ff8a3c"},
                   _IKEA: {"on": True},
                   **_gradient("ff9a45", "ffc27a", 70)},
    },
    "living_room_chill": {
        "label": "Chill",
        "desc": "low and warm, the lamps white at the foot rising to ember",
        "lights": {_LAMP: {"on": True, "brightness": 25, "color_temp": 2200},
                   _STRIP: {"on": True, "brightness": 15, "color": "ff6a2a"},
                   _IKEA: {"on": False},
                   **_gradient("ff4a1e", "ff8a3c", 28)},
    },
    "living_room_game": {
        "label": "Game",
        "desc": "the lamps white at the foot rising to blue and violet, violet behind the TV",
        "lights": {_STRIP: {"on": True, "brightness": 60, "color": "7a35ff"},
                   _LAMP: {"on": True, "brightness": 12, "color_temp": 2700},
                   _IKEA: {"on": False},
                   **_gradient("7a35ff", "5a8cff", 50)},
    },
    "living_room_party": {
        "label": "Party",
        "desc": "the lamps white at the foot rising to pink and violet, everything bright",
        "lights": {_LAMP: {"on": True, "brightness": 80, "color": "ff3d9a"},
                   _STRIP: {"on": True, "brightness": 80, "color": "c83cff"},
                   _IKEA: {"on": True},
                   **_gradient("b040ff", "ff5cd0", 90)},
    },
    "living_room_bright": {
        "label": "Bright",
        "desc": "everything on, bright neutral white, for cleaning or finding things",
        "lights": {_LAMP: {"on": True, "brightness": 100, "color_temp": 4000},
                   _STRIP: {"on": True, "brightness": 100, "color_temp": 4000},
                   _IKEA: {"on": True},
                   _LEFT: {"on": True, "brightness": 100, "color_temp": 4000},
                   _RIGHT: {"on": True, "brightness": 100, "color_temp": 4000}},
    },
    "living_room_off": {
        "label": "Off",
        "desc": "every living room light off",
        "lights": {"*": {"on": False}},
    },
}


def list_scenes(room: str | None = None) -> list[dict]:
    """One room's looks. Nothing said means the bedroom."""
    return [{"name": p["name"], "label": p["label"], "desc": p["desc"]}
            for p in presets.all_presets(room)]


def apply_scene(name: str, chosen: bool = True,
                room: str | None = None, tv: bool = True) -> dict:
    """A look, in one room. Nothing said means the bedroom. `tv=False`:
    the lights only (presets.apply)."""
    return presets.apply(name, chosen=chosen, room=room, tv=tv)


def current(room: str | None = None) -> str | None:
    """The look a room is wearing. Each room wears its own: showing the
    living room "Night" because the bedroom is in Night is a lie the page
    told on its first afternoon."""
    state = config.read_state()
    where = config.resolve_room(room)
    wearing = state.get("room_scenes") or {}
    if where in wearing:
        return wearing[where]
    # The bedroom's look was a single key long before rooms existed.
    return state.get("scene") if where == config.DEFAULT_ROOM else None
