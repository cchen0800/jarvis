#!/usr/bin/env python3
"""Bake the Tabler outline icons into data/tabler.json, for homectl/tabler.py.

Tabler is 5,130 line icons on a 24 by 24 grid, drawn for a 2px pen with round
caps: the same thing a hand makes, which is why they go through the doodle
renderer without looking like clip art. MIT, so the paths can live in this
repo, and they have to: the Mini runs a stdlib Python server with no node on
it, and `var/` is gitignored and does not deploy.

Run it when the icons are updated, which is roughly never:

    npm pack @tabler/icons && tar xzf tabler-icons-*.tgz
    .venv/bin/python tools/bake_tabler.py package/icons/outline

Dropped on the way through:
  - `brand-*` (376): company logos. Drawing the Facebook mark is not doodling,
    and a trademark is a different question from the MIT licence on the path.
  - `*-off` (523): the crossed-out twin of an icon already in the set.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "tabler.json"
# Every Tabler icon opens with an invisible 24x24 box. It is there so the
# glyph keeps its bounds in a design tool; drawn, it is a rectangle round
# everything.
_PATH = re.compile(r'<path([^>]*)d="([^"]+)"')


def main() -> None:
    src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "package/icons/outline")
    if not src.is_dir():
        raise SystemExit(f"no such directory: {src}")
    icons, dropped = {}, 0
    for f in sorted(src.glob("*.svg")):
        if f.stem.startswith("brand-") or f.stem.endswith("-off"):
            dropped += 1
            continue
        paths = [" ".join(d.split()) for attrs, d in _PATH.findall(f.read_text())
                 if 'stroke="none"' not in attrs]
        if paths:
            icons[f.stem] = paths
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(icons, separators=(",", ":"), sort_keys=True))
    strokes = sum(len(v) for v in icons.values())
    print(f"{len(icons)} icons, {strokes} strokes, {OUT.stat().st_size / 1024:.0f} KB"
          f" -> {OUT.relative_to(ROOT)} ({dropped} dropped)")


if __name__ == "__main__":
    main()
