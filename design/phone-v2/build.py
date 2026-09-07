#!/usr/bin/env python3
"""Compose the Jarvis phone boards, second system: the instrument panel.

The first system (design/phone/) put the TV's glass pods in the hand. Chris
asked on 2026-09-06 for something cleaner, more minimal and more futuristic,
and picked this direction out of three: a flat near-black panel, no boxes,
big thin numbers, small mono labels, one warm accent. The orb stays; it is
the one piece of identity the redesign keeps.

The system lives in SYS below so it cannot drift between boards. The orb's
six layers are lifted verbatim from web/index.html into _orb.part.

  python3 design/phone-v2/build.py
"""
import json
import math
import pathlib

HERE = pathlib.Path(__file__).parent
HEAD = (HERE / "_head.part").read_text()
ORB = (HERE / "_orb.part").read_text()

W, H = 390, 844

# ===========================================================================
# THE SYSTEM
# ===========================================================================
SYS = r"""
/* ===========================================================================
   JARVIS IN THE HAND, second system: THE INSTRUMENT PANEL.

   Flat. No pods, no glass, no drifting sky. Every reading sits on the same
   near-black plate and is separated from the next by air and a 6% hairline,
   the way a cockpit at night separates its dials. The eye finds the numbers
   because they are the only large things on the screen.

   What changed from design/phone/:
     1. SURFACES ARE GONE. A section is a hairline and a mono label, not a
        box. The whole screen is one plate of graphite, #17181f: dark, but
        lifted off black the way a dimmed screen is. Chris asked for the
        lighter plate on 2026-09-06 after seeing the near-black first draft.
     2. ONE ACCENT. The orb's coral (#f07a52) marks the live thing: the
        active tab, the filled part of a slider, an on toggle, the look in
        use. Azure only ever means "cool white". Green means alive, salmon
        means wrong. Nothing else is coloured.
     3. NUMBERS LEAD. A reading is a 56px light numeral with its unit small
        beside it. Labels are 10.5px mono, uppercase, quiet.
     4. CONTROLS ARE KEYS. 40px rectangles with an 8px corner, outlined, and
        a segment control where the choice is one-of-n. No gradient pill.
     5. SAME BONES. Five tabs, the dock above them, 20px gutters, and the top
        58px / bottom 30px left empty for the phone's own status bar and home
        indicator. Keys are 40px tall inside 52px rows, so every target is
        44px or more once its row is counted; the 32px swatches get a 44px
        hit pad in code.
   =========================================================================== */

.f {
  --canvas: #17181f;

  --ink:   #fffce1;                       /* cream. never #fff */
  --ink-2: rgb(255 252 225 / .62);
  --ink-3: rgb(255 252 225 / .38);
  --ink-4: rgb(255 252 225 / .20);

  --line:   rgb(255 252 225 / .10);
  --line-2: rgb(255 252 225 / .06);
  --fill:   rgb(255 252 225 / .05);
  --fill-2: rgb(255 252 225 / .10);

  --accent:   #f07a52;                    /* the orb's coral */
  --accent-2: rgb(240 122 82 / .16);
  --azure:    #1a8ed2;                    /* cool white, and only that */
  --up:  #9ce8b4;
  --bad: #ff8f7a;

  --sans: -apple-system, "SF Pro Display", "SF Pro Text", "Helvetica Neue", system-ui, sans-serif;
  --mono: ui-monospace, "SF Mono", Menlo, monospace;

  --sp: 1;      /* speech clock. 1 = idle. lower = faster. */
  --wp: 19s;    /* corner-warp clock, shared by every layer that warps */

  position: relative; overflow: hidden;
  background: var(--canvas); color: var(--ink);
  font-family: var(--sans); font-size: 15px; line-height: 1.4;
  -webkit-font-smoothing: antialiased;
  font-variant-numeric: tabular-nums;
}
.f *, .f *::before, .f *::after { box-sizing: border-box; margin: 0; padding: 0; }
.f svg { width: 20px; height: 20px; flex: 0 0 auto; }

/* === the plate ============================================================ */
.plate { position: absolute; inset: 0; display: flex; flex-direction: column; }
.notch { height: 58px; flex: 0 0 auto; }
.ind   { height: 30px; flex: 0 0 auto; }
.bar { height: 48px; flex: 0 0 auto; padding: 0 20px; display: flex;
  align-items: center; gap: 10px; }
.bar .ttl { font-size: 22px; font-weight: 500; letter-spacing: -.024em; }
.body { flex: 1 1 auto; min-height: 0; padding: 0 20px; display: flex;
  flex-direction: column; }
.sec { display: flex; flex-direction: column; gap: 10px; padding: 14px 0;
  border-top: 1px solid var(--line-2); }
.sec.first { border-top: 0; padding-top: 4px; }

/* === type =================================================================== */
.lab { font-family: var(--mono); font-size: 10.5px; letter-spacing: .12em;
  text-transform: uppercase; color: var(--ink-3); white-space: nowrap;
  display: flex; align-items: center; gap: 8px; }
.lab.acc { color: var(--accent); }
.val { font-family: var(--mono); font-size: 12px; letter-spacing: .02em;
  color: var(--ink-2); white-space: nowrap; }
.big { font-size: 56px; line-height: 1; font-weight: 300; letter-spacing: -.035em;
  display: flex; align-items: baseline; gap: 6px; }
.big small { font-size: 15px; font-weight: 400; letter-spacing: 0; color: var(--ink-3); }
.dsp { font-size: 30px; line-height: 1.05; font-weight: 500; letter-spacing: -.028em; }
.hd  { font-size: 20px; line-height: 1.15; font-weight: 500; letter-spacing: -.018em; }
.hd-s { font-size: 16.5px; line-height: 1.2; font-weight: 500; letter-spacing: -.012em; }
.bd  { font-size: 15px; line-height: 1.4; color: var(--ink-2); text-wrap: pretty; }
.sm  { font-size: 13px; line-height: 1.35; color: var(--ink-3); text-wrap: pretty; }
.up  { color: var(--up); } .bad { color: var(--bad); }
.ell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* === small parts ============================================================ */
.row { display: flex; align-items: center; gap: 10px; }
.col { display: flex; flex-direction: column; min-width: 0; }
.sp  { flex: 1 1 auto; }
.grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.grid5 { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
.dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ink-4); flex: 0 0 auto; }
.dot.live { background: var(--up); animation: alive 2.2s ease-in-out infinite; }
.dot.acc  { background: var(--accent); }
.dot.bad  { background: var(--bad); }
@keyframes alive { 50% { opacity: .3; } }
.chev { color: var(--ink-4); width: 16px; height: 16px; }

/* a reading: label left, the value and its note, a chevron. 64px. */
.inst { display: flex; align-items: center; gap: 14px; min-height: 60px;
  padding: 7px 0; border-bottom: 1px solid var(--line-2); }
.inst .quote { font-size: 17px; line-height: 1.3; font-weight: 400; letter-spacing: -.012em; text-wrap: pretty; }
.inst:last-child { border-bottom: 0; }
.inst .k { width: 60px; flex: 0 0 60px; }
.inst .v { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 3px; }

/* a row you can act on: 52px, hairline below */
.cell { display: flex; align-items: center; gap: 12px; min-height: 52px;
  padding: 6px 0; border-bottom: 1px solid var(--line-2); }
.cell:last-child { border-bottom: 0; }
.cell .col { gap: 2px; flex: 1 1 auto; }

/* === controls: keys, segments, toggles, sliders ============================= */
.key { display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  height: 40px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--line);
  font-size: 14px; font-weight: 500; letter-spacing: -.005em; color: var(--ink);
  white-space: nowrap; flex: 0 0 auto; }
.key.pri { background: var(--ink); color: var(--canvas); border-color: transparent; }
.key.acc { background: var(--accent); color: #1a0a05; border-color: transparent; }
.key.q   { color: var(--ink-2); }
.key.bad { color: var(--bad); border-color: rgb(255 143 122 / .35); }
.key.ic  { width: 40px; padding: 0; }
.key.tall { height: 52px; border-radius: 10px; font-size: 15px; }
.key.wide { flex: 1 1 0; }
.key.app { padding: 0; font-size: 12.5px; }
.key svg { width: 17px; height: 17px; }
.keys { display: flex; gap: 8px; }

.seg { display: flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
.seg > * { flex: 1 1 0; height: 40px; display: flex; align-items: center;
  justify-content: center; gap: 6px; font-size: 13.5px; font-weight: 500;
  color: var(--ink-3); border-left: 1px solid var(--line); white-space: nowrap; }
.seg > *:first-child { border-left: 0; }
.seg > .on { background: var(--fill-2); color: var(--ink); }
.seg svg { width: 16px; height: 16px; }

.tgl { width: 46px; height: 26px; border-radius: 100px; flex: 0 0 auto;
  background: var(--fill-2); border: 1px solid var(--line); position: relative; }
.tgl::after { content: ''; position: absolute; top: 2px; left: 2px; width: 20px;
  height: 20px; border-radius: 50%; background: var(--ink-3); }
.tgl.on { background: var(--accent); border-color: transparent; }
.tgl.on::after { background: var(--canvas); transform: translateX(20px); }

.rng { position: relative; height: 28px; display: flex; align-items: center; width: 100%; }
.rng .tr { position: relative; height: 2px; width: 100%; background: var(--fill-2); border-radius: 1px; }
.rng .fl { position: absolute; left: 0; top: 0; height: 100%; background: var(--accent); }
.rng .th { position: absolute; top: 50%; width: 18px; height: 18px; border-radius: 50%;
  background: var(--canvas); border: 2px solid var(--ink); transform: translate(-50%, -50%); }
.rng.warm .tr { background: linear-gradient(90deg, #ff9329, #fff3ef 55%, #cfe0ff); }
.rng.warm .fl { display: none; }

.meter { height: 2px; background: var(--fill-2); border-radius: 1px; overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--accent); }

.sw { width: 32px; height: 32px; border-radius: 50%; border: 1px solid var(--line); flex: 0 0 auto; }
.sws { display: flex; gap: 8px; flex-wrap: wrap; }

.fld { display: flex; align-items: center; height: 40px; padding: 0 12px; flex: 1 1 auto;
  border-radius: 8px; border: 1px solid var(--line); color: var(--ink-3); font-size: 14px; }

/* a look: a 2px stripe in its colour, a name, a description. 66px. */
.tile { display: flex; flex-direction: column; gap: 5px; padding: 9px 11px;
  border: 1px solid var(--line-2); border-radius: 10px; min-height: 60px; }
.tile .stripe { height: 2px; width: 26px; border-radius: 1px; }
.tile .n { font-size: 13.5px; font-weight: 500; letter-spacing: -.01em; }
.tile .d { font-size: 11px; line-height: 1.3; color: var(--ink-3); }
.tile.on { border-color: var(--accent); }
.tile.on .n { color: var(--ink); }
.tile.new { border-style: dashed; align-items: center; justify-content: center;
  color: var(--ink-3); gap: 4px; }

/* a fixed-day weather column */
.wx { display: flex; flex-direction: column; align-items: center; gap: 4px;
  padding: 4px 0; border-radius: 8px; }
.wx .lab { font-size: 9.5px; }
.wx svg { width: 18px; height: 18px; color: var(--ink-2); }
.wx .t { font-size: 13px; }
.wx .t small { color: var(--ink-3); font-size: 12px; }
.wx.today { background: var(--fill); }

/* === the dock and the tabs ================================================== */
.dock { flex: 0 0 auto; height: 60px; margin: 0 20px; display: flex; align-items: center;
  gap: 12px; border-top: 1px solid var(--line-2); }
.dock .col { flex: 1 1 auto; gap: 2px; }
.dock .dst { font-family: var(--mono); font-size: 10px; letter-spacing: .13em;
  text-transform: uppercase; color: var(--accent); }
.dock .dsb { font-size: 13px; color: var(--ink-2); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.dock.off .dst { color: var(--ink-3); }

.tabs { flex: 0 0 auto; display: grid; grid-template-columns: repeat(5, 1fr); height: 56px;
  border-top: 1px solid var(--line-2); }
.tab { display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 5px; color: var(--ink-3); position: relative; }
.tab span { font-family: var(--mono); font-size: 9px; letter-spacing: .1em; text-transform: uppercase; }
.tab svg { width: 20px; height: 20px; }
.tab.on { color: var(--ink); }
.tab.on::before { content: ''; position: absolute; top: -1px; left: 50%; width: 18px;
  height: 2px; background: var(--accent); transform: translateX(-50%); }

.pwr { width: 32px; height: 32px; border-radius: 50%; border: 1px solid var(--line);
  display: grid; place-items: center; color: var(--ink-2); flex: 0 0 auto; }
.pwr svg { width: 15px; height: 15px; }
.pwr.off { border-color: rgb(255 143 122 / .5); color: var(--bad); background: rgb(255 143 122 / .10); }

.lvl { display: flex; align-items: flex-end; gap: 3px; height: 18px; }
.lvl i { width: 3px; border-radius: 2px; background: var(--accent);
  animation: lv .68s ease-in-out infinite alternate; }
.lvl i:nth-child(1) { height: 6px;  animation-delay: -.42s; animation-duration: .61s; }
.lvl i:nth-child(2) { height: 13px; animation-delay: -.16s; animation-duration: .79s; }
.lvl i:nth-child(3) { height: 9px;  animation-delay: -.60s; animation-duration: .53s; }
.lvl i:nth-child(4) { height: 16px; animation-delay: -.30s; animation-duration: .71s; }
.lvl i:nth-child(5) { height: 7px;  animation-delay: -.05s; animation-duration: .89s; }
@keyframes lv { to { height: 18px; } }
.s-listen .lvl i { background: var(--azure); }

/* === desktop: a rail instead of tabs, three columns instead of a scroll ===== */
.rail { position: absolute; left: 0; top: 0; bottom: 0; width: 76px; display: flex;
  flex-direction: column; align-items: center; padding: 26px 0 22px; gap: 6px;
  border-right: 1px solid var(--line-2); }
.rail .tab { width: 56px; height: 56px; border-radius: 12px; gap: 4px; }
.rail .tab.on::before { top: 50%; left: -1px; width: 2px; height: 22px;
  transform: translateY(-50%); }
.dtop { position: absolute; left: 76px; right: 0; top: 0; height: 64px; display: flex;
  align-items: center; gap: 14px; padding: 0 44px; border-bottom: 1px solid var(--line-2); }
.cols { position: absolute; left: 76px; right: 0; top: 64px; bottom: 0; display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; padding: 0 44px; }
.cols > .colx { padding: 24px 28px 24px 0; display: flex; flex-direction: column;
  border-left: 1px solid var(--line-2); padding-left: 28px; }
.cols > .colx:first-child { border-left: 0; padding-left: 0; }
.desk .dsp { font-size: 40px; }

/* kit sheet */
.kit { padding: 40px 44px; display: grid; grid-template-columns: 230px 220px 300px minmax(0, 1fr);
  gap: 44px; }
.kit .dock { margin: 0; }
.kit .fld { flex: 0 0 auto; }
.kit .orbs .sm { flex: 1 1 120px; }
.kit h2 { font-family: var(--mono); font-size: 10.5px; letter-spacing: .12em; text-transform: uppercase;
  color: var(--ink-3); font-weight: 400; margin-bottom: 18px; }
.kit .blk { display: flex; flex-direction: column; gap: 14px; }
.chip { display: flex; align-items: center; gap: 12px; }
.chip i { width: 34px; height: 34px; border-radius: 8px; border: 1px solid var(--line); flex: 0 0 auto; }
.chip .val { color: var(--ink-3); }
"""

