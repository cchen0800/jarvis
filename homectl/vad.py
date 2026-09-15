"""Was that a voice at all?

The wake model answers "did that sound like his name". It cannot answer the
question underneath it, and it does not try: a GameCube button, a knuckle on
the headboard and a fan bearing all reach the word model as sound, and the
word model scores them the way it scores everything, which is a number
between 0 and 1. Measured on the Mini 2026-09-02: six of thirty-eight wakes
that day opened a session in which nobody spoke, firing at room-noise level
(-53 dBFS over a -42 dBFS room) with scores of 0.52 to 0.74. Real wakes live
in that same band. No threshold separates them, because loudness and
word-likeness are the only two axes `ears.py` has, and both of those sounds
sit in the same place on both.

This is a third axis. Silero VAD is a 2 MB LSTM that answers one question
every 32 ms: is a human vocal tract making this sound? It does not know the
word, it does not know the speaker, and that is the point. Measured here on
2026-09-08 against Chris's own wake clips in var/wake_clips:

    real "hey jarvis"   1.00, and 22 of 32 windows over 0.5
    two snaps           0.01
    loud hiss           0.03
    60 Hz hum           0.02
    quiet room noise    0.14

Cost is 0.073 ms per window, so about 0.15 ms per 80 ms frame. It runs on the
onnxruntime that openwakeword already loaded.

**What it cannot do, so nobody expects it to.**

- **It is not a speaker gate.** A television talking is speech, and this says
  so. Telling Chris's voice from the TV's is `homectl/voices.py` and the
  trained wake verifier, and it stays their job.
- **It cannot hear past Jarvis.** His own voice comes back through the same
  microphone, so while he is talking this reads speech no matter who else is
  in the room. The barge-in gate is therefore no tighter than it was; it is
  only no longer open to a click.
- **It must never gate the snaps.** Two snaps are his name by Chris's own ask
  (homectl/snaps.py), and a snap is precisely a sound with no voice in it. A
  VAD in front of the snap rule would delete the feature. Whether a snap was
  a finger or a controller is `homectl/snapguard.py`, judged on what the
  session came back with, which is the only place that question can be
  answered.

**Every failure here is silence, so every failure opens the gate.** A missing
model file, a bad download, an onnxruntime that will not load, an exception
mid-frame: each one turns the gate off for the life of the process and says so
once. `EARS_VAD=0` turns it off by hand, and like every other knob in this
repo that means a line in `.env`, not a shell variable: `config.ENV` reads
that file and never `os.environ`. The room has forgiven a false wake every time and has never once
forgiven Jarvis going quiet, so the safe direction is only one way.

The model is not in git. The deploy hook runs tools/install_voice_models.py,
which installs a pinned, checksum-verified artifact and checks real inference
before the ear restarts. Run that installer after a fresh local checkout too.
Without it the gate is off and the health report says why.

"""
from __future__ import annotations

import os
import sys
import threading
import time

import numpy as np

from . import config

MODEL = config.APP_DIR / "var" / "models" / "silero_vad.onnx"

# Silero's own numbers, and there is no reason to invent others: 16 kHz, and
# 512 samples (32 ms) per decision, prefixed with the 64 samples that came
# before it. That 64-sample context is not optional. Fed 512 samples with no
# context the model reads its own first 64 as history, scores the remaining
# 448 of a clear "hey jarvis" at 0.003, and the gate would then refuse every
# real wake in the room.
RATE = 16000
WINDOW = 512
CONTEXT = 64

# A window this confident is a voice. Silero's default, and the measured
# separation here is so wide (1.00 against 0.14) that tuning it would be
# tuning noise.
SPEECH = float(config.ENV.get("EARS_VAD_SPEECH", "0.5"))

# How stale the last voice may be and still explain a wake now. "hey jarvis"
# runs about 0.8 s and openwakeword fires on the frame that ends it, so the
# voice is always in the recent past, never in this frame. Generous on
# purpose: a window too tight refuses a real wake, which is the failure that
# costs a day, and a window too loose lets through a click that followed
# somebody talking, which costs a moment.
RECENT_S = float(config.ENV.get("EARS_VAD_RECENT", "2.0"))

# The floor under the rule. A wake this confident goes through whatever this
# model thinks it heard. The false wakes worth stopping score 0.52 to 0.74,
# so the ceiling costs nothing measurable and it means no VAD misreading can
# ever cost Chris his name.
TRUST = float(config.ENV.get("EARS_VAD_TRUST", "0.9"))

_SESSION = None
_LOCK = threading.Lock()
_BROKEN = False


def log(msg: str) -> None:
    print(f"vad: {msg}", file=sys.stderr, flush=True)


