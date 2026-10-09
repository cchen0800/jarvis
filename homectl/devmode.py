"""The simulated room: run the whole agent on a laptop with no hardware.

Set JARVIS_PROFILE=dev and every actuator stops reaching for the real room.
Lights, the TV and Spotify record what they were asked to do instead of doing
it, and web/room.html draws the result. The brain, the tools, the prompts and
the web pages are all real. Only the last inch is fake.

This exists because the MacBook and the Mini share a wifi, a Govee account and
a Spotify account. An un-sandboxed local run is not a test, it is a second
Jarvis in the same bedroom: doubled announcements, a tug of war over the
speaker, and both machines eating one daily cloud quota.

The simulated state is deliberately the same shape the real modules return, so
nothing downstream can tell the difference.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from collections import deque

from . import config, lamps

PROFILE = (config.ENV.get("JARVIS_PROFILE")
           or os.environ.get("JARVIS_PROFILE", "")).strip().lower()
ACTIVE = PROFILE == "dev"

# Which parts of the room to let through to the real hardware anyway. Comma
# separated in JARVIS_DEV_REAL, e.g. "lights" to watch the real bulbs move
# while the TV and Spotify stay simulated.
_REAL = {p.strip().lower() for p in
         (config.ENV.get("JARVIS_DEV_REAL")
          or os.environ.get("JARVIS_DEV_REAL", "")).split(",") if p.strip()}


def faking(part: str) -> bool:
    """True when this subsystem should be simulated rather than driven."""
    return ACTIVE and part not in _REAL


# The real apartment, so scene names and light names resolve exactly as they
# do on the Mini. `kind` is how the simulator draws it, not a Govee concept.
SEED = [
    {"name": "Chris Light Bars",    "model": "H6056", "kind": "bars"},
    {"name": "RGBIC TV Backlight",  "model": "H6167", "kind": "strip"},
    {"name": "Bedroom bulb",        "model": "H6008", "kind": "bulb"},
    {"name": "Living room lamp",    "model": "H6008", "kind": "bulb"},
    {"name": "living room TV light", "model": "H6168", "kind": "strip"},
]
KINDS = {"H6056": "bars", "H6167": "strip", "H6168": "strip", "H6008": "bulb",
         "H600B": "bulb", "EP10": "plug"}

# Not a Govee device, so it is never in the account cache and has to be added
# on its own. It switches and nothing else, which is the point of simulating
# it: a scene that asks the whole room for a colour has to cope with a light
# that cannot have one.
PLUGS = [
    {"name": "Living room ikea lamp", "model": "EP10", "kind": "plug",
     "supports": ["turn"], "driver": "kasa"},
]

# The six bulbs in the two living room floor lamps (data/lamps.json). Added
# on their own, like the plug: the simulated room has them whether or not the
# Govee account's list does yet. `lamp`, `x` and `y` are for the drawing.
LAMP_BULBS = [{"name": b["name"], "model": "H600B", "kind": "bulb",
               "lamp": b["lamp"], "x": b["x"], "y": b["y"]}
              for b in lamps.bulbs()]

_COND = threading.Condition()
_VERSION = 1
_LIGHTS: dict[str, dict] = {}
_TV: dict = {"power": False, "input": None, "app": None, "brightness": 102,
             "volume": 20, "muted": False}
# The pretend TV's firmware name, and how it numbers its audio service: the
# same numbers as the real one (homectl/firetv.py _AUDIO). A test changes
# AUDIO_SHIFT to play a firmware that numbers them another way.
TV_FIRMWARE = "pretend/tv/tv:9/TEST/1:user/release-keys"
AUDIO_SHIFT = 0
_MUSIC: dict = {"playing": False, "track": None, "artist": None,
                "art": None, "volume": 40, "device": None}
_SAID: deque = deque(maxlen=40)
_EVENTS: deque = deque(maxlen=200)


def _seed() -> None:
    """Prefer the Mini's real device cache when it has been copied over, so a
    light added to the room shows up here without a code change."""
    items = list(SEED)
    try:
        raw = json.loads(config.CACHE_FILE.read_text())
        rows = raw.get("devices") if isinstance(raw, dict) else raw
        if isinstance(rows, dict):
            rows = rows.get("data", [])
        found = [{"name": r["deviceName"], "model": r.get("model", ""),
                  "kind": KINDS.get(r.get("model", ""), "bulb")}
                 for r in config.own_devices(rows or []) if r.get("deviceName")]
        if found:
            items = found
    except Exception:
        pass
    known = {d["name"] for d in items}
    items = items + [d for d in PLUGS if d["name"] not in known]
    # A bulb the account already lists keeps its place there, with the
    # lamp it is in and its spot on the wall added.
    spots = {d["name"]: d for d in LAMP_BULBS}
    items = [dict(spots[d["name"]], **d) if d["name"] in spots else d for d in items]
    items = items + [d for d in LAMP_BULBS if d["name"] not in known]
    items = [d for d in items if not config.light_hidden(d["name"])]
    for i, d in enumerate(items):
        _LIGHTS[d["name"]] = {
            "name": d["name"], "id": f"DEV:{i:02d}", "model": d["model"],
            "kind": d.get("kind") or KINDS.get(d["model"], "bulb"),
            "transport": "sim", "ip": None,
            "supports": d.get("supports",
                              ["turn", "brightness", "color", "colorTem"]),
            "driver": d.get("driver", "govee"),
            "on": False, "brightness": 60, "rgb": [255, 170, 90],
            "kelvin": None,
        }
        _LIGHTS[d["name"]]["room"] = config.room_of(d["name"]) or config.DEFAULT_ROOM
        for key in ("lamp", "x", "y"):
            if key in d:
                _LIGHTS[d["name"]][key] = d[key]


_seed()


def _bump(kind: str, detail: dict, log: bool = True) -> None:
    global _VERSION
    _VERSION += 1
    if log:
        _EVENTS.append({"t": time.time(), "kind": kind, **detail})
    _COND.notify_all()


def _blackbody(k: int) -> tuple[float, float, float]:
    """Tanner Helland's blackbody approximation, unnormalised."""
    t = max(1000, min(40000, int(k))) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else (
            138.5177312231 * math.log(t - 10) - 305.0447927307)
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255.0
    return (max(1.0, r), max(1.0, g), max(1.0, b))