# 24px grid, stroked, one weight. No emoji anywhere in this app.
ICONS = {
    "home":  '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-5.5h5V20"/>',
    "bulb":  '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 1 3.6 10.8c-.6.5-.9 1-1 1.7H9.4c-.1-.7-.4-1.2-1-1.7A6 6 0 0 1 12 3z"/>',
    "tv":    '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8"/>',
    "me":    '<circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    "gear":  '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
    "mic":   '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 12a6.5 6.5 0 0 0 13 0"/><path d="M12 18.5V21"/>',
    "sun":   '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.8 1.8M17.2 17.2 19 19M19 5l-1.8 1.8M6.8 17.2 5 19"/>',
    "cloud": '<path d="M7 18.5a4 4 0 0 1-.6-7.95A6 6 0 0 1 18 9.5a4.5 4.5 0 0 1-.5 9z"/>',
    "rain":  '<path d="M7 15.5a4 4 0 0 1-.6-7.95A6 6 0 0 1 18 6.5a4.5 4.5 0 0 1-.5 9z"/><path d="M8 19v2M12 18v3M16 19v2"/>',
    "power": '<path d="M12 3v9"/><path d="M6.8 6.8a7.5 7.5 0 1 0 10.4 0"/>',
    "x":     '<path d="M6 6l12 12M18 6 6 18"/>',
    "chev":  '<path d="M9 6l6 6-6 6"/>',
    "back":  '<path d="M15 6l-6 6 6 6"/>',
    "plus":  '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "play":  '<path d="M8 5.5v13l11-6.5z"/>',
    "pause": '<path d="M9 5v14M15 5v14"/>',
    "next":  '<path d="M6 5.5v13l9-6.5z"/><path d="M18 5v14"/>',
    "prev":  '<path d="M18 5.5v13l-9-6.5z"/><path d="M6 5v14"/>',
    "send":  '<path d="M4 12h14"/><path d="M12 6l6 6-6 6"/>',
    "stop":  '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/>',
    "type":  '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 9.5h.01M9.5 9.5h.01M13 9.5h.01M16.5 9.5h.01M6 14h12"/>',
    "check": '<path d="M4.5 12.5 9.5 17.5 19.5 7"/>',
    "lock":  '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "wifi":  '<path d="M2 8.5a15 15 0 0 1 20 0"/><path d="M5 12a10.5 10.5 0 0 1 14 0"/><path d="M8.5 15.5a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
    "vol":   '<path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z"/><path d="M16 9.2a4 4 0 0 1 0 5.6"/>',
    "mute":  '<path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
}


