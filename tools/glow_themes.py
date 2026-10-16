#!/usr/bin/env python3
"""Write the gradient and shape themes (51 to 63) from one template.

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

    python3 tools/glow_themes.py            write the thirteen pages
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
]

# Where the strip behind the TV looks for its colours (design/screensavers/
# frame.js, Frame.edgeMode), as in the preview he picked from: the edge of
# the picture for most, the pill itself for Light pill, and the brightest
# beam on the way in for Laser fan, whose edges are black.
EDGE = {"55-light-pill": "centre", "59-laser-fan": "glow"}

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
<link rel="stylesheet" href="frame.css">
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
</style></head><body>
<script src="frame.js" data-id="{id}" data-name="{name}" data-for-you="right,mid right,top"></script>
<script>
// {pitch}
const c = document.createElement('canvas');
c.width = 960; c.height = 540;
Frame.scene.append(c);
Frame.fps = 30;
Frame.edgeMode = '{edge}';
const s = Frame.gl(c, {shader});
const at = Number(new URLSearchParams(location.search).get('at') || 0);
Frame.loop(t => s.draw(t * {speed} + {offset} + at));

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
</script></body></html>
"""


def shader(name: str) -> str:
    row = SHADERS["shaders"][name]
    src = row["src"].replace("void main(){", "void scene(){", 1)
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
        page = PAGE.format(id=tid, name=name, pitch=pitch, font=font, font_q=font.replace(" ", "+"),
                           weight=weight, shader=shader(sh), speed=speed, offset=37 * (k + 1),
                           edge=EDGE.get(tid, "edge"),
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