# sRGB's white point is D65, so 6500 K is the temperature that should come out
# as pure white. Raw blackbody puts 6500 K at a visibly warm cream, which made
# "5000 K, bright neutral" render as amber and hid what deep_work looks like.
_D65 = _blackbody(6500)


def kelvin_to_rgb(k: int) -> list[int]:
    """A colour temperature as sRGB, normalised so 6500 K is white.

    Most presets set a temperature rather than a colour, so this conversion is
    what the simulator actually shows for nearly every scene."""
    ratios = [c / w for c, w in zip(_blackbody(k), _D65)]
    scale = 255.0 / max(ratios)
    return [int(max(0, min(255, v * scale))) for v in ratios]


# --- what the fake actuators call -------------------------------------------

def light_names() -> list[str]:
    return list(_LIGHTS)


def inventory() -> list[dict]:
    with _COND:
        return [{k: v for k, v in d.items()
                 if k in ("name", "id", "model", "transport", "ip",
                          "supports", "driver")}
                for d in _LIGHTS.values()]


def apply_light(name: str, on=None, brightness=None, color=None,
                color_temp=None) -> dict:
    """Record a light change and report it in the real apply() shape."""
    from . import lights as _lights
    if brightness is not None and int(brightness) <= 0:
        on, brightness = False, None
    applied = []
    with _COND:
        light = _LIGHTS.get(name)
        if light is None:
            return {"light": name, "via": "sim", "applied": [],
                    "errors": [f"no simulated light {name!r}"], "ok": False}
        # Same rule the real one uses: setting anything implies turning on.
        if on is True or (on is None and (brightness is not None
                                          or color or color_temp)):
            light["on"] = True
            applied.append("on")
        if brightness is not None:
            light["brightness"] = max(1, min(100, int(brightness)))
            applied.append(f"brightness={light['brightness']}")
        if color:
            light["rgb"] = list(_lights.parse_colour(color))
            light["kelvin"] = None
            applied.append(f"color={color}")
        if color_temp is not None:
            light["kelvin"] = int(color_temp)
            light["rgb"] = kelvin_to_rgb(int(color_temp))
            applied.append(f"{color_temp}K")
        if on is False:
            light["on"] = False
            applied.append("off")
        _bump("light", {"name": name, "applied": applied})
    return {"light": name, "via": "sim", "applied": applied,
            "errors": [], "ok": True}


def show_frame(frame: dict) -> None:
    """One frame of a light show (homectl/wallshow.py), for every light in it
    at once: {name: {"rgb": [r, g, b], "brightness": 1..100}} for a bulb, and
    {name: {"segments": [[r, g, b], ...], "points": [[x, y], ...]}} for a
    strip that takes a colour per segment (the points say where each segment
    sits around the TV). The page draws it; the event list is left alone,
    because twenty frames a second would push everything else out of it."""
    with _COND:
        for name, look in frame.items():
            light = _LIGHTS.get(name)
            if light is None:
                continue
            light["on"] = True
            if "segments" in look:
                light["segments"] = [list(c) for c in look["segments"]]
                if "points" in look:
                    light["points"] = [list(pt) for pt in look["points"]]
            if "rgb" in look:
                light["rgb"], light["kelvin"] = list(look["rgb"]), None
            if "brightness" in look:
                light["brightness"] = max(1, min(100, int(look["brightness"])))
        _bump("show", {}, log=False)


