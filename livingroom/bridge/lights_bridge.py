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
PHOTO_STORIES = 19     # the screensaver's stories: sixteen real, three Onion (server.py)
PHOTO_MAX = 30000      # the P3 reads at most 32 KB from this script
LOOK = re.compile(r"[a-z0-9_]{1,40}")
NAMES = frozenset(("Living room lamp", "living room TV light", "Living room ikea lamp"))
# The two floor lamps beside the TV hold three colour bulbs each. The TV's
# Lamps menu sets any of the six, a whole lamp, both lamps, or one place in
# both lamps ("lamp top"). These are the only names it may send.
LAMPS = ("Left lamp", "Right lamp")
PLACES = ("top", "middle", "bottom")
BULBS = tuple(f"{lamp} {place}" for lamp in LAMPS for place in PLACES)
LAMP_NAMES = frozenset(BULBS) | frozenset(LAMPS) | {"the lamps"} | {"lamp " + place for place in PLACES}
STOP = re.compile(r"[0-9a-fA-F]{6}|[2-9]\d{3}k")
# A theme is what the six bulbs wore, kept by name. The TV has no keyboard,
# so it saves under one of these names and no other (homectl/lampthemes.py
# holds the same list).
THEME_NAMES = ("Cozy", "Focus", "Night", "Party", "Movie", "Morning", "Dinner", "Chill")
# What the TV's screensaver shows: a theme's id or a scene's name.
VIEW = re.compile(r"[a-z0-9-]{1,60}")


def validate(body):
    if not isinstance(body, dict) or body.get("action") not in (
            "snapshot", "set", "ambient", "looks", "look", "photo", "gradient", "save", "theme", "theme_save",
            "standby"):
        raise ValueError("Unsupported light control")
    if body["action"] == "standby":
        # The screensaver came, went or changed: the lamps wear a theme that
        # names colours (homectl/themelights.py). `strip`: the P3 drives the
        # strip from its own screen. Nothing here names a light or a colour.
        if set(body) - {"action", "on", "view", "strip"} or type(body.get("on")) is not bool \
                or type(body.get("strip", False)) is not bool \
                or not (body.get("view") is None or (isinstance(body["view"], str) and VIEW.fullmatch(body["view"]))):
            raise ValueError("Unsupported light control")
        return {"on": body["on"], "view": body.get("view"), "strip": body.get("strip", False)}
    if body["action"] == "theme":
        if set(body) != {"action", "name"} or not isinstance(body["name"], str) or not LOOK.fullmatch(body["name"]):
            raise ValueError("Choose a lamp theme")
        return {"name": body["name"]}
    if body["action"] == "theme_save":
        if set(body) != {"action", "label"} or body["label"] not in THEME_NAMES:
            raise ValueError("Choose a name for the theme")
        return {"label": body["label"]}
    if body["action"] == "save":
        # The room as it is now, kept as a look. The name is made here.
        if set(body) != {"action"}:
            raise ValueError("Unsupported light control")
        return None
    if body["action"] == "gradient":
        # A lamp's bulbs from top to bottom: colours, or a white ("2700k").
        stops = body.get("stops")
        if set(body) != {"action", "name", "stops"} or body["name"] not in (*LAMPS, "the lamps") \
                or not isinstance(stops, list) or not 1 <= len(stops) <= 3 \
                or not all(isinstance(stop, str) and STOP.fullmatch(stop) for stop in stops):
            raise ValueError("Choose a lamp and its colours")
        return {"name": body["name"], "gradient": [stop.lower() for stop in stops], "room": ROOM, "strict": True}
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
    if set(body) - {"action", "name", "names", "on", "brightness", "color", "color_temp"}:
        raise ValueError("Unsupported light control")
    # `names` is the Lamps menu's: any of the six bulbs, picked one by one.
    names = body.get("names")
    if names is not None:
        if "name" in body or not isinstance(names, list) or not 1 <= len(names) <= len(BULBS) \
                or not all(isinstance(n, str) and n in LAMP_NAMES for n in names) or len(set(names)) != len(names):
            raise ValueError("Choose a lamp bulb")
    name = body.get("name", "all")
    if names is None and name != "all" and name not in NAMES and name not in LAMP_NAMES:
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
    if names is not None:
        return dict(patch, names=list(names), room=ROOM, strict=True)
    return dict(patch, name=name, room=ROOM, strict=True)


