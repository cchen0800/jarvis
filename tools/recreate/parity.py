"""Does the TV draw what the fitter drew? python3 parity.py NAME ROW...

Draws rows of the page's loop (ck/NAME_table.npy, written by export.py, 15
rows a second of the reel, played at flower.SPEED) with flower.py, the fitter's own renderer, and with the
exported shader and page script in headless Chrome (clip.py), and prints
how far apart the two pictures are, in steps of 255. The page's own spin is
off here (STILL=1), since the fitter does not draw it.
"""
import os, subprocess, sys
from pathlib import Path
import numpy as np, torch
from PIL import Image
from flower import Flower, NP, SPEED
from frames import frames

HERE = Path(__file__).resolve().parent
ROWS = 15
name, RW = sys.argv[1], [int(a) for a in sys.argv[2:]]
_, a = frames(4, .25)
H, W = a.shape[1:3]
tab = torch.tensor(np.load(HERE / "ck" / f"{name}_table.npy"), dtype=torch.float32)
m = Flower(np.zeros(len(tab)))
with torch.no_grad():
    for k, v in torch.load(HERE / "ck" / f"{name}.pt").items():
        if getattr(m, k).shape == v.shape: getattr(m, k).copy_(v)
    C = 6 + 2 * NP                                            # the row layout of export.py
    for k, (i, j) in dict(pose=(0, 6), theta=(6, 6 + NP), phase=(6 + NP, C), stam=(C + 3, C + 13), stem=(C + 13, C + 18)).items():
        getattr(m, k).copy_(tab[:, i:j])
    for k, i in dict(cphase=C, sphase=C + 1, tphase=C + 2, span=C + 18).items():
        getattr(m, k).copy_(tab[:, i])
py = str(HERE.parents[1] / ".venv" / "bin" / "python")
for r in RW:
    out = HERE / "out" / f"parity_{r}.png"
    subprocess.run([py, str(HERE / "clip.py"), str(out), str(r / ROWS / SPEED), str(1 / 30), "30", str(W), str(H)], check=True,
                   capture_output=True, env=dict(os.environ, STILL="1"))
    tv = np.asarray(Image.open(HERE / "out" / f"parity_{r}" / "0000.png").convert("RGB")).astype(np.float32)
    with torch.no_grad():
        img, _ = m.render(torch.tensor([r]), W, H, 1.2 * H / 1842)
    d = np.abs(tv - img[0].numpy() * 255).mean(-1)
    print(f"row {r}: mean diff {d.mean():.2f}/255, 99th pct {np.percentile(d, 99):.1f}, worst {d.max():.0f}", flush=True)
