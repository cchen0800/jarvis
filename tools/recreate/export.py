"""Write a fitted flower as the theme: python3 export.py NAME

From ck/NAME.pt it writes, in this repo:
  tools/puff_flower.glsl   the shader: the same shapes and colour rule as
                           flower.py, met by each ray in closed form
  tools/puff_flower.js     the page's part: the loop's numbers, ROWS rows a
                           second, and what turns one moment into the
                           shader's shapes (the same steps as flower.py)
and ck/NAME_table.npy, the same rows, for parity.py to check against.

The page plays a smooth loop made from the fitted frames (Chris, 2026-10-30:
"have it move smoother, needs to rotate slower and smoother"):
- the frames up to LAST, then BRIDGE seconds on to the first frame again;
- the head's tilt, sway, place and size, and the stem's bend, follow a
  gentle repeating curve (the fitted frames' first HARM waves over the loop);
- the ring turns at one slow, steady speed, TURN petal places a loop;
- each petal's flip and colour, and the core's and stem's colour, follow a
  smooth curve through the fitted frames, lightly averaged first to drop the
  fit's frame-to-frame jitter;
- the page runs a smooth curve through the rows too, not straight lines, so
  no speed change shows between two rows at 60 frames a second.

The page's loop is LIVE_LOOP seconds, longer than the reel's (Chris,
2026-11-03: "make a 15 second version where it seems alive for the theme").
The extra time goes to the moment the petals land flat: the reel's motion
slows almost to rest there (HOLD_DEPTH, over HOLD_RAMP seconds each way),
the flower lingers open, and while it does:
- the colours keep flowing at the reel's own pace, on whole loops, so the
  end of the loop still meets its start;
- a ripple runs round the petals (RIPPLE), and the head breathes (BREATH);
- the petals flip FLIPS more half turns (Chris, 2026-11-03: "make the
  petals do the flip more"), each a copy of one of the reel's own;
- then a wave (Chris, the same night: "instead of domino make it more like
  a wave like one side bends and the rest follows"): each petal flips half
  a turn on its own, the left side of the head first and the right side
  last, the flips overlapping, so the bend runs across the flower
  (WAVE_SPREAD, WAVE_LEN);
- the head spins.
All of that is the page's own, not the reel's: the fitter does not draw it,
and parity.py turns it off. So is DIM: the page draws the colours a little
darker than the fit (Chris, 2026-11-03: "reduced brightness a bit. It seems
a little too shiny").

The spin (Chris, 2026-11-03: "at the apex when it fully flattened to
actually rotate, you know, starting really fast accelerating and slowing
... and the colors move with it, i want to add a dimension of it being
alive"):
- it starts as the petals start to open (Chris, the same evening: "make
  the flower open and spin at the same time"): they stand straight up,
  then open flat into the longest run of rows where they lie open (flatter
  than OPEN). The first, hardest push comes while they open;
- it comes in GUSTS, like a pinwheel in the wind (Chris, the same evening:
  "make the rotation speed have more variation"): each gust is a push that
  reaches full speed a fifth of the way in, then a long, soft slow-down.
  A hard first push, a smaller one as it slows, a last soft nudge, then rest;
- the gusts add up to whole turns, so it lands on the reel's flower again;
- the colours turn with the head, as if painted on;
- the faster it spins, the more the petals sweep back (up to LEAN) and lie
  flat (FLING of the way), and they ease back as it slows.
"""
import json, math, sys
from pathlib import Path
import numpy as np
import torch
from flower import NP, NS, NSEG, TIP, SOFT, SPEED, RULE

ROOT = Path(__file__).resolve().parents[2]
name = sys.argv[1]
s = {k: v.detach().cpu().numpy().astype(float) for k, v in torch.load(f"ck/{name}.pt", map_location="cpu").items()}
meta = json.loads(Path(f"ck/{name}.json").read_text()) if Path(f"ck/{name}.json").exists() else {"fps": 4}
FPS = meta["fps"]
ROWS = 15            # rows a second in the page's table: steps between rows never show
LAST = 27            # the last fitted frame used: shutting again, like the first frame
BRIDGE = 1.5         # about this many seconds from LAST on to the first frame
TURN = 3             # petal places the ring turns each loop (16 make a full turn)
HARM = 2             # waves in the head's repeating curve
OPEN = .45           # radians from flat: the petals count as lying open
# The gusts: start and length in seconds on the page from the spin's start,
# and turns. The turns add up to whole turns.
GUSTS = [(0., 1.6, .6), (1., 1.5, .28), (2.2, 1.8, .12)]
LEAN = .22           # radians the petals sweep back at full speed
FLING = .6           # how much of their cup the petals lose at full speed
LIVE_LOOP = 15.      # seconds a loop on the page (240 to the hour)
HOLD_DEPTH = .85     # how much the reel's motion slows while the flower lies open
HOLD_RAMP = 1.       # seconds to slow down to that, and again to speed up
RIPPLE = .12         # radians a ripple lifts each petal while the flower lies open
RIPPLE_WAVES = 2     # ripples round the ring at once
RIPPLE_HZ = .45      # ripples a second that pass each petal
BREATH = .025        # how much the head swells on a breath in
BREATH_S = 2.2       # seconds a breath
FLIPS = 1            # half turns the whole ring flips while the flower lies open
WAVE_SPREAD = 1.2    # seconds from the left side's flip to the right side's in the wave
WAVE_LEN = 1.6       # seconds each petal takes to flip in the wave
WAVE_GAP = .25       # seconds of rest between the flips and the wave
DIM = .85            # the page's colours, this much of the fitted ones in linear light (about 7% darker on screen)

