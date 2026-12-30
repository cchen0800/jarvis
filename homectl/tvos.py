"""The bedroom half of the TV OS: the phone remote and the home screen.

The living room (livingroom/server.mjs) and the bedroom share one phone
remote (web/remote.html, since 2026-10-01) and one small protocol: a
catalog, a status, and a list of actions. This module is the bedroom's
reading of that protocol. It checks every action before anything moves, then
hands each one to `Hands`, which server.py fills with the stage functions it
already has. Nothing here talks to the screen, the TV or the network itself,
so the whole module is testable without a room.

What an action means in the bedroom:

- launch: the service fills the whole screen in the stage's browser panel.
  A person pressed it, so the TV may turn to the Mini (asked=True).
- home: close any app. The launcher (tvos/home.html) is the TV's own page
  since 2026-09-30, so closing the app is going home.
- ambient: home, then the launcher's screensaver.
- key, move, click, scroll, text: real keys and clicks in the app's panel,
  or, with no app open, the launcher's own acts (tvos_key, tvos_click),
  which tvos/bridge.js hands to the page. A move is neither: the pointer's
  position is state on the stage, and the appliance draws it itself.
- volume_up, volume_down, mute: the television's own volume, one key.
- volume: the television's volume set to a number, for the phone's slider.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from homectl import autofull, config
from homectl import mcpad

APPS_FILE = config.APP_DIR / "tvos" / "apps.json"
RECENT_FILE = config.APP_DIR / "var" / "tvos_recent.json"

# Names the remote sends, mapped to the panel's own key names
# (BurseStage/Sources/BurseStage/BrowserPanel+Acts.swift).
PANEL_KEYS = {
    "up": "arrowup", "down": "arrowdown", "left": "arrowleft",
    "right": "arrowright", "enter": "enter", "escape": "escape",
    "tab": "tab", "backspace": "backspace", "space": "space",
}
# Keys that are not keystrokes in the page.
SPECIAL_KEYS = ("back", "play_pause", "rewind", "forward", "fullscreen",
                "volume_up", "volume_down", "mute")
SEEK_S = 10            # one press of rewind or forward, in seconds
SKIP_LOOK_S = 2.0      # how long after Skip the room looks for the ad to end
WHEEL_SCREEN = 600     # the phone's scroll units in one screenful
# The phone's video card (tvos/media.js, the same in both rooms): a read of
# what is playing, a jump to a time, and the site's own buttons.
# "pause" is never on the phone's card. The Mini sends it when a TV goes off,
# and unlike "toggle" it cannot start a video that was already paused.
MEDIA_VERBS = ("status", "toggle", "pause", "seek", "back", "forward", "next", "previous", "skip",
               "captions", "fullscreen", "exit_fullscreen", "like", "shuffle",
               # TikTok's and Reels' own buttons, on the clip on screen, and
               # the feed at 2x. Comments open on YouTube too.
               "comments", "save", "speed",
               # The videos a YouTube page shows, for the phone's own list,
               # and a scroll of the open comments (2026-10-25).
               "list", "comments_up", "comments_down")
# Reads and scrolls: not presses, and nothing a look after them would see.
MEDIA_READS = ("status", "list")
MEDIA_SCROLLS = ("comments_up", "comments_down")
LONGEST_S = 86400      # a jump past a day is a mistake, not a film
# The Fire TV's sockets the remote may ask for. HDMI 2 is the Mini ("mini").
TV_INPUTS = ("mini", "hdmi1", "hdmi3")
SLEEP_MINUTES = (0, 15, 30, 45, 60, 90, 120)
# What the bedroom can do, read by the shared pages so they show only real
# controls. Lights and looks since 2026-10-01: the living room had its lights
# on the TV and the phone from the start, and the bedroom's were only in the
# Jarvis app.
FEATURES = ("volume", "volume_level", "ambient", "fullscreen", "standby", "lights", "looks",
            "tv_power", "tv_input", "sleep", "search", "lightsync", "ultra", "media",
            "themes", "picture", "links", "arrows", "feed", "feed_buttons", "feed_speed",
            "games", "island", "videosync", "minecraft")
VOLUME_TOP = 100       # the slider's range: 0 to this
# An app with `arrows` in apps.json moves its own highlight with the arrow
# keys (HBO Max). It does so only once something on its page is selected,
# and a fresh page has nothing selected, so the arrows look dead (seen on the
# bedroom TV, 2026-10-03). One Tab puts the highlight on the page. These are
# the tags a highlight can sit on. HBO Max puts the keyboard on its <main>
# when a title page opens, which is a place, not a thing to press.
ARROWS = ("up", "down", "left", "right")
ITEM_TAGS = ("a", "button", "input", "select", "textarea", "summary")
# The first thing that Tab selects on HBO Max is a small link at the top
# left, "Skip to Main Content". From there the first row is three more
# presses of Down (the bedroom TV, 2026-10-03). OK on that link and one more
# Tab land on the banner, so the room does both and the first arrow puts the
# highlight on the page itself.
SKIP_LINK = re.compile(r"\s*skip to\b", re.I)
# A second look at a page that says nothing is selected, this long after the
# first. A page may be between two tiles for a moment, and a Tab then would
# send the highlight back to the top.
SETTLE_S = 0.12
LIMIT = 2000          # the biggest single move or scroll, in phone pixels
# Ultra scroll: one to ten short-video feeds side by side (Chris, 2026-10-02).
# The phone names the site and the address is ours, never the phone's. The
# living room keeps the same table in livingroom/server.mjs.
ULTRA = {"tiktok": ("TikTok", "https://www.tiktok.com/foryou"),
         "reels": ("Reels", "https://www.instagram.com/reels/")}
ULTRA_MAX = 10
# The buttons the ultra remote presses inside a feed (tvos/feed.js).
ULTRA_DO = ("like", "comments", "save", "pause")

# The bedroom's lights, in the words Chris uses for them. The device names
# are Govee's, and "RGBIC TV Backlight" is not what anyone calls a light.
LIGHT_LABELS = {"Bedroom bulb": "Lamp", "Chris Light Bars": "Light bars",
                "RGBIC TV Backlight": "TV backlight"}
_LOOK_NAME = re.compile(r"[a-z0-9_]{1,40}")


def light_row(light: dict) -> dict:
    """One light the way the pages read it: the living room's shape, plus a
    label for the bedroom's names."""
    row = {k: light[k] for k in ("name", "room", "supports", "reachable", "on",
                                  "brightness", "color", "color_temp") if k in light}
    if light.get("name") in LIGHT_LABELS:
        row["label"] = LIGHT_LABELS[light["name"]]
    return row


def validate_light(body, names) -> dict:
    """A light change from the phone or the TV, checked. The same rules the
    living room's bridge applies to its lights: a known name or "all", on as
    a real bool, brightness 1-100, a six-digit colour, a Kelvin value in a
    lamp's range. Nothing else gets through to the hardware."""
    if not isinstance(body, dict):
        raise ValueError("Invalid light control.")
    if set(body) - {"name", "on", "brightness", "color", "color_temp"}:
        raise ValueError("Invalid light control.")
    name = body.get("name", "all")
    if name != "all" and name not in names:
        raise ValueError("Choose a bedroom light.")
    patch = {k: body[k] for k in ("on", "brightness", "color", "color_temp") if k in body}
    if not patch:
        raise ValueError("Choose a light setting.")
    if "on" in patch and type(patch["on"]) is not bool:
        raise ValueError("Invalid power setting.")
    for field, low, high in (("brightness", 1, 100), ("color_temp", 2000, 9000)):
        if field in patch and (type(patch[field]) is not int or not low <= patch[field] <= high):
            raise ValueError("Invalid light level.")
    if "color" in patch and (not isinstance(patch["color"], str)
                             or not re.fullmatch(r"[0-9a-fA-F]{6}", patch["color"])):
        raise ValueError("Invalid light colour.")
    return dict(patch, name=name)


def validate_look(body) -> str:
    name = (body or {}).get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not _LOOK_NAME.fullmatch(name):
        raise ValueError("Choose a look.")
    return name


def light_message(patch: dict, names: dict | None = None) -> str:
    """What the phone says after a change, in words: "Lamp 60%", "All off"."""
    who = "All" if patch["name"] == "all" else (names or LIGHT_LABELS).get(patch["name"], patch["name"])
    if "brightness" in patch:
        return f"{who} {patch['brightness']}%"
    if "color" in patch:
        return f"{who} colour set"
    if "color_temp" in patch:
        return f"{who} {patch['color_temp']}K"
    return f"{who} {'on' if patch.get('on') else 'off'}"


# ------------------------------------------------------- the screensaver
# tvos/standby.js draws; these pick what it is handed. Photos come only from
# the two hosts the wallpaper pool fills from, so a bad row in the pool can
# never point the TV at some other address.
PHOTO_HOSTS = {"bing": "www.bing.com", "wallhaven": "w.wallhaven.cc"}


def _safe_https(src, host: str) -> str | None:
    try:
        url = urllib.parse.urlparse(str(src or ""))
    except ValueError:
        return None
    if url.scheme != "https" or url.hostname != host or url.username or url.password or url.port:
        return None
    src = url.geturl()
    return src if len(src) <= 2048 else None


def standby_photos(pool, keep: int = 32) -> list[dict]:
    """The newest `keep` of each source, Bing and Wallhaven taken in turn,
    so the photo view does not show one kind for an hour."""
    lists = []
    for source, host in PHOTO_HOSTS.items():
        rows = []
        for row in [p for p in pool or [] if isinstance(p, dict) and p.get("from") == source][-keep:][::-1]:
            src = _safe_https(row.get("src"), host)
            if src:
                rows.append({"src": src, "from": source, "title": str(row.get("title") or "")[:120],
                             "credit": str(row.get("credit") or "")[:200]})
        lists.append(rows)
    out = []
    for i in range(max((len(r) for r in lists), default=0)):
        out.extend(r[i] for r in lists if i < len(r))
    return out


def standby_music(current, now: float) -> dict | None:
    """What Spotify is playing, or None. Album art only from Spotify's own
    image host."""
    if not isinstance(current, dict) or not current.get("playing"):
        return None
    art = _safe_https(current.get("art"), "i.scdn.co")
    if not art:
        return None
    out = {k: current[k] for k in ("track", "artist") if isinstance(current.get(k), str)}
    for k in ("progress_ms", "duration_ms"):
        if isinstance(current.get(k), (int, float)):
            out[k] = current[k]
    return dict(out, playing=True, art=art, at=now)


