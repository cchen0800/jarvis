"""The Eternal Bloom flower as numbers torch can fit, frame by frame.

What the close-ups show (2026-10-29): puffy petals (12, see NP), each an ellipsoid
that flips about a line across its middle (flat and pointing out when open,
standing up when shut, so the shut flower is a drum); about 10 stamens like
the ribs of an umbrella with a ball at each tip; a tube for a stem. The
colour is not painted along a petal: it comes from how squarely the surface
faces the camera (C4D's falloff), through a loop of colours. The middle of a
puff is one colour and the bands step out to its edge. The loop slides over
time, petal by petal.

Shared numbers (the shapes, the camera, the colour loop) are single values;
the rest is one row per frame: the head's pose, each petal's flip and colour
place, the stamens, the stem's bend.
"""
import json
import math
import os
from pathlib import Path
import numpy as np
import torch
from render import ellipsoids, capsules, composite, palette, rays, rx, rz

# 12 petals: counted on four sharp open frames of the reel (2026-10-30, Chris:
# "less petals like the original"). The first fits used 16.
NP, NS, NSEG = 12, 10, 12
PAL0 = ["4458f4", "8298ff", "dedfb7", "6eb245", "ff98cb", "ff5888", "e40b47", "861c3e", "22213f", "2e3f9d"]
# The first rough fit (one sweep of flips round the ring), the start for each frame.
OLD = Path(__file__).resolve().parent / "ck" / "S6s.json"
STAM = "ra ha rm hm rt ht w rbt h0 rc".split()
# Draw the stamens and their balls? Chris, 2026-10-30: "get rid of the
# things in the middle, i just want the exact shape". The flat core under
# the petals stays: without it the open flower has a see-through hole where
# the reel shows a dark blue well.
MIDDLE = False
# How much the outer end of each petal narrows, like an egg (0 is a plain
# ellipsoid). Chris, 2026-10-30, first "make the petal ends a bit more sharp"
# (0.4), then, with a picture of the reel, "make the petals this shape
# exactly": the reel's ends are round, so 0.
TIP = 0.
# Where two shapes overlap, how far in from its edge the front one melts into
# the one behind (pixels on a picture 1842 tall; 0 is a sharp line). Its edge
# against the ground stays sharp, like the reel's. Chris, 2026-10-30: "Make
# the merge not as obvious ... the lines are not as sharp between the petals".
SOFT = 24.
# How fast the page plays the loop, against the reel's own pace (1 is the
# reel's). Chris, 2026-10-30: "Slow down the animation a bit too".
SPEED = .8
# Which way a petal's colour bands run. "outline": rings from the middle of
# the petal's outline out to its edge, which crowds every colour into a thin
# line at the edge. "normal": how squarely the real surface faces the camera,
# the camera's line tilted up by LIFT (radians), so the bands wrap over the
# puffy petal like the reel's. Chris, 2026-11-03: "the lines are too sharp
# on our flower, i want the visual to be the same".
RULE = os.environ.get("RULE", "normal")
LIFT = float(os.environ.get("LIFT", ".8"))  # where a fit starts; the fit moves it


def bss(a, b, x):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


