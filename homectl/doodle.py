"""Freehand doodles: Jarvis's own hand, and the one markup a model writes.

Chris, 2026-09-08: "Bring back doodling. I like the doodling ... it kinda
looked a little too robotic. I kinda want something more actually elegant
and cool in the doodling."

So the doodle is back, and the reason it looked robotic is fixed on the
other side of the wire. This module emits clean geometry: exact circles,
exact spirals, exact straight lines. `ui/src/doodle.js` is what makes it
look like a hand held the pen -- the tremor, the taper, the pressure, the
pacing between strokes. That split is the same rule the card deck and the
shapes follow: **the server supplies data, the page owns every frame.** A
hand written into the path data would be one fixed hand, drawn identically
every time; a hand written into the renderer is different on every stroke
and costs the model nothing.

A doodle rides the mark layer (`stage.mark`), so it draws over whatever is
showing and the screen underneath never changes.

The model writes SVG path data (`M10 10 C40 5 60 5 90 10`) in a 100 by 100
square. Path data is the whole reason this module exists: it is text the
page hands to a geometry parser, so the only characters allowed out of here
are the ones path data is made of. No angle brackets, no quotes, no `url(`,
no letters outside the command set. A stroke that breaks the grammar is
dropped, not repaired; a doodle with nothing drawable left is refused.

The idle screen draws from here too (`compose`), with no model at all: a
seeded pick from a set of hand-doodle recipes. That is what killed the old
version -- until 2026-09-02 the deep brain wrote a hundred strokes by hand
every ten minutes, 20 to 85 seconds a time, and one typo cost the picture.
A recipe is on the screen inside a second and costs nothing.

Every doodle carries a `because`. When Chris asks "what are you doing?",
the room reads that line back rather than letting the model explain itself
after the fact (README: report what happened, not what was intended).
"""
from __future__ import annotations

import math
import random
import re
import time

from . import style, tabler

# Named after the ink the page keeps; the page maps names to colour, so a
# theme change needs no server change and the log stays readable. `chalk`
# is the OS cream (--ink), the marker the mark layer already uses.
PALETTE = ("chalk", "ink", "coral", "azure", "peri", "flame", "blush", "moss")
DEFAULT_COLOR = "chalk"
# Which two of them go on a page together. Chalk leads in half of these
# because a doodle drawn in two loud colours reads as a chart.
PAIRS = (("chalk", "azure"), ("chalk", "coral"), ("chalk", "flame"),
         ("chalk", "moss"), ("chalk", "peri"), ("chalk", "ink"),
         ("azure", "chalk"), ("azure", "peri"), ("azure", "moss"),
         ("coral", "flame"), ("coral", "chalk"), ("peri", "blush"),
         ("peri", "chalk"), ("moss", "chalk"), ("flame", "chalk"),
         ("blush", "peri"), ("ink", "azure"), ("ink", "chalk"))

# Where the drawing sits, matching homectl/shape.py exactly so one word means
# one thing across both hands. `center` is the doodle's default because a
# doodle is small and detailed: a cat in the bottom fifth of a television is
# a smudge. The deck dims under it, the same as it does under a shape.
PLACES = ("center", "bottom", "bottom-right", "bottom-left", "top-right", "top-left")
DEFAULT_PLACE = "center"

# How steady the hand is. `loose` is a doodle; `steady` is for a thing whose
# shape carries meaning, a chart axis or an arrow, where a drunk line reads
# as a mistake rather than as character. The page owns both numbers.
HANDS = ("loose", "steady")
DEFAULT_HAND = "loose"

MAX_STROKES = 120                # a drawing with layers, not a render
MAX_ICONS = 8                    # a scene, not a sticker sheet
MIN_ICON, MAX_ICON = 6.0, 100.0  # how big one may be drawn, in path units
MAX_PATH_CHARS = 1600            # a long curve, not a whole picture in one d
MAX_TOTAL_CHARS = 24000          # and not a whole picture in a hundred either
MAX_SUBJECT = 80
MAX_BECAUSE = 160
DEFAULT_HOLD = 20                # a drawing this careful earns a longer look
MAX_HOLD = 600                   # the idle hand holds until the next one
DEFAULT_WIDTH = 5                # tenths of a path unit, as the model thinks
MAX_WIDTH = 14

# Path data and only path data: command letters, numbers, separators.
_PATH = re.compile(r"^[MmZzLlHhVvCcSsQqTtAa0-9,.\s+\-eE]+$")


def _stroke(raw) -> dict | None:
    """One stroke in, normalised, or None when it cannot be drawn safely."""
    if isinstance(raw, str):
        raw = {"d": raw}
    if not isinstance(raw, dict):
        return None
    d = " ".join(str(raw.get("d") or "").split())
    if not d or len(d) > MAX_PATH_CHARS or not _PATH.match(d):
        return None
    if d[0] not in "Mm" or not re.search(r"\d", d):
        return None                     # a path starts by moving somewhere
    color = str(raw.get("color") or DEFAULT_COLOR).strip().lower()
    if color not in PALETTE:
        color = DEFAULT_COLOR
    try:
        width = float(raw.get("width") or DEFAULT_WIDTH)
    except (TypeError, ValueError):
        width = DEFAULT_WIDTH
    out = {"d": d, "color": color,
           "width": round(max(0.5, min(MAX_WIDTH, width)), 1)}
    # A fill turns an outline into a shape, which is most of the distance
    # between a stick figure and a drawing. Only palette colours, and the
    # keys ride along only when asked for, so a plain sketch stays small.
    fill = str(raw.get("fill") or "").strip().lower()
    if fill in PALETTE:
        out["fill"] = fill
        try:
            opacity = float(raw.get("opacity", 0.5))
        except (TypeError, ValueError):
            opacity = 0.5
        out["opacity"] = round(max(0.05, min(1.0, opacity)), 2)
    # A stroke can be quieter than the rest without being a fill: the guide
    # line under a sketch, the far ridge behind the near one. Depth is what
    # separates a drawing from a diagram.
    try:
        alpha = float(raw.get("alpha", 1.0))
    except (TypeError, ValueError):
        alpha = 1.0
    if alpha < 0.995:
        out["alpha"] = round(max(0.05, min(1.0, alpha)), 2)
    return out