# The colour loop.
w = np.log1p(np.exp(s["palw"] + 2.25))
pos = np.concatenate([[0], np.cumsum(w)[:-1]]) / w.sum()
col = 1 / (1 + np.exp(-s["palc"]))
smooth = float(1 / (1 + np.exp(-s["smooth"])))

# Frames: pose 6 (tilt, sway, x, y, turn, size), flip 16, colour place 16,
# core, stamen and stem colour places, stamens 10, stem 5, the petals'
# colour span (as a log).
fr = np.concatenate([s["pose"], s["theta"], s["phase"], s["cphase"][:, None], s["sphase"][:, None],
                     s["tphase"][:, None], s["stam"], s["stem"], s["span"][:, None]], 1)
I_SPIN, I_TH, I_PH, I_C = 4, 6, 6 + NP, 6 + 2 * NP
I_ST, I_SPAN = I_C + 13, I_C + 18                            # the stem's bend, the petals' colour span
TH, PH = slice(I_TH, I_TH + NP), slice(I_PH, I_PH + NP)
COLOURS = list(range(I_PH, I_PH + NP)) + [I_C, I_C + 1, I_C + 2]
HEAD = [0, 1, 2, 3, 5] + list(range(I_ST, I_ST + 5))                   # the gentle repeating curve
# Colour places are only known up to whole loops: take each frame's nearest
# to the one before, so the colours slide and never jump round.
for k in range(1, len(fr)):
    for i in COLOURS:
        fr[k, i] = fr[k - 1, i] + ((fr[k, i] - fr[k - 1, i] + .5) % 1 - .5)
fr = fr[:LAST + 1]
K = len(fr)
J = round(((K - 1) / FPS + BRIDGE) * ROWS)
P = J / ROWS                                                   # the loop, in seconds
sec = 2 * math.pi / NP


def renumber(x, k):
    """The same flower with its petals counted from k places on."""
    x = x.copy()
    x[..., TH] = np.roll(x[..., TH], -k, -1)
    x[..., PH] = np.roll(x[..., PH], -k, -1)
    return x


# The first frame again, one loop on: the ring turned TURN places (so each
# petal takes the values of the one TURN places on), the flips on by whole
# half turns (the same shape), the colours on by whole loops in the way they go.
back = renumber(fr[0], TURN)
back[I_SPIN] += TURN * sec
back[TH] += math.pi * round(float(np.mean(fr[-1, TH] - back[TH])) / math.pi)
for i in COLOURS:
    vel = (fr[-1, i] - fr[0, i]) / ((K - 1) / FPS)             # loops a second, on average
    back[i] += round(fr[-1, i] + vel * (P - (K - 1) / FPS) - back[i])
step = back - renumber(fr[0], TURN)                           # what one loop adds
unloop = lambda y: renumber(y - step, -TURN)                   # a state one loop on, brought back

# Light averaging of the fitted frames (ends kept) drops the fit's jitter.
fr[1:-1] = .25 * fr[:-2] + .5 * fr[1:-1] + .25 * fr[2:]
back = renumber(fr[0], TURN) + step

# A smooth curve (cubic, through every point) through the frames and on to
# the first frame again, with the same slope at both ends of the loop.
T = np.concatenate([np.arange(K) / FPS, [P]])
X = np.concatenate([fr, back[None]])
M = np.zeros_like(X)
M[1:K] = (X[2:] - X[:K - 1]) / (T[2:] - T[:K - 1])[:, None]
prev = unloop(fr[-1])
M[0] = (X[1] - prev) / (T[1] - (T[K - 1] - P))
M[K] = renumber(M[0], TURN)
t = np.arange(J) / ROWS
k = np.clip(np.searchsorted(T, t, side="right") - 1, 0, K - 1)
h = (T[k + 1] - T[k])[:, None]
u = (t - T[k])[:, None] / h
rows = ((2 * u ** 3 - 3 * u ** 2 + 1) * X[k] + (u ** 3 - 2 * u ** 2 + u) * h * M[k]
        + (-2 * u ** 3 + 3 * u ** 2) * X[k + 1] + (u ** 3 - u ** 2) * h * M[k + 1])
# The head and stem: the fitted frames' first HARM waves over the loop.
tk = np.arange(K) / FPS
basis = lambda x: np.stack([np.ones_like(x)] + [f(2 * math.pi * n * x / P) for n in range(1, HARM + 1) for f in (np.cos, np.sin)], 1)
A = basis(tk)
coef = np.linalg.solve(A.T @ A + 1e-3 * np.eye(A.shape[1]), A.T @ fr[:, HEAD])
rows[:, HEAD] = basis(t) @ coef
back[HEAD] = rows[0, HEAD]
# The ring: one slow, steady turn.
rows[:, I_SPIN] = fr[0, I_SPIN] + TURN * sec * t / P
back[I_SPIN] = fr[0, I_SPIN] + TURN * sec
# The stamens are gone (flower.MIDDLE): no numbers for them.
rows[:, I_C + 1] = 0; rows[:, I_C + 3:I_ST] = 0; back[I_C + 1] = 0; back[I_C + 3:I_ST] = 0
np.save(f"ck/{name}_table.npy", np.concatenate([rows, back[None]]))
# The rows either side of the loop, for the page's curve: the last row one
# loop back, and the second row one loop on.
stepR = back - renumber(rows[0], TURN)
before, after = renumber(rows[-1] - stepR, -TURN), renumber(rows[1], TURN) + stepR
# The longest run of rows where the petals lie open, and in it the row where
# they lie flattest: the moment they land flat.
flip = rows[:, TH].mean(1)
off = np.abs((flip + math.pi / 2) % math.pi - math.pi / 2)
open_ = off < OPEN
best, at = 0, 0
for k0 in range(J):
    if open_[k0] and not open_[k0 - 1]:
        n = 0
        while n < J and open_[(k0 + n) % J]: n += 1
        if n > best: best, at = n, k0