def ic(name, cls="", size=None):
    st = f' style="width:{size}px;height:{size}px"' if size else ""
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"{st}>'
            f'{ICONS[name]}</svg>')


def kelvin(k):
    """A white temperature as the colour the eye sees. Same maths as the app."""
    t = max(1000, min(12000, k)) / 100
    if t <= 66:
        r, g = 255, 99.47 * math.log(t) - 161.12
    else:
        r, g = 329.7 * (t - 60) ** -0.1332, 288.12 * (t - 60) ** -0.0755
    if t >= 66:
        b = 255
    elif t <= 19:
        b = 0
    else:
        b = 138.52 * math.log(t - 10) - 305.04
    c = lambda v: max(0, min(255, round(v)))
    return "#%02x%02x%02x" % (c(r), c(g), c(b))


def orb(d, state=""):
    """The mouth at any size. state is one of s-listen s-think s-speak s-wake s-gone."""
    return (f'<span class="breathe {state}" style="--d: {d}px; display: block; '
            f'position: relative; width: {d}px; height: {d}px; flex: 0 0 auto">'
            f'<span class="orb" style="position: absolute; inset: 0; width: auto; height: auto">'
            f'<i class="bloom"></i><i class="glow"></i><i class="haze"></i>'
            f'<i class="skin"></i><i class="grit"></i><i class="rim"></i></span></span>')


