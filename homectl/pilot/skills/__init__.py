"""A skill is what the pilot knows about one kind of page.

Three things, each optional: words for the prompt (what this site's pages
mean, what to skip, what needs Chris), a home address to start from, and
shortcuts that skip the model entirely (a solver, a known search). The
generic skill has none of those and is what everything else falls back to.

The list stays short on purpose. A skill is worth writing when a site's
meaning is in its layout, or when a loop can run without a model at all.
"""
from __future__ import annotations

import re

from . import generic


def pick(goal: str, skill: str = "") -> object:
    """The skill for this goal: the one named, else the one the words
    point at, else generic."""
    name = (skill or "").strip().lower()
    text = f"{name} {goal}".lower()
    try:
        # Anything that is a shop: named, or asked for in the words of
        # buying. The skill is Amazon-shaped and fits every shop shaped
        # like it, the pretend one included.
        if name in ("amazon", "shop") or re.search(
                r"\b(amazon|shop|buy|purchase|order|cart|checkout|cheapest|price of)\b", text):
            from . import amazon
            return amazon
    except ImportError:
        pass
    try:
        if name in ("2048", "game_2048") or re.search(r"\b2048\b", text):
            from . import game_2048
            return game_2048
    except ImportError:
        pass
    return generic
