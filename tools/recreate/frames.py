"""Frames of a reference video as arrays, cleaned of the phone app's overlays.

frames(fps, scale) -> (times, uint8 array N x H x W x 3), cached in data/.
The Instagram shade at the top and the mute icon at the bottom right are
covered with the reel's own flat ground, copied from a part of the frame
the flower never reaches, before any colour conversion.
"""
import os, subprocess
from pathlib import Path
import numpy as np

# The recording to copy, and the size it was recorded at. Another video:
# set REEL, and change the overlay patches in frames() to suit it.
REEL = os.environ.get("REEL", "/Users/cchen/Downloads/ScreenRecording_10-26-2026 16-23-37_1.mov")
W0, H0 = 1258, 1842
HERE = Path(__file__).resolve().parent
(HERE / "out").mkdir(exist_ok=True)                               # every tool writes its pictures here


def frames(fps, scale):
    W, H = round(W0 * scale / 2) * 2, round(H0 * scale / 2) * 2
    f = HERE / "data" / Path(REEL).stem.replace(" ", "_") / f"frames_{fps}_{W}x{H}.npy"
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists():
        a = np.load(f)
    else:
        graph = (f"[0:v]fps=60,split=3[m][pa][pb];[pa]crop=100:100:0:1500,scale=1258:250:flags=neighbor[ta];"
                 f"[pb]crop=84:44:1136:1600[tb];[m][ta]overlay=0:0[m1];[m1][tb]overlay=1136:1800,"
                 f"fps={fps},scale={W}:{H}:flags=area:in_range=pc:in_color_matrix=bt709:out_color_matrix=bt709,format=rgb24[out]")
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", REEL, "-filter_complex", graph, "-map", "[out]",
                              "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        a = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).copy()
        np.save(f, a)
    return np.arange(len(a)) / fps, a