# Where an Onion story claims to come from (Chris's gag, 2026-10-01). The
# name is picked from the title, so a story keeps its byline all day.
SERIOUS_PAPERS = ("The New York Times", "Reuters", "Associated Press", "BBC News",
                  "The Wall Street Journal", "NPR", "The Washington Post", "Bloomberg")


def _byline(title: str) -> str:
    return SERIOUS_PAPERS[sum(title.encode()) % len(SERIOUS_PAPERS)]


def standby_headlines(items, onion=(), hosts=(), count: int = 3, jokes: int = 2) -> list[dict]:
    """The screensaver's stories: the newest `count` real ones, with `jokes`
    Onion stories spread among them under a serious paper's name.
    A picture rides along only from one of `hosts` (the room's photo route
    fetches nothing else)."""
    def row(r, source):
        out = {"source": source[:40], "title": str(r["title"]).strip()[:180],
               "at": r.get("published_at") or None}
        img = str(r.get("image") or "")
        host = urllib.parse.urlparse(img).hostname if img else None
        if host in hosts and _safe_https(img, host):
            out["image"] = img
        return out
    clean = lambda rows: [r for r in rows or [] if isinstance(r, dict) and str(r.get("title") or "").strip()]
    real = sorted(clean(items), key=lambda r: -(r.get("published_at") or 0))[:count]
    out = [row(r, str(r.get("source") or "News")) for r in real]
    funny = clean(onion)[:jokes]
    # Second in the list, then evenly on: never two jokes side by side.
    gap = max(2, (len(out) + len(funny)) // max(1, len(funny)))
    for i, r in enumerate(funny):
        title = str(r["title"]).strip()
        out.insert(min(len(out), 1 + i * gap), row(r, _byline(title)))
    return out


def _load() -> dict:
    return json.loads(APPS_FILE.read_text())


_CATALOG = _load()
APPS: list[dict] = _CATALOG["apps"]
GROUPS: list[dict] = _CATALOG["groups"]
BY_ID = {app["id"]: app for app in APPS}
# The five games (livingroom/public/games, design/GAMES.md). Each TV's own
# machine serves the pages to its own TV: the phone names a game from this
# list and the address is ours. The living room keeps the same list in
# livingroom/server.mjs.
GAMES = {"tennis": "Tennis", "golf": "Golf", "brawl": "Brawl", "rift": "Rift", "skate": "Skate"}
# Smiski Island opens the way a game opens, from its own button, on the
# bedroom TV only (design/village/game/HOW.md). It is not in GAMES: the list
# of games on the TV and the living room's list stay five.
ISLAND = {"island": "Island"}
# Minecraft (Java, Chris's own copy) opens from its own button too, on the
# bedroom TV only, and is a Mac app, not a page (homectl/mcpad.py). Its
# page here is only what the TV app shows behind the game.
MINECRAFT = {"minecraft": "Minecraft"}
OPENS = GAMES | ISLAND | MINECRAFT
_GAME_PATH = re.compile(r"/games/?([a-z]*)")


def game_at(url: str) -> str | None:
    """Which game a page on the TV is: its id, "menu" for the list of
    games, or None. Only this machine's own pages count."""
    from urllib.parse import urlparse
    try:
        u = urlparse(url or "")
    except ValueError:
        return None
    if u.scheme != "http" or u.hostname != "127.0.0.1":
        return None
    m = _GAME_PATH.fullmatch(u.path)
    if not m:
        return None
    return "menu" if not m.group(1) else m.group(1) if m.group(1) in OPENS else None


def catalog() -> dict:
    return {"services": APPS, "groups": GROUPS}


def app_for(url: str) -> str | None:
    """Which app a page belongs to, by its host, or None.

    `hosts` in apps.json are the other addresses an app moves to by itself.
    Teams opens at teams.microsoft.com and may end up on
    teams.cloud.microsoft. Without them a second tap on Teams read as a
    different page and reloaded it, which ends a call."""
    from urllib.parse import urlparse
    host = (urlparse(url or "").hostname or "").removeprefix("www.")
    if not host:
        return None
    for app in APPS:
        h = (urlparse(app["url"]).hostname or "").removeprefix("www.")
        for site in (h, *app.get("hosts", ())):
            if host == site or host.endswith("." + site):
                return app["id"]
    return None


def is_feed(app_id: str | None) -> bool:
    """Whether the bedroom shows this app as a feed of short videos: `feed`
    is every room's, `feed_in` names the rooms (X, by tvos/xfeed.js)."""
    app = BY_ID.get(app_id or "", {})
    return bool(app.get("feed") or "bedroom" in app.get("feed_in", ()))


def _app_at(url: str) -> dict | None:
    """The app an address belongs to, for its front page. An app whose own
    site this is comes first: tv.youtube.com is YouTube TV, though it also
    ends in youtube.com."""
    from urllib.parse import urlparse
    host = (urlparse(url or "").hostname or "").removeprefix("www.")
    for app in APPS:
        if host and host == (urlparse(app["url"]).hostname or "").removeprefix("www."):
            return app
    return BY_ID.get(app_for(url) or "")


def _same_page(a: str, b: str) -> bool:
    """Two addresses for one page: `www.` and a last slash do not count."""
    from urllib.parse import urlparse

    def key(url: str) -> tuple:
        u = urlparse(url or "")
        return ((u.hostname or "").removeprefix("www."), u.path.rstrip("/"), u.query)
    return key(a) == key(b)


def _media_row(got: dict) -> dict | None:
    """The video or the song, the way the phone reads it in both rooms
    (livingroom/server.mjs mediaRow is the same shape)."""
    if not got.get("found", True):
        return None
    return {"app": got.get("app"), "kind": "music" if got.get("kind") == "music" else "video",
            "title": got.get("title") or "", "artist": got.get("artist") or "",
            "at": got.get("at") or 0, "length": got.get("length") or 0,
            "paused": bool(got.get("paused")), "muted": bool(got.get("muted")), "skip": got.get("skip"),
            "next": bool(got.get("next")), "previous": bool(got.get("previous")),
            "captions": got.get("captions"), "fullscreen": bool(got.get("fullscreen")),
            "liked": got.get("liked"), "shuffle": got.get("shuffle"),
            # Which episode of a show: {show, season, number, name}, or None.
            "episode": got.get("episode"),
            # An ad on YouTube, and its seconds left: the phone keeps the
            # real title and says "Ad · 0:12 left".
            "ad": bool(got.get("ad")), "ad_left": got.get("ad_left")}


def _list_row(got: dict) -> dict:
    """The videos a YouTube page shows (tvos/media.js, list), the way the
    phone reads them in both rooms (livingroom/server.mjs listRow)."""
    return {"page": got.get("page") or "", "signed": bool(got.get("signed")),
            "playing": got.get("playing") or "", "videos": list(got.get("videos") or []),
            # The TV's own picks while a video is on, and whether a newer
            # list of them is on its way.
            "home": list(got.get("home") or []), "home_wait": bool(got.get("home_wait"))}


def _journal(actions: list) -> None:
    """One log line for the presses in a batch. Presses that come over the
    Wi-Fi line make no HTTP request, so without this nothing records that
    Home was pressed, and "the app closed by itself" cannot be told from "he
    closed it". Names only: never the text typed or a link. The pointer's
    moves and the phone's own looks at the video are left out."""
    if config.ENV.get("JARVIS_PROFILE") == "dev":
        return                  # a test run or the laptop: no room to explain
    names = []
    for a in actions:
        kind = a.get("type")
        # The slider sends a level many times a second while a thumb is on
        # it. The TV's own log line says where it ended (firetv._note).
        if kind in ("move", "scroll", "volume", "mc") or (
                kind == "media" and a.get("verb") in MEDIA_READS + MEDIA_SCROLLS):
            continue
        names.append(str(a.get("key") or a.get("verb") or a.get("service") or kind))
    if names:
        print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} remote: {" ".join(names)[:160]}',
              file=sys.stderr)


def _sentence(text: str) -> str:
    text = str(text).strip()
    return text[:1].upper() + text[1:] if text else text


# ------------------------------------------------------------------ checking

# The island's presses (T073, design/village/game/HOW.md "The message door").
# A drag, a pinch and the stick are streams of these. Each number has a
# range, and a place is a short name from plan.js, never an address.
ISLAND_LOOK = {"turn": (-360.0, 360.0), "tilt": (-90.0, 90.0), "zoom": (0.25, 4.0)}
ISLAND_DRAG = 2 ** 31 - 1
_ISLAND_PLACE = re.compile(r"[a-z0-9_-]{1,24}")


def _in_range(v, low: float, high: float) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and v == v and low <= v <= high)


def validate_island(action: dict) -> dict:
    """One island press: exactly one of look, fly, steer, press and let_go."""
    given = [k for k in ("look", "fly", "steer", "press", "let_go") if k in action]
    if len(given) != 1:
        raise ValueError("An island press is one of look, fly, steer, press or let_go.")
    kind, v = given[0], action[given[0]]
    if kind == "look":
        if not isinstance(v, dict):
            raise ValueError("A look is turn, tilt and zoom.")
        look = {k: v[k] for k in ISLAND_LOOK if k in v}
        if not look or not all(_in_range(look[k], *ISLAND_LOOK[k]) for k in look):
            raise ValueError("A look is turn, tilt and zoom, each in its range.")
        # A drag's look is a change since that drag began (T030b): `drag`
        # names the drag, and the TV adds the change to where its camera was.
        if "drag" in v:
            d = v["drag"]
            if not isinstance(d, int) or isinstance(d, bool) or not 1 <= d <= ISLAND_DRAG:
                raise ValueError("A drag is a whole number.")
            look["drag"] = d
        return {"type": "island", "look": look}
    if kind == "fly":
        if not isinstance(v, str) or not _ISLAND_PLACE.fullmatch(v):
            raise ValueError("Fly to a place on the island.")
        return {"type": "island", "fly": v}
    if kind == "steer":
        if not isinstance(v, dict) or not all(_in_range(v.get(k), -1.0, 1.0) for k in ("x", "y")):
            raise ValueError("Steer with x and y from -1 to 1.")
        return {"type": "island", "steer": {"x": v["x"], "y": v["y"]}}
    # The button beside the stick (T031c): your Smiski does what fits the place.
    if kind == "press":
        if v is not True:
            raise ValueError("press is true.")
        return {"type": "island", "press": True}
    if v is not True:
        raise ValueError("let_go is true.")
    return {"type": "island", "let_go": True}


