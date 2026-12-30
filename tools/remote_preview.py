"""Preview the phone remote (web/remote.html) with no room behind it.

Serves server.Handler on 127.0.0.1 in the dev profile (tests.support), with a
pretend P3 behind /living-room/ and pretend hands on the bedroom TV. Every
button can be pressed and nothing real moves: no TV, no light, no feeder, no
P3. The lights, the feeder and the living room's own TV (the LG) are the dev
profile's own simulators.

A video app opens on its menus, with nothing playing, the way a real one
does. A click on the pad or the picture, or OK, starts a video, and Back
leaves it. A music app has its song from the start.

    .venv/bin/python tools/remote_preview.py [port] [--pool PATH] [--as EMAIL] [--signed-out]

Then open http://127.0.0.1:18147/remote (or /living-room/) in a window the
size of a phone. --pool points at a wallpapers.json to show real pictures;
without one the page shows its plain dark background. --as shows the page a
signed-in person gets through the public door, such as a guest's
(--as aaronmhung@gmail.com), and applies that person's limits to every call.
--signed-out shows a TV whose YouTube nobody signed in to: its Home is empty,
and the phone offers more like the last video watched in that room.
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
from homectl import alarms, feeder, firetv, lgtv, livingroom_gateway as gw, remote_scenes, tvos, wallpapers, ytsearch  # noqa: E402

args = [a for a in sys.argv[1:]]
POOL = None
if "--pool" in args:
    i = args.index("--pool")
    POOL = Path(args[i + 1])
    del args[i:i + 2]
AS = None
if "--as" in args:
    i = args.index("--as")
    AS = args[i + 1].strip().lower()
    del args[i:i + 2]
SIGNED_OUT = "--signed-out" in args
if SIGNED_OUT:
    args.remove("--signed-out")
PORT = int(args[0]) if args else 18147


# What a feed page answers to the ultra remote's buttons (tvos/feed.js).
PRETEND_SAYS = {"like": "Liked", "comments": "Comments open", "save": "Saved", "pause": "Paused"}
# The same three buttons on TikTok or Reels open as one app (tvos/media.js).
FEED_APPS, FEED_VERBS = ("tiktok", "instagram", "x"), ("like", "comments", "save", "speed")


def feed_says(room, verb: str) -> str:
    """Speed is a switch the page keeps: 2x, then normal again. A page that
    opens starts at normal speed (the rooms set `fast` back). Comments open
    and close the same way."""
    if verb == "comments":
        room.comments = not getattr(room, "comments", False)
        return "Comments open" if room.comments else "Comments closed"
    if verb != "speed":
        return PRETEND_SAYS[verb]
    room.fast = not getattr(room, "fast", False)
    return "2x speed" if room.fast else "Normal speed"
# The picture of the TV the phone taps on: any still from the repo.
SHOT = (Path(__file__).resolve().parents[1] / "design/screensavers/shots/00-example.jpg").read_bytes()
SONGS = [("Pink + White", "Frank Ocean", 184), ("Nights", "Frank Ocean", 307), ("Ivy", "Frank Ocean", 249)]


# The episode the pretend show is on, as tvos/media.js names it.
EPISODE = {"show": "Severance", "season": 2, "number": 3, "name": "Who Is Alive?"}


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
                "episode": EPISODE if self.title.startswith("Severance") else None,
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


MUSIC = ("spotify", "applemusic")
BUNNY = "aqz-KE-bpKQ"   # Big Buck Bunny on YouTube, the pretend video


def pretend_list(playing: bool) -> dict:
    """What tvos/media.js's `list` reads off YouTube: Up next beside a
    video, or the picks on Home. Real videos from YouTube, so the phone's
    pictures load; one fixed video with no internet."""
    if SIGNED_OUT and not playing:
        return {"ok": True, "verb": "list", "page": "home", "signed": False, "playing": "", "videos": []}
    try:
        got = ytsearch.related(BUNNY) if playing else ytsearch.search("blender open movie")
        vids = got.get("results") or []
    except Exception:
        vids = []
    vids = vids or [{"id": BUNNY, "title": "Big Buck Bunny 60fps 4K", "channel": "Blender",
                     "views": "15M views", "age": "11 years ago", "length": "10:35", "live": False, "short": False}]
    out = {"ok": True, "verb": "list", "page": "watch" if playing else "home", "signed": True,
           "playing": BUNNY if playing else "", "videos": [dict(v, list="", mix=False) for v in vids[:20]],
           "home": [], "home_wait": False}
    if playing and not SIGNED_OUT:
        # The TV's own picks, read behind the video.
        out["home"] = pretend_list(False)["videos"]
    return out


def pretend_comments(room, verb: str) -> dict:
    """YouTube's comments panel, or a feed's: open, closed, and a scroll."""
    if verb == "comments":
        room.comments = not getattr(room, "comments", False)
        return {"ok": True, "verb": verb, "say": "Comments open" if room.comments else "Comments closed",
                "comments": room.comments}
    if not getattr(room, "comments", False):
        return {"ok": False, "why": "No comments are open"}
    return {"ok": True, "verb": verb, "say": "", "comments": True}


def pretend_video(app: str | None) -> PretendVideo:
    """The video a click on an app's menus starts."""
    if app == "youtube":
        return PretendVideo("Big Buck Bunny 60fps 4K · Blender", 635, "youtube")
    return PretendVideo("Severance · S2:E3 Who Is Alive?", 3300, "netflix" if app == "netflix" else None)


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
                "volume", "volume_level", "lightsync", "ultra", "media", "themes", "links", "picture", "island",
                "feed_buttons", "feed_speed", "videosync", "games"]

    def __init__(self) -> None:
        self.title, self.app = "Home", None
        # Windows' volume, as a number, and the keys it was pressed with.
        self.level, self.muted, self.keys = 30, False, []
        self.ultra, self.recent, self.url = None, [], None
        # Which game is up: its id, "menu" for the list of games, or None.
        self.game, self.game_keys = None, []
        # The island's presses as the P3 took them, and the Mini's saved island.
        self.island, self.island_state = [], None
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
                   "ultra": self.ultra, "game": self.game,
                   "volume": {"level": self.level, "max": 100, "muted": self.muted, "age": 0}}
            # Where Back goes, the way the P3 says it (server.mjs backPlan):
            # from a video, the app's menus; from the menus, the TV's home.
            if self.app and self.title != "Home" and not self.ultra and not self.game:
                out["back"] = {"to": tvos.BY_ID[self.app]["name"] if self.video else "TV home"}
        elif tail == "/api/volume":
            out = {"ok": True, "level": self.level, "max": 100, "muted": self.muted}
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

    def fx(self, body: bytes):
        """An intercom message or an effect (homectl/fx.py). The pretend TV
        takes every one, and keeps the last for a test to read."""
        self.last_fx = json.loads(body or b"{}").get("fx")
        return 200, b'{"ok":true}'

    def fx_stop(self):
        self.last_fx, self.stops = None, getattr(self, "stops", 0) + 1
        return 200, b'{"ok":true}'

    # Video sync (livingroom/videosync.mjs): what the PC answers the Mini's
    # plan. A locked app reads as protected, any other app with a video plays.
    LOCKED = ("netflix", "hbo", "disney", "appletv")

    def videosync(self, body: bytes):
        self.videosync_plan = json.loads(body or b"{}")
        app = self.app if self.title != "Home" else None
        state = "none" if app is None else "protected" if app in self.LOCKED else "playing"
        return 200, json.dumps({"ok": True, "state": state, "app": app is not None,
                                "send": bool(self.videosync_plan.get("send"))}).encode()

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
                verb = a.get("verb")
                if verb == "list":
                    return {"ok": True, "list": pretend_list(bool(self.video)) if self.app == "youtube" else None}
                if verb in ("comments_up", "comments_down") or (verb == "comments" and self.app == "youtube"):
                    got = pretend_comments(self, verb)
                    if not got["ok"]:
                        return {"ok": False, "error": got["why"] + "."}
                    return {"ok": True, "comments": True} if verb != "comments" else \
                        {"ok": True, "message": got["say"], "comments": got["comments"],
                         "media": self.video.read() if self.video else None}
                if a.get("verb") in FEED_VERBS and self.app in FEED_APPS:
                    said = feed_says(self, a["verb"])
                    return {"ok": True, "message": said, "media": None,
                            **({"comments": self.comments} if verb == "comments" else {})}
                if a.get("verb") == "status" or not self.video:
                    return {"ok": True, "media": self.video.read() if self.video else None,
                            "comments": bool(getattr(self, "comments", False))}
                got = self.video.press(a["verb"], 10, a.get("to"))
                if not got["ok"]:
                    return {"ok": False, "error": got["why"].capitalize() + "."}
                return {"ok": True, "message": got["say"] or "Control sent", "media": got}
            # The volume is Windows' own: it wakes nothing.
            if kind == "volume":
                self.level = max(0, min(100, int(a["level"])))
                return {"ok": True, "message": f"Volume {self.level}",
                        "volume": {"level": self.level, "max": 100, "muted": self.muted}}
            if kind == "key" and a.get("key") in ("volume_up", "volume_down", "mute"):
                self.keys.append(a["key"])
                self.level = max(0, min(100, self.level + {"volume_up": 2, "volume_down": -2}.get(a["key"], 0)))
                self.muted = self.muted != (a["key"] == "mute")
                message = "Control sent"
                continue
            # The island's door (livingroom/server.mjs): no queue, no wake.
            if kind == "island":
                if "state" in a:
                    self.island_state = a["state"]
                elif self.game != "island":
                    return {"ok": False, "error": "Open the island first."}
                else:
                    self.island.append(a)
                continue
            # A press that goes somewhere new (an app, a link, Home) wakes
            # the screen and goes; any other press only wakes it, as on the
            # real P3 (livingroom/server.mjs). The phone shows Home while the
            # TV sleeps, so its first tap is often an app.
            if self.ambient["sleeping"] and kind not in ("standby", "ambient_settings"):
                self.ambient["sleeping"] = False
                if kind not in ("launch", "open", "ultra", "home", "game"):
                    return {"ok": True, "woke": True, "message": "Living room is awake."}
            if kind in ("home", "ultra", "launch", "open", "standby", "lightsync"):
                self.game, self.fast, self.comments = None, False, False
            if kind == "game":
                self.game, self.app, self.ultra = a.get("id") or "menu", None, None
                self.title = message = (a.get("id") or "games").capitalize()
                self.video, self.url = None, None
            elif kind == "key" and self.game:
                self.game_keys.append(a.get("key"))
                message = "Control sent"
            elif kind == "home":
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
                self.video = PretendVideo.songs(self.app) if self.app in MUSIC else None
                self.recent = [self.app] + [x for x in self.recent if x != self.app]
                message = "Opened " + self.title
            elif kind == "open":
                self.url, self.ultra = a["url"], None
                self.app = tvos.app_for(self.url)
                self.title = tvos.link_name(self.url)
                self.video = pretend_video(self.app) if "/watch" in self.url else None
                message = "Opened " + self.title
            elif kind in ("click", "key") and self.app and self.app not in MUSIC:
                # A click or OK on the menus picks a video; Back leaves it.
                key = a.get("key")
                if not self.video and (kind == "click" or key == "enter"):
                    self.video = pretend_video(self.app)
                elif self.video and key == "back":
                    self.video = None
                elif key == "back":
                    # Back on the app's menus: the TV's home (backPlan).
                    self.title, self.app, self.url, self.ultra = "Home", None, None, None
                    message = "TV home"
            elif kind == "standby":
                scene = a.get("scene") or "auto"
                self.ambient.update(sleeping=True, rotating=scene == "auto",
                                    scene="generative" if scene == "auto" else scene,
                                    wallpaper=a.get("wallpaper"))
                self.title, self.app = "Home", None
                message = "Wallpaper selected. Loading on the TV." if a.get("wallpaper") else "Ambient on the TV."
            elif kind == "lightsync":
                self.title, self.app, message = "Light sync", None, "Light sync"
            elif kind == "ambient_settings" and a.get("saver"):
                self.ambient.update(saver=a["saver"], saverWallpaper=a.get("wallpaper"))
                message = "Screensaver saved."
            elif kind == "ambient_settings":
                self.ambient["idleMinutes"] = a.get("idleMinutes")
                message = (f"Ambient starts after {a['idleMinutes']} idle minutes."
                           if a.get("idleMinutes") else "Automatic ambient is off.")
        return {"ok": True, "message": message}


