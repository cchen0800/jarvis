"""The looks, numbered, for a keyboard, and a letter for good night.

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

from . import fade, presets

# A letter is a fixed binding, which is the whole reason it exists beside the
# numbers. The numbers follow the phone's order, so Night is 8 today only
# because it is eighth in the grid, and dragging one tile would move it.
# Chris asked on 2026-09-20 for ctrl+option+X to be good night, and good
# night is a thing you reach for in the dark: it cannot be allowed to wander.
#
# "Good night" said out loud is `presets.apply("night")` and nothing else
# (server.py, the bedtime lane), so the chord and the sentence are the same
# act: lights out, a black frame, the TV left on so his voice still has a
# speaker. Editing the night preset edits both.
LETTERS = {"x": "night"}


def keyed() -> list[dict]:
    """Every look with the number that reaches it, in the phone's order."""
    return [{"key": i + 1, "name": p["name"], "label": p["label"],
             "desc": p.get("desc", "")}
            for i, p in enumerate(presets.all_presets())]


def press(key) -> dict:
    """Apply the look on a number or a letter, and say which one it was.

    A name or a label works as well, so "night" and "Night" reach the same
    look as 8. A number past the last look is refused with the numbers that
    exist, which is the line the agent's log will show.
    """
    keys = keyed()
    want = str(key).strip().lower()
    letter = want in LETTERS
    # A letter first, so a bound chord cannot be shadowed by a look somebody
    # names "X" later.
    want = LETTERS.get(want, want)
    hit = next((k for k in keys
                if str(k["key"]) == want or k["name"].lower() == want
                or k["label"].lower() == want), None)
    if hit is None:
        raise ValueError(f"No look on key {key!r}. Keys: " + ", ".join(
            [f"{k['key']} {k['label']}" for k in keys]
            + [f"{letter} {name}" for letter, name in LETTERS.items()]))
    # Good night dims the room while he falls asleep, not in a second.
    glide = {"fade_s": fade.GOODNIGHT_S} if letter else {}
    out = presets.apply(hit["name"], **glide)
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
