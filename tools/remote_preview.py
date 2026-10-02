"""Preview the phone remote (web/remote.html) with no room behind it.

Serves server.Handler on 127.0.0.1 in the dev profile (tests.support), with a
pretend P3 behind /living-room/ and pretend hands on the bedroom TV. Every
button can be pressed and nothing real moves: no TV, no light, no feeder, no
P3. The lights and the feeder are the dev profile's own simulators.

    .venv/bin/python tools/remote_preview.py [port] [--pool PATH]

Then open http://127.0.0.1:18147/remote (or /living-room/) in a window the
size of a phone. --pool points at a wallpapers.json to show real pictures;
without one the page shows its plain dark background.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests import support  # noqa: E402,F401  dev profile before anything else
import server  # noqa: E402
from homectl import feeder, livingroom_gateway as gw, tvos, wallpapers  # noqa: E402

args = [a for a in sys.argv[1:]]
POOL = None
if "--pool" in args:
    i = args.index("--pool")
    POOL = Path(args[i + 1])
    del args[i:i + 2]
PORT = int(args[0]) if args else 18147


# What a feed page answers to the ultra remote's buttons (tvos/feed.js).
PRETEND_SAYS = {"like": "Liked", "comments": "Comments open", "save": "Saved", "pause": "Paused"}


class PretendVideo:
    """A video that plays on its own clock, for the phone's video card. It
    answers the way tvos/media.js does on a real page."""

    def __init__(self, title: str, length: int, app: str | None) -> None:
        self.title, self.length, self.app = title, length, app
        self.at, self.since, self.paused, self.captions = length * .3, time.time(), False, False

    def now(self) -> float:
        if self.paused:
            return self.at
        return min(self.length, self.at + time.time() - self.since)

    def read(self) -> dict:
        at = self.now()
        skip = "Skip Intro" if self.app == "netflix" and at < 90 else None
        return {"ok": True, "found": True, "app": self.app, "title": self.title,
                "at": round(at), "length": self.length, "paused": self.paused,
                "skip": skip, "next": True, "captions": self.captions}

    def press(self, verb: str, seconds: float = 10, to: float | None = None) -> dict:
        say = ""
        if verb == "status":
            return self.read()
        here = self.now()
        if verb == "toggle":
            self.paused = not self.paused
        elif verb == "seek":
            here = max(0.0, min(self.length - 1, float(to or 0)))
        elif verb in ("back", "forward"):
            here = max(0.0, min(self.length - 1, here + (seconds if verb == "forward" else -seconds)))
        elif verb == "skip":
            if not self.read()["skip"]:
                return {"ok": False, "why": "nothing to skip right now"}
            here, say = 91.0, "Skip Intro"
        elif verb == "next":
            here, say = 0.0, "Next episode"
        elif verb == "captions":
            self.captions = not self.captions
            say = "Captions on" if self.captions else "Captions off"
        elif verb == "fullscreen":
            say = "Full screen"
        self.at, self.since = here, time.time()
        return {**self.read(), "say": say}


RING = ["flow", "aurora", "sky", "photos", "smiski",
        *[f"{n:02d}-theme-{n}" for n in range(1, 51)]]


def ring_step(at: int, step: int) -> tuple[int, dict]:
    at = (at + step) % len(RING)
    sid = RING[at]
    name = sid.capitalize() if not sid[0].isdigit() else f"Theme {int(sid[:2])}"
    return at, {"scene": sid, "name": name, "n": at + 1, "of": len(RING)}


class PretendP3:
    """The living room TV, answering the way livingroom/server.mjs does."""

    FEATURES = ["pairing", "lights", "looks", "fullscreen", "right_click", "standby", "search",
                "volume", "lightsync", "ultra", "media", "themes"]

    def __init__(self) -> None:
        self.title, self.app = "Home", None
        self.ultra = None
        self.ambient = {"sleeping": False, "scene": "generative", "rotating": True, "idleMinutes": 5,
                        "available": ["landscape", "futuristic", "generative", "aurora", "sky"],
                        "wallpaper": None}

    def request(self, path: str, method: str, body: bytes | None):
        tail = gw.remote_path(path, method)
        if not tail:
            return 404, b'{"error":"No such living-room control."}', "application/json", None
        data = json.loads(body or b"{}") if method == "POST" else {}
        if tail == "/api/status":
            out = {"connected": True, "title": self.title, "url": None, "ambient": dict(self.ambient),
                   "room": "Living room", "device": "P3", "features": self.FEATURES,
                   "app": self.app, "recent": [], "ultra": self.ultra}
        elif tail == "/api/actions":
            out = self.run(data.get("actions") or [])
        elif tail == "/api/command":
            text = str(data.get("text", "")).lower()
            if "light" in text:
                out = {"ok": True, "message": "Light control accepted. Refreshing room state."}
            else:
                try:
                    out = self.run([tvos.command(text)])
                except ValueError as e:
                    return 400, json.dumps({"ok": False, "error": str(e)}).encode(), "application/json", None
        elif tail == "/api/wake":
            woke, self.ambient["sleeping"] = self.ambient["sleeping"], False
            out = {"ok": True, "woke": woke}
        else:
            out = {"ok": True}
        return 200, json.dumps(out).encode(), "application/json", None

    video: PretendVideo | None = None

    def run(self, actions: list) -> dict:
        message = "Control sent"
        for a in actions:
            kind = a.get("type")
            if kind == "theme":
                started = not self.ambient["sleeping"]
                self.ambient["sleeping"], self.title, self.app, self.video = True, "Home", None, None
                self.ring, t = ring_step(getattr(self, "ring", 0), 0 if started else a["step"])
                self.ambient["view"] = t["scene"]
                return {"ok": True, "message": f"{t['name']} · {t['n']} of {t['of']}", "theme": t}
            if kind == "media":
                if a.get("verb") == "status" or not self.video:
                    return {"ok": True, "media": self.video.read() if self.video else None}
                got = self.video.press(a["verb"], 10, a.get("to"))
                if not got["ok"]:
                    return {"ok": False, "error": got["why"].capitalize() + "."}
                return {"ok": True, "message": got["say"] or "Control sent", "media": got}
            if self.ambient["sleeping"] and kind not in ("standby", "ambient_settings"):
                self.ambient["sleeping"] = False
                return {"ok": True, "woke": True, "message": "Living room is awake."}
            if kind == "home":
                self.title, self.app, message, self.ultra = "Home", None, "Home", None
                self.video = None
            elif kind == "ultra":
                self.ultra = {"service": a["service"], "count": a.get("count", 1)}
                self.title, self.app = "TikTok" if a["service"] == "tiktok" else "Instagram", a["service"]
                message = f"{self.ultra['count']} feeds"
            elif kind == "ultra_do":
                message = PRETEND_SAYS[a["do"]] + ("" if a.get("feed") != "all" else " on every feed")
            elif kind == "launch":
                self.app = a.get("service")
                self.title = tvos.BY_ID.get(self.app, {}).get("name", "A website")
                self.video = PretendVideo("Severance · S2:E3 Who Is Alive?", 3300,
                                          "netflix" if self.app == "netflix" else None)
                message = "Opened " + self.title + " website"
            elif kind == "standby":
                scene = a.get("scene") or "auto"
                self.ambient.update(sleeping=True, rotating=scene == "auto",
                                    scene="generative" if scene == "auto" else scene,
                                    wallpaper=a.get("wallpaper"))
                self.title, self.app = "Home", None
                message = "Wallpaper selected. Loading on the TV." if a.get("wallpaper") else "Ambient on the TV."
            elif kind == "lightsync":
                self.title, self.app, message = "Light sync", None, "Light sync"
            elif kind == "ambient_settings":
                self.ambient["idleMinutes"] = a.get("idleMinutes")
                message = (f"Ambient starts after {a['idleMinutes']} idle minutes."
                           if a.get("idleMinutes") else "Automatic ambient is off.")
        return {"ok": True, "message": message}


class PretendHands:
    """The bedroom stage, holding one app at a time and answering yes."""

    def __init__(self) -> None:
        self.state = {"open": False}

    def hands(self) -> tvos.Hands:
        ok = lambda *a: {"ok": True}  # noqa: E731

        def show(url):
            self.state = {"open": True, "src": url, "title": ""}
            return {"ok": True}

        def home():
            self.state = {"open": False}
            return {"ok": True}

        def ultra(url, count, service):
            self.state = {"open": True, "src": url, "title": "",
                          "ultra": {"service": service, "count": count}}
            return {"ok": True}
        video = PretendVideo("Big Buck Bunny 60fps 4K · Blender", 635, "youtube")

        def media(verb, seconds=30, to=None):
            return video.press(verb, seconds, to)
        spot = {"at": 0}

        def launcher(act):
            if act.get("do") != "tvos_theme":
                return {"ok": True}
            spot["at"], t = ring_step(spot["at"], act["step"])
            return {"ok": True, "theme": t}
        return tvos.Hands(show_page=show, home=home, launcher=launcher, panel=lambda: dict(self.state),
                          keys=ok, type_text=ok, click_at=ok, pointer=lambda *a: None,
                          scroll=lambda *a: None, media=media,
                          nav=lambda h: {"ok": True, "moved": True}, fill=ok,
                          volume=ok, lightsync=ok, tv_power=ok, tv_input=ok,
                          ultra=ultra, ultra_key=lambda *a: None,
                          ultra_do=lambda verb, feed: {"ok": True, "say": PRETEND_SAYS[verb]})


def main() -> None:
    p3 = PretendP3()
    gw.Gateway.from_file = staticmethod(lambda: p3)
    gw.PUBLIC_ORIGIN = f"http://127.0.0.1:{PORT}"
    server.TOKEN = ""          # loopback only; nothing real is baked into the page
    server._TVOS["remote"] = tvos.Remote(PretendHands().hands(),
                                         tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
    if POOL:
        wallpapers.FILE = POOL
    if not feeder.SCHEDULE_FILE.exists():
        meals = [{"time": "06:30", "portions": 6, "days": 127, "on": True},
                 {"time": "19:08", "portions": 4, "days": 127, "on": True}]
        feeder._save_copy(meals, feeder.encode_plan(meals), True, "preview")
    httpd = server.QuietHTTPServer(("127.0.0.1", PORT), server.Handler)
    print(f"remote preview: http://127.0.0.1:{PORT}/remote", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