class PretendHands:
    """The bedroom stage, holding one app at a time and answering yes."""

    # The real TV page starts or ends its screensaver, and only then tells
    # the room (tvos/os.js, sayStandby). For most of a second a read still
    # has the old answer. This pretend TV tells late too. One that told at
    # once hid the phone's flicker between Home and Screensaver from every
    # check (2026-10-05).
    SAVER_TELLS_AFTER_S = 0.8

    def __init__(self) -> None:
        self.state = {"open": False}
        self.saver = self.saver_was = {"on": False, "view": None}
        self.saver_at = 0.0
        self.playing: PretendVideo | None = None

    def set_saver(self, on: bool, view: str | None = None) -> None:
        self.saver_was, self.saver, self.saver_at = self.saver, {"on": on, "view": view}, time.time()

    def saver_told(self) -> dict:
        late = time.time() - self.saver_at < self.SAVER_TELLS_AFTER_S
        return dict(self.saver_was if late else self.saver)

    def hands(self) -> tvos.Hands:
        ok = lambda *a: {"ok": True}  # noqa: E731

        def show(url):
            # An app opened over the screensaver ends it (tvos/os.js). It
            # opens on its menus, with nothing playing; a link to a video
            # plays at once.
            self.state = {"open": True, "src": url, "title": ""}
            self.set_saver(False)
            self.playing = pretend_video(tvos.app_for(url)) if "/watch" in url else None
            self.fast = self.comments = False
            return {"ok": True}

        def home():
            self.state = {"open": False}
            self.playing = None
            self.fast = self.comments = False
            return {"ok": True}

        def app():
            return tvos.app_for(self.state.get("src") or "") if self.state.get("open") else None

        def pick(*_):
            # A click or OK on an app's menus starts a video.
            if self.state.get("open") and not self.playing and app() not in MUSIC:
                self.playing = pretend_video(app())
            return {"ok": True}

        def keys(key, *_):
            return pick() if key == "enter" else {"ok": True}

        def nav(how):
            # Back from a video goes to the menus. On the menus, the first
            # page the app opened on, there is nothing behind (the real TV
            # app says `first`), and the room goes to the TV's home.
            if how == "back":
                if not self.playing:
                    return {"ok": False, "why": "there is nothing behind this page", "first": True}
                self.playing = None
            return {"ok": True, "moved": True}

        def panel():
            # The page behind, the way the TV app reports it since 2026-10-26
            # (BrowserPanel.pageBehind): the app's menus behind a video.
            p = dict(self.state)
            if p.get("open") and not p.get("ultra"):
                a = tvos.BY_ID.get(app() or "")
                p["back"] = {"title": a["name"], "url": a["url"]} if self.playing and a else {}
            return p

        def game(which):
            # A game is the TV's own page, the way server._tvos_game opens it.
            self.state = {"open": True, "src": server.GAMES_PAGE + (which or ""), "title": ""}
            self.set_saver(False)
            self.playing = None
            return {"ok": True}

        def ultra(url, count, service):
            self.state = {"open": True, "src": url, "title": "",
                          "ultra": {"service": service, "count": count}}
            return {"ok": True}
        music = PretendVideo.songs("spotify")

        def media(verb, seconds=30, to=None):
            if app() in MUSIC:
                return music.press(verb, seconds, to)
            if verb == "list":
                return pretend_list(bool(self.playing)) if app() == "youtube" else \
                    {"ok": False, "why": "Only YouTube has a list of videos here"}
            if verb in ("comments_up", "comments_down") or (verb == "comments" and app() == "youtube"):
                return pretend_comments(self, verb)
            if verb == "status":
                got = media_now(verb, seconds, to)
                return {**got, "comments": bool(getattr(self, "comments", False))}
            return media_now(verb, seconds, to)

        def media_now(verb, seconds=30, to=None):
            if verb in FEED_VERBS and app() in FEED_APPS:
                said = feed_says(self, verb)
                return {"ok": True, "found": False, "say": said,
                        **({"comments": self.comments} if verb == "comments" else {})}
            if not self.playing:
                return {"ok": True, "found": False} if verb == "status" else \
                    {"ok": False, "why": "Nothing is playing on this page"}
            return self.playing.press(verb, seconds, to)
        spot = {"at": 0}

        def launcher(act):
            do = act.get("do")
            if do == "tvos_standby":
                self.set_saver(True, RING[spot["at"]])
            elif do == "tvos_key" and self.saver["on"]:
                self.set_saver(False)
            if do != "tvos_theme":
                return {"ok": True}
            spot["at"], t = ring_step(spot["at"], 0 if not self.saver["on"] else act["step"])
            self.set_saver(True, t["scene"])
            return {"ok": True, "theme": t}
        return tvos.Hands(show_page=show, home=home, launcher=launcher, panel=panel,
                          keys=keys, type_text=ok, click_at=pick, pointer=lambda *a: None,
                          scroll=lambda *a: None, media=media, nav=nav, fill=ok,
                          # The dev profile's pretend Fire TV keeps the level,
                          # through the room's own code (homectl/firetv.py).
                          volume=server._tvos_volume, volume_set=server._tvos_volume_set,
                          volume_known=firetv.volume_known,
                          lightsync=ok, tv_power=ok, tv_input=ok, game=game,
                          ultra=ultra, ultra_key=lambda *a: None, island=lambda msg: None,
                          # The Minecraft pad's presses, kept for a look
                          # (GET /preview/minecraft), and never typed anywhere.
                          minecraft=MC_SENT.append,
                          ultra_do=lambda verb, feed: {"ok": True, "say": PRETEND_SAYS[verb]},
                          standby=self.saver_told)


