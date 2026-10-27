"""The lamps join in: a theme whose lamp bulbs flash when something on the
screen reaches their side.

Chris, 2026-10-23: "design a few super themes for the living room that
utilize the lights and moves/flashes maybe one light in each lamp next to the
tv everytime something moves". He picked three from moving previews
(claude.ai/artifact/WyMnTZKNUREbJVK6aox4u6): "build 1, 4, 5".

- Bounce (64): a glossy ball bounces round the screen and takes a new colour
  at every wall. When it hits a side, the bulb at that height in the lamp on
  that side flashes the new colour.
- Laser spin (65): two beams, pink and cyan, turn from the middle of the
  screen. Each bulb flashes as a beam points past it, so light runs up one
  lamp, over the TV and down the other.
- Orbit (66): three moons circle a glass planet, one for each bulb height.
  A bulb glows in its moon's colour as the moon swings out to its side.
- Clouds (69), from his own picture, 2026-10-24: three rows of pastel clouds
  drift right, and each bulb wears the cloud passing its lamp. It glides
  from cloud to cloud and never flashes (data/clouds.json).
- Smear and Sky panes (99), his own pictures moving on their own pixels,
  2026-10-26: each bulb wears the moving picture beside it, a track made
  from the theme's shader (data/picture_lamps.json). No flash.

These flash on purpose, unlike the shows. His rule for a show (2026-10-11)
is no flashing and no colour hops: "too corny". Here one bulb at a time
answers something the screen does, and the rest of the lamp stays dim.

How a bulb keeps time with the screen:

- A bulb plays a round written by lampprog.compile_keys: a flash colour first,
  a fade back to the lamp's dim colour, and a hold. The living room PC
  starts the round again at every beat (`beat AT EVERY` in
  livingroom/lampble/lampble.cs). A start jumps to the first colour at once,
  so the flash lands on the beat. A second flash in the same round (the
  other laser beam) is a fade up at the quickest speed a program may have.
- The beat is on the living room PC's own clock, at whole rounds counted
  from the start of the hour plus the bulb's own offset (wall()). The theme's
  page runs in Chrome on that PC and counts the same clock
  (`Date.now() % 3600000` in design/screensavers/64-bounce.html and the
  others). So the screen and the bulbs agree with no message between them.
  Every round divides an hour, so the page's count of the hour starting
  again changes nothing.
- The numbers below are the same numbers as in the theme's shader
  (tools/glow_themes.json). Change one and change the other:
  tools/super_theme_check.mjs looks at the screen at every flash and fails
  when the two disagree.

Nothing here touches a light. homectl/wallshow.py hands the rounds to the
bulbs (Player.play, `wall`).
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from . import lampprog

HOUR_MS = 3_600_000     # the page counts the clock this far, then from 0 again
ASPECT = 16 / 9         # the screen is this many heights across
SIDES = ("left", "right")
HEIGHTS = ("top", "middle", "bottom")
SCREEN_Y = (1 / 6, 0.5, 5 / 6)  # the height on the screen (0 top, 1 bottom) each bulb answers to

# A flash: a jump to the colour, most of the way down quickly, then the rest
# slowly, as a struck light fades. Seconds after the beat.
FLASH_MID_S = 0.85
FLASH_DOWN_S = 2.3
FLASH_MID = 0.3         # how far from the dim colour to the flash the quick part ends

BOUNCE = {
    "loop": 24.0, "radius": 0.085, "across": 8.0, "down": 6.0, "phase": 0.1,
    "colours": ("ff5a8a", "ffb340", "3ad0ff", "a070ff", "50e0a0", "ff7a40", "6a8cff"),
    "dim": ("241a52", "1c1444", "160f36"),
}
LASER = {
    "turn": 10.0, "colours": ("ff4f8b", "3fd8ff"),
    "dim": ("1a0f2a", "14102a", "100c20"),
}
ORBIT = {
    "periods": (9.0, 12.0, 7.2), "phases": (0.0, 2.1, 4.0),
    "colours": ("d07aff", "ffc46a", "4ad8ff"),
    "dim": ("1c1430", "201838", "1c1430"),
    "rise": 0.1254,     # of a moon's round, from the bulb's first glow to its brightest
    "peak": 0.0638,     # of a moon's round, at its brightest
}


@dataclass(frozen=True)
class Bulb:
    """One bulb's part: its round, and where on the hour's clock the round
    starts (seconds past a whole number of rounds)."""
    program: lampprog.Program
    offset_s: float
    keys: tuple


def _rgb(code: str) -> tuple[int, int, int]:
    return tuple(int(code[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def _mix(a, b, f: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))  # type: ignore


def _tri(u: float) -> float:
    return 1.0 - abs(1.0 - 2.0 * (u - math.floor(u)))


def _flash(dim, colour, at: float = 0.0) -> list[tuple[float, tuple]]:
    return [(at, colour), (at + FLASH_MID_S, _mix(dim, colour, FLASH_MID)), (at + FLASH_DOWN_S, dim)]


# -- Bounce
def ball(t: float) -> tuple[float, float]:
    """Where the ball's middle is, t seconds into the round: across in
    screen heights from the left, down from the top. The shader's bpos()."""
    r, b = BOUNCE["radius"], BOUNCE
    return (r + (ASPECT - 2 * r) * _tri(t / b["across"]), r + (1 - 2 * r) * _tri(t / b["down"] + b["phase"]))


