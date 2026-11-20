"""Shared config and paths."""
from __future__ import annotations

import contextvars
import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, TypeVar

APP_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = APP_DIR / ".env"
CACHE_FILE = APP_DIR / "var" / "devices.cache.json"
STATE_FILE = APP_DIR / "var" / "state.json"

DEFAULT_SPEAKER = "Main Bedroom"

# Which room each light is in. This is the only place that is decided.
#
# Jarvis used to be a bedroom agent with one flat list of lights, and the
# living room ones were simply hidden, because "turn off all the lights" meant
# the whole list and he kept switching off a room Chris was sitting in. Rooms
# replace that hiding: a command now means the room it was meant for, and the
# bedroom is what it means when nobody says otherwise, because that is where
# Chris and the microphone are.
#
# A light that is not named here is in no room, and a light in no room is
# invisible to Jarvis: it never reaches inventory(), so it is absent from
# scenes, from "everything off", from room state, and from anything he can
# say. That is the same escape hatch the old hide list was, kept for a light
# Chris adds to the Govee account and does not want in here yet.
DEFAULT_ROOM = "bedroom"
LIVING_ROOM = "living room"
# Not a room: the word for deliberately meaning every room at once. It has to
# be asked for by name, because the whole point of rooms is that an ordinary
# command does not reach past the one Chris is in.
EVERYWHERE = "everywhere"
ROOMS = {
    "Bedroom bulb":          DEFAULT_ROOM,
    "Chris Light Bars":      DEFAULT_ROOM,
    "RGBIC TV Backlight":    DEFAULT_ROOM,
    "Living room lamp":      LIVING_ROOM,
    "living room TV light":  LIVING_ROOM,
    "Living room ikea lamp": LIVING_ROOM,
}

# A light whose Govee name cannot be trusted is known by its device id.
#
# On 2026-10-07 Chris replaced the strip behind the living room TV with a
# bigger one (H6168, 15 segments). The Govee app gave it the name the bedroom
# strip already has, "RGBIC TV Backlight". Two lights with one name is the
# accident rooms exist to prevent: the new strip counted as a bedroom light,
# and the bedroom's Light sync sent its picture to the living room. A name
# given here wins over the Govee name, so the room, the looks and the remote
# keep the name they already use.
DEVICE_NAMES = {
    "2B:BA:CC:AC:81:C6:53:40": "living room TV light",
}
# A light Chris took down that is still on the Govee account. It answers to
# nothing, and it must not hold a name its replacement now has.
RETIRED_DEVICES = frozenset({
    "19:08:EF:4C:C3:46:1A:31",      # the first living room strip, H6167
})

# The two floor lamps beside the living room TV, three colour bulbs in each
# (Chris, 2026-10-09). data/lamps.json names the six bulbs and says where
# each one sits. A bulb is in its lamp's room, and a bulb with a device id in
# that file is known by the id, because six bulbs added to the Govee app in
# one sitting arrive with whatever names the app gave them.
LAMPS_FILE = APP_DIR / "data" / "lamps.json"


def _read_lamps() -> list[dict]:
    try:
        found = json.loads(LAMPS_FILE.read_text()).get("lamps") or []
    except (OSError, ValueError):
        return []
    return [lamp for lamp in found if isinstance(lamp, dict) and lamp.get("name")]


def _place_lamps(found: list[dict]) -> None:
    for lamp in found:
        for bulb in lamp.get("bulbs") or []:
            ROOMS[bulb["name"]] = lamp.get("room") or LIVING_ROOM
            if bulb.get("device"):
                DEVICE_NAMES[str(bulb["device"]).upper()] = bulb["name"]


LAMPS = _read_lamps()
_place_lamps(LAMPS)


def own_devices(rows: list[dict]) -> list[dict]:
    """The Govee account's list as Jarvis reads it: no retired light, and
    each light under the name given to its device id above."""
    out = []
    for row in rows or []:
        device = str(row.get("device", "")).upper()
        if device in RETIRED_DEVICES:
            continue
        if device in DEVICE_NAMES:
            row = dict(row, deviceName=DEVICE_NAMES[device])
        out.append(row)
    return out

# An extra hide on top of the rooms, for taking one light out of service
# without editing the table above. Set LIGHTS_EXCLUDE in .env; names are
# matched loosely, the way spoken names are.
DEFAULT_EXCLUDED_LIGHTS = ()
DEFAULT_ANNOUNCE_VOLUME = 50.0   # speaker volume is restored after each announcement
CLOUD_DAILY_BUDGET = 10000        # Govee's hard cap
CLOUD_RESERVE = 2000              # leave headroom for Homebridge's own polling


def _load_env() -> dict:
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip()
                # shell-style quoting: source-ability needs quotes around
                # values with spaces, but the value itself has none
                if len(v) >= 2 and v[0] == v[-1] and v[0] in (chr(34), chr(39)):
                    v = v[1:-1]
                env[k.strip()] = v
    return env


ENV = _load_env()

_T = TypeVar("_T")
_STATE_THREAD_LOCK = threading.RLock()


def _norm_light(s: str) -> str:
    return "".join(c for c in str(s).lower() if c.isalnum())


def _excluded_lights() -> frozenset:
    raw = ENV.get("LIGHTS_EXCLUDE")
    names = (DEFAULT_EXCLUDED_LIGHTS if raw is None
             else [n for n in raw.split(",") if n.strip()])
    return frozenset(_norm_light(n) for n in names)


