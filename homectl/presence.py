"""Who is home: the word each person's phone sends on arrive and leave.

Chris, 2026-11-14: the TVs and lights cost about $83 a month, mostly TVs
lit for nobody. He wants them on only when people are home, and he chose
his phone's location to say so. The phone works out "arrived" or "left"
by itself (a Shortcuts automation) and sends one word, `home` or `away`.
Where he is never leaves the phone.

The phone is on cell data when it leaves, so the word comes in through the
public door, where a Shortcut cannot sign in to Google. Caddy lets exactly
one path, POST /presence/report, past the Google gate, and this module is
the only lock on it. So the key opens this and nothing else: the worst a
stolen key can do is say someone is home or away. Only a hash of each key
is kept (var/presence_keys.json), and `tools/presence_key.py` makes one.

This module only records. Nothing here turns a TV off.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time

from . import config, devmode

KEYS_FILE = config.APP_DIR / "var" / ("presence_keys.dev.json" if devmode.ACTIVE else "presence_keys.json")
STATE_FILE = config.APP_DIR / "var" / ("presence.dev.json" if devmode.ACTIVE else "presence.json")
LOG_FILE = config.APP_DIR / "var" / ("presence.dev.jsonl" if devmode.ACTIVE else "presence.jsonl")

HEADER = "X-Presence-Key"
STATES = ("home", "away")
# The open path answers anyone on the internet. A wrong key costs a guesser
# a slot here, so trying keys at speed gets nowhere, and a phone with the
# right key is never held back by a guesser's misses.
MISSES_PER_MIN = 20

_lock = threading.Lock()
_misses: list[float] = []


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _write(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def new_key(who: str) -> str:
    """Make a key for one person and keep only its hash. A second key for
    the same person replaces the first, so a lost phone is one command."""
    who = who.strip().lower()
    if not who.isalnum():
        raise ValueError("A name is letters and numbers only.")
    key = secrets.token_urlsafe(32)
    with _lock:
        keys = _read(KEYS_FILE, {})
        keys[who] = _hash(key)
        _write(KEYS_FILE, keys)
        KEYS_FILE.chmod(0o600)
    return key


def who_has(key: str) -> str | None:
    """The person this key belongs to, or None."""
    if not key:
        return None
    sent = _hash(key)
    found = None
    for who, kept in _read(KEYS_FILE, {}).items():
        if hmac.compare_digest(sent, str(kept)):
            found = who
    return found


def too_many_misses(now: float | None = None) -> bool:
    now = time.time() if now is None else now
    with _lock:
        _misses[:] = [t for t in _misses if now - t < 60]
        return len(_misses) >= MISSES_PER_MIN


def missed(now: float | None = None) -> None:
    with _lock:
        _misses.append(time.time() if now is None else now)


def report(who: str, state: str, now: float | None = None) -> dict:
    """Record what one phone said. Returns the whole picture after it."""
    state = str(state).strip().lower()
    if state not in STATES:
        raise ValueError("Say home or away.")
    now = time.time() if now is None else now
    with _lock:
        people = _read(STATE_FILE, {}).get("people", {})
        people[who] = {"state": state, "at": now}
        _write(STATE_FILE, {"people": people})
        with LOG_FILE.open("a") as f:
            f.write(json.dumps({"t": round(now, 3), "who": who, "state": state}) + "\n")
    return status()


def status() -> dict:
    """Who said what last, and whether anyone is home. With no phone set up
    yet, nobody has said anything, and that is not the same as away."""
    people = _read(STATE_FILE, {}).get("people", {})
    known = bool(people)
    return {"people": people, "known": known,
            "anyone_home": any(p.get("state") == "home" for p in people.values()) if known else None}