run = [(at + n) % J for n in range(best)]
land = min(run, key=lambda k: off[k]) / ROWS / SPEED          # seconds into the reel's loop on the page
# The hold: the reel's motion slows by HOLD_DEPTH over HOLD_RAMP seconds, so
# that it is at its slowest as the petals land flat, stays there for plat
# seconds, and speeds up again over HOLD_RAMP: the loop gains extra seconds.
loop0 = P / SPEED
extra = LIVE_LOOP - loop0
plat = extra / HOLD_DEPTH - HOLD_RAMP
t0 = land - HOLD_RAMP * (1 - HOLD_DEPTH / 2)
assert plat > 0 and t0 > 0, "the hold does not fit"
# In the hold the colours keep flowing at the reel's own average pace: each
# kind (the petals, the core, the stem) on a whole number of loops.
pace = lambda i0, i1: float(np.mean(back[i0:i1] - renumber(rows[0], TURN)[i0:i1])) / loop0
drift = lambda v: round(v * extra) / extra
hold = dict(loop=LIVE_LOOP, t0=t0, ramp=HOLD_RAMP, plat=plat, depth=HOLD_DEPTH,
            dp=drift(pace(I_PH, I_PH + NP)), dc=drift(pace(I_C, I_C + 1)), ds=drift(pace(I_C + 2, I_C + 3)),
            ripple=RIPPLE, waves=RIPPLE_WAVES, rhz=RIPPLE_HZ, breath=BREATH, breathS=BREATH_S)
print(f"loop {LIVE_LOOP:.1f} s on the page (the reel's {loop0:.2f} s): the petals land flat {land:.2f} s in,",
      f"the hold runs {t0:.2f} to {t0 + 2 * HOLD_RAMP + plat:.2f} s, at its slowest for {plat:.2f} s;",
      f"colours flow {hold['dp']:.3f} / {hold['dc']:.3f} / {hold['ds']:.3f} loops a second in it")
# The flips in the hold, back to back, then the wave: all of it in the
# middle of the hold's still time (from its slowest part to its end). Each
# copies one of the reel's last half turns before the landing, petal by
# petal, from one of its slow moments (the petals at their slowest, just past
# standing) to the next. Each petal's copy is scaled to exactly half a turn
# and made to start and end at rest, since the petals rest in the hold.
assert (FLIPS + 1) % 2 == 0, "an even number of half turns with the wave, so the loop's end meets its start"
sp = np.gradient(flip)
slow = [k for k in range(1, at) if sp[k] < sp[k - 1] and sp[k] <= sp[k + 1]]
wins = list(zip(slow[-FLIPS - 1:-1], slow[-FLIPS:]))
wave = WAVE_SPREAD + WAVE_LEN
begin = t0 + HOLD_RAMP + (plat + HOLD_RAMP - sum(b - a for a, b in wins) / ROWS / SPEED - WAVE_GAP - wave) / 2
assert begin > t0 + HOLD_RAMP, "the flips and the wave do not fit in the hold"
hold["flips"] = []
for a, b in wins:
    turn = rows[b, TH] - rows[a, TH]
    assert np.all(np.abs(turn - math.pi) < .5), f"rows {a} to {b} are not a half turn"
    k = math.pi / turn
    d = (rows[a:b + 1, TH] - rows[a, TH]) * k
    v0, v1 = (rows[a + 1, TH] - rows[a - 1, TH]) / 2 * k, (rows[b + 1, TH] - rows[b - 1, TH]) / 2 * k
    # Over its first and last 4 rows (a third of a second) each copy eases
    # from rest into the reel's own speed, and back to rest.
    L = b - a; j = np.arange(L + 1)[:, None]
    s0, s1 = np.clip(j / 4, 0, 1), np.clip((L - j) / 4, 0, 1)
    d -= v0 * j * (1 - s0) ** 2 - v1 * (L - j) * (1 - s1) ** 2
    assert np.all(np.diff(d, axis=0) > -1e-3), f"the flip from row {a} turns back"
    hold["flips"].append(dict(at=begin, rows=np.round(d, 4).tolist()))
    begin += L / ROWS / SPEED
hold["wave"] = dict(at=begin + WAVE_GAP, spread=WAVE_SPREAD, len=WAVE_LEN)
print("flips: the reel's half turns from rows", wins, f"on the page {hold['flips'][0]['at']:.2f} to {begin:.2f} s;",
      f"the wave {begin + WAVE_GAP:.2f} to {begin + WAVE_GAP + wave:.2f} s")