MC_SENT: list[dict] = []


# The bedroom's alarms and Night (design/WAKE_AND_SLEEP.md), pretended. The
# list and its rules are the real ones (homectl/alarms.py), in a file of
# their own, with one alarm at 8:35 every day so the phone always has a time
# to show. The real routes reach the lights, the TV and the HomePod: here
# Night closes the pretend TV's app, and Morning runs a sunrise of a minute.
# `asked` is every call, for a robot to read at /preview/wake, which can also
# set the state and an hour he turned the lights off (`dark`).
WAKE = {"sunrise_until": 0.0, "state": "", "dark": 0.0, "black": False, "asked": []}
alarms.FILE = Path(tempfile.mkdtemp()) / "alarms.json"


def wake_reset() -> None:
    WAKE.update(sunrise_until=0.0, state="", dark=0.0, black=False)
    WAKE["asked"].clear()
    alarms.FILE.unlink(missing_ok=True)
    alarms.change({"action": "edit", "id": "first", "alarm": {"time": "08:35", "days": list(range(7))}}, time.time())


def wake_answer() -> dict:
    from datetime import datetime
    got = alarms.status(time.time(), WAKE["dark"])
    rising = time.time() < WAKE["sunrise_until"]
    state = WAKE["state"] or ("sunrise" if rising else "idle")
    ring = WAKE["sunrise_until"] if rising else time.time() + 600
    return {"ok": True, **got, "state": state, "music": "Bossa Nova Coffee" if state == "ringing" else None,
            "alarm": got["next_id"] if WAKE["state"] else None,
            "ring_at": datetime.fromtimestamp(ring).astimezone().isoformat() if state == "sunrise" else None}


