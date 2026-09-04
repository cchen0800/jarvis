"""Shapes: the one thing Jarvis draws, and he draws it in three dimensions.

Chris, 2026-09-02, on the 3Blue1Brown scenes and the freehand doodles: "i
hate this new feature ... make it so that jarvis can animate and generate 3d
shapes like in auto cad. I want cool stuff like the animations they have at
raves, i want it to blend into the background as well so no outline, just
put it on top of the black like the rest of the screen. This replaces the
doodling as well."

So there is one drawing system now, and this is its grammar. A drawing is a
short list of OBJECTS: a wireframe solid, a lattice (a sphere, a torus, a
surface z = f(x, y)), a curve in space, a field (a floor grid, a cloud of
particles, a tunnel of rings), or one lattice morphing into another. Each
object spins, pulses and glows. The page draws them as light on black: no
card, no ground colour, no border. The lines sit on the same black as the
rest of the screen.

The rule from the card deck holds: **the model supplies data only.** It says
what is in the picture (which shapes, how big, which colour, which way they
turn) and the page owns the camera, the glow, the pacing and every frame. A
model that can send a renderer gives a different-looking screen every time.

Two things are deliberately NOT data, and both are turned into data here:

- A `surface` is written as an expression in x and y ("sin(x*x + y*y)") and a
  `curve` as expressions in t. Asking a model to hand-sample a grid of heights
  is expensive and wrong nine times in ten. The expression never reaches the
  browser: it is parsed here against a whitelist, sampled here, and the page
  receives numbers.
- A solid or a lattice is a NAME ("torus", "icosahedron"), never a vertex
  list. The page builds those; the geometry of a dodecahedron is not a thing
  a model should be trusted to type.

The idle screen draws from here too (`compose`), with no model at all: a
seeded pick from a set of recipes. That replaced a ten-minute cycle of the
deep brain writing a hundred SVG strokes by hand, which took 20 to 85 seconds
a time and now and then came back with a typo in it.
"""
from __future__ import annotations

import ast
import math
import random
import time

from . import style

# The ink. Neon, because the brief is a rave; white, because the brief is
# also AutoCAD. The page maps the names, so a theme change needs no server
# change, and the log stays readable.
PALETTE = ("cyan", "magenta", "violet", "lime", "amber", "red", "blue",
           "white")
DEFAULT_COLOR = "cyan"

# What can be drawn. Grouped because the groups behave differently on the
# page: a solid is a fixed vertex list, a lattice is a u by v grid (which is
# what makes a morph possible), a curve is one long polyline, a field is a
# thing the page keeps generating while it is up.
SOLIDS = ("cube", "tetrahedron", "octahedron", "icosahedron", "dodecahedron")
LATTICES = ("sphere", "torus", "cylinder", "cone", "surface")
CURVES = ("helix", "knot", "curve")
FIELDS = ("grid", "particles", "tunnel")
# A generator is a whole scene the page builds from a seed and a few knobs:
# the model says "a tall dense city, fly down the street", never where a
# tower goes. Chris, 2026-09-03: "giving the capability to build like a
# city. Like three D rendered city."
GENERATORS = ("city",)
KINDS = SOLIDS + LATTICES + CURVES + FIELDS + GENERATORS + ("morph",)
# A morph walks two grids of the same size in step, so both ends have to be
# lattices the page builds itself. A surface has its own grid size.
MORPHABLE = ("sphere", "torus", "cylinder", "cone")

# Where it sits. `bottom` is a band across the bottom fifth of the screen,
# full width, and the default: Chris, 2026-09-03, drawing the line on a
# screenshot, "I wanted to populate the bottom quarter of the screen ... I
# want stuff to populate in there". The corners are the old card footprint
# and keep the middle for the deck (Chris, 2026-09-02: "keep the center
# visible, cause there's good stuff in the center"); `center` is for when
# he asks to see a thing properly, and the deck dims under it.
PLACES = ("bottom", "bottom-right", "bottom-left", "top-right", "top-left", "center")
DEFAULT_PLACE = "bottom"

SPINS = ("x", "y", "z", "xy", "xz", "yz", "xyz", "none")
DEFAULT_SPIN = "xy"
FORMS = ("sphere", "ring", "cube", "spiral")      # how particles are scattered
FLIES = ("street", "skyline", "orbit")            # how the camera takes a city
DEFAULT_FLY = "street"

MAX_OBJECTS = 8
MAX_GRID = 48              # a surface's samples per side
MAX_CURVE_POINTS = 600
MAX_BECAUSE = 160
DEFAULT_HOLD = 60
MAX_HOLD = 600

