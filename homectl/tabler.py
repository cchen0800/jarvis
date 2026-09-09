"""A vocabulary for the doodle: 4,231 line icons, named in plain English.

Chris, 2026-09-08: "I like the doodles that were also representative of
things that were going on in this world, as if it was a custom doodle every
time."

The 13 hand-written recipes in homectl/doodle.py cannot do that, because a
recipe is a fern and today is not. What a topical doodle needs is a
VOCABULARY -- a few thousand things that can be named and drawn -- and then
the drawing is a matter of picking three of them and arranging them.

Tabler (https://tabler.io/icons, MIT) is that vocabulary. It is 24 by 24
line art drawn for a 2px pen with round caps, which is why it survives the
doodle renderer: `ui/src/doodle.js` gives every path a taper, a tremor and
rounded corners, so a clean icon comes out looking like somebody drew it.
Feed a filled or a detailed icon set through the same pen and you get clip
art with the shakes.

Nothing here knows what a doodle is. It answers two questions:

    find("rain cloud")            -> "cloud-rain"
    strokes("cloud-rain", 30, 40, 26)  -> ["M7 18a4.6 ...", ...]

`find` matters more than it looks. The model cannot be handed 4,231 names in
a tool schema, so it names things the way a person would ("a rocket", "stock
chart going down") and this turns that into an icon or into nothing. Nothing
is a fine answer: the caller draws it freehand instead.
"""
from __future__ import annotations

import json
import pathlib
import re

_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "tabler.json"
_ICONS: dict[str, list[str]] | None = None
_WORDS: dict[str, frozenset[str]] = {}

GRID = 24.0                # the box every Tabler icon is drawn in

# Words a person says that Tabler files under something else. Short on
# purpose: this is a nudge list, not a thesaurus, and every entry here is one
# somebody actually missed.
SYNONYMS = {
    "money": "coin", "cash": "cash", "stocks": "chart-line", "market": "chart-line",
    "news": "news", "storm": "cloud-storm", "rain": "cloud-rain",
    "snow": "snowflake", "hot": "temperature-plus", "cold": "temperature-minus",
    "car": "car", "phone": "device-mobile", "tv": "device-tv",
    "computer": "device-desktop", "laptop": "device-laptop", "ai": "robot",
    "bitcoin": "currency-bitcoin", "dollar": "currency-dollar",
    "vote": "checkbox", "election": "checkbox", "war": "shield",
    "space": "rocket", "launch": "rocket", "sleep": "moon", "run": "run",
    "gym": "barbell", "knee": "bone", "workout": "barbell",
    "meeting": "users", "email": "mail", "deal": "briefcase",
    "birthday": "cake", "music": "music",
    "code": "code", "bug": "bug", "outage": "plug-off", "down": "trending-down",
    "up": "trending-up", "flight": "plane", "quake": "activity",
    "fire": "flame", "flood": "droplet", "heat": "sun", "chip": "cpu",
    "wildfire": "flame", "smoke": "flame", "blaze": "flame",
    "ev": "car", "ai": "robot", "tv": "device-tv",
    "television": "device-tv", "hurricane": "cloud-storm", "bicycle": "bike",
    "stock": "chart-line", "chart": "chart-line", "graph": "chart-line",
    "law": "gavel", "court": "gavel", "lawsuit": "gavel", "ruling": "gavel",
    "oil": "gas-station", "fuel": "gas-station", "earthquake": "activity",
    "ballot": "checkbox", "police": "shield", "shop": "building-store",
    "store": "building-store", "rain": "cloud-rain", "snow": "cloud-snow",
}

# Icons whose names are ordinary English words and which draw nothing a
# person would recognise as a subject. A headline scanner picking these is
# how "a coffee shop on the corner" became a shop, an arrow and a rounded
# corner. They are still reachable by asking for them exactly.
VAGUE = frozenset("""
devices line point square circle rectangle oval polygon layout grid columns
rows border baseline spacing overlap section container component current
location target focus frame box tag label list menu app apps window windows
tool tools settings adjustments dots dashboard forms input select toggle
slider progress loader blur contrast shadow copy paste cut drag pointer
click hand cursor status version history version-control
""".split())
# Whole families of them. A name starting with one of these is a widget.
VAGUE_PREFIX = ("corner-", "join-", "arrow-", "arrows-", "chevron-", "caret-",
                "layout-", "baseline-", "border-", "text-", "align-", "sort-",
                "filter-", "columns-", "rows-", "grid-", "spacing-", "radius-",
                "square-", "circle-", "rectangle-", "letter-", "number-",
                "math-", "brand-", "carambola", "ikosaedr", "point-")

# A qualifier in a name is Tabler saying "this is the fancy variant".
# "cloud" should win over "cloud-computing" for the word "cloud".
_NOISE = frozenset({"filled", "2", "3", "4", "x", "plus", "minus", "check",
                    "heart", "star", "bolt", "cog", "pin", "search", "share",
                    "up", "down", "left", "right", "code", "dollar", "exclamation",
                    "question", "pause", "play", "cancel", "edit"})


def _forms(w: str) -> list[str]:
    """The word, and the shapes of it Tabler might have filed it under.

    Tabler names things in the singular and the infinitive; a headline does
    neither. "satellites", "launches" and "scanning" all have to reach
    "satellite", "launch" and "scan".
    """
    out = [w]
    if len(w) > 4 and w.endswith("ies"):
        out.append(w[:-3] + "y")
    if len(w) > 4 and w.endswith("es"):
        out.append(w[:-2])
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        out.append(w[:-1])
    if len(w) > 5 and w.endswith("ing"):
        out += [w[:-3], w[:-3] + "e"]
    if len(w) > 4 and w.endswith("ed"):
        out += [w[:-2], w[:-1]]
    return list(dict.fromkeys(out))