TABS = [("now", "Now", "home"), ("room", "Room", "bulb"), ("screen", "Screen", "tv"),
        ("me", "Me", "me"), ("setup", "Setup", "gear")]


def tabs(current):
    cells = []
    for tid, label, icon in TABS:
        on = " on" if tid == current else ""
        cells.append(f'<span class="tab{on}">{ic(icon)}<span>{label}</span></span>')
    return f'<div class="tabs">{"".join(cells)}</div>'


def dock(state="", eyebrow="listening", sub="for &ldquo;hey jarvis&rdquo;", level=False, off=False):
    lvl = '<span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>' if level else ""
    return (f'<div class="dock {state}{" off" if off else ""}">{orb(40, state)}'
            f'<span class="col"><span class="dst">{eyebrow}</span>'
            f'<span class="dsb">{sub}</span></span>{lvl}{ic("chev", "chev")}</div>')


def power(off=False):
    return f'<span class="pwr{" off" if off else ""}">{ic("power")}</span>'


def bar_right(state="on the mini"):
    return f'<span class="val" style="color: var(--ink-3)">{state}</span>{power()}'


def screen_switch(which):
    """The Screen tab has two faces, the TV and the music. The switch lives in
    the bar so it costs the body nothing."""
    tv = " on" if which == "tv" else ""
    mu = " on" if which == "music" else ""
    return (f'<div class="seg" style="height: 32px; width: 136px"><span class="{tv.strip()}" '
            f'style="height: 30px; font-size: 12.5px">TV</span><span class="{mu.strip()}" '
            f'style="height: 30px; font-size: 12.5px">Music</span></div>{power()}')


def screen(title, body, current, dock_html=None, w=W, h=H, right=None, cls=""):
    """One phone frame: plate, empty status/indicator bands, body, dock, tabs."""
    d = dock() if dock_html is None else dock_html
    r = bar_right() if right is None else right
    return f'''<div class="f {cls}" style="width: {w}px; height: {h}px">
<div class="plate">
  <div class="notch"></div>
  <div class="bar"><span class="ttl">{title}</span><span class="sp"></span>{r}</div>
  <div class="body">{body}</div>
  {d}
  {tabs(current)}
  <div class="ind"></div>
</div>
</div>'''


def sheet(title, body, w=W, h=560):
    """A detail sheet: a back chevron, a title, rows. No dock, no tabs: it is
    one level down, and the way out is the top left."""
    return f'''<div class="f" style="width: {w}px; height: {h}px">
<div class="plate">
  <div class="notch"></div>
  <div class="bar" style="gap: 6px">{ic("back", "", 22)}<span class="ttl">{title}</span></div>
  <div class="body">{body}</div>
  <div class="ind"></div>
</div>
</div>'''


def wrap(inner, preview):
    props = {"$preview": {"width": preview[0], "height": preview[1]}}
    data = json.dumps(props).replace("&", "&amp;").replace("'", "&#39;")
    # The style block goes AFTER the root element, as design/os/build.py does:
    # a <style> ahead of the content makes the runtime treat it as the root
    # and the artboard paints blank white.
    return f'''{HEAD}
{inner}

<style>
{SYS}
{ORB}
</style>
</x-dc>
<script data-dc-script data-props='{data}'>
class Component extends DCLogic {{}}
</script>
</body>
</html>
'''


def write(name, html, preview=(W, H)):
    (HERE / f"{name}.dc.html").write_text(wrap(html, preview))
    print(f"  {name}.dc.html")


# --- small composers --------------------------------------------------------
def lab(text, right="", acc=False):
    r = f'<span class="sp"></span><span class="val" style="color: var(--ink-3)">{right}</span>' if right else ""
    return f'<div class="row"><span class="lab{" acc" if acc else ""}">{text}</span>{r}</div>'


def inst(k, v, note, tail=None, meter=None, quote=False):
    m = f'<div class="meter" style="margin-top: 4px"><i style="width: {meter}%"></i></div>' if meter is not None else ""
    t = tail if tail is not None else ic("chev", "chev")
    vcls = "quote" if quote else "hd ell"
    return (f'<div class="inst"><span class="lab k">{k}</span>'
            f'<span class="v"><span class="{vcls}">{v}</span><span class="sm ell">{note}</span>{m}</span>{t}</div>')


def cell(title, sub, tail, dot=None):
    d = f'<span class="dot {dot}"></span>' if dot else ""
    s = f'<span class="sm">{sub}</span>' if sub else ""
    return (f'<div class="cell">{d}<span class="col"><span style="font-size: 15px; '
            f'letter-spacing: -.008em">{title}</span>{s}</span>{tail}</div>')


def tgl(on):
    return f'<span class="tgl{" on" if on else ""}"></span>'


def rng(pct, warm=False):
    return (f'<div class="rng{" warm" if warm else ""}"><div class="tr"><div class="fl" style="width: {pct}%"></div>'
            f'<div class="th" style="left: {pct}%"></div></div></div>')