# The spin starts as the petals start to open: the row before the open run
# where they stand farthest from flat, straight up on their way to landing.
rise = at
while off[(rise - 1) % J] > off[rise % J]: rise -= 1
rise = (rise % J) / ROWS / SPEED
assert rise < t0, "the spin must start before the hold"
turns = sum(g[2] for g in GUSTS)
assert abs(turns - round(turns)) < 1e-9 and round(turns) > 0, "the gusts must add up to whole turns"
# The gusts' top speed together, in turns a second: the page's "full speed".
gu = np.linspace(0, max(g[0] + g[1] for g in GUSTS), 4001)
gx = [np.clip((gu - s0) / ln, 0, 1) for s0, ln, _ in GUSTS]
gv = sum(tn / ln * 30 * x * (1 - x) ** 4 for (_, ln, tn), x in zip(GUSTS, gx))
spin = dict(at=rise, gusts=[list(g) for g in GUSTS], top=float(gv.max()), lean=LEAN, fling=FLING)
print(f"spin at {rise:.2f} s on the page, {round(turns)} turn(s) over {gu[-1]:.1f} s,",
      f"top speed {gv.max():.2f} turns a second; it ends at {rise + gu[-1]:.2f} s,",
      f"the slowest part at {t0 + HOLD_RAMP + plat:.2f} s")

G = dict(foc=float(s["foc"]), hz=float(s["hz"]), hs=float(s["hs"]), petal=s["petal"].tolist(), core=s["core"].tolist(),
         stemr=s["stemr"].tolist(), kf=s["kf"].tolist(), ks=s["ks"].tolist(), gam=float(np.exp(s["gam"])),
         skw=float(s.get("skew", 0.)), prl=float(s.get("roll", 0.)),
         pos=pos.tolist(), col=col.tolist(), dim=DIM, smooth=smooth, lift=float(s.get("lift", 0.)), fps=ROWS, speed=SPEED, np=NP, tip=TIP,
         frames=np.round(rows, 4).tolist(), back=np.round(back, 4).tolist(),
         before=np.round(before, 4).tolist(), after=np.round(after, 4).tolist(), spin=spin, hold=hold)