# --- the expression whitelist ----------------------------------------------
# Parsed, never evaluated as text. Anything outside this grammar is refused,
# not repaired: a surface that silently plots the wrong thing is worse on a
# television than no surface.
_FUNCS = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "exp": math.exp, "log": math.log, "sqrt": math.sqrt,
    "abs": abs, "min": min, "max": max,
    # Floats out, so a floor never hands an int back into a power.
    "floor": lambda v: float(math.floor(v)), "ceil": lambda v: float(math.ceil(v)),
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)
_REACH = 50.0              # a value past this is a pole, drawn as a gap


def _check(node, names: tuple[str, ...]) -> None:
    """Walk the expression and refuse anything that is not arithmetic."""
    if isinstance(node, ast.Expression):
        return _check(node.body, names)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return
        raise ValueError("only numbers")
    if isinstance(node, ast.Name):
        if node.id in names or node.id in _CONSTS:
            return
        raise ValueError(f"unknown name {node.id!r}")
    if isinstance(node, ast.BinOp) and isinstance(node.op, _BINOPS):
        _check(node.left, names)
        return _check(node.right, names)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return _check(node.operand, names)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
            raise ValueError("unknown function")
        if node.keywords:
            raise ValueError("no keyword arguments")
        for a in node.args:
            _check(a, names)
        return
    raise ValueError("not an arithmetic expression")


def _compile(expr: str, names: tuple[str, ...]):
    """An expression in, a function of `names` out, or ValueError.

    A point that cannot be computed (a log of a negative, a division by
    zero, a value off to infinity) returns None rather than poisoning the
    shape: the page draws the pieces that exist and leaves a gap.
    """
    expr = str(expr or "").strip()
    if not expr or len(expr) > 200:
        raise ValueError("an expression is 1 to 200 characters")
    tree = ast.parse(expr, mode="eval")
    _check(tree, names)
    # Every number is a float before it runs. Python raises a big integer to
    # a big integer power exactly, so "9 ** 9 ** 9 ** 9" is a CPU bomb as
    # ints and an instant OverflowError (a gap) as floats.
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, int)
                and not isinstance(node.value, bool)):
            node.value = float(node.value)
    code = compile(tree, "<shape>", "eval")
    env = {"__builtins__": {}, **_FUNCS, **_CONSTS}

    def f(**vars) -> float | None:
        try:
            v = float(eval(code, env, vars))          # noqa: S307 - vetted AST
        except Exception:
            return None
        if v != v or abs(v) > _REACH:
            return None
        return round(v, 4)
    return f


# --- small helpers ------------------------------------------------------------

def _num(v, lo: float, hi: float, fallback: float | None = None):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return fallback
    if v != v or v in (float("inf"), float("-inf")):
        return fallback
    return round(max(lo, min(hi, float(v))), 4)


def _int(v, lo: int, hi: int, fallback: int) -> int:
    got = _num(v, lo, hi, None)
    return fallback if got is None else int(round(got))


def _range(raw, lo: float, hi: float, fallback: list[float]) -> list[float]:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        a, b = _num(raw[0], lo, hi), _num(raw[1], lo, hi)
        if a is not None and b is not None and a < b:
            return [a, b]
    return fallback


def _color(raw) -> str:
    c = str(raw or DEFAULT_COLOR).strip().lower()
    return c if c in PALETTE else DEFAULT_COLOR


def _surface(raw: dict) -> dict | None:
    """A surface z = f(x, y), sampled into a grid of heights."""
    try:
        f = _compile(raw.get("fn"), ("x", "y"))
    except (ValueError, SyntaxError):
        return None
    n = _int(raw.get("n"), 8, MAX_GRID, 24)
    # `xrange`, not `x`: a curve's `x` is an expression, and one key cannot
    # be a string in one kind and a list in another inside one tool schema.
    xr = _range(raw.get("xrange"), -_REACH, _REACH, [-3.0, 3.0])
    yr = _range(raw.get("yrange"), -_REACH, _REACH, [-3.0, 3.0])
    rows = []
    hits = 0
    for j in range(n):
        y = yr[0] + (yr[1] - yr[0]) * j / (n - 1)
        row = []
        for i in range(n):
            x = xr[0] + (xr[1] - xr[0]) * i / (n - 1)
            z = f(x=x, y=y)
            hits += z is not None
            row.append(z)
        rows.append(row)
    if hits < 4:
        return None                     # nothing to see: a pole everywhere
    return {"x": xr, "y": yr, "heights": rows}