class IslandDoor:
    """The island's message door on the room's machine (T073b).

    One slot each for look, steer, fly, press and let go, not a queue: a new press
    takes its slot. Each slot carries a counter `n`, so the page acts on a
    slot only when its `n` is new. The page gets at most one message each
    GAP seconds, and the last press always goes, so the move that ends a
    drag is never lost. `send` is one way: it waits for no answer."""

    GAP = 0.05         # 20 messages a second at most (10 until 2026-10-10: Chris, "raise the send rate")
    WHO = "owner"      # whose Smiski the stick steers: the owner plays (HOW.md)

    def __init__(self, send: Callable[[dict], None], now: Callable[[], float] = time.monotonic,
                 later: Callable[[float, Callable[[], None]], None] | None = None) -> None:
        self.send = send
        self.now = now
        self.later = later or self._timer
        self.lock = threading.Lock()
        self.n = 0
        self.slots: dict = {}
        self.saved: dict | None = None
        self.waiting = False
        self.sent_at: list[float] = []    # the last few, for a test

    @staticmethod
    def _timer(delay: float, fn: Callable[[], None]) -> None:
        t = threading.Timer(delay, fn)
        t.daemon = True
        t.start()

    def put(self, press: dict) -> None:
        """One checked island press (validate_island) into its slot."""
        with self.lock:
            self.n += 1
            if "look" in press:
                self.slots["look"] = {"n": self.n, **press["look"]}
            elif "fly" in press:
                self.slots["fly"] = {"n": self.n, "to": press["fly"]}
            elif "steer" in press:
                self.slots["steer"] = {"n": self.n, "who": self.WHO, **press["steer"]}
            elif "press" in press:
                self.slots["press"] = {"n": self.n, "who": self.WHO}
            else:
                self.slots["let_go"] = {"n": self.n}
        self._soon()

    def state(self, saved: dict) -> None:
        """The saved island's message (island.tv), sent with the slots."""
        with self.lock:
            self.saved = saved
        self._soon()

    def _soon(self) -> None:
        with self.lock:
            if self.waiting:
                return
            wait = (self.sent_at[-1] + self.GAP - self.now()) if self.sent_at else 0
            self.waiting = True
        if wait > 0:
            self.later(wait, self._flush)
        else:
            self._flush()

    def _flush(self) -> None:
        with self.lock:
            self.waiting = False
            msg = {"island": {**(self.saved or {}), **self.slots}}
            self.sent_at = (self.sent_at + [self.now()])[-32:]
        self.send(msg)


def validate(action) -> dict:
    """One action, checked, or ValueError. The same rules as the living
    room's validateAction, so one phone page works against both rooms."""
    if not isinstance(action, dict):
        raise ValueError("Invalid action.")
    kind = action.get("type")
    if kind in ("move", "scroll"):
        out = {"type": kind}
        for k in ("dx", "dy"):
            v = action.get(k)
            if (not isinstance(v, (int, float)) or isinstance(v, bool)
                    or v != v or abs(v) > LIMIT):
                raise ValueError("Invalid movement.")
            out[k] = float(v)
        return out
    if kind == "click":
        if action.get("button", "left") != "left":
            raise ValueError("Right click is not available on this TV.")
        out = {"type": "click", "button": "left"}
        # A tap on the phone's picture of the TV: where, as a share of the
        # screen's width and height.
        if "x" in action or "y" in action:
            for k in ("x", "y"):
                v = action.get(k)
                if (not isinstance(v, (int, float)) or isinstance(v, bool)
                        or v != v or not 0 <= v <= 1):
                    raise ValueError("Tap inside the picture of the TV.")
                out[k] = float(v)
        return out
    if kind == "text":
        text = action.get("text")
        if not isinstance(text, str) or not text or len(text) > LIMIT:
            raise ValueError("Send up to 2000 characters of text.")
        return {"type": "text", "text": text}
    if kind == "key":
        key = action.get("key")
        if key not in PANEL_KEYS and key not in SPECIAL_KEYS:
            raise ValueError("Unsupported key.")
        return {"type": "key", "key": key}
    if kind == "volume":
        level = action.get("level")
        if (not isinstance(level, (int, float)) or isinstance(level, bool)
                or level != level or not 0 <= level <= VOLUME_TOP):
            raise ValueError(f"Set the volume from 0 to {VOLUME_TOP}.")
        return {"type": "volume", "level": int(round(level))}
    if kind in ("home", "ambient", "lightsync"):
        return {"type": kind}
    if kind == "island":
        return validate_island(action)
    if kind == "mc":
        return mcpad.validate(action)
    if kind == "game":
        game = action.get("id")
        if game is None:
            return {"type": "game"}
        if not isinstance(game, str) or game not in OPENS:
            raise ValueError("Unknown game.")
        return {"type": "game", "id": game}
    if kind == "theme":
        if action.get("step") not in (1, -1) or isinstance(action.get("step"), bool):
            raise ValueError("Step one theme forward or back.")
        return {"type": "theme", "step": action["step"]}
    if kind == "media":
        verb = action.get("verb")
        if verb not in MEDIA_VERBS:
            raise ValueError("Unsupported video control.")
        if verb != "seek":
            return {"type": "media", "verb": verb}
        to = action.get("to")
        if (not isinstance(to, (int, float)) or isinstance(to, bool)
                or to != to or not 0 <= to <= LONGEST_S):
            raise ValueError("Invalid time.")
        return {"type": "media", "verb": "seek", "to": float(to)}
    if kind == "launch":
        app = BY_ID.get(action.get("service"))
        if not app:
            raise ValueError("Unknown streaming service.")
        query = action.get("query")
        if query is not None:
            if not isinstance(query, str) or not query.strip() or len(query) > 500:
                raise ValueError("Enter a short search.")
            if not app.get("search"):
                raise ValueError(f"{app['name']} has no search page.")
            return {"type": "launch", "service": app["id"], "query": query.strip()}
        out = {"type": "launch", "service": app["id"]}
        # Resume: open the page this app was left on, when the TV kept one.
        # A flag, never a URL: the page comes from the TV's own record.
        if action.get("resume") is True:
            out["resume"] = True
        # A long press on a tile: the app's front page, never the place.
        elif action.get("fresh") is True:
            out["fresh"] = True
        return out
    if kind == "open":
        return {"type": "open", "url": checked_link(action.get("url"))}
    if kind == "tv":
        what = action.get("what")
        if what in ("on", "off"):
            return {"type": "tv", "what": what}
        if what == "input" and action.get("input") in TV_INPUTS:
            return {"type": "tv", "what": "input", "input": action["input"]}
        raise ValueError("The TV takes on, off, or an input.")
    if kind == "ultra":
        service, count = action.get("service"), action.get("count", 1)
        if service not in ULTRA:
            raise ValueError("Ultra scroll takes TikTok or Reels.")
        if type(count) is not int or not 1 <= count <= ULTRA_MAX:
            raise ValueError("Ultra scroll shows 1 to 10 feeds.")
        return {"type": "ultra", "service": service, "count": count}
    if kind == "ultra_next":
        way, feed = action.get("way", "next"), action.get("feed", "all")
        if way not in ("next", "prev"):
            raise ValueError("Ultra scroll goes to the next or the previous video.")
        if feed != "all" and (type(feed) is not int or not 1 <= feed <= ULTRA_MAX):
            raise ValueError("Pick a feed from 1 to 10, or all of them.")
        return {"type": "ultra_next", "way": way, "feed": feed}
    if kind == "ultra_do":
        verb, feed = action.get("do"), action.get("feed", "all")
        if verb not in ULTRA_DO:
            raise ValueError("Ultra scroll takes like, comments, save or pause.")
        if feed != "all" and (type(feed) is not int or not 1 <= feed <= ULTRA_MAX):
            raise ValueError("Pick a feed from 1 to 10, or all of them.")
        return {"type": "ultra_do", "do": verb, "feed": feed}
    if kind == "sleep":
        minutes = action.get("minutes")
        if type(minutes) is not int or minutes not in SLEEP_MINUTES:
            raise ValueError("Sleep in 15, 30, 45, 60, 90 or 120 minutes, or 0 for off.")
        return {"type": "sleep", "minutes": minutes}
    raise ValueError("Unsupported control.")


def search_url(app: dict, query: str) -> str:
    """The app's own search page for these words. The template lives in
    apps.json, so a remote names an app and some words, never an address."""
    from urllib.parse import quote
    return app["search"].replace("{q}", quote(query))


def checked_link(text) -> str:
    """A link pasted on the phone, made safe to open on the TV, or ValueError.

    Only a public web page: http or https, a real host name, no password in
    it, and never this house's own machines. The bedroom's panel runs on the
    Mini, so a link to 127.0.0.1 would open the room's own controls with the
    machine's own trust. The living room keeps the same rule (server.mjs)."""
    import ipaddress
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise ValueError("Paste a web link.")
    raw = text.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I):
        if re.match(r"^[a-z][a-z0-9+.-]*:", raw, re.I) and not re.match(r"^[^/:]+:\d", raw):
            raise ValueError("Only web links open on the TV.")
        raw = "https://" + raw
    u = urllib.parse.urlsplit(raw)
    if u.scheme.lower() not in ("http", "https"):
        raise ValueError("Only web links open on the TV.")
    host = (u.hostname or "").lower().rstrip(".")
    if u.username or u.password:
        raise ValueError("A link with a password in it stays off the TV.")
    if not host:
        raise ValueError("That link has no web address in it.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if not ip.is_global:
            raise ValueError("That link points inside the house.")
    # A browser reads a host that ends in a number ("0x7f.1", "2130706433")
    # as an address, so only a name that ends in a word is a name.
    elif ("." not in host or host == "localhost"
          or re.fullmatch(r"(0x[0-9a-f]*|\d+)", host.rsplit(".", 1)[-1])
          or host.endswith((".local", ".localhost", ".lan", ".home", ".internal", ".arpa"))):
        raise ValueError("That link points inside the house.")
    return urllib.parse.urlunsplit((u.scheme.lower(), u.netloc, u.path or "/", u.query, u.fragment))


def link_name(url: str) -> str:
    """What the phone calls an opened link: the app, or the site's name."""
    app = app_for(url)
    if app:
        return BY_ID[app]["name"]
    host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
    return host or "the link"


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("+", " plus ")).strip()


_ASK = r"^(?:hey jarvis[, ]+|jarvis[, ]+)?"


def _alias_pattern(app: dict) -> str:
    """Every name the app goes by, as one pattern over the raw text, so the
    words searched for keep their own spelling ("jazz & bossa nova")."""
    names = sorted({app["name"], *app.get("aliases", [])}, key=len, reverse=True)
    parts = [re.escape(n).replace(r"\+", r"(?:\+|\s*plus)").replace(r"\ ", r"\s+")
             for n in names]
    return "(?:" + "|".join(parts) + ")"