def bounce_hits() -> list[dict]:
    """Every time the ball touches a wall in one round: {t, side ('left',
    'right' or None for the top and bottom), y, colour}. The ball takes the
    next colour at every touch, as the shader counts them."""
    b, hits = BOUNCE, []
    half = b["across"] / 2
    for k in range(round(b["loop"] / half)):
        hits.append({"t": k * half, "side": SIDES[k % 2], "y": ball(k * half)[1]})
    # The top and bottom: the ball's height turns where t/down + phase is a half.
    m = 1
    while (t := (m / 2 - b["phase"]) * b["down"]) < b["loop"]:
        hits.append({"t": t, "side": None, "y": 1.0 if m % 2 else 0.0})
        m += 1
    hits.sort(key=lambda h: h["t"])
    for j, h in enumerate(hits):
        h["colour"] = b["colours"][(j + 1) % len(b["colours"])]
    return hits


def _height(y: float) -> int:
    return min(2, int(y * 3))


def _bounce() -> dict[tuple[int, int], Bulb]:
    out = {}
    for h in bounce_hits():
        if h["side"] is None:
            continue
        side, height = SIDES.index(h["side"]), _height(h["y"])
        dim = _rgb(BOUNCE["dim"][height])
        keys = tuple(_flash(dim, _rgb(h["colour"])))
        out[(side, height)] = Bulb(lampprog.compile_keys(keys, BOUNCE["loop"]), h["t"], keys)
    return out


# -- Laser spin
def bulb_angle(side: int, height: int) -> float:
    """The way from the middle of the screen to a bulb's place at the edge,
    as the shader measures a beam: radians, 0 to the right, down positive."""
    return math.atan2(SCREEN_Y[height] - 0.5, (ASPECT if side else 0.0) - ASPECT / 2)


def laser_passes() -> list[dict]:
    """When each beam points past each bulb, in one turn: {t, side, height,
    colour}. Beam one points at angle 2 pi t / turn, beam two the other way."""
    turn, out = LASER["turn"], []
    for side in range(2):
        for height in range(3):
            first = (bulb_angle(side, height) / (2 * math.pi)) % 1.0 * turn
            for beam in range(2):
                out.append({"t": (first + beam * turn / 2) % turn, "side": SIDES[side], "height": HEIGHTS[height],
                            "colour": LASER["colours"][beam]})
    return sorted(out, key=lambda p: p["t"])


def _laser() -> dict[tuple[int, int], Bulb]:
    turn, out = LASER["turn"], {}
    one, two = (_rgb(c) for c in LASER["colours"])
    for side in range(2):
        for height in range(3):
            dim = _rgb(LASER["dim"][height])
            first = (bulb_angle(side, height) / (2 * math.pi)) % 1.0 * turn
            # Beam one lands on the beat. Beam two, half a turn later, is a
            # fade up at the quickest speed, timed to be brightest as it passes.
            rise = lampprog._ticks(lampprog.FLASH, lampprog._far(lampprog.levels(dim), lampprog.levels(two)))
            later = turn / 2
            keys = tuple(_flash(dim, one) + [(later - rise * lampprog.TICK_S, dim)] + _flash(dim, two, later))
            out[(side, height)] = Bulb(lampprog.compile_keys(keys, turn), first, keys)
    return out