def big(n, unit, cap=None):
    """A reading: the numeral, its unit small beside it, and a caption under
    it when the unit alone does not say what the number is."""
    u = f'<small>{unit}</small>' if unit else ""
    if cap is None:
        return f'<span class="big">{n}{u}</span>'
    return (f'<span class="col" style="gap: 4px"><span class="big">{n}{u}</span>'
            f'<span class="sm">{cap}</span></span>')


def tile(name, desc, colour, on=False):
    return (f'<div class="tile{" on" if on else ""}"><span class="stripe" style="background: {colour}"></span>'
            f'<span class="n">{name}</span><span class="d">{desc}</span></div>')


def wx(day, hi, lo, sky, today=False):
    return (f'<div class="wx{" today" if today else ""}"><span class="lab">{day}</span>{ic(sky)}'
            f'<span class="t">{hi}&deg; <small>{lo}&deg;</small></span></div>')


# The eight looks in homectl/scenes.py, with their own descriptions, and the
# colour each one puts on the room. No invented scene.
LOOKS = [
    ("Deep Work", "bright neutral", kelvin(5000), False),
    ("Trading", "cool blue-white", kelvin(6500), False),
    ("Wind Down", "low and warm", kelvin(2200), True),
    ("Movie", "backlight only", "#6020ff", False),
    ("Workout", "bright and cold", kelvin(6000), False),
    ("Evening", "warm and easy", kelvin(2700), False),
    ("Sleep", "everything off", "rgb(255 252 225 / .18)", False),
    ("Night", "off, TV dimmest", "rgb(255 252 225 / .18)", False),
]


def looks_grid():
    tiles = "".join(tile(*t) for t in LOOKS)
    new = f'<div class="tile new">{ic("plus", "", 16)}<span class="n" style="color: var(--ink-3)">New look</span></div>'
    return f'<div class="grid3">{tiles}{new}</div>'


# The three real devices: the two Govee lights out of homectl/devmode.py and
# the bedroom bulb. Wind Down has them at 22% and 2200K.
def lights_list(master=True):
    rows = ""
    if master:
        rows += (f'<div class="row" style="min-height: 36px">{lab("lights", "govee &middot; 3 devices")}'
                 f'<span class="sp"></span>{tgl(True)}</div>')
    for name, pct, k, on in (("Chris Light Bars", 22, 2200, True),
                             ("RGBIC TV Backlight", 22, 2200, True),
                             ("Bedroom bulb", 0, None, False)):
        colour = kelvin(k) if on else "var(--ink-4)"
        rows += (f'<div class="cell"><span class="dot" style="background: {colour}; width: 8px; height: 8px"></span>'
                 f'<span class="col"><span style="font-size: 15px">{name}</span>'
                 f'<div class="meter" style="width: 120px; margin-top: 4px"><i style="width: {pct if on else 0}%"></i></div></span>'
                 f'<span class="val">{str(pct) + "% &middot; " + str(k) + "K" if on else "off"}</span>{tgl(on)}</div>')
    return rows


# ===========================================================================
# NOW: the glance. One reading per line. Everything the room, the day, the
# body, the money and the desk can say, in a column of seven dials.
# ===========================================================================
def board_now():
    hero = '''
  <div class="sec first" style="gap: 8px; padding-bottom: 12px">
    <span class="lab">sunday &middot; 7:48 pm</span>
    <span class="dsp">Good evening.</span>
    <span class="bd">72&deg; and clear in West LA. The room is in Wind Down
      and the TV is on the Mini.</span>
  </div>'''
    dials = (
        inst("room", "Wind Down", "2 of 3 lights on &middot; 22% &middot; 2200K", meter=22) +
        inst("screen", "The Mini", "Jarvis OS &middot; awake",
             tail='<span class="dot live"></span>') +
        inst("next", "Laundry, 8:12 PM", "in 24 min &middot; alarm 7:30 AM, weekdays") +
        inst("body", "Slept 7.4 h", "Day B done &middot; 2 of 4 drinks &middot; knee 2 / 1") +
        inst("money", "3 bills open, $412", "Aaron owes you $58.40") +
        inst("desk", "jarvis, 4 h ago", "phone door public; next, the camera") +
        inst("he said", "&ldquo;Half an hour on the laundry. I will tell you at 8:12.&rdquo;",
             "9 min ago", tail="", quote=True)
    )
    return screen("Jarvis", hero + f'<div class="col">{dials}</div>', "now")


# ===========================================================================
# ROOM: the look in use, the eight looks, the three lights, the light show.
# ===========================================================================
def board_room():
    hero = f'''
  <div class="sec first" style="gap: 6px">
    {lab("the look", "since 6:30 pm")}
    <div class="row"><span class="dsp">Wind Down</span><span class="sp"></span>
      <span class="key q">Edit</span></div>
  </div>
  <div class="sec" style="padding-top: 10px">{looks_grid()}</div>'''
    lights = f'''<div class="sec" style="gap: 0">{lights_list()}
    {cell("Light show", "off &middot; medley, wave, rainbow, fire, ocean", ic("chev", "chev"))}
  </div>'''
    return screen("The bedroom", hero + lights, "room")


# ===========================================================================
# ONE LIGHT, OPENED: tap a light row and this sheet comes up. Power,
# brightness, the white temperature, thirteen colours and the picker.
# ===========================================================================
def board_light():
    quick = ["ff2d2d", "ff7a00", "ffb020", "ffe000", "8cff28", "00e070", "00968c",
             "00dcff", "2d7dff", "9628f0", "ff5aa0", "ffffff", "ffaa5a"]
    sws = "".join(f'<span class="sw" style="background: #{c}"></span>' for c in quick)
    picker = ('<span class="sw" style="background: conic-gradient(#f44,#fb4,#ff4,#4f6,#4cf,#46f,#a4f,#f44)"></span>')
    body = f'''
  <div class="sec first" style="gap: 4px">
    <div class="row"><span class="col" style="gap: 2px"><span class="hd">Chris Light Bars</span>
      <span class="sm">on &middot; 22% &middot; 2200K</span></span><span class="sp"></span>{tgl(True)}</div>
  </div>
  <div class="sec" style="gap: 4px">
    {lab("brightness", "22%")}
    {rng(22)}
  </div>
  <div class="sec" style="gap: 4px">
    {lab("white", "2200K")}
    {rng(3, warm=True)}
  </div>
  <div class="sec">
    {lab("colour")}
    <div class="sws">{sws}{picker}</div>
  </div>'''
    return sheet("Light", body, h=480)