def _icon(raw: dict) -> tuple[list[dict], str | None]:
    """A named thing, placed. Returns its strokes and the icon actually used.

    A stroke can BE an icon instead of carrying path data:

        {"icon": "rocket", "x": 62, "y": 34, "size": 30, "color": "coral"}

    One list, so the order a scene is drawn in is the order it was written
    in, and the page never learns that an icon set exists: by the time this
    returns it is path data like anything else (homectl/tabler.py).
    """
    name = tabler.find(str(raw.get("icon") or ""))
    if not name:
        return [], None
    def num(key, default, lo, hi):
        try:
            return max(lo, min(hi, float(raw.get(key, default))))
        except (TypeError, ValueError):
            return default
    paths = tabler.strokes(name, num("x", 50, 0, 100), num("y", 50, 0, 100),
                           num("size", 30, MIN_ICON, MAX_ICON))
    common = {k: raw[k] for k in ("color", "width", "alpha") if k in raw}
    out = [s for s in (_stroke(dict(common, d=d)) for d in paths) if s]
    return out, (name if out else None)


def _about(subject: str, drew: list[str]) -> str:
    """What the room says is on its own screen. The model's words when it
    wrote any, and otherwise the things actually drawn -- never the things
    asked for, because some of them will not have been found."""
    if subject:
        return f"a doodle of {subject}"
    seen = list(dict.fromkeys(n.replace("-", " ") for n in drew))[:4]
    if not seen:
        return "a doodle"
    # With articles. This line is read out loud when Chris asks what is on
    # the screen, and "a doodle of rocket and moon" is not a sentence.
    seen = [("an " if w[0] in "aeiou" else "a ") + w for w in seen]
    if len(seen) > 1:
        return "a doodle of " + ", ".join(seen[:-1]) + " and " + seen[-1]
    return f"a doodle of {seen[0]}"


def normalize(body: dict, now: float | None = None) -> dict:
    """A doodle as the mark layer will carry it.

    Raises ValueError when nothing drawable survives, so the caller can tell
    the model plainly instead of drawing a blank."""
    raw = body.get("strokes")
    if not isinstance(raw, list) or not raw:
        raise ValueError("a doodle needs a non-empty strokes list")
    strokes, budget = [], MAX_TOTAL_CHARS
    drew: list[str] = []
    missed: list[str] = []
    icons = 0
    for row in raw[:MAX_STROKES]:
        if isinstance(row, dict) and row.get("icon"):
            if icons >= MAX_ICONS:
                continue
            icons += 1
            got, used = _icon(row)
            if not used:
                missed.append(str(row.get("icon"))[:40])
                continue
            drew.append(used)
        else:
            one = _stroke(row)
            got = [one] if one else []
        for s in got:
            budget -= len(s["d"])
            if budget < 0:
                break                   # a poll payload has a size, too
            strokes.append(s)
        if budget < 0:
            break
    if not strokes:
        raise ValueError(
            "no stroke was drawable: a stroke is SVG path data such as "
            "'M10 10 C40 5 60 5 90 10' in a 0-100 square, or a named thing "
            "such as {\"icon\": \"rocket\", \"x\": 50, \"y\": 40}."
            + (f" Nothing is drawn for: {', '.join(missed)}." if missed else ""))
    try:
        hold = int(body.get("hold") or DEFAULT_HOLD)
    except (TypeError, ValueError):
        hold = DEFAULT_HOLD
    place = str(body.get("place") or body.get("corner") or "").strip().lower()
    hand = str(body.get("hand") or "").strip().lower()
    # `subject` is words, never drawn. The scene caption went on 2026-09-02
    # (Chris: "just the animation"), but the room still has to be able to say
    # what is on its own screen, so the words go to the record, not the TV.
    subject = style.plain(str(body.get("subject")
                              or body.get("caption") or ""))[:MAX_SUBJECT]
    return {
        "shape": "doodle",
        "strokes": strokes,
        "place": place if place in PLACES else DEFAULT_PLACE,
        "hand": hand if hand in HANDS else DEFAULT_HAND,
        "about": _about(subject, drew),
        "drew": drew,
        "because": style.plain(str(body.get("because") or ""))[:MAX_BECAUSE],
        "hold": max(1, min(MAX_HOLD, hold)),
        "at": now or time.time(),
    }