def upstream(path, token, body=None):
    payload = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:18130" + path, data=payload,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=6 if path in ("/weather?days=7", "/music", "/tvos/api/headlines") else 18) as response:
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
    if body["action"] == "standby":
        result = call("/tvos/api/standby/living", patch)
        if not isinstance(result, dict) or not result.get("ok"):
            return {"ok": False, "error": "The lamps did not hear the screensaver."}
        following = result.get("following")
        return {"ok": True, "following": following if isinstance(following, str) and VIEW.fullmatch(following) else None,
                "strip": bool(result.get("strip"))}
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
    if body["action"] in ("theme", "theme_save"):
        saving = body["action"] == "theme_save"
        try:
            result = call("/lamps/themes/save" if saving else "/lamps/themes/apply", patch)
        except Exception:
            result = None
        if not isinstance(result, dict) or not result.get("ok"):
            return {"ok": False, "error": "The theme was not saved. Are the lamps on?" if saving
                    else "One or more bulbs did not take the theme. Refresh to check the room."}
        label = str(result.get("label") or "")[:20]
        return {"ok": True, "message": ("Saved as " + label + ".") if saving else (label + " is on.")}
    if body["action"] == "save":
        # "Lamps", then "Lamps 2", "Lamps 3": the first name no look has. The
        # TV has no keyboard, and the phone can give the look a better name.
        taken = {str(look.get("label", "")).lower() for look in (call("/scenes?room=living%20room&guest=1", None) or [])
                 if isinstance(look, dict)}
        label = next(label for label in ["Lamps"] + [f"Lamps {n}" for n in range(2, 60)] if label.lower() not in taken)
        result = call("/presets/capture", {"label": label, "room": ROOM})
        if not isinstance(result, dict) or not result.get("name"):
            return {"ok": False, "error": "The look was not saved."}
        return {"ok": True, "message": "Saved as " + label + ".", "name": str(result["name"])[:60], "label": label}
    if body["action"] == "gradient":
        result = call("/set", patch)
        if not result.get("ok"):
            return {"ok": False, "error": "One or more bulbs did not take the gradient. Refresh to check the room."}
        return {"ok": True, "message": "Gradient accepted. Refreshing room state."}
    if patch is not None and "names" in patch:
        # One call for each name, side by side: a bulb takes about half a
        # second, and six one after another is a slow wave down the lamps.
        from concurrent.futures import ThreadPoolExecutor
        rest = {k: v for k, v in patch.items() if k != "names"}
        with ThreadPoolExecutor(max_workers=len(patch["names"])) as pool:
            results = list(pool.map(lambda n: call("/set", dict(rest, name=n)), patch["names"]))
        if not all(isinstance(r, dict) and r.get("ok") for r in results):
            return {"ok": False, "error": "One or more bulbs did not accept the setting. Refresh to check the room."}
        return {"ok": True, "message": "Light control accepted. Refreshing room state."}
    if patch is not None:
        result = call("/set", patch)
        if not result.get("ok"):
            # Some bulbs may have changed; report a partial failure honestly.
            return {"ok": False, "error": "One or more lights did not accept the setting. Refresh to check the room."}
        return {"ok": True, "message": "Light control accepted. Refreshing room state."}
    result = call("/room?room=living%20room&guest=1", None)
    seen = [light for light in result.get("lights", []) if isinstance(light, dict) and light.get("room") == ROOM]
    # The six lamp bulbs ride beside the room's lights, in their own list and
    # in their own order, so the TV's home row still shows three lights.
    by_name = {light.get("name"): light for light in seen}
    # The lamps' saved themes ride along, so the menu needs no second link.
    try:
        kept = call("/lamps/themes", None)
    except Exception:
        kept = {}
    themes = []
    for theme in (kept.get("themes") if isinstance(kept, dict) else None) or []:
        if not isinstance(theme, dict) or not LOOK.fullmatch(str(theme.get("name", ""))) or not isinstance(theme.get("bulbs"), dict):
            continue
        themes.append({"name": theme["name"], "label": str(theme.get("label") or theme["name"])[:20],
                       "bulbs": {name: {k: entry[k] for k in ("on", "brightness", "color", "color_temp") if k in entry}
                                 for name, entry in theme["bulbs"].items() if name in BULBS and isinstance(entry, dict)}})
    return {"ok": True, "themes": themes[:12], "theme_names": list(THEME_NAMES),
            "scene": result.get("scene"), "lights": [{k: light[k] for k in
            ("name", "room", "supports", "reachable", "on", "brightness", "color", "color_temp") if k in light}
            for light in seen if light.get("name") in NAMES],
            "lamps": [{k: by_name[name][k] for k in ("name", "group", "reachable", "on", "brightness", "color", "color_temp")
                       if k in by_name[name]} for name in BULBS if name in by_name]}


def ambient(call):
    """Fixed read requests only. No caller-supplied paths, files or music actions."""
    from urllib.parse import urlparse
    import time
    out = {"ok": True, "weather": None, "wallpapers": [], "music": None, "headlines": [], "layouts": {},
           "themePrefs": {"favorites": [], "deleted": []}}
    try:
        w = call("/weather?days=7", None)
        now, day = w.get("now") or {}, (w.get("days") or [{}])[0]
        if w.get("ok") and type(now.get("temp")) in (int, float):
            num = lambda v: v if type(v) in (int, float) else None
            # Today and the six days after it, and the next twelve hours, for
            # the screensaver's forecast panel and a theme's own forecast.
            days = [{"date": str(d.get("date", ""))[:10], "high": num(d.get("high")), "low": num(d.get("low")),
                     "sky": str(d.get("sky", ""))[:40], "rain": num(d.get("rain"))}
                    for d in (w.get("days") or [])[:7] if isinstance(d, dict)]
            hours = [{"at": str(h.get("at", ""))[:16], "temp": num(h.get("temp")),
                      "sky": str(h.get("sky", ""))[:40], "rain": num(h.get("rain"))}
                     for h in (w.get("hours") or [])[:12] if isinstance(h, dict)]
            out["weather"] = {"temp": now["temp"], "sky": str(now.get("sky", ""))[:40],
                              "high": day.get("high"), "low": day.get("low"), "at": w.get("at"),
                              "fresh": bool(w.get("fresh")), "place": str(w.get("place", ""))[:80],
                              "days": days, "hours": hours}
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
