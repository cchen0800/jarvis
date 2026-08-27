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


async def push_to_talk(session, loop) -> None:
    """SPACE opens the mic, SPACE closes it and lets him answer.

    A toggle rather than a true hold, because a POSIX terminal never reports
    key release: all it sees is auto-repeat, which does not start for half a
    second and stutters after that. A toggle is unambiguous and has no lag.
    """
    import termios
    import tty

    fd = sys.stdin.fileno()
    if not os.isatty(fd):
        print("push to talk needs a terminal; falling back to open mic",
              file=sys.stderr)
        session.open_mic()
        return
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    def show(on: bool) -> None:
        print(("\r\033[32m*** SPEAKING - press SPACE when done ***\033[0m   "
               if on else
               "\r\033[90m--- idle - press SPACE to talk ---\033[0m       "),
              end="", flush=True)

    try:
        show(False)
        while True:
            ch = await loop.run_in_executor(None, sys.stdin.read, 1)
            if not ch or ch in ("q", "\x03", "\x04"):
                session.close()
                return
            if ch == " ":
                if session.mic_is_open():
                    session.close_mic()
                    print("\r\033[90m... thinking ...\033[0m              ",
                          flush=True)
                else:
                    session.open_mic()
                    show(True)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print()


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
    ap.add_argument("--push", action="store_true",
                    help="push to talk: SPACE starts your turn, SPACE again "
                         "ends it. No pause to wait out, and nothing else in "
                         "the room can start a turn.")
    ap.add_argument("--pause", type=int, default=0,
                    help="ms of silence before your turn ends "
                         f"(default {live.SILENCE_MS})")
    args = ap.parse_args()

    if args.push:
        live.PUSH_TO_TALK = True
        live.BARGE_IN = False       # the key decides turns; nothing else does
    if args.no_barge_in:
        live.BARGE_IN = False
    if args.pause:
        live.SILENCE_MS = args.pause
    if args.push:
        banner("push to talk | SPACE to start and end your turn | q to quit")
    else:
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

    keys = None
    if args.push:
        keys = asyncio.create_task(push_to_talk(session, loop))

    with stream:
        banner("hold the floor with SPACE." if args.push
               else "listening. talk. Ctrl-C to stop.")
        watchdog = asyncio.create_task(deadline())
        try:
            transcript = await session.run()
        except KeyboardInterrupt:
            session.close()
            transcript = session.transcript
        finally:
            watchdog.cancel()
            if keys:
                keys.cancel()

    banner(f"{len(transcript)} turns")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print()