# --- the idle screen's own hand ---------------------------------------------
# What he doodles when nobody asked. No model: a seeded pick from these, with
# the colours rolled each time, so the screen is never quite the same twice
# and never costs a cent.
#
# Everything here is exact. A spiral is a real spiral, a circle is a real
# circle. Do NOT jitter the numbers to fake a hand: the page already owns the
# tremor, and two hands fighting each other looks like neither. Curves, not
# polylines -- a straight `L` between two far points is the one thing the
# renderer cannot rescue, because there is nothing there to bend.

def _n(v: float) -> str:
    """A path number, short. Path data is measured in characters here."""
    return f"{round(v, 1):g}"


def _move(x: float, y: float) -> str:
    return f"M{_n(x)} {_n(y)}"


def _line(pts, close: bool = False) -> str:
    """A polyline. For corners a hand actually makes: a box, a roof, a bolt."""
    out = [_move(*pts[0])] + [f"L{_n(x)} {_n(y)}" for x, y in pts[1:]]
    return " ".join(out + (["Z"] if close else []))


def _curve(pts, close: bool = False) -> str:
    """A smooth path through every point (Catmull-Rom, written as cubics)."""
    p = list(pts)
    if close and p[0] == p[-1]:
        p = p[:-1]
    if len(p) < 3:
        return _line(p, close)
    ext = ([p[-1]] + p + [p[0], p[1]]) if close else ([p[0]] + p + [p[-1]])
    out = [_move(*p[0])]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        out.append("C{} {} {} {} {} {}".format(
            _n(p1[0] + (p2[0] - p0[0]) / 6), _n(p1[1] + (p2[1] - p0[1]) / 6),
            _n(p2[0] - (p3[0] - p1[0]) / 6), _n(p2[1] - (p3[1] - p1[1]) / 6),
            _n(p2[0]), _n(p2[1])))
    return " ".join(out + (["Z"] if close else []))


def _ring(cx: float, cy: float, rx: float, ry: float | None = None,
          rot: float = 0.0, n: int = 12) -> str:
    """A closed round thing. Sampled and splined rather than written as arcs,
    so the renderer bends it the same way it bends everything else."""
    ry = rx if ry is None else ry
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                    cy + x * math.sin(rot) + y * math.cos(rot)))
    return _curve(pts, close=True)


def _arc(cx: float, cy: float, r: float, a0: float, a1: float,
         n: int = 10) -> str:
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / (n - 1)),
            cy + r * math.sin(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]
    return _curve(pts)


def _dot(cx: float, cy: float, r: float, color: str, opacity: float = 1.0):
    return {"d": _ring(cx, cy, r, n=8), "width": 1.5, "color": color,
            "fill": color, "opacity": opacity}


def _hatch(r, x0, y0, x1, y1, count, slant=0.5, color=None, alpha=0.5):
    """Shading. A hand shades in short separate ticks, never a solid fill,
    and the ticks are what make a flat drawing read as lit. Their spacing
    and length are uneven because a hand's are: that part is the drawing,
    not the pen, so it belongs here and not in the renderer."""
    out = []
    for i in range(count):
        f = (i + 0.5 + r.uniform(-0.3, 0.3)) / count
        x = x0 + (x1 - x0) * f
        k = r.uniform(0.6, 1.0)
        ya = y0 + (y1 - y0) * (1 - k) * r.random()
        yb = ya + (y1 - y0) * k
        s = {"d": _line([(x, ya), (x + (yb - ya) * slant, yb)]),
             "width": r.uniform(1.6, 2.4), "alpha": round(alpha * r.uniform(0.7, 1.15), 2)}
        if color:
            s["color"] = color
        out.append(s)
    return out


# --- the recipes ------------------------------------------------------------

def _d_spiral(r: random.Random):
    turns = r.choice([3.0, 4.0, 5.0])
    n = int(turns * 11)
    pts = [(50 + (2 + 36 * i / n) * math.cos(2 * math.pi * turns * i / n),
            50 + (2 + 36 * i / n) * math.sin(2 * math.pi * turns * i / n))
           for i in range(n + 1)]
    half = len(pts) // 2
    strokes = [{"d": _curve(pts[:half + 1]), "width": 4},
               {"d": _curve(pts[half:]), "width": 5.5}]
    for _ in range(r.randrange(3, 6)):
        a, rad = r.uniform(0, 6.28), r.uniform(41, 47)
        strokes.append(_dot(50 + rad * math.cos(a), 50 + rad * math.sin(a),
                            r.uniform(0.8, 1.8), "accent"))
    return "a spiral", strokes


