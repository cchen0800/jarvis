"""Changes that glide instead of jump.

Chris, 2026-10-28: make the lights feel premium. Every look, every off and
every hand-back after a show used to be a cut: the light jumped to its new
colour in one step. Good setups fade every change (Philips Hue: 0.4 s on
every command; Lutron: 0.75 s up, 2.5 s down). He said yes to "the bedroom
fades", for both rooms.

How each light glides:
- **A light on the local Wi-Fi** (the bedroom bulb, the bars, both TV strips)
  has no fade of its own. A thread here sends it small steps, about ten a
  second, from what it was last sent (`lan.last`) to the new look. Any other
  command for the light stops the glide (`lan.claim`).
- **A lamp bulb over Matter** fades by itself (`transitionTime`). A level and
  a colour sent into each other's fade lose one (design/LAMPS.md), so the
  level fades first and the colour follows once it has landed
  (`lights._apply_matter`).
- **The Arch lamp and the plug** are on Govee's cloud or a switch: they still
  jump.

A glide down to off leaves the light at its lowest level. The level it had
is kept here (`var/fade_resume.json`), and the next "on" that names no level
gets it back, so a light faded off never comes back at 1 %.
"""
from __future__ import annotations

import json
import math
import threading
import time

from . import config, lan

# Chris, 2026-12-02: "make the light transition faster". Halved or more
# from 1.0 / 2.5 / 2.0, near Hue's own 0.4 s. Again on 2026-12-18 ("I want
# no latency between a button press and the lights", then "Try a shorter
# fade"): 0.4 / 1.0 / 0.5 to 0.25 / 0.5 / 0.3. The same day, "lights
# instant": a look he picks, and All on or off, is a cut now. 0 means no
# glide everywhere (lights.apply, presets._glide). A lamp bulb still takes
# its level, then its colour after matter.GAP_S, because sent together it
# draws only one of them.
LOOK_S = 0.0             # a look he picks: no glide
OFF_S = 0.0              # a look that turns a light off: no glide
HANDBACK_S = 1.0         # a show, an effect or the video sync gives a light back
CLOCK_S = 60.0           # a look the clock picks: slow enough to go unseen
GOODNIGHT_S = 15 * 60.0  # good night: the room dims while he falls asleep
STREAM_OUT_S = 1.0       # a strip's stream glides to the look before it ends

STEP_S = 0.1             # the shortest gap between two steps of a glide
MAX_STEPS = 240          # a long glide takes fewer, wider steps
TRUST_S = 30 * 60.0      # what a light was sent this recently is where it is
LONG_S = 10.0            # a glide this long is a mood, and keeps its length on a lamp bulb
MATTER_MAX_S = 0.3       # a lamp bulb's short fade, so the level and the colour both land quickly

RESUME_FILE = config.APP_DIR / "var" / "fade_resume.json"
_resume_lock = threading.Lock()
_read_lock = threading.Lock()

# A lamp bulb's glide comes in two parts (the level, then the colour). Each
# change for a bulb takes a new number here, and the second part goes only
# if no newer change came in the meantime.
_turns: dict[str, int] = {}
_turns_lock = threading.Lock()


def take(name: str) -> int:
    """A new turn for a light by name. A glide holding an older one stops."""
    with _turns_lock:
        _turns[name] = _turns.get(name, 0) + 1
        return _turns[name]


def holds(name: str, turn_no: int) -> bool:
    return _turns.get(name, 0) == turn_no


def cancel(names) -> None:
    """Stop every glide on these lights: a show is taking them."""
    for name in names:
        take(name)


# ------------------------------------------------------------- the level to come back to

def _resume_all() -> dict:
    try:
        return json.loads(RESUME_FILE.read_text())
    except Exception:
        return {}


def remember(name: str, level: int | None) -> None:
    """The level a light had before it glided off."""
    if not level or int(level) <= 1:
        return
    with _resume_lock:
        data = _resume_all()
        data[name] = int(level)
        try:
            RESUME_FILE.parent.mkdir(parents=True, exist_ok=True)
            RESUME_FILE.write_text(json.dumps(data))
        except Exception:
            pass


def forget(name: str) -> None:
    with _resume_lock:
        data = _resume_all()
        if data.pop(name, None) is not None:
            try:
                RESUME_FILE.write_text(json.dumps(data))
            except Exception:
                pass


def resume_level(name: str) -> int | None:
    return _resume_all().get(name)


# ------------------------------------------------------------- colour

def ease(f: float) -> float:
    """Slow out, slow in: a glide that starts and lands softly."""
    f = max(0.0, min(1.0, f))
    return f * f * (3 - 2 * f)


def level_at(a: float, b: float, f: float) -> float:
    """A level part way from a to b, as the eye sees it. A plain straight line
    spends most of a dim-down looking bright and then drops at the end."""
    la, lb = (max(a, 0.0) / 100) ** (1 / 3), (max(b, 0.0) / 100) ** (1 / 3)
    return 100 * (la + (lb - la) * f) ** 3


