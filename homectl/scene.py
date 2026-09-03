"""Scenes: the second thing Jarvis draws on an idle screen, in Manim's voice.

Chris, 2026-09-02, after seeing a first attempt in 3D: "no I want animations
that look more like 3blue1brown animations." So this is not a world of
solids. It is the thing 3Blue1Brown actually does, which is 2D mathematics
that draws itself: axes, a curve tracing left to right, a vector swinging
round, a grid shearing, one shape morphing into another.

Three facts from Manim's own source shape everything here, and none of them
is a guess (manimlib/default_config.yml, manim/utils/rate_functions.py):

- **The frame is 8 units tall.** Manim's world is y in [-4, 4] and, at 16:9,
  x in about [-7.1, 7.1]. Using the same numbers means the model's instinct
  for "put it at (3, 2)" lands where it would land in a 3Blue1Brown video.
- **The palette is exact.** BLUE_C #58C4DD, TEAL_C #5CD0B3, GREEN_C #83C167,
  YELLOW_D #F4D345, GOLD_C #F0AC5F, RED_C #FC6255, PURPLE_C #9A72AC on a
  near-black ground. Names travel and hex does not, so the names live here
  and the page owns the ink.
- **The easing is the signature**, and it belongs to the page. `smooth` is a
  sigmoid with inflection 10, not a cubic, which is why everything in those
  videos sits so long at both ends of a move.

The rule from the doodle and the card deck holds hardest here: **the model
supplies data only.** It says what is in the picture and in what order; the
page owns the pacing, the easing, the ink and every frame. A model that can
send a renderer gives a different-looking screen every time.

One thing is deliberately NOT data. A graph is written as an expression
("sin(x) * exp(-x/4)"), because asking a model to hand-sample sixty points is
both expensive and wrong nine times in ten. The expression never reaches the
browser: it is parsed here against a whitelist, sampled here, and what the
page receives is a list of points like everything else. An expression is
code; points are data.
"""
from __future__ import annotations

import ast
import math
import time

from . import style

# Manim's own colours, at the C weight the videos mostly use. The page maps
# the names, so a theme change needs no server change.
PALETTE = ("blue", "teal", "green", "yellow", "gold", "red", "maroon",
           "purple", "pink", "grey", "white")
DEFAULT_COLOR = "white"

# Manim's frame: 8 units tall, 16:9 wide. Everything is stated in these.
FRAME_H = 8.0
FRAME_W = 14.22
REACH_X = FRAME_W / 2 + 2      # a little room to enter from off screen
REACH_Y = FRAME_H / 2 + 2

KINDS = ("axes", "grid", "graph", "line", "vector", "dot", "circle",
         "polygon", "label", "morph")

# Where it sits. Chris, 2026-09-02: "make the animations more at the bottom
# corner or top right of the screen and keep the center visible, cause
# there's good stuff in the center." So a scene is a small screen in a
# corner, not a takeover: the deck keeps the middle and he keeps reading it.
# Same vocabulary as the browser panel, because the room should only have
# one word for a corner. It is `corner` and not `at`, which cost an hour:
# every mark already carries `at`, and that one is the clock. The page read
# a unix timestamp as an anchor and put the scene in the default corner,
# which is the one corner the CSS never names.
ANCHORS = ("bottom-right", "bottom-left", "top-right", "top-left")
DEFAULT_ANCHOR = "bottom-right"

# How a thing arrives. Manim's four, in its words: Create draws an outline on,
# Write is Create for text, FadeIn appears, GrowFromCenter scales up.
ARRIVALS = ("draw", "write", "fade", "grow")
DEFAULT_ARRIVAL = "draw"

MAX_STEPS = 24            # a scene, not a lecture
MAX_POINTS = 240          # samples per curve, plenty at 1080p
# No caption. Chris, 2026-09-02: "the animations always have like words at the
# bottom. It should just be the animation." The line described the picture it
# sat under, which is the one thing a picture does not need. Labels INSIDE the
# frame stay: those name an axis or a curve, they do not narrate.
MAX_LABEL = 48
MAX_NAME = 60
MAX_BECAUSE = 160
DEFAULT_HOLD = 40
MAX_HOLD = 600
MAX_WIDTH = 10

# --- the expression whitelist ----------------------------------------------
# Parsed, never evaluated as text. Anything outside this grammar is not
# repaired, it is refused: a graph that silently plots the wrong thing is
# worse on a television than no graph.
_FUNCS = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "exp": math.exp, "log": math.log, "sqrt": math.sqrt,
    "abs": abs, "floor": math.floor, "ceil": math.ceil,
    "min": min, "max": max,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)