def vague(name: str) -> bool:
    """True when the name is a user-interface widget rather than a thing."""
    return name in VAGUE or name.startswith(VAGUE_PREFIX)


def _load() -> dict[str, list[str]]:
    global _ICONS
    if _ICONS is None:
        _ICONS = json.loads(_FILE.read_text())
        for name in _ICONS:
            _WORDS[name] = frozenset(name.split("-"))
    return _ICONS


def names() -> list[str]:
    return sorted(_load())


def has(name: str) -> bool:
    return name in _load()


def find(query: str, strict: bool = False) -> str | None:
    """The nearest icon to what a person said, or None.

    None is a real answer, not a failure: an icon that is only nearly the
    thing asked for is worse on a television than a gap. So a query has to
    share a whole word with a name to match at all.

    `strict` is for the headline scanner, which is reading words nobody chose
    for it. It takes only an exact name, a synonym, or a name whose every
    word the query supplied, and it refuses the widget families outright. A
    model asking for "rocket" wants the closest thing there is; a scanner
    reading "round the block" wants nothing.
    """
    icons = _load()
    q = re.sub(r"[^a-z0-9 ]+", " ", str(query or "").lower())
    words = [w for w in q.split() if w not in ("a", "an", "the", "of", "and")]
    if not words:
        return None
    forms = [_forms(w) for w in words]
    slug = "-".join(words)
    if slug in icons and not (strict and vague(slug)):
        return slug
    if not (strict and len(words) > 1):
        for fs in forms:                  # a word Tabler files elsewhere
            for f in fs:
                if f in SYNONYMS and SYNONYMS[f] in icons:
                    return SYNONYMS[f]
    singles = "-".join(f[-1] for f in forms)
    if singles in icons and not (strict and vague(singles)):
        return singles
    if strict and len(words) > 1:
        # A pair of words gets the exact name or nothing. Scoring a pair let
        # one word of it carry the match and swallow the other: "rain
        # flooding" scored `flood` on the second word and the rain was never
        # drawn. Single words fall through to the scorer below.
        return None
    want = {f for fs in forms for f in fs}
    best, score = None, 0.0
    for name, have in _WORDS.items():
        shared = want & have
        if not shared:
            continue
        if strict and (vague(name) or shared != have):
            continue                      # every word of the name, or nothing
        # How much of what was asked for is here, minus what came along with
        # it. `cloud` beats `cloud-computing` for "cloud"; `cloud-rain` beats
        # both for "rain cloud".
        s = len(shared) / len(words) - 0.14 * len(have - want - _NOISE)
        if len(have) == len(shared) == len(words):
            s += 1.0                       # every word, and nothing spare
        if s > score:
            best, score = name, s
    return best if score >= 0.5 else None


# --- placing one on the page -------------------------------------------------
# Tabler paths are one absolute `M` followed by relative commands, so a
# uniform scale and a shift means scaling every number and moving only the
# first pair. The full grammar is written out anyway: an icon set that adds
# an absolute `L` one day should not silently draw in the wrong place.
_NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
_TOKEN = re.compile(r"([A-Za-z])|" + _NUM.pattern)
# x: scale and shift by tx. y: scale and shift by ty. d: a delta, scale only.
# f: an arc flag, r: an arc's x-axis rotation. Neither moves under a uniform
# scale, and rounding either one would draw a different arc.
_ARGS = {
    "M": "xy", "m": "dd", "L": "xy", "l": "dd", "H": "x", "h": "d",
    "V": "y", "v": "d", "C": "xyxyxy", "c": "dddddd", "S": "xyxy",
    "s": "dddd", "Q": "xyxy", "q": "dddd", "T": "xy", "t": "dd",
    "A": "ddrffxy", "a": "ddrffdd", "Z": "", "z": "",
}


def _n(v: float) -> str:
    return f"{round(v, 2):g}"


def transform(d: str, k: float, tx: float, ty: float) -> str:
    """Scale path data by k and shift it, keeping it as path data."""
    out, cmd, args = [], "", []

    def flush() -> None:
        if not cmd:
            return
        spec = _ARGS.get(cmd)
        if spec is None:                  # a command this does not understand
            raise ValueError(f"unhandled path command {cmd!r}")
        out.append(cmd)
        if not spec:
            return
        for i, v in enumerate(args):
            slot = spec[i % len(spec)]
            # After the first group, an `M` run is implicit `L` and an `m` run
            # implicit `l`. Both keep the same slots, so nothing to do.
            if slot == "x":
                out.append(_n(v * k + tx))
            elif slot == "y":
                out.append(_n(v * k + ty))
            elif slot == "d":
                out.append(_n(v * k))
            else:
                out.append(_n(v))
        args.clear()

    for m in _TOKEN.finditer(d):
        if m.group(1):
            flush()
            cmd = m.group(1)
        else:
            args.append(float(m.group(0)))
    flush()
    return " ".join(out)


def strokes(name: str, x: float = 50.0, y: float = 50.0,
            size: float = 30.0) -> list[str]:
    """One icon as path data, centred on (x, y) and `size` units across, in
    the 0-100 square a doodle is drawn in. Empty when there is no such icon."""
    paths = _load().get(name)
    if not paths:
        return []
    k = float(size) / GRID
    return [transform(d, k, x - size / 2, y - size / 2) for d in paths]