def _d_meander(r: random.Random):
    """One line that never lifts, with a few loops in it. The doodle you make
    while on the phone.

    The first version was a random walk that steered off the walls, and it
    tied itself in a knot in one corner every time: a walk with a wall rule
    is a walk that spends its life at the wall. This drifts across the page
    on three harmonics instead, so it always crosses and never stalls.
    """
    ax = [r.uniform(-1, 1) for _ in range(3)]
    ay = [r.uniform(-1, 1) for _ in range(3)]
    ph = [r.uniform(0, 6.28) for _ in range(3)]
    n = 56
    pts = []
    for i in range(n + 1):
        f = i / n
        x = 13 + 74 * f + 7 * sum(ax[k] * math.sin((k + 1) * 3.1 * f + ph[k])
                                  for k in range(3)) / 3
        y = 50 + 30 * sum(ay[k] * math.sin((k + 1) * 2.3 * f + ph[k])
                          for k in range(3)) / 3
        pts.append((min(92, max(8, x)), min(88, max(12, y))))

    # Two or three loops, spaced out, each tangent to the line it grows from.
    for j in sorted(r.sample(range(6, n - 6), r.randrange(2, 4)), reverse=True):
        (x0, y0), (x1, y1) = pts[j], pts[j + 1]
        d = math.hypot(x1 - x0, y1 - y0) or 1
        ux, uy = (x1 - x0) / d, (y1 - y0) / d
        rad = r.uniform(4.5, 7.5) * r.choice([-1, 1])
        cx, cy = x0 - uy * rad, y0 + ux * rad
        a0 = math.atan2(y0 - cy, x0 - cx)
        loop = [(cx + abs(rad) * math.cos(a0 + 2 * math.pi * k / 10 * (1 if rad > 0 else -1)),
                 cy + abs(rad) * math.sin(a0 + 2 * math.pi * k / 10 * (1 if rad > 0 else -1)))
                for k in range(1, 10)]
        pts[j + 1:j + 1] = loop

    cut = len(pts) // 2
    return "a meandering line", [{"d": _curve(pts[:cut + 1]), "width": 4.5},
                                 {"d": _curve(pts[cut:]), "width": 4.5}]


def _d_waves(r: random.Random):
    rows, strokes = r.randrange(4, 7), []
    for j in range(rows):
        y = 30 + j * (44 / rows)
        amp, ph = 4.5 - j * 0.35, r.uniform(0, 6.28)
        pts = [(12 + 76 * i / 22, y + amp * math.sin(ph + i * 0.62))
               for i in range(23)]
        strokes.append({"d": _curve(pts), "width": 5 - j * 0.4,
                        "alpha": 1 - j * 0.11})
        for i in range(3, 22, 5):        # spray in the troughs
            x = 12 + 76 * i / 22
            strokes.append({"d": _line([(x, y + 3), (x + 1.5, y + 6.5)]),
                            "width": 2, "alpha": 0.4, "color": "accent"})
    return "waves", strokes


def _d_mountains(r: random.Random):
    """Overlapping mountains, each drawn as two strokes the way a hand does
    it: up one flank and down the other.

    Two earlier versions drew one continuous ridge line across the page, and
    both came out as a sawtooth. A ridge is a sawtooth. Separate masses that
    overlap are mountains."""
    ground = 82.0
    hills, x = [], 6.0
    while x < 92:
        w = r.uniform(20, 36)
        hills.append((x + w / 2, r.uniform(16, 46), w))
        x += w * r.uniform(0.5, 0.8)
    hills.sort(key=lambda m: m[1])           # the short ones stand behind
    strokes = []
    for i, (px, h, w) in enumerate(hills):
        top, near = ground - h, i >= len(hills) - 2
        line = 5.2 if near else 3.0
        faint = {} if near else {"alpha": round(0.2 + 0.06 * i, 2),
                                 "color": "accent"}
        strokes.append(dict({"d": _curve([(px - w / 2, ground),
                                          (px - w * 0.3, ground - h * 0.44),
                                          (px - w * 0.08, ground - h * 0.86),
                                          (px, top)]),
                             "width": line}, **faint))
        strokes.append(dict({"d": _curve([(px, top),
                                          (px + w * 0.11, ground - h * 0.82),
                                          (px + w * 0.33, ground - h * 0.4),
                                          (px + w / 2, ground)]),
                             "width": line}, **faint))
        if near and h > 30:                  # snow, only on the tall ones
            k = 0.26
            strokes.append({"d": _line([(px - w * 0.16, ground - h * (1 - k)),
                                        (px - w * 0.09, ground - h * (1 - k * 0.5)),
                                        (px - w * 0.03, ground - h * (1 - k * 0.85)),
                                        (px + w * 0.04, ground - h * (1 - k * 0.4)),
                                        (px + w * 0.13, ground - h * (1 - k))]),
                            "width": 2.6, "alpha": 0.8, "color": "accent"})
        if near:
            strokes += _hatch(r, px + w * 0.06, top + h * 0.25,
                              px + w * 0.42, ground - 2, 6, slant=-0.3, alpha=0.24)
    strokes.append({"d": _line([(4, ground), (96, ground)]), "width": 3,
                    "alpha": 0.45})
    for i in range(r.randrange(2, 4)):       # a lake, in broken lines
        y, x0 = ground + 3 + i * 3.4, r.uniform(16, 30)
        strokes.append({"d": _curve([(x0, y), (x0 + 16, y - 0.7),
                                     (x0 + 32, y + 0.6), (x0 + 46, y)]),
                        "width": 2.8 - i * 0.3, "alpha": 0.45 - i * 0.09})
    for i in range(2):                       # two birds, the whole sky
        bx, by = r.uniform(58, 84), r.uniform(16, 30)
        strokes.append({"d": _curve([(bx - 5, by), (bx - 2, by - 2.5), (bx, by),
                                     (bx + 2, by - 2.5), (bx + 5, by)]),
                        "width": 2.2, "alpha": 0.6, "color": "accent"})
    return "mountains", strokes


