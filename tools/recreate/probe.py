"""Does a steeper view fit better? python3 probe.py CKPT FRAME FLIP TILT...

Fits one frame from each start tilt, the petals' flip starting at FLIP
(allowed .5 either way), and prints how far off each ends. Lower wins.
"""
import sys
import numpy as np, torch
from PIL import Image
from frames import frames
from flower import Flower
from render import blur
from xmap import xmap

torch.set_num_threads(5)
import os
TAG = os.environ.get('TAG', '')
HOLD = int(os.environ.get('HOLD', '0'))
STEPS = int(os.environ.get('STEPS', '110'))
ck, f, flip, tilts = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), [float(x) for x in sys.argv[4:]]
times, a = frames(4, .15)
H, W = a.shape[1:3]
BG = np.array([206, 215, 234], np.float32)
idx = torch.tensor([f])
msk = torch.tensor((np.abs(a[f:f + 1].astype(np.float32) - BG).sum(-1) > 24).astype(np.float32))


def lossx(m, out, cov, xv, conf):
    d = ((out[..., 3:5] - xv) ** 2).sum(-1)
    bm = blur(msk[..., None], 1.)
    lm = (blur(cov[..., None], 1.) - bm).abs().sum((1, 2, 3)) / bm.sum((1, 2, 3)).clamp_min(1)
    return (d * conf).sum((1, 2)) / conf.sum((1, 2)).clamp_min(1) + lm


tiles = [a[f] / 255.]
for tilt in tilts:
    m = Flower(times); m.load_state_dict(torch.load(f"ck/{ck}.pt"), strict=False)
    with torch.no_grad():
        for kv in filter(None, os.environ.get('SET', '').split(',')):
            k, v = kv.split('=')
            if k[-1].isdigit(): getattr(m, k[:-1])[int(k[-1])] = float(v)
            else: getattr(m, k).fill_(float(v))
    pos, col, sm = m.pal()
    xv, conf = xmap(a[f:f + 1], pos.detach(), col.detach(), sm.detach(), dev=torch.device("cpu"))
    with torch.no_grad():
        m.pose[f, 0] = tilt; m.theta[f] = flip
        best = None
        for ph in np.linspace(0, 1, 24, endpoint=False):
            for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(ph)
            out, cov = m.render(idx, W, H, 1.5, want_x=True)
            l = float(lossx(m, out, cov, xv, conf)[0])
            if best is None or l < best[0]: best = (l, ph)
        for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(best[1])
    G = ["pose", "theta", "stam", "phase", "cphase", "sphase", "tphase", "span"]
    lr = dict(pose=.006, theta=.015, stam=.003, phase=.01, cphase=.01, sphase=.01, tphase=.01, span=.03)
    G = G + ['kf', 'gam']; lr.update(kf=.005, gam=.01)
    opt = torch.optim.Adam([dict(params=[getattr(m, g)], lr=lr[g]) for g in G])
    for it in range(STEPS):
        out, cov = m.render(idx, W, H, 1.2, want_x=True)
        l = lossx(m, out, cov, xv, conf).sum()
        opt.zero_grad(); l.backward()
        if it < HOLD: m.pose.grad[f, 0] = 0
        if os.environ.get('FIX'): m.pose.grad[f, 0] = 0; m.theta.grad[f] = 0
        opt.step()
        with torch.no_grad(): m.theta[f].clamp_(flip - .5, flip + .5)
    with torch.no_grad():
        out, cov = m.render(idx, W, H, .9, want_x=True)
        print(f"frame {f} start tilt {tilt}: loss {float(lossx(m, out, cov, xv, conf)[0]):.4f} ends tilt {float(m.pose[f, 0]):.2f}"
              f" flip {float(m.theta[f].mean()):.2f}", flush=True)
        tiles.append(out[0, ..., :3].numpy())
Image.fromarray((np.concatenate(tiles, 1) * 255).clip(0, 255).astype(np.uint8)).save(f"out/tilt_{f}{TAG}.png")