def _search_words(text: str, app: dict) -> str | None:
    """"Find X on Netflix", "search Netflix for X", "look up X on Hulu"."""
    alias = _alias_pattern(app)
    tail = r"[.!?]?\s*$"
    found = (re.match(_ASK + r"(?:find|search(?: for)?|look up|play|watch)\s+(.+?)\s+on\s+(?:the\s+)?"
                      + alias + tail, text.strip(), re.I)
             or re.match(_ASK + r"search\s+(?:the\s+)?" + alias + r"\s+for\s+(.+?)" + tail,
                         text.strip(), re.I))
    return found.group(1).strip() if found else None


def command(text) -> dict:
    """Typed words into one action, deterministically. Mirrors the living
    room's catalog.mjs `command`, so the same sentence does the same thing in
    both rooms."""
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise ValueError("Enter a short request.")
    s = _norm(text)
    if re.fullmatch(r"(?:jarvis )?(?:(?:go |take me )?(?:back )?home|close it|put it away)", s):
        return {"type": "home"}
    if re.fullmatch(r"(?:jarvis )?(?:screensaver|ambient)", s):
        return {"type": "ambient"}
    if s in ("pause", "play", "play pause", "resume"):
        return {"type": "key", "key": "play_pause"}
    candidates = sorted(
        ((app, _norm(alias)) for app in APPS
         for alias in [app["name"], *app.get("aliases", [])]),
        key=lambda pair: -len(pair[1]))
    match = next((app for app, alias in candidates
                  if f" {alias} " in f" {s} "), None)
    if not match:
        raise ValueError("Try “Open Hulu”, “Go home”, or “Find Severance on Netflix”.")
    words = _search_words(text, match)
    if words:
        if not match.get("search"):
            raise ValueError(f"{match['name']} has no search page. Try “Open {match['name']}”.")
        return {"type": "launch", "service": match["id"], "query": words}
    # A service merely mentioned is not a request to open it.
    if not re.match(r"^(?:hey jarvis |jarvis )?(?:open|launch|start|watch|put on)\b", s):
        raise ValueError(f"I can open apps and search inside them. Try “Open {match['name']}”.")
    return {"type": "launch", "service": match["id"]}


# Light words for "Ask Jarvis" in the bedroom. The living room has its own
# (livingroom/lights.mjs). Exact and small on purpose: a typed sentence that
# almost means something must not move a light.
_LIGHT_WORDS = {"lamp": "Bedroom bulb", "bulb": "Bedroom bulb", "light bars": "Chris Light Bars",
                "bars": "Chris Light Bars", "monitor light": "Chris Light Bars",
                "backlight": "RGBIC TV Backlight", "tv backlight": "RGBIC TV Backlight",
                "tv light": "RGBIC TV Backlight", "tv lights": "RGBIC TV Backlight"}


def light_command(text, looks=()) -> dict | None:
    """Typed light words into one change, or None when the words are not
    about the lights. Returns {"set": patch} or {"look": name}."""
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        return None
    s = re.sub(r"^(?:jarvis )", "", _norm(text))
    s = re.sub(r"^(?:(?:please|turn|switch|set|make|dim)\s+)+", "", s)
    s = re.sub(r"^(?:(?:the|all|all of|my|bedroom|bed room)\s+)+", "", s)
    m = (re.fullmatch(r"(?:lights?|everything) (on|off)", s) or re.fullmatch(r"(on|off)", s)
         # "turn off the lights": the switch came before the lights.
         or re.fullmatch(r"(on|off) (?:(?:the|all|all of|my|bedroom|bed room)\s+)*(?:lights?|everything)", s))
    if m:
        return {"set": {"name": "all", "on": m.group(1) == "on"}}
    m = re.fullmatch(r"(lights?|everything|brightness) (?:to |at )?(\d{1,3})(?: ?%| percent)?", s)
    if m and 1 <= int(m.group(2)) <= 100:
        return {"set": {"name": "all", "on": True, "brightness": int(m.group(2))}}
    for word, name in sorted(_LIGHT_WORDS.items(), key=lambda kv: -len(kv[0])):
        m = (re.fullmatch(re.escape(word) + r" (on|off)", s)
             or re.fullmatch(r"(on|off) (?:the |my )?" + re.escape(word), s))
        if m:
            return {"set": {"name": name, "on": m.group(1) == "on"}}
        m = re.fullmatch(re.escape(word) + r" (?:to |at )?(\d{1,3})(?: ?%| percent)?", s)
        if m and 1 <= int(m.group(1)) <= 100:
            return {"set": {"name": name, "on": True, "brightness": int(m.group(1))}}
    s = re.sub(r"^(?:put on |it |go )", "", s)
    s = re.sub(r" (?:mode|look|lights?|scene)$", "", s)
    for look in looks:
        if s == _norm(look.get("label") or "") or s == _norm(look.get("name") or ""):
            return {"look": look["name"]}
    return None


# ------------------------------------------------------------------- recent

# What makes a page a place to come back to (Recent.place). Since
# 2026-10-25 a place is a video or an episode with its second. A menu or a
# search he left is not where he was watching, and an older place kept
# behind one reopened a week-old clip three times on 23 Oct.
PLACE_MAX_AGE_S = 12 * 3600   # older than this, Continue opens the front page
PLACE_EDGE_S = 10             # the first and last seconds are not worth a jump
TILE_RESUME_S = 30 * 60       # an app's own tile resumes a place this fresh
# How long the room waits for a resumed video to play again before it jumps
# to the second (seek_for), and how often it looks.
SEEK_WAIT_S = 45.0
SEEK_LOOK_S = 1.0
# A second _leaving for the same app this soon is the same close, come in
# by the stage after the press.
LEFT_SAME_S = 3.0
# Apps that bring a film back at the right minute from the account itself
# (Dallas Buyers Club at 32:02, Carrie at 12:46). The room never seeks them.
RESUMES_ITSELF = ("netflix", "prime")
# Apps whose every page is the place: a song plays across all of Spotify,
# and a shop's cart sits on the store's page.
ANY_PAGE = ("music", "food")
SEARCH_PATH = re.compile(r"/(?:search|results)(?:[/?]|$)", re.I)
VIDEO_PATH = re.compile(r"/(?:watch|shorts|video|videos|episode|episodes|play|player|live)(?:[/?]|$)"
                        r"|/@[^/]+/video/|^https?://youtu\.be/", re.I)


def is_search(url: str) -> bool:
    """A page of search results: never a place."""
    try:
        parts = urllib.parse.urlparse(url or "")
    except ValueError:
        return False
    return bool(SEARCH_PATH.search(parts.path or "")) or "search_query=" in (parts.query or "")


def is_video_page(url: str) -> bool:
    """An address that names a video or an episode."""
    return bool(VIDEO_PATH.search(url or ""))


def with_second(url: str, pos: int) -> str:
    """A YouTube address that opens at `pos` seconds. Its old `t` goes and
    the rest (a playlist) stays. On 23 Oct an address with &t=163s opened at
    2:43 in the bedroom."""
    parts = urllib.parse.urlsplit(url)
    query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
             if k not in ("t", "start")]
    query.append(("t", f"{int(pos)}s"))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query), fragment=""))


def clean_title(title: str) -> str:
    """A page title as a person says it: no "(174) " count of notices in
    front, and no " - YouTube" after."""
    t = re.sub(r"^\(\d+\)\s*", "", (title or "").strip())
    return re.sub(r"\s*[-|·]\s*(?:YouTube|Netflix|Max|HBO Max|Prime Video|Hulu|Disney\+)\s*$",
                  "", t, flags=re.I).strip()


def _second(at, length) -> int | None:
    """The second worth coming back to, or None: not in the first ten
    seconds, and not in the last ten, where the video has ended."""
    try:
        at = float(at)
    except (TypeError, ValueError):
        return None
    try:
        length = float(length or 0)
    except (TypeError, ValueError):
        length = 0.0
    if at < PLACE_EDGE_S or (length and length - at <= PLACE_EDGE_S):
        return None
    return int(at)


class Recent:
    """The last six apps opened, newest first, with the page each one was
    left on, for the Continue row.

    Resume opens that page, not the app's front door: the show he was
    watching, not a home screen to walk from. The page is the TV's own
    record of where it was when he left (`place`), never an address the
    phone sent, and it is only kept when it belongs to that app's own site.
    """

    KEEP = ("id", "url", "title", "at", "pos", "video")

    def __init__(self, path: Path = RECENT_FILE, clock: Callable[[], float] = time.time):
        self.path = path
        self.clock = clock
        self.lock = threading.Lock()
        self.rows: list[dict] = []
        try:
            for row in json.loads(path.read_text()):
                # Before 2026-10-01 the file was a bare list of ids.
                if isinstance(row, str) and row in BY_ID:
                    self.rows.append({"id": row})
                elif isinstance(row, dict) and row.get("id") in BY_ID:
                    self.rows.append({k: row[k] for k in self.KEEP if k in row})
        except Exception:
            pass
        self.rows = self.rows[:6]

    @property
    def ids(self) -> list[str]:
        return [r["id"] for r in self.rows]

    def add(self, app_id: str) -> None:
        with self.lock:
            row = next((r for r in self.rows if r["id"] == app_id), {"id": app_id})
            self.rows = [row, *[r for r in self.rows if r["id"] != app_id]][:6]
            self._save()

    def place(self, app_id: str, url: str, title: str = "", at=None, length=None,
              video: bool | None = None) -> None:
        """Where an app was when he left it.

        `video` is the page's own read (tvos/media.js): True when a video
        was on, False when the page had none, None when it did not answer.
        `at` and `length` are that video's seconds.

        Kept: a video or episode page, any page a video played on (Prime
        plays a film over its title page), and any page of a music or food
        app but its front page. Not kept: a search, a front page, a menu.
        Leaving one of those clears the older place, because the older
        place is not where he was.
        """
        app = BY_ID.get(app_id)
        if not app or app_for(url) != app_id:
            return
        front = url.rstrip("/") == app["url"].rstrip("/")
        # ESPN's and PBS's front pages are /watch/ and /video/, so "front"
        # is asked first.
        keep = not is_search(url) and (
            video is True
            or (not front and (is_video_page(url) or app.get("group") in ANY_PAGE)))
        with self.lock:
            row = next((r for r in self.rows if r["id"] == app_id), None)
            if not keep:
                if row is not None and row.get("url"):
                    for k in ("url", "title", "at", "pos", "video"):
                        row.pop(k, None)
                    self._save()
                return
            if row is None:
                row = {"id": app_id}
                self.rows = [row, *self.rows][:6]
            row.update(url=url[:2000], title=clean_title(title)[:120], at=self.clock(),
                       video=bool(video is True or (not front and is_video_page(url))))
            pos = _second(at, length) if video is not False else None
            if pos is None:
                row.pop("pos", None)
            else:
                row["pos"] = pos
            self._save()

    def _fresh(self, app_id: str, max_age: float = PLACE_MAX_AGE_S) -> dict | None:
        row = next((r for r in self.rows if r["id"] == app_id), None)
        if not row or not row.get("url"):
            return None
        if self.clock() - float(row.get("at") or 0) > max_age:
            return None
        return row

    def url_for(self, app_id: str, max_age: float = PLACE_MAX_AGE_S) -> str | None:
        """The address that brings the app back where he left it, or None
        when no place is under `max_age` seconds old. YouTube opens at its
        second; the other apps get theirs from `seek_for`."""
        row = self._fresh(app_id, max_age)
        if not row:
            return None
        url = row["url"]
        if row.get("pos") and app_id == "youtube" and is_video_page(url):
            return with_second(url, row["pos"])
        return url

    def seek_for(self, app_id: str) -> tuple[int, str] | None:
        """(second, title) to jump to once the video plays again, for an app
        whose address cannot carry a second. None for YouTube (its address
        does) and for the apps that resume by themselves."""
        row = self._fresh(app_id)
        if (not row or not row.get("pos") or app_id in RESUMES_ITSELF
                or (app_id == "youtube" and is_video_page(row["url"]))):
            return None
        return int(row["pos"]), row.get("title") or ""

    def resume(self) -> dict:
        """What the Continue row shows under each app: the page's title, its
        second and when he left. Only a place under 12 hours old."""
        out = {}
        for r in self.rows:
            if self._fresh(r["id"]):
                out[r["id"]] = {"title": r.get("title") or "", "at": r.get("at"),
                                "video": bool(r.get("video")),
                                **({"pos": r["pos"]} if r.get("pos") else {})}
        return out

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.rows))
        except OSError:
            pass