# -- Orbit
def moon_peaks() -> list[dict]:
    """When each moon is furthest out to each side, in its own round:
    {t, side, height, period, colour}. A moon is at angle 2 pi t / period +
    phase, and furthest right when that angle is a quarter turn."""
    out = []
    for height, (period, phase) in enumerate(zip(ORBIT["periods"], ORBIT["phases"])):
        right = ((math.pi / 2 - phase) / (2 * math.pi)) % 1.0 * period
        for side, t in ((1, right), (0, (right + period / 2) % period)):
            out.append({"t": t, "side": SIDES[side], "height": HEIGHTS[height], "period": period,
                        "colour": ORBIT["colours"][height]})
    return out


def _orbit() -> dict[tuple[int, int], Bulb]:
    out = {}
    for p in moon_peaks():
        side, height, period = SIDES.index(p["side"]), HEIGHTS.index(p["height"]), p["period"]
        dim, colour = _rgb(ORBIT["dim"][height]), _rgb(p["colour"])
        rise, peak, mid = ORBIT["rise"] * period, ORBIT["peak"] * period / 2, period / 2
        # The round starts half a round from the moon's brightest, in the
        # middle of the dim part, so its start is never seen.
        keys = ((0.0, dim), (mid - peak - rise, dim), (mid - peak, colour), (mid + peak, colour),
                (mid + peak + rise, dim))
        out[(side, height)] = Bulb(lampprog.compile_keys(keys, period), (p["t"] - mid) % period, keys)
    return out


# -- Clouds
# Chris, 2026-10-24, from his own picture of pastel clouds: "make the clouds a
# variety of similar colors but with enough contrast and similarity move
# across the screen with the colors starting at the lamp and ending at the
# other, utilize the govee strip as well". Three rows of clouds drift right,
# each at its own pace. Each bulb height follows one row (the top bulb the
# high clouds), and a bulb wears the cloud passing its lamp, so a colour
# reaches the left lamp first, crosses the screen and the strip, and lands
# on the right lamp. No flash: a bulb glides from cloud to cloud.
CLOUDS = json.loads((Path(__file__).resolve().parent.parent / "data" / "clouds.json").read_text())


def cloud_anchors(row: dict) -> list[tuple[float, tuple]]:
    """Where in a row a lamp bulb's colour turns: each cloud's right edge
    (its right lamp colour), its left edge (its left lamp colour), and the
    middle of each gap of sky. A cloud drawn over the one to its right hides
    that one's left part, so the bulb reaches the next cloud a seam past the
    left edge of the one before. (place in the row, plain colour), the place
    in screen heights from the row's start."""
    width, clouds = row["speed"] * row["loop"], sorted(row["clouds"])
    out = []
    for i, (c, w, _, _, _, left, right) in enumerate(clouds):
        nc, nw = clouds[(i + 1) % len(clouds)][:2]
        nc += width if i == len(clouds) - 1 else 0
        edge = min(c + w, nc - nw - CLOUDS["seam"])
        out.append((edge, _mix(_rgb(left), _rgb(right), (edge - (c - w)) / (2 * w))))
        out.append((c - w, _rgb(left)))
        pc, pw = clouds[i - 1][0] - (width if i == 0 else 0), clouds[i - 1][1]
        if (c - w) - (pc + pw) >= CLOUDS["gap"]:
            out.append((((c - w) + (pc + pw)) / 2, _rgb(row["sky"])))
    return [(place % width, colour) for place, colour in out]


def cloud_round(row: dict, x: float) -> tuple[float, tuple]:
    """A bulb that stands at x (screen heights from the screen's left edge)
    and follows this row: (the second of a round on the hour's clock at
    which its round starts, its keys). The row drifts right, so at second t
    the bulb sees the row's place x - speed * t."""
    speed, loop = row["speed"], row["loop"]
    times = sorted((((x - place) / speed) % loop, colour) for place, colour in cloud_anchors(row))
    start = times[0][0]
    keys = [(round(t - start, 3), colour) for t, colour in times]
    # Back to the first colour as the round ends, so the next start is not seen.
    keys.append((loop - 0.4, keys[0][1]))
    return start, tuple(keys)


