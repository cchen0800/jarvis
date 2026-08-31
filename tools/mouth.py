#!/usr/bin/env python3
"""A synthetic mouth and ear for Burse, so a test can talk to him.

The gap this fills: `qa.py` tests components against a simulator, and `QA.md`
tests the real room but needs Chris standing in the bedroom with a stopwatch.
Nothing exercised the living system without a person in it, so every end to
end regression this month was found by Chris noticing, which is the most
expensive detector available.

Nothing here is a mock. It joins `ears.py` as one more client over the
websocket the phone page has always used, streams real audio, and collects
what actually comes back: whether the wake word fired, what he heard, what he
answered, how long each took, and whether his voice arrived. Everything after
the microphone is the real thing.

    tools/mouth.py "hey jarvis, what time is it"
    tools/mouth.py --host mac-chen-de-marco-mini "hey jarvis, turn the lamp green"
    tools/mouth.py --voice Daniel --json "hey jarvis, are any lights on"

The audio is `say`, the macOS synthesiser, resampled to exactly what the room
expects. Synthetic speech does fire the wake model: measured at 1.00 against a
0.50 threshold. It is not a substitute for testing Chris's own voice against
the verifier, which is a different question, and this deliberately does not
answer it.
"""
from __future__ import annotations

import argparse
import asyncio
import array
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import websockets

RATE = 16000
CHUNK = 1280           # 80 ms, the size ears.py reads from every other client
REAL_TIME = CHUNK / RATE


