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
from homectl import feeder, livingroom_gateway as gw, remote_scenes, tvos, wallpapers  # noqa: E402

args = [a for a in sys.argv[1:]]
POOL = None
if "--pool" in args:
    i = args.index("--pool")
    POOL = Path(args[i + 1])
    del args[i:i + 2]
PORT = int(args[0]) if args else 18147


# What a feed page answers to the ultra remote's buttons (tvos/feed.js).
PRETEND_SAYS = {"like": "Liked", "comments": "Comments open", "save": "Saved", "pause": "Paused"}
# The picture of the TV the phone taps on: any still from the repo.
SHOT = (Path(__file__).resolve().parents[1] / "design/screensavers/shots/00-example.jpg").read_bytes()
SONGS = [("Pink + White", "Frank Ocean", 184), ("Nights", "Frank Ocean", 307), ("Ivy", "Frank Ocean", 249)]


class PretendVideo:
    """A video, or a song when the app is a music app, that plays on its own
    clock for the phone's Video and Music faces. It answers the way
    tvos/media.js does on a real page."""

    def __init__(self, title: str, length: int, app: str | None, artist: str | None = None) -> None:
        self.title, self.length, self.app, self.artist = title, length, app, artist
        self.music = app in ("spotify", "applemusic")
        self.at, self.since, self.paused, self.captions = length * .3, time.time(), False, False
        self.fullscreen, self.liked, self.shuffle, self.song = False, False, False, 0

    @classmethod
    def songs(cls, app: str) -> "PretendVideo":
        title, artist, length = SONGS[0]
        return cls(title, length, app, artist)

    def now(self) -> float:
        if self.paused:
            return self.at
        return min(self.length, self.at + time.time() - self.since)

    def read(self) -> dict:
        at = self.now()
        skip = "Skip Intro" if self.app == "netflix" and at < 90 else None
        return {"ok": True, "found": True, "app": self.app, "kind": "music" if self.music else "video",
                "title": self.title, "artist": self.artist, "at": round(at), "length": self.length,
                "paused": self.paused, "skip": skip, "next": True, "previous": True,
                "captions": None if self.music else self.captions,
                "fullscreen": False if self.music else self.fullscreen,
                "liked": self.liked if self.music else None, "shuffle": self.shuffle if self.music else None}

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
        elif verb in ("next", "previous") and self.music:
            self.song = (self.song + (1 if verb == "next" else -1)) % len(SONGS)
            self.title, self.artist, self.length = SONGS[self.song]
            here, say = 0.0, "Next song" if verb == "next" else "Previous song"
        elif verb == "next":
            here, say = 0.0, "Next episode"
        elif verb == "previous":
            here, say = 0.0, "From the start"
        elif verb == "captions":
            self.captions = not self.captions
            say = "Captions on" if self.captions else "Captions off"
        elif verb in ("fullscreen", "exit_fullscreen"):
            want = verb == "fullscreen"
            if self.fullscreen == want:
                return {**self.read(), "say": "Already full screen" if want else "Not full screen"}
            self.fullscreen, say = want, "Full screen" if want else "Full screen off"
        elif verb in ("like", "shuffle"):
            if not self.music:
                return {"ok": False, "why": f"only the music apps have {verb}"}
            if verb == "like":
                self.liked, say = not self.liked, "Liked" if not self.liked else "Removed from your likes"
            else:
                self.shuffle, say = not self.shuffle, "Shuffle on" if not self.shuffle else "Shuffle off"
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
                "volume", "lightsync", "ultra", "media", "themes", "links", "picture"]

    def __init__(self) -> None:
        self.title, self.app = "Home", None
        self.ultra, self.recent, self.url = None, [], None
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
                   "app": self.app, "url": self.url, "recent": self.recent[:6], "resume": {},
                   "ultra": self.ultra}
        elif tail == "/api/shot":
            if self.title == "Home" or self.ambient["sleeping"]:
                return 409, b'{"error":"Open an app first."}', "application/json", None
            return 200, SHOT, "image/jpeg", None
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
                self.video, self.url = None, None
            elif kind == "ultra":
                self.ultra = {"service": a["service"], "count": a.get("count", 1)}
                self.title, self.app = "TikTok" if a["service"] == "tiktok" else "Instagram", a["service"]
                message = f"{self.ultra['count']} feeds"
            elif kind == "ultra_do":
                message = PRETEND_SAYS[a["do"]] + ("" if a.get("feed") != "all" else " on every feed")
            elif kind == "launch":
                self.app, self.ultra = a.get("service"), None
                self.title = tvos.BY_ID.get(self.app, {}).get("name", "A website")
                self.url = "https://example.com/" + str(self.app)
                self.video = (PretendVideo.songs(self.app) if self.app in ("spotify", "applemusic")
                              else PretendVideo("Severance · S2:E3 Who Is Alive?", 3300,
                                                "netflix" if self.app == "netflix" else None))
                self.recent = [self.app] + [x for x in self.recent if x != self.app]
                message = "Opened " + self.title
            elif kind == "open":
                self.url, self.ultra = a["url"], None
                self.app = tvos.app_for(self.url)
                self.title = tvos.link_name(self.url)
                self.video = PretendVideo("A pasted video", 600, self.app) if self.app == "youtube" else None
                message = "Opened " + self.title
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
        self.saver = {"on": False, "view": None}

    def hands(self) -> tvos.Hands:
        ok = lambda *a: {"ok": True}  # noqa: E731

        def show(url):
            # An app opened over the screensaver ends it (tvos/os.js).
            self.state = {"open": True, "src": url, "title": ""}
            self.saver = {"on": False, "view": None}
            return {"ok": True}

        def home():
            self.state = {"open": False}
            return {"ok": True}

        def ultra(url, count, service):
            self.state = {"open": True, "src": url, "title": "",
                          "ultra": {"service": service, "count": count}}
            return {"ok": True}
        video = PretendVideo("Big Buck Bunny 60fps 4K · Blender", 635, "youtube")
        music = PretendVideo.songs("spotify")

        def media(verb, seconds=30, to=None):
            src = self.state.get("src") or ""
            return (music if "spotify" in src else video).press(verb, seconds, to)
        spot = {"at": 0}

        def launcher(act):
            do = act.get("do")
            if do == "tvos_standby":
                self.saver = {"on": True, "view": RING[spot["at"]]}
            elif do == "tvos_key" and self.saver["on"]:
                self.saver = {"on": False, "view": None}
            if do != "tvos_theme":
                return {"ok": True}
            spot["at"], t = ring_step(spot["at"], 0 if not self.saver["on"] else act["step"])
            self.saver = {"on": True, "view": t["scene"]}
            return {"ok": True, "theme": t}
        return tvos.Hands(show_page=show, home=home, launcher=launcher, panel=lambda: dict(self.state),
                          keys=ok, type_text=ok, click_at=ok, pointer=lambda *a: None,
                          scroll=lambda *a: None, media=media,
                          nav=lambda h: {"ok": True, "moved": True}, fill=ok,
                          volume=ok, lightsync=ok, tv_power=ok, tv_input=ok,
                          ultra=ultra, ultra_key=lambda *a: None,
                          ultra_do=lambda verb, feed: {"ok": True, "say": PRETEND_SAYS[verb]},
                          standby=lambda: dict(self.saver))


def main() -> None:
    p3 = PretendP3()
    gw.Gateway.from_file = staticmethod(lambda: p3)
    gw.PUBLIC_ORIGIN = f"http://127.0.0.1:{PORT}"
    server.TOKEN = ""          # loopback only; nothing real is baked into the page
    server._TVOS["remote"] = tvos.Remote(PretendHands().hands(),
                                         tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
    # The bedroom's picture, while an app is open, and scenes kept apart
    # from the real ones.
    hands = server._TVOS["remote"].hands
    server._tvos_shot = lambda: (SHOT, "") if hands.panel().get("open") else (None, "Open an app first.")
    remote_scenes.FILE = Path(tempfile.mkdtemp()) / "remote_scenes.json"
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