JS = r"""
// Puff flower, drawn from the numbers fitted to Chris's recording of the
// "Eternal Bloom" reel (tools/recreate: flower.py, fit.py, export.py).
// D holds the loop, D.fps rows a second of the reel, smoothed from the
// fitted frames, played at D.speed of the reel's pace;
// D.back is the first row one loop on, so the last row runs into it. Each
// moment becomes the shader's shapes (tools/puff_flower.glsl) here, the same
// steps as flower.py. The stamens are gone: petals, core and stem only.
(() => {
const D = #DATA;
const NP = D.np, NSEG = 12, NE = NP + 1, NC = NSEG;
// Each row: pose 6, flips NP, colour places NP, core, (stamens), stem colour
// places, (stamens 10), the stem's bend 5, the petals' colour span.
const I_PH = 6 + NP, I_C = 6 + 2 * NP, I_ST = I_C + 13, I_SPAN = I_C + 18;
const gl = s.gl, prog = s.prog;
const L = n => gl.getUniformLocation(prog, n);
const uE = L('u_E'), uC = L('u_C'), uP = L('u_P'), uG = L('u_G'), uB = L('u_B'), uK = L('u_K'), uR = L('u_R');
const E = new Float32Array(NE * 16), C = new Float32Array(NC * 12), B = new Float32Array(8);
// The colour loop, once: linear light, place in w. The page draws them a
// little darker than the fit (D.dim; Chris, 2026-11-03: "reduced
// brightness a bit. It seems a little too shiny"); window.puffStill draws
// them as fitted.
const toLin = c => c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4);
const dim = window.puffStill ? 1 : D.dim, P = new Float32Array(40);
D.col.forEach((c, j) => { P.set([dim * toLin(c[0]), dim * toLin(c[1]), dim * toLin(c[2]), D.pos[j]], 4 * j); });
gl.useProgram(prog);
gl.uniform4fv(uP, P);
// The loop is D.hold.loop seconds (Chris, 2026-11-03: "make a 15 second
// version where it seems alive"). The reel's motion takes fewer: it slows
// almost to rest as the petals land flat, so the flower lingers open and
// lives. window.puffStill plays the reel's motion alone, as the fitter drew it.
const H = window.puffStill ? null : D.hold;
const LOOP = H ? H.loop : D.frames.length / D.fps / D.speed;
// Where the reel's motion is at page time t (r), and how deep in the hold
// the flower is (e: 0 outside, 1 at the slowest, a soft curve between).
function hold(t) {
  if (!H) return {r: t, e: 0};
  const x = t - H.t0, R_ = H.ramp, PL = H.plat, pi = Math.PI;
  let I = 0, e = 0;
  if (x <= 0) return {r: t, e: 0};
  if (x < R_) { const u = x / R_; e = (1 - Math.cos(pi * u)) / 2; I = R_ * (u / 2 - Math.sin(pi * u) / (2 * pi)); }
  else if (x < R_ + PL) { e = 1; I = R_ / 2 + x - R_; }
  else if (x < 2 * R_ + PL) { const u = (x - R_ - PL) / R_; e = (1 + Math.cos(pi * u)) / 2; I = R_ / 2 + PL + R_ * (u / 2 + Math.sin(pi * u) / (2 * pi)); }
  else I = R_ + PL;
  return {r: t - H.depth * I, e};
}
// A smooth curve through the rows, so the speed never steps from one row to
// the next. D.before and D.after are the rows either side of the loop.
const row = i => i < 0 ? D.before : i < D.frames.length ? D.frames[i] : i === D.frames.length ? D.back : D.after;
function moment(t) {
  t = ((t % LOOP) + LOOP) % LOOP;
  const h = hold(t), f = h.r * D.fps * D.speed, i = Math.min(Math.floor(f), D.frames.length - 1), u = f - i;
  const a = row(i - 1), b = row(i), c = row(i + 1), d = row(i + 2);
  const m = b.map((v, j) => v + .5 * u * (c[j] - a[j] + u * (2 * a[j] - 5 * v + 4 * c[j] - d[j] + u * (3 * (v - c[j]) + d[j] - a[j]))));
  if (H) {
    // In the hold the colours keep flowing at the reel's own pace. By the
    // loop's end each has gone on whole loops, so the end meets the start.
    const g = t - h.r;
    for (let n = 0; n < NP; n++) m[I_PH + n] += H.dp * g;
    m[I_C] += H.dc * g; m[I_C + 2] += H.ds * g;
  }
  return m;
}
// The flips in the hold ("make the petals do the flip more"): each petal
// turns more half turns, each a copy of one of the reel's own, a row each
// 1/12 s. The same smooth curve runs through the rows. Past each end the rows
// mirror the ones inside, so a flip starts and ends at rest.
function flipped(t) {
  const f = new Array(NP).fill(0);
  if (!H) return f;
  for (const F of H.flips) {
    const L = F.rows.length - 1, x = Math.min((t - F.at) * D.fps * D.speed, L);
    if (x <= 0) continue;
    const r = j => F.rows[j < 0 ? -j : j > L ? 2 * L - j : j];
    const i = Math.min(Math.floor(x), L - 1), u = x - i;
    const a = r(i - 1), b = r(i), c = r(i + 1), d = r(i + 2);
    for (let n = 0; n < NP; n++)
      f[n] += b[n] + .5 * u * (c[n] - a[n] + u * (2 * a[n] - 5 * b[n] + 4 * c[n] - d[n] + u * (3 * (b[n] - c[n]) + d[n] - a[n])));
  }
  // The wave: each petal flips half a turn on its own, the head's left side
  // first and its right side H.wave.spread seconds later. The flips
  // overlap, so the bend runs across the flower. Each is soft at both
  // ends: 10x^3 - 15x^4 + 6x^5.
  const Wv = H.wave;
  if (lag === null) {
    // Where each petal sits across the screen as the wave starts: a petal
    // at ring angle an is cos(an - psi) of the way to the right.
    const m = moment(Wv.at), a = m[4] + whirl(Wv.at).a;
    const psi = Math.atan2(Math.sin(m[0]) * Math.sin(m[1]), Math.cos(m[1]));
    lag = Array.from({length: NP}, (_, n) => Wv.spread * (1 + Math.cos(n * 2 * Math.PI / NP + a - psi)) / 2);
  }
  for (let n = 0; n < NP; n++) {
    const x = Math.min(Math.max((t - Wv.at - lag[n]) / Wv.len, 0), 1);
    f[n] += Math.PI * x ** 3 * (10 - 15 * x + 6 * x * x);
  }
  return f;
}
let lag = null;
// The spin, once a loop as the petals open (Chris, 2026-11-03: "at
// the apex when it fully flattened to actually rotate"). It comes in gusts
// ("make the rotation speed have more variation"): each [start, length,
// turns] is a push whose speed goes as x(1-x)^4, full speed a fifth of the
// way in, then a long, soft slow-down. They add up to whole turns, so it
// lands where it began. It turns the way that makes the petals' own sweep
// trail behind. a is the angle, w the speed (1 = the top speed, D.spin.top).
const DIR = Math.sign(D.skw) || 1;
function whirl(t) {
  const S = D.spin;
  if (!S || window.puffStill) return {a: 0, w: 0};
  const u = (((t - S.at) % LOOP) + LOOP) % LOOP;
  let a = 0, v = 0;
  for (const [s0, len, turns] of S.gusts) {
    const x = Math.min(Math.max((u - s0) / len, 0), 1);
    a += turns * (1 - (1 - x) ** 5 * (1 + 5 * x));
    v += turns / len * 30 * x * (1 - x) ** 4;
  }
  return {a: DIR * 2 * Math.PI * a, w: v / S.top};
}
const mul = (M, v) => [M[0] * v[0] + M[1] * v[1] + M[2] * v[2], M[3] * v[0] + M[4] * v[1] + M[5] * v[2], M[6] * v[0] + M[7] * v[1] + M[8] * v[2]];
const mm = (A, B) => [0, 1, 2].flatMap(i => [0, 1, 2].map(j => A[3 * i] * B[j] + A[3 * i + 1] * B[3 + j] + A[3 * i + 2] * B[6 + j]));
const R = new Float32Array(9);
function shapes(p, wh, lf) {
  const [tilt, roll, x, y, spin, size] = p;
  const cx = Math.cos(tilt), sx = Math.sin(tilt), cz = Math.cos(roll), sz = Math.sin(roll);
  // HR = rx(tilt) rz(roll); HT, its transpose, takes head to world.
  const HR = [cz, -sz, 0, cx * sz, cx * cz, -sx, sx * sz, sx * cz, cx];
  const HT = [HR[0], HR[3], HR[6], HR[1], HR[4], HR[7], HR[2], HR[5], HR[8]];
  // The colours turn with the head: the shader's colour line turns by the
  // spin about the head's axis (R, by columns for GL).
  const cb = Math.cos(wh.a), sb = Math.sin(wh.a);
  const W = mm(HT, mm([cb, 0, -sb, 0, 1, 0, sb, 0, cb], HR));
  R.set([W[0], W[3], W[6], W[1], W[4], W[7], W[2], W[5], W[8]]);
  // In the hold the head breathes: it swells a little and settles, again
  // and again, more the deeper in the hold.
  const breath = H ? H.breath * lf.e * Math.sin(Math.PI * lf.t / H.breathS) ** 2 : 0;
  const hp = [x, y, -D.hz], hsc = D.hs * size * (1 + breath);
  const world = v => { const w = mul(HT, v); return [hp[0] + hsc * w[0], hp[1] + hsc * w[1], hp[2] + hsc * w[2]]; };
  const wdir = v => mul(HT, v);
  let e = 0;
  const ell = (c, ax, S, ph, kf, ks, tip = 0) => {
    for (let k = 0; k < 3; k++) E.set([ax[k][0] / S[k], ax[k][1] / S[k], ax[k][2] / S[k], c[k]], e * 16 + 4 * k);
    E.set([ph, kf, ks, tip], e * 16 + 12); e++;
  };
  const [RB, PG, PY, PA, PB, PC] = D.petal;
  // Each petal flips about a line turned D.skw from the ring's tangent and
  // rolls D.prl about its own length. In the spin the petals sweep back
  // further and lose some of their cup, more the faster it goes. The pull
  // to flat is sin(2 flip)/2: the flip less its nearest flat near flat, and
  // smooth all the way round, so a petal that stands up does not jump. In
  // the hold a ripple runs round the ring, the way the head spins, lifting
  // each petal in turn, and the petals flip again (lf.f).
  const skw = D.skw + (D.spin ? DIR * D.spin.lean * wh.w : 0), fl = D.spin ? D.spin.fling * wh.w : 0;
  const kc = Math.cos(skw), ks_ = Math.sin(skw), rc_ = Math.cos(D.prl), rs_ = Math.sin(D.prl);
  const rip = H ? H.ripple * lf.e : 0;
  for (let n = 0; n < NP; n++) {
    const an = n * 2 * Math.PI / NP + spin + wh.a, ca = Math.cos(an), sa = Math.sin(an);
    const th0 = p[6 + n] + lf.f[n], lift = rip ? rip * Math.sin(2 * Math.PI * (H.rhz * lf.t - DIR * H.waves * n / NP)) : 0;
    const th = th0 - fl * .5 * Math.sin(2 * th0) + lift, c = Math.cos(th), s_ = Math.sin(th);
    const er2 = [kc * ca + ks_ * sa, 0, kc * sa - ks_ * ca], et2 = [ks_ * ca - kc * sa, 0, ks_ * sa + kc * ca];
    const lng = [c * er2[0], s_, c * er2[2]], t0 = [-s_ * er2[0], c, -s_ * er2[2]];
    const thk = [rc_ * t0[0] + rs_ * et2[0], rc_ * t0[1], rc_ * t0[2] + rs_ * et2[2]];
    const wid = [-rs_ * t0[0] + rc_ * et2[0], -rs_ * t0[1], -rs_ * t0[2] + rc_ * et2[2]];
    const cen = [RB * ca + PG * lng[0], PY + PG * lng[1], RB * sa + PG * lng[2]];
    ell(world(cen), [wdir(lng), wdir(thk), wdir(wid)], [hsc * PA, hsc * PC, hsc * PB], p[I_PH + n], D.kf[0] * Math.exp(p[I_SPAN]), D.ks[0], D.tip);
  }
  const [csz, cy, cf] = D.core;
  const I = [wdir([1, 0, 0]), wdir([0, 1, 0]), wdir([0, 0, 1])];
  ell(world([0, cy, 0]), I, [hsc * Math.abs(csz) + 1e-3, hsc * Math.abs(csz * cf) + 1e-3, hsc * Math.abs(csz) + 1e-3], p[I_C], D.kf[1], 0);
  let q = 0;
  const cap = (a, b, r, ph, kf, ks, u0) => { C.set([a[0], a[1], a[2], r, b[0], b[1], b[2], ph, kf, ks, u0, 1 / NSEG], q * 12); q++; };
  const [fx, o1x, o1y, o2x, o2y] = p.slice(I_ST, I_ST + 5);
  const J = world([0, -.05, 0]), foot = [fx, -D.hz / D.foc * .5 - .4, -D.hz];
  const P1 = [0, 1, 2].map(i => J[i] + (foot[i] - J[i]) / 3 + [o1x, o1y, 0][i]);
  const P2 = [0, 1, 2].map(i => J[i] + 2 * (foot[i] - J[i]) / 3 + [o2x, o2y, 0][i]);
  const bez = u => [0, 1, 2].map(i => (1 - u) ** 3 * J[i] + 3 * (1 - u) ** 2 * u * P1[i] + 3 * (1 - u) * u * u * P2[i] + u ** 3 * foot[i]);
  for (let k = 0; k < NSEG; k++) {
    const um = (k + .5) / NSEG, r_ = Math.abs(D.stemr[0] * (1 + (D.stemr[1] - 1) * um)) + 1e-3;
    cap(bez(k / NSEG), bez((k + 1) / NSEG), r_, p[I_C + 2], D.kf[3], D.ks[1], k / NSEG);
  }
  // Rough spheres round the head and the stem, so most pixels skip the shapes.
  const reach = hsc * (Math.abs(RB) + Math.abs(PG) + Math.max(PA, PB, PC) + .5);
  B.set([hp[0], hp[1], hp[2], reach], 0);
  const mid = bez(.5), half = Math.hypot(foot[0] - J[0], foot[1] - J[1], foot[2] - J[2]) * .5 + Math.hypot(o1x, o1y) + Math.hypot(o2x, o2y) + .3;
  B.set([mid[0], mid[1], mid[2], half], 4);
}
const draw = s.draw;
s.draw = t => {
  const tl = ((t % LOOP) + LOOP) % LOOP;
  shapes(moment(t), whirl(t), {e: hold(tl).e, t: tl, f: flipped(tl)});
  gl.useProgram(prog);
  gl.uniform4fv(uE, E); gl.uniform4fv(uC, C); gl.uniform4fv(uB, B);
  gl.uniform4f(uG, D.foc, D.gam, D.smooth, 1.2);
  gl.uniform1f(uK, D.lift);
  gl.uniformMatrix3fv(uR, false, R);
  draw(t);
};
window.puffFlower = {moment, whirl, hold, flipped, LOOP};
})();
"""