def synthesize(text: str, voice: str = "", rate: int = 175) -> bytes:
    """Say it, and hand back raw 16 kHz mono little-endian Int16.

    `say` writes this format itself, so there is no conversion step and
    nothing to get wrong: --file-format=WAVE with LEI16@16000 is one channel,
    16 kHz, Int16, which is exactly what every other client sends. Through a
    file because `say` cannot stream a header it has not finished writing.

    The `wave` module reads the frames rather than skipping a fixed number of
    header bytes: a WAV header is not a fixed length, and a guess that is
    usually right produces audio that is quietly offset.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "s.wav"
        cmd = ["say", "-o", str(path), "--file-format=WAVE",
               "--data-format=LEI16@16000", "-r", str(rate)]
        if voice:
            cmd += ["-v", voice]
        subprocess.run(cmd + [text], check=True, capture_output=True)
        with wave.open(str(path), "rb") as w:
            assert w.getframerate() == RATE and w.getnchannels() == 1, \
                f"say produced {w.getnchannels()}ch at {w.getframerate()}Hz"
            return w.readframes(w.getnframes())


def silence(seconds: float) -> bytes:
    """Digital zeros. The end of an utterance is detected by silence, so a
    test that stops sending mid-word never gets an answer at all."""
    return b"\x00\x00" * int(RATE * seconds)


def room_tone(seconds: float, dbfs: float = -28.0) -> bytes:
    """A room with a person in it who is not talking yet.

    Not the same thing as `silence`, and the difference is the whole point.
    A real room is never zeros: Chris pauses to think and still shifts in his
    chair. The session's idle clock has to tell that apart from an empty
    room, and a test made of zeros cannot ask it to.

    The default sits above the wake gate's own voice floor and well under a
    spoken word, so it reads as occupied without reading as speech.
    """
    import random
    amp = int(32768 * 10 ** (dbfs / 20.0))
    rng = random.Random(7)          # same room every run
    a = array.array("h", [rng.randint(-amp, amp) for _ in range(int(RATE * seconds))])
    return a.tobytes()


class Mouth:
    """One conversation with Burse, and everything it produced."""

    def __init__(self, host: str, device: str = "qa-mouth") -> None:
        self.url = f"ws://{host}:18132"
        self.device = device
        self.events: list[dict] = []
        self.audio_bytes = 0
        self.spoke_at = 0.0      # when his voice last arrived, for the tail
        self.started = 0.0

    def _note(self, kind: str, **extra) -> None:
        self.events.append(dict(extra, at=round(time.perf_counter() - self.started, 2),
                                kind=kind))

    async def say(self, pcm: bytes, listen_for: float = 25.0) -> dict:  # noqa: C901
        """Stream audio in, then wait for him to be done answering."""
        self.started = time.perf_counter()
        async with websockets.connect(self.url, max_size=2 ** 20) as ws:
            await ws.send(json.dumps({"hello": {
                "id": self.device, "name": "QA mouth",
                # Remote ears refuse a hello without the room token. Loopback
                # runs need none, so an unset env stays fine for --local.
                "token": os.environ.get("HOMECTL_TOKEN", ""),
                # Borrow, so this takes the microphone for as long as the test
                # runs and hands it straight back. Never the dock: a test must
                # not still hold the room's ear after it exits.
                "mic": False, "borrow": True,
                # Not the room, so the answer comes back here as text rather
                # than being spoken into a bedroom nobody is standing in.
                "room": False}}))

            # Never call the turn over while we are still talking. The
            # reader stops 2.5 s after his voice goes quiet, which is right
            # for one question and wrong for two: he answers the greeting,
            # goes quiet, and the reader hung up during the pause before the
            # actual request had been spoken.
            speaking_for = len(pcm) / (2 * RATE)
            reader = asyncio.create_task(
                self._read(ws, listen_for, quiet_after=speaking_for))
            # Real time on purpose. Silence detection and the follow-up window
            # are wall-clock, so audio pushed faster than it was spoken arrives
            # as one impossible burst and the utterance never closes.
            for i in range(0, len(pcm), CHUNK * 2):
                await ws.send(pcm[i:i + CHUNK * 2])
                await asyncio.sleep(REAL_TIME)

            # And keep breathing. A real microphone never stops sending, and
            # both paths depend on that: the transcribe path closes an
            # utterance on silence it can hear, and a live session decides the
            # turn is over the same way. Stopping dead at the last word is a
            # test that hangs and looks like a broken agent.
            hush = b"\x00\x00" * CHUNK
            while not reader.done():
                await ws.send(hush)
                await asyncio.sleep(REAL_TIME)
            await reader
        return self.result()

    async def _read(self, ws, listen_for: float,
                    quiet_after: float = 0.0) -> None:
        deadline = time.perf_counter() + listen_for
        talking_until = time.perf_counter() + quiet_after
        while time.perf_counter() < deadline:
            try:
                msg = await asyncio.wait_for(ws.recv(),
                                             timeout=max(0.1, deadline - time.perf_counter()))
            except (asyncio.TimeoutError, websockets.ConnectionClosed):
                return
            if isinstance(msg, bytes):
                if not self.audio_bytes:
                    self._note("voice")
                self.audio_bytes += len(msg)
                self.spoke_at = time.perf_counter()
                continue
            try:
                row = json.loads(msg)
            except ValueError:
                continue
            if row.get("state"):
                self._note("state", state=row["state"], heard=row.get("heard"),
                           text=row.get("text"))
            if row.get("say"):
                self._note("say", text=row["say"])
                if time.perf_counter() > talking_until:
                    return      # he has finished answering, and so have we
            # A live session says what it said as it says it, and there is no
            # closing `say`. The turn is over when his voice stops arriving,
            # so wait out a quiet tail rather than cutting him off mid-word.
            if (self.spoke_at and time.perf_counter() > talking_until
                    and time.perf_counter() - self.spoke_at > 2.5):
                return
            if row.get("role"):
                self._note("role", role=row["role"])

    def result(self) -> dict:
        """What happened, in the terms a test asserts on."""
        # Everything, not the first fragment.
        #
        # Both of these used to be `next(...)`, which was wrong twice over. A
        # reply arrives in pieces, so an assertion only ever saw "It's
        # twelve" of "It's twelve fifty one PM". And once the wake word
        # started reaching the model, the FIRST thing heard in every exchange
        # became "Hey, Jarvis." and every scenario that asks about what came
        # after it failed on a harness bug rather than on the product.
        states = [e["state"] for e in self.events if e["kind"] == "state"]
        said = next((e for e in self.events if e["kind"] == "say"), None)
        spoken = " ".join(e["text"] for e in self.events
                          if e["kind"] == "say" and e.get("text"))
        answer = " ".join(e["text"] for e in self.events
                          if e["kind"] == "state" and e.get("text")) or None
        voice_at = next((e["at"] for e in self.events if e["kind"] == "voice"), None)
        heard = " ".join(e["heard"] for e in self.events
                         if e["kind"] == "state" and e.get("heard")) or None
        woke = next((e["at"] for e in self.events
                     if e["kind"] == "state" and e["state"] in ("wake", "live",
                                                               "listening")), None)
        return {
            "woke": woke is not None,
            "wake_s": woke,
            "heard": heard,
            "answer": spoken or answer,
            "answer_s": (said or {}).get("at") or voice_at,
            "voice_bytes": self.audio_bytes,
            "states": states,
            "events": self.events,
        }


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", help='what to say, wake word included')
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--voice", default="", help="a macOS voice name")
    ap.add_argument("--rate", type=int, default=175, help="words per minute")
    ap.add_argument("--tail", type=float, default=1.4,
                    help="seconds of silence after, so the utterance closes")
    ap.add_argument("--wait", type=float, default=25.0,
                    help="how long to listen for an answer")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--device", default="qa-mouth")
    args = ap.parse_args()

    pcm = silence(0.3) + synthesize(args.text, args.voice, args.rate) \
        + silence(args.tail)
    out = await Mouth(args.host, args.device).say(pcm, listen_for=args.wait)

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"said    : {args.text}")
        print(f"woke    : {out['woke']}"
              + (f" after {out['wake_s']}s" if out["woke"] else ""))
        print(f"heard   : {out['heard']!r}")
        print(f"answer  : {out['answer']!r}"
              + (f" after {out['answer_s']}s" if out["answer_s"] else ""))
        print(f"his voice: {out['voice_bytes']} bytes")
    return 0 if out["woke"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
