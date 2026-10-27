#!/usr/bin/env python3
"""Write the gradient and shape themes (51 to 69) from one template.

Chris, 2026-10-15, after ten scenic picture themes: "delete all these, i want
more either beautiful gradients or really cool almost Psychedelic animations
that work with the lights". He picked these thirteen on a page of moving
previews, each shown with its TV strip and lamps (claude.ai/artifact/
1g1TfZW8hH9VDGWd4diz3v): six gradients, Plasma, Lava, Laser fan, Fluted
glass, Topo shapes, Glow spheres and Paper layers. "ok buil all of the
suggested ones".

Each theme is one full-screen shader (tools/glow_themes.json holds the
shaders he saw, word for word) drawn at 960x540 through Frame.gl, with the
frame's clock restyled in the theme's own type and a few lines of words at
the foot: the story, the weather with the next four days, and the song. Each
names a row of five colours for the room (`lights` in themes.js, top of the
room first), which homectl/themelights.py plays on the room's lights while
the theme is on the screen.

Chris, 2026-10-23, from a second page of moving previews
(claude.ai/artifact/WyMnTZKNUREbJVK6aox4u6): "build 1, 4, 5, 7 and 11".
Three are "super themes", whose lamps flash when something on the screen
reaches their side: Bounce, Laser spin and Orbit (64 to 66, group "Super").
Their page counts the living room PC's own clock, as the lamp bulbs do
(homectl/themebeats.py), so the two keep time with no message between
them. Two are wallpapers: Glass orbs and Glass bloom (67 and 68).

Chris, 2026-10-24, from his own picture of pastel clouds: "make the clouds a
variety of similar colors but with enough contrast and similarity move
across the screen with the colors starting at the lamp and ending at the
other, utilize the govee strip as well". Clouds (69) drifts three rows of
clouds to the right on the same clock, and each lamp bulb wears the cloud
passing its lamp. The rows and their colours are data/clouds.json, which
this tool writes into the shader where it says #CLOUDS, and which
homectl/themebeats.py reads for the bulbs. The strip's top run looks a
third of the way down the picture (TOP below), so the clouds cross it too.

Chris, 2026-10-26, from a third page of moving previews
(claude.ai/artifact/6pAm3DzR2F9dn85jfDApvh): "sky space is fine".
Skyspace, after James Turrell's sky rooms: the TV is an opening to the sky
and shows one calm colour, and the lamp bulbs light the room a colour that
sets it off. It takes the place and the number of the first Skyspace (07),
a painted room with an opening, which was the same idea without the real
room. The six pairs are data/skyspace.json, written into the shader where
it says #SKYSPACE and read by homectl/themebeats.py for the bulbs.

Chris, 2026-10-26, from an Instagram reel he liked ("Eternal Bloom" by
teknosis_sis, made in Cinema 4D): "get this style locked down and embedded
in code so we can recreate this". tools/bloom_look.glsl is that look,
measured from two frames of the reel. Wide bands of six strong colours sit
on the object and move; the light only makes a colour brighter or dimmer;
tops that face up go pale lavender. A shader that says #BLOOM gets it, and
lights a point with bloomLight(bloomBand(x), p, n). Puff flower (99) is the
first to use it.

Chris, 2026-10-26, with a picture of a pale blue clay knot: "lets make
another theme like this with another chiller gradient in the background that
works the living room p3 lights", then from a wireframe, "three of these
exact knots, one in frame two that look too big for the frame" and "they are
all the same size". Then: "give it the color scheme of the flower but like
a darker one, make the background a smooth gradient that is moving and
synced up to all the lights for both rooms". Soft knots (99) is a deep
gradient in Puff flower's six colours that slides from the left lamp to the
right one, and every light in both rooms wears the colour beside it
(data/knots.json, written in where a shader says #KNOTS, and
homectl/themebeats.py). The knots are real 3D models over it
(tools/knots.js, written into the page), lit with the same gradient
(tools/knots_field.glsl), so the living room PC can draw them sharp.

    python3 tools/glow_themes.py            write the pages
    python3 tools/glow_themes.py --entries  also print their themes.js rows

Change a theme here, run it again, and look at the shots: never edit a
generated page by hand.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "design" / "screensavers"
SHADERS = json.loads((Path(__file__).with_suffix(".json")).read_text())
BLOOM = (ROOT / "tools" / "bloom_look.glsl").read_text()
LONG_DASH = chr(0x2014)     # Chris never wants it in anything written for him

# id, name, the shader's name, group, family, pitch, font (Google Fonts
# family, weight), ink ("dark" words for a light picture, "light" for a dark
# one), lights (top of the room to the bottom), speed.
THEMES = [
    ("51-grain-sun", "Grain sun", "Grain sun", "Gradients", "gradient / grain",
     "A soft peach sun sinks slowly into its own blue reflection, with fine film grain, from Chris's pin.",
     ("Fraunces", 500), "dark", ["ffa8c0", "ff9a78", "e08ab8", "9a8cf0", "5a78ff"], 1.0),
    ("52-aura", "Aura", "Aura", "Gradients", "gradient / glow",
     "Two glowing orbs, coral and pink, drift on a periwinkle field, meet and pass through each other.",
     ("Outfit", 500), "dark", ["b8a0ff", "d098ff", "ff9ab8", "ff8c78", "ffa880"], 1.0),
    ("53-silk", "Silk", "Silk", "Gradients", "gradient / ribbon",
     "Folds of pale silk ribbon roll across the screen and catch the light as they turn.",
     ("Cormorant Garamond", 600), "dark", ["ff90c0", "d090ff", "a0a0ff", "80c0ff", "80e0d0"], 1.0),
    ("54-mesh", "Mesh", "Mesh", "Gradients", "gradient / mesh",
     "Four pools of colour, coral, violet, cyan and gold, slowly circle each other and blend.",
     ("Syne", 700), "dark", ["ffc040", "ff7a50", "ff5a8a", "9a4cff", "4a8cff"], 1.0),
    ("55-light-pill", "Light pill", "Light pill", "Gradients", "gradient / object",
     "A tall pill of light on black whose colours fall from top to bottom, the way the lamps flow.",
     ("Unbounded", 500), "light", ["ff4a8a", "c04aff", "6a5aff", "3a9aff", "30d0ff"], 1.0),
    ("56-colour-fields", "Colour fields", "Colour fields", "Gradients", "gradient / painting",
     "Three wide bands of colour, painted like a Rothko, slowly breathe and trade hues.",
     ("DM Serif Display", 400), "light", ["ff5a40", "ff7a5a", "ff6a8a", "d05aa0", "9a50c0"], 1.0),
    ("57-plasma", "Plasma", "Plasma", "Shapes", "colour / plasma",
     "Waves of colour run over each other like an old demo scene plasma, slowed right down.",
     ("Bricolage Grotesque", 700), "light", ["ff3a8a", "ff5a50", "ff9a30", "ffc840", "c8e040"], 1.0),
    ("58-lava", "Lava", "Lava", "Shapes", "colour / lava lamp",
     "Warm blobs rise, stretch, split and merge in a deep violet glass, like the Lava light show.",
     ("Righteous", 400), "light", ["c040ff", "ff3a8a", "ff5a30", "ff8a20", "ffb040"], 1.0),
    ("59-laser-fan", "Laser fan", "Laser fan", "Shapes", "rave / lasers",
     "Stage lasers fan up from the floor and sweep slowly through haze, each beam its own colour.",
     ("Michroma", 400), "light", ["ff2a8a", "e03aff", "9a4aff", "4a6aff", "2aa0ff"], 1.0),
    ("60-fluted-glass", "Fluted glass", "Fluted glass", "Shapes", "shape / glass",
     "A soft dark wave slides and sways behind ribbed glass, each rib bending it, on peach and pearl.",
     ("Instrument Serif", 400), "dark", ["fff0e8", "ffd0b0", "ffb880", "ff9a50", "ff8030"], 1.0),
    ("61-topo-shapes", "Topo shapes", "Topo shapes", "Shapes", "shape / flat",
     "Flat organic shapes in navy, blue, cream, orange and rust slowly grow and melt into each other.",
     ("Archivo", 600), "light", ["2a50e0", "6a7af0", "c8a0e0", "ffa070", "ff6a2a"], 1.0),
    ("62-glow-spheres", "Glow spheres", "Glow spheres", "Shapes", "shape / depth",
     "Soft blue spheres drift past each other in and out of focus, with a warm orange glow behind them.",
     ("Manrope", 600), "light", ["2a40ff", "5a50ff", "b050c0", "ff6a60", "ff9a50"], 1.0),
    ("63-paper-layers", "Paper layers", "Paper layers", "Shapes", "shape / paper",
     "Layers of cut paper in deep blues and corals sway like slow waves, each casting a soft shadow.",
     ("Young Serif", 400), "light", ["ff9a70", "ff7a6a", "e05a7a", "9a4a9a", "4a3ab0"], 1.0),
    ("64-bounce", "Bounce", "Bounce", "Super", "super / bounce",
     "A glossy ball bounces round the screen and takes a new colour at every wall, and the lamp on that side flashes it.",
     ("Fredoka", 600), "light", ["6a8cff", "a070ff", "ff5a8a", "ff7a40", "ffb340"], 1.0),
    ("65-laser-spin", "Laser spin", "Laser spin", "Super", "super / lasers",
     "Two laser beams, pink and cyan, turn slowly from the middle of the screen, and light each lamp bulb they pass.",
     ("Chakra Petch", 500), "light", ["ff4f8b", "c04aff", "8a4aff", "4a8aff", "3fd8ff"], 1.0),
    ("66-orbit", "Orbit", "Orbit", "Super", "super / moons",
     "Three glowing moons circle a dark glass planet, and each lights the lamp bulb at its height as it swings out.",
     ("Marcellus", 400), "light", ["ffc46a", "ff9a8a", "d07aff", "8a9aff", "4ad8ff"], 1.0),
    ("67-glass-orbs", "Glass orbs", "Glass orbs", "Shapes", "shape / glass",
     "Clear glass balls drift over soft colour and turn it upside down as they pass.",
     ("Sora", 500), "light", ["ff7a6a", "ffa880", "b080ff", "7a5aff", "3a7aff"], 1.0),
    ("68-glass-bloom", "Glass bloom", "Glass bloom", "Shapes", "shape / glass",
     "Petals of coloured glass open and turn slowly, making new colours where they overlap.",
     ("Gloock", 400), "light", ["ffb84a", "ff8a5a", "ff6a9a", "b06aff", "5a8aff"], 1.0),
    ("69-clouds", "Clouds", "Clouds", "Super", "super / clouds",
     "Pastel clouds drift from one lamp, over the TV, to the other, and each lamp bulb wears the cloud passing it.",
     ("Quicksand", 600), "dark", ["5a88ea", "94e0f6", "ffc840", "ff9a8a", "c4b8ff"], 1.0),
    ("07-skyspace", "Skyspace", "Skyspace", "Super", "super / sky",
     "The TV is an opening to the sky, one calm colour, and the lamps light the room a colour that sets it off, like a James Turrell sky room.",
     ("Instrument Serif", 400), "light", ["ff9a48", "ff6b8c", "ffb87a", "ff7057", "db52c7"], 1.0),
    ("99-puff-flower", "Puff flower", "Puff flower", "Shapes", "shape / soft",
     "Three puffy flowers stand across the screen and bloom in turn, each colour climbing a stem and opening out through the petals, and the time is a grid of dark dots.",
     ("Fredoka", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-soft-knots", "Soft knots", "Soft knots", "Super", "super / soft",
     "Three of the same soft knot, too big for the screen, turn slowly on a deep gradient in Puff flower's colours that slides from one lamp to the other, and every light in the room wears the colour beside it.",
     ("Nunito", 600), "light", ["e8183c", "f03c8c", "f0a020", "a0f014", "2a50ff"], 1.0),
]

# The super themes keep time with their lamps: the picture is drawn at the
# second of the hour on this PC's clock, as homectl/themebeats.py starts the
# lamp bulbs' rounds. ?at= still sets a moment, for a picture of one.
HOUR = {"64-bounce", "65-laser-spin", "66-orbit", "69-clouds", "07-skyspace", "99-soft-knots"}
CLOCK = "Frame.loop(t => s.draw(t * {speed} + {offset} + at));"
HOUR_CLOCK = ("// The lamps flash on this PC's clock (homectl/themebeats.py), so the picture counts it too.\n"
              "const hour = () => (Date.now() % 3600000) / 1000, fixed = new URLSearchParams(location.search).has('at');\n"
              "Frame.loop(t => s.draw(fixed ? (at + t) % 3600 : hour()));")

# Where the strip behind the TV looks for its colours (design/screensavers/
# frame.js, Frame.edgeMode), as in the preview he picked from: the edge of
# the picture for most, the pill itself for Light pill, and the brightest
# beam on the way in for Laser fan, whose edges are black.
EDGE = {"55-light-pill": "centre", "59-laser-fan": "glow", "65-laser-spin": "glow", "68-glass-bloom": "centre"}
# The Bloom shapes and Soft knots move at 60 frames a second: at 30 a slow
# turn looked steppy to Chris (2026-10-26).
FPS60 = {"99-puff-flower", "99-soft-knots"}
# A theme's own fonts, lines of style and script, after the shared ones.
# Puff flower: the time stands at the bottom right as a dense grid of round
# dots, all one size, like the Nothing phone's clock. Chris, 2026-10-26:
# "the side of the 8 should be 4 dots wide", "make font overall rounder",
# so the dots trace Comfortaa, a round font. The dots wear a slow, dark
# gradient of their own that rises (40 seconds a loop). The digits stay in
# the page with a clear fill: they keep the place, the TV's panel still
# reads them, and the home screen still copies their ink colour.
# Soft knots: the time at the bottom right, small, under the right knot;
# the story, the weather and the song at the top left, where the screen is
# calm. The knots are drawn by tools/knots.js, written into the page, in a
# canvas over the gradient. In the page, not a file beside it: the TVs'
# servers hand out only the theme files they know.
HEAD = {"99-soft-knots": "<script>\n" + (ROOT / "tools" / "knots.js").read_text() + "</script>\n",
        "99-puff-flower": '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Comfortaa:wght@700&display=swap">\n'}
STYLE = {"99-soft-knots": (
    ":root{--ink:#f4eef6;--muted:rgb(244 238 246 / .66);--clock-size:92px}\n"
    ".fr-top{left:auto;top:auto;right:96px;bottom:72px;text-align:right}\n"
    ".fr-clock{justify-content:flex-end}\n"
    ".gw{top:80px;bottom:auto;max-width:640px;gap:14px}\n"
    ".gw-title{font-size:34px}\n"),
         "99-puff-flower": (
    ".fr-top{left:auto;top:auto;right:96px;bottom:80px;text-align:right}\n"
    ".fr-clock{justify-content:flex-end;position:relative}\n"
    ".fr-hm{font-family:Comfortaa,var(--clock-font);font-weight:700;font-size:150px;-webkit-text-fill-color:transparent;text-shadow:none}\n"
    ".dot-clock{position:absolute;pointer-events:none}\n")}
SCRIPT = {"99-puff-flower": r"""
// The time as a grid of round dots. A dot stands wherever the digits cover
// most of its cell, so a stroke is about four dots across.
(() => {
  const PITCH = 4;    // stage pixels from one dot to the next
  const LOOP = 40;    // seconds for the gradient to go round once
  const INKS = ['#202b6b', '#28337f', '#202b6b', '#16152a', '#5e1430', '#3d0e22', '#16152a', '#202b6b'];
  const rgb = INKS.map(h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)));
  const hm = document.querySelector('.fr-hm'), cv = document.createElement('canvas'), g = cv.getContext('2d');
  cv.className = 'dot-clock';
  hm.parentElement.append(cv);
  let key = '', on = [], gw = 0, gh = 0;
  function measure() {
    const cs = getComputedStyle(hm), w = hm.offsetWidth, h = hm.offsetHeight, text = hm.textContent;
    gw = Math.ceil(w / PITCH) + 2; gh = Math.ceil(h / PITCH) + 2;
    // The digits drawn 8 samples to a cell side, then each cell's share.
    const S = 8, k = S / PITCH, off = document.createElement('canvas');
    off.width = gw * S; off.height = gh * S;
    const o = off.getContext('2d');
    o.scale(k, k);
    o.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    if ('letterSpacing' in o) o.letterSpacing = cs.letterSpacing;
    const m = o.measureText(text), up = m.actualBoundingBoxAscent, down = m.actualBoundingBoxDescent;
    o.fillText(text, PITCH + (w - m.width) / 2, PITCH + (h - up - down) / 2 + up);
    const d = o.getImageData(0, 0, off.width, off.height).data, c = new Float32Array(gw * gh);
    on = [];
    for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) {
      let sum = 0;
      for (let b = 0; b < S; b++) for (let a = 0; a < S; a++) sum += d[((j * S + b) * off.width + i * S + a) * 4 + 3];
      c[j * gw + i] = sum / (S * S * 255);
    }
    // Softened by a cell before the cut, so corners come out round and an
    // edge does not step.
    const at = (i, j) => i < 0 || j < 0 || i >= gw || j >= gh ? 0 : c[j * gw + i];
    for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) {
      const v = at(i, j) * .4 + (at(i - 1, j) + at(i + 1, j) + at(i, j - 1) + at(i, j + 1)) * .1
        + (at(i - 1, j - 1) + at(i + 1, j - 1) + at(i - 1, j + 1) + at(i + 1, j + 1)) * .05;
      if (v > .45) on.push(i, j);
    }
    Object.assign(cv.style, {left: hm.offsetLeft - PITCH + 'px', top: hm.offsetTop - PITCH + 'px',
      width: gw * PITCH + 'px', height: gh * PITCH + 'px'});
  }
  function ink(f) {
    const x = f * (rgb.length - 1), i = Math.min(rgb.length - 2, Math.floor(x)), u = x - i;
    return 'rgb(' + rgb[i].map((v, n) => Math.round(v + (rgb[i + 1][n] - v) * u)).join(',') + ')';
  }
  let last = 0;
  function draw(t) {
    last = t;
    const now = hm.textContent + '|' + hm.offsetWidth + '|' + hm.offsetHeight + '|' + document.fonts.status;
    if (now !== key) { key = now; measure(); }
    const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const W = Math.round(r.width * dpr), H = Math.round(r.height * dpr);
    if (!W || !H) return;
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    g.clearRect(0, 0, W, H);
    const cell = W / gw, rad = cell * .44;
    for (let n = 0; n < on.length; n += 2) {
      const i = on[n], j = on[n + 1];
      g.fillStyle = ink((((gh - j) / gh * .55 + i / gw * .2 - t / LOOP) % 1 + 1) % 1);
      g.beginPath(); g.arc((i + .5) * cell, (j + .5) * cell, rad, 0, 6.2832); g.fill();
    }
  }
  Frame.loop(draw);
  // The round font can arrive after the picture stops (a frozen picture for
  // the posters): draw the dots again in it.
  document.fonts.ready.then(() => { key = ''; draw(last); });
  document.fonts.addEventListener?.('loadingdone', () => { key = ''; draw(last); });
})();
"""}
# Where "For you" may stand, for a theme whose subject is not in the middle:
# Puff flower's three flowers stand across the screen and its clock at the
# bottom right, so the panel waits at the top right. Soft knots has its
# words at the top left and its clock at the bottom right, so the panel
# stands over the left knot, which runs off the screen anyway.
FOR_YOU = {"99-soft-knots": "left,bottom", "99-puff-flower": "right,top"}
# How far down the picture the strip's top run looks (Frame.edgeTop), for a
# theme whose top edge is plain sky: Clouds, so its clouds cross the strip.
TOP = {"69-clouds": 0.32}

# Clouds: the rows and clouds of data/clouds.json, shared with the lamp bulbs.
CLOUDS = json.loads((ROOT / "data" / "clouds.json").read_text())
# Skyspace: the pairs of sky and room of data/skyspace.json, shared with the lamp bulbs.
SKYSPACE = json.loads((ROOT / "data" / "skyspace.json").read_text())

# Soft knots: the stops of data/knots.json, shared with every light in both rooms.
KNOTS = json.loads((ROOT / "data" / "knots.json").read_text())
KNOT_FIELD = (ROOT / "tools" / "knots_field.glsl").read_text()

INK = {
    "dark": {"ink": "#1b1a24", "muted": "rgb(27 26 36 / .62)", "shadow": "0 1px 18px rgb(255 255 255 / .35)",
             "shade": "linear-gradient(0deg,rgb(255 255 255 / .22) 0,transparent 32%)"},
    "light": {"ink": "#f6f4fb", "muted": "rgb(246 244 251 / .7)", "shadow": "0 2px 22px rgb(0 0 0 / .45)",
              "shade": "linear-gradient(0deg,rgb(4 4 10 / .45) 0,transparent 34%)"},
}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>{name}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<!-- Written by tools/glow_themes.py. Change it there, not here. -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={font_q}:wght@{weight}&display=swap">
{head}<link rel="stylesheet" href="frame.css">
<style>
:root{{--clock-font:"{font}",ui-sans-serif,system-ui,sans-serif;--clock-size:128px;--clock-weight:{weight};--clock-spacing:-.02em;
  --ui-font:"{font}",ui-sans-serif,system-ui,sans-serif;--ink:{ink};--muted:{muted};--accent:{ink};--shade:{shade}}}
.fr-stage{{background:#0b0a10}}
.fr-cards{{display:none}}
.fr-clock,.fr-date{{text-shadow:{shadow}}}
.fr-date{{font-size:24px;letter-spacing:.06em}}
.gw{{position:absolute;left:96px;bottom:80px;max-width:1080px;display:flex;flex-direction:column;gap:20px;
  color:var(--ink);font-family:var(--ui-font);text-shadow:{shadow}}}
.gw-story{{display:flex;flex-direction:column;gap:10px;transition:opacity .9s ease,transform .9s ease}}
.gw-story.out{{opacity:0;transform:translateY(16px)}}
.gw-src{{font-size:17px;letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}}
.gw-title{{font-size:42px;line-height:1.16;font-weight:{weight};display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.gw-wx,.gw-np{{font-size:22px;letter-spacing:.02em;color:var(--muted)}}
.gw-np:empty{{display:none}}
{style}</style></head><body>
<script src="frame.js" data-id="{id}" data-name="{name}" data-for-you="{for_you}"></script>
<script>
// {pitch}
const c = document.createElement('canvas');
c.width = 960; c.height = 540;
Frame.scene.append(c);
Frame.fps = {fps};
Frame.edgeMode = '{edge}';
{top}const s = Frame.gl(c, {shader});
const at = Number(new URLSearchParams(location.search).get('at') || 0);
{clock}

// The words: one story, the weather with the next four days, the song.
const box = document.createElement('div');
box.className = 'gw';
box.innerHTML = '<div class="gw-story"><div class="gw-src"></div><div class="gw-title"></div></div><div class="gw-wx"></div><div class="gw-np"></div>';
document.querySelector('.fr-overlay').append(box);
const story = box.querySelector('.gw-story'), src = box.querySelector('.gw-src'), title = box.querySelector('.gw-title');
let swap = null;
const tell = h => {{ src.textContent = [h.source, h.ago].filter(Boolean).join(' · '); title.textContent = h.title || ''; }};
Frame.onData((data, changed) => {{
  if (changed.has('headline') && data.headline) {{
    if (!title.textContent) tell(data.headline);
    else {{
      // The old story sinks away and the new one rises in its place.
      story.classList.add('out');
      clearTimeout(swap);
      swap = setTimeout(() => {{ tell(data.headline); story.classList.remove('out'); }}, 900);
    }}
  }}
  if (changed.has('weather')) {{
    const w = data.weather || {{}}, days = Frame.daysLine({{n: 4}});
    box.querySelector('.gw-wx').textContent = [w.temp != null ? Math.round(w.temp) + '° ' + (w.sky || '') : '', days].filter(Boolean).join('   ·   ');
  }}
  if (changed.has('music')) {{
    const m = data.music;
    box.querySelector('.gw-np').textContent = m && m.track ? '♪ ' + m.track + (m.artist ? ' · ' + m.artist : '') : '';
  }}
}});
{script}</script></body></html>
"""