def _d_constellation(r: random.Random):
    """A named shape joined up, with dust round it. The first version drew
    thin sparkles on a nearly invisible line, which on a television across a
    room is a blank screen with a smudge on it."""
    n = r.randrange(6, 9)
    stars = []
    for i in range(n):                       # a rough arc, so it joins up as
        a = 2.6 * i / (n - 1) + r.uniform(-0.2, 0.2)   # a shape, not a scribble
        rad = r.uniform(22, 34)
        stars.append((50 + rad * math.cos(a) * 1.1, 46 + rad * math.sin(a) * 0.8))
    strokes = [{"d": _line(stars), "width": 2.4, "alpha": 0.45,
                "color": "accent"}]
    for i, (x, y) in enumerate(stars):
        s = r.uniform(3.4, 6.5)
        strokes.append({"d": _curve([(x - s, y), (x - s * 0.2, y - s * 0.2), (x, y - s)]),
                        "width": 4})
        strokes.append({"d": _curve([(x, y + s), (x + s * 0.2, y + s * 0.2), (x + s, y)]),
                        "width": 4})
        strokes.append({"d": _curve([(x - s * 0.7, y + s * 0.7), (x, y), (x + s * 0.7, y - s * 0.7)]),
                        "width": 2, "alpha": 0.5})
    for _ in range(r.randrange(9, 16)):      # dust
        strokes.append(_dot(r.uniform(8, 92), r.uniform(8, 90),
                            r.uniform(0.6, 1.3), "accent",
                            round(r.uniform(0.35, 0.9), 2)))
    return "a constellation", strokes


def _d_flower(r: random.Random):
    petals, strokes = r.randrange(6, 10), []
    for i in range(petals):
        a = 2 * math.pi * i / petals
        cx, cy = 50 + 15 * math.cos(a), 42 + 15 * math.sin(a)
        strokes.append({"d": _ring(cx, cy, 12, 7.5, rot=a), "width": 4,
                        "fill": "accent", "opacity": 0.16})
    strokes.append({"d": _ring(50, 42, 7), "width": 5, "color": "accent"})
    strokes += _hatch(r, 45, 37, 55, 47, 5, slant=0.2, color="accent", alpha=0.55)
    strokes.append({"d": _curve([(50, 50), (53, 66), (48, 80), (51, 94)]), "width": 5})
    for side in (-1, 1):
        strokes.append({"d": _curve([(50 + side * 1, 72),
                                     (50 + side * 13, 66), (50 + side * 19, 76),
                                     (50 + side * 2, 78)], close=True),
                        "width": 3.5, "fill": "accent", "opacity": 0.14})
    return "a flower", strokes


def _d_fern(r: random.Random):
    """A frond. The first version made every leaf the same length and hung
    them at even spacing off a straight spine, which drew a fishbone: even
    spacing is the thing a hand never does, and no renderer can put it back."""
    lean = r.uniform(-4, 4)
    stem = [(50, 95), (48 + lean * 0.2, 70), (52 + lean * 0.5, 46),
            (49 + lean * 0.8, 24), (51 + lean, 9)]
    strokes = [{"d": _curve(stem), "width": 5.5}]
    n = r.randrange(9, 13)
    gaps = [r.uniform(0.7, 1.3) for _ in range(n)]
    total = sum(gaps)
    run = 0.0
    for i in range(n):
        run += gaps[i]
        # The last rung is the tip, so f stops at 1. Added one at a time, the
        # gaps can come out a hair over `sum(gaps)`, and then `1 - f` is below
        # zero and its power is a complex number that no path can hold.
        f = min(1.0, run / total)            # uneven rungs, not a ladder
        y = 92 - 82 * f
        x = 50 + lean * f + 3 * math.sin(f * 6 - 1)
        reach = 34 * (1 - f) ** 0.75 * min(1.0, 0.35 + f * 5) * r.uniform(0.88, 1.12) + 3
        for side in (-1, 1):
            rise = reach * r.uniform(0.6, 0.85)
            tip = (x + side * reach, y - rise)
            mid = (x + side * reach * 0.48, y - rise * 0.2)
            strokes.append({"d": _curve([(x, y), mid, tip]),
                            "width": 3.6 - 1.4 * f})
            for k in (0.55, 0.75, 0.9):      # the serrated outer edge
                bx = x + side * reach * k
                by = y - rise * (k ** 1.8)
                strokes.append({"d": _line([(bx, by), (bx + side * 3.5 * (1 - f * 0.6),
                                                       by - 4.5 * (1 - f * 0.5))]),
                                "width": 2.1, "alpha": 0.6, "color": "accent"})
    return "a fern", strokes


def _d_blocks(r: random.Random):
    """Isometric boxes, actually stacked. The margin doodle of anyone who has
    ever been bored in a meeting. The first version drew each one at a random
    spot with a depth a third of its width, which made a scatter of trays."""
    W = r.uniform(11, 15)                    # half the width of a face
    H, D = W * 0.5, W * 0.86                 # the isometric half-height, the drop
    cells = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]
    r.shuffle(cells)
    cells = cells[:r.randrange(2, 5)]
    on = [c for c in cells if c[2] == 0]
    for c in r.sample(on, min(len(on), r.randrange(1, 3))):
        cells.append((c[0], c[1], 1))
    strokes = []
    for i, j, k in sorted(cells, key=lambda c: (c[2], c[0] + c[1])):
        cx = 50 + (i - j) * W
        cy = 40 + (i + j) * H - k * D
        n, e, s, w = (cx, cy - H), (cx + W, cy), (cx, cy + H), (cx - W, cy)
        strokes.append({"d": _line([n, e, s, w], close=True), "width": 4.2})
        strokes.append({"d": _line([w, s, (s[0], s[1] + D), (w[0], w[1] + D)],
                                   close=True), "width": 4,
                        "fill": "accent", "opacity": 0.14})
        strokes.append({"d": _line([e, (e[0], e[1] + D), (s[0], s[1] + D)]),
                        "width": 4})
        strokes += _hatch(r, cx + 1.5, cy + H * 0.6, cx + W - 1.5, cy + D, 4,
                          slant=-0.35, alpha=0.3)
    return "a stack of blocks", strokes


