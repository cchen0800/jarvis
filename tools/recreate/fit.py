"""Fit the flower to the reel through the colour loop: python3 fit.py NAME [FPS] [FROM] [all]

1. Read every reel pixel back to its place on the colour loop (xmap.py).
2. Fit the shapes, poses and colour places to those places (smooth to
   fit: a place moves evenly over a petal, a colour does not), with the
   outline.
3. Then fit the colours themselves, the loop's colours too.
FROM takes the shapes, the camera and the colour loop from an earlier fit;
each frame's pose still starts from the old sweep model. With "all" it
takes every number from FROM and goes on from there (no colour-place search).
Two rules keep the fit honest: the head moves smoothly from frame to frame
(its tilt, turn, place and size), and each petal keeps turning one way, a
half turn each time the flower shuts and opens, with its neighbours close by.
The petal is the same shape every half turn, so the flip only counts up: it
shuts through a cup (outer ends rising) and opens with the tops leaning in.
Writes ck/NAME.pt, ck/NAME.json and out/NAME.png (reel above, fit below).
"""
import os, sys, time, math, json
import numpy as np, torch
from PIL import Image
from frames import frames
from flower import Flower, NP
from render import blur
from xmap import xmap

dev = torch.device("cpu")
torch.set_num_threads(10)
name = sys.argv[1]
FPS = int(sys.argv[2]) if len(sys.argv) > 2 else 4
FROM = sys.argv[3] if len(sys.argv) > 3 else None
ALL = len(sys.argv) > 4 and sys.argv[4] == "all"
# A petal shape set from the reel's measured proportions holds still:
# PETAL="RB,PG,PY,long,wide,thick" (2026-10-30, measure.py in the README).
PETAL = os.environ.get("PETAL")
# COLOUR=1: only the colour numbers move; the shapes and every pose stay
# FROM's (2026-11-03: a new colour rule on the shape Chris approved).
COLOUR = os.environ.get("COLOUR") == "1"
times, _ = frames(FPS, .15)
F = len(times)
torch.manual_seed(0)
m = Flower(times).to(dev)
EYE4 = [.3, 1.3, 1.6, 1.6, .8, .2, 0, 0, 1.6, 1.6, .9, .4, 0, .8, 1.5, 1.6, 1.6, .9, .1, .1, .7, 1.5, 1.6, 1.6, 1.4, .8, .1, .1, .6]
# The same reading as a flip that only counts up (a half turn, pi, each time
# the flower opens again). Shut, the petals lean in at the top like a bud
# (sharp frames, 2026-10-30), a flip of about 2.1, not upright (pi/2). So
# shutting is pi*k + openness*2.1/1.6, opening is pi*(k+1) - openness*(pi-2.1)/1.6.
PI, SHUT = math.pi, 2.1
SHUTTING = [1, 1, 1, 1, 0, 0, 0, 0, 1, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 1, 1]
TURNS = [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3, 4, 4]
FLIP4 = [k * PI + e * SHUT / 1.6 if c else (k + 1) * PI - e * (PI - SHUT) / 1.6 if e > 0 else k * PI
         for e, c, k in zip(EYE4, SHUTTING, TURNS)]
TH0 = torch.tensor(np.interp(times, np.arange(29) * .25, FLIP4), device=dev, dtype=torch.float32)[:, None].expand(F, NP)
with torch.no_grad():
    m.theta.copy_(TH0)
    m.stam[:, 5] = .12; m.stam[:, 3] = .1
    m.kf.copy_(torch.tensor([.5, .5, .5, .2]))
    m.pose[:, 0].clamp_(-.97, -.68)
    if FROM:
        for k, v in torch.load(f"ck/{FROM}.pt").items():
            if ALL or k not in ("pose", "theta", "phase", "span", "cphase", "sphase", "tphase", "stam", "stem"):
                getattr(m, k).copy_(v)
    # Open, the petals are straight spokes (sharp frames, 2026-10-30); the
    # swirl seen mid-flip comes from neighbours at different flips.
    if not COLOUR:
        m.skew.fill_(0.); m.roll.fill_(0.)
    m.petal.copy_(torch.tensor([float(v) for v in PETAL.split(",")] if PETAL else [.42, 0., 0., .32, .2, .15]))
BG = np.array([206, 215, 234], np.float32)
log = open(f"out/{name}.log", "a")
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.write(s + "\n"); log.flush()


