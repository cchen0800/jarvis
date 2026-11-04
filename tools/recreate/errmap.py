"""Where does a pose lose? python3 errmap.py CKPT FRAME TILT FLIP

Row 1: the reel, the fit as saved, the fit with this tilt and flip (colour
place searched again). Row 2: the colour-place error of each (bright is
wrong), and where the outline differs (red: fit only, blue: reel only).
"""
import sys, math
import numpy as np, torch
from PIL import Image
from frames import frames
from flower import Flower
from xmap import xmap

ck, f, tilt, flip = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
times, a = frames(4, .25)
H, W = a.shape[1:3]
BG = np.array([206, 215, 234], np.float32)
msk = (np.abs(a[f].astype(np.float32) - BG).sum(-1) > 24).astype(np.float32)
m = Flower(times); m.load_state_dict(torch.load(f"ck/{ck}.pt"), strict=False)
pos, col, sm = m.pal()
xv, conf = xmap(a[f:f + 1], pos.detach(), col.detach(), sm.detach(), dev=torch.device("cpu"))
idx = torch.tensor([f])


def look():
    o, cov = m.render(idx, W, H, .9, want_x=True)
    e = (((o[..., 3:5] - xv) ** 2).sum(-1) * conf)[0].numpy()
    c = cov[0].numpy()
    lx = e.sum() / conf.sum().item()
    lm = np.abs(c - msk).sum() / msk.sum()
    return o[0, ..., :3].numpy(), e, c, lx, lm


top, bot = [a[f] / 255.], [np.stack([msk] * 3, -1)]
with torch.no_grad():
    for k in range(2):
        if k == 1:
            m.pose[f, 0] = tilt; m.theta[f] = flip
            best = None
            for ph in np.linspace(0, 1, 36, endpoint=False):
                for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(ph)
                r = look()
                if best is None or r[3] < best[0]: best = (r[3], ph)
            for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(best[1])
        img, e, c, lx, lm = look()
        print(f"{'saved' if k == 0 else f'tilt {tilt} flip {flip}'}: colour place {lx:.3f} outline {lm:.3f}")
        top.append(img)
        d = np.zeros((H, W, 3)); d[..., 0] = np.clip(c - msk, 0, 1); d[..., 2] = np.clip(msk - c, 0, 1)
        bot.append(np.concatenate([np.stack([np.clip(e / 2, 0, 1)] * 3, -1)[:, :W // 2], d[:, W // 2:]], 1))
Image.fromarray((np.concatenate([np.concatenate(top, 1), np.concatenate(bot, 1)], 0)[:, :, :] * 255).clip(0, 255).astype(np.uint8)).save(f"out/err_{f}.png")
