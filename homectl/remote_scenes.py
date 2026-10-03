"""Scenes for the phone remote: one button that sets up an evening.

A scene is a short list of things the remote can already do, kept under one
name: a lights look, an app (fresh, or where it was left), and, in the
bedroom, the sleep timer. "Movie night" puts on the Movie look, opens
Netflix where he stopped, and turns the TV off in two hours.

This module only keeps the list and checks it. server.py runs a scene with
the same calls the phone's own buttons make, so a scene can do nothing a
person on the remote could not. The list lives in var/, on the Mini, so the
web remote and the iPhone app (and Siri, through it) see the same scenes.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from homectl import config, tvos

FILE = config.APP_DIR / "var" / "remote_scenes.json"
MAX = 12
# The rooms by the phone's own keys, and the name each one's lights go by.
ROOMS = {"bedroom": "bedroom", "living": "living room"}
_LOCK = threading.Lock()
_NAME = re.compile(r"[a-z0-9_]{1,40}")


def _read(path: Path) -> list[dict]:
    try:
        rows = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    out = []
    for row in rows if isinstance(rows, list) else []:
        try:
            out.append(check(row))
        except ValueError:
            continue
    return out[:MAX]


def load(path: Path | None = None) -> list[dict]:
    """Every scene, in the order the phone shows them."""
    with _LOCK:
        return _read(path or FILE)


def check(row) -> dict:
    """One scene, cleaned, or ValueError with words a person can act on."""
    if not isinstance(row, dict):
        raise ValueError("A scene is a name and what it does.")
    name = str(row.get("name") or "").strip()
    if not name or len(name) > 40:
        raise ValueError("Give the scene a short name.")
    room = row.get("room")
    if room not in ROOMS:
        raise ValueError("A scene belongs to the bedroom or the living room.")
    out = {"id": _slug(row.get("id") or name), "name": name, "room": room}
    look = row.get("look")
    if look not in (None, ""):
        if not isinstance(look, str) or not _NAME.fullmatch(look):
            raise ValueError("Pick a look from the list.")
        out["look"] = look
    app = row.get("app")
    if app not in (None, ""):
        if app not in tvos.BY_ID:
            raise ValueError("Pick an app from the list.")
        out["app"] = app
        out["resume"] = row.get("resume") is not False
    sleep = row.get("sleep")
    if sleep not in (None, 0):
        if room != "bedroom":
            raise ValueError("Only the bedroom TV has a sleep timer.")
        if type(sleep) is not int or sleep not in tvos.SLEEP_MINUTES:
            raise ValueError("Sleep in 15, 30, 45, 60, 90 or 120 minutes.")
        out["sleep"] = sleep
    if not any(k in out for k in ("look", "app", "sleep")):
        raise ValueError("A scene needs a look, an app or a sleep timer.")
    return out


def save(row, path: Path | None = None) -> dict:
    """Add a scene, or replace the one with the same id. Returns the list."""
    scene, path = check(row), path or FILE
    with _LOCK:
        rows = _read(path)
        if not (isinstance(row, dict) and row.get("id")):
            # A new scene with the name of one in the same room replaces it.
            # "Movie night" in the other room is a scene of its own.
            taken = {r["id"] for r in rows if r["room"] != scene["room"]}
            base, n = scene["id"], 2
            while scene["id"] in taken:
                scene["id"], n = f"{base[:36]}_{n}", n + 1
        at = next((i for i, r in enumerate(rows) if r["id"] == scene["id"]), None)
        if at is None:
            if len(rows) >= MAX:
                raise ValueError(f"Keep {MAX} scenes or fewer. Delete one first.")
            rows.append(scene)
        else:
            rows[at] = scene
        _write(path, rows)
    return {"ok": True, "scene": scene, "scenes": rows}


def delete(scene_id, path: Path | None = None) -> dict:
    path = path or FILE
    with _LOCK:
        rows = _read(path)
        kept = [r for r in rows if r["id"] != scene_id]
        if len(kept) == len(rows):
            raise ValueError("That scene is already gone.")
        _write(path, kept)
    return {"ok": True, "scenes": kept}


def find(scene_id, path: Path | None = None) -> dict:
    scene = next((r for r in load(path) if r["id"] == scene_id), None)
    if scene is None:
        raise ValueError("That scene is gone.")
    return scene


def _slug(text) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:40]
    if not slug:
        raise ValueError("Give the scene a short name.")
    return slug


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, indent=1))
    tmp.replace(path)
