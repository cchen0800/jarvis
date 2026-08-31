"""Shared config and paths."""
from __future__ import annotations

import fcntl
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, TypeVar

APP_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = APP_DIR / ".env"
CACHE_FILE = APP_DIR / "var" / "devices.cache.json"
STATE_FILE = APP_DIR / "var" / "state.json"

DEFAULT_SPEAKER = "Main Bedroom"

# Jarvis is a bedroom agent. The Govee account also holds lights in other
# rooms, and he kept bringing them up and folding them into "all lights".
# These are hidden from him entirely: they never reach inventory(), so they
# are absent from scenes, from "everything off", from room state, and from
# anything he can say. Override with LIGHTS_EXCLUDE in .env (empty restores
# every light; names are matched loosely, the way spoken names are).
DEFAULT_EXCLUDED_LIGHTS = ("Living room lamp",)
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


def light_hidden(name: str) -> bool:
    """True for a light outside the bedroom, which Jarvis must not see."""
    return _norm_light(name) in EXCLUDED_LIGHTS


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


def write_state(state: dict) -> None:
    """Replace the full document under the writer lock.

    Prefer update_state or mutate_state for read-modify-write work; a state
    dictionary read before this call can still be stale by definition.
    """
    with _state_file_lock():
        _write_state_unlocked(state)
