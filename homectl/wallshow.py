"""A light show on the living room wall: the two floor lamps and the strip
behind the TV, painted as one moving picture.

Chris, 2026-10-09, with six colour bulbs for the two lamps beside the TV:
"These lights will provide the ability for a very beautiful effect, I want
really vivid and cool light animations."

The bedroom's light show (homectl/lightshow.py) gives each light one colour
and counts the lights off in a row. This wall has more to say than a row: a
column of three bulbs up each side of the TV and fifteen pieces of strip
around it. So a show here is a picture. It is a small pure function: a place
on the wall and the seconds elapsed in, a colour out. Each bulb and each
piece of strip takes the colour of the picture where it sits
(data/lamps.json, data/strips.json), so a wave that leaves the left lamp is
seen crossing the TV and arriving at the right one.

The TV is not part of it. Nothing here opens a page, wakes the screen or
moves its input: the lights play by themselves under whatever he is watching.

How fast each light can follow:

- A strip on the local network takes a colour per piece twenty times a second
  (homectl/strip.py, the "razer" stream).
- A bulb on the local network takes ten colours a second.
- A bulb paired over Matter (homectl/matter.py) takes a colour and a level
  about three times a second and fades between them by itself. It follows
  the picture, a little softer and about half a second behind. The six lamp
  bulbs are such lights since 2026-10-10. A bulb is sent one change at a
  time and the next only after it answers: sent faster, it stops answering.
- A light that only answers through Govee's cloud cannot be sent a picture:
  Govee stops answering a light that gets more than ten changes a minute,
  and every cloud call comes out of the day's 10,000. Such a light plays its
  own moving scene instead (every Govee bulb has "Aurora", "Fire" and sixty
  more built in). One call starts it and the bulb then moves by itself. Each
  bulb moves alone, so the lamps wear the show's colours and motion and are
  not one picture with the strip. The six lamp bulbs (H600B) are such
  lights: on 2026-10-10 none of them answered on the local network.
- A cloud light whose model has no scene for the show takes one colour of
  the picture every eight seconds or so. It drifts. The status names it.

The rules every borrower of the lights keeps (lightshow.py, fxlights.py):

- The room is read first and put back after.
- A light Chris sets by hand in the middle is his. It takes no more of the
  show and is not "put back" over what he chose.
- A show has an end: two hours unless he says, eight at most.
- Nothing flashes fast. The quickest change is a colour hop every half
  second (Party) and a lightning stroke every few seconds (Storm).
- A show that died with the server (a deploy restarts it) is not left on the
  wall: the look from before is kept in var/wallshow.json and put back when
  the server starts.
"""
from __future__ import annotations

import colorsys
import json
import math
import threading
import time

from . import cloud, config, devmode, express, lamps, lan, lights, matter, strip

TICK_S = 0.05           # a strip frame every tick: 20 a second
BULB_EVERY = 2          # a bulb takes every second tick: 10 a second
RESEND_S = 2.0          # a bulb is sent its colour again this often: UDP drops packets
CHECK_EVERY = 4         # ticks between looks at "did he set a light by hand"
FADE_IN_S = 1.5
CROSS_S = 2.0           # one show fades into the next
CLOUD_EACH_S = 8.0      # one cloud light gets a new colour at most this often
CLOUD_GAP_S = 1.5       # and all the cloud lights together, one call per this
CLOUD_FLOOR = 1500      # cloud calls left today below which a show spends no more
MATTER_FADE_S = 0.4     # a Matter bulb fades to each new colour over this long
MATTER_LEAD_S = 0.4     # and is sent the picture this far ahead: its answer takes that long
MATTER_LEVEL_STEP = 3   # a change in level smaller than this is not worth a command
MATTER_MISSES = 4       # this many commands with no answer, and the bulb goes back to the cloud
MATTER_REST_S = 9.0     # the longest a bulb's last command is waited for when the show lets go
SNAPSHOT_WAIT_S = 1.6
DEFAULT_MIN, MIN_MIN, MAX_MIN = 120.0, 0.05, 480.0
DEFAULT = "aurora"
CENTRE = (0.5, 0.5)     # a light with no known place takes the middle of the picture
SAVED_FILE = config.APP_DIR / "var" / "wallshow.json"

RGB = tuple[float, float, float]


# ---------------------------------------------------------------- colour
# Colours here are 0..1 floats, and how bright a colour is counts: (0.5, 0, 0)
# is red at half brightness.

def _c(code: str) -> RGB:
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore


def _clamp(v: float, low: float = 0.0, high: float = 1.0) -> float:
    return low if v < low else high if v > high else v


def _swell(x: float) -> float:
    """A sine mapped to 0..1."""
    return (math.sin(x * 2 * math.pi) + 1) / 2


def _dim(colour: RGB, v: float) -> RGB:
    v = _clamp(v)
    return colour[0] * v, colour[1] * v, colour[2] * v