def data(scale):
    _, a = frames(FPS, scale)
    r = torch.tensor(a.astype(np.float32) / 255, device=dev)
    msk = torch.tensor((np.abs(a.astype(np.float32) - BG).sum(-1) > 24).astype(np.float32), device=dev)
    pos, col, sm = m.pal()
    xv, conf = xmap(a, pos.detach(), col.detach(), sm.detach(), dev=dev)
    return r, msk, xv, conf


def loss_x(out, cov, xv, conf, msk, sig, wm):
    a = ((out[..., 3:5] - xv) ** 2).sum(-1)
    lx = (a * conf).sum((1, 2)) / conf.sum((1, 2)).clamp_min(1)
    bm = blur(msk[..., None], sig)
    lm = (blur(cov[..., None], sig) - bm).abs().sum((1, 2, 3)) / bm.sum((1, 2, 3)).clamp_min(1)
    return lx + wm * lm


def loss_c(out, cov, r, msk, sig, wm):
    a = (blur(out[..., :3], sig) - blur(r, sig)).abs().mean((1, 2, 3))
    lm = (blur(cov[..., None], sig) - blur(msk[..., None], sig)).abs().mean((1, 2, 3))
    return a + wm * lm


def phase_grid(scale):
    r, msk, xv, conf = data(scale)
    H, W = r.shape[1:3]
    with torch.no_grad():
        for f in range(F):
            idx = torch.tensor([f], device=dev)
            best = None
            for ph in np.linspace(0, 1, 24, endpoint=False):
                for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(ph)
                out, cov = m.render(idx, W, H, 1.5, want_x=True)
                l = float(loss_x(out, cov, xv[idx], conf[idx], msk[idx], 1., 0.)[0])
                if best is None or l < best[0]: best = (l, ph)
            for p in (m.phase, m.cphase, m.sphase, m.tphase): p[f] = float(best[1])
    say("phase grid done")


# What the eye reads off the reel bounds the fit: the flips stay near the
# reading above, and the reel shows the head from 40 to 55 degrees above all
# along. Left free, the fit droops the petals into a smooth blob seen from
# the side, which scores well on colour and looks nothing like the reel.
TH_LO, TH_HI = TH0 - .35, TH0 + .35
TILT_LO, TILT_HI = -.97, -.68


def rules(idx):
    """How far the fit strays from smooth head motion and tidy petals."""
    d2 = m.pose[2:] - 2 * m.pose[1:-1] + m.pose[:-2]
    head = (d2 ** 2 * torch.tensor([1., 1., 4., 4., .5, 2.])).sum() * len(idx) / F
    th = m.theta[idx]
    ring = .02 * ((th - th.roll(1, -1)) ** 2).sum()
    # Neighbouring petals' colours sweep round the ring, never jump.
    ph = m.phase[idx]
    ring = ring + .05 * (1 - torch.cos(2 * math.pi * (ph - ph.roll(1, -1)))).sum()
    back = torch.relu(m.theta[:-1] - m.theta[1:]).pow(2).sum() * len(idx) / F
    return 2. * head + ring + 2. * back


LR = dict(pose=.006, theta=.015, stam=.003, stem=.006, foc=.002, hz=0., hs=.002, petal=.0004, core=.002, stemr=.001,
          phase=.01, cphase=.01, sphase=.01, tphase=.01, span=.01, skew=.005, roll=.005, palc=.02, palw=.02, smooth=.02, kf=.005, gam=.01, ks=.005, lift=.01)
PER = ["pose", "theta", "stam", "stem", "phase", "cphase", "sphase", "tphase", "span"]
SHAPE = ["foc", "hs", "core", "stemr", "kf", "gam", "ks"]
# The petals' own shape moves slowly, inside what the sharp frames show
# (2026-10-30), for 12 petals: a puffy oval 1.1 to 2.4 times as long as wide, never
# much thicker than wide. Free of these, the fit swells the petals into one
# smooth blob or thins them into spokes.
PET_LO = torch.tensor([.36, -.05, -.05, .27, .18, .12])
PET_HI = torch.tensor([.5, .05, .05, .38, .21, .2])
if PETAL:
    PET_LO = PET_HI = m.petal.detach().clone()
# The flat core stays a small dark well under the petals; free, it swells
# into a disc that covers the middle (X9).
CORE_LO, CORE_HI = torch.tensor([.15, -.2, .15]), torch.tensor([.3, -.05, .4])
PAL = ["palc", "palw", "smooth"]