def _d_orbits(r: random.Random):
    strokes = [_dot(50, 50, 4.5, "accent")]
    rings = r.randrange(3, 5)
    for i in range(rings):
        rot = math.pi * i / rings
        strokes.append({"d": _ring(50, 50, 34, 12, rot=rot, n=16), "width": 3.6})
        a = r.uniform(0, 6.28)
        x, y = 34 * math.cos(a), 12 * math.sin(a)
        strokes.append(_dot(50 + x * math.cos(rot) - y * math.sin(rot),
                            50 + x * math.sin(rot) + y * math.cos(rot),
                            2.2, "accent"))
    return "orbits", strokes


def _d_skyline(r: random.Random):
    x, pts, windows = 8.0, [(8.0, 88.0)], []
    while x < 92:
        w = r.uniform(6, 13)
        top = r.uniform(30, 72)
        pts += [(x, top), (min(92, x + w), top)]
        # Lit windows: short horizontal dashes on a grid. Vertical ticks at
        # this size read as rain on the glass, not as rooms with the light on.
        cols = max(1, int((w - 3) / 4.2))
        for row in range(int((86 - top) / 6.5)):
            for col in range(cols):
                if r.random() > 0.62:
                    continue
                wx = x + 2 + col * 4.2
                wy = top + 4.5 + row * 6.5
                if wx + 2.6 < x + w - 1:
                    windows.append({"d": _line([(wx, wy), (wx + 2.6, wy)]),
                                    "width": 3.2, "color": "accent",
                                    "alpha": round(r.uniform(0.45, 1.0), 2)})
        x += w
    pts.append((92, 88))
    strokes = [{"d": _line(pts), "width": 5}] + windows
    strokes.append({"d": _arc(78, 22, 8, 2.4, 5.6), "width": 4, "color": "accent"})
    strokes.append({"d": _line([(6, 91), (94, 91)]), "width": 3, "alpha": 0.45})
    return "a skyline", strokes


def _d_plane(r: random.Random):
    tx, ty = 74.0, 26.0
    plane = [{"d": _line([(tx - 13, ty + 7), (tx + 9, ty - 6), (tx + 2, ty + 11)], close=True),
              "width": 4.5},
             {"d": _line([(tx - 13, ty + 7), (tx - 1, ty + 4), (tx + 2, ty + 11)]),
              "width": 3, "alpha": 0.55}]
    trail, x, y, a = [], tx - 15.0, ty + 9.0, 2.9
    for i in range(24):                  # a looping flight path, dash by dash
        a += (0.55 if 8 < i < 15 else r.uniform(-0.28, 0.1))
        nx, ny = x + 6.5 * math.cos(a), y + 6.5 * math.sin(a)
        if i % 2 == 0:
            trail.append({"d": _line([(x, y), (x + (nx - x) * 0.6, y + (ny - y) * 0.6)]),
                          "width": 2.8, "color": "accent",
                          "alpha": max(0.22, 1 - i * 0.035)})
        x, y = nx, ny
    return "a paper plane", plane + trail


def _d_coffee(r: random.Random):
    cup = [(32, 52), (36, 84), (64, 84), (68, 52)]
    strokes = [{"d": _line(cup, close=True), "width": 5.5,
                "fill": "accent", "opacity": 0.12},
               {"d": _curve([(68, 58), (80, 56), (80, 70), (67, 72)]), "width": 4.5},
               {"d": _line([(26, 52), (74, 52)]), "width": 4},
               {"d": _line([(28, 90), (72, 90)]), "width": 3.5, "alpha": 0.5}]
    for i, sx in enumerate((42, 50, 58)):    # steam
        pts = [(sx, 46 - k * 6 + i) for k in range(4)]
        pts = [(x + 4 * math.sin(k * 1.8 + i), y) for k, (x, y) in enumerate(pts)]
        strokes.append({"d": _curve(pts), "width": 3.2,
                        "alpha": 0.65 - i * 0.1, "color": "accent"})
    return "a cup of coffee", strokes


def _d_face(r: random.Random):
    strokes = [{"d": _ring(50, 48, 26, 28), "width": 5.5}]
    for side in (-1, 1):
        ex = 50 + side * 10
        if r.random() < 0.5:
            strokes.append(_dot(ex, 42, 2.6, "lead"))
        else:
            strokes.append({"d": _arc(ex, 44, 4, 3.5, 6.0), "width": 4})
        strokes.append({"d": _arc(ex, 36, 6, 3.6, 5.9), "width": 3, "alpha": 0.6})
    smile = r.random()
    if smile < 0.6:
        strokes.append({"d": _arc(50, 52, 12, 0.5, 2.6), "width": 5})
    else:
        strokes.append({"d": _curve([(40, 60), (46, 57), (54, 61), (60, 58)]), "width": 5})
    for i in range(6):                   # hair, drawn last, the way you do
        a = -2.6 + i * 0.28
        strokes.append({"d": _curve([(50 + 25 * math.cos(a), 48 + 27 * math.sin(a)),
                                     (50 + 33 * math.cos(a - 0.1), 48 + 36 * math.sin(a - 0.2)),
                                     (50 + 36 * math.cos(a - 0.3), 48 + 40 * math.sin(a - 0.1))]),
                        "width": 3.4, "alpha": 0.8, "color": "accent"})
    return "a face", strokes


