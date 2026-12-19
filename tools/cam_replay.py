#!/usr/bin/env python3
"""Replay saved camera clips through the motion check, to tune it on real footage.

Give it clips copied off the Mini. It makes the same small grey frames the
camera makes (160x90, two a second), scores each pair with guard.motion_score,
and counts the moments that would clear the bar two frames in a row. It never
opens the camera.

    scp mac-mini:apps/homectl/var/cam/clips/2026-12-19_13-01-27-0800.mp4 /tmp/
    .venv/bin/python tools/cam_replay.py /tmp/*.mp4

On 2026-12-19 this showed the problem: sun on the wall scored up to 6% of the
frame, and people scored 3% to 10%. With each square's own change of light
taken out, the sun clips scored 2.4% at most, and both clips with people
still cleared 3% dozens of times.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import guard  # noqa: E402

W, H = guard.MOTION_WIDTH, 90


def frames(clip: Path) -> list[bytes]:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(clip),
         "-vf", f"fps=2,scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True).stdout
    n = W * H
    return [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]


def main(paths: list[str]) -> None:
    for path in paths:
        fr = frames(Path(path))
        scores = [guard.motion_score(fr[i - 1], fr[i])[0] for i in range(1, len(fr))]
        pairs = [min(scores[i - 1], scores[i]) for i in range(1, len(scores))]
        over = [i / 2 for i, s in enumerate(pairs) if s >= guard.MOTION_AREA]
        print(f"{Path(path).name}: highest {max(pairs, default=0):.3f}, "
              f"{len(over)} moments over {guard.MOTION_AREA:.3f}"
              + (f", first at {over[0]:.0f} s" if over else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
