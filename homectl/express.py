"""Agent presence: map what I'm doing to how the room looks.

Each state is a light look. Flashes are short and restore the previous look,
so ambient signalling never leaves the room in a strange colour.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, fade, lan, lights

# One pulse at a time. Two overlapping signals is not two flashes, it is a
# light left on: the second one snapshots the first one's LIT state, and then
# faithfully restores it when it finishes. Two texts thirty seconds apart do
# not collide, but a call (8 pulses, 2.8 s) landing on a message does, and the
# watcher runs a worker thread per burst per source. Serialising is free: a
# queued pulse is a pulse a second later, which is what a person would do.
_PULSE_LOCK = threading.Lock()

# name -> (colour, brightness, description)
STATES: dict[str, dict] = {
    "working":   {"color": "0040ff", "brightness": 25, "desc": "I am working on something"},
    "thinking":  {"color": "6020ff", "brightness": 20, "desc": "long-running reasoning"},
    "needs_you": {"color": "ff9614", "brightness": 60, "desc": "waiting on your input"},
    "success":   {"color": "00ff40", "brightness": 55, "desc": "finished cleanly"},
    "error":     {"color": "ff0020", "brightness": 60, "desc": "something failed"},
    "listening": {"color": "00dcff", "brightness": 45, "desc": "I am listening"},
    "idle":      {"color": "warm",   "brightness": 40, "desc": "nothing happening"},
    "message":   {"color": "00c8ff", "brightness": 55, "desc": "a message arrived"},
    "call":      {"color": "ff0040", "brightness": 80, "desc": "someone is calling"},
    "alert":     {"color": "ff5000", "brightness": 70, "desc": "something needs attention"},
}

# Signals are pulses rather than steady looks: (colour, pulses, seconds per pulse).
SIGNALS: dict[str, dict] = {
    "message": {"color": "00c8ff", "pulses": 2, "period": 0.5, "peak": 70},
    "call":    {"color": "ff0040", "pulses": 8, "period": 0.35, "peak": 100},
    "alert":   {"color": "ff5000", "pulses": 3, "period": 0.45, "peak": 85},
    "success": {"color": "00ff40", "pulses": 2, "period": 0.6, "peak": 70},
    "needs_you": {"color": "ff9614", "pulses": 3, "period": 0.8, "peak": 75},
}

FLASH_STATES = ("success", "error")


# The look BENEATH a borrower. voicelight holds the TV lights for the whole
# of a conversation, so anything that snapshots the room mid-conversation (a
# light show Chris just asked for, a text pulse, the attention breathe) reads
# Jarvis's azure and faithfully puts azure back when it finishes. voicelight
# writes what it is holding here when it takes the lights and deletes it when
# it lets go. It runs in the watcher and the readers run in the server, so
# this is a file, for the same reason the claims are.
HELD_FILE = config.APP_DIR / "var" / "voicelight_held.json"
_VOICE_FLAGS = (config.APP_DIR / "var" / "speaking_until",
                config.APP_DIR / "var" / "listening_until")
HELD_GRACE_S = 3.0      # a little past voicelight's own hand-back grace


def hold_beneath(saved: dict) -> None:
    """voicelight: record the looks being held, so a snapshot taken now
    reads the room as it was before the conversation."""
    try:
        HELD_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = HELD_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(saved, default=str))
        tmp.replace(HELD_FILE)
    except Exception:
        pass


def release_beneath() -> None:
    try:
        HELD_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def _voice_flag_fresh() -> bool:
    now = time.time()
    for path in _VOICE_FLAGS:
        try:
            if now < float(path.read_text().strip()) + HELD_GRACE_S:
                return True
        except Exception:
            continue
    return False


def beneath(name: str) -> dict | None:
    """The look under voicelight's paint, or None when it holds nothing.

    Trusted only while a voice flag is fresh, which is the only time
    voicelight can be holding anything. A file left behind by a crashed
    watcher therefore expires with the conversation it belonged to."""
    if not _voice_flag_fresh():
        return None
    try:
        held = json.loads(HELD_FILE.read_text())
    except Exception:
        return None
    if not isinstance(held, dict):
        return None
    for key, st in held.items():
        if lights._norm(str(key)) == lights._norm(str(name)) and isinstance(st, dict):
            return dict(st)
    return None


def _snapshot(names: list[str]) -> dict:
    """Remember the look we are about to overwrite, so we can put it back.

    The claim stamp rides along with it. That is what lets _restore tell "the
    look I borrowed" from "the look Chris chose while I was holding it",
    without every borrower having to remember to pass a timestamp.

    A light voicelight is holding is read from what voicelight saved, not
    from the bulb: the bulb is wearing Jarvis's colours, and those are not
    the look to put back."""
    saved = {}
    for n in names:
        under = beneath(n)
        if under is not None:
            under["_claimed_at"] = lights.claimed_at(n)
            saved[n] = under
            continue
        try:
            st = lights.get_state(n)
            st["_claimed_at"] = lights.claimed_at(n)
            saved[n] = st
        except Exception:
            pass
    return saved


def _restore(saved: dict, fade_s: float | None = None) -> None:
    """Put back a borrowed look, gliding to it (fade.HANDBACK_S unless
    `fade_s` says another length; 0 jumps).

    A light a room command touched since the snapshot is left alone. It is no
    longer ours to give back: Chris chose that colour while we were holding
    the light, and painting the old look over the top is how "make the lights
    yellow" used to revert a second after he said it. Whatever he sets is the
    law, and it outranks every borrowed look in here.

    This is checked per light, against the stamp _snapshot recorded, so it
    holds for every borrower automatically: the voice lights, the attention
    ramp, express effects and the sound-reactive mode."""
    glide = fade.HANDBACK_S if fade_s is None else fade_s
    for name, st in saved.items():
        if not st.get("reachable"):
            continue
        if lights.claimed_at(name) > st.get("_claimed_at", 0.0):
            continue
        try:
            if not st.get("on"):
                lights.set_light(name, on=False, claim_look=False, fade_s=glide)
                continue
            kw = {"on": True}
            if st.get("brightness"):
                kw["brightness"] = st["brightness"]
            colour = st.get("color") if isinstance(st.get("color"), dict) else None
            lit = colour and any(colour.get(ch) for ch in ("r", "g", "b"))
            if lit and st.get("transport") == "lan" and st.get("colorTemInKelvin"):
                # A light on the local Wi-Fi in its white mode can report a
                # colour too: the light bars say 255,255,255 beside 5000 K.
                # Its white is the look. Put back as a colour, the bars came
                # back a mixed, bluish white after every show (2026-10-28).
                lit = False
            if lit:
                kw["color"] = f"{colour.get('r',0)},{colour.get('g',0)},{colour.get('b',0)}"
            elif st.get("colorTemInKelvin"):
                # A light in colour-temperature mode reports color 0,0,0. Restoring
                # that literally would set the light to black instead of white.
                kw["color_temp"] = st["colorTemInKelvin"]
            else:
                kw["color_temp"] = 4000
            lights.set_light(name, claim_look=False, fade_s=glide, **kw)
        except Exception:
            pass


def _ambient_targets() -> list[dict]:
    """Prefer LAN lights for ambient work; they are free and instant."""
    inv = lights.inventory()
    configured = config.read_state().get("ambient_lights")
    if configured:
        chosen = [d for d in inv if d["name"] in configured]
        if chosen:
            return chosen
    lan_lights = [d for d in inv if d["transport"] == "lan"]
    return lan_lights or inv


def set_ambient_lights(names: list[str] | None) -> dict:
    """Pin which lights act as the status indicator (None = automatic)."""
    def set_names(state: dict) -> None:
        if names:
            state["ambient_lights"] = names
        else:
            state.pop("ambient_lights", None)

    config.mutate_state(set_names)
    return {"ok": True, "ambient_lights": names or "automatic"}


# Hooks fire often. Re-painting the same steady state wastes cloud API quota,
# so repeats inside this window are skipped. Flashes always run.
DEBOUNCE_SECONDS = 20


def express(state_name: str, hold: float = 2.5, restore: bool = True,
            force: bool = False) -> dict:
    """Show an agent state in the room."""
    if state_name not in STATES:
        raise ValueError(f"Unknown state {state_name!r}. Known: {', '.join(STATES)}")
    look = STATES[state_name]

    if not force and state_name not in FLASH_STATES:
        last = config.read_state().get("agent_state", {})
        if (last.get("name") == state_name
                and time.time() - last.get("at", 0) < DEBOUNCE_SECONDS):
            return {"ok": True, "state": state_name, "skipped": "debounced"}
    targets = _ambient_targets()
    names = [t["name"] for t in targets]
    if not names:
        return {"ok": False, "error": "no lights available"}

    flashing = state_name in FLASH_STATES and restore
    saved = _snapshot(names) if flashing else {}

    results = [lights.apply(t, on=True, brightness=look["brightness"],
                            color=look["color"]) for t in targets]

    if flashing:
        time.sleep(hold)
        _restore(saved)

    config.update_state(agent_state={"name": state_name, "at": time.time()})

    return {"ok": all(r["ok"] for r in results), "state": state_name,
            "desc": look["desc"], "lights": names,
            "restored": bool(flashing), "results": results}


def current() -> dict:
    return config.read_state().get("agent_state", {"name": "unknown"})


def signal(kind: str, restore: bool = True) -> dict:
    """Pulse the room to announce something, then put the lights back.

    Pulsing needs LAN lights: each pulse is a burst of brightness frames, which
    would be both slow and quota-destroying over the cloud API. Cloud-only lights
    get a single colour change instead of an animation.
    """
    if kind not in SIGNALS:
        raise ValueError(f"Unknown signal {kind!r}. Known: {', '.join(SIGNALS)}")
    with _PULSE_LOCK:
        return _signal(kind, restore)


def _signal(kind: str, restore: bool) -> dict:
    spec = SIGNALS[kind]
    targets = _ambient_targets()
    if not targets:
        return {"ok": False, "error": "no lights available"}

    lan_targets = [t for t in targets if t["transport"] == "lan"]
    saved = _snapshot([t["name"] for t in targets]) if restore else {}
    rgb = lights.parse_colour(spec["color"])

    for t in lan_targets:
        lan.turn(t["ip"], True)
        lan.color(t["ip"], *rgb)

    # Cloud lights cannot animate; give them the colour and leave it there.
    for t in targets:
        if t["transport"] != "lan":
            lights.apply(t, on=True, brightness=spec["peak"], color=spec["color"])

    half = spec["period"] / 2
    steps = 6
    for _ in range(spec["pulses"]):
        for level in list(range(5, spec["peak"], max(1, (spec["peak"] - 5) // steps))):
            for t in lan_targets:
                lan.brightness(t["ip"], level, repeat=1)
            time.sleep(half / steps)
        for level in list(range(spec["peak"], 5, -max(1, (spec["peak"] - 5) // steps))):
            for t in lan_targets:
                lan.brightness(t["ip"], level, repeat=1)
            time.sleep(half / steps)

    if restore:
        _restore(saved)

    return {"ok": True, "signal": kind, "lights": [t["name"] for t in targets],
            "animated": [t["name"] for t in lan_targets]}