# ===========================================================================
# SCREEN, THE TV: power, input, apps, volume, backlight, and the two switches
# that were only ever voice commands: hands off, and the glow.
# ===========================================================================
def board_screen_tv():
    body = f'''
  <div class="sec first" style="gap: 6px">
    {lab("the tv", "awake")}
    <span class="dsp">The Mini</span>
    <span class="sm">Jarvis OS &middot; backlight 40%</span>
    <div class="keys" style="margin-top: 6px">
      <span class="key pri">Wake</span><span class="key bad">Off</span>
      <span class="key q">Home</span><span class="key q">Close page</span></div>
  </div>
  <div class="sec" style="gap: 8px">
    {lab("input")}
    <div class="seg"><span class="on">Mini</span><span>HDMI 1</span><span>HDMI 2</span><span>HDMI 3</span></div>
  </div>
  <div class="sec" style="gap: 8px">
    {lab("apps")}
    <div class="grid5"><span class="key q app">Spotify</span><span class="key q app">Netflix</span>
      <span class="key q app">YouTube</span><span class="key q app">Hulu</span>
      <span class="key q app">Disney+</span></div>
  </div>
  <div class="sec" style="gap: 8px">
    <div class="row" style="gap: 10px">
      <div class="seg" style="flex: 1 1 0"><span>{ic("minus")}</span><span>{ic("mute")}</span><span>{ic("plus")}</span></div>
      <div class="col" style="flex: 1.4 1 0; gap: 0">{lab("backlight", "40%")}{rng(40)}</div>
    </div>
  </div>
  <div class="sec" style="gap: 0; padding-top: 6px">
    {cell("Hands off the TV", "Jarvis leaves the input and the power alone", tgl(False))}
    {cell("Glow", "the light behind the TV follows the picture", tgl(True))}
  </div>'''
    return screen("The TV", body, "screen", right=screen_switch("tv"))


# ===========================================================================
# SCREEN, MUSIC AND THE QUEUE: what is playing on the HomePod, and the
# things saved to watch later, which the phone could not see before.
# ===========================================================================
def board_screen_music():
    body = f'''
  <div class="sec first" style="gap: 6px">
    {lab("music", "homepod &middot; 40%")}
    <span class="dsp">Kind of Blue</span>
    <span class="sm">Miles Davis &middot; So What &middot; 2:14 of 9:22</span>
    <div class="row" style="gap: 10px; margin-top: 6px">
      <div class="seg" style="flex: 0 0 150px"><span>{ic("prev")}</span><span class="on">{ic("pause")}</span><span>{ic("next")}</span></div>
      <div class="col" style="flex: 1 1 auto; gap: 0">{rng(40)}</div>
    </div>
    <div class="row" style="gap: 8px"><span class="fld">Artist, song, album or mood</span>
      <span class="key ic">{ic("send")}</span></div>
  </div>
  <div class="sec" style="gap: 0">
    {lab("to watch", "3 saved")}
    {cell("How LA gets its water", "YouTube &middot; 24 min &middot; saved Friday", '<span class="key ic q">' + ic("play") + '</span>')}
    {cell("Tokyo at night, a 4K walk", "YouTube &middot; 1 h 12 min &middot; saved Thursday", '<span class="key ic q">' + ic("play") + '</span>')}
    {cell("Fed press conference", "YouTube search &middot; saved Wednesday", '<span class="key ic q">' + ic("play") + '</span>')}
  </div>
  <div class="sec" style="gap: 8px">
    {lab("put on the tv")}
    <div class="row" style="gap: 8px"><span class="fld">Text, an image or a link</span>
      <span class="key ic pri">{ic("send")}</span></div>
    <div class="keys"><span class="key q wide">Dashboard</span><span class="key q wide">Face</span>
      <span class="key q wide">Black</span><span class="key q wide">Clear</span></div>
  </div>'''
    return screen("Music", body, "screen", right=screen_switch("music"))


# ===========================================================================
# ME: the new tab. Basis, FinHub, the desk and the weather were voice-only.
# Now they are four readings, each one a tap from a log.
# ===========================================================================
def board_me():
    body = f'''
  <div class="sec first" style="gap: 6px">
    {lab("body", "basis &middot; sunday")}
    <div class="grid3" style="gap: 12px">
      {big("7.4", "h", "slept")}{big("2", "of 4", "drinks")}{big("B", "", "gym, done")}
    </div>
    <span class="sm">Knee 2 during, 1 the next morning. Lower B done: squat 5&times;5,
      RDL, split squat.</span>
    <div class="keys"><span class="key q wide">+ Drink</span><span class="key q wide">Sleep</span>
      <span class="key q wide">Knee</span><span class="key q wide">Set</span></div>
  </div>
  <div class="sec" style="gap: 6px">
    {lab("money", "finhub &middot; vs august")}
    <div class="row" style="align-items: baseline; gap: 12px"><span class="big" style="font-size: 48px">$142,800</span>
      <span class="val up">+$3,120</span></div>
    <div class="col" style="gap: 0">
      {cell("3 bills open, $412", "Rent, internet, gym", ic("chev", "chev"))}
      {cell("Aaron owes you $58.40", "internet share, August", ic("chev", "chev"))}
      {cell("jarvis &middot; 4 h ago", "phone door public; next, the camera", ic("chev", "chev"))}
    </div>
  </div>
  <div class="sec" style="gap: 6px">
    {lab("west la", "clear &middot; 72&deg;")}
    <div class="grid5">{wx("sun", 81, 64, "sun", True)}{wx("mon", 79, 63, "sun")}
      {wx("tue", 77, 62, "cloud")}{wx("wed", 75, 61, "cloud")}{wx("thu", 78, 62, "sun")}</div>
  </div>'''
    return screen("Me", body, "me")


