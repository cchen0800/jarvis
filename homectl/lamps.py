"""The two floor lamps beside the living room TV: six bulbs, read as two lamps.

Chris, 2026-10-09: "I just bought 6 of these Govee lights for the two living
room lamps by the TV." Each lamp holds three small colour bulbs, one above the
other, behind a white pleated shade. To the Govee account they are six
separate lights. To Chris they are two lamps, so that is what a name, a look
and the phone show: "Left lamp" means its three bulbs.

The bulbs are also six points on the wall, three up each side of the TV. A
light show (homectl/wallshow.py) paints the wall as one picture, and each bulb
takes the colour of the picture where it sits.

Everything here is read from data/lamps.json through homectl/config.py.
"""
from __future__ import annotations

from . import config

# Every bulb of both lamps at once.
BOTH = "Lamps"
_BOTH_WORDS = ("lamps", "the lamps", "both lamps", "floor lamps",
               "the floor lamps", "tall lamps", "the tall lamps",
               "floor lamp", "the floor lamp")


def _norm(s: str) -> str:
    return "".join(c for c in str(s).lower() if c.isalnum())


def lamps() -> list[dict]:
    return config.LAMPS


def bulbs(room: str | None = None) -> list[dict]:
    """Every bulb, top to bottom, the left lamp first: {name, lamp, room,
    x, y, device}."""
    out = []
    for lamp in lamps():
        where = lamp.get("room") or config.LIVING_ROOM
        if room is not None and where != room:
            continue
        for bulb in lamp.get("bulbs") or []:
            out.append({"name": bulb["name"], "lamp": lamp["name"], "room": where,
                        "x": float(lamp.get("x", 0.5)), "y": float(bulb.get("y", 0.5)),
                        "device": bulb.get("device")})
    return out


def lamp_of(name: str) -> str | None:
    """The lamp this bulb is in, or None for a light that is not a lamp bulb."""
    want = _norm(name)
    for bulb in bulbs():
        if _norm(bulb["name"]) == want:
            return bulb["lamp"]
    return None


# One place in every lamp: "lamp top" is the top bulb of each lamp. The
# looks use the same three names for what a place wears (scenes._TOP), and
# the phone's Lamps screen sends them to set a place in both lamps at once.
PLACES = ("top", "middle", "bottom")


def members(word: str, room: str | None = None) -> list[str]:
    """The bulbs a word names: one lamp's three, all six for "the lamps", or
    one place in every lamp for "lamp top", "lamp middle" and "lamp bottom".
    Empty when the word names no lamp (in this room, when one is given)."""
    want = _norm(word)
    here = bulbs(room)
    if want in {_norm(w) for w in _BOTH_WORDS}:
        return [b["name"] for b in here]
    for i, place in enumerate(PLACES):
        if want in (_norm("lamp " + place), _norm("lamps " + place), _norm("the lamp " + place + "s")):
            out = []
            for lamp in lamps():
                stack = sorted((b for b in here if b["lamp"] == lamp["name"]), key=lambda b: b["y"])
                if len(stack) == len(PLACES):
                    out.append(stack[i]["name"])
            return out
    for lamp in lamps():
        if want in (_norm(lamp["name"]), _norm("the " + lamp["name"])):
            return [b["name"] for b in here if b["lamp"] == lamp["name"]]
    return []


def point(name: str) -> tuple[float, float] | None:
    """Where a bulb sits on the wall, with the TV as the ruler (the screen is
    0..1 across and 0..1 down), or None for a light that is not a lamp bulb."""
    want = _norm(name)
    for bulb in bulbs():
        if _norm(bulb["name"]) == want:
            return bulb["x"], bulb["y"]
    return None


def placed() -> bool:
    """True once every bulb has its Govee id in data/lamps.json."""
    found = bulbs()
    return bool(found) and all(b["device"] for b in found)
