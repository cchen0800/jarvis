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


# The status bar and the transcript share one terminal line, so both go
# through here. \r alone leaves the tail of a longer previous line on screen,
# which is why "... thinking ..." kept reading as "... thinking ... n done ***".
BAR = {"on": False, "shown": False}


def line(text: str) -> None:
    """Print a transcript line, then put the status bar back under it."""
    print("\033[2K\r" + text, flush=True)
    if BAR["shown"]:
        draw_bar()


def draw_bar() -> None:
    BAR["shown"] = True
    print("\033[2K\r" + ("\033[32m>> SPEAKING - SPACE to send\033[0m"
                        if BAR["on"] else
                        "\033[90m-- idle - SPACE to talk, q to quit\033[0m"),
          end="", flush=True)


async def push_to_talk(live_now, loop) -> None:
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
        while True:                      # keep every new session open-miked
            s = live_now["session"]
            if s is not None and not s.mic_is_open():
                s.open_mic()
            await asyncio.sleep(0.3)
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    last = 0.0
    try:
        draw_bar()
        while True:
            ch = await loop.run_in_executor(None, sys.stdin.read, 1)
            if not ch or ch in ("q", "\x03", "\x04"):
                live_now["quit"] = True
                if live_now["session"]:
                    live_now["session"].close()
                return
            if ch != " ":
                continue
            now = time.monotonic()
            if now - last < 0.2:
                continue            # a bounced key, not a second decision
            last = now
            session = live_now["session"]
            if session is None:
                continue
            if session.mic_is_open():
                session.close_mic()
                BAR["on"] = False
            else:
                session.open_mic()
                BAR["on"] = True
            draw_bar()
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
    ap.add_argument("--mic", default=None,
                    help="input device name substring, e.g. c920 "
                         "(default: whatever macOS calls the system input)")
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
        # Which room this session moves is the one thing that must never be
        # ambiguous: the same command shape drives a drawing or a bedroom.
        if "127.0.0.1" in args.homectl or "localhost" in args.homectl:
            banner(f"SIMULATED ROOM - nothing physical moves ({args.homectl})")
        else:
            banner("*** REAL BEDROOM *** - this moves actual lights, music "
                   f"and the TV\n    {args.homectl}")
    else:
        tools = live.Tools()
        banner("SIMULATED ROOM - in this process, nothing physical moves")

    import sounddevice as sd

    def on_event(kind: str, text: str) -> None:
        if kind == "heard":
            line(f"\033[90myou:\033[0m {text}")
        elif kind == "said":
            line(f"\033[32mjarvis:\033[0m {text}")
        elif kind == "tool":
            line(f"\033[33m  ->  {text}\033[0m")
        elif kind == "interrupted":
            line("\033[31m  -- cut off --\033[0m")

    # One live session lasts minutes at best, and the API returns the odd
    # 1011. The microphone and the keyboard outlive any single session, so
    # they read the current one out of here rather than closing over it.
    live_now = {"session": None, "quit": False}

    def new_session():
        live_now["session"] = live.LiveSession(
            tools=tools, device=args.out, on_event=on_event, route="phone")
        return live_now["session"]

    loop = asyncio.get_running_loop()

    def mic(indata, frames, time_info, status) -> None:
        # sounddevice calls this on its own thread, so hop back to the loop.
        s = live_now["session"]
        if s is not None:
            loop.call_soon_threadsafe(s.feed, bytes(indata))

    # Naming the input matters more than naming the output. The system input
    # follows whatever paired last, so a USB webcam sitting on the desk loses
    # the turn to an iPhone in another room and the test hears nothing.
    mic_device = None
    if args.mic:
        want = args.mic.lower()
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and want in d["name"].lower():
                mic_device, mic_name = i, d["name"]
                break
        if mic_device is None:
            have = ", ".join(d["name"] for d in sd.query_devices()
                             if d["max_input_channels"] > 0)
            print(f"no input matching {args.mic!r}. Have: {have}",
                  file=sys.stderr)
            return 2
        banner(f"microphone: {mic_name}")

    stream = sd.RawInputStream(samplerate=live.IN_RATE, channels=1,
                               dtype="int16", blocksize=1280,
                               device=mic_device, callback=mic)
    started = time.time()

    async def deadline() -> None:
        while not args.seconds or time.time() - started < args.seconds:
            await asyncio.sleep(0.25)
        live_now["quit"] = True
        if live_now["session"]:
            live_now["session"].close()

    keys = None
    if args.push:
        keys = asyncio.create_task(push_to_talk(live_now, loop))

    turns = 0
    with stream:
        banner("hold the floor with SPACE." if args.push
               else "listening. talk. Ctrl-C to stop.")
        watchdog = asyncio.create_task(deadline())
        try:
            while not live_now["quit"]:
                session = new_session()
                try:
                    turns += len(await session.run())
                except KeyboardInterrupt:
                    raise
                except Exception as e:
                    if live_now["quit"]:
                        break
                    line(f"\033[31mreconnecting after {type(e).__name__}: "
                         f"{str(e)[:70]}\033[0m")
                    await asyncio.sleep(1.0)
                    continue
                if live_now["quit"]:
                    break
                # A session that ended on its own (idle timeout, or the model
                # closing the turn stream) is not a reason to stop talking.
                await asyncio.sleep(0.3)
        except KeyboardInterrupt:
            live_now["quit"] = True
            if live_now["session"]:
                live_now["session"].close()
        finally:
            watchdog.cancel()
            if keys:
                keys.cancel()

    banner(f"{turns} turns")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print()