RECIPES = (_d_spiral, _d_meander, _d_waves, _d_mountains, _d_constellation,
           _d_flower, _d_fern, _d_blocks, _d_orbits, _d_skyline, _d_plane,
           _d_coffee, _d_face)


def ink(strokes: list[dict], lead: str, accent: str) -> list[dict]:
    """Turn the recipes' two placeholder names into real palette colours.

    A recipe says "lead" or "accent" and never a colour, so one pair of inks
    covers a whole drawing and no recipe has to know what the palette is
    called. A `fill` left as a placeholder used to fall through this and get
    dropped by `_stroke`, which is why every washed shape drew as an empty
    outline until 2026-09-08.
    """
    for s in strokes:
        for key in ("color", "fill"):
            if s.get(key) == "accent":
                s[key] = accent
            elif s.get(key) == "lead" or (key == "color" and not s.get(key)):
                s[key] = lead
    return strokes


def compose(seed: int | float | None = None, avoid: list[str] | None = None,
            hold: int = DEFAULT_HOLD, place: str | None = None) -> dict:
    """A doodle for the idle screen, with no model involved.

    `avoid` is what he drew recently (the `recipe` names the caller logged),
    so the same one does not come round twice. Returns the raw request the
    mark route takes, so it goes through `normalize` like anything else;
    `recipe` rides along for the log and the route ignores it.
    """
    r = random.Random(seed if seed is not None else time.time())
    avoid = {a.lower() for a in (avoid or [])}
    pool = list(RECIPES)
    r.shuffle(pool)
    name, strokes = "", []
    for recipe in pool:
        name, strokes = recipe(r)
        if name.lower() not in avoid:
            break
    # Two colours that go together, never a random pair out of eight. A
    # doodle is one pen and maybe a highlighter, so chalk leads most of the
    # time. The recipes ask for "lead" and "accent" and this is where those
    # become ink, so a recipe never has to know what the palette is called.
    lead, accent = r.choice(PAIRS)
    ink(strokes, lead, accent)
    return {"strokes": strokes, "place": place or DEFAULT_PLACE, "hold": hold,
            "hand": DEFAULT_HAND, "subject": name,
            "recipe": name,
            "because": f"nobody asked, so I doodled {name} while the room was quiet"}


# --- a doodle about today ----------------------------------------------------
# Chris, 2026-09-08: "I like the doodles that were also representative of
# things that were going on in this world, as if it was a custom doodle every
# time."
#
# A recipe cannot do that: a fern is a fern, and today is not. What today
# needs is a vocabulary, and homectl/tabler.py is 4,231 things that can be
# named and drawn. So the job here is only the two halves a vocabulary does
# not cover: which things a sentence is about, and where to put them.
#
# No model is involved. A headline is words, and the words are matched
# against the vocabulary. That is worse than a model at understanding a
# story and much better than nothing, and it is free and instant, which is
# what killed the doodle the first time round.

_STOP = frozenset("""
a an the and or but of for to in on at by with from as is are was were be been
being it its this that these those he she they them his her their we you your
i my me us our not no so if then than too very just about into over under out
up down off new news say says said report reports after before while when what
which who whom how why can could will would should may might must do does did
more most less least first last next best worst big small get got make made
one two three four five six seven eight nine ten million billion percent year
years day days week weeks month months time times people man woman men women
""".split())


def words_to_icons(text: str, limit: int = 3) -> list[str]:
    """The things in a sentence that can be drawn, in the order they appear.

    Pairs of words are tried before single ones, because "stock market" and
    "rain cloud" name a thing and "stock" and "cloud" name a category.
    """
    words = [w for w in re.split(r"[^A-Za-z]+", str(text or "").lower())
             if len(w) > 1 and w not in _STOP]
    out: list[str] = []
    i = 0
    while i < len(words) and len(out) < limit:
        pair = " ".join(words[i:i + 2]) if i + 1 < len(words) else ""
        hit = tabler.find(pair, strict=True) if pair else None
        step = 2 if hit else 1
        if not hit:
            hit = tabler.find(words[i], strict=True)
        if hit and hit not in out:
            out.append(hit)
            i += step
        else:
            i += 1
    return out


def _ground(r: random.Random, y: float = 79.0) -> list[dict]:
    """A line under the thing, and some shading. Without it an icon floats in
    the middle of a television looking like a loading spinner."""
    x0, x1 = r.uniform(8, 16), r.uniform(84, 93)
    out = [{"d": _curve([(x0, y), ((x0 + x1) / 2, y + r.uniform(-1.2, 1.2)),
                         (x1, y)]), "width": 4, "alpha": 0.55}]
    out += _hatch(r, x0 + 6, y + 1.5, x1 - 14, y + 10, r.randrange(6, 11),
                  slant=0.45, alpha=0.22)
    return out


def _sparks(r: random.Random, n: int = 4) -> list[dict]:
    return [_dot(r.uniform(10, 90), r.uniform(10, 70), r.uniform(0.7, 1.6),
                 "accent", round(r.uniform(0.4, 0.9), 2)) for _ in range(n)]


