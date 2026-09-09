#!/usr/bin/env python3
"""Dump every idle doodle recipe to ui/doodles.json, for ui/doodle.html.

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


def main() -> None:
    rows = []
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