def _v3(code: str) -> str:
    return "vec3(" + ",".join(f"{int(code[k:k + 2], 16) / 255:.3f}".rstrip("0").rstrip(".") or "0" for k in (0, 2, 4)) + ")"


def cloud_glsl() -> str:
    """The shader's part of data/clouds.json: row(), cl() and sky()."""
    rows = "".join(f"if(r=={r}){{sp={row['speed']};W={row['speed'] * row['loop']:.4f};ba={row['base']};bl={row['blur']};hz={row['haze']};}}"
                   for r, row in enumerate(CLOUDS["rows"]))
    clouds = "\n".join(f"if(r=={r}&&k=={k}){{g=vec4({c},{w},{tall},{r * 7 + k + 1}.);a={_v3(a)};b={_v3(b)};return;}}"
                       for r, row in enumerate(CLOUDS["rows"]) for k, (c, w, tall, a, b, *_) in enumerate(row["clouds"]))
    assert all(len(row["clouds"]) <= 4 for row in CLOUDS["rows"]) and len(CLOUDS["rows"]) == 3
    top, low = CLOUDS["sky"]
    return (f"void row(int r,out float sp,out float W,out float ba,out float bl,out float hz){{{rows}}}\n"
            f"void cl(int r,int k,out vec4 g,out vec3 a,out vec3 b){{g=vec4(0.);a=vec3(0.);b=a;\n{clouds}}}\n"
            f"vec3 sky(vec2 p){{float k=ss(.02,.9,p.y+(.5-p.x/AS)*.22);return mix({_v3(top)},{_v3(low)},k);}}")