def _clouds() -> dict[tuple[int, int], Bulb]:
    out, here, there = {}, -CLOUDS["out"], ASPECT + CLOUDS["out"]
    for height, row in enumerate(CLOUDS["rows"]):
        start, keys = cloud_round(row, here)
        program = lampprog.compile_keys(keys, row["loop"])
        # The right lamp sees what the left one saw, as long after as the
        # row takes to drift from one lamp to the other.
        out[(0, height)] = Bulb(program, start, keys)
        out[(1, height)] = Bulb(program, (start + (there - here) / row["speed"]) % row["loop"], keys)
    return out


def cloud_passes() -> list[dict]:
    """When each cloud's middle crosses the middle of the screen, in its
    row's round, and where to look for it: near its top, where no cloud of
    a lower row covers it. For the check that looks at the screen."""
    out = []
    for height, row in enumerate(CLOUDS["rows"]):
        for c, w, tall, _, _, left, right in row["clouds"]:
            out.append({"t": ((ASPECT / 2 - c) / row["speed"]) % row["loop"], "x": ASPECT / 2,
                        "y": row["base"] - 0.75 * w * tall, "height": HEIGHTS[height], "period": row["loop"],
                        "colour": "%02x%02x%02x" % _mix(_rgb(left), _rgb(right), 0.5)})
    return out


# -- Skyspace
# Chris, 2026-10-26, from a page of moving previews (claude.ai/artifact/
# 6pAm3DzR2F9dn85jfDApvh): "sky space is fine". After James Turrell's sky
# rooms: the TV is an opening to the sky and shows one calm colour, and the
# lamps light the room a colour that sets it off, so the sky seems to change
# more than it does. Six pairs of sky and room, a new one every 100 s, each
# gliding into the next (data/skyspace.json). All six bulbs wear the room;
# the top bulb is a touch lighter. Both lamps alike, no flash.
SKYSPACE = json.loads((Path(__file__).resolve().parent.parent / "data" / "skyspace.json").read_text())
SKY_MIDS = 3        # the farthest changes get a point halfway, so the bulb's own way does not pass through grey