def kelvin_rgb(kelvin: float) -> tuple[int, int, int]:
    """A white as a colour, near enough for the steps of a glide. The last step
    is the real white."""
    t = max(1000.0, min(40000.0, float(kelvin))) / 100
    if t <= 66:
        r, g = 255.0, 99.4708025861 * math.log(t) - 161.1195681661
    else:
        r = 329.698727446 * (t - 60) ** -0.1332047592
        g = 288.1221695283 * (t - 60) ** -0.0755148492
    if t >= 66:
        b = 255.0
    elif t <= 19:
        b = 0.0
    else:
        b = 138.5177312231 * math.log(t - 10) - 305.0447927307
    return tuple(max(0, min(255, round(v))) for v in (r, g, b))


def _lab(rgb) -> tuple[float, float, float]:
    lin = [((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92 for c in rgb]
    l = (0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]) ** (1 / 3)
    m = (0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]) ** (1 / 3)
    s = (0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _rgb(lab) -> tuple[int, int, int]:
    L, A, B = lab
    l, m, s = ((L + 0.3963377774 * A + 0.2158037573 * B) ** 3,
               (L - 0.1055613458 * A - 0.0638541728 * B) ** 3,
               (L - 0.0894841775 * A - 1.2914855480 * B) ** 3)
    lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    out = []
    for c in lin:
        c = max(0.0, min(1.0, c))
        c = 1.055 * c ** (1 / 2.4) - 0.055 if c > 0.0031308 else 12.92 * c
        out.append(max(0, min(255, round(c * 255))))
    return tuple(out)


def mix(a, b, f: float) -> tuple[int, int, int]:
    """Two colours mixed round the colour wheel the short way (OKLCh), as the
    screensaver mixes. A straight mix of blue and amber is grey in the
    middle; this one passes through pink. A white has no hue of its own, so
    it takes the other colour's."""
    if f <= 0:
        return tuple(int(c) for c in a)
    if f >= 1:
        return tuple(int(c) for c in b)
    (La, Aa, Ba), (Lb, Ab, Bb) = _lab(a), _lab(b)
    ca, cb = math.hypot(Aa, Ba), math.hypot(Ab, Bb)
    ha, hb = math.atan2(Ba, Aa), math.atan2(Bb, Ab)
    if ca < 0.02:
        ha = hb
    if cb < 0.02:
        hb = ha
    turn = (hb - ha + math.pi) % (2 * math.pi) - math.pi
    hue, chroma = ha + turn * f, ca + (cb - ca) * f
    return _rgb((La + (Lb - La) * f, chroma * math.cos(hue), chroma * math.sin(hue)))


# ------------------------------------------------------------- a light on the local Wi-Fi

def _as_look(st: dict) -> dict | None:
    """A light's own answer (lan.status) as the glide's start."""
    if not isinstance(st, dict) or st.get("brightness") is None:
        return None
    colour = st.get("color") if isinstance(st.get("color"), dict) else {}
    rgb = tuple(int(colour.get(k, 0)) for k in ("r", "g", "b"))
    kelvin = st.get("colorTemInKelvin") or None
    look = {"on": bool(st.get("onOff")), "brightness": int(st["brightness"]),
            "rgb": rgb if any(rgb) and not kelvin else None, "kelvin": kelvin}
    if look["rgb"] is None and look["kelvin"] is None:
        look["kelvin"] = 4000
    return look


def _start(ip: str) -> dict | None:
    """Where a light is now: what it was last sent, or its own answer."""
    got = lan.last(ip)
    if (got and time.time() - got.get("at", 0) < TRUST_S and got.get("on") is not None
            and got.get("brightness") and (got.get("rgb") or got.get("kelvin"))):
        return got
    with _read_lock:
        try:
            st = lan.status(ip)
        except Exception:
            st = None
    look = _as_look(st)
    if look and got:
        # The answer, and anything sent since that the light did not report.
        for key in ("on", "brightness"):
            if got.get(key) is not None and look.get(key) is None:
                look[key] = got[key]
    return look


def _shade(look: dict) -> tuple[int, int, int]:
    return tuple(look["rgb"]) if look.get("rgb") else kelvin_rgb(look.get("kelvin") or 4000)


def glide(light: dict, on: bool | None = None, brightness: int | None = None,
          rgb: tuple[int, int, int] | None = None, kelvin: int | None = None,
          seconds: float = LOOK_S) -> list[str]:
    """Start a glide on one light on the local Wi-Fi, and answer what it will
    set. The steps go in a thread of their own, so a look answers at once."""
    ip = light["ip"]
    turn_no = lan.claim(ip)
    want = {"on": on, "brightness": brightness, "rgb": rgb, "kelvin": kelvin}
    threading.Thread(target=_run, args=(light["name"], ip, turn_no, want, float(seconds)),
                     daemon=True, name="fade-lan").start()
    labels = []
    if on is False:
        labels.append("off")
    else:
        if on is True or brightness is not None or rgb or kelvin:
            labels.append("on")
        if brightness is not None:
            labels.append(f"brightness={int(brightness)}")
        if rgb:
            labels.append("color={:02x}{:02x}{:02x}".format(*rgb))
        elif kelvin is not None:
            labels.append(f"{int(kelvin)}K")
    return labels


def _jump(ip: str, turn_no: int, want: dict) -> None:
    """No start to glide from: the plain change, as before fades."""
    if want["on"] is False:
        lan.turn(ip, False, glide=turn_no)
        return
    lan.turn(ip, True, glide=turn_no)
    if want["brightness"] is not None:
        lan.brightness(ip, want["brightness"], glide=turn_no)
    if want["rgb"]:
        lan.color(ip, *want["rgb"], glide=turn_no)
    elif want["kelvin"] is not None:
        lan.color_temp(ip, want["kelvin"], glide=turn_no)


def _overruled(name: str, asked: float, want: dict) -> bool:
    """Has another program set this light since a long glide began? A turn
    (lan.claim) is known only inside one program. On 2026-12-25 the clock's
    60 second glide ran in the watcher while his All off went through the
    server, and the glide lit the room again. The record of what each light
    was last told (lights.claim) is a file every program writes."""
    from . import lights
    if lights.claimed_at(name) <= asked:
        return False
    look = lights.claimed_look(name)
    if look.get("on") is False or want["on"] is False:
        return (look.get("on") is False) != (want["on"] is False)
    if look.get("brightness") is not None and want["brightness"] is not None \
            and int(look["brightness"]) != int(want["brightness"]):
        return True
    if look.get("color"):
        return not want["rgb"] or tuple(lights.parse_colour(look["color"])) != tuple(want["rgb"])
    return look.get("color_temp") is not None and look["color_temp"] != want["kelvin"]


def _run(name: str, ip: str, turn_no: int, want: dict, seconds: float) -> None:
    try:
        _glide(name, ip, turn_no, want, seconds)
    except Exception:
        pass


def _glide(name: str, ip: str, turn_no: int, want: dict, seconds: float) -> None:
    asked = time.time()
    start = _start(ip)
    if not lan.holds(ip, turn_no):
        return
    if start is None:
        _jump(ip, turn_no, want)
        return
    going_off = want["on"] is False
    if going_off and not start.get("on"):
        lan.turn(ip, False, glide=turn_no)      # already dark: make sure, and no more
        return
    from_level = start["brightness"] if start.get("on") else 1
    if going_off:
        remember(name, start["brightness"])
        to_level = 1
    else:
        to_level = want["brightness"] if want["brightness"] is not None else start["brightness"]
    from_rgb = _shade(start)
    if want["rgb"]:
        to_rgb, white = tuple(want["rgb"]), None
    elif want["kelvin"] is not None:
        to_rgb, white = kelvin_rgb(want["kelvin"]), int(want["kelvin"])
    else:
        to_rgb, white = from_rgb, start.get("kelvin") if not start.get("rgb") else None
    both_white = white is not None and start.get("kelvin") and not start.get("rgb")
    if not start.get("on"):
        # A dark light comes on at its lowest level already in the new
        # colour, so it never shows its old colour first.
        from_rgb = to_rgb
        lan.brightness(ip, 1, glide=turn_no)
        if white is not None:
            lan.color_temp(ip, white, glide=turn_no)
        else:
            lan.color(ip, *to_rgb, glide=turn_no)
        lan.turn(ip, True, glide=turn_no)
    long = seconds >= LONG_S
    steps = max(1, min(MAX_STEPS, int(seconds / STEP_S)))
    gap = seconds / steps
    sent_level, sent_colour = None, None
    began = time.time()
    for i in range(1, steps):
        time.sleep(max(0.0, began + i * gap - time.time()))
        if not lan.holds(ip, turn_no) or (long and _overruled(name, asked, want)):
            return
        f = ease(i / steps)
        level = max(1, min(100, round(level_at(from_level, to_level, f))))
        if level != sent_level and level != from_level:
            if not lan.brightness(ip, level, repeat=1, glide=turn_no):
                return
            sent_level = level
        if both_white:
            # Two whites: walk the temperature itself, so it stays a real white.
            a, b = 1e6 / start["kelvin"], 1e6 / white
            k = round(1e6 / (a + (b - a) * f) / 10) * 10
            if k != sent_colour:
                if not lan.color_temp(ip, k, repeat=1, glide=turn_no):
                    return
                sent_colour = k
        elif from_rgb != to_rgb:
            rgb = mix(from_rgb, to_rgb, f)
            if rgb != sent_colour:
                if not lan.color(ip, *rgb, repeat=1, glide=turn_no):
                    return
                sent_colour = rgb
    time.sleep(max(0.0, began + seconds - time.time()))
    if not lan.holds(ip, turn_no) or (long and _overruled(name, asked, want)):
        return
    # The last step is the look itself, sent twice like any change.
    if going_off:
        lan.brightness(ip, 1, glide=turn_no)
        lan.turn(ip, False, glide=turn_no)
        return
    lan.brightness(ip, to_level, glide=turn_no)
    if white is not None:
        lan.color_temp(ip, white, glide=turn_no)
    elif want["rgb"] or from_rgb != to_rgb:
        lan.color(ip, *to_rgb, glide=turn_no)