def enabled() -> bool:
    """Off with `EARS_VAD=0` in .env, and off by absence of the model."""
    if config.ENV.get("EARS_VAD", "1") in ("0", "false", "no"):
        return False
    return not _BROKEN


def _session():
    """Load once. Any failure disables the gate for good, loudly, once."""
    global _SESSION, _BROKEN
    if _BROKEN:
        return None
    with _LOCK:
        if _SESSION is None:
            try:
                if not MODEL.exists():
                    raise FileNotFoundError(
                        f"{MODEL} is missing; see the module docstring for "
                        "the one curl that fetches it")
                import onnxruntime as ort
                opts = ort.SessionOptions()
                # onnxruntime's warnings about this graph's LSTM shapes are
                # noise on every frame, and this log is read by a person.
                opts.log_severity_level = 3
                # One thread. This runs on the event loop between two
                # openwakeword calls; a pool that fights the audio thread for
                # cores is a worse trade than 0.07 ms.
                opts.intra_op_num_threads = 1
                _SESSION = ort.InferenceSession(
                    str(MODEL), sess_options=opts,
                    providers=["CPUExecutionProvider"])
                log(f"speech gate ready ({MODEL.name})")
            except Exception as e:
                _BROKEN = True
                log(f"no speech gate ({type(e).__name__}: {e}); "
                    "every sound is treated as a voice, as before")
                return None
        return _SESSION


class Gate:
    """One per microphone, because the model carries state per stream.

    Feed it every frame the ear scores, in order. Ask it whether a voice has
    been in the room lately. It answers True when it does not know.
    """

    def __init__(self) -> None:
        self.state = np.zeros((2, 1, 128), dtype=np.float32)
        self.context = np.zeros(CONTEXT, dtype=np.float32)
        self.tail = np.zeros(0, dtype=np.float32)
        self.last_speech = 0.0     # when a voice was last certain
        self.last_prob = 0.0       # the newest window's answer, for the log
        self.windows = 0           # decisions made, ever
        self.broken = False        # this stream gave up; the others may not

    def feed(self, chunk: np.ndarray) -> float:
        """Score a frame of Int16 mono. Returns the loudest voice in it.

        Never raises. A stream that throws stops asking and starts saying
        "there is a voice", which is the answer that keeps Jarvis listening.
        """
        if self.broken or not enabled():
            return 1.0
        sess = _session()
        if sess is None:
            return 1.0
        try:
            x = np.concatenate(
                [self.tail, chunk.astype(np.float32) / 32768.0])
            best = 0.0
            i = 0
            sr = np.array(RATE, dtype=np.int64)
            while i + WINDOW <= len(x):
                window = x[i:i + WINDOW]
                prob, self.state = sess.run(
                    None, {"input": np.concatenate(
                        [self.context, window])[None, :],
                        "state": self.state, "sr": sr})
                self.context = window[-CONTEXT:]
                best = max(best, float(prob[0][0]))
                self.windows += 1
                i += WINDOW
            # 80 ms is two and a half windows, so a quarter of every frame is
            # carried into the next one rather than dropped. Dropped, the
            # model would read a 32 ms gap into the middle of every word.
            self.tail = x[i:]
            self.last_prob = best
            if best >= SPEECH:
                self.last_speech = time.time()
            return best
        except Exception as e:
            self.broken = True
            log(f"speech gate stopped on this stream "
                f"({type(e).__name__}: {e}); it now hears a voice in "
                "everything")
            return 1.0

    def voice_now(self) -> bool:
        """Is a voice in THIS frame? The question the roster asks.

        `voiced_recently` answers a wake, which happens after the word and so
        has to look back. Deciding whether to keep a frame as part of
        somebody's utterance is about the frame in hand: a cough, a door and
        a laugh track have to fall out of the middle of an utterance, not
        just off the front of it.

        True when the gate is off, missing, broken or has not yet decided.
        """
        if self.broken or not enabled() or not self.windows:
            return True
        return self.last_prob >= SPEECH

    def voiced_recently(self, window_s: float = RECENT_S) -> bool:
        """Has a human voice been in this microphone in the last window?

        True when the gate is off, missing, broken or has not yet made a
        decision. Only a working model that has heard the room and found no
        voice in it may say no.
        """
        if self.broken or not enabled() or not self.windows:
            return True
        return time.time() - self.last_speech <= window_s

    def silence_age(self) -> float:
        """Seconds since a voice, for the log. -1 when it never heard one."""
        if not self.last_speech:
            return -1.0
        return time.time() - self.last_speech


def status() -> dict:
    return {"enabled": enabled(), "loaded": _SESSION is not None,
            "model_present": MODEL.exists(), "failed": _BROKEN}
