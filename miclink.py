#!/usr/bin/env python3
"""WebSocket endpoint that turns a phone's microphone into room lighting.

The phone does the signal processing. Safari can read the mic and run an FFT
locally, so the page sends four small numbers about twenty times a second
instead of streaming audio. That keeps bandwidth negligible and means no audio
ever leaves the phone.

Message from the browser:
    {"level": 0.0-1.0, "bands": [bass, mid, high], "t": <ms>}

Run alongside server.py; Caddy proxies /mic-ws here.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import websockets

from homectl import config, express, lan, lights

PORT = int(config.ENV.get("MICLINK_PORT", "18131"))
TOKEN = config.ENV.get("HOMECTL_TOKEN", "")

IDLE_AFTER = 2.5          # seconds of quiet before easing to a glow
SMOOTHING = 0.35
COLOUR_STEP = 12          # only resend colour when it actually shifts

_targets: list[dict] = []
_saved: dict = {}
_clients = 0
_lock = asyncio.Lock()


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


async def _acquire() -> None:
    """First client on: remember the room, take over the LAN lights."""
    global _targets, _saved
    _targets = [t for t in express._ambient_targets() if t["transport"] == "lan"]
    if not _targets:
        log("no LAN lights available; nothing to drive")
        return
    _saved = express._snapshot([t["name"] for t in _targets])
    for t in _targets:
        lan.turn(t["ip"], True)
    log(f"driving {[t['name'] for t in _targets]}")


async def _release() -> None:
    """Last client gone: put the room back."""
    global _targets, _saved
    if _targets and _saved:
        express._restore(_saved)
        log("restored previous lighting")
    _targets, _saved = [], {}


async def handle(ws):
    global _clients
    # The token rides in the query string, since browsers cannot set headers
    # on a WebSocket handshake.
    if TOKEN and f"token={TOKEN}" not in (ws.request.path or ""):
        await ws.close(code=4401, reason="bad token")
        return

    async with _lock:
        _clients += 1
        first = _clients == 1
    if first:
        await _acquire()
    log(f"client connected ({_clients} total)")

    smooth_level = 0.0
    smooth_bands = [0.34, 0.33, 0.33]
    last_sound = time.time()
    last_colour = None
    frames = 0

    try:
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if not _targets:
                continue

            level = max(0.0, min(1.0, float(msg.get("level", 0))))
            bands = msg.get("bands") or [0.34, 0.33, 0.33]
            bands = [max(0.0, float(b)) for b in (list(bands) + [0, 0, 0])[:3]]
            total = sum(bands) or 1.0
            bands = [b / total for b in bands]

            smooth_level += (level - smooth_level) * (1 - SMOOTHING)
            smooth_bands = [s + (b - s) * (1 - SMOOTHING)
                            for s, b in zip(smooth_bands, bands)]

            if level > 0.02:
                last_sound = time.time()

            if time.time() - last_sound > IDLE_AFTER:
                brightness, colour = 6, (60, 40, 90)
            else:
                brightness = int(6 + smooth_level * 94)
                top = max(smooth_bands) or 1.0
                colour = tuple(int(min(255, (b / top) * 255)) for b in smooth_bands)

            for t in _targets:
                lan.brightness(t["ip"], brightness, repeat=1)
            if last_colour is None or max(abs(a - b) for a, b in
                                          zip(colour, last_colour)) > COLOUR_STEP:
                for t in _targets:
                    lan.color(t["ip"], *colour, repeat=1)
                last_colour = colour

            frames += 1
            if frames % 200 == 0:
                await ws.send(json.dumps({"ok": True, "frames": frames}))
    except websockets.ConnectionClosed:
        pass
    finally:
        async with _lock:
            _clients -= 1
            last = _clients == 0
        log(f"client gone after {frames} frames ({_clients} left)")
        if last:
            await _release()


async def main() -> None:
    log(f"miclink listening on 0.0.0.0:{PORT}")
    async with websockets.serve(handle, "0.0.0.0", PORT, ping_interval=20):
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
