#!/usr/bin/env python3
"""Forced SSH command on the Mini: only living-room light reads and changes.

The request is bounded JSON in the base64 lights: original SSH command; the
original command is data and is never executed.

The P3 key cannot open a shell or use the bedroom's control token. Install a
separate authorized_keys entry with restrict,command="... lights_bridge.py".
"""
import json
import base64
import os
import sys
import urllib.request
from pathlib import Path

ROOM = "living room"
NAMES = frozenset(("Living room lamp", "living room TV light", "Living room ikea lamp"))


def validate(body):
    if not isinstance(body, dict) or body.get("action") not in ("snapshot", "set"):
        raise ValueError("Unsupported light control")
    if body["action"] == "snapshot":
        if set(body) != {"action"}:
            raise ValueError("Unsupported light control")
        return None
    if set(body) - {"action", "name", "on", "brightness", "color", "color_temp"}:
        raise ValueError("Unsupported light control")
    name = body.get("name", "all")
    if name != "all" and name not in NAMES:
        raise ValueError("Choose a living-room light")
    patch = {k: body[k] for k in ("on", "brightness", "color", "color_temp") if k in body}
    if not patch:
        raise ValueError("Choose a light setting")
    if "on" in patch and type(patch["on"]) is not bool:
        raise ValueError("Invalid power setting")
    for field, low, high in (("brightness", 1, 100), ("color_temp", 2000, 9000)):
        if field in patch and (type(patch[field]) is not int or not low <= patch[field] <= high):
            raise ValueError("Invalid light level")
    if "color" in patch:
        import re
        if not isinstance(patch["color"], str) or not re.fullmatch(r"[0-9a-fA-F]{6}", patch["color"]):
            raise ValueError("Invalid light colour")
    if name == "Living room ikea lamp" and set(patch) != {"on"}:
        raise ValueError("The IKEA lamp's plug only supports on/off")
    return dict(patch, name=name, room=ROOM, strict=True)


def upstream(path, token, body=None):
    payload = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:18130" + path, data=payload,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=18) as response:
        return json.load(response)


def handle(body, call):
    patch = validate(body)
    if patch is not None:
        result = call("/set", patch)
        if not result.get("ok"):
            # Some bulbs may have changed; report a partial failure honestly.
            return {"ok": False, "error": "One or more lights did not accept the setting. Refresh to check the room."}
        return {"ok": True, "message": "Light control accepted. Refreshing room state."}
    result = call("/room?room=living%20room&guest=1", None)
    return {"ok": True, "lights": [{k: light[k] for k in
            ("name", "room", "supports", "reachable", "on", "brightness", "color", "color_temp") if k in light}
            for light in result.get("lights", []) if light.get("room") == ROOM and light.get("name") in NAMES]}


def main():
    try:
        original = os.environ.get("SSH_ORIGINAL_COMMAND", "")
        if not original.startswith("lights:") or len(original) > 11000:
            raise ValueError("Unsupported light request")
        raw = base64.b64decode(original[7:], validate=True)
        if len(raw) > 8192:
            raise ValueError("Request too large")
        body = json.loads(raw)
        validate(body)  # Reject before reading credentials or contacting hardware.
        env = {}
        app = Path.home() / "apps/homectl"
        for line in (app / ".env").read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("\"'")
        token = env.get("HOMECTL_TOKEN", "")
        if not token:
            raise RuntimeError("Controller not configured")
        out = handle(body, lambda path, patch: upstream(path, token, patch))
    except ValueError:
        out = {"ok": False, "error": "Invalid living-room light control"}
    except Exception:
        # Never return a credential, SSH diagnostic, or private server traceback.
        out = {"ok": False, "error": "Living-room light controller is unavailable"}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