GLSL = r"""// Puff flower: the "Eternal Bloom" reel, recreated (Chris, 2026-10-29: "no
// recreate it, i want to do this for other type of abstract animations").
// Each frame of his recording was fitted with the same shapes as here, until
// the two pictures matched: 12 puffy petals (ellipsoids, the outer end
// narrowed like an egg) that flip about their middles, a flat core under them, and a stem (12 tubes along a curve). Each ray meets each shape in closed form.
// The colour runs through a loop of 10 colours, plus a place that slides over
// time: #RULETEXT The
// page script (tools/puff_flower.js) turns each moment into the
// shapes: u_E ellipsoids (3 rows of the ray transform with the centre, then
// colour place, span, along, how much the end along narrows), u_C tubes (end, radius; end, colour place;
// span, along, start, length), u_P the colour loop (linear light, place),
// u_G (focal length, falloff power, ease, edge softness), u_B rough spheres
// round the head and the stem. Where two shapes overlap, the front one melts
// into the one behind over SOFT pixels in from its edge (on a picture 1842
// tall); against the ground its edge stays sharp.
#define NE #NE
#define SOFT #SOFT
#define NC 12
uniform vec4 u_E[#E4];
uniform vec4 u_C[36];
uniform vec4 u_P[10];
uniform vec4 u_G;
uniform vec4 u_B[2];
uniform float u_K;#UNI
const vec3 GROUND=vec3(206.,215.,234.)/255.;
float d1,a1,s1,d2,a2,s2;vec3 c1,c2;
vec3 srgb(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
vec3 loopc(float x){x=fract(x);
vec4 a=u_P[9];a.w-=1.;vec4 b=u_P[0];
for(int j=0;j<10;j++){vec4 p=u_P[j];if(p.w<=x){a=p;b=j<9?u_P[j+1]:vec4(u_P[0].xyz,1.);}}
float w=clamp((x-a.w)/max(b.w-a.w,1e-5),0.,1.);w+=u_G.z*(w*w*(3.-2.*w)-w);
return srgb(mix(a.xyz,b.xyz,w));}
float melt(float a,float e,float w){return SOFT>0.?a*(.01+.99*smoothstep(0.,w,e)):a;}
// The two nearest shapes are kept. Any other shape is laid into the second,
// in front of it or behind it, as the fitter lays every shape: a faint
// edge in front never pushes a solid shape out and lets the ground through
// (Chris, 2026-11-03: "white gaps in between the petals").
void lay(inout float a,inout float s,inout vec3 c,float ab,float sb,vec3 cb){
c=(c*s+cb*sb*(1.-s))/max(s+sb*(1.-s),1e-6);a=1.-(1.-a)*(1.-ab);s=1.-(1.-s)*(1.-sb);}
void put(float d,float a,float s,vec3 c){
if(d<d1){lay(a1,s1,c1,a2,s2,c2);d2=d1;a2=a1;s2=s1;c2=c1;d1=d;a1=a;s1=s;c1=c;}
else if(d<d2){lay(a,s,c,a2,s2,c2);d2=d;a2=a;s2=s;c2=c;}else lay(a2,s2,c2,a,s,c);}
float ring(float c){return pow(max(acos(clamp(c,0.,.9999))/1.5707963,1e-6),u_G.y);}
float fall(vec3 n,vec3 rd){return ring(dot(n,-rd));}
float ang(float c){return pow(max(acos(clamp(c,-.9999,.9999))/1.5707963,1e-6),u_G.y);}
bool near(vec4 b,vec3 rd){float t=dot(b.xyz,rd);return length(b.xyz-rd*t)<b.w;}
void main(){
float AS=r.x/r.y;vec2 uv=(v-.5)*vec2(AS,1.);
vec3 rd=normalize(vec3(uv,-u_G.x));
float px=u_G.x*r.y,tau=u_G.w*r.y/1842.,mw=max(SOFT,1e-3)*r.y/1842.;
d1=1e9;a1=0.;s1=0.;d2=1e9;a2=0.;s2=0.;c1=vec3(0.);c2=vec3(0.);
if(near(u_B[0],rd))for(int i=0;i<NE;i++){
vec4 r0=u_E[4*i],r1=u_E[4*i+1],r2=u_E[4*i+2],m=u_E[4*i+3];
vec3 o=-vec3(r0.w,r1.w,r2.w);
vec3 ol=vec3(dot(r0.xyz,o),dot(r1.xyz,o),dot(r2.xyz,o)),dl=vec3(dot(r0.xyz,rd),dot(r1.xyz,rd),dot(r2.xyz,rd));
float a=dot(dl,dl),b=dot(dl,ol),ts=-b/a;
vec3 q=ol+ts*dl;float lq=clamp(q.x,0.,1.),sw=1.-m.w*lq*lq,h=sqrt(q.x*q.x+dot(q.yz,q.yz)/(sw*sw)+1e-9);
vec3 qn=q/h;float sc=length(qn/vec3(length(r0.xyz),length(r1.xyz),length(r2.xyz)));
float t=ts;vec3 pl=qn;
if(h<1.){float hf=sqrt(max(1.-h*h,1e-10))*inversesqrt(a);t=ts-hf;pl=q-hf*dl;}
float dep=t*(-rd.z),e=(1.-h)*sc*px/max(dep,1e-3),al=1./(1.+exp(-e/tau));
if(al<.002||dep>=d2&&s1+s2-s1*s2>.998)continue;
#PCOL
for(int i=0;i<NC;i++){
if(!near(u_B[1],rd))continue;
vec4 A=u_C[3*i],Bv=u_C[3*i+1],M=u_C[3*i+2];
vec3 pa=A.xyz,pb=Bv.xyz,ba=pb-pa,oa=-pa;float ra=A.w;
float baba=dot(ba,ba),bard=dot(ba,rd),baoa=dot(ba,oa),rdoa=dot(rd,oa),oaoa=dot(oa,oa);
float qa=baba-bard*bard,qb=baba*rdoa-baoa*bard,qc=baba*oaoa-baoa*baoa-ra*ra*baba,hh=qb*qb-qa*qc;
float u=clamp((baoa-rdoa*bard)/max(baba-bard*bard,1e-9),0.,1.),ts=u*bard-rdoa;
float hd=length(ts*rd-(pa+u*ba));
float t=ts;bool hit=false;
if(hh>0.){float tb=(-qb-sqrt(hh))/max(qa,1e-9),y=baoa+tb*bard;
if(y>0.&&y<baba){t=tb;hit=true;}
else{vec3 oc=y<=0.?oa:-pb;float b2=dot(rd,oc),h2=b2*b2-dot(oc,oc)+ra*ra;if(h2>0.){t=-b2-sqrt(h2);hit=true;}}}
float dep=t*(-rd.z),e=(ra-hd)*px/max(dep,1e-3),al=1./(1.+exp(-e/tau));
if(al<.002||dep>=d2&&s1+s2-s1*s2>.998)continue;
vec3 p=t*rd;float uh=clamp(dot(p-pa,ba)/baba,0.,1.);
vec3 n=normalize(p-(pa+uh*ba));
put(dep,al,melt(al,e,mw),loopc(Bv.w+M.x*fall(n,rd)+M.y*(M.z+(hit?uh:u)*M.w)));}
float w1=s1,w2=s2*(1.-s1),cov=1.-(1.-a1)*(1.-a2);
vec3 col=(c1*w1+c2*w2)/max(w1+w2,1e-6)*cov+GROUND*(1.-cov);
gl_FragColor=vec4(col,1.);}
"""