def _curve(raw: dict) -> list | None:
    """A curve (x(t), y(t), z(t)), sampled into points. A missing coordinate
    is zero, so a plane curve is written with two expressions."""
    fns = {}
    for name in ("x", "y", "z"):
        expr = raw.get(name)
        if expr is None or expr == "":
            fns[name] = None
            continue
        try:
            fns[name] = _compile(expr, ("t",))
        except (ValueError, SyntaxError):
            return None
    if not any(fns.values()):
        return None
    n = _int(raw.get("n"), 16, MAX_CURVE_POINTS, 240)
    tr = _range(raw.get("trange"), -_REACH, _REACH, [0.0, round(math.tau, 4)])
    pts = []
    hits = 0
    for i in range(n):
        t = tr[0] + (tr[1] - tr[0]) * i / (n - 1)
        p = []
        for name in ("x", "y", "z"):
            f = fns[name]
            v = 0.0 if f is None else f(t=t)
            if v is None:
                p = None
                break
            p.append(v)
        hits += p is not None
        pts.append(p)
    return pts if hits >= 2 else None


def _lattice_params(kind: str, raw: dict, out: dict) -> None:
    if kind == "torus":
        out["tube"] = _num(raw.get("tube"), 0.1, 0.6, 0.35)
    elif kind in ("cylinder", "cone"):
        out["height"] = _num(raw.get("height"), 0.2, 3.0, 1.6)


def _object(raw, depth: int = 0) -> dict | None:
    """One object in, normalised, or None when it cannot be drawn."""
    if isinstance(raw, str):
        raw = {"kind": raw}
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    if kind not in KINDS:
        return None
    out: dict = {"kind": kind, "color": _color(raw.get("color"))}
    spin = str(raw.get("spin") or "").strip().lower()
    # A floor does not turn: it is what everything else turns above. Nor
    # does a city: the camera moves through it instead.
    default_spin = "none" if kind in ("grid", "tunnel", "city") else DEFAULT_SPIN
    out["spin"] = spin if spin in SPINS else default_spin
    out["speed"] = _num(raw.get("speed"), 0.0, 3.0, 1.0)
    out["size"] = _num(raw.get("size"), 0.2, 2.0, 1.0)
    at = raw.get("at")
    if isinstance(at, (list, tuple)) and len(at) == 3:
        vec = [_num(v, -3.0, 3.0, 0.0) for v in at]
        if any(vec):
            out["at"] = vec
    for flag in ("rainbow", "pulse", "faces"):
        if raw.get(flag):
            out[flag] = True

    if kind in LATTICES:
        _lattice_params(kind, raw, out)
        if kind == "surface":
            got = _surface(raw)
            if not got:
                return None
            out.update(got)
    elif kind == "knot":
        out["p"] = _int(raw.get("p"), 1, 9, 2)
        out["q"] = _int(raw.get("q"), 1, 9, 3)
    elif kind == "helix":
        out["turns"] = _int(raw.get("turns"), 1, 12, 5)
    elif kind == "curve":
        pts = _curve(raw)
        if not pts:
            return None
        out["points"] = pts
    elif kind == "grid":
        out["n"] = _int(raw.get("n"), 4, 40, 12)
    elif kind == "particles":
        out["count"] = _int(raw.get("count"), 50, 1500, 400)
        form = str(raw.get("form") or "").strip().lower()
        out["form"] = form if form in FORMS else "sphere"
    elif kind == "tunnel":
        out["rings"] = _int(raw.get("rings"), 6, 40, 16)
        out["sides"] = _int(raw.get("sides"), 3, 64, 12)
    elif kind == "city":
        out["blocks"] = _int(raw.get("blocks"), 4, 24, 10)
        out["height"] = _num(raw.get("height"), 0.3, 2.0, 1.0)
        out["density"] = _num(raw.get("density"), 0.3, 1.0, 0.8)
        out["lights"] = raw.get("lights") is not False
        out["traffic"] = raw.get("traffic") is not False
        fly = str(raw.get("fly") or "").strip().lower()
        out["fly"] = fly if fly in FLIES else DEFAULT_FLY
        # The page seeds its own random from this, so the same city comes
        # back on every poll while it is up and a new one next time.
        out["seed"] = _int(raw.get("seed"), 1, 999999, int(time.time()) % 999999)
    elif kind == "morph":
        if depth:
            return None                 # a morph of morphs is not a thing
        ends = []
        for side in ("from", "to"):
            end = raw.get(side)
            if isinstance(end, str):
                end = {"kind": end}
            if not isinstance(end, dict):
                return None
            k = str(end.get("kind") or "").strip().lower()
            if k not in MORPHABLE:
                return None
            got = _object(dict(end, kind=k), depth + 1)
            if not got:
                return None
            ends.append({key: got[key] for key in ("kind", "tube", "height")
                         if key in got})
        out["from"], out["to"] = ends
    return out


