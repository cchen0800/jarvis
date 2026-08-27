#!/usr/bin/env python3
"""Talk to the Gemini Live prototype from a laptop, with the real bedroom on
the other end.

    ./livetest.py --remote            # laptop microphone, Mini's lights
    ./livetest.py                     # everything local (run this on the Mini)

It opens one session immediately, with no wake word, because the point of the
harness is to judge the conversation: how fast it answers, whether it hears
tone, whether cutting it off mid-sentence actually works. The wake word gate
belongs in ears.py, not here.

Wear headphones. The laptop microphone hears the laptop speaker, and nothing
in this path cancels that, so on speakers Jarvis interrupts himself forever.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from homectl import config, live

MINI = "http://mac-chen-de-marco-mini.tail929b55.ts.net:18130"


def banner(text: str) -> None:
    print(f"\n\033[36m{text}\033[0m", flush=True)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remote", action="store_true",
                    help="run the tools against the Mini over the tailnet")
    ap.add_argument("--homectl", default=os.environ.get("HOMECTL_URL", MINI))
    ap.add_argument("--token", default=os.environ.get("HOMECTL_TOKEN")
                    or config.ENV.get("HOMECTL_TOKEN", ""))
    ap.add_argument("--out", default=None,
                    help="output device name substring (default: system)")
    ap.add_argument("--seconds", type=float, default=0,
                    help="stop after this long (0 = until Ctrl-C)")
    ap.add_argument("--no-barge-in", action="store_true",
                    help="testing on speakers: stop him hearing himself and "
                         "cutting himself off")
    ap.add_argument("--pause", type=int, default=0,
                    help="ms of silence before your turn ends "
                         f"(default {live.SILENCE_MS})")
    args = ap.parse_args()

    if args.no_barge_in:
        live.BARGE_IN = False
    if args.pause:
        live.SILENCE_MS = args.pause
    banner(f"pause allowance {live.SILENCE_MS} ms | "
           f"barge-in {'on' if live.BARGE_IN else 'off'}")

    if args.remote:
        if not args.token:
            print("Need HOMECTL_TOKEN to drive the Mini. Export it, or pass "
                  "--token.", file=sys.stderr)
            return 2
        tools = live.HTTPTools(args.homectl, args.token)
        banner(f"tools -> {args.homectl}")
    else:
        tools = live.Tools()
        banner("tools -> this machine")

    import sounddevice as sd

    def on_event(kind: str, text: str) -> None:
        if kind == "heard":
            print(f"\033[90myou:\033[0m {text}", flush=True)
        elif kind == "said":
            print(f"\033[32mjarvis:\033[0m {text}", flush=True)
        elif kind == "tool":
            print(f"\033[33m  ->  {text}\033[0m", flush=True)
        elif kind == "interrupted":
            print("\033[31m  -- cut off --\033[0m", flush=True)

    session = live.LiveSession(tools=tools, device=args.out, on_event=on_event,
                               route="phone")
    loop = asyncio.get_running_loop()

    def mic(indata, frames, time_info, status) -> None:
        # sounddevice calls this on its own thread, so hop back to the loop.
        loop.call_soon_threadsafe(session.feed, bytes(indata))

    stream = sd.RawInputStream(samplerate=live.IN_RATE, channels=1,
                               dtype="int16", blocksize=1280, callback=mic)
    started = time.time()

    async def deadline() -> None:
        while not args.seconds or time.time() - started < args.seconds:
            await asyncio.sleep(0.25)
        session.close()

    with stream:
        banner("listening. talk. Ctrl-C to stop.")
        watchdog = asyncio.create_task(deadline())
        try:
            transcript = await session.run()
        except KeyboardInterrupt:
            session.close()
            transcript = session.transcript
        finally:
            watchdog.cancel()

    banner(f"{len(transcript)} turns")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print()
