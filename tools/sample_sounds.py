#!/usr/bin/env python3
"""Record the sounds a snap detector has to learn, with the TV as the coach.

Two snaps are going to wake Jarvis. A detector needs to hear what Chris's
snaps sound like on the room's own microphone, and what they must NOT be
mistaken for: a clap, a knock, the keyboard, ordinary talk, and the room doing
nothing. This script asks for each of those in turn, on the stage, records it
from the StreamCam, checks it heard what it asked for, and files the clips.

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/sample_sounds.py'
    ... --quick        a third of the reps, to try the flow
    ... --no-wake      leave the TV input alone (cards still land on the stage)

Clips land in var/snap_clips/<label>/ as 16 kHz mono WAV, one clip per take,
with var/snap_clips/manifest.jsonl saying what each one is and what the
transient counter heard in it. Run it more than once: every run adds.

This takes the TV. Chris runs it on purpose, so the cards wake the screen by
default; nothing else in the repo should copy that.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from homectl import config  # noqa: E402

RATE = 16000
CHUNK = 1280                  # 80 ms, the same frame the ears use
MIC = config.ENV.get("EARS_MIC_NAME", "streamcam")
OUT = config.APP_DIR / "var" / "snap_clips"
HOMECTL = f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}"
TOKEN = config.ENV.get("HOMECTL_TOKEN", "")

# A snap is a click: one frame far above the room and gone by the next. The
# counter works in 10 ms frames and calls a frame an onset when it stands this
# far above the clip's own quiet parts and the frame before it did not.
FRAME_MS = 10
ONSET_OVER_FLOOR = 8.0        # x8 in amplitude, about 18 dB
ONSET_MERGE_MS = 60           # one snap rings for a few frames; count it once
SNAP_GAP_MS = (100, 900)      # two snaps this far apart are a double snap

# label, what the card says, seconds per take, how many takes, how many
# transients a take should hold (None: do not check), and a note for the
# manifest. The order is deliberate: the room first, so the floor is honest,
# then the thing we want, then the things it must not be.
STEPS = [
    ("room",  "Stay quiet", "The room with nobody doing anything.", 20, 1, 0),
    ("snap2", "Snap twice", "Two snaps, about half a second apart.", 3, 30, 2),
    ("clap",  "Clap once",  "One clap.", 3, 8, 1),
    ("knock", "Knock once", "Knock the desk or a door, once.", 3, 8, 1),
    ("keys",  "Type",       "Type on the keyboard the whole time.", 15, 1, None),
    ("talk",  "Talk",       "Say anything, normal voice, the whole time.", 15, 1, None),
]
# Every ten double snaps the card sends him somewhere else in the room, so
# the detector learns a snap from across the room and not only from the desk.
PLACES = ["at the desk", "from the bed", "from the doorway", "by the window"]


def post(path: str, body: dict) -> None:
    try:
        req = urllib.request.Request(
            HOMECTL + path, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {TOKEN}"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:                 # the screen is a coach, not a gate
        print(f"  (stage: {e})")


class Card:
    """One text card on the stage, rewritten in place."""

    def __init__(self, wake: bool) -> None:
        self.wake = wake

    def show(self, title: str, body: str) -> None:
        post("/tv/show", {"kind": "text", "title": title, "body": body,
                          "hold": 600, "wake": self.wake})
        self.wake = False                  # take the TV once, not every card

    def home(self) -> None:
        post("/tv/show", {"kind": "home", "wake": False})


class Mic:
    """The StreamCam, read the way the ears read it, into a ring."""

    def __init__(self) -> None:
        import sounddevice as sd
        self.sd = sd
        self.idx = self.name = None
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and MIC in d["name"].lower():
                self.idx, self.name = i, d["name"]
                break
        if self.idx is None:
            raise SystemExit(f"no input device matching {MIC!r}")
        self.lock = threading.Lock()
        self.buf = np.zeros(0, dtype=np.int16)
        self.stop = threading.Event()

    def __enter__(self):
        self.stream = self.sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK,
            device=self.idx)
        self.stream.start()
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=2)
        self.stream.stop()
        self.stream.close()

    def _pump(self) -> None:
        while not self.stop.is_set():
            data, _ = self.stream.read(CHUNK)
            pcm = np.frombuffer(bytes(data), dtype=np.int16)
            with self.lock:
                self.buf = np.concatenate([self.buf, pcm])[-RATE * 60:]

    def take(self, seconds: float) -> np.ndarray:
        """Discard what came before, wait, and return exactly this long."""
        with self.lock:
            self.buf = np.zeros(0, dtype=np.int16)
        deadline = time.time() + seconds + 0.2
        while time.time() < deadline:
            time.sleep(0.05)
        with self.lock:
            return self.buf[-int(seconds * RATE):].copy()


def transients(pcm: np.ndarray, rate: int = RATE) -> list[int]:
    """Where the clicks are, in milliseconds from the start of the clip.

    Pure and testable: tests/ synthesise clicks and count them here.
    """
    if pcm.size < rate // 10:
        return []
    x = pcm.astype(np.float32) / 32768.0
    n = int(rate * FRAME_MS / 1000)
    frames = x[: (x.size // n) * n].reshape(-1, n)
    peak = np.abs(frames).max(axis=1)
    # The floor is the quiet half of the clip, not its mean: a clip that is
    # mostly click would otherwise raise its own bar.
    floor = max(float(np.median(peak)), 0.002)
    hot = peak > floor * ONSET_OVER_FLOOR
    out: list[int] = []
    for i in range(1, len(hot)):
        if hot[i] and not hot[i - 1]:
            at = i * FRAME_MS
            if not out or at - out[-1] > ONSET_MERGE_MS:
                out.append(at)
    return out


def is_double_snap(onsets: list[int]) -> bool:
    if len(onsets) != 2:
        return False
    gap = onsets[1] - onsets[0]
    return SNAP_GAP_MS[0] <= gap <= SNAP_GAP_MS[1]


def save(label: str, pcm: np.ndarray, meta: dict) -> Path:
    folder = OUT / label
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{label}-{int(time.time() * 1000)}.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.astype(np.int16).tobytes())
    meta = dict(meta, label=label, path=str(path), at=time.time(),
                rms=float(np.sqrt(np.mean((pcm / 32768.0) ** 2))),
                peak=float(np.abs(pcm).max() / 32768.0))
    with open(OUT / "manifest.jsonl", "a") as f:
        f.write(json.dumps(meta) + "\n")
    return path


def verdict(expect: int | None, onsets: list[int]) -> tuple[bool, str]:
    """Did the take hold what the card asked for, and what to say about it."""
    if expect is None:
        return True, "got it"
    if expect == 0:
        return (not onsets, "quiet, good" if not onsets
                else f"heard {len(onsets)} bangs; once more, quieter")
    if expect == 2:
        if is_double_snap(onsets):
            return True, f"two snaps, {onsets[1] - onsets[0]} ms apart"
        if len(onsets) == 2:
            return False, f"two, but {onsets[1] - onsets[0]} ms apart; closer"
        return False, f"heard {len(onsets)}, not 2; once more"
    if len(onsets) == expect:
        return True, "got it"
    return False, f"heard {len(onsets)}, not {expect}; once more"


def countdown(card: Card, title: str, body: str, secs: int = 3) -> None:
    for n in range(secs, 0, -1):
        card.show(title, f"{body}   ·   in {n}")
        time.sleep(1)


def run(quick: bool, wake: bool) -> int:
    card = Card(wake)
    OUT.mkdir(parents=True, exist_ok=True)
    kept = {label: 0 for label, *_ in STEPS}
    with Mic() as mic:
        print(f"recording from {mic.name} into {OUT}")
        card.show("Sound check", "A few minutes of snaps, claps and quiet. "
                  "Do what the screen says.")
        time.sleep(4)
        for label, title, body, secs, reps, expect in STEPS:
            reps = max(1, reps // 3) if quick else reps
            done = tries = 0
            place = ""
            while done < reps and tries < reps * 2:
                if label == "snap2":
                    want = PLACES[min(done // 10, len(PLACES) - 1)]
                    if want != place:
                        place = want
                        card.show(f"Move {place}", "Take your time.")
                        time.sleep(6)
                tag = f"{done + 1} of {reps}" if reps > 1 else ""
                countdown(card, title, f"{body}  {tag}".strip(),
                          3 if secs <= 3 else 2)
                card.show(title, f"● recording{' ' + tag if tag else ''}")
                pcm = mic.take(secs)
                onsets = transients(pcm)
                ok, said = verdict(expect, onsets)
                tries += 1
                if ok:
                    done += 1
                    kept[label] += 1
                    save(label, pcm, {"onsets_ms": onsets, "place": place,
                                      "expect": expect})
                print(f"{label:6s} {tag:9s} {'ok ' if ok else 'no '} {said}"
                      f"  onsets={onsets}")
                card.show(title, ("✓ " if ok else "✗ ") + said)
                time.sleep(1.2)
        card.show("Done", ", ".join(f"{k} {v}" for k, v in kept.items()))
        time.sleep(5)
        card.home()
    print("\nkept:", json.dumps(kept))
    print(f"clips in {OUT}; the log is {OUT / 'manifest.jsonl'}")
    return 0


def main() -> int:
    args = sys.argv[1:]
    return run(quick="--quick" in args, wake="--no-wake" not in args)


if __name__ == "__main__":
    raise SystemExit(main())