RULES = {
    "outline": ("on the petals and the core it steps out in rings from the middle of each\n"
                "// shape's outline to its edge; on the tubes it is the angle between the\n// surface and the camera.",
                "put(dep,al,melt(al,e,mw),loopc(m.x+m.y*ring(-dot(pl,dl)*inversesqrt(a))+m.z*pl.x));}", ""),
    # The real surface's facing, against the camera's line tilted up by u_K,
    # so the bands wrap over each puffy petal (Chris, 2026-11-03: "the lines
    # are too sharp on our flower"). The core keeps its rings. u_R turns that
    # line with the head in its spin, so the colours turn with the petals.
    "normal": ("on the petals it is the angle between the surface and the camera's\n"
               "// line tilted up by u_K (turned by u_R in the spin, so the colours turn\n"
               "// with the head), so the bands wrap over each puffy petal; on the\n"
               "// core it steps out in rings from the middle of its outline; on the tubes\n// it is the angle between the surface and the camera.",
               "vec3 nw=normalize(pl.x*r0.xyz+pl.y*r1.xyz+pl.z*r2.xyz),lv=u_R*normalize(-rd*cos(u_K)+vec3(0.,sin(u_K),0.));\n"
               "float rg=i<NE-1?ang(dot(nw,lv)):ring(-dot(pl,dl)*inversesqrt(a));\n"
               "put(dep,al,melt(al,e,mw),loopc(m.x+m.y*rg+m.z*pl.x));}", "\nuniform mat3 u_R;"),
}
GLSL = GLSL.replace("#RULETEXT", RULES[RULE][0]).replace("#PCOL", RULES[RULE][1]).replace("#UNI", RULES[RULE][2])
(ROOT / "tools" / "puff_flower.glsl").write_text(GLSL.replace("#NE", str(NP + 1)).replace("#SOFT", f"{float(SOFT):.1f}").replace("#E4", str(4 * (NP + 1))))
(ROOT / "tools" / "puff_flower.js").write_text(JS.replace("#DATA", json.dumps(G, separators=(",", ":"))))
print("wrote shader and page script:", J, "rows at", ROWS, "a second, the reel's motion", round(P / SPEED, 2), "s on the page, from", K, "fitted frames")