def sky_glsl() -> str:
    """The shader's part of data/skyspace.json: CHANGE and sky()."""
    pairs = SKYSPACE["pairs"]
    skies = "".join(f"if(i<{k}.5)return {_v3(p['sky'])};" for k, p in enumerate(pairs[:-1]))
    return (f"const float CHANGE={SKYSPACE['change']}.;\n"
            f"vec3 sky(float i){{i=mod(i,{len(pairs)}.);{skies}return {_v3(pairs[-1]['sky'])};}}")


def knots_glsl() -> str:
    """The shader's part of data/knots.json (CHANGE, CROSS, LEAN, WAVE,
    EASE and ks(), the screen colour of each stop) and field() from
    tools/knots_field.glsl."""
    stops = KNOTS["stops"]
    each = "".join(f"if(i<{k}.5)return {_v3(st['screen'])};" for k, st in enumerate(stops[:-1]))
    num = lambda key: f"{float(KNOTS[key])!r}"
    return (f"const float CHANGE={KNOTS['change']}.,CROSS={num('cross')},LEAN={num('lean')},"
            f"WAVE={num('wave')},EASE={num('ease')};\n"
            f"vec3 ks(float i){{i=mod(i,{len(stops)}.);{each}return {_v3(stops[-1]['screen'])};}}\n" + KNOT_FIELD)


