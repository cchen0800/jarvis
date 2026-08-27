"""Shared config and paths."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = APP_DIR / ".env"
CACHE_FILE = APP_DIR / "var" / "devices.cache.json"
STATE_FILE = APP_DIR / "var" / "state.json"

DEFAULT_SPEAKER = "Main Bedroom"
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


def api_key() -> str:
    key = ENV.get("GOVEE_API_KEY") or os.environ.get("GOVEE_API_KEY", "")
    if not key:
        raise RuntimeError("GOVEE_API_KEY missing. Put it in ~/apps/homectl/.env")
    return key


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def update_state(**changes) -> dict:
    """Read-modify-write the shared state. Several daemons write this file, so
    always re-read immediately before writing rather than holding a copy."""
    state = read_state()
    state.update(changes)
    write_state(state)
    return state


def write_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE_FILE)
