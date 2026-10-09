#!/usr/bin/env python3
"""Forced SSH command: living-room lights and read-only ambient information.

The request is bounded JSON in the base64 lights: original SSH command; the
original command is data and is never executed.

The P3 key cannot open a shell or use the bedroom's control token. Install a
separate authorized_keys entry with restrict,command="... lights_bridge.py".
"""
import json
import re
import base64
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

ROOM = "living room"
PHOTO_STORIES = 5      # the screensaver's stories: three real, two Onion
PHOTO_MAX = 30000      # the P3 reads at most 32 KB from this script
LOOK = re.compile(r"[a-z0-9_]{1,40}")
NAMES = frozenset(("Living room lamp", "living room TV light", "Living room ikea lamp"))


def validate(body):
    if not isinstance(body, dict) or body.get("action") not in ("snapshot", "set", "ambient", "looks", "look", "photo"):
        raise ValueError("Unsupported light control")
    if body["action"] == "photo":
        # One headline's picture, by its place in the list. A number only:
        # never an address, so the P3 cannot point the Mini anywhere.
        if set(body) != {"action", "index"} or type(body["index"]) is not int or not 0 <= body["index"] < PHOTO_STORIES:
            raise ValueError("Unsupported light control")
        return None
    if body["action"] in ("snapshot", "ambient", "looks"):
        if set(body) != {"action"}:
            raise ValueError("Unsupported light control")
        return None
    if body["action"] == "look":
        # A look's name only. The room is fixed below, never taken from here.
        if set(body) != {"action", "name"} or not isinstance(body["name"], str) \
                or not LOOK.fullmatch(body["name"]):
            raise ValueError("Choose a living-room look")
        return {"name": body["name"], "room": ROOM}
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
    with urllib.request.urlopen(req, timeout=6 if path in ("/weather", "/music", "/tvos/api/headlines") else 18) as response:
        return json.load(response)


def upstream_bytes(path, token):
    req = urllib.request.Request("http://127.0.0.1:18130" + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=12) as response:
        return response.read(12_000_000)


def photo(call, fetch, index):
    """A headline's picture, small enough to cross to the P3 as a data URL.
    The Mini's own /photo route fetches it, from its own list of hosts."""
    import subprocess
    import tempfile
    from urllib.parse import quote
    rows = call("/tvos/api/headlines", None).get("headlines") or []
    row = rows[index] if index < len(rows) and isinstance(rows[index], dict) else {}
    out = {"ok": True, "title": str(row.get("title") or "")[:180], "src": None}
    image = row.get("image")
    if not isinstance(image, str) or not image.startswith("https://"):
        return out
    raw = fetch("/photo?src=" + quote(image, safe=""))
    with tempfile.TemporaryDirectory() as folder:
        src, dst = Path(folder) / "in", Path(folder) / "out.jpg"
        src.write_bytes(raw)
        # sips ships with macOS: no Pillow, nothing to install.
        for size, quality in ((480, 55), (400, 45), (320, 40)):
            done = subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality),
                                   "-Z", str(size), str(src), "--out", str(dst)], capture_output=True, timeout=15)
            if done.returncode != 0 or not dst.exists():
                return out
            data = "data:image/jpeg;base64," + base64.b64encode(dst.read_bytes()).decode()
            if len(data) <= PHOTO_MAX:
                out["src"] = data
                return out
    return out


def handle(body, call, fetch=None):
    patch = validate(body)
    if body["action"] == "ambient":
        return ambient(call)
    if body["action"] == "photo":
        return photo(call, fetch, body["index"])
    if body["action"] == "look":
        result = call("/scene", patch)
        if not result.get("ok"):
            return {"ok": False, "error": "One or more lights did not take the look. Refresh to check the room."}
        return {"ok": True, "message": (result.get("label") or "Look") + " is on."}
    if body["action"] == "looks":
        result = call("/scenes?room=living%20room&guest=1", None)
        return {"ok": True, "looks": [{k: str(look[k])[:160] for k in ("name", "label", "desc") if k in look}
                for look in (result if isinstance(result, list) else [])]}
    if patch is not None:
        result = call("/set", patch)
        if not result.get("ok"):
            # Some bulbs may have changed; report a partial failure honestly.
            return {"ok": False, "error": "One or more lights did not accept the setting. Refresh to check the room."}
        return {"ok": True, "message": "Light control accepted. Refreshing room state."}
    result = call("/room?room=living%20room&guest=1", None)
    return {"ok": True, "scene": result.get("scene"), "lights": [{k: light[k] for k in
            ("name", "room", "supports", "reachable", "on", "brightness", "color", "color_temp") if k in light}
            for light in result.get("lights", []) if light.get("room") == ROOM and light.get("name") in NAMES]}