def knots_script() -> str:
    """The page's call to knots.js: the frame's shared shader code with
    field() in it, and the gradient's clock."""
    glsl = SHADERS["common"] + knots_glsl()
    assert "`" not in glsl
    return ("// The three knots, real 3D models over the gradient (tools/knots.js), lit in the\n"
            "// colour behind them, on the gradient's clock.\n"
            f"Knots.start(`{glsl}`, t => fixed ? (at + t) % 3600 : hour());\n")


SCRIPT["99-soft-knots"] = knots_script


def shader(name: str) -> str:
    row = SHADERS["shaders"][name]
    src = row["src"].replace("void main(){", "void scene(){", 1)
    if "\n#CLOUDS\n" in src:
        src = src.replace("\n#CLOUDS\n", "\n" + cloud_glsl() + "\n", 1)
    if "\n#SKYSPACE\n" in src:
        src = src.replace("\n#SKYSPACE\n", "\n" + sky_glsl() + "\n", 1)
    if "\n#KNOTS\n" in src:
        src = src.replace("\n#KNOTS\n", "\n" + knots_glsl() + "\n", 1)
    if "\n#BLOOM\n" in src:
        src = src.replace("\n#BLOOM\n", "\n" + BLOOM + "\n", 1)
    assert "void scene(){" in src, name
    body = SHADERS["common"] + src + "\nvoid main(){t=u_time;r=u_res;v=gl_FragCoord.xy/u_res;scene();}\n"
    assert "`" not in body
    return "`" + body + "`"