# ===========================================================================
# SETUP: the microphone, then seven groups, one row each. The rows say the
# current state, so the tab reads as a status page before it is a settings
# page. "His" is Jarvis; "you" is Chris, as everywhere in the app.
# ===========================================================================
def board_setup():
    body = f'''
  <div class="sec first" style="gap: 8px">
    {lab("microphone")}
    <div class="row"><span class="col" style="gap: 2px"><span class="hd-s">StreamCam on the Mini</span>
      <span class="sm">listening for &ldquo;hey jarvis&rdquo; and two snaps</span></span>
      <span class="sp"></span><span class="key q">{ic("mic")} Borrow</span></div>
  </div>
  <div class="sec" style="gap: 0; padding-top: 6px">
    {cell("His voice", "ElevenLabs &middot; Chris&rsquo;s pick &middot; 1.05&times;", ic("chev", "chev"))}
    {cell("His ears", "wake 0.5 &middot; snaps on &middot; 8 s follow-up", ic("chev", "chev"))}
    {cell("When he answers", "smart &middot; 20 s reply window", ic("chev", "chev"))}
    {cell("Mornings", "alarm 7:30 AM weekdays &middot; announcements on &middot; texts off", ic("chev", "chev"))}
    {cell("The browser pilot", "Astra &middot; buying off", ic("chev", "chev"))}
    {cell("Voices he knows", "4 voices &middot; 167 wake clips", ic("chev", "chev"))}
    {cell("System", "Govee 62 of 10,000 today &middot; $6.20 this month", ic("chev", "chev"))}
  </div>'''
    return screen("Setup", body, "setup")


def board_setup_mornings():
    body = f'''
  <div class="sec first" style="gap: 0">
    {cell("Morning alarm", "ends night mode: TV back on the Mini, lights up", tgl(True))}
    <div class="cell"><span class="col"><span style="font-size: 15px">Alarm time</span>
      <span class="sm">local time. Nothing happens if the room is awake</span></span>
      <span class="hd-s">7:30 AM</span></div>
  </div>
  <div class="sec" style="gap: 8px">
    {lab("alarm days")}
    <div class="seg"><span class="on">Weekdays</span><span>Every day</span><span>Off</span></div>
  </div>
  <div class="sec" style="gap: 0">
    {cell("Spoken announcements", "he speaks up on his own about calls and events", tgl(True))}
    {cell("Read texts aloud", "a text stays on your phone", tgl(False))}
  </div>'''
    return sheet("Mornings", body, h=520)


# ===========================================================================
# TALK: the takeover. The dock's 40px mouth becomes 200px and nothing else on
# the screen competes with it. The tabs go: there is nowhere else to be.
# ===========================================================================
def board_talk():
    return f'''<div class="f s-speak" style="width: {W}px; height: {H}px">
<div class="plate">
  <div class="notch"></div>
  <div class="bar"><span class="lab acc">answering</span><span class="sp"></span>
    <span class="key ic q">{ic("x")}</span></div>
  <div class="body" style="padding: 0 24px; justify-content: space-between">
    <div class="col" style="align-items: center; gap: 34px; padding-top: 30px">
      {orb(200, "")}
      <div class="col" style="align-items: center; gap: 14px; text-align: center">
        <span class="sm" style="font-size: 14px">&ldquo;what have I saved to watch&rdquo;</span>
        <span style="font-size: 21px; line-height: 1.34; letter-spacing: -.014em; text-wrap: pretty">
          Three things: how LA gets its water, a Tokyo night walk, and the Fed
          press conference. They are on the screen. Want the first one?</span>
      </div>
    </div>
    <div class="col" style="gap: 14px; padding-bottom: 6px">
      <div class="row" style="justify-content: center; gap: 10px">
        <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
        <span class="val" style="color: var(--ink-3)">speaking &middot; 0:04</span></div>
      <div class="seg"><span class="on">Answer on the TV</span><span>Read aloud here</span></div>
      <div class="keys"><span class="key tall wide">{ic("stop")} Interrupt</span>
        <span class="key tall ic q" style="width: 52px">{ic("type")}</span></div>
    </div>
  </div>
  <div class="ind"></div>
</div>
</div>'''


# ===========================================================================
# DESKTOP: the same app on a laptop. Today the phone page stretches to 2000px
# and every pod runs the whole width. Here the tabs become a rail, and the
# three screens he glances at most stand side by side.
# ===========================================================================
def board_desktop():
    rail = "".join(f'<span class="tab{" on" if t == "now" else ""}">{ic(i)}<span>{l}</span></span>'
                   for t, l, i in TABS)
    now_col = f'''
  <div class="colx">
    <span class="lab">sunday &middot; 7:48 pm</span>
    <span class="dsp" style="margin-top: 10px">Good evening.</span>
    <span class="bd" style="margin: 8px 0 18px">72&deg; and clear in West LA. The room is in Wind Down
      and the TV is on the Mini.</span>
    {inst("screen", "The Mini", "Jarvis OS &middot; awake", tail='<span class="dot live"></span>')}
    {inst("next", "Laundry, 8:12 PM", "in 24 min &middot; alarm 7:30 AM, weekdays")}
    {inst("desk", "jarvis, 4 h ago", "phone door public; next, the camera")}
    {inst("he said", "&ldquo;Half an hour on the laundry. I will tell you at 8:12.&rdquo;", "9 min ago", tail="", quote=True)}
    <span class="sp"></span>
    <div class="row" style="gap: 12px; border-top: 1px solid var(--line-2); padding-top: 16px">
      {orb(40)}<span class="col" style="gap: 2px"><span class="lab acc">listening</span>
      <span class="sm">for &ldquo;hey jarvis&rdquo;</span></span><span class="sp"></span>
      <span class="fld" style="flex: 1 1 auto; max-width: 260px">Ask or tell him something</span></div>
  </div>'''
    room_col = f'''
  <div class="colx" style="gap: 14px">
    {lab("the look", "since 7:48 pm")}
    <div class="row"><span class="hd">Wind Down</span><span class="sp"></span><span class="key q">Edit</span></div>
    {looks_grid()}
    <div class="col" style="gap: 0; margin-top: 8px">{lights_list()}</div>
    {cell("Light show", "off", ic("chev", "chev"))}
  </div>'''
    me_col = f'''
  <div class="colx" style="gap: 12px">
    {lab("body", "basis")}
    <div class="grid3" style="gap: 12px">{big("7.4", "h", "slept")}{big("2", "of 4", "drinks")}{big("B", "", "gym, done")}</div>
    <span class="sm">Knee 2 during, 1 the next morning. Lower B done.</span>
    {lab("money", "finhub &middot; vs august")}
    <div class="row" style="align-items: baseline; gap: 12px"><span class="big" style="font-size: 48px">$142,800</span>
      <span class="val up">+$3,120</span></div>
    <div class="col" style="gap: 0">
      {cell("3 bills open, $412", "Rent, internet, gym", ic("chev", "chev"))}
      {cell("Aaron owes you $58.40", "internet share, August", ic("chev", "chev"))}
    </div>
    {lab("west la", "clear &middot; 72&deg;")}
    <div class="grid5">{wx("sun", 81, 64, "sun", True)}{wx("mon", 79, 63, "sun")}
      {wx("tue", 77, 62, "cloud")}{wx("wed", 75, 61, "cloud")}{wx("thu", 78, 62, "sun")}</div>
  </div>'''
    return f'''<div class="f desk" style="width: 1440px; height: 900px">
  <div class="rail">{rail}<span class="sp"></span>{power()}</div>
  <div class="dtop"><span class="ttl" style="font-size: 20px; font-weight: 500; letter-spacing: -.02em">Jarvis</span>
    <span class="sp"></span><span class="val" style="color: var(--ink-3)">on the mini</span>
    <span class="dot live"></span></div>
  <div class="cols">{now_col}{room_col}{me_col}</div>
</div>'''


