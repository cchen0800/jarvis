"""The intercom and the effects: a voice, or a bit of fun, sent to a TV.

Chris, 2026-10-03: "an intercom feature where I can speak to either the
living room TV or my TV. Just like Apple HomePod." And after it, "other fun
little features", in the spirit of the old /echo (homectl/echo.py).

One small protocol for both rooms. The phone names a room (or both) and one
thing to do there, this module checks it, and server.py hands the checked
`spec` to each TV: the bedroom's page takes it as an act (tvos/bridge.js),
the living room's P3 takes it through the gateway (livingroom/server.mjs).
Both TVs run the same script on it, tvos/fx.js, which draws and plays.

What a spec can be:

- intercom: the voice the phone recorded, played after a chime, with a card
  on the screen. `voice` changes how it sounds (chipmunk, giant, robot, echo).
- message: a short line of text, shown large, with the same chime.
- echo: a word and an emoji scattered across the screen, the way iMessage
  does it. The bedroom's voice and lights are still homectl/echo.py's.
- burst: confetti, fireworks, hearts or balloons over whatever is on.
- sound: one of the soundboard's sounds. Each one is made in the page from
  plain tones and noise, so no sound file is stored or sent.
- answer: what Jarvis answered to the phone's Ask button, as a card at the
  bottom of the screen. Made here only (answer()), never by the phone.

And one thing that is not a spec: Stop. It ends whatever is playing in a
room, on the screen, in the speakers and on the lights, and the lights go
back to how they were (server.py _fx_stop).

Nothing here talks to a screen, a speaker or the network, so the whole
module is testable without a room.
"""
from __future__ import annotations

import secrets
import struct
import threading
import time
from array import array

ROOMS = ("bedroom", "living")
ROOM_NAMES = {"bedroom": "bedroom", "living": "living room"}
VOICES = ("normal", "chipmunk", "giant", "robot", "echo")
BURSTS = ("confetti", "fireworks", "hearts", "balloons")
SOUNDS = ("airhorn", "rimshot", "trombone", "applause", "crickets")

# The phone records 16 kHz mono 16-bit PCM, the same as hold-to-talk
# (/listen), so nothing between the phone and the TV has to decode anything.
RATE = 16000
MIN_S = 0.4            # shorter than this is a tap, not a sentence
MAX_S = 30.0
MAX_BYTES = int(MAX_S * RATE) * 2
# A microphone can open and send only zeros (it has, more than once). A clip
# whose loudest sample is under this is treated as nothing heard.
QUIET_PEAK = 300       # out of 32767
BARS = 48              # the picture of the voice the TV draws
MAX_TEXT = 120
SAY_TEXT = 300         # a spoken line (POST /fx/say); about 20 seconds of speech
KEEP_CLIPS = 6
KEEP_S = 300.0


def targets(to) -> list[str]:
    """"bedroom", "living" or "both", as the rooms to send to."""
    if to == "both":
        return list(ROOMS)
    if to in ROOMS:
        return [to]
    raise ValueError("Send it to the bedroom, the living room, or both.")


