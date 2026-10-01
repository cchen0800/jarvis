#!/usr/bin/env python3
"""Paint every segment of the TV strips a different colour, for a photo.

Segment 0 is white. The rest run the rainbow, red to magenta. One photo of
the TV then shows where each strip starts (the white), which way it runs (the
order of the colours), and how many segments each side of the TV has (the
colour steps). That goes into data/strips.json, and the animation uses it to
know which segment is the top left of the TV.

    .venv/bin/python tools/strip_calibrate.py                    # every strip, 10 min
    .venv/bin/python tools/strip_calibrate.py --minutes 3
    .venv/bin/python tools/strip_calibrate.py --strip "RGBIC TV Backlight"
    .venv/bin/python tools/strip_calibrate.py --segments 15      # test a count

This moves real lights, so run it on the Mini, when Chris asked for it. It
puts every strip back the way it was when the time is up or on Ctrl-C.

A strip on LAN streams the picture (and is re-sent every second, because the
strip drops out of streaming mode after a minute of silence). A cloud-only
strip gets one cloud call per segment, once.
"""
from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from homectl import cloud, config, express, lights, lightshow, strip  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--strip", action="append",
                    help="a strip's Govee name; repeat for more (default: all)")
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--segments", type=int,
                    help="how many colours to send (default: the layout's count)")
    args = ap.parse_args()

    layouts = strip.layouts()
    names = args.strip or list(layouts)
    inv = {d["name"]: d for d in lights.inventory(room=config.EVERYWHERE)}
    targets = []
    for name in names:
        d = inv.get(name)
        if d is None:
            print(f"! {name}: not in the light inventory, skipped")
            continue
        n = args.segments or int(layouts.get(name, {}).get("segments", 12))
        targets.append((d, strip.calibration_colours(n)))
    if not targets:
        print("nothing to paint")
        return 1

    saved = express._snapshot([d["name"] for d, _ in targets])
    stop = {"now": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))

    for d, cols in targets:
        print(f"\n{d['name']} ({d['model']}, {d['transport']}), "
              f"{len(cols)} segments:")
        for i, (word, rgb) in enumerate(cols):
            print(f"  {i:2d}  {word:<9} #{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}")

    lan_ones = [(d, cols) for d, cols in targets if d["transport"] == "lan"]
    for d, cols in targets:
        if d["transport"] == "lan":
            lights.apply(d, on=True, brightness=100)
            strip.begin(d["ip"])
        else:
            lights.apply(d, on=True, brightness=100)
            res = cloud.segment_colours(d["id"], d["model"],
                                        {i: rgb for i, (_, rgb) in enumerate(cols)})
            bad = [r for r in res if r.get("code") not in (200, None)]
            print(f"\n{d['name']}: {len(res)} cloud calls"
                  + (f", {len(bad)} refused: {bad[0]}" if bad else ", all accepted"))

    until = time.time() + args.minutes * 60
    print(f"\nHolding for {args.minutes:g} minutes. Ctrl-C puts the room back.")
    try:
        while time.time() < until and not stop["now"]:
            # Glow and the voice lights yield to a running show. Same flag.
            lightshow._flag(time.time() + 5)
            for d, cols in lan_ones:
                strip.frame(d["ip"], [rgb for _, rgb in cols])
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        for d, _ in lan_ones:
            strip.end(d["ip"])
        lightshow._flag(None)
        time.sleep(0.5)
        express._restore(saved)
        print("Put back:", ", ".join(saved) or "nothing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