def entries() -> list[dict]:
    return [{"id": i, "name": n, "group": g, "family": f, "pitch": p, "lights": lights}
            for i, n, _, g, f, p, _, _, lights, _ in THEMES]


def write() -> list[Path]:
    out = []
    for k, (tid, name, sh, group, family, pitch, (font, weight), ink, lights, speed) in enumerate(THEMES):
        assert len(lights) == 5 and all(len(c) == 6 for c in lights), tid
        clock = HOUR_CLOCK if tid in HOUR else CLOCK.format(speed=speed, offset=37 * (k + 1))
        page = PAGE.format(id=tid, name=name, pitch=pitch, font=font, font_q=font.replace(" ", "+"),
                           weight=weight, shader=shader(sh), clock=clock,
                           edge=EDGE.get(tid, "edge"), for_you=FOR_YOU.get(tid, "right,mid right,top"), style=STYLE.get(tid, ""), head=HEAD.get(tid, ""), script=SCRIPT[tid]() if callable(SCRIPT.get(tid)) else SCRIPT.get(tid, ""), fps=60 if tid in FPS60 else 30,
                           top=f"Frame.edgeTop = {TOP[tid]};\n" if tid in TOP else "",
                           **INK[ink])
        assert LONG_DASH not in page, tid
        path = OUT / f"{tid}.html"
        path.write_text(page)
        out.append(path)
    return out


if __name__ == "__main__":
    for path in write():
        print(path.relative_to(ROOT))
    if "--entries" in sys.argv:
        print(json.dumps(entries(), indent=1))
