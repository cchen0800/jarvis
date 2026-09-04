"""Two snaps wake him.

A finger snap on the room's microphone has a shape nothing else in the room
has, measured on the StreamCam 2026-09-02 from Chris's own snaps against his
claps, knocks, typing, talking, and 167 clips of people saying "hey Jarvis":

  - it comes out of quiet: the 30 ms before it hold under 25% of its peak
    (speech before a plosive is already loud, median 53%);
  - it is bright: over half its energy sits above 2 kHz, centroid 2.5 to 4 kHz
    (a knock is 700 Hz with nothing above 2 kHz; a key press 1.5 kHz);
  - it is gone: 40 to 100 ms later the room is under 55% of the peak (a clap
    rings at 60 to 70%, speech carries on at 110%);
  - and it is LOUD. Measured 2026-09-03 against Chris's GameCube controller,
    at the same desk, on the same microphone: his snaps peak around 0.55,
    the controller's buttons around 0.20. Nothing else told them apart.
    They have the same brightness (0.95 against 0.78), the same centre pitch
    (3372 Hz against 3358 Hz), the same rolloff, and both come out of quiet
    and stop dead. A button really does sound like a snap; it is just quiet.

Two of those 150 to 900 ms apart is a double snap. One is nothing, and so is
one plus a stranger: both have to pass. The bar moves with the room: an onset
has to stand 8x above the last second's own frame peaks, so quiet music costs
a snap nothing and a loud film buries it without any separate "is something
playing" gate (that gate was tried, and it silently ate two minutes of snaps
over Spotify at volume 12). This is a rule, not a model, because
ten recordings is enough for a rule and nowhere near enough for a model, and
a rule can be read when it fires in the wrong room.

Pure numpy over 16 kHz int16 frames of any size. The ears feed it the same
80 ms chunks the wake model gets; the tests feed it whole clips.
"""
from __future__ import annotations

import numpy as np

RATE = 16000
FRAME = 160                    # 10 ms
FLOOR_FRAMES = 100             # the floor is the median peak over the last 1 s
OVER_FLOOR = 8.0               # an onset stands 8x (18 dB) above it
# 0.08 until 2026-09-03, when the controller arrived. This is the one number
# that separates them, and it has to be the ABSOLUTE one, not OVER_FLOOR.
# Raising OVER_FLOOR to 12x works on the recordings and quietly breaks
# snapping over music: quiet Spotify lifts the floor, so a firm snap stands
# only about 10x over it and would stop counting. The controller is not
# relatively quiet, it is quiet full stop, so the absolute bar is where it
# belongs. At 0.30 it keeps 8 of Chris's 10 recorded pairs and refuses 13 of
# the controller's 14, with the music case and every other clip unchanged.
#
# It costs range, because a distant snap really is a quiet one: a snap has to
# land within roughly twice his desk distance from the microphone. The desk
# and the bed still work; the far corner does not. Whatever still leaks is
# caught by homectl/snapguard.py, which grades a snap by what was said after
# it. Ten clips of his and four of the controller: enough to find the knee,
# not enough to place it to the decimal.
PEAK_MIN = 0.30                # ...and is at least this loud, whatever the floor
# 0.15 measured on a quiet room; 0.25 so a desk snap carries over Spotify at
# volume 12 (7 of 10 recorded pairs instead of 5), with still 0 false doubles
# across 173 clips of talk, claps, knocks and keys.
PRE_MAX = 0.25                 # 30 ms before, relative to the peak
AFTER_MAX = 0.55               # 40..100 ms after, relative to the peak
HI_MIN = 0.50                  # share of energy above 2 kHz
CENTROID_MIN = 2200.0          # Hz
GAP_MS = (150, 900)            # two snaps this far apart are a double
MERGE_MS = 60                  # one snap may cross a frame edge; count it once
COOLDOWN_MS = 1500             # after a double, ignore the next one and a half seconds

_LOOKAHEAD = 10                # frames after an onset the verdict waits for
_HANN = np.hanning(3 * FRAME)
_FREQS = np.fft.rfftfreq(3 * FRAME, 1 / RATE)