def end_segments(names) -> None:
    """A strip leaves the show: it is one colour again."""
    with _COND:
        for name in names:
            if name in _LIGHTS:
                _LIGHTS[name].pop("segments", None)
        _bump("show", {}, log=False)


def light_state(name: str) -> dict:
    with _COND:
        d = _LIGHTS.get(name)
        if d is None:
            return {"name": name, "reachable": False, "online": False,
                    "error": "not simulated"}
        out = {"name": d["name"], "transport": "sim", "reachable": True,
               "online": True, "on": d["on"], "brightness": d["brightness"],
               "color": {"r": d["rgb"][0], "g": d["rgb"][1], "b": d["rgb"][2]}}
        if d["kelvin"]:
            out["colorTemInKelvin"] = d["kelvin"]
        return out


def tv(**changes) -> dict:
    with _COND:
        # None is meaningful here: switching from an app back to HDMI clears
        # the app, and closing a page clears the page. Callers omit fields they
        # want preserved, so apply every field they explicitly supplied.
        _TV.update(changes)
        _bump("tv", dict(changes))
        return dict(_TV)


def music(**changes) -> dict:
    with _COND:
        _MUSIC.update({k: v for k, v in changes.items() if v is not None})
        _bump("music", dict(changes))
        return dict(_MUSIC)


# The simulated system output. Prod reads CoreAudio; dev just remembers, so
# web/room.html can show which speaker the sound is coming out of.
_AUDIO = {"where": "speaker", "output": "AirPlay"}


def audio_out() -> str:
    with _COND:
        return _AUDIO["output"]


def audio_claim(where: str, output: str) -> dict:
    with _COND:
        _AUDIO.update({"where": where, "output": output})
        _bump("audio", {"where": where, "output": output})
        return dict(_AUDIO)


def said(text: str, via: str = "") -> None:
    with _COND:
        _SAID.append({"t": time.time(), "text": text, "via": via})
        _bump("say", {"text": text, "via": via})


def snapshot() -> dict:
    with _COND:
        return _snap()


def _snap() -> dict:
    return {
        "version": _VERSION, "profile": PROFILE or "prod", "active": ACTIVE,
        "real": sorted(_REAL), "at": time.time(),
        "lights": [dict(d) for d in _LIGHTS.values()],
        "tv": dict(_TV), "music": dict(_MUSIC), "audio": dict(_AUDIO),
        "said": list(_SAID)[-12:], "events": list(_EVENTS)[-60:],
    }


def wait(since: int, timeout: float = 0.0) -> dict:
    """Long-poll, the same contract stage.wait() offers the TV page."""
    deadline = time.time() + max(0.0, min(timeout, 30.0))
    with _COND:
        while _VERSION <= since:
            left = deadline - time.time()
            if left <= 0:
                break
            _COND.wait(left)
        return _snap()


def reset() -> dict:
    """Put the simulated room back to dark, for a clean run."""
    with _COND:
        for d in _LIGHTS.values():
            d.update(on=False, brightness=60, rgb=[255, 170, 90], kelvin=None)
            d.pop("segments", None)
        _TV.update(power=False, input=None, app=None, page=None, volume=20, muted=False)
        _MUSIC.update(playing=False, track=None, artist=None, art=None)
        _SAID.clear()
        _EVENTS.clear()
        _bump("reset", {})
    # A dark room with nothing chosen in it. The claim registry lives in
    # lights.py and outlives the simulated devices, so a stale claim would
    # otherwise survive a reset and stop the next run handing a light back.
    from . import lights as _lights
    _lights.clear_claims()
    with _COND:
        return _snap()


# --- the Fire TV, answered without adb --------------------------------------

_APP_PKG = {"youtube": "com.google.android.youtube.tv",
            "netflix": "com.netflix.ninja",
            "plex": "com.plexapp.android",
            "prime": "com.amazon.avod"}