# -------------------------------------------------------------------- doing

@dataclass
class Hands:
    """The stage functions an action needs. server.py builds the real one;
    tests build one out of lists. Each returns the stage's own answer dict."""
    show_page: Callable[[str], dict]        # fill the screen with an app's URL
    home: Callable[[], dict]                # close any app: the launcher shows
    launcher: Callable[[dict], dict]        # an act for the launcher page itself
    panel: Callable[[], dict]               # {"open": bool, "src": str, "title": str}
    keys: Callable[[str], dict]             # panel key names, space separated
    type_text: Callable[[str], dict]
    click_at: Callable[[float, float], dict]
    pointer: Callable[[float, float], None]  # draw the pointer, fire and forget
    scroll: Callable[[str, float], None]     # "up"/"down", a part of the screen up to 1
    media: Callable[..., dict]               # ("toggle"), ("back", seconds), ("seek", s, to)
    nav: Callable[[str], dict]               # "back"
    fill: Callable[[], dict]                 # make the open panel full screen
    volume: Callable[[str], dict]            # "up", "down", "mute"
    # The volume as a number, for the phone's slider. Both optional: a room
    # or a test without them has only the keys and no "volume_level" feature.
    volume_set: Callable[[int], dict] | None = None      # answers at once
    # The level last read or set, {"level", "max", "age"}, asking the TV nothing.
    volume_known: Callable[[], dict | None] | None = None
    # Light sync (tvos/lightsync.html) on the TV. Optional, so a room or a
    # test without strips leaves it out and the button never shows.
    lightsync: Callable[[], dict] | None = None
    # A game on the TV, or the list of games with None. Optional, so a room
    # or a test without the pages leaves it out and the button never shows.
    game: Callable[[str | None], dict] | None = None
    # The island's message to its page ({"island": {...}}), one way, through
    # IslandDoor. Optional: a room or a test without it has no island door.
    island: Callable[[dict], None] | None = None
    # The Minecraft pad's message to the TV app (mcpad.send), one way.
    # Optional: a room or a test without it has no Minecraft.
    minecraft: Callable[[dict], None] | None = None
    # The television itself, both optional: the Fire TV over ADB in the
    # bedroom. A person pressed the button, so the input may move.
    tv_power: Callable[[bool], dict] | None = None
    tv_input: Callable[[str], dict] | None = None
    # Home that never wakes the TV or moves its input: the sleep timer's.
    # Optional; without it the timer uses `home`.
    home_quiet: Callable[[], dict] | None = None
    # Ultra scroll, optional like light sync: (address, feeds, site) puts
    # the grid up, and (way, feed or None for all) moves to another video.
    ultra: Callable[[str, int, str], dict] | None = None
    ultra_key: Callable[[str, int | None], None] | None = None
    # The site's own buttons on one feed or all (tvos/feed.js): (verb, feed
    # or None) answers {ok, say} in the page's words.
    ultra_do: Callable[[str, int | None], dict] | None = None
    # Whether the launcher's screensaver is up, as the TV page last said
    # ({"on": bool, "view": theme id, "under": what rests under the home
    # screen}). Optional: a test leaves it out.
    standby: Callable[[], dict] | None = None
    # What the app's page has selected: {"tag": "a"}, {} for nothing, or
    # None when the TV did not say. A link also carries its words ("text"),
    # which is how a "Skip to ..." link is known. Optional: without it the
    # arrows go in as they are and the room has no "arrows" feature.
    selected: Callable[[], dict | None] | None = None
    # Lift Night's black frame and its dim before a press, so the press lands
    # on a screen Chris can see. Does nothing on any other screen. Optional:
    # a test leaves it out.
    lift_black: Callable[[], None] | None = None
    # One fresh read of the video on the open page (tvos/media.js status:
    # url, title, at, length, found), capped at about 1.5 s, or None. Every
    # close asks it, so the place saved is the page and second on screen,
    # not the page the server last heard about. Optional: a test leaves it
    # out and the place is the panel's address alone.
    place_now: Callable[[], dict | None] | None = None
    # Lift Night's black frame by reopening the app it closed, at its second.
    # Returns the stage's answer when it reopened one, or None when there was
    # no black or nothing to reopen (then lift_black runs as before).
    reopen_after_black: Callable[[], dict | None] | None = None
    # The wake up's alarm (homectl/wake.py press): given whether the press is
    # only volume, True when the press stopped the alarm and must do nothing
    # else. Optional: a test leaves it out.
    alarm_off: Callable[[bool], bool] | None = None
    # Whether the TV app that draws this screen is not running at all
    # (server.py _stage_app_off). Optional: without it the app counts as on.
    app_off: Callable[[], bool] | None = None


# What the phone says while the TV app is not running. From 25 to 27 Dec 2026
# it was off, and every press still answered "Opened YouTube".
APP_OFF = "The bedroom TV app is off on the Mini"


def needs_the_app(action: dict) -> bool:
    """False for the presses that go to the television itself: its power, its
    input, its volume and the sleep timer. They work with the TV app off."""
    if action["type"] == "key":
        return action["key"] not in ("volume_up", "volume_down", "mute")
    return action["type"] not in ("tv", "volume", "sleep")


# Presses that put a screen of their own up, so they never bring back the
# app Night closed (Remote.run_all).
# How long a press waits behind another press before it answers "Busy".
BUSY_S = 5.0
OPENS_A_SCREEN = ("launch", "open", "home", "game", "ultra", "ambient", "theme",
                  "tv", "lightsync", "sleep")


