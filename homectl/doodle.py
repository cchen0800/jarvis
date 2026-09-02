"""Freehand doodles: the one kind of markup a model writes that the screen
renders as-is, so the grammar lives here and nowhere else.

A doodle is Jarvis's own hand on the TV: a stick figure, an arrow, a bad
cat, a graph of Chris's day. It rides the mark layer (`stage.mark`), so it
draws over whatever is showing and the screen underneath never changes. The
page draws it stroke by stroke and fades it after `hold`.

The model writes SVG path data (`M10 10 L90 90`) in a 100 by 100 square that
sits centred on the screen. Path data is the whole reason this module
exists: it is text the page hands straight to an SVG `d` attribute, so the
only characters allowed out of here are the ones path data is made of. No
angle brackets, no quotes, no `url(`, no letters outside the command set. A
stroke that breaks the grammar is dropped, not repaired; a doodle with
nothing drawable left is refused.

Every doodle carries a `because`. When Chris asks "what are you doing?",
the room reads that line back rather than letting the model explain itself
after the fact (README: report what happened, not what was intended).
"""
from __future__ import annotations

import re
import time

from . import style

# Named after the OS palette in ui/src/os.css; the page maps names to ink.
# Names travel, hex does not, so the log stays readable and a theme change
# needs no server change.
PALETTE = ("chalk", "ink", "coral", "azure", "peri", "flame", "blush")
DEFAULT_COLOR = "chalk"          # the marker the mark layer already uses

MAX_STROKES = 120                # a drawing with layers, not a render
MAX_PATH_CHARS = 1200            # a long curve, not a whole picture in one d
MAX_CAPTION = 80
MAX_BECAUSE = 160
DEFAULT_HOLD = 10                # a doodle earns more than a mark's 6
MAX_HOLD = 60
DEFAULT_WIDTH = 5                # pixels; the page keeps widths in pixels
MAX_WIDTH = 10

# Path data and only path data: command letters, numbers, separators.
_PATH = re.compile(r"^[MmZzLlHhVvCcSsQqTtAa0-9,.\s+\-]+$")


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
        width = int(raw.get("width") or DEFAULT_WIDTH)
    except (TypeError, ValueError):
        width = DEFAULT_WIDTH
    out = {"d": d, "color": color, "width": max(1, min(MAX_WIDTH, width))}
    # A fill turns an outline into a shape, which is most of the distance
    # between a stick figure and a drawing. Only palette colours, and the
    # keys ride along only when asked for, so a plain sketch stays small.
    fill = str(raw.get("fill") or "").strip().lower()
    if fill in PALETTE:
        out["fill"] = fill
        try:
            opacity = float(raw.get("opacity", 1.0))
        except (TypeError, ValueError):
            opacity = 1.0
        out["opacity"] = round(max(0.1, min(1.0, opacity)), 2)
    return out


def normalize(body: dict, now: float | None = None) -> dict:
    """A doodle request as the mark layer will carry it.

    Raises ValueError when nothing drawable survives, so the caller can tell
    the model plainly instead of drawing a blank."""
    raw = body.get("strokes")
    if not isinstance(raw, list) or not raw:
        raise ValueError("doodle needs a non-empty strokes list")
    strokes = [s for s in (_stroke(r) for r in raw[:MAX_STROKES]) if s]
    if not strokes:
        raise ValueError("no stroke was drawable: strokes are SVG path data "
                         "such as 'M10 10 L90 90', in a 0-100 square")
    try:
        hold = int(body.get("hold") or DEFAULT_HOLD)
    except (TypeError, ValueError):
        hold = DEFAULT_HOLD
    return {
        "shape": "doodle",
        "strokes": strokes,
        "caption": style.plain(str(body.get("caption") or ""))[:MAX_CAPTION],
        "because": style.plain(str(body.get("because") or ""))[:MAX_BECAUSE],
        "hold": max(1, min(MAX_HOLD, hold)),
        "at": now or time.time(),
    }
