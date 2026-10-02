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


class PretendP3:
    """The living room TV, answering the way livingroom/server.mjs does."""

    FEATURES = ["pairing", "lights", "looks", "fullscreen", "right_click", "standby", "search",
                "volume", "lightsync", "ultra"]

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

    def run(self, actions: list) -> dict:
        message = "Control sent"
        for a in actions:
            kind = a.get("type")
            if self.ambient["sleeping"] and kind not in ("standby", "ambient_settings"):
                self.ambient["sleeping"] = False
                return {"ok": True, "woke": True, "message": "Living room is awake."}
            if kind == "home":
                self.title, self.app, message, self.ultra = "Home", None, "Home", None
            elif kind == "ultra":
                self.ultra = {"service": a["service"], "count": a.get("count", 1)}
                self.title, self.app = "TikTok" if a["service"] == "tiktok" else "Instagram", a["service"]
                message = f"{self.ultra['count']} feeds"
            elif kind == "ultra_do":
                message = PRETEND_SAYS[a["do"]] + ("" if a.get("feed") != "all" else " on every feed")
            elif kind == "launch":
                self.app = a.get("service")
                self.title = tvos.BY_ID.get(self.app, {}).get("name", "A website")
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
        def media(verb, seconds=30):
            if verb == "toggle":
                return {"ok": True, "say": "Paused at 12:04"}
            return {"ok": True, "say": f"{'Back' if verb == 'back' else 'Forward'} {seconds} s, at 12:04"}
        return tvos.Hands(show_page=show, home=home, launcher=ok, panel=lambda: dict(self.state),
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
