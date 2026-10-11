#!/usr/bin/env python3
"""Find out which bulb is where in the two living room floor lamps.

Six bulbs added to the Govee app in one sitting arrive as six lights with
whatever names the app gave them. Jarvis needs to know which one is the top
of the left lamp. This lights each bulb a different colour, so one look at
the lamps (or one photo) says it, and then writes the answer down.

    .venv/bin/python tools/lamps_setup.py
        Step 1, on the Mini, when Chris asked for it: this moves real lights.
        It reads the Govee account again, lights each new bulb its own
        colour, and prints which bulb wears which colour. It also says
        whether each bulb answers on the local network. A bulb that does not
        needs "LAN Control" switched on for it in the Govee app, or a light
        show can only change it every eight seconds.

    .venv/bin/python tools/lamps_setup.py --seen "red green blue, yellow cyan magenta"
        Step 2, in the checkout the change is made in. The colours seen in
        the left lamp from top to bottom, a comma, then the right lamp from
        top to bottom. It writes each bulb's Govee id into data/lamps.json.
        Commit that file; a push puts it on the Mini. A bulb that did not
        light (it is off the Wi-Fi) is "dark": "red dark green, ...". Its
        place stays empty until it is lit and step 2 is run again, unless it
        is the only one, when its place is known.

    .venv/bin/python tools/lamps_setup.py --white
        Afterwards: every bulb warm white.

A colour belongs to a bulb by the order of the bulbs' Govee ids, so step 2
reads the same colours step 1 painted, on any machine.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from homectl import cloud, config, devmode, lamps, lan  # noqa: E402

# Six colours a person names the same way through a white shade.
COLOURS = (("red", (255, 0, 0)), ("yellow", (255, 200, 0)), ("green", (0, 255, 0)),
           ("cyan", (0, 255, 255)), ("blue", (0, 0, 255)), ("magenta", (255, 0, 200)))


def model() -> str:
    try:
        return json.loads(config.LAMPS_FILE.read_text()).get("model") or "H600B"
    except (OSError, ValueError):
        return "H600B"


def candidates(rows: list[dict], want: str) -> list[dict]:
    """The lamp bulbs on the Govee account, in the order of their ids: every
    light of the bulbs' model. A light that already has another room's name
    is never one of them."""
    mine = {b["name"] for b in lamps.bulbs()}
    found = [r for r in rows
             if str(r.get("model", "")).upper() == want.upper()
             and (r.get("deviceName") in mine or config.room_of(r.get("deviceName", "")) is None)]
    return sorted(found, key=lambda r: str(r.get("device", "")).upper())


def painted(rows: list[dict]) -> list[tuple[dict, str, tuple[int, int, int]]]:
    return [(row, *COLOURS[i]) for i, row in enumerate(rows[:len(COLOURS)])]


DARK = ("dark", "off", "none", "unlit")


def place(rows: list[dict], seen: str) -> dict[str, str]:
    """{bulb name: Govee id} from the colours seen: the left lamp top to
    bottom, a comma, the right lamp top to bottom. "dark" is a bulb that
    did not light."""
    by_colour = {word: row["device"] for row, word, _ in painted(rows)}
    words = [w for w in seen.replace(",", " ").lower().split() if w]
    slots = [b["name"] for b in lamps.bulbs()]
    if len(words) != len(slots):
        raise ValueError(f"{len(slots)} colours are needed, one for each bulb, and {len(words)} were given.")
    lit = [w for w in words if w not in DARK]
    if len(set(lit)) != len(lit):
        raise ValueError("A colour was given twice.")
    unknown = [w for w in lit if w not in by_colour]
    if unknown:
        raise ValueError(f"No bulb was lit {', '.join(unknown)}. The colours are: {', '.join(by_colour)}.")
    placed = {slot: by_colour[word] for slot, word in zip(slots, words) if word not in DARK}
    empty = [slot for slot, word in zip(slots, words) if word in DARK]
    spare = [device for word, device in by_colour.items() if word not in lit]
    if len(empty) == 1 and len(spare) == 1:
        placed[empty[0]] = spare[0]         # one place and one bulb are left
    return placed


def write(placed: dict[str, str]) -> None:
    """Put each bulb's id on its own line of data/lamps.json, and leave the
    rest of the file as it is written."""
    text = config.LAMPS_FILE.read_text()
    for name, device in placed.items():
        text, n = re.subn(r'("name": %s[^}]*"device": )(null|"[^"]*")' % re.escape(json.dumps(name)),
                          lambda m: m.group(1) + json.dumps(device), text)
        if n != 1:
            raise ValueError(f"{name} is not in {config.LAMPS_FILE.name} the way this tool expects.")
    json.loads(text)
    config.LAMPS_FILE.write_text(text)


def send(row: dict, ip: str | None, rgb: tuple[int, int, int] | None, kelvin: int | None = None) -> str:
    if ip:
        lan.turn(ip, True)
        lan.brightness(ip, 100)
        if rgb:
            lan.color(ip, *rgb)
        else:
            lan.color_temp(ip, kelvin or 2700)
        return "local network"
    first = cloud.control(row["device"], row["model"], "turn", "on")
    if first.get("code") != 200 and first.get("message") != "Success":
        return f"NOT LIT: {first.get('message', 'Govee said no')}"
    cloud.control(row["device"], row["model"], "brightness", 100)
    if rgb:
        cloud.control(row["device"], row["model"], "color", {"r": rgb[0], "g": rgb[1], "b": rgb[2]})
    else:
        cloud.control(row["device"], row["model"], "colorTem", kelvin or 2700)
    return "Govee cloud only (LAN Control is off, or this model has none)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seen", help='the colours seen: "left top, middle, bottom, right top, middle, bottom"')
    ap.add_argument("--white", action="store_true", help="every bulb warm white")
    ap.add_argument("--model", default=model())
    args = ap.parse_args()

    rows = candidates(cloud.devices(refresh=True), args.model)
    want = len(lamps.bulbs())
    if not rows:
        print(f"No {args.model} light is on the Govee account yet. Add the bulbs in the Govee app first.")
        return 1
    if len(rows) != want:
        print(f"! {len(rows)} {args.model} lights are on the account, and the lamps hold {want}.")

    if args.seen:
        try:
            placed = place(rows, args.seen)
        except ValueError as e:
            print(e)
            return 1
        write(placed)
        for bulb in lamps.bulbs():
            print(f"  {bulb['name']:<18} {placed.get(bulb['name'], 'not known yet (dark)')}")
        print(f"\nWritten to {config.LAMPS_FILE.relative_to(ROOT)}. Commit it; a push puts it on the Mini.")
        return 0

    if devmode.faking("lights"):
        print("This is the dev profile, so no bulb is lit. The plan:")
    on_lan = {} if devmode.faking("lights") else lan.discover(refresh=True)
    for row, word, rgb in painted(rows):
        ip = (on_lan.get(row["device"]) or {}).get("ip")
        how = "not sent"
        if not devmode.faking("lights"):
            how = send(row, ip, None if args.white else rgb)
            time.sleep(0.2)
        print(f"  {'warm white' if args.white else word:<10} {row['device']}  {row.get('deviceName', ''):<24} {how}")
    if not args.white:
        print('\nNow look at the lamps and run step 2:\n'
              '  tools/lamps_setup.py --seen "<left lamp, top to bottom>, <right lamp, top to bottom>"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