def _check(node) -> None:
    """Walk the expression and refuse anything that is not arithmetic."""
    if isinstance(node, ast.Expression):
        return _check(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return
        raise ValueError("only numbers")
    if isinstance(node, ast.Name):
        if node.id == "x" or node.id in _CONSTS:
            return
        raise ValueError(f"unknown name {node.id!r}")
    if isinstance(node, ast.BinOp) and isinstance(node.op, _BINOPS):
        _check(node.left)
        return _check(node.right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return _check(node.operand)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
            raise ValueError("unknown function")
        if node.keywords:
            raise ValueError("no keyword arguments")
        for a in node.args:
            _check(a)
        return
    raise ValueError("not an arithmetic expression")


def _sample(expr: str, lo: float, hi: float, n: int) -> list[list[float]]:
    """An expression in, points out. Nothing else leaves this function.

    A point that cannot be computed (a log of a negative, a division by zero,
    a value off the top of the world) breaks the curve rather than poisoning
    it: the page draws the pieces that exist, which is what Manim does with a
    discontinuity too.
    """
    tree = ast.parse(expr, mode="eval")
    _check(tree)
    code = compile(tree, "<graph>", "eval")
    env = {"__builtins__": {}, **_FUNCS, **_CONSTS}
    out: list[list[float]] = []
    n = max(2, min(MAX_POINTS, n))
    for i in range(n):
        x = lo + (hi - lo) * i / (n - 1)
        try:
            y = float(eval(code, env, {"x": x}))       # noqa: S307 - vetted AST
        except Exception:
            out.append([])                              # a break in the curve
            continue
        if y != y or abs(y) > REACH_Y * 4:
            out.append([])
            continue
        out.append([round(x, 4), round(y, 4)])
    return out


# --- the grammar ------------------------------------------------------------

def _num(v, lo: float, hi: float, fallback: float | None = None):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return fallback
    if v != v or v in (float("inf"), float("-inf")):
        return fallback
    return round(max(lo, min(hi, float(v))), 4)


def _point(raw) -> list[float] | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    x = _num(raw[0], -REACH_X, REACH_X)
    y = _num(raw[1], -REACH_Y, REACH_Y)
    return None if x is None or y is None else [x, y]


def _points(raw, limit: int = MAX_POINTS) -> list[list[float]]:
    if not isinstance(raw, (list, tuple)):
        return []
    return [p for p in (_point(r) for r in raw[:limit]) if p]


def _range(raw, lo: float, hi: float, fallback: list[float]) -> list[float]:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        a, b = _num(raw[0], lo, hi), _num(raw[1], lo, hi)
        if a is not None and b is not None and a < b:
            return [a, b]
    return fallback


def _color(raw) -> str:
    c = str(raw or DEFAULT_COLOR).strip().lower()
    return c if c in PALETTE else DEFAULT_COLOR


def _curve(raw) -> list[list[float]] | None:
    """The points of a graph or a polygon, however it was described.

    An expression is sampled here so the page never sees one. A list of
    points is taken as it is. Anything else is not a curve.
    """
    if not isinstance(raw, dict):
        return None
    if isinstance(raw.get("points"), list):
        pts = _points(raw["points"])
        return pts or None
    expr = str(raw.get("fn") or raw.get("of") or "").strip()
    if not expr:
        return None
    span = _range(raw.get("x"), -REACH_X, REACH_X, [-FRAME_W / 2, FRAME_W / 2])
    try:
        return _sample(expr, span[0], span[1], int(raw.get("samples") or 120))
    except Exception:
        return None


def _step(raw) -> dict | None:
    """One thing that happens, normalised, or None when it cannot be drawn."""
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    if kind not in KINDS:
        return None
    out: dict = {"kind": kind, "color": _color(raw.get("color"))}
    arrival = str(raw.get("in") or "").strip().lower()
    out["in"] = arrival if arrival in ARRIVALS else DEFAULT_ARRIVAL
    width = _num(raw.get("width"), 1, MAX_WIDTH)
    if width:
        out["width"] = width

    if kind in ("axes", "grid"):
        out["x"] = _range(raw.get("x"), -REACH_X, REACH_X, [-6, 6])
        out["y"] = _range(raw.get("y"), -REACH_Y, REACH_Y, [-3.5, 3.5])
        step = _num(raw.get("step"), 0.1, 10, 1.0)
        out["step"] = step or 1.0
        if kind == "grid":
            # The transforming grid is the one 3Blue1Brown move everybody
            # recognises, so it is a first-class step rather than a picture
            # of a grid: a 2x2 matrix, applied over the arrival.
            m = raw.get("matrix")
            if isinstance(m, (list, tuple)) and len(m) == 4:
                got = [_num(v, -8, 8) for v in m]
                if all(v is not None for v in got):
                    out["matrix"] = got
    elif kind == "graph":
        pts = _curve(raw)
        if not pts or not any(pts):
            return None
        out["points"] = pts
    elif kind in ("line", "vector"):
        a, b = _point(raw.get("from")), _point(raw.get("to"))
        if a is None or b is None:
            return None
        out["from"], out["to"] = a, b
    elif kind == "dot":
        at = _point(raw.get("at"))
        if at is None:
            return None
        out["at"] = at
        out["r"] = _num(raw.get("r"), 0.02, 1.0, 0.08)
    elif kind == "circle":
        at = _point(raw.get("at"))
        r = _num(raw.get("r"), 0.05, REACH_Y * 2)
        if at is None or r is None:
            return None
        out["at"], out["r"] = at, r
        if raw.get("fill"):
            out["fill"] = True
    elif kind == "polygon":
        pts = _points(raw.get("points"), limit=64)
        if len(pts) < 2:
            return None
        out["points"] = pts
        if raw.get("fill"):
            out["fill"] = True
    elif kind == "label":
        at = _point(raw.get("at"))
        text = style.plain(str(raw.get("text") or "")).strip()
        if at is None or not text:
            return None
        out["at"], out["text"] = at, text[:MAX_LABEL]
        out["in"] = "write"
        out["size"] = _num(raw.get("size"), 0.12, 1.2, 0.34)
    elif kind == "morph":
        # The other signature move: one shape becomes another rather than
        # being replaced. Both sides are resampled to the same length here,
        # so the page only has to walk two lists in step.
        a, b = _curve(raw.get("from")), _curve(raw.get("to"))
        a = [p for p in (a or []) if p]
        b = [p for p in (b or []) if p]
        if len(a) < 2 or len(b) < 2:
            return None
        n = min(MAX_POINTS, max(len(a), len(b)))
        out["from"], out["to"] = _resample(a, n), _resample(b, n)
        out["in"] = "draw"

    label = style.plain(str(raw.get("label") or "")).strip()
    if label:
        out["label"] = label[:MAX_LABEL]
    return out


def _resample(points: list[list[float]], n: int) -> list[list[float]]:
    """`n` points along the same shape, so two shapes can be walked in step.

    Straight along the list rather than by arc length. A morph between two
    curves sampled the same way is what the eye reads as one thing changing;
    matching by distance costs more and looks the same on a television.
    """
    if len(points) == n:
        return points
    out = []
    for i in range(n):
        t = i * (len(points) - 1) / (n - 1)
        lo = int(t)
        hi = min(lo + 1, len(points) - 1)
        f = t - lo
        out.append([round(points[lo][0] + (points[hi][0] - points[lo][0]) * f, 4),
                    round(points[lo][1] + (points[hi][1] - points[lo][1]) * f, 4)])
    return out


def normalize(body: dict, now: float | None = None) -> dict:
    """A scene as the mark layer will carry it.

    Raises ValueError when nothing is drawable, so the caller can say so
    rather than putting an empty coordinate plane on the television.
    """
    raw = body.get("steps")
    if not isinstance(raw, list) or not raw:
        raise ValueError("a scene needs a non-empty steps list")
    steps = [s for s in (_step(r) for r in raw[:MAX_STEPS]) if s]
    if not steps:
        raise ValueError(
            "no step was drawable: each needs a kind (" + ", ".join(KINDS) +
            ") and the fields that kind takes. A graph needs `fn` (an "
            "arithmetic expression in x) or `points`.")
    try:
        hold = int(body.get("hold") or DEFAULT_HOLD)
    except (TypeError, ValueError):
        hold = DEFAULT_HOLD
    corner = str(body.get("corner") or body.get("at") or "").strip().lower()
    return {
        "shape": "scene",
        "scene": style.plain(str(body.get("scene") or ""))[:MAX_NAME],
        "corner": corner if corner in ANCHORS else DEFAULT_ANCHOR,
        "steps": steps,
        "because": style.plain(str(body.get("because") or ""))[:MAX_BECAUSE],
        "hold": max(1, min(MAX_HOLD, hold)),
        "at": now or time.time(),
    }