def _is_snap(x: np.ndarray, peaks: np.ndarray, i: int) -> bool:
    """Frame i is an onset. Is the burst around it a snap?

    x is the whole signal as float, peaks its per-frame absolute peaks, and
    frames i-3 .. i+9 exist.
    """
    p = float(peaks[i:i + 3].max())
    if p < PEAK_MIN:
        return False
    if float(peaks[i - 3:i].max()) / p > PRE_MAX:
        return False
    if float(peaks[i + 4:i + 10].max()) / p > AFTER_MAX:
        return False
    w = x[i * FRAME:(i + 3) * FRAME]
    if w.size < 3 * FRAME:
        return False
    spec = np.abs(np.fft.rfft(w * _HANN)) ** 2
    total = float(spec.sum())
    if total <= 0:
        return False
    hi = float(spec[_FREQS > 2000].sum()) / total
    centroid = float((_FREQS * spec).sum()) / total
    return hi >= HI_MIN and centroid >= CENTROID_MIN


def snaps_in(pcm: np.ndarray) -> list[int]:
    """Every snap in a clip, in ms from its start. For clips and tests."""
    x = pcm.astype(np.float32) / 32768.0
    n = x.size // FRAME
    if n < 20:
        return []
    peaks = np.abs(x[:n * FRAME].reshape(-1, FRAME)).max(axis=1)
    out: list[int] = []
    for i in range(3, n - _LOOKAHEAD):
        floor = max(float(np.median(peaks[max(0, i - FLOOR_FRAMES):i])), 0.002)
        bar = floor * OVER_FLOOR
        if peaks[i] > bar and peaks[i - 1] <= bar and _is_snap(x, peaks, i):
            at = i * 10
            if not out or at - out[-1] > MERGE_MS:
                out.append(at)
    return out


def is_double(snaps: list[int]) -> bool:
    return any(GAP_MS[0] <= b - a <= GAP_MS[1]
               for a, b in zip(snaps, snaps[1:]))


class SnapDetector:
    """Feed it the microphone, chunk by chunk; it says when two snaps landed.

    Keeps 1.5 s of audio so a snap that straddles a chunk edge is judged on
    the whole burst, and so the floor is the room's own last second.
    """

    KEEP = FRAME * (FLOOR_FRAMES + 3 + _LOOKAHEAD + 8)

    def __init__(self) -> None:
        self.tail = np.zeros(0, dtype=np.int16)
        self.seen_ms = 0.0            # audio consumed so far, absolute
        self.judged_to = 0            # absolute frame index verdicts are final to
        self.snaps: list[float] = []  # absolute ms of the snaps kept
        self.quiet_until = 0.0

    def feed(self, chunk: np.ndarray) -> bool:
        """True exactly once per double snap."""
        self.tail = np.concatenate([self.tail, chunk.astype(np.int16)])
        self.seen_ms += chunk.size / RATE * 1000
        # Judge every onset whose lookahead is now in hand. Frame indices are
        # absolute (frames fed since the start), so a verdict is given once
        # even though the same frames sit in the tail for several chunks.
        # Chunks are whole frames (the ears send 1280 samples, eight of them);
        # the kept tail is too, so the frame grid never drifts.
        x = self.tail.astype(np.float32) / 32768.0
        n = x.size // FRAME
        if n < 3 + _LOOKAHEAD + 1:
            return False
        peaks = np.abs(x[:n * FRAME].reshape(-1, FRAME)).max(axis=1)
        first_abs = int(round(self.seen_ms / 10)) - n   # tail frame 0, absolute
        fired = False
        start = max(3, self.judged_to - first_abs)
        for i in range(start, n - _LOOKAHEAD):
            floor = max(float(np.median(peaks[max(0, i - FLOOR_FRAMES):i])), 0.002)
            bar = floor * OVER_FLOOR
            if peaks[i] > bar and peaks[i - 1] <= bar and _is_snap(x, peaks, i):
                at = (first_abs + i) * 10.0
                if self.snaps and at - self.snaps[-1] <= MERGE_MS:
                    continue
                self.snaps.append(at)
                self.snaps = self.snaps[-4:]
                if (at >= self.quiet_until and len(self.snaps) >= 2
                        and GAP_MS[0] <= at - self.snaps[-2] <= GAP_MS[1]):
                    fired = True
                    self.quiet_until = at + COOLDOWN_MS
        self.judged_to = first_abs + max(start, n - _LOOKAHEAD)
        if self.tail.size > self.KEEP:
            self.tail = self.tail[-self.KEEP:]
        return fired
