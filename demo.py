#!/usr/bin/env python3
"""Light-and-voice show: every light takes the same colour while the HomePod names it.

Keeps one AirPlay connection open for the whole run, because reconnecting costs
about six seconds of device scanning per phrase. Lights are driven in parallel so
the slow cloud-only light does not hold up the instant LAN ones.
"""
from __future__ import annotations

import asyncio
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from homectl import config, lan, lights, speech

SEQUENCE = [
    ("Red", "ff0000"),
    ("Amber", "ff8c00"),
    ("Lime green", "40ff00"),
    ("Cyan", "00e0ff"),
    ("Violet", "8000ff"),
    ("Hot pink", "ff2090"),
]
VOLUME = config.DEFAULT_ANNOUNCE_VOLUME


def paint(inventory, colour: str, brightness: int = 70) -> None:
    """Set every light at once. Cloud lights lag ~500ms behind LAN ones."""
    with ThreadPoolExecutor(max_workers=len(inventory)) as pool:
        list(pool.map(
            lambda l: lights.apply(l, on=True, brightness=brightness, color=colour),
            inventory))


async def run() -> None:
    import pyatv

    inv = lights.inventory()
    lan_lights = [l for l in inv if l["transport"] == "lan"]
    print(f"{len(inv)} lights ({len(lan_lights)} on LAN)")

    # Render every line up front so playback has no gaps.
    lines = [("Starting the colour show.", None)]
    lines += [(name, hexv) for name, hexv in SEQUENCE]
    lines += [("Finale.", None), ("Back to warm white.", None)]
    clips = {text: speech.synthesize(text, None, None) for text, _ in lines}
    print("audio rendered")

    loop = asyncio.get_running_loop()
    conf = next(c for c in await pyatv.scan(loop, timeout=6)
                if config.DEFAULT_SPEAKER.lower() in c.name.lower())
    atv = await pyatv.connect(conf, loop)
    prior = None
    try:
        try:
            prior = float(atv.audio.volume)
            await atv.audio.set_volume(VOLUME)
        except Exception:
            prior = None

        async def speak(text: str) -> None:
            await atv.stream.stream_file(str(clips[text]))

        await speak("Starting the colour show.")

        for name, hexv in SEQUENCE:
            paint(inv, hexv)
            print(f"  {name:11} #{hexv}")
            await speak(name)
            await asyncio.sleep(0.6)

        # Finale: a chase across the LAN lights only, far too fast for the cloud API.
        await speak("Finale.")
        wheel = ["ff0000", "ff8c00", "ffe000", "40ff00", "00e0ff", "0040ff", "8000ff"]
        for turn in range(6):
            for i, light in enumerate(lan_lights):
                lan.color(light["ip"], *lights.parse_colour(wheel[(turn + i) % len(wheel)]))
            for step in (30, 60, 95, 60):
                for light in lan_lights:
                    lan.brightness(light["ip"], step, repeat=1)
                time.sleep(0.06)
        print(f"  chase: {6 * len(lan_lights) * 5} packets, all free")

        paint(inv, "warm", brightness=60)
        await speak("Back to warm white.")

        if prior is not None:
            try:
                await atv.audio.set_volume(prior)
            except Exception:
                pass
    finally:
        atv.close()
        for path in clips.values():
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(run())