def adb(args: tuple) -> str:
    """Answer the handful of dumpsys queries firetv.py actually asks, so every
    public function in that module works unchanged with no TV on the network."""
    cmd = " ".join(args)
    words = cmd.split()
    with _COND:
        if "keyevent" in cmd:
            key = args[-1]
            # Several keys can ride in one call (firetv._keys).
            for name in (words[words.index("keyevent") + 1:] if "keyevent" in words else []):
                if name == "KEYCODE_VOLUME_UP":
                    _TV["volume"] = min(100, _TV["volume"] + 1)
                elif name == "KEYCODE_VOLUME_DOWN":
                    _TV["volume"] = max(0, _TV["volume"] - 1)
                elif name == "KEYCODE_VOLUME_MUTE":
                    _TV["muted"] = not _TV["muted"]
            if key == "KEYCODE_WAKEUP":
                _TV["power"] = True
            elif key == "KEYCODE_POWER":
                _TV["power"] = not _TV["power"]
            elif key == "KEYCODE_SLEEP":
                _TV["power"] = False
            elif key == "KEYCODE_HOME":
                _TV.update(power=True, app="fire tv home", input=None)
            _bump("tv", {"key": key})
            return ""
        if "media volume" in cmd:
            # The slow way: `media volume --stream 3 [--set N] [--get]`.
            _bump("tv", {"adb": cmd[:80]})
            if "--set" in words:
                wanted = int(words[words.index("--set") + 1])
                if 0 <= wanted <= 100:
                    _TV["volume"] = wanted
            return ("[v] will control stream=3 (STREAM_MUSIC)\n[v] Connecting to AudioService\n"
                    f"[v] volume is {_TV['volume']} in range [0..100]\n") if "--get" in words else ""
        if "service call audio" in cmd:
            # The quick way, by number: 7 sets, 12 reads, 13 and 14 are the range.
            _bump("tv", {"adb": cmd[:80]})
            code = int(words[words.index("audio") + 1]) - AUDIO_SHIFT
            numbers = [int(words[i + 1]) for i, a in enumerate(words) if a == "i32"]
            answer = {12: _TV["volume"], 13: 0, 14: 100}.get(code)
            if code == 7 and len(numbers) >= 2:
                _TV["volume"] = max(0, min(100, numbers[1]))
                return "Result: Parcel(00000000    '....')"
            if answer is None:
                return "Result: Parcel(00000000 00000000   '........')"
            return f"Result: Parcel(00000000 {answer:08x}   '........')"
        if "ro.build.fingerprint" in cmd:
            return TV_FIRMWARE
        if "screen_brightness" in cmd and "put" in cmd:
            _TV["brightness"] = int(args[-1].rsplit(" ", 1)[-1])
            _bump("tv", {"brightness": _TV["brightness"]})
            return ""
        if "screen_brightness" in cmd:
            return str(_TV["brightness"])
        if "mWakefulness" in cmd:
            return f"mWakefulness={'Awake' if _TV['power'] else 'Asleep'}"
        if "ResumedActivity" in cmd:
            if _TV.get("app") and _TV["app"] != "fire tv home":
                pkg = _APP_PKG.get(_TV["app"], _TV["app"])
                return f"  ResumedActivity: ActivityRecord{{{pkg}/.MainActivity}}"
            if _TV.get("input"):
                return ("  ResumedActivity: ActivityRecord"
                        "{com.amazon.tv.inputpreference.player"
                        "/.PassthroughPlayerActivity}")
            return "  ResumedActivity: ActivityRecord{com.amazon.tv.launcher/.Home}"
        if "inputId:" in cmd:
            return f"inputId: {_TV.get('input') or ''}"
        _bump("tv", {"adb": cmd[:80]})
        return ""


# --- Spotify, answered without an account -----------------------------------

FAKE_TRACKS = [
    {"track": "Nights", "artist": "Frank Ocean", "album": "Blonde"},
    {"track": "Redbone", "artist": "Childish Gambino", "album": "Awaken, My Love!"},
    {"track": "Ivy", "artist": "Frank Ocean", "album": "Blonde"},
    {"track": "Weird Fishes", "artist": "Radiohead", "album": "In Rainbows"},
]
FAKE_PLAYLISTS = [
    {"name": "Deep Focus", "uri": "spotify:playlist:dev1", "tracks": 84},
    {"name": "Liked Songs", "uri": "spotify:collection:tracks", "tracks": 1240},
    {"name": "Skate", "uri": "spotify:playlist:dev2", "tracks": 61},
]


def spotify_play(what: str, kind: str = "track") -> dict:
    """Echo the request back as the now-playing line. A random stand-in track
    would hide the thing being tested, which is whether the brain asked for
    the right thing. Only a bare resume or a skip invents a title."""
    if what and kind not in ("skip",):
        music(playing=True, track=what, artist=f"({kind})", album=None,
              asked=what, kind=kind, art=None)
    else:
        pick = FAKE_TRACKS[abs(hash(what or "x")) % len(FAKE_TRACKS)]
        music(playing=True, track=pick["track"], artist=pick["artist"],
              album=pick["album"], asked=what or "resume", kind=kind, art=None)
    return {"ok": True, "playing": what or "resumed", "device": "sim speaker",
            "simulated": True}


def spotify_current() -> dict:
    with _COND:
        if not _MUSIC["playing"]:
            return {"playing": False}
        return {"playing": True, "track": _MUSIC["track"],
                "artist": _MUSIC["artist"], "album": _MUSIC.get("album"),
                "art": _MUSIC.get("art")}