EXCLUDED_LIGHTS = _excluded_lights()
_ROOM_BY_LIGHT = {_norm_light(k): v for k, v in ROOMS.items()}


def room_of(name: str) -> str | None:
    """Which room this light is in, or None for a light in no room."""
    return _ROOM_BY_LIGHT.get(_norm_light(name))


def rooms() -> list[str]:
    """Every room with a light in it, the default one first."""
    out = [DEFAULT_ROOM]
    for room in ROOMS.values():
        if room not in out:
            out.append(room)
    return out


# The words that mean the whole apartment rather than one room.
_EVERYWHERE_WORDS = frozenset(_norm_light(w) for w in (
    "everywhere", "every room", "all rooms", "both rooms", "the whole place",
    "whole apartment", "the whole apartment", "apartment", "the apartment",
    "the house", "house", "whole house", "the whole house"))


# The room Chris is asking from, for one request. The phone's Ask button
# sends the room its remote is on (POST /listen?room=living), and server.py
# holds it here while that one question runs. A ContextVar, so it lives in
# the request's own thread and no other: a press in the bedroom at the same
# moment still means the bedroom. Nothing else sets it, so every other door
# means the bedroom when no room is named, as before.
_HERE: contextvars.ContextVar[str] = contextvars.ContextVar("here", default=DEFAULT_ROOM)


def here() -> str:
    """The room the current question came from. The bedroom unless a phone
    said otherwise (asked_from)."""
    return _HERE.get()


@contextmanager
def asked_from(room: str | None):
    """Answer one question as if it was said in `room`: a light, a look or
    "all" with no room named means that room. "Everywhere" is not a place
    to stand, so it means the bedroom here."""
    where = resolve_room(room) if room else DEFAULT_ROOM
    token = _HERE.set(DEFAULT_ROOM if where == EVERYWHERE else where)
    try:
        yield _HERE.get()
    finally:
        _HERE.reset(token)


def resolve_room(name: str | None) -> str:
    """A spoken room name to the one this code uses.

    Nothing said means the room Chris is in (here(), the bedroom unless the
    phone said otherwise), and so does a room name nobody recognises:
    guessing a different room is worse than answering about the one he is
    standing in. Only the words listed above reach every room.
    """
    if not name:
        return here()
    want = _norm_light(name)
    if want in _EVERYWHERE_WORDS:
        return EVERYWHERE
    for room in rooms():
        if _norm_light(room) == want:
            return room
    for room in rooms():
        if _norm_light(room) in want or want in _norm_light(room):
            return room
    return here()


def light_hidden(name: str) -> bool:
    """True for a light Jarvis must not see: one in no room, or one taken out
    of service with LIGHTS_EXCLUDE."""
    if _norm_light(name) in EXCLUDED_LIGHTS:
        return True
    return room_of(name) is None


def api_key() -> str:
    key = ENV.get("GOVEE_API_KEY") or os.environ.get("GOVEE_API_KEY", "")
    if not key:
        raise RuntimeError("GOVEE_API_KEY missing. Put it in ~/apps/homectl/.env")
    return key


def _read_state_unlocked() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def read_state() -> dict:
    """Read one atomic snapshot. Writers replace the complete file."""
    return _read_state_unlocked()


@contextmanager
def _state_file_lock():
    """Serialize read-modify-write cycles across daemons and HTTP threads."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock_file = STATE_FILE.with_suffix(".lock")
    with _STATE_THREAD_LOCK:
        with lock_file.open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_state_unlocked(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_FILE)


def mutate_state(mutator: Callable[[dict], _T]) -> _T:
    """Change shared state under one cross-process lock.

    The callback must only mutate the supplied dictionary; slow device or
    network work belongs outside it so no daemon can hold up every state
    writer while a bulb or TV times out.
    """
    with _state_file_lock():
        state = _read_state_unlocked()
        result = mutator(state)
        _write_state_unlocked(state)
        return result


def update_state(**changes) -> dict:
    """Merge keys into the latest shared state without losing another writer."""
    def apply(state: dict) -> dict:
        state.update(changes)
        return dict(state)

    return mutate_state(apply)


def hand_on_lights(room: str | None) -> None:
    """Someone set a room's lights by hand: a light, a look, a show. The mood
    clock waits after any of them (last_manual_at). In that room a
    screensaver theme also leaves the lights alone until a theme is picked
    on the remote again (hand_at, read by themelights)."""
    now = time.time()

    def apply(state: dict) -> None:
        state["last_manual_at"] = now
        if room:
            state["hand_at"] = {**(state.get("hand_at") or {}), resolve_room(room): now}
    mutate_state(apply)


def theme_picked(room: str) -> None:
    """A screensaver theme was picked on the room's remote (themelights)."""
    now = time.time()

    def apply(state: dict) -> None:
        state["theme_picked_at"] = {**(state.get("theme_picked_at") or {}), resolve_room(room): now}
    mutate_state(apply)


def write_state(state: dict) -> None:
    """Replace the full document under the writer lock.

    Prefer update_state or mutate_state for read-modify-write work; a state
    dictionary read before this call can still be stale by definition.
    """
    with _state_file_lock():
        _write_state_unlocked(state)