def about(objects: list[dict]) -> str:
    """The drawing in a few words, for the room's own record. "a cyan torus
    knot and a lime grid" is what `room_state` says is on the screen."""
    names = []
    for o in objects:
        kind = o["kind"]
        if kind == "morph":
            name = f"a {o['from']['kind']} becoming a {o['to']['kind']}"
        elif kind == "knot":
            name = "a torus knot"
        elif kind in ("particles", "grid", "tunnel"):
            name = {"particles": "a cloud of particles", "grid": "a floor grid",
                    "tunnel": "a tunnel of rings"}[kind]
        elif kind == "surface":
            name = "a surface"
        elif kind == "city":
            name = "a city"
        else:
            name = ("an " if kind[0] in "aeiou" else "a ") + kind
        colour = "rainbow" if o.get("rainbow") else o["color"]
        names.append(f"{name} in {colour}")
    if len(names) > 1:
        return ", ".join(names[:-1]) + " and " + names[-1]
    return names[0] if names else ""


def normalize(body: dict, now: float | None = None) -> dict:
    """A drawing as the mark layer will carry it.

    Raises ValueError when nothing is drawable, so the caller can say so
    rather than putting nothing on the television and calling it a shape.
    """
    raw = body.get("objects")
    if not isinstance(raw, list) or not raw:
        raise ValueError("a drawing needs a non-empty objects list")
    objects = [o for o in (_object(r) for r in raw[:MAX_OBJECTS]) if o]
    if not objects:
        raise ValueError(
            "no object was drawable: each needs a kind (" + ", ".join(KINDS) +
            "). A surface needs `fn`, an arithmetic expression in x and y; a "
            "curve needs `x`, `y`, `z` expressions in t.")
    try:
        hold = int(body.get("hold") or DEFAULT_HOLD)
    except (TypeError, ValueError):
        hold = DEFAULT_HOLD
    place = str(body.get("place") or body.get("corner") or "").strip().lower()
    return {
        "shape": "shapes",
        "objects": objects,
        "place": place if place in PLACES else DEFAULT_PLACE,
        "about": about(objects),
        "because": style.plain(str(body.get("because") or ""))[:MAX_BECAUSE],
        "hold": max(1, min(MAX_HOLD, hold)),
        "at": now or time.time(),
    }


# --- the idle screen's own hand ---------------------------------------------
# What he draws when nobody asked. No model: a seeded pick from these, with
# the colours and the spin rolled each time, so the screen is never quite the
# same twice and never costs a cent. Each recipe is a function of the random
# source so it can vary itself.

def _r_knot(r: random.Random) -> tuple[str, list]:
    p, q = r.choice([(2, 3), (3, 5), (2, 5), (3, 7), (4, 5)])
    return "a torus knot", [{"kind": "knot", "p": p, "q": q, "spin": "xyz",
                             "rainbow": r.random() < 0.5, "size": 1.1}]


def _r_torus_and_core(r: random.Random) -> tuple[str, list]:
    return "a torus round a sphere", [
        {"kind": "torus", "tube": r.choice([0.25, 0.35, 0.45]), "spin": "xz",
         "faces": r.random() < 0.4},
        {"kind": "sphere", "size": 0.38, "spin": "y", "speed": 1.6,
         "pulse": True}]


def _r_solid_and_dust(r: random.Random) -> tuple[str, list]:
    solid = r.choice(SOLIDS)
    return f"{'an' if solid[0] in 'aeiou' else 'a'} {solid} in a cloud", [
        {"kind": solid, "faces": True, "pulse": True, "spin": "xyz",
         "size": 0.9},
        {"kind": "particles", "count": 500, "form": "ring", "spin": "y",
         "speed": 0.4, "size": 1.6}]


def _r_tunnel(r: random.Random) -> tuple[str, list]:
    return "a tunnel", [
        {"kind": "tunnel", "rings": r.choice([14, 20, 28]),
         "sides": r.choice([4, 6, 8, 12, 32]), "speed": r.choice([0.7, 1.0, 1.4]),
         "rainbow": r.random() < 0.6}]


