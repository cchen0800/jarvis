"""Live settings, changed from the phone panel, applied without a restart.

Values live in var/settings.json and take precedence over .env, which stays
the place for secrets and machine facts. Everything reads through get() at the
moment of use, so a new speed applies to the next spoken sentence and a new
follow-up window applies to the next answer, with no daemon kickstart.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading

from . import config

FILE = config.APP_DIR / "var" / "settings.json"

# One row per adjustable thing. `env` names the .env key that supplies the
# default when Chris has never touched the setting.
SCHEMA = [
    {"name": "personal_enabled", "label": "Personal follow-through", "kind": "toggle",
     "default": True, "env": "PERSONAL_ENABLED", "true": "1", "false": "0",
     "hint": "Keep explicitly assigned personal tasks and preparation running while the room is off. Phone delivery respects quiet hours. Turn off to pause new work and delivery."},
    {"name": "proactive", "label": "Helpful reminders", "kind": "toggle",
     "default": False, "env": "PROACTIVE_ENABLED", "true": "1", "false": "0",
     "hint": "Deadline, watched-page and personal check-ins, plus today's recorded training plan, on your phone and in For you. At most two unsolicited phone messages a day."},
    # The bedroom's looks by the hour (homectl/ambient.py mood_tick). Their
    # own switch since 2026-10-25: the old voice switch had stopped them by
    # accident since 30 Sep, and Chris wants them back.
    {"name": "clock_looks", "label": "Clock looks", "kind": "toggle",
     "default": True,
     "hint": "Deep Work at 8:00, Evening at 18:00, Wind Down at 22:00, in the bedroom. Only when a light is already on, and never for 2 hours after you change one."},
    # Labs (Chris, 2026-12-08): new features sit behind their own switch,
    # off, so nothing changes in a room until he turns one on.
    {"name": "timed_lights", "label": "Timed lights", "kind": "toggle",
     "default": False, "group": "labs",
     "hint": "Labs. A look, a lamp theme, a show or lights off at a time you set, or at sunset. Never the TV."},
    {"name": "speech_speed", "label": "Speaking speed", "kind": "range",
     "min": 0.7, "max": 1.2, "step": 0.01, "default": 1.12,
     "env": "ELEVEN_SPEED", "format": "x",
     "hint": "How fast Jarvis talks. The voice engine caps at 1.2."},
    {"name": "voice_id", "label": "Voice", "kind": "voice", "default": "",
     "env": "ELEVEN_VOICE_ID",
     "hint": "Any voice saved in the ElevenLabs account."},
    {"name": "engine", "label": "Voice engine", "kind": "choice",
     "default": "elevenlabs", "env": "SPEECH_ENGINE",
     "options": [["elevenlabs", "ElevenLabs"], ["kokoro", "Local, offline"],
                 ["say", "macOS built-in"]],
     "hint": "Falls back down this list on its own if one fails."},
    {"name": "followup_s", "label": "Follow-up window", "kind": "range",
     "min": 0, "max": 20, "step": 1, "default": 8.0,
     "env": "EARS_FOLLOWUP_S", "format": "s",
     "hint": "How long you can reply without the wake word. 0 turns it off."},
    {"name": "wake_sensitivity", "label": "Wake sensitivity", "kind": "range",
     "min": 0.2, "max": 0.8, "step": 0.05, "default": 0.5,
     "hint": "Higher hears you from further away and false-triggers more."},
    # Chris, 2026-12-18: "No stage please. Just voice commands for light."
    # The ear listens even with the room's switch off, runs the lights
    # lanes only, says nothing, and never touches the TV (ears.py).
    {"name": "voice_lights_only", "label": "Voice: lights only", "kind": "toggle",
     "default": False,
     "hint": "Say Jarvis, then a light command. Nothing shows on the TV, "
             "nothing is said back, and any other request is ignored."},
    {"name": "snap_wake", "label": "Two snaps wake him", "kind": "toggle",
     "default": True,
     "hint": "Snap your fingers twice, about half a second apart, instead "
             "of saying his name. Works over quiet music; a loud room "
             "buries it."},
    {"name": "address_mode", "label": "When he may answer", "kind": "choice",
     "default": "smart", "env": "JARVIS_ADDRESS_MODE",
     "options": [["smart", "Say his name, then talk"],
                 ["strict", "Say his name every time"],
                 ["always", "Anything said in the room"]],
     "hint": "Smart gives you a reply window after he speaks, and demands "
             "his name again once a second person is in the room."},
    {"name": "engage_s", "label": "Reply window", "kind": "range",
     "min": 0, "max": 30, "step": 1, "default": 12.0,
     "env": "LIVE_ENGAGE_S", "format": "s",
     "hint": "How long you can reply without saying his name again. "
             "Anything the room says after this he does not even hear."},
    {"name": "alarm", "label": "Morning alarm", "kind": "toggle",
     "default": True,
     "hint": "The bedroom's wake up (homectl/wake.py): a sunrise on the lights, then your morning and music on the TV."},
    {"name": "alarm_time", "label": "Alarm time", "kind": "time",
     "default": "08:35",
     "hint": "Local time. The sunrise starts 20 minutes before. Nothing happens if the room is already lit."},
    {"name": "alarm_days", "label": "Alarm days", "kind": "choice",
     "default": "weekdays",
     "options": [["weekdays", "Weekdays"], ["every", "Every day"],
                 ["weekends", "Weekends"], ["never", "Never"]],
     "hint": "Weekdays means Monday to Friday."},
    # The camera's microphone, and the only one that listens all day. Off,
    # and the room hears nothing at all: no wake word, no snaps, no near-miss
    # second opinion. Chris asked for that on 2026-09-08, because the thing
    # he actually wanted was a button he presses on his phone, not a bedroom
    # that is always listening. Hold-to-talk on the Talk screen still works
    # with this off; it is the whole point of turning it off.
    {"name": "room_mic", "label": "Room microphone", "kind": "toggle",
     "default": True,
     "hint": "The microphone on the camera, listening for \u201chey "
             "jarvis\u201d all day. Off, and the room hears nothing. Hold "
             "the button on Talk to say something instead."},
    {"name": "mic_device", "label": "Microphone", "kind": "device",
     "default": "",
     "hint": "The phone that listens when nobody has borrowed the "
             "microphone. Any phone can borrow it from Talk, for as long as "
             "the app is open."},
    {"name": "announce", "label": "Spoken announcements", "kind": "toggle",
     "default": True, "env": "AMBIENT_ANNOUNCE", "true": "on", "false": "off",
     "hint": "Whether Jarvis speaks up on his own about calls and events."},
    # Texts have their own switch, and it starts off. Chris, 2026-09-04: "make
    # him stop announcing all messages." By then 153 texts had been read into
    # the bedroom, two purchase codes and a login code among them, some with
    # his girlfriend in the room. Turning "Spoken announcements" back on for
    # missed calls must not bring the texts back with it.
    {"name": "announce_texts", "label": "Read texts aloud", "kind": "toggle",
     "default": False,
     "hint": "Whether a text message is read out loud in the room. Off, and "
             "texts stay on your phone. Missed calls follow Spoken "
             "announcements either way."},
    {"name": "pilot_model", "label": "Browser pilot model", "kind": "choice",
     "default": "claude-opus-5",
     "options": [["claude-opus-5", "Opus 5 (careful)"],
                 ["claude-sonnet-5", "Sonnet 5 (quicker)"],
                 ["claude-haiku-4-5", "Haiku 4.5 (cheapest)"]],
     "hint": "The model that drives a web page toward a goal."},
    {"name": "buy", "label": "He may buy things", "kind": "toggle",
     "default": False,
     "hint": "Off, and every order button is refused. On, and he asks out "
             "loud, reads the order back, and waits for your yes."},
    {"name": "buy_limit", "label": "Order limit ($)", "kind": "range",
     "min": 10, "max": 1000, "step": 10, "default": 100.0,
     "hint": "Above this the yes has to say the amount: \"yes, buy it for 140\"."},
    {"name": "buy_day_limit", "label": "Daily limit ($)", "kind": "range",
     "min": 50, "max": 3000, "step": 50, "default": 300.0,
     "hint": "Above this in one day he refuses and says so."},
    {"name": "pilot_voice", "label": "Pilot says its steps", "kind": "toggle",
     "default": True,
     "hint": "After eight quiet seconds he says what he is doing on the page."},
    {"name": "glow", "label": "TV glow", "kind": "toggle", "default": False,
     "hint": "The light behind the TV takes the colour of the photo on the "
             "screen. It only tints a light that is already on."},
    # The guess between the regex lanes and the brain (homectl/lanepick.py).
    # Off, or no TYPESAFE_API_KEY in .env, and the room works as it did
    # before 2026-09-20: a missed lane goes straight to the brain.
    {"name": "jev", "label": "Quick guess at room commands", "kind": "toggle",
     "default": True, "env": "JEV_ENABLED", "true": "1", "false": "0",
     "hint": "A sentence the fast lanes miss gets a tenth-of-a-second guess "
             "before the brain. A sure guess about the lights, music or TV "
             "runs at once; anything else still goes to the brain."},
    {"name": "jev_confidence", "label": "How sure the guess must be",
     "kind": "range", "min": 0.5, "max": 0.99, "step": 0.01, "default": 0.75,
     "env": "JEV_CONFIDENCE",
     "hint": "Below this he asks the brain instead of acting on the guess."},
]
BY_NAME = {row["name"]: row for row in SCHEMA}

_cache: dict = {}
_mtime = -1.0
_lock = threading.Lock()


def _stored() -> dict:
    """The saved overrides, re-read whenever the file changes on disk."""
    global _cache, _mtime
    with _lock:
        try:
            mtime = FILE.stat().st_mtime
        except OSError:
            _cache, _mtime = {}, -1.0
            return _cache
        if mtime != _mtime:
            try:
                _cache = json.loads(FILE.read_text())
                _mtime = mtime
            except Exception:
                _cache = {}
        return _cache


def _coerce(row: dict, value):
    kind = row["kind"]
    if kind == "range":
        value = float(value)
        return max(row["min"], min(row["max"], value))
    if kind == "toggle":
        if isinstance(value, str):
            value = value.strip().lower() not in ("off", "false", "0", "no")
        return bool(value)
    if kind == "time":
        text = str(value).strip()
        parts = text.split(":")
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            raise ValueError(f"{row['name']} must look like 08:30")
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError(f"{row['name']} must be a real time of day")
        return f"{hour:02d}:{minute:02d}"
    if kind == "choice":
        allowed = [opt[0] for opt in row["options"]]
        value = str(value)
        if value not in allowed:
            raise ValueError(f"{row['name']} must be one of {allowed}")
        return value
    return str(value)


def get(name: str):
    row = BY_NAME[name]
    stored = _stored()
    if name in stored:
        try:
            return _coerce(row, stored[name])
        except Exception:
            pass
    env_key = row.get("env")
    if env_key and config.ENV.get(env_key, "") != "":
        try:
            return _coerce(row, config.ENV[env_key])
        except Exception:
            pass
    return row["default"]


def all_values() -> dict:
    return {row["name"]: get(row["name"]) for row in SCHEMA}


def describe() -> dict:
    """Schema plus current values, for the settings panel."""
    return {"schema": SCHEMA, "values": all_values()}


def update(changes: dict) -> dict:
    """Validate and persist. Unknown names are refused, not silently dropped."""
    unknown = [k for k in changes if k not in BY_NAME]
    if unknown:
        raise ValueError(f"unknown setting(s): {', '.join(unknown)}")
    stored = dict(_stored())
    for name, value in changes.items():
        stored[name] = _coerce(BY_NAME[name], value)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    # Write through a temp file so a half-written settings.json can never be
    # read by the daemons that poll this file.
    fd, tmp = tempfile.mkstemp(dir=str(FILE.parent), suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump(stored, fh, indent=2)
    os.replace(tmp, FILE)
    global _mtime
    _mtime = -1.0
    return all_values()