def ambient(call):
    """Fixed read requests only. No caller-supplied paths, files or music actions."""
    from urllib.parse import urlparse
    import time
    out = {"ok": True, "weather": None, "wallpapers": [], "music": None, "headlines": [], "layouts": {},
           "themePrefs": {"favorites": [], "deleted": []}}
    try:
        w = call("/weather", None)
        now, day = w.get("now") or {}, (w.get("days") or [{}])[0]
        if w.get("ok") and type(now.get("temp")) in (int, float):
            out["weather"] = {"temp": now["temp"], "sky": str(now.get("sky", ""))[:40],
                              "low": day.get("low"), "at": w.get("at"),
                              "fresh": bool(w.get("fresh")), "place": str(w.get("place", ""))[:80]}
    except Exception:
        pass
    try:
        pool = json.loads((Path.home() / "apps/homectl/var/wallpapers.json").read_text()).get("pool", [])
        for source, host in (("bing", "www.bing.com"), ("wallhaven", "w.wallhaven.cc")):
            for row in [p for p in pool if isinstance(p, dict) and p.get("from") == source][-32:][::-1]:
                url = urlparse(str(row.get("src", "")))
                if url.scheme == "https" and url.hostname == host and not url.username and not url.password and not url.port:
                    src = url.geturl()
                    if len(src) > 2048:
                        continue
                    out["wallpapers"].append({"id": hashlib.sha256(src.encode()).hexdigest()[:16],
                                              "src": src, "from": source,
                                              "title": str(row.get("title", ""))[:120],
                                              "credit": str(row.get("credit", ""))[:200]})
    except Exception:
        pass
    # Where the words stand on a theme made from a picture, as the phone
    # chose (homectl/wallpapers.py keeps the file and the same grammar).
    try:
        import re
        ok = re.compile(r"^(auto(:\d{1,2})?|(glass|poster|serif|fine|block),(rise|fade|wipe|zoom|type)"
                        r"(,(tl|tc|tr|ml|mc|mr|bl|bc|br|off)){5})$")
        kept = json.loads((Path.home() / "apps/homectl/var/theme_layouts.json").read_text())
        out["layouts"] = {k: v for k, v in list(kept.items())[:99]
                          if isinstance(k, str) and re.match(r"^\d\d-[a-z0-9-]{1,56}$", k) and isinstance(v, str) and ok.match(v)}
    except Exception:
        pass
    # The favourite and deleted themes (homectl/wallpapers.py keeps the file).
    try:
        import re
        kept = json.loads((Path.home() / "apps/homectl/var/theme_prefs.json").read_text())
        out["themePrefs"] = {k: [i for i in kept.get(k, []) if isinstance(i, str) and re.match(r"^\d\d-[a-z0-9-]{1,56}$", i)][:99]
                             for k in ("favorites", "deleted")}
    except Exception:
        pass
    try:
        m = call("/music", {"action": "current"})
        art = urlparse(str(m.get("art") or ""))
        if m.get("playing") and art.scheme == "https" and art.hostname == "i.scdn.co" and not art.username and not art.port:
            out["music"] = {k: m[k] for k in ("track", "artist", "progress_ms", "duration_ms") if k in m}
            out["music"].update(playing=True, art=art.geturl()[:2048], at=time.time())
            # The existing /music readout omits duration. Read the current
            # track's metadata with the Mini's existing Spotify login; only
            # the duration is returned, never the token or arbitrary metadata.
            duration = track_duration(m.get("uri", ""))
            if duration:
                out["music"]["duration_ms"] = duration
    except Exception:
        pass
    try:
        # The screensaver's stories, text only: no links, no image addresses.
        # A picture is asked for one at a time ("photo"), by its place here.
        for row in (call("/tvos/api/headlines", None).get("headlines") or [])[:PHOTO_STORIES]:
            if isinstance(row, dict) and isinstance(row.get("title"), str) and row["title"].strip():
                at = row.get("at")
                out["headlines"].append({"source": str(row.get("source") or "News")[:40],
                                         "title": row["title"].strip()[:180],
                                         "at": at if type(at) in (int, float) else None})
    except Exception:
        pass
    return out


def track_duration(uri):
    import re
    import time
    match = re.fullmatch(r"spotify:track:([A-Za-z0-9]{22})", str(uri))
    if not match:
        return None
    try:
        tok = json.loads((Path.home() / "apps/homectl/var/spotify_tokens.json").read_text())
        if float(tok.get("expires_at", 0)) <= time.time():
            return None  # The main Spotify adapter owns login refresh.
        req = urllib.request.Request("https://api.spotify.com/v1/tracks/" + match[1],
                                     headers={"Authorization": "Bearer " + tok["access_token"]})
        with urllib.request.urlopen(req, timeout=3) as response:
            duration = json.load(response).get("duration_ms")
        return duration if type(duration) is int and 0 < duration < 86400000 else None
    except Exception:
        return None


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
        out = handle(body, lambda path, patch: upstream(path, token, patch),
                     lambda path: upstream_bytes(path, token))
    except ValueError:
        out = {"ok": False, "error": "Invalid living-room light control"}
    except Exception:
        # Never return a credential, SSH diagnostic, or private server traceback.
        out = {"ok": False, "error": "Living-room light controller is unavailable"}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
