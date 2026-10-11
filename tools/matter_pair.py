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
        bulb a turn of the colour wheel at 2, 5, 10 and 20 colours a second
        and prints how many the server took and how long an answer takes.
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
    began = time.time()
    print("on:", matter.turn(node, True), " level 100:", matter.brightness(node, 100),
          f" ({(time.time() - began) * 1000:.0f} ms for both answers)")
    for rate in (2, 5, 10, 20):
        gap, sent, late = 1.0 / rate, 0, 0
        start = time.time()
        for i in range(rate * 4):                    # four seconds, one turn of the wheel
            r, g, b = (round(c * 255) for c in colorsys.hsv_to_rgb(i / (rate * 4), 1.0, 1.0))
            if matter.color(node, r, g, b, fade_s=gap, wait=False):
                sent += 1
            wait = start + (i + 1) * gap - time.time()
            if wait < 0:
                late += 1
            time.sleep(max(0.0, wait))
        t0 = time.time()
        ok = matter.color(node, 255, 255, 255, wait=True)
        print(f"  {rate:>2} a second: {sent} sent, {late} late, then one answer in "
              f"{(time.time() - t0) * 1000:.0f} ms ({'ok' if ok else 'FAILED'})")
        time.sleep(1.0)
    matter.color_temp(node, 2700)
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
