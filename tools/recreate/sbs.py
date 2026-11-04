"""The reel and the theme side by side: python3 sbs.py OUT.mp4 [SECONDS] [H]

Left: the recording, cleaned of the phone app's overlays as frames.py does.
Right: the theme's real shader and script (clip.py), the same moments:
the theme is drawn at the reel's pace, whatever flower.SPEED is. With
PACE=page it plays at its own speed, as on the TV, and drifts from the reel.
Both keep the recording's own proportions.
"""
import os, subprocess, sys
from pathlib import Path
from frames import REEL, W0, H0
from flower import SPEED

HERE = Path(__file__).resolve().parent
out = str(Path(sys.argv[1]).resolve())
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 7.
H = int(sys.argv[3]) if len(sys.argv) > 3 else 760
W = round(W0 * H / H0 / 2) * 2
FPS = 30
# The 4-a-second frames the fit used show the recording 4/30 s late (ffmpeg's
# fps filter picks that way), so the theme's time 0 is the recording's 0.133.
LAG = 4 / 30
theme = str(HERE / "out" / "sbs_theme.mp4")
py = str(Path(__file__).resolve().parents[2] / ".venv" / "bin" / "python")
# The reel's moment t is the theme's t / SPEED: draw the theme that much
# longer at SPEED times the frames a second, then lay its frames at FPS.
k = 1. if os.environ.get("PACE") == "page" else SPEED
subprocess.run([py, str(HERE / "clip.py"), theme, "0", str(secs / k), str(FPS * k), str(W), str(H)], check=True)
graph = (f"[0:v]fps=60,split=3[m][pa][pb];[pa]crop=100:100:0:1500,scale=1258:250:flags=neighbor[ta];"
         f"[pb]crop=84:44:1136:1600[tb];[m][ta]overlay=0:0[m1];[m1][tb]overlay=1136:1800,"
         f"fps={FPS},scale={W}:{H}:flags=area,trim=start={LAG:.4f}:duration={secs},setpts=PTS-STARTPTS[r];"
         f"[1:v]setpts=N/({FPS}*TB)[t];[r][t]hstack=inputs=2,format=yuv420p[out]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", REEL, "-i", theme, "-filter_complex", graph, "-map", "[out]",
                "-c:v", "libx264", "-crf", "18", "-t", str(secs), out], check=True)
print("wrote", out)