def rounds(groups, scale, tau, sig, wm, iters, mode, bs=4):
    r, msk, xv, conf = data(scale)
    H, W = r.shape[1:3]
    opt = torch.optim.Adam([dict(params=[getattr(m, g)], lr=LR[g]) for g in groups if LR[g] > 0])
    t0 = time.time()
    for it in range(iters):
        perm = torch.randperm(F, device=dev)
        tot = 0
        for k in range(0, F, bs):
            idx = perm[k:k + bs]
            out, cov = m.render(idx, W, H, tau, want_x=(mode == "x"))
            l = loss_x(out, cov, xv[idx], conf[idx], msk[idx], sig, wm) if mode == "x" else loss_c(out, cov, r[idx], msk[idx], sig, wm)
            opt.zero_grad(); (l.sum() + rules(idx)).backward(); opt.step()
            with torch.no_grad():
                m.theta.copy_(torch.max(torch.min(m.theta, TH_HI), TH_LO))
                m.petal.copy_(torch.max(torch.min(m.petal, PET_HI), PET_LO))
                m.core.copy_(torch.max(torch.min(m.core, CORE_HI), CORE_LO))
                m.pose[:, 0].clamp_(TILT_LO, TILT_HI)
                # The middle ball and the stamens stay thin (sharp frames).
                m.stam[:, 6].clamp_(0, .03); m.stam[:, 7].clamp_(0, .05); m.stam[:, 9].clamp_(0, .05)
                m.petal[5] = torch.min(m.petal[5], m.petal[4] * 1.15)
            tot += float(l.detach().sum())
        if it % 5 == 0 or it == iters - 1:
            say(f"{mode} {'+'.join(g[:3] for g in groups)} s{scale} it {it} loss {tot / F:.4f} {time.time() - t0:.0f}s")
    torch.save(m.state_dict(), f"ck/{name}.pt")
    json.dump({"fps": FPS}, open(f"ck/{name}.json", "w"))


def show(tag="", scale=.2):
    _, a = frames(FPS, scale)
    H, W = a.shape[1:3]
    rows = []
    with torch.no_grad():
        for k in range(0, F, max(1, F // 16)):
            img, _ = m.render(torch.tensor([k], device=dev), W, H, .7)
            rows.append(np.concatenate([a[k] / 255., img[0].cpu().numpy()], 0))
            if len(rows) == 16: break
    sheet = np.concatenate([np.concatenate(rows[i:i + 8], 1) for i in range(0, len(rows), 8)], 0)
    Image.fromarray((sheet * 255).clip(0, 255).astype(np.uint8)).save(f"out/{name}{tag}.png")


def phase_shift(scale):
    """Each frame's petal colour places, all moved by the one step that fits best."""
    r, msk, xv, conf = data(scale)
    H, W = r.shape[1:3]
    with torch.no_grad():
        base = m.phase.clone()
        for f in range(F):
            idx = torch.tensor([f], device=dev)
            best = None
            for ph in np.linspace(0, 1, 24, endpoint=False):
                m.phase[f] = base[f] + float(ph)
                out, cov = m.render(idx, W, H, 1.5, want_x=True)
                l = float(loss_x(out, cov, xv[idx], conf[idx], msk[idx], 1., 0.)[0])
                if best is None or l < best[0]: best = (l, ph)
            m.phase[f] = base[f] + float(best[1])
    say("phase shift done")


CLR = ["phase", "cphase", "sphase", "tphase", "span", "kf", "gam", "ks", "lift"]
# SPANX=k widens each petal's colour spread k times and holds it: left free,
# the fit narrows it to play safe, and shows fewer of the reel's colours at
# once (2026-11-03: the reel shows 6 to 8 at a time, the fit 4 to 6).
SPANX = os.environ.get("SPANX")
if COLOUR and SPANX:
    with torch.no_grad():
        m.kf[0] *= float(SPANX)
    CLR = [g for g in CLR if g not in ("span", "kf")]
if COLOUR:
    phase_shift(.12)
    rounds(CLR, .12, 1.5, 1.5, 1., 20, "x")
    show("_1")
    rounds(CLR, .15, 1., 1., 1., 15, "x")
    show("_2")
elif ALL:
    rounds(PER + SHAPE + ["petal"], .15, 1., 1., 1., 15, "x")
    show("_1")
else:
    phase_grid(.12)
    rounds(PER, .12, 1.5, 1.5, 1., 25, "x")
    show("_1")
    rounds(PER + SHAPE + ["petal"], .12, 1.2, 1., 1., 30, "x")
    show("_2")
# A last round on raw colour (loss_c, with the loop's colours free) blurred
# the rings and swelled the core every time (X7, X8, X9): left out. The
# loop's colours come from FROM.