def wake_set(b: dict) -> dict:
    WAKE["asked"].append({"route": "/wake", **b})
    if WAKE["state"] and b.get("action") == "skip":
        WAKE["state"] = ""
    alarms.change(b, time.time(), WAKE["dark"])
    return wake_answer()


def install_wake(hands: tvos.Hands) -> None:
    # The bedroom's status says `night` from the stage (server.py), so the
    # pretend Night must turn the pretend stage black, and a press lift it.
    stage_state = server.stage.state
    server.stage.state = lambda *a, **k: {"kind": "black"} if WAKE["black"] else stage_state(*a, **k)
    hands.lift_black = lambda: WAKE.update(black=False)

    def start(q, b):
        WAKE["asked"].append({"route": "/wake/start"})
        WAKE.update(sunrise_until=time.time() + 60, black=False)
        return {"ok": True, "message": "Good morning"}

    def night(q, b):
        WAKE["asked"].append({"route": "/night"})
        WAKE.update(sunrise_until=0.0, black=True)
        hands.home()
        nxt = wake_answer()["next"]
        alarm = None
        if nxt:
            hour, minute = map(int, nxt[11:16].split(":"))
            alarm = f"{hour % 12 or 12}:{minute:02d}"
        return {"ok": True, "message": "Good night", "alarm": alarm}

    def seen(q, b):
        if b.get("reset"):
            wake_reset()
        WAKE.update({k: b[k] for k in ("state", "dark") if k in b})
        return {"ok": True, "asked": list(WAKE["asked"])}
    def stop(q, b):
        WAKE["asked"].append({"route": "/wake/stop"})
        WAKE.update(state="", sunrise_until=0.0)
        return {"ok": True, "message": "Alarm off"}
    wake_reset()
    server.ROUTES["POST"]["/wake/stop"] = stop
    server.ROUTES["GET"]["/wake"] = lambda q, b: wake_answer()
    server.ROUTES["POST"]["/wake"] = lambda q, b: wake_set(b)
    server.ROUTES["POST"]["/wake/start"] = start
    server.ROUTES["POST"]["/night"] = night
    server.ROUTES["POST"]["/preview/wake"] = seen