class Flower(torch.nn.Module):
    def __init__(self, times):
        super().__init__()
        j = json.loads(OLD.read_text())
        d, fr = j["p"], np.array(j["f"])
        F = len(times)
        # The old fit's 28 poses, 0.25 s apart, the turn unwrapped so a petal
        # keeps its number from frame to frame.
        step = 2 * math.pi / NP
        for k in range(1, len(fr)):
            fr[k, 4] = fr[k - 1, 4] + ((fr[k, 4] - fr[k - 1, 4] + step / 2) % step - step / 2)
        tk = np.arange(len(fr)) * .25
        pose = np.stack([np.interp(times, tk, fr[:, i]) for i in range(8)], 1)
        P = lambda v: torch.nn.Parameter(torch.tensor(np.asarray(v, np.float32)))
        self.foc, self.hz, self.hs = P(d["FOC"]), P(d["HZ"]), P(d["HS"])
        self.petal = P([d["RB"], 0.0, 0.0, .25, .14, .15])            # RB, PG, PY, long, wide, thick
        self.core = P([.25, -.03, .45])                                # size, height, flatness
        # The line each petal flips about, turned from the ring's tangent
        # toward the spoke (a pinwheel when open), and each petal's roll
        # about its own length.
        self.skew, self.roll = P(0.0), P(0.0)
        self.stemr = P([d["SRAD"], 1.0])                               # radius, taper to the foot
        cols = np.array([[int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)] for h in PAL0])
        self.palc = P(logit(cols))
        self.palw = P(np.zeros(len(PAL0)))                             # stop spacing (softplus)
        self.smooth = P(0.0)                                           # logit of the ease
        self.kf = P([.7, .7, .7, .3])                                  # colour span: petal, core, stamen, stem
        self.gam = P(0.0)                                              # log of the falloff's power
        self.ks = P([0.0, d["DS"]])                                    # along a petal, along the stem
        self.pose = P(np.stack([pose[:, 0], pose[:, 1], pose[:, 2], pose[:, 3], pose[:, 4], pose[:, 7]], 1))
        # Each petal's flip at each frame, from the old sweep model.
        WAZ, WEL = d["WPH"], d["WDIR"]

        def shut(tau):
            s = (tau + .5) % 7 - .5
            return sum(bss(d[f"CS{k}"], d[f"CS{k}"] + d["DC"], s) * (1 - bss(d[f"OS{k}"], d[f"OS{k}"] + d["DO"], s))
                       for k in range(1, 5))
        th = np.zeros((F, NP))
        for f in range(F):
            HR = (rx(torch.tensor(pose[f, 0])) @ rz(torch.tensor(pose[f, 1]))).numpy()
            dl = HR @ np.array([math.cos(WEL) * math.sin(WAZ), math.sin(WEL), math.cos(WEL) * math.cos(WAZ)])
            for n in range(NP):
                an = n * step + pose[f, 4]
                tau = times[f] - d["WW"] * (.5 + .5 * (math.cos(an) * dl[0] + math.sin(an) * dl[2]))
                th[f, n] = d["UO"] + (d["UC"] - d["UO"]) * shut(tau)
        self.theta = P(th)
        self.phase = P(np.zeros((F, NP)))
        self.span = P(np.zeros(F))                                     # each frame's petal colour span, as a log
        self.cphase = P(np.zeros(F))
        sst = np.array([shut(t - .5 * d["WW"]) for t in times])
        st = np.stack([np.full(F, d["SB"]), np.zeros(F), np.full(F, d["SCR"]), np.full(F, d["SCH"]),
                       d["SR1"] * sst, d["SH0"] + (d["SH1"] - d["SH0"]) * sst, np.full(F, max(d["SW"], .02)),
                       np.full(F, d["SBR"]), np.full(F, .3), np.full(F, .02)], 1)
        self.stam = P(st)
        self.sphase = P(np.zeros(F))
        self.stem = P(np.stack([pose[:, 5], pose[:, 6] / .75, np.zeros(F), pose[:, 6] / .75, np.zeros(F)], 1))
        self.tphase = P(np.zeros(F))
        self.bg = torch.tensor([206 / 255, 215 / 255, 234 / 255])
        self.middle = MIDDLE
        self.tip = TIP
        self.soft = SOFT
        self.rule = RULE
        self.lift = P(LIFT)                                            # the tilt of the "normal" rule

    def pal(self):
        w = torch.nn.functional.softplus(self.palw + 2.25)
        pos = torch.cat([torch.zeros(1, device=w.device), torch.cumsum(w, 0)[:-1]]) / w.sum()
        return pos, torch.sigmoid(self.palc), torch.sigmoid(self.smooth)

    def head(self, idx):
        ps = self.pose[idx]
        HR = rx(ps[:, 0]) @ rz(ps[:, 1])
        HT = HR.transpose(1, 2)                                        # head to world
        hp = torch.stack([ps[:, 2], ps[:, 3], -self.hz.expand_as(ps[:, 2])], -1)
        hsc = self.hs * ps[:, 5]
        return ps, HT, hp, hsc

    def boxes(self, idx, W, H, pad):
        """Pixel boxes round the head and the stem for these frames (one box
        each, over all of them): x0, x1, y0, y1."""
        with torch.no_grad():
            ps, HT, hp, hsc = self.head(idx)
            RB, PG, PY, PA, PB, PC = self.petal.abs()
            R = hsc * (RB + PG + torch.max(torch.stack([PA, PB, PC])) + .15)
            foc = self.foc
            def scr(p, rad):
                z = -p[..., 2]
                x = p[..., 0] / z * foc * H + W / 2
                y = (.5 - p[..., 1] / z * foc) * H
                rr = rad / z * foc * H + pad
                return [int(torch.floor((x - rr).min())), int(torch.ceil((x + rr).max())),
                        int(torch.floor((y - rr).min())), int(torch.ceil((y + rr).max()))]
            head = scr(hp, R)
            curve = self.curve(idx)
            stem = scr(curve.reshape(-1, 3), (self.stemr[0].abs() * torch.clamp(self.stemr[1].abs(), min=1.) + .02).expand(curve.shape[0] * curve.shape[1]))
        clip = lambda b: [max(0, b[0]), min(W, b[1]), max(0, b[2]), min(H, b[3])]
        return clip(head), clip(stem)

    def curve(self, idx):
        dev = self.pose.device
        ps, HT, hp, hsc = self.head(idx)
        sm = self.stem[idx]
        J = hp + hsc[:, None] * torch.einsum("bij,j->bi", HT, torch.tensor([0., -.05, 0.], device=dev))
        foot = torch.stack([sm[:, 0], -self.hz / self.foc * .5 - .4 + 0 * sm[:, 0], -self.hz.expand_as(sm[:, 0])], -1)
        P1 = J + (foot - J) / 3 + torch.stack([sm[:, 1], sm[:, 2], 0 * sm[:, 1]], -1)
        P2 = J + 2 * (foot - J) / 3 + torch.stack([sm[:, 3], sm[:, 4], 0 * sm[:, 1]], -1)
        u = torch.linspace(0, 1, NSEG + 1, device=dev)[None, :, None]
        return ((1 - u) ** 3 * J[:, None] + 3 * (1 - u) ** 2 * u * P1[:, None] + 3 * (1 - u) * u * u * P2[:, None]
                + u ** 3 * foot[:, None])

    def render(self, idx, W, H, tau, want_x=False):
        dev = self.pose.device
        rd_all = rays(W, H, self.foc, dev)
        hb, sb = self.boxes(idx, W, H, 4 * tau + 2)
        def pix(b):
            ys, xs = torch.meshgrid(torch.arange(b[2], b[3], device=dev), torch.arange(b[0], b[1], device=dev), indexing="ij")
            return (ys * W + xs).reshape(-1)
        IH, IS = pix(hb), pix(sb)
        U = torch.unique(torch.cat([IH, IS]))
        posH, posS = torch.searchsorted(U, IH), torch.searchsorted(U, IS)
        rd = rd_all[IH]
        ps, HT, hp, hsc = self.head(idx)
        B = len(idx)
        world = lambda v: hp[:, None] + hsc[:, None, None] * torch.einsum("bij,bnj->bni", HT, v)
        wdir = lambda v: torch.einsum("bij,bnj->bni", HT, v)
        # Petals.
        an = torch.arange(NP, device=dev) * (2 * math.pi / NP) + ps[:, 4:5]
        er = torch.stack([torch.cos(an), torch.zeros_like(an), torch.sin(an)], -1)
        et = torch.stack([-torch.sin(an), torch.zeros_like(an), torch.cos(an)], -1)
        ey = torch.zeros_like(er); ey[..., 1] = 1
        th = self.theta[idx]
        c, s = torch.cos(th)[..., None], torch.sin(th)[..., None]
        RB, PG, PY, PA, PB, PC = self.petal
        ca_, sa_ = torch.cos(self.skew), torch.sin(self.skew)
        er2, et2 = ca_ * er - sa_ * et, sa_ * er + ca_ * et
        lng, thk0 = c * er2 + s * ey, -s * er2 + c * ey
        cr, sr = torch.cos(self.roll), torch.sin(self.roll)
        thk, wid = cr * thk0 + sr * et2, -sr * thk0 + cr * et2
        cen = RB * er + PY * ey + PG * lng
        A = torch.stack([wdir(lng), wdir(thk), wdir(wid)], -1)
        S = (hsc[:, None, None] * torch.stack([PA, PC, PB])).expand(B, NP, 3)
        pd, pe, pn, pl, pf = ellipsoids(rd, world(cen), A, S, self.foc, H, self.tip)
        # The core, the tip balls and the ball in the middle.
        st = self.stam[idx]
        ra, ha, rm, hm, rt, ht, w, rbt, h0, rc = st.unbind(-1)
        ak = torch.arange(NS, device=dev) * (2 * math.pi / NS) + ps[:, 4:5]
        ck, sk = torch.cos(ak), torch.sin(ak)
        pt = lambda r_, h_: torch.stack([r_[:, None] * ck, h_[:, None].expand_as(ck), r_[:, None] * sk], -1)
        Pa, Pm, Pt = pt(ra, ha), pt(rm, hm), pt(rt, ht)
        csz, cy, cf = self.core
        bc = torch.cat([torch.stack([torch.zeros_like(cy), cy, torch.zeros_like(cy)])[None, None].expand(B, 1, 3),
                        Pt, torch.stack([torch.zeros_like(h0), h0, torch.zeros_like(h0)], -1)[:, None]], 1)
        I = torch.eye(3, device=dev)
        Ab = torch.einsum("bij,jk->bik", HT, I)[:, None].expand(B, NS + 2, 3, 3)
        Sb = hsc[:, None, None] * torch.cat([torch.stack([csz, csz * cf, csz])[None, None].expand(B, 1, 3),
                                             rbt[:, None, None].expand(B, NS, 3), rc[:, None, None].expand(B, 1, 3)], 1)
        nb = NS + 2 if self.middle else 1                              # the core alone without the stamens
        bd, be, bn, _, bf = ellipsoids(rd, world(bc[:, :nb]), Ab[:, :nb], Sb[:, :nb].abs() + 1e-3, self.foc, H)
        if self.middle:
            # Stamen ribs: two tubes each.
            ca = world(torch.cat([Pa, Pm], 1))
            cb = world(torch.cat([Pm, Pt], 1))
            sd, se, sn, _ = capsules(rd, ca, cb, (hsc[:, None] * w[:, None]).abs().expand(B, 2 * NS) + 1e-3, self.foc, H)
        # The stem: a curve from the head's joint to below the screen, as tubes.
        curve = self.curve(idx)
        um = (torch.arange(NSEG, device=dev) + .5) / NSEG
        rr = self.stemr[0] * (1 + (self.stemr[1] - 1) * um)[None].expand(B, NSEG)
        rdS = rd_all[IS]
        td, te, tn, tu = capsules(rdS, curve[:, :-1], curve[:, 1:], rr.abs() + 1e-3, self.foc, H)
        # Colour: the falloff (how squarely each point faces the camera) through the loop.
        pos, col, sm_ = self.pal()
        gam = torch.exp(self.gam)
        fall = lambda n, r_=rd: (torch.acos((n * -r_).sum(-1).clamp(-.9999, .9999).clamp_min(0)) / (math.pi / 2)).clamp_min(1e-6) ** gam
        # On the petals and balls the rings follow each shape's outline (its
        # middle is one colour, the bands step out to its edge); on the tubes,
        # round anyway, it is how squarely the surface faces the camera.
        ring = lambda c: (torch.acos(c.clamp(0, .9999)) / (math.pi / 2)).clamp_min(1e-6) ** gam
        kf, ks = self.kf, self.ks
        if self.rule == "normal":
            up = torch.zeros(3, device=dev); up[1] = 1
            lit = -rd * torch.cos(self.lift) + up * torch.sin(self.lift)
            lit = lit / lit.norm(dim=-1, keepdim=True)
            pr = (torch.acos((pn * lit).sum(-1).clamp(-.9999, .9999)) / (math.pi / 2)).clamp_min(1e-6) ** gam
        else:
            pr = ring(pf)
        xp = self.phase[idx][..., None] + kf[0] * torch.exp(self.span[idx])[:, None, None] * pr + ks[0] * pl[..., 0]
        xb = torch.cat([self.cphase[idx][:, None, None] + kf[1] * ring(bf[:, :1]),
                        self.sphase[idx][:, None, None] + kf[2] * ring(bf[:, 1:])], 1)
        if self.middle:
            xs = self.sphase[idx][:, None, None] + kf[2] * fall(sn)
        seg = torch.arange(NSEG, device=dev)[None, :, None]
        xt = self.tphase[idx][:, None, None] + ks[1] * (seg + tu) / NSEG + kf[3] * fall(tn, rdS)
        # Each group on the pixels near it, then laid into the pixels of both.
        n_u = len(U)
        def spread(v, pos, fill):
            out = torch.full(v.shape[:2] + (n_u,) + v.shape[3:], fill, device=dev, dtype=v.dtype)
            return out.index_copy(2, pos, v)
        dh = torch.cat([pd, bd, sd], 1) if self.middle else torch.cat([pd, bd], 1)
        xh = torch.cat([xp, xb, xs], 1) if self.middle else torch.cat([xp, xb], 1)
        ch = palette(xh, pos, col, sm_)
        eh = torch.cat([pe, be, se], 1) if self.middle else torch.cat([pe, be], 1)
        ah = torch.sigmoid(eh / tau)
        ct = palette(xt, pos, col, sm_)
        if want_x:
            # The place on the colour loop as a direction, laid like a colour.
            cs = lambda x: torch.stack([torch.cos(2 * math.pi * x), torch.sin(2 * math.pi * x)], -1)
            ch = torch.cat([ch, cs(xh)], -1)
            ct = torch.cat([ct, cs(xt)], -1)
        at = torch.sigmoid(te / tau)
        # How much of each shape covers what is behind it: it fades in from
        # its edge over SOFT pixels (a trace stays, so a shape alone keeps
        # its own colour up to its edge).
        def melt(a, e):
            if self.soft <= 0:
                return a
            u = (e / (self.soft * H / 1842)).clamp(0, 1)
            return a * (.01 + .99 * u * u * (3 - 2 * u))
        depth = torch.cat([spread(dh, posH, 1e4), spread(td, posS, 1e4)], 1)
        alpha = torch.cat([spread(ah, posH, 0.), spread(at, posS, 0.)], 1)
        colour = torch.cat([spread(ch, posH, 0.), spread(ct, posS, 0.)], 1)
        C = colour.shape[-1]
        bg = torch.cat([self.bg.to(dev), torch.zeros(C - 3, device=dev)])
        soft = torch.cat([spread(melt(ah, eh), posH, 0.), spread(melt(at, te), posS, 0.)], 1)
        imgU, coverU = composite(depth, alpha, colour, bg, soft)
        img = bg.expand(B, H * W, C).index_copy(1, U, imgU)
        cover = torch.zeros(B, H * W, device=dev).index_copy(1, U, coverU)
        return img.reshape(B, H, W, C), cover.reshape(B, H, W)