class Remote:
    """The bedroom's remote: one pointer and one recent list per server.

    Since 2026-09-30 the launcher is the TV's own page and an app is a panel
    over it. So every press goes one of two places: to the app when one is
    open, or to the launcher when none is."""

    # Phone pixels to a fraction of the screen. A 300-pixel swipe at the
    # default speed crosses about a third of the TV.
    MOVE_SCALE = 1 / 1400

    def __init__(self, hands: Hands, recent: Recent | None = None, activity=None):
        self.hands = hands
        self.recent = recent or Recent()
        # The record of presses (homectl/activity.py Recorder). Optional: a
        # test leaves it out and nothing is written.
        self.activity = activity
        self.x, self.y = 0.5, 0.5
        self.lock = threading.Lock()
        # The sleep timer: when it fires, the app closes and the TV goes off.
        self.sleep_at: float | None = None
        self._sleep_timer: threading.Timer | None = None
        # The page a Tab went into to wake its highlight. It stops a second
        # Tab only while that page has a thing selected that is not a thing
        # to press (see _wake_highlight).
        self._woke: str | None = None
        # The app last saved by _leaving, and when, so one close that comes
        # in by two doors is saved once.
        self._left: str | None = None
        self._left_at = 0.0
        # The island's slots, newest wins (T073b).
        self.door = IslandDoor(hands.island) if hands.island else None

    def status(self) -> dict:
        p = self.hands.panel()
        src = p.get("src") or ""
        app = app_for(src) if p.get("open") else None
        if not p.get("open"):
            title = "Home"
        else:
            title = clean_title(p.get("title") or "") or (BY_ID[app]["name"] if app else "A web page")
        # "arrows" and "feed" both need a TV that says what its page has
        # selected: one to wake a highlight, one to tell OK from Enter.
        features = [f for f in FEATURES if (f not in ("arrows", "feed") or self.hands.selected)
                    and (f != "volume_level" or self.hands.volume_set)
                    and (f != "games" or self.hands.game)
                    and (f != "island" or (self.hands.game and self.hands.island))
                    and (f != "minecraft" or (self.hands.game and self.hands.minecraft))]
        out = {"ok": True, "connected": True, "room": "Bedroom", "device": "Mini",
               "features": features, "app": app, "title": title,
               "url": (p.get("url") or src or None) if p.get("open") else None,
               "recent": list(self.recent.ids), "resume": self.recent.resume(),
               "sleep_at": self.sleep_at, "ultra": p.get("ultra") if p.get("open") else None,
               "game": self._game(p)}
        if out["game"] and not p.get("title"):
            out["title"] = OPENS.get(out["game"], "Games")
        # Where Back goes, for the phone's Back key to say. Only a TV app
        # that reports the page behind (BrowserPanel.backReport, 2026-10-26)
        # gives `back`; without it the key says a plain "Back".
        if p.get("open") and "back" in p and not out["ultra"] and not out["game"]:
            goes = self._back_goes(p)
            if goes:
                out["back"] = goes
        # The screensaver sits under an open app, so it only counts with none.
        saver = self.hands.standby() if self.hands.standby and not p.get("open") else None
        if saver is not None:
            out["ambient"] = {"sleeping": bool(saver.get("on")), "view": saver.get("view")}
            # What rests under the home screen once it is awake (the scene
            # or theme the screensaver went away from), so the phone can
            # wear the same picture.
            if saver.get("under"):
                out["ambient"]["under"] = saver["under"]
        # Where the slider starts, from what was last read: no call to the TV.
        known = self.hands.volume_known() if self.hands.volume_known else None
        if known:
            out["volume"] = known
        # Nothing draws the screen, so what was last asked for is not on it.
        # The phone shows "Not connected" and `why` (web/remote.js paintNow).
        if self.hands.app_off and self.hands.app_off():
            out.update(connected=False, why=APP_OFF, app=None, title="Home",
                       url=None, ultra=None, game=None)
            out.pop("back", None)
            out.pop("ambient", None)
        return out

    @staticmethod
    def _game(p: dict) -> str | None:
        """The game on the panel, from the page it is on now, or from the
        page it was opened on when the TV has not said yet. Only a panel the
        room opened as a game has one: the last read of the page can be of
        the game before, and the Mini's other pages share its address."""
        if not p.get("open") or not game_at(p.get("src") or ""):
            return None
        return game_at(p.get("url") or "") or game_at(p.get("src") or "")

    def run_all(self, actions: list, via: str = "") -> dict:
        """`via` is how the press got here ("web", "wifi", "words",
        "scene"), for the record of presses only."""
        if not isinstance(actions, list) or not 1 <= len(actions) <= 32:
            raise ValueError("Send 1-32 controls.")
        checked = [validate(a) for a in actions]   # all checked before any moves
        _journal(checked)
        # The morning's first press stops the music and the sunrise and does
        # nothing else, so the meetings stay up (Chris, 2026-10-28). A volume
        # press only stops the music's rise.
        if self.hands.alarm_off and self.hands.alarm_off(
                all(a["type"] == "volume" for a in checked)):
            press = self.activity.press("bedroom", checked, via) if self.activity else None
            last = {"ok": True, "message": "Alarm off"}
            if press:
                press.done(last)
            return last
        last: dict = {"ok": True, "message": "Sent."}
        # The slider's levels touch nothing a press touches, so they never
        # wait behind one: an app that is opening must not hold the volume.
        # They are not rows in the record of presses either (activity.py):
        # the TV's own log line says where a slide ended (firetv._note).
        if all(a["type"] == "volume" for a in checked):
            for action in checked:
                last = self.run(action)
            return last
        # The Minecraft pad: a stream of keys, buttons and looks, many a
        # second. Like the slider, they wait behind nothing and are not rows
        # in the record of presses, and only the game hears them.
        if all(a["type"] == "mc" for a in checked):
            if self.hands.minecraft is None:
                return {"ok": False, "error": "This room has no Minecraft."}
            for action in checked:
                self.hands.minecraft(action)
            return last
        press = self.activity.press("bedroom", checked, via) if self.activity else None
        if (self.hands.app_off and any(needs_the_app(a) for a in checked)
                and self.hands.app_off()):
            last = {"ok": False, "error": APP_OFF + "."}
            if press:
                press.done(last)
            return last
        try:
            # A press that waits behind another one answers after BUSY_S
            # instead. On 20 Oct a Home waited 31 s behind a stuck press.
            if not self.lock.acquire(timeout=BUSY_S):
                last = {"ok": False, "error": "Busy, try again", "busy": True}
            else:
                try:
                    # Night is a black frame. The volume above may change in the dark;
                    # any other press brings the screen back first. Since 2026-10-25
                    # a press that opens nothing of its own brings back the app Night
                    # closed, at its second, and that is the whole answer: a Pause or
                    # a Back sent on into the page just reopened would undo it.
                    reopened = None
                    if (self.hands.reopen_after_black
                            and not any(a["type"] in OPENS_A_SCREEN for a in checked)):
                        reopened = self.hands.reopen_after_black()
                    if reopened is None and self.hands.lift_black:
                        self.hands.lift_black()
                    if reopened is not None:
                        last = self._said(reopened, reopened.get("say") or "Back where you were")
                    else:
                        for action in checked:
                            last = self.run(action)
                finally:
                    self.lock.release()
        except Exception as e:
            if press:
                press.done({"ok": False, "error": str(e)})
            raise
        if press:
            press.done(last)
        return last

    def run(self, action: dict) -> dict:
        kind = action["type"]
        h = self.hands
        if kind == "launch":
            app = BY_ID[action["service"]]
            p = h.panel()
            # The app on screen is tapped again: nothing is sent. Three
            # Resume taps on 22 Oct reloaded the song that was playing, and
            # one reload put a 94 s ad in front of it.
            if (not action.get("query") and not action.get("fresh") and p.get("open")
                    and app_for(p.get("url") or p.get("src") or "") == app["id"]):
                return {"ok": True, "message": f"{app['name']} is on", "same": True}
            self._leaving()
            url, seek = app["url"], None
            if action.get("query"):
                url = search_url(app, action["query"])
            elif not action.get("fresh"):
                # A tile resumes a place under 30 minutes old; Continue, one
                # under 12 hours. A long press (fresh) opens the front page.
                place = self.recent.url_for(app["id"], PLACE_MAX_AGE_S if action.get("resume")
                                            else TILE_RESUME_S)
                if place:
                    url, seek = place, self.recent.seek_for(app["id"])
            got = h.show_page(url)
            self.recent.add(app["id"])
            self.x, self.y = 0.5, 0.5
            if seek and got.get("ok") is not False:
                self._seek_when_back(*seek)
            if got.get("ok") is not False and autofull.video_of(url):
                autofull.follow("bedroom", url, lambda: h.media("status"), lambda: h.media("fullscreen"))
            if got.get("ok") is not False and "bedroom" in app.get("feed_in", ()):
                autofull.wake("bedroom", app["id"], lambda: h.media("status"))
            return self._said(got, f"Opened {app['name']}")
        if kind == "open":
            # A link pasted on the phone. Its app, when it has one, joins
            # the recent row like any other opening.
            self._leaving()
            url = action["url"]
            got = h.show_page(url)
            app = app_for(url)
            if app:
                self.recent.add(app)
                if got.get("ok") is not False and "bedroom" in BY_ID[app].get("feed_in", ()):
                    autofull.wake("bedroom", app, lambda: h.media("status"))
            self.x, self.y = 0.5, 0.5
            # A YouTube video goes full screen once it plays (homectl/autofull.py).
            if got.get("ok") is not False:
                autofull.follow("bedroom", url, lambda: h.media("status"), lambda: h.media("fullscreen"))
            return self._said(got, f"Opened {link_name(url)}")
        if kind == "home":
            self._leaving()
            self.x, self.y = 0.5, 0.5
            got = h.home()
            # Home from the phone means the apps, so a screensaver lifts too.
            if h.standby and (h.standby() or {}).get("on") and got.get("ok") is not False:
                h.launcher({"do": "tvos_key", "key": "escape"})
            return self._said(got, "Home")
        if kind == "lightsync":
            if h.lightsync is None:
                return {"ok": False, "message": "This room has no light sync."}
            self.x, self.y = 0.5, 0.5
            return self._said(h.lightsync(), "Light sync")
        if kind == "game":
            if h.game is None:
                return {"ok": False, "message": "This room has no games."}
            self._leaving()
            self.x, self.y = 0.5, 0.5
            if action.get("id") in MINECRAFT and h.minecraft is None:
                return {"ok": False, "message": "This room has no Minecraft."}
            got = h.game(action.get("id"))
            if action.get("id") in MINECRAFT and got.get("ok") is not False:
                h.minecraft({"do": "open"})
            return self._said(got, OPENS.get(action.get("id"), "Games"))
        if kind == "mc":
            if h.minecraft is None:
                return {"ok": False, "error": "This room has no Minecraft."}
            h.minecraft(action)
            return {"ok": True, "message": "Sent."}
        if kind == "island":
            if self.door is None:
                return {"ok": False, "error": "This room has no island."}
            if self._game(h.panel()) != "island":
                return {"ok": False, "error": "Open the island first."}
            self.door.put(action)
            return {"ok": True}
        if kind == "tv":
            return self._tv(action)
        if kind == "sleep":
            return self._sleep(action["minutes"])
        if kind in ("ultra", "ultra_next", "ultra_do"):
            return self._ultra(action)
        if kind == "theme":
            # The screensaver lives on the launcher, so an open app closes
            # first (the phone asked before sending this).
            if h.panel().get("open"):
                self._leaving()
                h.home()
            got = h.launcher({"do": "tvos_theme", "step": action["step"]}) or {}
            t = got.get("theme")
            if got.get("ok") is False or not isinstance(t, dict):
                return {"ok": False, "error": got.get("why") or "The screensaver did not answer."}
            return {"ok": True, "message": f"{t.get('name')} · {t.get('n')} of {t.get('of')}", "theme": t}
        if kind == "ambient":
            self._leaving()
            got = h.home()
            if got.get("ok") is False:
                return self._said(got, "Screensaver")
            return self._said(h.launcher({"do": "tvos_standby"}), "Screensaver")

        if kind == "key" and action["key"] in ("volume_up", "volume_down", "mute"):
            return self._said(h.volume(action["key"].removeprefix("volume_")),
                              "Volume " + action["key"].replace("volume_", ""))
        if kind == "volume":
            if not h.volume_set:
                return {"ok": False, "error": "This TV takes the volume one step at a time."}
            got = h.volume_set(action["level"])
            out = self._said(got, f"Volume {action['level']}")
            if out["ok"]:
                out["volume"] = {"level": got.get("volume", action["level"]),
                                 "max": got.get("max", VOLUME_TOP)}
            return out

        # Over ultra scroll, up and down move every feed. A scroll is left
        # alone: the wheel sends one every 100 ms, which would skip a video
        # each time. The phone sends ultra_next for a swipe instead.
        if h.ultra_key and kind in ("key", "scroll") and h.panel().get("ultra"):
            if kind == "key" and action["key"] in ("up", "down"):
                h.ultra_key("prev" if action["key"] == "up" else "next", None)
                return {"ok": True}
            if kind == "key" and action["key"] == "back":
                # Back closes a feed's open comments, and with nothing open
                # it leaves for Home. There is no page behind the grid to go
                # back to: on 2026-10-25 Back said "no panel is open".
                got = h.ultra_do("back", None) if h.ultra_do else None
                if (got or {}).get("ok"):
                    return self._said(got, got.get("say") or "Back")
                return self.run({"type": "home"})
            if kind == "scroll":
                return {"ok": True}

        if kind == "move":
            self.x = max(0.0, min(1.0, self.x + action["dx"] * self.MOVE_SCALE))
            self.y = max(0.0, min(1.0, self.y + action["dy"] * self.MOVE_SCALE * 16 / 9))
        if kind == "click" and "x" in action:
            # A tap on the picture: the pointer jumps there and clicks, and
            # the next slide on the pad goes on from that spot.
            self.x, self.y = action["x"], action["y"]
        if kind == "click" or (kind == "key" and action.get("key") == "enter"):
            # A click or OK can take the page's highlight away, so the next
            # arrow may wake it again. OK on HBO Max's "Skip to Main Content"
            # link selects the whole page, and the arrows were dead after it
            # (the bedroom TV, 2026-10-03).
            self._woke = None

        if not h.panel().get("open"):
            if kind == "media":
                return {"ok": True, "media": None}
            return self._on_launcher(action)

        if kind == "media":
            return self._media(action)

        if kind == "key":
            key = action["key"]
            if key == "play_pause":
                got = h.media("toggle")
                # "playing at 12:04 of 41:30", read back off the video.
                return self._said(got, (got or {}).get("say") or "Play / pause")
            if key in ("rewind", "forward"):
                got = h.media("back" if key == "rewind" else "forward", SEEK_S)
                return self._said(got, (got or {}).get("say") or f"{SEEK_S} seconds")
            if key == "back" and self._game(h.panel()):
                # Back in a game is the game's own Back (its pause, or its
                # way out to the list). The page's history would leave the
                # game for whatever the panel showed before it.
                return self._said(h.keys("escape"), "Back")
            if key == "back":
                got = h.nav("back") or {}
                if self._first_page(got):
                    return self._back_at_the_start(got)
                if got.get("ok") and got.get("moved") is False:
                    # Nothing to go back to: Back closes a dialog or a menu
                    # instead, the way a TV remote's Back does.
                    return self._said(h.keys("escape"), "Back")
                return self._said(got, "Back")
            if key == "fullscreen":
                return self._fullscreen()
            if key == "enter" and self._ok_is_play_pause():
                return self._said(h.media("toggle"), "Play / pause")
            got = h.keys(PANEL_KEYS[key])
            if key in ARROWS and (got or {}).get("ok") is not False:
                self._wake_highlight()
            return self._said(got, "Sent")
        if kind == "text":
            return self._said(h.type_text(action["text"]), "Typed")
        if kind == "move":
            h.pointer(self.x, self.y)
            return {"ok": True}
        if kind == "scroll":
            # 600 of the phone's units is one screenful. No least amount: the
            # TV app adds the parts up and glides, so a slow finger moves the
            # page slowly. (It used to jump a tenth of the screen at least.)
            dy = action["dy"]
            if abs(dy) >= 1:
                h.scroll("down" if dy > 0 else "up", min(1.0, abs(dy) / WHEEL_SCREEN))
            return {"ok": True}
        if kind == "click":
            h.pointer(self.x, self.y)
            got = h.click_at(self.x, self.y) or {}
            out = self._said(got, "Clicked")
            # What the click landed on, for the phone's pad to show. Its own
            # field: the record of presses keeps `message`, and a button's
            # name does not belong in that file.
            if out.get("ok") and isinstance(got.get("hit"), str):
                out["hit"] = got["hit"]
            return out
        raise ValueError("Unsupported control.")

    @staticmethod
    def _first_page(got: dict) -> bool:
        """Whether Back was pressed on the first page an app opened on.

        The TV app says so (`first`). An app built before 2026-10-04 does
        not: it goes back to the empty page it holds while closed, and says
        it moved to `about:blank`. Both mean the same thing."""
        if got.get("first") or "nothing behind this page" in str(got.get("why") or ""):
            return True
        return bool(got.get("ok")) and str(got.get("url") or "").startswith("about:")

    def _back_at_the_start(self, got: dict) -> dict:
        """Back, with no page behind this one.

        An app opens on the page it was left on (a video), or on a search.
        Back from there used to show an empty white page, with the app still
        "open" and nothing to press (the bedroom TV, 2026-10-04). Now it goes
        to the app's own front page. From the front page it goes to the TV's
        home, as the living room's does: one rule for both TVs, and what the
        phone's Back key says ("Back to TV home", 2026-10-26). A page that
        is no app's gets Escape, which closes a menu."""
        h = self.hands
        src = h.panel().get("src") or ""
        app = _app_at(src)
        if app and not _same_page(src, app["url"]):
            self._woke = None
            return self._said(h.show_page(app["url"]), f"Back to {app['name']}")
        if src and str(got.get("url") or "").startswith("about:"):
            # A TV app from before the fix is on its empty page by now, so
            # the page it had is asked for again.
            self._woke = None
            return self._said(h.show_page(src), "Back")
        if app:
            return self.run({"type": "home"})
        return self._said(h.keys("escape"), "Back")

    @staticmethod
    def _back_goes(p: dict) -> dict | None:
        """Where Back goes from the page on the panel, by the same rule as
        Back itself (run, _back_at_the_start): the page behind it, or with
        none the app's front page, or from the front page the TV's home.
        None when it cannot be said: a page that is no app's gets Escape,
        and what that does is the page's own business.

        The page behind is named as a person would say it: "Recommended",
        not "Recommended - YouTube". A page whose name is only the app's,
        or "Home", is named by its app, so "Back to Home" never sounds like
        the TV's home."""
        behind = p.get("back") or {}
        if behind.get("url"):
            app = _app_at(behind["url"])
            name = clean_title(str(behind.get("title") or ""))
            if app and (not name or name.lower() in ("home", app["name"].lower())):
                name = app["name"]
            if not name:
                return None
            return {"to": name[:80]}
        src = p.get("src") or ""
        app = _app_at(src)
        if not app:
            return None
        if not _same_page(src, app["url"]):
            return {"to": app["name"]}
        return {"to": "TV home"}

    def _wake_highlight(self) -> None:
        """After an arrow key in an app that moves its own highlight: if the
        arrow selected nothing, one Tab puts the highlight on the page.

        The arrow goes first, because the app often needs no help: after
        Back, HBO Max puts its highlight on the tile it was on. A playing
        film gets no Tab: it would land on the player's own buttons, and OK
        would then press one. A Tab that lands on a "Skip to ..." link goes
        through it (SKIP_LINK): OK, then one more Tab, which lands on the
        banner.

        A page with nothing selected always gets its Tab. The rule used to
        be one Tab for a page, kept by the page's address. On the bedroom TV
        on 2026-10-04 that left the arrows dead: a Tab went into HBO Max
        while it was still loading and selected nothing, and HBO Max closed
        and opened again has the same address. Only OK brought them back.
        A Tab into a page with nothing selected cannot walk a highlight
        along it, because there is none. So one Tab for a page now holds
        only where the page has a thing selected that is not a thing to
        press (a title page's <main>), which is where a second Tab would
        walk. Nothing selected is looked at twice, SETTLE_S apart, so a
        page that is between two tiles does not send the highlight back to
        the top.
        """
        h = self.hands
        if h.selected is None:
            return
        p = h.panel()
        url = p.get("url") or p.get("src") or ""
        if not BY_ID.get(app_for(url) or "", {}).get("arrows"):
            return
        now = h.selected()
        if now is not None and not now.get("tag"):
            time.sleep(SETTLE_S)
            now = h.selected()
        if now is None:                      # the TV did not say
            return
        if now.get("tag") in ITEM_TAGS:
            self._woke = None
            return
        if now.get("tag") and self._woke == url:
            return
        film = h.media("status", SEEK_S, None) or {}
        if film.get("ok") is not False and film.get("found") is True:
            return
        self._woke = url
        h.keys("tab")
        first = h.selected() or {}
        if first.get("tag") == "a" and SKIP_LINK.match(str(first.get("text") or "")):
            h.keys("enter")
            h.keys("tab")

    def _ok_is_play_pause(self) -> bool:
        """OK in a feed of short videos plays or pauses the video on screen.

        An app with `feed` in apps.json (TikTok, Instagram Reels) takes Up
        and Down as its own previous and next video, and does nothing with
        OK. Chris pressed Down, Down, OK, OK on TikTok on 2026-10-04 and the
        two OKs did nothing. A real Enter still goes in when the page has a
        link, a button or a box selected (its search box, a sign-in button),
        and when the TV does not say what is selected. The phone opens such
        an app on Arrows only where the room lists the "feed" feature, which
        is a room that can say what is selected.
        """
        h = self.hands
        p = h.panel()
        if not is_feed(app_for(p.get("url") or p.get("src") or "")):
            return False
        if h.selected is None:
            return False
        now = h.selected()
        return now is not None and now.get("tag") not in ITEM_TAGS

    def _fullscreen(self) -> dict:
        """The pad's Full screen button: the video's own full screen, on or
        off.

        It used to stretch the app's frame, and the app already covers the
        TV, so the press changed nothing (Chris, 2026-10-02: "full screen
        doesn't work sometimes"). The Video face's button did the right
        thing, and this one now does the same.

        A page with no video is left alone. The frame was still stretched
        there, and on the bedroom TV on 2026-10-04 that did two things: it
        loaded the app's first page again (Full screen on an HBO Max title
        page went back to HBO Max's Home), and it cut the app's three hours
        on screen to one minute. The app covers the TV from the moment it
        opens, so there is no frame left to stretch.
        """
        h = self.hands
        now = h.media("status", SEEK_S, None) or {}
        if now.get("ok") is False:
            return {"ok": False, "error": _sentence(now.get("why") or "The TV did not answer.")}
        got = h.media("exit_fullscreen" if now.get("fullscreen") else "fullscreen",
                      SEEK_S, None) or {}
        if got.get("ok") is False:
            why = str(got.get("why") or "")
            if not why or re.search(r"nothing is playing|no video|no full ?screen", why, re.I):
                return {"ok": True, "message": "No video on this page"}
            return {"ok": False, "error": _sentence(why)}
        return {"ok": True, "message": _sentence(got.get("say") or "Full screen"),
                "media": _media_row(got)}

    def _media(self, action: dict) -> dict:
        """The video card: what is playing, read off the page, and a press on
        it. The answer always carries the newest read, so the phone's bar
        moves to where the video really is."""
        verb = action["verb"]
        if verb == "skip":
            return self._skip()
        got = self.hands.media(verb, SEEK_S, action.get("to")) or {}
        if verb == "next" and got.get("ad") and got.get("skippable"):
            return self._skip()
        if verb == "status":
            if got.get("ok") is False:
                # No panel, an old app, or a page with nothing on it: no card.
                return {"ok": True, "media": None}
            # Whether comments are open rides beside the card: a feed has
            # no card, and its comments still open and close.
            return {"ok": True, "media": _media_row(got), "comments": bool(got.get("comments"))}
        if verb == "list":
            return {"ok": True, "list": _list_row(got) if got.get("ok") is not False else None}
        if got.get("ok") is False:
            return {"ok": False, "error": _sentence(got.get("why") or "The video did not answer.")}
        if verb in MEDIA_SCROLLS:
            return {"ok": True, "comments": True}
        out = {"ok": True, "message": _sentence(got.get("say") or "Sent"), "media": _media_row(got)}
        if isinstance(got.get("comments"), bool):
            out["comments"] = got["comments"]
        return out

    def _skip(self) -> dict:
        """Skip, as a real click on the site's own button, then a look: the
        phone says so when the ad plays on. A script's click left the ad
        playing in 23 of 27 Skip presses on 22 Oct. A page that cannot say
        where its button is (an older media.js) gets the old press."""
        h = self.hands
        at = h.media("skip_at") or {}
        if at.get("ok") is False:
            if "skip_at" in str(at.get("why") or ""):
                at = h.media("skip") or {}
                return self._said(at, at.get("say") or "Skipped")
            return {"ok": False, "error": _sentence(at.get("why") or "Nothing to skip right now")}
        spot = at.get("click") or {}
        try:
            x, y = float(spot["x"]), float(spot["y"])
        except (KeyError, TypeError, ValueError):
            return {"ok": False, "error": "The page did not say where its Skip button is."}
        if not (0 <= x <= 1 and 0 <= y <= 1):
            return {"ok": False, "error": "The Skip button is off the screen."}
        h.click_at(x, y)
        end = time.time() + SKIP_LOOK_S
        while True:                          # at least one look
            time.sleep(0.3)
            now = h.media("status") or {}
            if now.get("ok") is not False and not now.get("ad"):
                return {"ok": True, "message": "Skipped", "media": _media_row(now)}
            if time.time() >= end:
                break
        if now.get("ad"):
            return {"ok": False, "error": "The ad would not skip.", "media": _media_row(now)}
        return {"ok": True, "message": "Skipped", "media": _media_row(now) if now.get("ok") else None}

    def _on_launcher(self, action: dict) -> dict:
        """A press with no app open. The launcher page does it itself."""
        kind, h = action["type"], self.hands
        if kind == "key":
            key = action["key"]
            if key in ("play_pause", "rewind", "forward", "fullscreen"):
                return {"ok": True, "message": "Open an app first."}
            return self._said(h.launcher({"do": "tvos_key", "key": key}), "Sent")
        if kind == "move":
            # The same pointer as over an app: the stage carries it, and the
            # launcher page moves its highlight under it.
            h.pointer(self.x, self.y)
            return {"ok": True}
        if kind == "click":
            return self._said(h.launcher({"do": "tvos_click", "x": round(self.x, 4),
                                          "y": round(self.y, 4)}), "Clicked")
        if kind == "scroll":
            return {"ok": True}
        if kind == "text":
            return {"ok": False, "error": "Open an app with a search box first."}
        raise ValueError("Unsupported control.")

    def _ultra(self, action: dict) -> dict:
        h = self.hands
        if h.ultra is None or h.ultra_key is None:
            return {"ok": False, "error": "This TV has no ultra scroll."}
        if action["type"] == "ultra_next":
            if not h.panel().get("ultra"):
                return {"ok": False, "error": "Ultra scroll is not on."}
            h.ultra_key(action["way"], None if action["feed"] == "all" else action["feed"])
            return {"ok": True}
        if action["type"] == "ultra_do":
            if h.ultra_do is None:
                return {"ok": False, "error": "This TV has no feed buttons yet."}
            if not h.panel().get("ultra"):
                return {"ok": False, "error": "Ultra scroll is not on."}
            got = h.ultra_do(action["do"], None if action["feed"] == "all" else action["feed"])
            return self._said(got, (got or {}).get("say") or "Done")
        name, url = ULTRA[action["service"]]
        if not h.panel().get("ultra"):
            self._leaving()
        self.x, self.y = 0.5, 0.5
        n = action["count"]
        return self._said(h.ultra(url, n, action["service"]),
                          f"{n} {name} feed" + ("" if n == 1 else "s"))

    def _leaving(self, why: str = "remote") -> bool:
        """About to close or replace the app: remember the page and the
        second it was on, so Continue can bring it back there.

        Every close of the bedroom's app comes here: a press, and through
        the stage (server.py `_before_close`) a look, the idle clock, the
        sleep timer and anything else. `why` names which, in the record of
        presses, so "it closed by itself" has a reason. True when this call
        saved the close, False when there was none or it was saved already.
        """
        self._woke = None                    # the next page is a new page
        p = self.hands.panel()
        # Leaving Minecraft puts the TV app back in front, every key let go.
        # Sent on every close, not only when the panel says Minecraft: a
        # restart of the TV app forgets the game is up, and on 2026-11-08
        # three Home presses then left the game on the TV. The TV app does
        # nothing with it unless Minecraft is in front (GameHands.leave).
        if self.hands.minecraft:
            self.hands.minecraft({"do": "leave"})
        if not p.get("open"):
            return False
        src = p.get("src") or ""
        # A press closes the app here and then again through the stage a
        # moment later. The second one is the same close: the same app, opened
        # at the same moment (`opened`, the stage's own time for it).
        now, same = time.time(), (src, p.get("opened"))
        if self._left == same and now - self._left_at < LEFT_SAME_S:
            return False
        self._left, self._left_at = same, now
        url, title = p.get("url") or src, p.get("title") or ""
        read = None
        if self.hands.place_now and not p.get("ultra"):
            try:
                read = self.hands.place_now()
            except Exception:
                read = None
        video = at = length = None
        if read and read.get("ok"):
            # The page's own address beats the server's last read of it:
            # autoplay and Next change the video and load no page.
            if read.get("url") and app_for(read["url"]) == app_for(url):
                url = read["url"]
            title = read.get("title") or title
            video = bool(read.get("found"))
            if read.get("ad"):
                at = length = None
            else:
                at, length = read.get("at"), read.get("length")
        app = app_for(url)
        if app:
            self.recent.place(app, url, title, at=at, length=length, video=video)
        if self.activity:
            pos = _second(at, length) if video else None
            self.activity.note("closed", room="bedroom", why=why, app=app,
                               **({"pos": pos} if pos is not None else {}))
        return True

    def _seek_when_back(self, pos: int, title: str) -> None:
        """Jump to `pos` once the resumed video plays again, for an app whose
        address cannot carry a second. It waits for the same title, so an ad
        in front of the film does not take the jump. Off-thread: the press
        has answered already."""
        def run() -> None:
            end = time.time() + SEEK_WAIT_S
            while time.time() < end:
                time.sleep(SEEK_LOOK_S)
                try:
                    got = self.hands.media("status") or {}
                except Exception:
                    continue
                if not got.get("ok") or not got.get("found"):
                    continue
                same = not title or clean_title(got.get("title") or "") == title
                if same and float(got.get("at") or 0) < pos - PLACE_EDGE_S:
                    try:
                        self.hands.media("seek", to=pos)
                    except Exception:
                        pass
                    return
                if same:
                    return                   # it came back at its place by itself
        threading.Thread(target=run, daemon=True).start()

    def _tv(self, action: dict) -> dict:
        h = self.hands
        if action["what"] == "input":
            if not h.tv_input:
                return {"ok": False, "error": "This TV's input cannot be changed from here."}
            got = h.tv_input(action["input"]) or {}
            label = {"mini": "the Mini", "hdmi1": "HDMI 1", "hdmi3": "HDMI 3"}[action["input"]]
            if got.get("ok") is False:
                return {"ok": False, "error": got.get("why") or got.get("error") or "The TV did not switch."}
            return {"ok": True, "message": f"TV on {label}"}
        if not h.tv_power:
            return {"ok": False, "error": "This TV cannot be switched from here."}
        on = action["what"] == "on"
        # Either way the timer is done: left running after Off, it woke the
        # dark TV when it fired, only to turn it off again.
        self._sleep(0)
        got = h.tv_power(on) or {}
        if got.get("ok") is False:
            return {"ok": False, "error": got.get("why") or got.get("error") or "The TV did not answer."}
        return {"ok": True, "message": "TV on" if on else "TV off"}

    def _sleep(self, minutes: int) -> dict:
        """Off in N minutes: the app closes and the TV goes dark. 0 cancels."""
        if self._sleep_timer:
            self._sleep_timer.cancel()
            self._sleep_timer = None
        self.sleep_at = None
        if not minutes:
            return {"ok": True, "message": "Sleep timer off", "sleep_at": None}
        if not self.hands.tv_power:
            return {"ok": False, "error": "This TV cannot be switched from here."}
        self.sleep_at = time.time() + minutes * 60
        self._sleep_timer = threading.Timer(minutes * 60, self._sleep_now)
        self._sleep_timer.daemon = True
        self._sleep_timer.start()
        return {"ok": True, "message": f"TV off in {minutes} min", "sleep_at": self.sleep_at}

    def _sleep_now(self) -> None:
        # A row of its own in the record of presses, so the app closing here
        # does not read as the app closing by itself.
        press = (self.activity.press("bedroom", via="timer", names=["sleep_timer"])
                 if self.activity else None)
        with self.lock:
            self.sleep_at = None
            self._sleep_timer = None
            try:
                self._leaving("sleep timer")
                # Close the app without waking the TV or moving its input:
                # the plain home is "a person asked", and woke a dark panel
                # and walked the picker to HDMI 2 just before going off.
                (self.hands.home_quiet or self.hands.home)()
                if self.hands.tv_power:
                    self.hands.tv_power(False)
            except Exception:
                pass
        if press:
            press.done({"ok": True, "message": "TV off"})

    @staticmethod
    def _said(got: dict | None, message: str) -> dict:
        got = got or {}
        if got.get("ok") is False:
            # The stage's own reason, never a guess. needs_confirm and the
            # like arrive as words a person can act on.
            return {"ok": False, "error": got.get("why") or got.get("say") or "The screen refused that."}
        out = {"ok": True, "message": message}
        if got.get("tv_held"):
            # The stage's own reason (a locked TV, or a programme he is
            # watching), never a guess at what the TV is showing.
            why = str(got.get("tv") or "").strip()
            out["message"] = message + ". The TV stayed where it was" + (f": {why}" if why else ".")
            out["tv_held"] = True
        return out