ASK = {"heard": "what's on tonight", "answer": "The Lakers play the Suns at 7:30 on ESPN. "
       "After that, the new episode of Severance is up on Apple TV."}


def install_ask() -> None:
    """Ask (the phone's top row) with no ear and no model behind it. A held
    key hears ASK["heard"] (POST /preview/ask {"heard", "answer"} changes
    it). The fast lanes are the real ones, on the dev profile's pretend
    lights; anything they do not take gets ASK["answer"] as if a model said
    it, so the TV card is sent too."""
    from homectl import listen

    listen.transcribe = lambda pcm, timeout=None: ASK["heard"]

    def ask(heard, speak=True, speaker=None, by="voice"):
        said = server._fast_intent(heard, speak=False, by=by)
        if said is not None:
            return {"ok": True, "source": "fast-path", "question": heard, "answer": said}
        return {"ok": True, "source": "warm-brain", "question": heard, "answer": ASK["answer"]}
    server.ask = ask

    def set_ask(q, b):
        ASK.update({k: str(b[k]) for k in ("heard", "answer") if k in b})
        return dict(ASK)
    server.ROUTES["POST"]["/preview/ask"] = set_ask


def main() -> None:
    install_ask()
    p3 = PretendP3()
    gw.Gateway.from_file = staticmethod(lambda: p3)
    gw.PUBLIC_ORIGIN = f"http://127.0.0.1:{PORT}"
    server.TOKEN = ""          # loopback only; nothing real is baked into the page
    if AS:
        # Every request reads as one that came through the public door with
        # the gate's own header naming this person.
        server.Handler._proxied = lambda self: True
        server.Handler._sso = lambda self: AS
    server._TVOS["remote"] = tvos.Remote(PretendHands().hands(),
                                         tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))
    # The bedroom's picture, while an app is open, and scenes kept apart
    # from the real ones.
    hands = server._TVOS["remote"].hands
    server._tvos_shot = lambda: (SHOT, "") if hands.panel().get("open") else (None, "Open an app first.")
    install_wake(hands)
    remote_scenes.FILE = Path(tempfile.mkdtemp()) / "remote_scenes.json"
    # The living room's own TV is the dev profile's pretend LG. This sets it
    # up for a look at each state: {"paired": false} is a TV not connected
    # yet, {"on": false, "wakes": false} one that will not turn on,
    # {"delay": 4} one that takes four seconds to wake, and {"silent": true}
    # one that stopped answering.
    def pretend_lgtv(q, b):
        lgtv._FAKE.update({k: b[k] for k in ("paired", "wakes", "on", "input", "delay", "silent") if k in b})
        return dict(lgtv._FAKE)
    server.ROUTES["POST"]["/preview/lgtv"] = pretend_lgtv
    # What the Minecraft pad sent, and {"clear": true} to start over.
    def pretend_mc(q, b):
        if b.get("clear"):
            MC_SENT.clear()
        return {"ok": True, "sent": list(MC_SENT)}
    server.ROUTES["POST"]["/preview/minecraft"] = pretend_mc
    if POOL:
        wallpapers.FILE = POOL
    if not feeder.SCHEDULE_FILE.exists():
        meals = [{"time": "06:30", "portions": 6, "days": 127, "on": True},
                 {"time": "19:08", "portions": 4, "days": 127, "on": True}]
        feeder._save_copy(meals, feeder.encode_plan(meals), True, "preview")
    if not feeder.HISTORY_FILE.exists():
        from datetime import datetime, timedelta
        noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        drops = []
        for back in range(6, -1, -1):
            day = noon - timedelta(days=back)
            for hour, minute, n, by in ((6, 30, 3, "schedule"), (14, 44, 1, "remote" if back % 2 else "manual"), (19, 8, 3, "schedule")):
                at = day.replace(hour=hour, minute=minute)
                if at < datetime.now() and (hour != 14 or back % 3):
                    drops.append({"id": int(at.timestamp() * 1000), "at": at.timestamp(),
                                  "day": at.strftime("%Y-%m-%d"), "portions": n, "by": by})
        feeder.HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        feeder.HISTORY_FILE.write_text("".join(json.dumps(d) + "\n" for d in drops))
    httpd = server.QuietHTTPServer(("127.0.0.1", PORT), server.Handler)
    print(f"remote preview: http://127.0.0.1:{PORT}/remote", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