# ===========================================================================
# KIT: the parts, so the app can be built from the boards without guessing.
# ===========================================================================
def board_kit():
    def chip(colour, name, value):
        return (f'<div class="chip"><i style="background: {colour}"></i>'
                f'<span class="col" style="gap: 1px"><span style="font-size: 13.5px">{name}</span>'
                f'<span class="val">{value}</span></span></div>')
    colours = (
        chip("#17181f", "canvas", "#17181f, graphite") +
        chip("#fffce1", "ink", "#fffce1, cream") +
        chip("rgb(255 252 225 / .62)", "ink-2", "62%") +
        chip("rgb(255 252 225 / .38)", "ink-3", "38%") +
        chip("rgb(255 252 225 / .10)", "line", "10% &middot; line-2 at 6%") +
        chip("#f07a52", "accent", "#f07a52, the orb&rsquo;s coral") +
        chip("#1a8ed2", "azure", "cool white only") +
        chip("#9ce8b4", "up", "alive, better") +
        chip("#ff8f7a", "bad", "off, wrong, owed")
    )
    type_ = f'''
    <div class="col" style="gap: 12px">
      {big("56", "light 300, &minus;.035em")}
      <span class="dsp">Display 30 / 500</span>
      <span class="hd">Head 20 / 500</span>
      <span class="hd-s">Head small 16.5</span>
      <span class="bd">Body 15, ink-2. SF Pro on the phone and the Mac, Helvetica Neue elsewhere.</span>
      <span class="sm">Small 13, ink-3</span>
      <span class="lab">label &middot; mono 10.5 &middot; .12em</span>
      <span class="val">value &middot; mono 12 &middot; tabular</span>
    </div>'''
    controls = f'''
    <div class="keys"><span class="key pri">Primary</span><span class="key q">Quiet</span>
      <span class="key bad">Off</span><span class="key ic q">{ic("send")}</span></div>
    <div class="seg"><span class="on">One</span><span>Of</span><span>Three</span></div>
    <div class="row" style="gap: 14px">{tgl(True)}{tgl(False)}<span class="val">toggle 46 &times; 26</span></div>
    <div class="row" style="gap: 8px"><span class="sw" style="background: #ff7a00"></span>
      <span class="sw" style="background: #00dcff"></span><span class="sw" style="background: {kelvin(2700)}"></span>
      <span class="val">swatch 32, 44 hit pad</span></div>
    <div class="col" style="gap: 2px">{lab("brightness", "62%")}{rng(62)}</div>
    <div class="col" style="gap: 2px">{lab("white", "4000K")}{rng(44, warm=True)}</div>
    <div class="grid2">{tile("Wind down", "low and warm", kelvin(2200), True)}{tile("Movie", "backlight only", "#6020ff")}</div>
    <div class="row" style="gap: 12px"><span class="dot live"></span><span class="dot acc"></span>
      <span class="dot"></span><span class="dot bad"></span><span class="val">alive &middot; live &middot; quiet &middot; wrong</span></div>
    <span class="fld">A field</span>'''
    docks = (dock() + dock("s-listen", "listening", "go ahead", level=True) +
             dock("s-think", "thinking", "working on it") +
             dock("s-speak", "answering", "&ldquo;Aaron paid the internet share.&rdquo;", level=True) +
             dock("s-gone", "off", "tap the power button", off=True))
    return f'''<div class="f" style="width: 1280px; height: 760px">
  <div class="kit">
    <div class="blk"><h2>colour</h2>{colours}</div>
    <div class="blk"><h2>type</h2>{type_}</div>
    <div class="blk"><h2>controls</h2>{controls}</div>
    <div class="blk"><h2>the dock, in every state</h2>
      <div class="col" style="gap: 0">{docks}</div>
      <div style="margin-top: 22px">{tabs("room")}</div>
      <div class="row orbs" style="margin-top: 22px; gap: 14px">{orb(40)}{orb(64, "s-listen")}{orb(96, "s-speak")}
        <span class="sm">the mouth at 40, 64 and 96. Six layers, every blur a fraction of the diameter.</span></div>
    </div>
  </div>
</div>'''


if __name__ == "__main__":
    print("composing", HERE.name)
    write("Main", board_now())
    write("Room", board_room())
    write("Light", board_light(), (W, 480))
    write("TV", board_screen_tv())
    write("Music", board_screen_music())
    write("Me", board_me())
    write("Setup", board_setup())
    write("Mornings", board_setup_mornings(), (W, 520))
    write("Talk", board_talk())
    write("Desktop", board_desktop(), (1440, 900))
    write("Kit", board_kit(), (1280, 760))
