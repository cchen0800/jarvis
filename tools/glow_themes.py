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
lights a point with bloomTone() or bloomShade(). Puff flower (99) was the
first to use it. Since 2026-10-29 it is the reel recreated: shapes and a
colour rule fitted to every frame of Chris's recording ("no recreate it, i
want to do this for other type of abstract animations"), in
tools/puff_flower.glsl and tools/puff_flower.js. Its page (the dark words,
Fredoka, the clock of round dots) is BLOOM_HEAD, BLOOM_STYLE and DOT_CLOCK
below, so a new shape in the look takes the whole style in a line
(design/screensavers/README.md, "The Bloom look").

Chris, 2026-10-26, with a picture of a pale blue clay knot: "lets make
another theme like this with another chiller gradient in the background that
works the living room p3 lights", then from a wireframe, "three of these
exact knots, one in frame two that look too big for the frame" and "they are
all the same size". Then: "give it the color scheme of the flower but like
a darker one, make the background a smooth gradient that is moving and
synced up to all the lights for both rooms". Then, 2026-10-27: "make this
the same color and exact style of the rose ... i like this style and want to
make variations of the flower like this knot". Soft knots (99) is Puff
flower's look on three knots: its words and dot clock, and its ten colours
running along each tube. Then: "flip this ... like a night mode type of
thing", so its ground is a deep ink blue and its words are light, and "have
the knots kind of morph shape a little more ... bulging or twisting". The knots are real 3D models
(tools/knots.js, written into the page), so the living room PC can draw
them sharp. The lights in both rooms slide through six of the flower's
colours from the left lamp to the right one (data/knots.json,
homectl/themebeats.py). Then, 2026-10-30, once Puff flower was the reel
recreated: "I want the same exact type of animation". So the knots wear the
flower's new colour rule and its numbers, and a tube melts into itself where
it passes over (tools/knots.js, REEL). Then: "The shape of the knots needs
to move", so each knot opens and shuts with the flower's petals and turns
right round.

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
     "One puffy flower flips its petals over in waves as bands of colour run through them, recreated from the Eternal Bloom reel, and the time is a grid of dark dots.",
     ("Fredoka", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-soft-knots", "Soft knots", "Soft knots", "Super", "super / soft",
     "Three soft knots turn slowly on a night ground in Puff flower's colours, bulging and twisting as each colour pours along the tube, while every light in both rooms slides through the same colours from one lamp to the other.",
     ("Fredoka", 500), "light", ["e8183c", "f03c8c", "f0a020", "a0f014", "2a50ff"], 1.0),
    ("99-clay-clock", "Clay clock", "Clay clock", "Shapes", "shape / soft clock",
     "The time as big soft clay digits in Puff flower's colours, which melt, swell and turn into the next digit when the time changes, with the news, the weather and For you written flat on the screen.",
     ("Geist", 500), "light", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-soft-stack", "Soft stack", "Soft stack", "Shapes", "shape / soft stack",
     "A stack of eight fat soft square slabs in Puff flower's colours winds up as twists run up it, then unwinds from the top, with the time and the day set flat beside it in Under the sky's type.",
     ("Geist", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-petal-orb", "Petal orb", "Petal orb", "Shapes", "shape / soft orb",
     "A ball of fat soft petals in Puff flower's colours breathes open from the top down and closes again as it turns, with the time and the day set flat beside it in Under the sky's type.",
     ("Geist", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-soft-rings", "Soft rings", "Soft rings", "Shapes", "shape / soft rings",
     "Three fat soft rings in Puff flower's colours keep turning over one after another like a gyroscope, with the time at the top left and the story at the bottom right in Under the sky's type.",
     ("Geist", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-pinwheel", "Pinwheel", "Pinwheel", "Shapes", "shape / soft wheel",
     "A big pinwheel of fat soft blades in Puff flower's colours rises from the corner like a sun while each blade twists over in waves round the ring, with the time and the day set flat in Under the sky's type.",
     ("Geist", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
    ("99-soft-wreath", "Soft wreath", "Soft wreath", "Shapes", "shape / soft wreath",
     "A wreath of fat soft petals rolls inside out like a smoke ring in Puff flower's colours, with the time and the day along the foot in Under the sky's type.",
     ("Geist", 500), "dark", ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"], 1.0),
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
FPS60 = {"99-puff-flower", "99-soft-knots", "99-clay-clock", "99-soft-stack", "99-petal-orb", "99-soft-rings", "99-pinwheel", "99-soft-wreath"}
# A theme's own fonts, lines of style and script, after the shared ones.
# The Bloom look's page, which every shape in the look wears (Puff flower,
# Soft knots): dark words in Fredoka on the pale ground, and the time at the
# bottom right as a dense grid of round dots, all one size, like the Nothing
# phone's clock. Chris, 2026-10-26:
# "the side of the 8 should be 4 dots wide", "make font overall rounder",
# so the dots trace Comfortaa, a round font. The dots wear a slow, dark
# gradient of their own that rises (40 seconds a loop). The digits stay in
# the page with a clear fill: they keep the place, the TV's panel still
# reads them, and the home screen still copies their ink colour.
# Soft knots moves the story, the weather and the song to the top left, where
# the screen is calm. Its knots are drawn by tools/knots.js, written into the
# page, in a canvas over the ground. In the page, not a file beside it: the
# TVs' servers hand out only the theme files they know.
BLOOM_HEAD = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Comfortaa:wght@700&display=swap">\n'
BLOOM_STYLE = (
    ".fr-top{left:auto;top:auto;right:96px;bottom:80px;text-align:right}\n"
    ".fr-clock{justify-content:flex-end;position:relative}\n"
    ".fr-hm{font-family:Comfortaa,var(--clock-font);font-weight:700;font-size:150px;-webkit-text-fill-color:transparent;text-shadow:none}\n"
    ".dot-clock{position:absolute;pointer-events:none}\n")
HEAD = {"99-soft-knots": BLOOM_HEAD + "<script>\n" + (ROOT / "tools" / "knots.js").read_text() + "</script>\n",
        "99-puff-flower": BLOOM_HEAD}
STYLE = {"99-soft-knots": BLOOM_STYLE + (
    ".gw{top:80px;bottom:auto;max-width:640px;gap:14px}\n"
    ".gw-title{font-size:34px}\n"),
         # The story stops short of the flower's stem, which comes down the middle.
         "99-puff-flower": BLOOM_STYLE + ".gw{max-width:740px}\n"}
DOT_CLOCK = r"""
// The time as a grid of round dots. A dot stands wherever the digits cover
// most of its cell, so a stroke is about four dots across.
(() => {
  const PITCH = 4;    // stage pixels from one dot to the next
  const LOOP = 40;    // seconds for the gradient to go round once
  const INKS = window.DOT_INKS || ['#202b6b', '#28337f', '#202b6b', '#16152a', '#5e1430', '#3d0e22', '#16152a', '#202b6b'];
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
"""
# Puff flower's moving numbers: the shapes fitted to each frame of Chris's
# recording, and what turns one moment into the shader's shapes. Written by
# the fitting tools into tools/puff_flower.js (and the shader into
# tools/puff_flower.glsl); in the page, not beside it, since the TVs' servers
# hand out only the theme files they know.
SCRIPT = {"99-puff-flower": lambda: DOT_CLOCK + (ROOT / "tools" / "puff_flower.js").read_text()}
# Where "For you" may stand, for a theme whose subject is not in the middle:
# Puff flower's flower stands in the middle and its clock at the bottom
# right, so the panel waits at the top right. Soft knots has its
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

{words}{script}</script></body></html>
"""


# The words most themes wear: one story, the weather with the next four
# days, the song, in a box at the foot (.gw). A theme with words of its own
# names them in WORDS.
GW_WORDS = r"""// The words: one story, the weather with the next four days, the song.
const box = document.createElement('div');
box.className = 'gw';
box.innerHTML = '<div class="gw-story"><div class="gw-src"></div><div class="gw-title"></div></div><div class="gw-wx"></div><div class="gw-np"></div>';
document.querySelector('.fr-overlay').append(box);
const story = box.querySelector('.gw-story'), src = box.querySelector('.gw-src'), title = box.querySelector('.gw-title');
let swap = null;
const tell = h => { src.textContent = [h.source, h.ago].filter(Boolean).join(' · '); title.textContent = h.title || ''; };
Frame.onData((data, changed) => {
  if (changed.has('headline') && data.headline) {
    if (!title.textContent) tell(data.headline);
    else {
      // The old story sinks away and the new one rises in its place.
      story.classList.add('out');
      clearTimeout(swap);
      swap = setTimeout(() => { tell(data.headline); story.classList.remove('out'); }, 900);
    }
  }
  if (changed.has('weather')) {
    const w = data.weather || {}, days = Frame.daysLine({n: 4});
    box.querySelector('.gw-wx').textContent = [w.temp != null ? Math.round(w.temp) + '° ' + (w.sky || '') : '', days].filter(Boolean).join('   ·   ');
  }
  if (changed.has('music')) {
    const m = data.music;
    box.querySelector('.gw-np').textContent = m && m.track ? '♪ ' + m.track + (m.artist ? ' · ' + m.artist : '') : '';
  }
});
"""
WORDS: dict = {}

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


def knots_script() -> str:
    """The page's call to knots.js, on the hour's clock. The knots carry
    their own colour rule, the reel's (tools/knots.js), so they need none
    of the frame's shader code."""
    return ("// The three knots, real 3D models (tools/knots.js) in the reel's colours,\n"
            "// on the clock of the hour, as the lamps keep it.\n"
            "Knots.start(t => fixed ? (at + t) % 3600 : hour());\n")


# Soft knots is the night side of the look: its dots wear pale colours.
NIGHT_INKS = "window.DOT_INKS = ['#d9d6ff', '#c4ccff', '#e4dfff', '#ffd2e4', '#ffc4d8', '#fff0d0', '#e4dfff', '#d9d6ff'];\n"
SCRIPT["99-soft-knots"] = lambda: NIGHT_INKS + DOT_CLOCK + knots_script()


# Clay clock (99-clay-clock), Chris, 2026-10-27: "I want the time to be the
# main thing", in the Bloom look, and every word "in Geist ... all flat
# against the screen", with no boxes. The digits are tools/clay_clock.js,
# written into the page. The words are ours (CLAY_WORDS): the date at the
# top left, For you at the top right, the story in full at the bottom left,
# the weather with the coming days and the song at the bottom right. Each
# thing once. "For you" is drawn by the theme, flat, not by the TV in its
# box: data-for-you="own" tells the TV (tvos/standby.js) to send its lines
# here and keep its panel away.
# Chris, 2026-10-30: "Put the time on the left side and put stuff on the
# right side". The clay time stands at the left (CLAY_CLOCK) and every word
# is in one column at the right, on one left edge (COL_X, COL_W).
# Chris, 2026-10-31: "round the time with more stuff, you know, like news
# and a bigger expanded forecast". The weather goes round the time, on its
# left edge (LEFT, LEFT_W): now above it, the next days below it. The same
# day the next twelve hours went and the days shrank to five ("too much
# weather", "condense the weather more so it is not as long"). The column at
# the right is the date, For you, four stories and the song.
LEFT, LEFT_W = 96, 1028
COL_X, COL_W = 1200, 624
CLAY_STYLE = (
    f".fr-top{{left:{COL_X}px;top:72px}}\n"
    # The ground is one flat grey (Chris, 2026-10-30: "more of a flat color,
    # like grey almost black"), so no fade under the words: light words read
    # on it as they are.
    ".fr-shade{display:none}\n"
    # The page's own clock keeps its place over the clay one, with a clear
    # fill: the TV's home screen still reads its type and its ink. It sits
    # in .fr-top, so it reaches back left to the clay time.
    f".fr-clock{{position:absolute;left:{LEFT - COL_X}px;top:{372 - 72}px;font-family:var(--ui-font);font-size:230px;font-weight:700;"
    "letter-spacing:-.04em;line-height:1;-webkit-text-fill-color:transparent;text-shadow:none;pointer-events:none}\n"
    ".fr-ampm{display:none}\n"
    ".fr-date{margin:0;font-size:40px;font-weight:600;letter-spacing:-.02em;color:var(--ink);text-shadow:none}\n"
    ".fr-home .clay{display:none}\n"
    ".cc{color:var(--ink);font-family:var(--ui-font)}\n"
    ".cc-muted{color:var(--muted)}\n"
    ".cc-label{font-size:17px;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)}\n"
    ".cc .fr-ic{fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}\n"
    # Above the time: the weather now. The next twelve hours stood under it
    # for a day, then went (Chris, 2026-10-31: "too much weather").
    f".cc-sky{{position:absolute;left:{LEFT}px;top:72px;width:{LEFT_W}px}}\n"
    ".cc-now{display:flex;align-items:flex-end;gap:20px}\n"
    # The temperature now is the biggest word, and still well under the
    # time: a third of the digits' height (Chris, 2026-10-27: "I want the
    # time to be the main thing").
    ".cc-temp{font-size:72px;font-weight:600;letter-spacing:-.04em;line-height:.8}\n"
    ".cc-now-words{display:flex;flex-direction:column;gap:4px}\n"
    ".cc-sky-name{font-size:30px;font-weight:600;letter-spacing:-.02em;line-height:1}\n"
    ".cc-sky-sub{font-size:21px;color:var(--muted)}\n"
    # Below the time: the next five days, in narrow columns, so the row ends
    # well short of the column (Chris, 2026-10-31: "condense the weather more
    # so it is not as long"). Today's high and low are in the line above.
    # Each day's bar is its low to its high, on the days' own scale, in the
    # reel's blue to its pink.
    f".cc-week{{position:absolute;left:{LEFT}px;bottom:72px;display:grid;grid-template-columns:repeat(5,104px);column-gap:32px}}\n"
    ".cc-wd{display:flex;flex-direction:column;align-items:flex-start}\n"
    ".cc-wd-name{font-size:19px;color:var(--muted)}\n"
    ".cc-wd .fr-ic{width:32px;height:32px;margin-top:10px}\n"
    ".cc-wd-t{display:flex;align-items:baseline;gap:8px;margin-top:10px;font-size:27px;font-weight:600;letter-spacing:-.02em}\n"
    ".cc-wd-t .cc-muted{font-size:20px;font-weight:400}\n"
    ".cc-bar{position:relative;align-self:stretch;height:5px;margin-top:12px;border-radius:3px;background:rgb(246 244 251 / .12)}\n"
    ".cc-fill{position:absolute;top:0;bottom:0;border-radius:3px;background:linear-gradient(90deg,#3958f2,#fe7190)}\n"
    ".cc-rain{min-height:18px;margin-top:8px;font-size:16px;color:var(--muted)}\n"
    # The column: For you from just under the date, then the news, the song
    # at the foot. Groups are 48px apart, the lines in a group 24px or less.
    f".cc-col{{position:absolute;left:{COL_X}px;top:176px;bottom:72px;width:{COL_W}px;display:flex;flex-direction:column;gap:48px}}\n"
    ".cc-fy{display:flex;flex-direction:column;gap:16px}\n"
    ".cc-fy:not(.on),.cc-news:not(.on){display:none}\n"
    ".cc-fy-rows{display:flex;flex-direction:column;gap:20px}\n"
    ".cc-fy-row{display:flex;flex-direction:column;gap:4px}\n"
    ".cc-fy-title{font-size:27px;line-height:1.18;font-weight:600;letter-spacing:-.015em;text-wrap:pretty}\n"
    ".cc-fy-body{font-size:21px;line-height:1.28;color:var(--muted);text-wrap:pretty}\n"
    ".cc-news{display:flex;flex-direction:column;gap:16px;transition:opacity .9s ease,transform .9s ease}\n"
    ".cc-news.out{opacity:0;transform:translateY(16px)}\n"
    ".cc-stories{display:flex;flex-direction:column;gap:24px}\n"
    ".cc-story{display:flex;flex-direction:column;gap:8px}\n"
    ".cc-src{font-size:15px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}\n"
    ".cc-title{font-size:26px;line-height:1.22;font-weight:500;letter-spacing:-.015em;text-wrap:pretty}\n"
    ".cc-np{margin-top:auto;font-size:22px;color:var(--muted)}\n"
    ".cc-np:empty{display:none}\n")
CLAY_WORDS = r"""// The words, flat on the picture: the weather round the time (now above
// it, the next five days below), and at the right For you, the news and the song.
// The date is the frame's own.
const words = document.createElement('div'), el = Frame.el;
words.className = 'cc';
words.innerHTML = '<div class="cc-sky"><div class="cc-now"><div class="cc-temp"></div><div class="cc-now-words">'
  + '<div class="cc-sky-name"></div><div class="cc-sky-sub"></div></div></div></div>'
  + '<div class="cc-week"></div>'
  + '<div class="cc-col"><div class="cc-fy"><div class="cc-label">For you</div><div class="cc-fy-rows"></div></div>'
  + '<div class="cc-news"><div class="cc-label">News</div><div class="cc-stories"></div></div>'
  + '<div class="cc-np"></div></div>';
document.querySelector('.fr-overlay').append(words);
const $ = q => words.querySelector(q), news = $('.cc-news'), col = $('.cc-col');
// Four stories when they fit, each in full. A long For you or a long story
// can push the last ones past the song, so those stay out.
const fit = () => {
  const all = [...$('.cc-stories').children];
  for (const n of all) n.style.display = '';
  for (let k = all.length - 1; k > 0 && col.scrollHeight > col.clientHeight + 1; k--) all[k].style.display = 'none';
};
const tell = list => {
  $('.cc-stories').replaceChildren(...list.map(h => el('div', 'cc-story',
    el('div', 'cc-src', [h.source, h.ago].filter(Boolean).join(' · ')), el('div', 'cc-title', h.title))));
  fit();
};
let swap = null, lead = '';
Frame.onData((data, changed) => {
  if (changed.has('headlines') || changed.has('headline')) {
    // A TV from before 2026-10-31 sends one story only: then that one.
    const many = (data.headlines || []).filter(h => h && h.title);
    const list = (many.length ? many : [data.headline]).filter(h => h && h.title).slice(0, 4);
    news.classList.toggle('on', list.length > 0);
    const top = list.length ? list[0].title : '';
    if (!lead || top === lead) tell(list);
    else {
      // The list turns: it sinks away and comes back one story on.
      news.classList.add('out');
      clearTimeout(swap);
      swap = setTimeout(() => { tell(list); news.classList.remove('out'); }, 900);
    }
    lead = top;
  }
  if (changed.has('weather')) {
    const w = data.weather || {}, num = Number.isFinite;
    $('.cc-temp').textContent = num(w.temp) ? Math.round(w.temp) + '°' : '';
    $('.cc-sky-name').textContent = w.sky || '';
    $('.cc-sky-sub').textContent = [w.where, num(w.high) ? 'High ' + Math.round(w.high) + '°' : '',
      num(w.low) ? 'Low ' + Math.round(w.low) + '°' : ''].filter(Boolean).join(' · ');
    const week = Frame.days(5);
    const lo = Math.min(...week.map(d => d.low)), span = Math.max(1, Math.max(...week.map(d => d.high)) - lo);
    $('.cc-week').replaceChildren(...week.map(d => {
      // The fill shows its own slice of one blue to pink line across the days.
      const a = (d.low - lo) / span * 100, b = Math.max(4, (d.high - d.low) / span * 100), fill = el('div', 'cc-fill');
      Object.assign(fill.style, {left: a + '%', width: b + '%', backgroundSize: 10000 / b + '% 100%',
        backgroundPosition: (b >= 100 ? 0 : a / (100 - b) * 100) + '% 0'});
      return el('div', 'cc-wd', el('div', 'cc-wd-name', d.name), Frame.dayIcon(d.kind, d.night),
        el('div', 'cc-wd-t', d.high + '°', el('span', 'cc-muted', d.low + '°')), el('div', 'cc-bar', fill),
        el('div', 'cc-rain', d.rain >= 20 ? d.rain + '% rain' : ''));
    }));
  }
  if (changed.has('music')) {
    const m = data.music;
    $('.cc-np').textContent = m && m.track ? '♪ ' + m.track + (m.artist ? ' · ' + m.artist : '') : '';
    fit();
  }
  if (changed.has('forYou')) {
    const list = (data.forYou || []).slice(0, 3);
    $('.cc-fy').classList.toggle('on', list.length > 0);
    $('.cc-fy-rows').replaceChildren(...list.map(x => {
      const row = el('div', 'cc-fy-row', el('div', 'cc-fy-title', x.title));
      if (x.body) row.append(el('div', 'cc-fy-body', x.body));
      return row;
    }));
    fit();
  }
});
"""
WORDS["99-clay-clock"] = CLAY_WORDS
STYLE["99-clay-clock"] = CLAY_STYLE
HEAD["99-clay-clock"] = "<script>\n" + (ROOT / "tools" / "clay_clock.js").read_text() + "</script>\n"
FOR_YOU["99-clay-clock"] = "own"
CLAY_CLOCK = r"""
// The time in clay (tools/clay_clock.js): hours, minutes and seconds, the
// biggest thing on the screen, so a digit changes every second. Chris,
// 2026-10-27: he picked full size seconds ("b"), then "make the seconds a
// little smaller, I like that earlier", so they are seven tenths of the
// height and stand on the same floor. Stage pixels: the stage is 1920x1080.
// ?time=10:42:57 starts the clock at that time, for a picture or a clip.
(() => {
  const q = new URLSearchParams(location.search), set = (q.get('time') || '').match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
  const born = Date.now();
  const skew = set ? (() => { const d = new Date(born); d.setHours(+set[1], +set[2], +(set[3] || 0), 0); return d.getTime() - born; })() : 0;
  const frozen = Frame.still !== null;
  const now = t => new Date(frozen ? born + skew + t * 1000 : Date.now() + skew);
  // The digits stand close and overlap, like joined handwriting; each one
  // lies a little in front of the one before (z). The time stands at the
  // left, from LEFT, the words in a column at the right (Chris,
  // 2026-10-30: "Put the time on the left side and put stuff on the right
  // side"), so it is under two thirds of its old size (430 and 300): the
  // widest time, 11:00:00, then ends 70px or so short of the column.
  const BIG = 264, SMALL = 185;          // a digit's height, with its tube
  const TALL = Clay.TALL;                // that height, in the digits' own units
  const ADV = BIG / TALL * .8, COLON = BIG / TALL * .42, SADV = SMALL / TALL * .8, SCOLON = SMALL / TALL * .42;
  const LEFT = 96, x0 = LEFT, y = 487;    // halfway between the weather now and the days
  const sy = y + (BIG - SMALL) / 2, sx = x0 + 4 * ADV + COLON + SCOLON;
  const at = k => x0 + ADV * k + ADV / 2 + (k >= 2 ? COLON : 0);
  const colon = (x, cy, gap, size, z, hue) => [
    {kind: 'dot', x: x + gap * .16, y: cy - gap, z, size, hue},
    {kind: 'dot', x: x - gap * .16, y: cy + gap, z, size, hue: hue + .04}];
  const slots = [
    {kind: 'digit', x: at(0), y, z: 0, size: BIG, hue: 0, ms: 1300},
    {kind: 'digit', x: at(1), y, z: .15, size: BIG, hue: .34, ms: 1300},
    ...colon(x0 + 2 * ADV + COLON / 2, y, 70, BIG * .95, .22, .6),
    {kind: 'digit', x: at(2), y, z: .3, size: BIG, hue: .9, ms: 1300},
    {kind: 'digit', x: at(3), y, z: .45, size: BIG, hue: .24, ms: 1300},
    ...colon(sx - SCOLON / 2, sy, 49, SMALL * .95, .52, .7),
    {kind: 'digit', x: sx + SADV / 2, y: sy, z: .6, size: SMALL, hue: .55, ms: 1100},
    {kind: 'digit', x: sx + SADV * 1.5, y: sy, z: .75, size: SMALL, hue: .88, ms: 800},
  ];
  const text = d => {
    const h = d.getHours() % 12 || 12, m = String(d.getMinutes()).padStart(2, '0'), s = String(d.getSeconds()).padStart(2, '0');
    return [h >= 10 ? '1' : '', String(h % 10), m[0], m[1], s[0], s[1]];
  };
  // With one hour digit the clock moves left, so it starts where a 1 does.
  // Not a whole digit: a 1 is narrow and most digits reach further left
  // (measured 2026-10-30, 2 to 9 at a whole digit came out 7 to 49px left of
  // the 1), so .86 of one puts the middle of them on the 1's edge.
  const shift = d => (d.getHours() % 12 || 12) < 10 ? -.86 * ADV : 0;
  const clay = Clay.start(`#GLSL`, {slots, text, shift, keep: q.has('keep')});
  window.clayClock = {clay, now};
  Frame.loop(t => clay.draw(t, now(t)));
})();
"""
SCRIPT["99-clay-clock"] = lambda: CLAY_CLOCK.replace("#GLSL", SHADERS["common"] + BLOOM)


# The soft shapes (2026-11-05), Chris: "design a few really beautiful shapes
# that match the shape we have for the current flower? the rotating moving
# one ... more abstract shapes", and of the words: "I want a very
# minimalistic dashboard type of view ... I like that the under the sky
# theme the best. Like do stuff like that ... a constant font that looks
# really artistic". Each shape is tools/soft_shapes.js, written into the
# page: real 3D parts in Puff flower's own colour rule. The words are Under
# the sky's poster type (75), all Geist, one ink and flat on the ground: the
# time as the title, the weather as a sentence under it, the story as the
# paragraph with its source under it, a short rule, the day of the month
# beside the month and the weekday; then the high, the low and the place
# over the next five days, For you after a hanging quote mark, and the song.
# The theme writes For you itself (data-for-you="own").
# A poster designer judged two rounds (2026-11-05). From that: one tight
# block, as Under the sky's, the second column starting just after "am"
# and level with the top of the time; the source under its story; one
# scale of sizes, 188 for the time, 64 for the weather's sentence, 44 for
# the day of the month, 32 for the story and 26 for the rest, big enough
# to read from the couch; the small lines (the place, the source, the
# weekday, the artist, For you's second line) in a softer ink; 24px inside
# a group and 48px between groups; the days on a fixed 76px step; the
# story's lines balanced, so no word is left alone; no weekday in Japanese
# (Geist has none, and it said the weekday twice); the quote mark hangs
# beside For you's first line; 120px from every edge.
# Three layouts of the same parts: "col" is Under the sky's block beside
# the shape; "diag" puts the time and the weather at the top left and the
# story, For you and the song at the bottom right, round a shape in the
# middle; "band" is two rows along the bottom under it.
SHAPES = {
    # id: (scene, where it stands, layout, where the words stand, ink). All
    # five stand on the flower's ground in the flower's ink (Chris,
    # 2026-11-05: "look at the most recent flower").
    "99-soft-stack": ("stack", "{x: .9, y: .02, size: .98}", "col", "left:120px;top:236px", "#1b1a24"),
    "99-petal-orb": ("orb", "{x: -1.02, y: -.07, size: .7}", "col", "left:840px;top:236px", "#1b1a24"),
    "99-soft-rings": ("rings", "{x: -.04, y: .02, size: .6}", "diag", "left:120px;right:120px;top:120px;bottom:120px", "#1b1a24"),
    "99-pinwheel": ("pinwheel", "{x: 1.32, y: -.6, size: 1.1}", "col", "left:120px;top:120px", "#1b1a24"),
    "99-soft-wreath": ("wreath", "{x: 0, y: .42, size: .74}", "band", "left:120px;right:120px;bottom:120px", "#1b1a24"),
}
# The shapes in the background of each (Chris, 2026-11-05: "I want more
# shapes in the background"): [x, y, depth, pixels across, mesh,
# proportions] (tools/soft_shapes.js, withBack). Each sits clear of the
# words, with 40px or more between, and clear of the main shape, on a
# 1920x1080 screen. They are smaller copies of the theme's own parts,
# made plumper than the parts themselves (a thin part seen edge on reads
# as a sliver).
SHAPE_BACK = {
    "99-soft-stack": [[1130, 120, -1.4, 160, "slab", 1, 2.4, 1], [1820, 150, -2.0, 140, "slab", 1, 2.4, 1],
                      [1835, 640, -1.6, 150, "slab", 1, 2.4, 1], [1480, 985, -1.2, 190, "slab", 1, 2.4, 1],
                      [1120, 1000, -2.0, 110, "ball", 1, 0.7, 0.8], [560, 1015, -1.8, 100, "slab", 1, 2.4, 1],
                      [790, 125, -2.2, 90, "ball", 1, 0.8, 0.9]],
    "99-petal-orb": [[170, 140, -1.5, 150, "petal", 1, 0.6, 0.85], [600, 150, -2.0, 125, "petal", 1, 0.6, 0.85],
                     [760, 990, -1.3, 130, "petal", 1, 0.6, 0.85], [140, 975, -1.9, 125, "petal", 1, 0.6, 0.85],
                     [1500, 1010, -2.1, 100, "petal", 1, 0.6, 0.85], [1250, 115, -1.7, 110, "petal", 1, 0.6, 0.85],
                     [760, 300, -2.2, 90, "petal", 1, 0.6, 0.85]],
    "99-soft-rings": [[1600, 190, -1.6, 210, "ring2"], [1300, 120, -2.1, 125, "ring2"],
                      [300, 880, -1.4, 200, "ring2"], [640, 1000, -2.0, 125, "ring2"],
                      [1150, 965, -1.7, 150, "ring2"], [590, 150, -2.2, 100, "ring2"], [1820, 340, -1.9, 110, "ring2"]],
    "99-pinwheel": [[1420, 150, -1.5, 190, "blade", 1, 0.45, 0.6], [1790, 240, -2.0, 150, "blade", 1, 0.45, 0.6],
                    [1150, 330, -1.8, 125, "blade", 1, 0.45, 0.6], [300, 955, -1.4, 190, "blade", 1, 0.45, 0.6],
                    [720, 990, -2.0, 140, "blade", 1, 0.45, 0.6], [1060, 935, -1.7, 110, "blade", 1, 0.45, 0.6],
                    [1200, 120, -2.2, 90, "blade", 1, 0.45, 0.6]],
    "99-soft-wreath": [[260, 190, -1.4, 175, "petal", 1, 0.5, 0.5], [470, 430, -2.0, 125, "petal", 1, 0.5, 0.5],
                       [1530, 170, -1.7, 160, "petal", 1, 0.5, 0.5], [1730, 420, -1.3, 150, "petal", 1, 0.5, 0.5],
                       [130, 470, -2.2, 100, "petal", 1, 0.55, 0.55], [1850, 110, -2.1, 100, "petal", 1, 0.55, 0.55],
                       [1380, 470, -2.2, 90, "petal", 1, 0.55, 0.55]],
}
SHAPE_STYLE = (
    ".fr-top{display:none}\n"
    ".fr-shade{display:none}\n"
    ".sw{position:absolute;display:grid;color:var(--ink);font-family:\"Geist\",\"Helvetica Neue\",Arial,sans-serif;"
    "font-size:26px;line-height:1.26;font-weight:450;text-shadow:none;font-variant-numeric:tabular-nums}\n"
    ".sw b{font-weight:700}\n"
    ".sw-soft{color:var(--soft)}\n"
    # The title of the poster: the time, then the weather said as a sentence.
    ".sw .fr-clock{font-family:inherit;font-size:188px;font-weight:700;letter-spacing:-.06em;line-height:.84;"
    "color:var(--ink);margin-left:-10px;white-space:nowrap;text-shadow:none;gap:0}\n"
    ".sw .fr-ampm{font-family:inherit;font-size:32px;font-weight:700;letter-spacing:-.02em;text-transform:lowercase;color:var(--ink);margin-left:14px}\n"
    ".sw-say{font-size:64px;font-weight:700;letter-spacing:-.05em;line-height:1;margin-top:18px;white-space:nowrap}\n"
    # The paragraph: the story in full, its lines balanced, and where it is from.
    ".sw-story{width:500px;font-size:32px;line-height:1.24;font-weight:450;letter-spacing:-.01em;text-wrap:balance;"
    "display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}\n"
    ".sw-from{margin-top:24px}\n"
    ".sw-rule{width:150px;border-top:2px solid var(--ink)}\n"
    ".sw-date{display:flex;align-items:center;gap:16px;white-space:nowrap}\n"
    ".sw-date .n{font-size:44px;font-weight:700;letter-spacing:-.04em;line-height:.8}\n"
    # The weather's notes: the high, the low and the place, over the next five
    # days, a day's name over its high.
    ".sw-note{display:flex;flex-direction:column;gap:24px}\n"
    ".sw-hl{display:flex;gap:22px}\n"
    ".sw-days{display:grid;grid-template-columns:repeat(5,76px)}\n"
    ".sw-days b{display:block}\n"
    # For you, with its quote mark hung in the margin beside the first line.
    ".sw-fy{position:relative;display:flex;flex-direction:column;gap:24px}\n"
    ".sw-fy::before{content:\"\\201C\";position:absolute;left:-38px;top:-12px;font-size:64px;font-weight:700;line-height:1}\n"
    ".sw-fy[hidden],.sw-song[hidden],.sw-days[hidden]{display:none}\n"
    ".sw-song div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n"
    ".sw-a,.sw-b,.sw-c,.sw-d,.sw-e,.sw-f,.sw-g{display:flex;flex-direction:column}\n"
    # col: Under the sky's block, beside the shape. The second column starts
    # just after "am" and its first line stands level with the time's top.
    ".sw-col{grid-template-columns:560px 400px;grid-template-areas:'a c' 'b c'}\n"
    ".sw-col .sw-a{grid-area:a}.sw-col .sw-b{grid-area:b;margin-top:56px}.sw-col .sw-c{grid-area:c;padding-top:14px}\n"
    ".sw-col .sw-story{height:160px}.sw-col .sw-rule,.sw-col .sw-date{margin-top:40px}\n"
    ".sw-col .sw-fy{margin-top:48px;max-width:400px}.sw-col .sw-song{margin-top:auto}\n"
    # diag: the time and all the weather at the top left; the story, For
    # you and the song at the bottom right; the other corners empty.
    ".sw-diag .sw-a,.sw-diag .sw-d{position:absolute}\n"
    ".sw-diag .sw-a{left:0;top:0}.sw-diag .sw-d{right:0;bottom:0;width:440px}\n"
    ".sw-diag .sw-date{margin-top:40px}.sw-diag .sw-note{margin-top:40px}\n"
    ".sw-diag .sw-story{width:440px}.sw-diag .sw-fy{margin-top:48px}.sw-diag .sw-song{margin-top:48px}\n"
    # band: two rows along the bottom under the shape. The first: the time
    # and the weather's sentence, the story, For you. Under it, on one line,
    # the rest of the weather under the sentence, the day under the story,
    # the song under For you.
    ".sw-band{grid-template-columns:660px 560px 1fr;grid-template-areas:'a b c' 'e f g';align-items:start;row-gap:48px}\n"
    ".sw-band .sw-a{grid-area:a}.sw-band .sw-b{grid-area:b;padding-top:14px}.sw-band .sw-c{grid-area:c;padding-top:14px}\n"
    ".sw-band .sw-e{grid-area:e}.sw-band .sw-f{grid-area:f}.sw-band .sw-g{grid-area:g}\n"
    ".sw-band .sw-note{flex-direction:row;gap:40px}.sw-band .sw-hl{white-space:nowrap}.sw-band .sw-days{grid-template-columns:repeat(5,70px)}\n")
SHAPE_WORDS = r"""// The words, flat on the ground in Under the sky's poster type. The time
// is the frame's own clock, moved in. LAYOUT says which parts go in which
// group: a (the title), b (the story and the day), c and d (the notes).
const el = Frame.el;
const time = el('div', 'sw-time', Frame.overlay.querySelector('.fr-clock'));
const say = el('div', 'sw-say'), story = el('div', 'sw-story'), from = el('div', 'sw-from sw-soft');
const day = el('span', 'n'), month = el('span'), weekday = el('div', 'sw-soft');
const date = el('div', 'sw-date', day, month), rule = el('div', 'sw-rule');
const now = el('div'), days = el('div', 'sw-days'), note = el('div', 'sw-note', now, days);
const fy = el('div', 'sw-fy'), song = el('div', 'sw-song');
song.hidden = fy.hidden = true;
const PART = {time, say, story, from, rule, date, note, fy, song};
const GROUPS = {
  col: {a: 'time say', b: 'story from rule date', c: 'note fy song'},
  diag: {a: 'time say date note', d: 'story from fy song'},
  band: {a: 'time say', b: 'story from', c: 'fy', e: 'note', f: 'date', g: 'song'},
}[LAYOUT];
const words = el('div', 'sw sw-' + LAYOUT, ...Object.entries(GROUPS).map(([g, names]) =>
  el('div', 'sw-' + g, ...names.split(' ').map(n => PART[n]))));
words.style.cssText = PLACE;
Frame.overlay.append(words);

const lines = (...rows) => rows.filter(Boolean).map(r => el('div', '', r));
// The weather's sentence stays on one line: a long sky is set smaller.
const fitSay = () => {
  say.style.fontSize = '';
  const room = say.parentElement.clientWidth || 600;
  for (let px = 64; px > 36 && say.scrollWidth > room; px -= 4) say.style.fontSize = px + 'px';
};
Frame.onMinute(d => {
  day.textContent = d.getDate();
  weekday.textContent = '( ' + d.toLocaleDateString('en-US', {weekday: 'long'}).toLowerCase() + ' )';
  month.replaceChildren(el('div', '', d.toLocaleDateString('en-US', {month: 'long'}) + ", '" + String(d.getFullYear()).slice(2)), weekday);
});
Frame.onData((d, changed) => {
  if (changed.has('weather')) {
    const w = d.weather, num = Number.isFinite;
    say.textContent = w && num(w.temp) ? String(w.sky || '').toLowerCase() + ', ' + Math.round(w.temp) + '\u00b0.' : '';
    fitSay();
    const hl = el('div', 'sw-hl', ...[num(w && w.high) ? 'High ' + Math.round(w.high) + '\u00b0' : '',
      num(w && w.low) ? 'Low ' + Math.round(w.low) + '\u00b0' : ''].filter(Boolean).map(x => el('span', '', x)));
    now.replaceChildren(...(w ? [hl, ...(w.where ? [el('div', 'sw-soft', w.where)] : [])] : []));
    // The next five days: a day's name over its high. No forecast yet, no days.
    const next = w ? Frame.days(5) : [];
    days.hidden = !next.length;
    days.replaceChildren(...next.map(x => el('div', '', x.name.toLowerCase(), el('b', '', x.high + '\u00b0'))));
  }
  if (changed.has('music')) {
    const m = d.music;
    song.hidden = !(m && m.track);
    song.replaceChildren(...(song.hidden ? [] : [el('div', '', el('b', '', m.track)), el('div', 'sw-soft', m.artist || '')]));
  }
  if (changed.has('forYou')) {
    const list = (d.forYou || []).filter(x => x && x.title).slice(0, 3);
    fy.hidden = !list.length;
    fy.replaceChildren(...list.map(x => el('div', '', el('b', '', x.title), ...(x.body ? [el('div', 'sw-soft', x.body)] : []))));
  }
  if (changed.has('headline')) {
    const h = d.headline;
    story.textContent = h && h.title || '';
    from.replaceChildren(...(h && h.title ? lines(h.source, h.ago) : []));
    if (story.animate && !changed.has('weather'))
      story.animate([{opacity: 0}, {opacity: 1}], {duration: 700, easing: 'ease-out'});
  }
});
document.fonts.ready.then(fitSay);
"""
for tid, (scene, at, layout, place, ink) in SHAPES.items():
    WORDS[tid] = f"const LAYOUT = '{layout}', PLACE = '{place}';\n" + SHAPE_WORDS
    # The small lines: the same ink, a little softer.
    soft = "rgb(" + " ".join(str(int(ink[k:k + 2], 16)) for k in (1, 3, 5)) + " / .74)"
    STYLE[tid] = f":root{{--ink:{ink};--muted:{soft};--soft:{soft}}}\n" + SHAPE_STYLE
    HEAD[tid] = "<script>\n" + (ROOT / "tools" / "soft_shapes.js").read_text() + "</script>\n"
    FOR_YOU[tid] = "own"
    at = at[:-1] + ", back: " + json.dumps(SHAPE_BACK[tid]) + "}"
    SCRIPT[tid] = (f"\n// The shape (tools/soft_shapes.js), in a canvas of its own over the ground.\n"
                   f"SoftShapes.start(Object.assign(SoftShapes.scenes.{scene}({at}), {{}}));\n")

def shader(name: str) -> str:
    row = SHADERS["shaders"][name]
    # A long shader lives in a file of its own in tools/, named by "file".
    src = (ROOT / "tools" / row["file"]).read_text() if "file" in row else row["src"]
    src = src.replace("void main(){", "void scene(){", 1)
    if "\n#CLOUDS\n" in src:
        src = src.replace("\n#CLOUDS\n", "\n" + cloud_glsl() + "\n", 1)
    if "\n#SKYSPACE\n" in src:
        src = src.replace("\n#SKYSPACE\n", "\n" + sky_glsl() + "\n", 1)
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
                           edge=EDGE.get(tid, "edge"), for_you=FOR_YOU.get(tid, "right,mid right,top"), style=STYLE.get(tid, ""), head=HEAD.get(tid, ""), words=WORDS.get(tid, GW_WORDS), script=SCRIPT[tid]() if callable(SCRIPT.get(tid)) else SCRIPT.get(tid, ""), fps=60 if tid in FPS60 else 30,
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
