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


# The living room's own looks, seeded once like the bedroom's above. Two Govee
# lights (the lamp, a colour bulb, and the strip behind the TV) and the IKEA
# lamp on a plug, which only switches. Keys name each light in full, because
# "lamp" alone would also match the IKEA lamp.
_LAMP, _STRIP, _IKEA = "Living room lamp", "living room TV light", "Living room ikea lamp"
LIVING_ROOM_SCENES: dict[str, dict] = {
    "living_room_movie": {
        "label": "Movie",
        "desc": "a low blue glow behind the TV, lamps off",
        "lights": {_STRIP: {"on": True, "brightness": 20, "color": "3a2cff"},
                   _LAMP: {"on": False}, _IKEA: {"on": False}},
    },
    "living_room_hangout": {
        "label": "Hangout",
        "desc": "warm and bright enough to talk, for having people over",
        "lights": {_LAMP: {"on": True, "brightness": 70, "color_temp": 2700},
                   _STRIP: {"on": True, "brightness": 45, "color": "ff8a3c"},
                   _IKEA: {"on": True}},
    },
    "living_room_chill": {
        "label": "Chill",
        "desc": "low warm light for winding down on the couch",
        "lights": {_LAMP: {"on": True, "brightness": 25, "color_temp": 2200},
                   _STRIP: {"on": True, "brightness": 15, "color": "ff6a2a"},
                   _IKEA: {"on": False}},
    },
    "living_room_game": {
        "label": "Game",
        "desc": "vivid purple behind the TV, the lamp barely on",
        "lights": {_STRIP: {"on": True, "brightness": 60, "color": "b026ff"},
                   _LAMP: {"on": True, "brightness": 12, "color_temp": 2700},
                   _IKEA: {"on": False}},
    },
    "living_room_party": {
        "label": "Party",
        "desc": "pink lamp and blue TV light, colourful and loud",
        "lights": {_LAMP: {"on": True, "brightness": 80, "color": "ff2d95"},
                   _STRIP: {"on": True, "brightness": 80, "color": "00c8ff"},
                   _IKEA: {"on": True}},
    },
    "living_room_bright": {
        "label": "Bright",
        "desc": "everything on, bright neutral white, for cleaning or finding things",
        "lights": {_LAMP: {"on": True, "brightness": 100, "color_temp": 4000},
                   _STRIP: {"on": True, "brightness": 100, "color_temp": 4000},
                   _IKEA: {"on": True}},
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
                room: str | None = None) -> dict:
    """A look, in one room. Nothing said means the bedroom."""
    return presets.apply(name, chosen=chosen, room=room)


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
