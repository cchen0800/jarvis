"""The looks, numbered, for a keyboard.

Chris asked on 2026-09-10 for ctrl+option+1, 2, 3, 4 on the laptop to reach
the room without a word. The first cut numbered the lights; then he looked at
the phone and said everything on it gets a number, meaning the looks: Deep
Work, Trading, Wind Down, Movie, Workout, Evening, Sleep, Night, and whatever
he saves next. So the numbers follow the order the phone shows the looks in,
which is the order he keeps them in (presets.reorder): the tile in the third
place is key 3 on both. JarvisKeys on the laptop reads keyed() at launch and
sends the number back on a press, and knows nothing else.
"""
from __future__ import annotations

from . import presets


def keyed() -> list[dict]:
    """Every look with the number that reaches it, in the phone's order."""
    return [{"key": i + 1, "name": p["name"], "label": p["label"],
             "desc": p.get("desc", "")}
            for i, p in enumerate(presets.all_presets())]


def press(key) -> dict:
    """Apply the look on a number, and say which one it was.

    A name or a label works as well as the number, so "night" and "Night"
    reach the same look as 8. A number past the last look is refused with
    the numbers that exist, which is the line the agent's log will show.
    """
    keys = keyed()
    want = str(key).strip().lower()
    hit = next((k for k in keys
                if str(k["key"]) == want or k["name"].lower() == want
                or k["label"].lower() == want), None)
    if hit is None:
        raise ValueError(f"No look on key {key!r}. Keys: " + ", ".join(
            f"{k['key']} {k['label']}" for k in keys))
    out = presets.apply(hit["name"])
    reply = {"ok": bool(out.get("ok")), "key": hit["key"], "name": hit["name"],
             "label": hit["label"], "results": out.get("results", []),
             "tv": out.get("tv")}
    # Which light did not take it, by name, so the log says "Bedroom bulb"
    # rather than "a light". An offline bulb is the usual answer.
    missed = [r.get("light") for r in out.get("results", []) if not r.get("ok")]
    if missed:
        reply["missed"] = missed
    if out.get("glow"):
        reply["glow"] = out["glow"]
    return reply