def _lab(rgb) -> tuple[float, float, float]:
    """A plain colour as OKLab, the space the shader mixes in."""
    lin = [((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92 for c in rgb]
    l = (0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]) ** (1 / 3)
    m = (0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]) ** (1 / 3)
    s = (0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _okmix(a, b, f: float) -> tuple[int, int, int]:
    """Two plain colours mixed round the colour wheel, the short way, as
    the shader mixes (OKLCh). A straight mix of blue and amber is grey in
    the middle; this one passes through pink."""
    (La, Aa, Ba), (Lb, Ab, Bb) = _lab(a), _lab(b)
    ha, hb = math.atan2(Ba, Aa), math.atan2(Bb, Ab)
    turn = (hb - ha + math.pi) % (2 * math.pi) - math.pi
    hue, chroma = ha + turn * f, math.hypot(Aa, Ba) + (math.hypot(Ab, Bb) - math.hypot(Aa, Ba)) * f
    L, A_, B = La + (Lb - La) * f, chroma * math.cos(hue), chroma * math.sin(hue)
    l, m, s = ((L + 0.3963377774 * A_ + 0.2158037573 * B) ** 3, (L - 0.1055613458 * A_ - 0.0638541728 * B) ** 3,
               (L - 0.0894841775 * A_ - 1.2914855480 * B) ** 3)
    lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    out = [1.055 * max(0.0, c) ** (1 / 2.4) - 0.055 if c > 0.0031308 else 12.92 * max(0.0, c) for c in lin]
    return tuple(max(0, min(255, round(c * 255))) for c in out)  # type: ignore


def sky_rooms(height: int) -> list[tuple[int, int, int]]:
    """The room colour of each pair, as the bulb at this height wears it."""
    lift = SKYSPACE["lift"][height]
    return [_mix(_rgb(p["room"]), (255, 255, 255), lift) for p in SKYSPACE["pairs"]]


def sky_loop() -> float:
    return float(SKYSPACE["change"] * len(SKYSPACE["pairs"]))


def _glide(colours: list, change: float) -> tuple:
    """A round that wears each colour at the moment its pair begins and
    glides to the next. The farthest changes get a point halfway, mixed as
    the shader mixes. The round ends on its first colour, so the PC's start
    of the next round is not seen."""
    far = sorted(range(len(colours)), key=lambda k: -lampprog._far(lampprog.levels(colours[k]),
                                                                     lampprog.levels(colours[(k + 1) % len(colours)])))
    keys = []
    for k, here in enumerate(colours):
        keys.append((float(k * change), here))
        if k in far[:SKY_MIDS]:
            keys.append((k * change + change / 2, _okmix(here, colours[(k + 1) % len(colours)], 0.5)))
    keys.append((change * len(colours) - 0.4, colours[0]))
    return tuple(keys)


def sky_keys(height: int) -> tuple:
    """One bulb's round: each pair's room colour, gliding to the next."""
    return _glide(sky_rooms(height), SKYSPACE["change"])


def _skyspace() -> dict[tuple[int, int], Bulb]:
    out = {}
    for height in range(3):
        keys = sky_keys(height)
        program = lampprog.compile_keys(keys, sky_loop())
        for side in range(2):
            out[(side, height)] = Bulb(program, 0.0, keys)
    return out


def sky_passes() -> list[dict]:
    """The moment each pair begins, and its sky: the middle of the screen
    must be that colour then. For the check that looks at the screen."""
    return [{"t": float(k * SKYSPACE["change"]), "x": ASPECT / 2, "y": 0.5, "height": "middle",
             "period": sky_loop(), "colour": p["sky"]} for k, p in enumerate(SKYSPACE["pairs"])]


# -- Soft knots
# Chris, 2026-10-26, with a picture of a pale blue clay knot: "another
# chiller gradient in the background that works the living room p3 lights".
# Then: "give it the color scheme of the flower but like a darker one, make
# the background a smooth gradient that is moving and synced up to all the
# lights for both rooms". The screen is a deep gradient of six stops, Puff
# flower's colours, that slides from left to right (tools/knots_field.glsl):
# a stop comes in at the left edge every 100 s and leaves at the right edge
# 100 s later. Each lamp wears its own edge of the screen, in the same hue at
# a bulb's full strength. All six bulbs play the one round, each started
# when the stop reaches its edge at its height, so a colour leaves the left
# lamp, crosses the TV and arrives at the right lamp. Every other light in
# either room wears the colour of the screen beside it (knot_paint), on the
# same clock. No flash.
KNOTS = json.loads((Path(__file__).resolve().parent.parent / "data" / "knots.json").read_text())
KNOT_WAVE_S = 300.0     # the bend in the middle of the front comes round this often


def knot_phase(x: float, y: float, s: float) -> float:
    """Which stop, counted from the hour's start, is at a place on the
    screen (x 0..1 across, y 0..1 up) at s seconds into the hour. The same
    sum as knotPhase() in tools/knots_field.glsl."""
    k = KNOTS
    bend = k["wave"] * math.sin(math.pi * min(max(x, 0.0), 1.0)) * math.sin(2 * math.pi * s / KNOT_WAVE_S + y * 2.6)
    return s / k["change"] - (x - (y - 0.5) * k["lean"] + bend) * k["cross"]


def knot_lamps() -> list[tuple[int, int, int]]:
    """Each stop's colour on a bulb."""
    return [_rgb(st["lamp"]) for st in KNOTS["stops"]]


def knot_loop() -> float:
    return float(KNOTS["change"] * len(KNOTS["stops"]))


def knot_keys() -> tuple:
    """The round every lamp bulb plays: each stop, gliding to the next."""
    return _glide(knot_lamps(), KNOTS["change"])


def knot_offset(side: int, height: int) -> float:
    """When a bulb's round starts, past a whole number of rounds: the moment
    the first stop reaches its edge of the screen at its height. At the
    edges the front does not bend, so this is exact."""
    at = -knot_phase(float(side), 1.0 - SCREEN_Y[height], 0.0) * KNOTS["change"]
    return round(at % knot_loop(), 3)


def _knots() -> dict[tuple[int, int], Bulb]:
    keys = knot_keys()
    program = lampprog.compile_keys(keys, knot_loop())
    return {(side, height): Bulb(program, knot_offset(side, height), keys)
            for side in range(2) for height in range(3)}


def _ease(f: float) -> float:
    """How far one stop has glided into the next, as the shader eases it."""
    return f + (f * f * (3 - 2 * f) - f) * KNOTS["ease"]


def knot_paint(x: float, y: float, s: float) -> tuple[int, int, int]:
    """The colour a light wears, as a bulb shows it, at a place on the wall
    (the TV is the ruler: x 0..1 across, y 0..1 down) at s seconds into the
    hour. A light beside the screen wears its nearest edge."""
    ph = knot_phase(min(max(x, 0.0), 1.0), 1.0 - min(max(y, 0.0), 1.0), s)
    i = math.floor(ph)
    lamps = knot_lamps()
    return _okmix(lamps[i % len(lamps)], lamps[(i + 1) % len(lamps)], _ease(ph - i))


def knot_passes() -> list[dict]:
    """The moment each stop reaches each edge of the screen, at the middle
    height: the screen's edge must wear that stop then. For the check that
    looks at the screen."""
    out = []
    for k, st in enumerate(KNOTS["stops"]):
        for side, x in (("left", 0.03), ("right", ASPECT - 0.03)):
            at = k * KNOTS["change"] + knot_offset(SIDES.index(side), 1)
            out.append({"t": at % knot_loop(), "x": x, "y": 0.5, "side": side, "height": "middle",
                        "period": knot_loop(), "colour": st["screen"]})
    return out


# -- Moving pictures
# Chris, 2026-10-25, with his own pictures: "design a few themes tonight that
# follow these photos, sync them to the lights". A picture theme whose shader
# moves the picture's own pixels (Picture's `motion`, 99-smear.html and
# 99-sky-panes.html) gives each bulb the moving picture beside it.
# tools/picture_lamps.mjs asks the same shader what it draws there every
# half second of a round and writes that track to data/picture_lamps.json.
# Here each track becomes a round the bulb can hold: the fewest colours a
# straight fade between them follows closely, as long as the bulb can play
# them (at most MOST_STEPS steps, no fade slower than the slowest). The page
# draws on the same hour's clock, so the bulbs keep time with it.
PICTURES = json.loads((Path(__file__).resolve().parent.parent / "data" / "picture_lamps.json").read_text())["themes"]
STILL_LOOP = 10.0   # the round of a bulb whose picture hardly changes: short, so its hold is a few steps
STILL_FAR = 6       # a track that never strays this many levels from its mean is one colour
CLOSE = 14.0        # colours stop being added once a fade misses the track by no more than this (plain RGB)
TRIES = 24          # the worst-missed moments tried as the next colour, each round of adding


def _track(text: str) -> list[tuple[int, int, int]]:
    return [_rgb(text[i:i + 6]) for i in range(0, len(text), 6)]


def _mean(track) -> tuple[int, int, int]:
    return tuple(round(sum(c[k] for c in track) / len(track)) for k in range(3))   # type: ignore


def _missed(track, chosen: list[int], j: int) -> float:
    """How far a straight fade between the chosen moments either side of j
    misses the track at j (the round goes round, so the last leads to the
    first)."""
    n = len(track)
    after = next((i for i in chosen if i > j), chosen[0] + n)
    before = next((i for i in reversed(chosen) if i < j), chosen[-1] - n)
    a, b, f = track[before % n], track[after % n], (j - before) / (after - before)
    return math.dist(track[j], [x + (y - x) * f for x, y in zip(a, b)])


def _round(track, chosen: list[int], step: float, loop: float):
    """The round made of the chosen moments, or None when a bulb cannot play
    it: (the second it starts, its keys from 0, its program)."""
    start = chosen[0] * step
    keys = [(round(i * step - start, 3), track[i]) for i in chosen if i * step - start < loop - 1.0]
    # Back to the first colour as the round ends, so the next start is not seen.
    keys.append((loop - 0.4, keys[0][1]))
    try:
        return start, tuple(keys), lampprog.compile_keys(keys, loop)
    except ValueError:
        return None


def picture_round(text: str, step: float, loop: float) -> tuple[float, float, tuple, lampprog.Program]:
    """A bulb's round from its track: (the second of the hour's round it
    starts at, the round's length, its keys from 0, its program)."""
    track = _track(text)
    mean = _mean(track)
    if max(lampprog._far(lampprog.levels(mean), lampprog.levels(c)) for c in track) < STILL_FAR:
        keys = ((0.0, mean), (STILL_LOOP - 0.4, mean))
        return 0.0, STILL_LOOP, keys, lampprog.compile_keys(keys, STILL_LOOP)
    n = len(track)
    bright = max(range(n), key=lambda i: max(track[i]))
    far = max(range(n), key=lambda i: math.dist(track[i], track[bright]))
    chosen, best = sorted({bright, far}), None
    best = _round(track, chosen, step, loop)
    while len(chosen) < lampprog.MOST_STEPS:
        misses = sorted(((_missed(track, chosen, j), j) for j in range(n) if j not in chosen), reverse=True)
        if best and misses[0][0] <= CLOSE:
            break
        for _, j in misses[:TRIES]:
            got = _round(track, sorted(chosen + [j]), step, loop)
            if got:
                chosen, best = sorted(chosen + [j]), got
                break
        else:
            if best:
                break
            chosen = sorted(chosen + [misses[0][1]])     # no one moment makes it playable: take the worst and go on
    if not best:
        keys = ((0.0, mean), (STILL_LOOP - 0.4, mean))
        return 0.0, STILL_LOOP, keys, lampprog.compile_keys(keys, STILL_LOOP)
    start, keys, program = best
    return start, loop, keys, program


def _picture(theme_id: str) -> dict[tuple[int, int], Bulb]:
    spec, out = PICTURES[theme_id], {}
    for b in spec["bulbs"]:
        start, _, keys, program = picture_round(b["track"], spec["step"], spec["loop"])
        out[(b["side"], b["height"])] = Bulb(program, start, keys)
    return out


THEMES = {"64-bounce": _bounce, "65-laser-spin": _laser, "66-orbit": _orbit, "69-clouds": _clouds,
          "07-skyspace": _skyspace, "99-soft-knots": _knots, **{tid: (lambda tid=tid: _picture(tid)) for tid in PICTURES}}
_made: dict[str, dict] = {}
# A theme whose every light, not only the lamp bulbs, wears the screen beside
# it on the same clock: fn(x, y, seconds into the hour) -> plain colour, with
# the TV as the ruler (x 0..1 across, y 0..1 down).
PAINT = {"99-soft-knots": knot_paint}


def covers(theme_id: str | None) -> bool:
    return theme_id in THEMES


def paint(theme_id: str | None):
    """The picture every light of the room wears in this theme, or None
    for a theme whose other lights wear its row of colours."""
    return PAINT.get(theme_id or "")


def bulbs(theme_id: str) -> dict[tuple[int, int], Bulb]:
    """Each bulb's part in a theme, by (side, height): side 0 is the left
    lamp, height 0 the top bulb."""
    if theme_id not in _made:
        _made[theme_id] = THEMES[theme_id]()
    return _made[theme_id]


def place(x: float, y: float, ys=(0.3, 0.8, 1.3)) -> tuple[int, int]:
    """A lamp bulb's (side, height) from where it sits (data/lamps.json:
    the TV is 0..1 across and 0..1 down)."""
    return (0 if x < 0.5 else 1), min(range(len(ys)), key=lambda k: abs(ys[k] - y))


def wall(bulb: Bulb, after_ms: float) -> int:
    """The first beat at or after a moment on the living room PC's clock
    (milliseconds since 1970): a whole number of rounds plus the bulb's
    offset."""
    every, off = bulb.program.loop_ms, round(bulb.offset_s * 1000)
    return math.ceil((after_ms - off) / every) * every + off


def colour(bulb: Bulb, now_ms: float) -> tuple[int, int, int]:
    """The plain colour a bulb shows at a moment of that clock."""
    every = bulb.program.loop_ms
    s = ((now_ms - round(bulb.offset_s * 1000)) % every) / 1000
    return lampprog.plains(tuple(round(ch) for ch in bulb.program.at(s)))


def flashes() -> dict[str, list[dict]]:
    """Every moment a bulb is brightest, by theme, for the check that looks
    at the screen at those moments (tools/super_theme_check.mjs)."""
    out = {"64-bounce": [], "65-laser-spin": laser_passes(), "66-orbit": moon_peaks(), "69-clouds": cloud_passes(),
           "07-skyspace": sky_passes(), "99-soft-knots": knot_passes()}
    for h in bounce_hits():
        if h["side"]:
            out["64-bounce"].append({"t": h["t"], "side": h["side"], "height": HEIGHTS[_height(h["y"])],
                                     "y": h["y"], "colour": h["colour"]})
    return out


if __name__ == "__main__":
    json.dump(flashes(), sys.stdout, indent=1)
    print()
