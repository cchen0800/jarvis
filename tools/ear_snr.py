#!/usr/bin/env python3
"""What the StreamCam actually hears, in numbers.

"Jarvis cannot hear me over the TV" has three different causes and they need
three different fixes, so guessing is expensive. Run this while the room is
loud, say the wake word into it, and read off which one it is:

  the music is louder than the voice   -> a signal-to-noise problem
  peak pinned near 1.0                 -> the mic is clipping; drop the gain
  both quiet, and the score never lifts -> the input gain is too low

Reads the same device ears.py does and scores every frame with the same wake
model, so the numbers here are the numbers the daemon sees.

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/ear_snr.py 15'
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from homectl import config, settings          # noqa: E402

RATE = 16000
CHUNK = 1280                  # 80 ms, openwakeword's preferred frame
MIC = config.ENV.get("EARS_MIC_NAME", "streamcam")


def _device(want: str):
    import sounddevice as sd
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and want in d["name"].lower():
            return i, d["name"]
    raise SystemExit(f"no input device matching {want!r}")


def main() -> int:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
    import sounddevice as sd
    from openwakeword.model import Model

    idx, name = _device(MIC)
    wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    threshold = 1.0 - float(settings.get("wake_sensitivity"))
    print(f"listening to {name} for {seconds:.0f}s; "
          f"wake fires at {threshold:.2f}")
    print("say the wake word two or three times, over whatever is playing\n")
    print(f"{'t':>5}  {'rms':>7}  {'peak':>6}  {'dBFS':>7}  score")

    rows: list[tuple[float, float, float, float]] = []
    with sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16",
                           blocksize=CHUNK, device=idx) as stream:
        started = time.time()
        while time.time() - started < seconds:
            data, overflowed = stream.read(CHUNK)
            pcm = np.frombuffer(bytes(data), dtype=np.int16)
            f = pcm.astype(np.float32) / 32768.0
            rms, peak = float(np.sqrt(np.mean(f ** 2))), float(np.abs(f).max())
            score = wake.predict(pcm)["hey_jarvis"]
            db = 20 * np.log10(max(rms, 1e-6))
            rows.append((time.time() - started, rms, peak, score))
            if score > 0.05 or peak > 0.95 or overflowed:
                flag = " CLIPPING" if peak > 0.95 else ""
                flag += " OVERFLOW" if overflowed else ""
                print(f"{rows[-1][0]:5.1f}  {rms:7.4f}  {peak:6.3f}  "
                      f"{db:7.1f}  {score:.2f}{flag}")

    if not rows:
        print("no audio at all")
        return 1
    rms = np.array([r[1] for r in rows])
    peak = np.array([r[2] for r in rows])
    score = np.array([r[3] for r in rows])
    quiet = float(np.percentile(rms, 20))     # the room between the words
    loud = float(np.percentile(rms, 95))      # the voice, over it
    print(f"\nroom floor (20th pct)  {quiet:.4f}  ({20*np.log10(max(quiet,1e-6)):.0f} dBFS)")
    print(f"loudest 5%             {loud:.4f}  ({20*np.log10(max(loud,1e-6)):.0f} dBFS)")
    print(f"headroom over the room {20*np.log10(max(loud,1e-6)/max(quiet,1e-6)):.0f} dB")
    print(f"clipped frames         {int((peak > 0.95).sum())} of {len(rows)}")
    print(f"best wake score        {score.max():.2f}   (fires at {threshold:.2f})")
    print(f"frames over threshold  {int((score >= threshold).sum())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