def _mix(a: RGB, b: RGB, f: float) -> RGB:
    f = _clamp(f)
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f,
            a[2] + (b[2] - a[2]) * f)


def _vivid(colour: RGB, keep: float = 0.45) -> RGB:
    """The same colour with the grey taken out of it. Halfway between two
    strong colours sits a washed-out one (green to violet passes a pale
    blue); this pulls the weakest channel down and scales to full again."""
    low, high = min(colour), max(colour)
    if high <= 0:
        return colour
    cut = low * (1 - keep)
    span = high - cut
    return tuple((ch - cut) / span for ch in colour)  # type: ignore


def _ramp(stops: tuple[RGB, ...], u: float, loop: bool = True) -> RGB:
    """A place along a row of colours, at full brightness. `loop` joins the
    last colour to the first, so u can keep growing; without it u is 0..1
    from the first colour to the last."""
    n = len(stops)
    if loop:
        pos = (u % 1.0) * n
        i = int(pos) % n
        a, b = stops[i], stops[(i + 1) % n]
    else:
        pos = _clamp(u) * (n - 1)
        i = min(int(pos), n - 2)
        a, b = stops[i], stops[i + 1]
    f = pos - int(pos) if pos < n else 1.0
    f = f * f * (3 - 2 * f)
    return _vivid(_mix(a, b, f))