def _arrow(x0, y0, x1, y1) -> list[dict]:
    a = math.atan2(y1 - y0, x1 - x0)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2 - 6
    return [{"d": _curve([(x0, y0), (mx, my), (x1, y1)]), "width": 3.5,
             "alpha": 0.7, "color": "accent"},
            {"d": _line([(x1 - 5 * math.cos(a - 0.5), y1 - 5 * math.sin(a - 0.5)),
                         (x1, y1),
                         (x1 - 5 * math.cos(a + 0.5), y1 - 5 * math.sin(a + 0.5))]),
             "width": 3.5, "alpha": 0.7, "color": "accent"}]


def _lay_hero(r, icons):
    """One big thing, with the others orbiting it."""
    out = [{"icon": icons[0], "x": 42, "y": 45, "size": r.uniform(38, 46),
            "width": 5.5}]
    for i, spot in zip(icons[1:], [(78, 24, 22), (76, 66, 19)]):
        out.append({"icon": i, "x": spot[0], "y": spot[1], "size": spot[2],
                    "color": "accent", "width": 4})
    return out + _ground(r) + _sparks(r, r.randrange(2, 5))


def _lay_row(r, icons):
    """Things standing on a line, the size of a sentence. They lean and they
    overlap a little: three the same size on even centres is a toolbar."""
    xs = {1: [50], 2: [33, 68], 3: [23, 51, 79]}[len(icons)]
    out = []
    for n, (i, x) in enumerate(zip(icons, xs)):
        big = 46 if len(icons) == 1 else (40 if n == 0 else 32)
        out.append({"icon": i, "x": x + r.uniform(-2.5, 2.5),
                    "y": 46 + r.uniform(-4, 4),
                    "size": big * r.uniform(0.92, 1.08),
                    "color": "lead" if n == 0 else "accent",
                    "width": 5.5 if n == 0 else 4.2})
    return out + _ground(r, 74) + _sparks(r, 3)


def _lay_arrow(r, icons):
    """This thing, therefore that thing. Two icons and a drawn arrow."""
    a, b = icons[0], icons[1]
    out = [{"icon": a, "x": 25, "y": 48, "size": 30, "width": 5},
           {"icon": b, "x": 75, "y": 48, "size": 30, "color": "accent",
            "width": 5}]
    out += _arrow(41, 48, 59, 48)
    if len(icons) > 2:
        out.append({"icon": icons[2], "x": 50, "y": 78, "size": 17,
                    "color": "accent", "width": 3.5, "alpha": 0.7})
    return out + _sparks(r, 3)


def _lay_badge(r, icons):
    """One thing, ringed and rayed, the way a doodle shouts."""
    out = [{"icon": icons[0], "x": 50, "y": 47, "size": r.uniform(34, 40),
            "width": 5.5}]
    out.append({"d": _ring(50, 47, r.uniform(30, 34), r.uniform(28, 32), n=14),
                "width": 3.4, "alpha": 0.5, "color": "accent"})
    for k in range(r.randrange(6, 10)):      # rays
        a = 2 * math.pi * k / 11 + r.uniform(-0.1, 0.1)
        r0, r1 = r.uniform(36, 38), r.uniform(41, 46)
        out.append({"d": _line([(50 + r0 * math.cos(a), 47 + r0 * math.sin(a) * 0.94),
                                (50 + r1 * math.cos(a), 47 + r1 * math.sin(a) * 0.94)]),
                    "width": 2.8, "alpha": 0.6, "color": "accent"})
    for i, spot in zip(icons[1:], [(18, 18, 16), (84, 80, 15)]):
        out.append({"icon": i, "x": spot[0], "y": spot[1], "size": spot[2],
                    "color": "accent", "width": 3.5})
    return out


def scene(icons: list[str], seed: int | float | None = None,
          subject: str = "", because: str = "", hold: int = DEFAULT_HOLD,
          place: str | None = None) -> dict:
    """Arrange named things into a doodle. Raises ValueError when there is
    nothing nameable in `icons`, so a caller never draws an empty screen."""
    icons = [i for i in (icons or []) if i][:3]
    if not icons:
        raise ValueError("a scene needs at least one thing that can be drawn")
    r = random.Random(seed if seed is not None else time.time())
    # Weighted, not evenly picked. The badge is the loudest of the four and
    # four badges in nine drawings reads as one template, not as a hand.
    lays = [_lay_hero] * 4 + [_lay_row] * 4 + [_lay_badge]
    if len(icons) >= 2:
        lays += [_lay_arrow] * 3
    strokes = r.choice(lays)(r, icons)
    ink(strokes, *r.choice(PAIRS))
    return {"strokes": strokes, "place": place or DEFAULT_PLACE, "hold": hold,
            "hand": DEFAULT_HAND, "subject": subject,
            "recipe": "today: " + ", ".join(icons),
            "because": because or "it is what is going on today"}


def about_today(text: str, seed: int | float | None = None,
                hold: int = DEFAULT_HOLD, place: str | None = None) -> dict | None:
    """A doodle about a headline, or None when nothing in it can be drawn."""
    icons = words_to_icons(text)
    if not icons:
        return None
    return scene(icons, seed=seed, hold=hold, place=place,
                 subject=", ".join(n.replace("-", " ") for n in icons),
                 because=f"today's news: {style.plain(str(text))[:110]}")
