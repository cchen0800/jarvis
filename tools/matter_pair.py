#!/usr/bin/env python3
"""Pair a lamp bulb over Matter, and see how fast it follows.

Matter is the local way to a bulb that has no LAN Control (homectl/matter.py).
Run this on the Mini: the Matter server is there, and so is the Govee key.

    .venv/bin/python tools/matter_pair.py --pair 12345678901
        Pair one bulb. The code is the number on the bulb's Matter page in
        the Govee app (the bulb's page, the gear, Matter). It is good for a
        few minutes. The bulb must be on the Wi-Fi already.

    .venv/bin/python tools/matter_pair.py
        Every paired bulb: its Matter number, its Wi-Fi address, and which
        lamp bulb it is.

    .venv/bin/python tools/matter_pair.py --speed "Left lamp top"
        This moves a real light, so run it when Chris asked. It sends the
        bulb a turn of the colour wheel, one change at a time, and prints
        how long the bulb takes to answer. It leaves the bulb warm white.
"""
from __future__ import annotations

import argparse
import colorsys
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from homectl import cloud, config, matter  # noqa: E402


def names() -> dict[str, str]:
    """{Wi-Fi address: light name} for every Govee light on the account."""
    out = {}
    try:
        for row in cloud.devices():
            out[":".join(str(row["device"]).upper().split(":")[-6:])] = row["deviceName"]
    except Exception:
        pass
    return out


def show() -> int:
    found = matter.nodes(refresh=True)
    if not found:
        print("No bulb is paired, or the Matter server does not answer on", matter.URL)
        return 1
    known = names()
    for mac, node in sorted(found.items(), key=lambda kv: kv[1]["node"]):
        print(f"  node {node['node']:<3} {mac}  {'answers' if node['available'] else 'SILENT '}  "
              f"{known.get(mac, 'not a light on the Govee account')}")
    return 0


def speed(name: str) -> int:
    row = next((r for r in cloud.devices() if r["deviceName"].lower() == name.lower()), None)
    node = matter.node_for(row["device"], refresh=True) if row else None
    if node is None:
        print(f"{name} is not paired over Matter.")
        return 1
    # One change at a time, the next after the answer. Never faster: on
    # 2026-10-10 ten a second with no wait stopped the bulb answering at all.
    took = []
    for i in range(24):
        r, g, b = (round(c * 255) for c in colorsys.hsv_to_rgb(i / 24, 1.0, 1.0))
        began = time.time()
        ok = matter.both(node, (r, g, b), 40 + (i % 4) * 20, fade_s=0.4)
        took.append(time.time() - began)
        if not ok:
            print(f"  change {i + 1} got no answer after {took[-1]:.1f} s")
            break
    took.sort()
    print(f"  {len(took)} changes of colour and level: half were answered within "
          f"{took[len(took) // 2] * 1000:.0f} ms, the slowest took {took[-1] * 1000:.0f} ms, "
          f"so about {len(took) / sum(took):.1f} changes a second")
    matter.color_temp(node, 2700)
    matter.brightness(node, 100)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pair", metavar="CODE", help="the number from the bulb's Matter page in the Govee app")
    ap.add_argument("--speed", metavar="LIGHT", help="send a real bulb colours at rising rates")
    args = ap.parse_args()
    if not matter.enabled():
        print("Matter is off here (the dev profile, or MATTER=off in .env).")
        return 1
    if args.pair:
        print("Pairing. This takes up to two minutes.")
        got = matter.pair(args.pair)
        if "error_code" in got:
            print("Not paired:", got.get("details") or got)
            return 1
        print("Paired.")
        return show()
    if args.speed:
        return speed(args.speed)
    return show()


if __name__ == "__main__":
    sys.exit(main())