def _rand(i: int, j: int = 0) -> float:
    """A fixed number 0..1 for a pair of whole numbers: the same every run."""
    n = (i * 374761393 + j * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 0xFFFF


def _noise(x: float, y: float = 0.0) -> float:
    """Smooth random hills, 0..1. Unlike a sum of sines it never visibly
    repeats, which is what makes a slow show look alive after an hour."""
    xi, yi = math.floor(x), math.floor(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = _rand(xi, yi) + (_rand(xi + 1, yi) - _rand(xi, yi)) * fx
    bottom = _rand(xi, yi + 1) + (_rand(xi + 1, yi + 1) - _rand(xi, yi + 1)) * fx
    return top + (bottom - top) * fy


# ------------------------------------------------------------------ shows
# Each takes (x, y, t). The TV is the ruler: its screen is 0..1 across and
# 0..1 down, the left lamp stands at x -0.5 and the right one at x 1.46, and
# a lamp's bulbs run from y 0.3 (top) to y 1.3 (bottom). t is seconds.

GREENS = tuple(map(_c, ("00ff5a", "00ff96", "00ffd2", "00d2ff", "32ff78")))
VIOLETS = tuple(map(_c, ("7828ff", "b428ff", "ff28c8", "5a3cff")))


def _ease(v: float) -> float:
    v = _clamp(v)
    return v * v * (3 - 2 * v)


def aurora(x: float, y: float, t: float) -> RGB:
    """Northern lights: green and teal curtains, a violet and pink veil that
    wanders across the wall through them, and bands of brightness that climb
    the lamps."""
    green = _ramp(GREENS, _noise(x * 0.45 + t * 0.04, y * 0.4 - t * 0.05) * 1.6 + t * 0.01)
    violet = _ramp(VIOLETS, _noise(x * 0.4 - t * 0.03 + 40.0, y * 0.5 + t * 0.045) * 1.4)
    veil = _noise(x * 0.75 + t * 0.055 + 20.0, y * 0.35 - t * 0.02)
    colour = _vivid(_mix(green, violet, _ease((veil - 0.52) / 0.16)), keep=0.2)
    curtain = _noise(x * 0.8 - t * 0.07 + 11.0, y * 0.9 + t * 0.21)
    return _dim(colour, 0.3 + 0.7 * curtain ** 1.2)


SUNSET = tuple(map(_c, ("2a14ff", "7a1cff", "e0189a", "ff2a50", "ff5a0a", "ffa814")))


def sunset(x: float, y: float, t: float) -> RGB:
    """A sky after sunset, top to bottom: indigo, violet, pink, orange,
    gold. The bands breathe up and down each lamp."""
    u = (y - 0.1) / 1.4
    u += 0.2 * math.sin(t / 8 + x * 0.7) + 0.07 * math.sin(t / 3.1 + x * 2.3)
    return _dim(_ramp(SUNSET, u, loop=False), 0.72 + 0.28 * _swell(t / 12 + x * 0.15))


OCEAN = tuple(map(_c, ("0018ff", "0050ff", "00a0ff", "00e6ff", "3cffc8")))
FOAM = _c("c8fff5")


def ocean(x: float, y: float, t: float) -> RGB:
    """Waves that roll across the wall from the left lamp to the right:
    deep blue in the trough, cyan and sea green at the crest."""
    wave = _swell(x * 0.42 - t / 5.5 + 0.1 * math.sin(y * 2.2 + t / 2.1))
    swell = _noise(x * 0.7 + t * 0.06, y * 0.6 + t * 0.1)
    colour = _ramp(OCEAN, 0.7 * wave + 0.3 * swell, loop=False)
    colour = _mix(colour, FOAM, (wave - 0.9) * 6)
    return _dim(colour, 0.25 + 0.75 * wave ** 1.4)


LAVA = tuple(map(_c, ("960000", "dc0a00", "ff2800", "ff6e00", "ffc31e")))


def lava(x: float, y: float, t: float) -> RGB:
    """A lava lamp: slow glowing blobs that rise from the bottom bulb to the
    top one, deep red between them."""
    blob = _ease((_noise(x * 1.6 + 3.0, y * 1.25 + t * 0.2) - 0.2) / 0.5)
    return _dim(_ramp(LAVA, blob, loop=False), 0.3 + 0.7 * blob)


NEON = tuple(map(_c, ("ff0a96", "c814ff", "3c32ff", "00c8ff", "00ffdc", "ff0a96")))


def neon(x: float, y: float, t: float) -> RGB:
    """Arcade colours: hot pink, purple, electric blue and cyan chase each
    other across the wall, so the two lamps are never the same colour."""
    u = x * 0.26 + y * 0.1 - t / 9
    return _dim(_ramp(NEON, u), 0.78 + 0.22 * _swell(t / 1.6 - y * 0.35 + x * 0.2))


def rainbow(x: float, y: float, t: float) -> RGB:
    """The whole spectrum, flowing across the wall and up the lamps."""
    return colorsys.hsv_to_rgb((x * 0.3 + y * 0.14 - t / 11) % 1.0, 1.0, 1.0)


FIRE = tuple(map(_c, ("780000", "e61400", "ff4600", "ff8c0a", "ffc83c")))


def fire(x: float, y: float, t: float) -> RGB:
    """A fireplace: every bulb flickers on its own, hotter at the bottom."""
    lick = _noise(x * 3.1 + 5.0, y * 1.5 + t * 1.25)
    gust = _noise(x * 1.3, t * 0.4 + 9.0)
    heat = _clamp(0.1 + lick * (0.6 + 0.6 * gust) + (y - 0.8) * 0.3)
    return _dim(_ramp(FIRE, heat, loop=False), 0.16 + 0.84 * heat ** 1.3)


STORM = tuple(map(_c, ("0a14aa", "1432f0", "5a1eff", "961edc", "1450d2")))
BOLT = _c("d2dcff")
STRIKE_EVERY_S = 5.0


def storm(x: float, y: float, t: float) -> RGB:
    """Dark blue and violet cloud, and now and then lightning: one side of
    the wall goes white for a moment and dies away."""
    cloud_ = _noise(x * 0.9 + t * 0.09, y * 0.6 + t * 0.04)
    heavy = _noise(x * 0.7 - t * 0.05 + 30.0, y * 0.5 + t * 0.07)
    colour = _dim(_ramp(STORM, _ease((cloud_ - 0.15) / 0.7), loop=False), 0.24 + 0.5 * heavy)
    slot = math.floor(t / STRIKE_EVERY_S)
    since = t - (slot * STRIKE_EVERY_S + 0.6 + _rand(slot, 1) * 3.0)
    if 0.0 <= since < 1.3:
        where = -0.5 + _rand(slot, 2) * 2.0
        near = math.exp(-((x - where) ** 2) / 0.45)
        # One stroke, and a weaker one a third of a second after it.
        stroke = math.exp(-since * 5.0) + (0.55 * math.exp(-(since - 0.34) * 6.0) if since > 0.34 else 0.0)
        colour = _mix(colour, BOLT, stroke * (0.3 + 0.7 * near))
    return colour


PARTY = tuple(map(_c, ("ff0050", "ffdc00", "00a0ff", "1eff50", "c832ff",
                       "ff7800", "00f0ff", "ff28b4")))
HOP_S = 0.5


def party(x: float, y: float, t: float) -> RGB:
    """A new colour on every light each half second, loud and soft in turn."""
    step = int(t // HOP_S)
    cell = round(x * 2) * 7 + round(y * 2) * 13
    colour = PARTY[int(_rand(step, cell) * len(PARTY)) % len(PARTY)]
    return _dim(colour, 1.0 if (step + cell) % 2 == 0 else 0.45)


# name -> the picture, the name on the phone's tile, and the tile's colours.
# "scene" is the name of the Govee scene a cloud bulb plays for the show (see
# the top of this file). The names are Govee's, read from the H600B's own
# list on 2026-10-10. They were picked by name: nobody has yet looked at
# Lava next to "Desert" or Neon next to "Technology" and said they match.
SHOWS: dict[str, dict] = {
    "aurora":  {"fn": aurora,  "label": "Aurora",  "colours": ("00ff5a", "00d2ff", "b428ff"),
                "scene": "Aurora"},
    "sunset":  {"fn": sunset,  "label": "Sunset",  "colours": ("7a1cff", "ff2a50", "ffa814"),
                "scene": "Sunset Glow"},
    "ocean":   {"fn": ocean,   "label": "Ocean",   "colours": ("0018ff", "00a0ff", "3cffc8"),
                "scene": "River"},
    "lava":    {"fn": lava,    "label": "Lava",    "colours": ("dc0a00", "ff6e00", "ffc31e"),
                "scene": "Desert"},
    "neon":    {"fn": neon,    "label": "Neon",    "colours": ("ff0a96", "3c32ff", "00ffdc"),
                "scene": "Technology"},
    "rainbow": {"fn": rainbow, "label": "Rainbow", "colours": ("ff0000", "00ff00", "0000ff"),
                "scene": "Rainbow"},
    "fire":    {"fn": fire,    "label": "Fire",    "colours": ("e61400", "ff8c0a", "ffc83c"),
                "scene": "Fire"},
    "storm":   {"fn": storm,   "label": "Storm",   "colours": ("0f0f96", "6420ff", "d2dcff"),
                "scene": "Thunderstorm"},
    "party":   {"fn": party,   "label": "Party",   "colours": ("ff0050", "ffdc00", "00f0ff"),
                "scene": "Dance Party"},
}


def catalogue() -> list[dict]:
    """The shows, for the phone: a name to send back, a label, three colours."""
    return [{"name": name, "label": spec["label"], "colours": list(spec["colours"])}
            for name, spec in SHOWS.items()]


def pick(said: str | None) -> str:
    """The show he means: its name or its label. Nothing is the first one."""
    word = " ".join(str(said or "").strip().lower().split())
    if not word:
        return DEFAULT
    for name, spec in SHOWS.items():
        if word in (name, spec["label"].lower()):
            return name
    raise ValueError(f"No show called {said!r}. Shows: " + ", ".join(SHOWS) + ".")


def rooms() -> list[str]:
    """Where a show can play: a room with floor lamps in it."""
    out: list[str] = []
    for bulb in lamps.bulbs():
        if bulb["room"] not in out:
            out.append(bulb["room"])
    return out


def _room(room: str | None) -> str:
    where = config.resolve_room(room) if room else (rooms() or [config.LIVING_ROOM])[0]
    if where not in rooms():
        raise ValueError(f"There are no lamps for a light show in the {where}.")
    return where


def _seconds(minutes) -> float:
    try:
        mins = float(minutes) if minutes not in (None, "") else DEFAULT_MIN
    except (TypeError, ValueError):
        mins = DEFAULT_MIN
    return max(MIN_MIN, min(MAX_MIN, mins)) * 60


def _bytes(colour: RGB) -> tuple[int, int, int]:
    return tuple(round(_clamp(ch) * 255) for ch in colour)  # type: ignore


def _split(colour: RGB) -> tuple[tuple[int, int, int] | None, int]:
    """A colour as a bulb takes it: the colour at full strength, and a
    brightness from 1 to 100. None for a colour too dark to have a hue."""
    v = _clamp(max(colour))
    if v < 0.004:
        return None, 1
    return _bytes(tuple(ch / v for ch in colour)), max(1, min(100, round(v * 100)))  # type: ignore


def cast(room: str) -> list[dict]:
    """Every light that plays in this room, where it sits, and how fast it
    can follow. The plug is left out: it only switches, and the one thing a
    show does with it is switch it on when a lamp it powers is to play."""
    fake = devmode.faking("lights")
    lays = strip.layouts()
    out = []
    for light in lights.inventory(room=room):
        if light.get("driver") == "kasa":
            continue
        fast = fake or light.get("transport") == "lan"
        lay = lays.get(light["name"])
        if lay and fast:
            out.append({"light": light, "name": light["name"], "fast": True,
                        "points": strip.segment_points(lay)})
        else:
            out.append({"light": light, "name": light["name"], "fast": fast,
                        "matter": None if fast else light.get("matter"),
                        "point": lamps.point(light["name"]) or CENTRE})
    return out


def picture(show: str, t: float, room: str | None = None) -> dict:
    """What a show paints at one moment, without touching a light: {name:
    [r, g, b]} for a bulb and {name: [[r, g, b], ...]} for a strip. For the
    tests and for looking at a show before the bulbs are in."""
    fn = SHOWS[pick(show)]["fn"]
    out = {}
    for member in cast(_room(room)):
        if "points" in member:
            out[member["name"]] = [list(_bytes(fn(x, y, t))) for x, y in member["points"]]
        else:
            out[member["name"]] = list(_bytes(fn(*member["point"], t)))
    return out


# ----------------------------------------------------------------- runner

_lock = threading.Lock()
_runs: dict[str, "_Run"] = {}       # room -> the show playing there
_last: dict[str, dict] = {}         # room -> how its last show ended


def _snapshot(names: list[str]) -> dict:
    """Each light's look, read side by side. A light that has not answered
    when the wait ends is left out: it still plays, and is not put back."""
    saved: dict = {}

    def read(name: str) -> None:
        got = express._snapshot([name])
        if got.get(name, {}).get("reachable", True):
            saved.update(got)

    threads = [threading.Thread(target=read, args=(n,), daemon=True) for n in names]
    for th in threads:
        th.start()
    end = time.time() + SNAPSHOT_WAIT_S
    for th in threads:
        th.join(max(0.0, end - time.time()))
    return dict(saved)


def _plain(look: dict | None) -> dict:
    """The steady colour in a saved look, as a command: what a bulb wears
    in place of a moving scene."""
    look = look or {}
    colour = look.get("color") if isinstance(look.get("color"), dict) else None
    if colour and any(colour.get(ch) for ch in ("r", "g", "b")):
        return {"color": f"{colour.get('r', 0)},{colour.get('g', 0)},{colour.get('b', 0)}"}
    return {"color_temp": look.get("colorTemInKelvin") or 2700}


def _still(name: str, look: dict | None) -> None:
    """End a bulb's own moving scene with one steady colour. A bulb that is
    only switched off keeps its scene, and the next plain "on" would start
    it moving again."""
    plain = _plain(look)
    try:
        light = lights.resolve(name, room=config.EVERYWHERE)
        if devmode.faking("lights") or light.get("transport") != "cloud":
            lights.apply(light, **plain)
        elif "color" in plain:
            r, g, b = lights.parse_colour(plain["color"])
            cloud.control(light["id"], light["model"], "color", {"r": r, "g": g, "b": b})
        else:
            cloud.control(light["id"], light["model"], "colorTem", int(plain["color_temp"]))
    except Exception:
        pass


def _back(name: str, look: dict) -> None:
    mine = lights.claimed_at(name) <= look.get("_claimed_at", 0.0)
    if look.get("_scene") and not look.get("on") and look.get("reachable") and mine:
        _still(name, look)
    express._restore({name: look})


def _restore(saved: dict) -> None:
    """Put every light back at once. A light he set since is skipped by
    express._restore itself."""
    threads = [threading.Thread(target=_back, args=(name, look), daemon=True)
               for name, look in saved.items()]
    for th in threads:
        th.start()
    for th in threads:
        th.join(8)


def _remember(room: str, saved: dict | None) -> None:
    """Keep the look from before the show on disk while it plays."""
    try:
        try:
            kept = json.loads(SAVED_FILE.read_text())
        except (OSError, ValueError):
            kept = {}
        if saved is None:
            kept.pop(room, None)
        else:
            kept[room] = {"at": time.time(), "saved": saved}
        if kept:
            SAVED_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = SAVED_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(kept, default=str))
            tmp.replace(SAVED_FILE)
        else:
            SAVED_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def recover() -> dict:
    """Server start: a show the last server was playing when it stopped never
    put the room back. Do that now, from the look kept on disk."""
    try:
        kept = json.loads(SAVED_FILE.read_text())
    except (OSError, ValueError):
        return {"ok": True, "recovered": []}
    back = []
    for room, row in (kept if isinstance(kept, dict) else {}).items():
        saved = row.get("saved") if isinstance(row, dict) else None
        if not isinstance(saved, dict):
            continue
        if not devmode.faking("lights"):
            try:
                for member in cast(room):
                    if "points" in member and member["name"] in saved:
                        strip.end(member["light"]["ip"])
            except Exception:
                pass
        _restore(saved)
        back.append(room)
    try:
        SAVED_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True, "recovered": back}


class _Run:
    """One show in one room, on its own thread."""

    def __init__(self, room: str, name: str, seconds: float) -> None:
        self.room, self.name = room, name
        self.fn, self.was = SHOWS[name]["fn"], None
        self.cast = cast(room)
        self.live = list(self.cast)
        self.fake = devmode.faking("lights")
        self.halt = threading.Event()
        self.mutex = threading.Lock()
        self.saved: dict = {}
        self.stamp: dict[str, float] = {}       # each light's claim when the show took it
        self.yielded: set[str] = set()
        self.leave: set[str] = set()            # lights a stop must not put back
        self.sent: dict[str, tuple] = {}
        self.scened: dict[str, str] = {}        # a cloud light, and the show whose scene it plays
        self.followers: dict[str, threading.Thread] = {}    # a Matter bulb, and the thread that feeds it
        self.away: set[str] = set()             # cloud lights Govee says are off the Wi-Fi
        self.began = self.switched = time.time()
        self.until = self.began + seconds
        self.frames = 0
        self.cloud_note: str | None = None
        self.thread = threading.Thread(target=self._play, daemon=True,
                                       name=f"wallshow-{room}")

    # -- taking and giving back
    def _take(self, members: list[dict]) -> None:
        """Read these lights, mark them as the show's, and wake them."""
        names = [m["name"] for m in members]
        # A lamp whose plug is off has no power: switch it on, and its bulbs
        # join the show when they are back on the Wi-Fi.
        if any(m["light"].get("group") for m in members):
            lights.power_lamps(self.room)
        saved = _snapshot(names)
        # The show is a room command, so stamp it: any other borrower of
        # these lights lets go. Our own stamp must not block our own
        # restore, so the snapshot carries it.
        lights.claim(names)
        for name in names:
            self.stamp[name] = lights.claimed_at(name)
            if name in saved:
                saved[name]["_claimed_at"] = self.stamp[name]
        with self.mutex:
            self.saved.update(saved)
            _remember(self.room, self.saved)
        for m in members:
            light = m["light"]
            try:
                if "points" in m:
                    lights.apply(light, on=True, brightness=strip.BRIGHTNESS)
                    if not self.fake:
                        time.sleep(0.1)     # see strip.Sync._begin_locked
                        strip.begin(light["ip"])
                elif m["fast"] and not self.fake:
                    lan.turn(light["ip"], True)
                elif m.get("matter"):
                    th = threading.Thread(target=self._follow, args=(m,), daemon=True,
                                          name="wallshow-matter")
                    self.followers[m["name"]] = th
                    th.start()
                elif not m["fast"]:
                    # A bulb's own scene plays at the level the bulb has, so
                    # the level is set first, the way the strip's is.
                    level = {"brightness": 100} if SHOWS[self.name].get("scene") else {}
                    self.away.discard(m["name"])
                    if lights.apply(light, on=True, **level).get("offline"):
                        self.away.add(m["name"])
            except Exception:
                pass
        self._scenes(members)

    def _follow(self, member: dict) -> None:
        """Feed one Matter bulb the picture: its colour and level together,
        then wait for its answer, then the newest colour again. The bulb sets
        the pace, so it is never sent more than it can take."""
        node, name = member["matter"], member["name"]
        last_rgb, last_level, misses = None, None, 0
        if not matter.turn(node, True):
            misses = 1
        while not self.halt.is_set():
            with self.mutex:
                if not any(m is member for m in self.live):
                    return
            now = time.time()
            rgb, level = _split(self._colour(*member["point"], now - self.began + MATTER_LEAD_S, now))
            rgb = rgb or last_rgb or (255, 255, 255)
            new_rgb = rgb if rgb != last_rgb else None
            new_level = level if last_level is None or abs(level - last_level) >= MATTER_LEVEL_STEP else None
            if new_rgb is None and new_level is None:
                self.halt.wait(0.1)
                continue
            if matter.both(node, new_rgb, new_level, fade_s=MATTER_FADE_S):
                misses = 0
                last_rgb = new_rgb or last_rgb
                last_level = new_level if new_level is not None else last_level
                continue
            misses += 1
            if misses >= MATTER_MISSES:
                # The bulb stopped answering here. Govee's cloud still
                # reaches it, so it plays its own scene like a cloud light.
                member["matter"] = None
                self._scenes([member])
                return
            self.halt.wait(0.5)

    def _rest(self, name: str) -> None:
        """Wait for a Matter bulb's last command to be answered, so nothing
        of the show lands on top of what comes next."""
        th = self.followers.pop(name, None)
        if th is not None and th is not threading.current_thread():
            # A bulb's answer can take two seconds. On the first real show
            # (2026-10-10) a two second wait let a late level land after the
            # room was put back, and two bulbs stayed at 66%.
            th.join(MATTER_REST_S)

    def _scenes(self, members: list[dict]) -> None:
        """Start each cloud light's own moving scene for this show. A light
        is marked before its call is made, so the slow colours below never
        land on top of a scene that is about to start."""
        want = SHOWS[self.name].get("scene")
        for m in members:
            name = m["name"]
            if m["fast"] or m.get("matter") or name in self.away or m["light"].get("driver") != "govee":
                continue
            if not want:
                self.scened.pop(name, None)
                continue
            self.scened[name] = self.name
            threading.Thread(target=self._scene, args=(m, self.name, want),
                             daemon=True, name="wallshow-scene").start()

    def _scene(self, member: dict, show: str, want: str) -> None:
        name, light = member["name"], member["light"]
        ok = False
        try:
            if cloud.usage_today()["remaining"] >= CLOUD_FLOOR:
                ok = cloud.scene(light["id"], light["model"], want).get("code") == 200
        except Exception:
            ok = False
        with self.mutex:
            if not ok:
                # No such scene for this model, or Govee said no: the light
                # takes the picture's colour slowly instead.
                if self.scened.get(name) == show:
                    self.scened.pop(name, None)
            elif name in self.saved and not self.saved[name].get("_scene"):
                self.saved[name]["_scene"] = True
                _remember(self.room, self.saved)

    def _let_go(self, member: dict, before: dict | None = None) -> None:
        """He set this light by hand: it leaves the show wearing what he
        asked for. A frame can land on top of his command in the moment
        between the two, so what he asked for is sent once more. A bulb in
        its own scene keeps moving unless it is given a colour, so a change
        that names none (a brightness) gets the colour from before the show."""
        name, light = member["name"], member["light"]
        self.yielded.add(name)
        self._rest(name)
        if "points" in member:
            if self.fake:
                devmode.end_segments([name])
            else:
                strip.end(light["ip"])
        look = dict(lights.claimed_look(name) or {})
        if (self.scened.pop(name, None) and look.get("on") is not False
                and not (look.get("color") or look.get("color_temp"))):
            look.update(_plain(before))
        if look:
            try:
                lights.apply(light, **look)
            except Exception:
                pass

    def _check_claims(self) -> None:
        with self.mutex:
            taken = [m for m in self.live
                     if lights.claimed_at(m["name"]) > self.stamp.get(m["name"], 0.0)]
            before = {}
            for m in taken:
                self.live.remove(m)
                before[m["name"]] = self.saved.pop(m["name"], None)
            if taken:
                _remember(self.room, self.saved)
        for m in taken:
            self._let_go(m, before.get(m["name"]))

    def switch(self, name: str, seconds: float) -> None:
        """Another show, without stopping: the old picture fades into the
        new one, and a light he had taken back joins in again."""
        now = time.time()
        with self.mutex:
            back = [m for m in self.cast if m["name"] in self.yielded]
            staying = list(self.live)
            self.was, self.fn, self.name = self.fn, SHOWS[name]["fn"], name
            self.switched, self.until = now, now + seconds
        self._scenes(staying)
        if back:
            self._take(back)
            with self.mutex:
                for m in back:
                    self.yielded.discard(m["name"])
                    self.live.append(m)

    # -- the picture
    def _colour(self, x: float, y: float, t: float, now: float) -> RGB:
        colour = self.fn(x, y, t)
        if self.was is not None:
            f = (now - self.switched) / CROSS_S
            if f < 1.0:
                colour = _mix(self.was(x, y, t), colour, f)
            else:
                self.was = None
        if t < FADE_IN_S:
            colour = _dim(colour, t / FADE_IN_S)
        return colour

    def _play(self) -> None:
        try:
            self._take(self.live)
            slow_at, slow_i, tick = 0.0, 0, 0
            self.began = time.time()
            while not self.halt.is_set():
                now = time.time()
                t = now - self.began
                if now >= self.until:
                    break
                if tick % CHECK_EVERY == 0:
                    self._check_claims()
                with self.mutex:
                    live = list(self.live)
                if not live:
                    break
                sim: dict = {}
                for m in live:
                    name, light = m["name"], m["light"]
                    if "points" in m:
                        cols = [_bytes(self._colour(x, y, t, now)) for x, y in m["points"]]
                        if self.fake:
                            sim[name] = {"segments": cols, "points": m["points"]}
                        else:
                            strip.frame(light["ip"], cols)
                    elif m["fast"] and tick % BULB_EVERY == 0:
                        rgb, level = _split(self._colour(*m["point"], t, now))
                        last = self.sent.get(name, (None, None, 0.0))
                        rgb = rgb or last[0] or (255, 255, 255)
                        stale = now - last[2] > RESEND_S
                        if self.fake:
                            sim[name] = {"rgb": rgb, "brightness": level}
                        else:
                            if stale or rgb != last[0]:
                                lan.color(light["ip"], *rgb, repeat=1)
                            if stale or level != last[1]:
                                lan.brightness(light["ip"], level, repeat=1)
                        if stale or (rgb, level) != last[:2]:
                            self.sent[name] = (rgb, level, now)
                if sim:
                    devmode.show_frame(sim)
                slow = [m for m in live if not m["fast"] and not m.get("matter")
                        and m["name"] not in self.away
                        and self.scened.get(m["name"]) != self.name]
                if slow and now >= slow_at:
                    slow_at = now + max(CLOUD_GAP_S, CLOUD_EACH_S / len(slow))
                    self._cloud(slow[slow_i % len(slow)], t, now)
                    slow_i += 1
                tick += 1
                self.frames = tick
                self.halt.wait(max(0.0, self.began + tick * TICK_S - time.time()))
        finally:
            self._end()

    def _cloud(self, member: dict, t: float, now: float) -> None:
        """One colour to one cloud light, off the frame clock: the call
        takes about a second and the other lights must not wait for it."""
        try:
            if cloud.usage_today()["remaining"] < CLOUD_FLOOR:
                self.cloud_note = "Govee's daily limit is nearly spent, so the slow lights hold their colour"
                return
        except Exception:
            return
        # This light holds each colour for seconds, so it must not be handed
        # a moment that lasts a tenth of one (a lightning stroke). Of five
        # moments across the time it will hold, it gets the middle one by
        # brightness.
        moments = sorted((self._colour(*member["point"], t + CLOUD_EACH_S * k / 4, now)
                          for k in range(5)), key=max)
        rgb, _ = _split(moments[2])
        if rgb is None:
            return
        light = member["light"]
        threading.Thread(
            target=lambda: cloud.control(light["id"], light["model"], "color",
                                         {"r": rgb[0], "g": rgb[1], "b": rgb[2]}),
            daemon=True, name="wallshow-cloud").start()

    def _end(self) -> None:
        with self.mutex:
            live, saved = list(self.live), dict(self.saved)
            self.live = []
        for name in list(self.followers):
            self._rest(name)
        for m in live:
            if "points" in m:
                try:
                    if self.fake:
                        devmode.end_segments([m["name"]])
                    else:
                        strip.end(m["light"]["ip"])
                except Exception:
                    pass
        playing = {m["name"] for m in live}
        for name in self.leave:
            look = saved.pop(name, None)
            if name in self.scened and name in playing:
                _still(name, look)
        # A bulb that did not answer when the show began has no look to go
        # back to. It must still stop moving.
        for m in live:
            if m["name"] in self.scened and m["name"] not in saved and m["name"] not in self.leave:
                _still(m["name"], None)
        _restore(saved)
        _remember(self.room, None)
        with _lock:
            if _runs.get(self.room) is self:
                _runs.pop(self.room, None)
                _last[self.room] = {"show": self.name, "ended": time.time(),
                                    "frames": self.frames}


def start(show: str | None = None, room: str | None = None, minutes=None) -> dict:
    """Put a show on. A show already playing in the room fades into the new
    one, and the room still goes back to how it looked before the first."""
    name, where, secs = pick(show), _room(room), _seconds(minutes)
    with _lock:
        run = _runs.get(where)
    if run is not None and run.thread.is_alive() and not run.halt.is_set():
        previous = run.name
        run.switch(name, secs)
        if run.thread.is_alive() and not run.halt.is_set():
            return dict(status(where), started=True, switched_from=previous)
        run.thread.join(8)          # it ended while the next one was being asked for
    with _lock:
        run = _Run(where, name, secs)
        if not run.cast:
            return {"ok": False, "error": f"No light in the {where} can play a show."}
        _runs[where] = run
        run.thread.start()
    return dict(status(where), started=True)


def stop(room: str | None = None, leave=(), timeout: float = 8.0) -> dict:
    """End the room's show and put its lights back. `leave` names lights the
    caller is about to set itself (a look), which are not put back first."""
    where = _room(room)
    with _lock:
        run = _runs.get(where)
    if run is None or not run.thread.is_alive():
        return {"ok": True, "was_running": False}
    run.leave.update(leave)
    run.halt.set()
    if run.thread is not threading.current_thread():
        run.thread.join(timeout)
    return {"ok": True, "was_running": True, "show": run.name,
            "restored": not run.thread.is_alive()}


def showing(room: str | None = None) -> bool:
    try:
        where = _room(room)
    except ValueError:
        return False
    with _lock:
        run = _runs.get(where)
    return bool(run and run.thread.is_alive())


def status(room: str | None = None) -> dict:
    """What the phone draws: the shows, which one is on, and which lights
    cannot keep up."""
    where = _room(room)
    with _lock:
        run = _runs.get(where)
    out: dict = {"ok": True, "room": where, "shows": catalogue(), "running": False,
                 "show": None}
    if run is not None and run.thread.is_alive() and not run.halt.is_set():
        members = run.cast
        out.update(running=True, show=run.name, label=SHOWS[run.name]["label"],
                   remaining=round(max(0.0, run.until - time.time())),
                   yielded=sorted(run.yielded), frames=run.frames)
        if run.cloud_note:
            out["note"] = run.cloud_note
    else:
        try:
            members = cast(where)
        except Exception:
            members = []
    out["lights"] = [m["name"] for m in members]
    own = set(run.scened) if out["running"] else set()
    away = set(run.away) if out["running"] else set()
    out["own"] = [m["name"] for m in members if m["name"] in own]
    out["away"] = [m["name"] for m in members if m["name"] in away]
    out["slow"] = [m["name"] for m in members
                   if not m["fast"] and not m.get("matter") and m["name"] not in own | away]
    if out["own"]:
        out["scene"] = SHOWS[run.name].get("scene")
    return out


def wait(room: str | None = None, timeout: float = 10.0) -> None:
    """For the tests: block until the room's show has ended."""
    with _lock:
        run = _runs.get(_room(room))
    if run and run.thread is not threading.current_thread():
        run.thread.join(timeout)