def _r_ripple(r: random.Random) -> tuple[str, list]:
    fn = r.choice(["sin(sqrt(x*x + y*y) * 2) * exp(-sqrt(x*x + y*y) / 3)",
                   "sin(x) * cos(y)", "cos(x*x + y*y) / 2",
                   "sin(x) + sin(y)", "x*x/6 - y*y/6"])
    return "a rippling surface", [
        {"kind": "surface", "fn": fn, "n": 32, "spin": "y", "speed": 0.5,
         "faces": r.random() < 0.5},
        # The floor sits under the surface and inside the corner: at -1 with
        # size 1.5 its near edge ran off the bottom of the screen.
        {"kind": "grid", "n": 14, "size": 1.3, "at": [0, -0.7, 0]}]


def _r_double_helix(r: random.Random) -> tuple[str, list]:
    turns = r.choice([4, 6, 8])
    return "a double helix", [
        {"kind": "helix", "turns": turns, "spin": "y", "speed": 0.8},
        {"kind": "helix", "turns": turns, "spin": "y", "speed": 0.8,
         "at": [0, 0, 0], "size": 1.0, "color": "magenta"}]


def _r_morph(r: random.Random) -> tuple[str, list]:
    a, b = r.sample(MORPHABLE, 2)
    return f"a {a} becoming a {b}", [
        {"kind": "morph", "from": {"kind": a}, "to": {"kind": b},
         "spin": "xy", "rainbow": r.random() < 0.5}]


def _r_lissajous(r: random.Random) -> tuple[str, list]:
    a, b, c = r.choice([(3, 4, 5), (2, 3, 5), (3, 5, 7), (1, 2, 3)])
    return "a lissajous curve", [
        {"kind": "curve", "x": f"sin({a}*t)", "y": f"sin({b}*t)",
         "z": f"sin({c}*t)", "n": 480, "spin": "xyz", "speed": 0.6,
         "rainbow": True},
        {"kind": "particles", "count": 200, "form": "cube", "size": 1.2,
         "spin": "y", "speed": 0.3}]


def _r_galaxy(r: random.Random) -> tuple[str, list]:
    return "a spiral of particles", [
        {"kind": "particles", "count": 1200, "form": "spiral", "spin": "y",
         "speed": 0.5, "size": 1.4},
        {"kind": "sphere", "size": 0.25, "pulse": True, "color": "white"}]


def _r_nested_solids(r: random.Random) -> tuple[str, list]:
    outer, inner = r.sample(SOLIDS, 2)
    name = (f"{'an' if inner[0] in 'aeiou' else 'a'} {inner} inside "
            f"{'an' if outer[0] in 'aeiou' else 'a'} {outer}")
    return name, [
        {"kind": outer, "spin": "xy", "speed": 0.6, "size": 1.1},
        {"kind": inner, "spin": "yz", "speed": 1.4, "size": 0.55,
         "faces": True, "pulse": True}]


def _r_city(r: random.Random) -> tuple[str, list]:
    return "a city", [
        {"kind": "city", "blocks": r.choice([8, 10, 12, 14]),
         "height": r.choice([0.8, 1.0, 1.3]), "density": r.choice([0.7, 0.8, 0.9]),
         "fly": r.choice(FLIES), "rainbow": r.random() < 0.25,
         "seed": r.randrange(1, 999999)}]


RECIPES = (_r_knot, _r_torus_and_core, _r_solid_and_dust, _r_tunnel,
           _r_ripple, _r_double_helix, _r_morph, _r_lissajous, _r_galaxy,
           _r_nested_solids, _r_city)



def compose(seed: int | float | None = None, avoid: list[str] | None = None,
            hold: int = DEFAULT_HOLD) -> dict:
    """A drawing for the idle screen, with no model involved.

    `avoid` is the recipes drawn recently (the `recipe` names the caller
    logged), so the same one does not come round twice in a row. Returns the
    raw request the mark route takes, so it goes through `normalize` like
    any other; `recipe` rides along for the log and the route ignores it.
    """
    r = random.Random(seed if seed is not None else time.time())
    avoid = {a.lower() for a in (avoid or [])}
    pool = list(RECIPES)
    r.shuffle(pool)
    name, objects = "", []
    for recipe in pool:
        name, objects = recipe(r)
        if name.lower() not in avoid:
            break
    colours = list(PALETTE[:-1])            # white is an accent, not a lead
    r.shuffle(colours)
    for i, o in enumerate(objects):
        o.setdefault("color", colours[i % len(colours)])
    return {"objects": objects, "place": DEFAULT_PLACE, "hold": hold,
            "recipe": name,
            "because": f"nobody asked, so I drew {name} while the room was quiet"}
