"""When in the recording is this picture? python3 findframe.py PICTURE

Matches a cropped picture (a screenshot, a crop of a video Chris sends)
against every frame of the recording at many sizes and prints the best
times. The theme's own clock runs 4/30 s behind the recording (see sbs.py),
so the theme's moment is the time printed minus 0.133.
"""
import subprocess, sys, numpy as np, cv2
from frames import REEL

crop = cv2.cvtColor(cv2.imread(sys.argv[1], cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB).astype(np.float32)
FPS, W, H = 30, 378, 552
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", REEL, "-vf", f"fps={FPS},scale={W}:{H}:flags=area,format=rgb24",
                      "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
a = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.float32)
best = []
for w in range(40, 300, 6):
    t = cv2.resize(crop, (w, round(crop.shape[0] * w / crop.shape[1])), interpolation=cv2.INTER_AREA)
    for f in range(len(a)):
        _, mx, _, loc = cv2.minMaxLoc(cv2.matchTemplate(a[f], t, cv2.TM_CCOEFF_NORMED))
        best.append((mx, f, w, loc))
best.sort(reverse=True)
for mx, f, w, loc in best[:5]:
    print(f"match {mx:.3f}: {f / FPS:.3f} s, the picture {w} px wide at {loc} in a {W}x{H} frame")