def measure(pcm: bytes) -> dict:
    """The clip checked and measured: its length, and BARS loudness values
    from 0 to 1 for the picture of the voice. ValueError says why not."""
    if not isinstance(pcm, (bytes, bytearray)) or len(pcm) < 2:
        raise ValueError("No audio arrived. Hold the button while you talk.")
    if len(pcm) > MAX_BYTES:
        raise ValueError(f"That is longer than {MAX_S:g} seconds.")
    samples = array("h")
    samples.frombytes(bytes(pcm[:len(pcm) - len(pcm) % 2]))
    seconds = len(samples) / RATE
    if seconds < MIN_S:
        raise ValueError("Hold the button while you talk.")
    step = max(1, len(samples) // BARS)
    peaks = []
    for i in range(BARS):
        part = samples[i * step:(i + 1) * step]
        peaks.append(max(max(part), -min(part)) if part else 0)
    loudest = max(peaks)
    if loudest < QUIET_PEAK:
        raise ValueError("The phone's microphone sent silence. Nothing was played.")
    return {"seconds": round(seconds, 2), "peak": loudest,
            "peaks": [round(p / loudest, 2) for p in peaks]}


def wav(pcm: bytes) -> bytes:
    """The raw samples with a WAV header on them, which every browser plays."""
    pcm = bytes(pcm[:len(pcm) - len(pcm) % 2])
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", len(pcm)) + pcm)


def spoken(text) -> str:
    """The words for a spoken intercom line, checked. ValueError says why not."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Type what to say.")
    text = " ".join(text.split())
    if len(text) > SAY_TEXT:
        raise ValueError(f"Keep it under {SAY_TEXT} letters.")
    return text


def pcm_from(path) -> bytes:
    """A rendered speech file (any rate, mono or stereo) as the raw 16 kHz mono
    samples a phone clip is, so a spoken line goes the same way as a voice.
    afconvert ships with macOS, the same tool homectl/speech.py uses."""
    import os
    import subprocess
    import tempfile
    import wave
    fd, out = tempfile.mkstemp(suffix=".wav", prefix="homectl-fx-")
    os.close(fd)
    try:
        subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1",
                        str(path), out], check=True, capture_output=True, timeout=30)
        with wave.open(out, "rb") as w:
            return w.readframes(w.getnframes())
    finally:
        os.unlink(out)


class Clips:
    """The last few intercom clips, in memory only, for a few minutes.

    The bedroom's page fetches its clip by id. A voice message is not kept:
    nothing is written to disk, and a restart forgets them all."""

    def __init__(self, keep: int = KEEP_CLIPS, seconds: float = KEEP_S,
                 clock=time.time):
        self.keep, self.seconds, self.clock = keep, seconds, clock
        self.lock = threading.Lock()
        self.rows: dict[str, tuple[float, bytes]] = {}

    def put(self, data: bytes) -> str:
        clip_id = secrets.token_hex(8)
        with self.lock:
            self._prune()
            self.rows[clip_id] = (self.clock(), data)
            while len(self.rows) > self.keep:
                del self.rows[next(iter(self.rows))]
        return clip_id

    def get(self, clip_id) -> bytes | None:
        with self.lock:
            self._prune()
            row = self.rows.get(str(clip_id or ""))
        return row[1] if row else None

    def _prune(self) -> None:
        old = self.clock() - self.seconds
        for key in [k for k, (at, _) in self.rows.items() if at < old]:
            del self.rows[key]


def _stamp(spec: dict) -> dict:
    """An id of its own for each send, so a page that sees the same act
    twice plays it once."""
    return dict(spec, id=secrets.token_hex(6))


def intercom(measured: dict, voice: str = "normal") -> dict:
    """The spec for a voice clip. The clip itself is added per room by
    server.py: an address for the bedroom, the bytes for the living room."""
    if voice not in VOICES:
        raise ValueError("Pick a voice: " + ", ".join(VOICES) + ".")
    return _stamp({"kind": "intercom", "voice": voice,
                   "seconds": measured["seconds"], "peaks": measured["peaks"]})


ANSWER_HEARD_MAX = 160
ANSWER_MAX = 600


def answer(heard: str, text: str) -> dict:
    """The card for an answer to the phone's Ask button: what he said, small,
    and the answer under it, at the bottom of the TV until it has been read.
    No sound, and quiet in every page: he is holding the phone that asked,
    and the TV may be playing something. ValueError for an empty answer."""
    heard = " ".join(str(heard or "").split())
    text = " ".join(str(text or "").split())
    if not text:
        raise ValueError("There is no answer to show.")
    if len(heard) > ANSWER_HEARD_MAX:
        heard = heard[:ANSWER_HEARD_MAX - 1].rstrip() + "…"
    if len(text) > ANSWER_MAX:
        text = text[:ANSWER_MAX - 1].rstrip() + "…"
    return _stamp({"kind": "answer", "heard": heard, "text": text, "quiet": True})


def volume(level, muted: bool = False) -> dict:
    """The volume bar a TV draws over whatever is on it (tvos/fx.js), with
    the level the TV itself read back. No sound: quiet in every page."""
    level = max(0, min(100, int(round(float(level)))))
    return _stamp({"kind": "volume", "level": level, "muted": bool(muted), "quiet": True})


def validate(body) -> dict:
    """An effect from the phone, checked, as the spec a TV page takes.
    A closed list: anything else is a ValueError and nothing is sent."""
    if not isinstance(body, dict):
        raise ValueError("Invalid effect.")
    kind = body.get("kind")
    if kind == "message":
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Type a message.")
        text = " ".join(text.split())
        if len(text) > MAX_TEXT:
            raise ValueError(f"Keep it under {MAX_TEXT} letters.")
        return _stamp({"kind": "message", "text": text})
    if kind == "echo":
        from . import echo
        parsed = echo.parse(body.get("text") if isinstance(body.get("text"), str) else "")
        if not parsed["word"] and not parsed["emoji"]:
            raise ValueError("Type a word or an emoji to echo.")
        return _stamp({"kind": "echo", "word": parsed["word"], "emoji": parsed["emoji"],
                       "count": echo.SCREEN_COUNT, "takes": echo.takes_for(parsed["word"]),
                       "hold": echo.hold_for(parsed["word"])})
    if kind == "burst":
        if body.get("name") not in BURSTS:
            raise ValueError("Pick confetti, fireworks, hearts or balloons.")
        return _stamp({"kind": "burst", "name": body["name"]})
    if kind == "sound":
        if body.get("name") not in SOUNDS:
            raise ValueError("Pick a sound from the board.")
        return _stamp({"kind": "sound", "name": body["name"]})
    raise ValueError("Unsupported effect.")


def stopped(results: dict) -> dict:
    """What the phone is told after Stop, from what each room answered:
    "Stopped", or each room that could not stop with its reason."""
    took = [r for r in ROOMS if results.get(r, {}).get("ok")]
    failed = {r: results[r] for r in ROOMS if r in results and not results[r].get("ok")}
    notes = [results[r]["note"] for r in took if results[r].get("note")]
    parts = ["Stopped"] if took else []
    for room, got in failed.items():
        why = str(got.get("why") or "it did not answer").rstrip(".")
        parts.append(f"{ROOM_NAMES[room].capitalize()}: {why}")
    parts.extend(notes)
    out = {"ok": bool(took), "rooms": results}
    out["message" if took else "error"] = ". ".join(parts) + "."
    if took and (failed or notes):
        out["partial"] = True
    return out


def summary(results: dict) -> dict:
    """What the phone is told, from what each room answered. Never "sent"
    for a room that did not take it: each failure is named with its reason."""
    took = [r for r in ROOMS if results.get(r, {}).get("ok")]
    failed = {r: results[r] for r in ROOMS if r in results and not results[r].get("ok")}
    notes = [results[r]["note"] for r in took if results[r].get("note")]
    parts = []
    if len(took) == 2:
        parts.append("On both TVs")
    elif took:
        parts.append(f"On the {ROOM_NAMES[took[0]]} TV")
    for room, got in failed.items():
        why = str(got.get("why") or "it did not answer").rstrip(".")
        parts.append(f"{ROOM_NAMES[room].capitalize()}: {why}")
    parts.extend(notes)
    out = {"ok": bool(took), "rooms": results}
    out["message" if took else "error"] = ". ".join(parts) + "."
    if took and (failed or notes):
        out["partial"] = True
    return out
