#!/usr/bin/env python3
"""Dump the idle doodles to ui/doodles.json, for ui/doodle.html.

Both kinds: the thirteen hand-written recipes, and the topical scenes built
from a headline out of the Tabler vocabulary (`--news`).

The lab draws real server output, not a copy of it, so a recipe that only
looks right in the lab is not a thing that can happen.

    .venv/bin/python tools/doodle_lab.py && (cd ui && npm run dev)
    open http://localhost:5173/doodle.html
"""
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from homectl import doodle          # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent.parent / "ui" / "doodles.json"


# Headlines to draw when the real feed is not wanted. Chosen to cover what
# the scanner has to survive: a subject it knows, a subject it half knows,
# and one it cannot draw at all.
HEADLINES = [
    "LG TV shown scanning the network for third-party phones",
    "Heavy rain and flooding expected across Los Angeles this weekend",
    "SpaceX launches 60 satellites into orbit before dawn",
    "AI startup raises 200 million to build a robot chef",
    "Wildfire smoke drifts across the city as temperatures climb",
    "Stock market falls after the Fed holds rates steady",
    "A new coffee shop opens on the corner",
    "Scientists find water on a distant planet",
    "Apple announces a laptop with a faster chip",
    "Cyclists take over the bridge for the weekend race",
]


def topical(rows: list) -> None:
    for i, line in enumerate(HEADLINES):
        spec = doodle.about_today(line, seed=i * 31 + 5, hold=8)
        if not spec:
            print(f"  (nothing drawable) {line}")
            continue
        body = doodle.normalize(spec)
        rows.append({"name": spec["recipe"].replace("today: ", ""),
                     "strokes": body["strokes"],
                     "chars": sum(len(s["d"]) for s in body["strokes"])})


def main() -> None:
    rows = []
    if "--news" in sys.argv:
        topical(rows)
        OUT.write_text(json.dumps(rows))
        print(f"{len(rows)} topical scenes -> {OUT}")
        for row in rows:
            print(f"  {row['name']:34s} {len(row['strokes']):3d} strokes  {row['chars']:5d} chars")
        return
    for i, recipe in enumerate(doodle.RECIPES):
        r = random.Random(i * 977 + 13)
        name, strokes = recipe(r)
        spec = {"strokes": strokes, "subject": name, "hold": 8}
        doodle.ink(strokes, *doodle.PAIRS[i % len(doodle.PAIRS)])
        body = doodle.normalize(spec)
        rows.append({"name": name, "strokes": body["strokes"],
                     "chars": sum(len(s["d"]) for s in body["strokes"])})
    OUT.write_text(json.dumps(rows))
    print(f"{len(rows)} recipes -> {OUT}")
    for row in rows:
        print(f"  {row['name']:24s} {len(row['strokes']):3d} strokes  {row['chars']:5d} chars")


if __name__ == "__main__":
    main()
