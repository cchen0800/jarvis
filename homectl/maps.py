"""Directions, as a map on the stage rather than a number read out loud.

Chris, 2026-09-01: "if I ask for directions somewhere have him pull up google
maps so i can see how long it takes as well."

The whole point is the screen. A spoken "twelve minutes" is one number with no
route, no traffic and no alternative, and it is gone the moment he stops
listening. The Maps page carries all four and stays there while he finds his
keys.

No API key. Google's directions URL is a documented, unauthenticated deep link
and the page it opens does the routing, so there is no Directions API bill, no
credential to keep out of a git remote, and nothing to expire at 2am. The cost
is that the travel time lives on the screen and not in a variable, which is
exactly where Chris asked for it.
"""
from __future__ import annotations

import urllib.parse

from . import config

# Read at the moment of use, never cached in a module constant, so moving
# house is an edit to .env and not a redeploy. He moved on 2026-08-01 and this
# file must not be the reason the next move needs a code change.
#
# In .env rather than here because .env is gitignored: a home address is not
# something to push to a git remote, and this repo's visibility is not
# something this file gets to assume.
def home() -> str:
    return (config.ENV.get("HOME_ADDRESS") or "").strip()


DIR_URL = "https://www.google.com/maps/dir/?api=1"
FIND_URL = "https://www.google.com/maps/search/?api=1"

# What Chris says, in Google's words. "Walking there" and "how long to drive"
# are the same question with the mode attached, and the mode changes the
# answer by a factor of ten.
MODES = {
    "drive": "driving", "driving": "driving", "car": "driving",
    "walk": "walking", "walking": "walking", "on foot": "walking",
    "bike": "bicycling", "biking": "bicycling", "cycle": "bicycling",
    "bicycling": "bicycling",
    "transit": "transit", "bus": "transit", "train": "transit",
    "subway": "transit", "metro": "transit", "public transport": "transit",
}


def mode_for(word: str | None) -> str:
    return MODES.get((word or "").strip().lower(), "driving")


def directions_url(destination: str, mode: str = "driving",
                   origin: str | None = None) -> str:
    """A Maps page already showing the route, the time and the traffic."""
    params = {"api": "1", "destination": destination.strip(),
              "travelmode": mode}
    start = (origin or home()).strip()
    if start:
        params["origin"] = start
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(params)


def place_url(query: str) -> str:
    """A Maps page for a place, with no route. "Where is X", not "get me to X"."""
    return FIND_URL + "&" + urllib.parse.urlencode({"query": query.strip()})


def spoken(destination: str, mode: str = "driving") -> str:
    """One sentence, because the time is on the screen and the screen is better.

    Deliberately does NOT guess a duration. Saying "about twenty minutes" from
    no data is the failure this house keeps finding: a confident sentence with
    nothing behind it, which Chris then plans around. The page knows; he can
    read it.
    """
    how = {"driving": "Driving", "walking": "Walking",
           "bicycling": "Biking", "transit": "Transit"}.get(mode, "Driving")
    return f"{how} directions to {destination.strip()} are up."
