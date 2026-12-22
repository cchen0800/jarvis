"""What was pressed on the remote and what the TV showed, in one file.

Chris asked on 2026-10-04 for a record of real use, so a fix can start from
what happened and not from what he remembers. Until now a press left one
line of text with the key's name (homectl/tvos.py `_journal`), the living
room left nothing, and nothing kept what the screen showed.

`var/activity.jsonl` on the Mini holds both rooms. It has two kinds of row:

- **press**: one press of the remote. The keys by name, what the TV answered,
  how long the Mini took, and what the screen showed when the press arrived.
- **screen**: the screen changed, or this is the look a moment after a press.
  The app, the page's title and address, and the video's place.

The rules, each one a thing that would be easy to get wrong:

- **It adds no work to a TV.** Every fact here is one the Mini already had:
  the bedroom's stage state, and the answers the phone's own page asks for
  every few seconds. Nothing here sends an act to a TV page.
- **It never holds what was typed.** A press is named from the closed lists
  in homectl/tvos.py. The text typed, the words searched and a pasted link
  are never written. A page's address loses everything after the path except
  the few words that say which video or search it is (`clean_url`).
- **It never breaks a press.** Every call from the press path catches its own
  errors. A full disk costs the log, not the remote.
- **It stays on the Mini.** No route serves this file.

The living room is only looked at while a phone has its remote open, because
that is when its status passes through the Mini. The bedroom is looked at
every few seconds, so a screen that changes by itself gets a time.

`tools/activity_report.py` reads the file: the problems first, then counts.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Callable

from . import config, devmode, tvos

# A dev run (a test, the laptop) keeps its own file, so a pretend room never
# reads as a real evening.
LOG = config.APP_DIR / "var" / ("activity.dev.jsonl" if devmode.ACTIVE else "activity.jsonl")
ROLL_BYTES = 16 * 1024 * 1024      # then the file moves to var/archive/
SETTLE_S = 1.5                     # a page needs this long to show what a press did
SAMPLE_S = 5.0                     # the bedroom's slow clock
JUMP_S = 20                        # a video this far from where it should be has jumped
# The parts of an address that say which page it is. Everything else in a
# query can be a sign-in code or a tracking id, and is dropped.
KEEP_QUERY = frozenset(("v", "list", "jbv"))
# The words searched stay out (CLAUDE.md, "The record of presses"). Until
# 2026-10-21 these were kept, so twelve of the fifteen search pages wrote his
# words into the file, and the page's title ("words - YouTube") with them.
SEARCH_KEYS = frozenset(("q", "query", "search_query", "k", "term", "phrase", "keyword", "keywords"))
SEARCH_PARTS = frozenset(("search", "results"))
ROOMS = {"bedroom": "Bedroom", "living": "Living room"}
# The games, by the names both rooms know them by (tvos.GAMES).
GAMES = frozenset(tvos.GAMES)
# What a game press may open: the games and the island (tvos.OPENS).
OPENS = frozenset(tvos.OPENS)


# ------------------------------------------------------------ what is kept

def clean_url(url) -> str | None:
    """A page's address with only the page left in it, or None for a page
    inside the house."""
    try:
        u = urllib.parse.urlsplit(str(url or ""))
        host = (u.hostname or "").lower()
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or "." not in host:
        return None
    try:
        if not ipaddress.ip_address(host).is_global:
            return None
    except ValueError:
        pass                                   # a name, not a number
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(u.query) if k in KEEP_QUERY]
    path, parts = u.path, u.path.split("/")
    for i, part in enumerate(parts):
        if part.lower() in SEARCH_PARTS:
            path = "/".join(parts[:i + 1])      # /search/his%20words -> /search
            break
    out = f"{u.scheme}://{host}{path}"
    if keep:
        out += "?" + urllib.parse.urlencode(keep)
    return out[:300]


def searched(url) -> bool:
    """A page that holds the words he searched for, in its address and so
    most likely in its title."""
    try:
        u = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return False
    if any(k.lower() in SEARCH_KEYS for k, _ in urllib.parse.parse_qsl(u.query)):
        return True
    parts = [p.lower() for p in u.path.split("/")]
    return any(p in SEARCH_PARTS and i + 1 < len(parts) and parts[i + 1]
               for i, p in enumerate(parts))


def screen_of(status) -> dict:
    """What is on the TV, from a room's status answer. Both rooms answer in
    one shape (homectl/tvos.py Remote.status, livingroom/server.mjs)."""
    if not isinstance(status, dict) or status.get("connected") is False:
        return {"off": True}
    title = str(status.get("title") or "")[:120]
    if searched(status.get("url")):
        title = "Search"          # "his words - YouTube" is the words again
    out: dict = {"app": status.get("app") or None, "title": title}
    url = clean_url(status.get("url"))
    if url:
        out["url"] = url
    ambient = status.get("ambient")
    if isinstance(ambient, dict) and ambient.get("sleeping"):
        out["saver"] = True
    ultra = status.get("ultra")
    if isinstance(ultra, dict) and ultra.get("count"):
        out["ultra"] = int(ultra["count"])
    game = status.get("game")
    if game in OPENS or game == "menu":
        out["game"] = game
    return out


def video_of(media) -> dict | None:
    """The video or the song, from the phone's video card row. None is a
    page with nothing playing."""
    if not isinstance(media, dict):
        return None

    def whole(v) -> int:
        try:
            return int(v or 0)
        except (TypeError, ValueError):
            return 0
    out: dict = {"title": str(media.get("title") or "")[:120], "at": whole(media.get("at")),
                 "length": whole(media.get("length")), "paused": bool(media.get("paused"))}
    if media.get("fullscreen"):
        out["fullscreen"] = True
    if media.get("kind") == "music":
        out["music"] = True
    ep = media.get("episode")
    if isinstance(ep, dict):        # "S1 E3", so a report says which apps tell it
        out["episode"] = " ".join(f"{k}{ep[f]}" for k, f in (("S", "season"), ("E", "number"))
                                  if ep.get(f) is not None) or str(ep.get("name") or "")[:60]
    return out


def press_names(actions) -> list[str]:
    """The presses in a batch, by name. A name comes from a closed list or is
    a number. The pointer's moves, a scroll, the volume slider's levels and
    the phone's own looks at the video are not presses and are left out."""
    names = []
    for action in actions if isinstance(actions, list) else []:
        name = _name(action)
        if name:
            names.append(name)
    return names[:32]


def _whole(v) -> int | None:
    return v if type(v) is int and abs(v) < 100000 else None


def _name(a) -> str | None:
    if not isinstance(a, dict):
        return "other"
    kind = a.get("type")
    # A thumb on the volume slider sends a level many times a second. The
    # bedroom TV's own log line says where it ended (firetv._note).
    if kind in ("move", "scroll", "volume"):
        return None
    # The Minecraft pad is a stream like the pointer, many a second while a
    # thumb is down (mcpad.py). Only opening the game is a press.
    if kind == "mc":
        return None
    if kind == "key":
        key = a.get("key")
        return key if key in tvos.PANEL_KEYS or key in tvos.SPECIAL_KEYS else "other"
    if kind == "island":
        # The stick and a drag of the view come about every 55 ms while a
        # thumb is down, like the pointer: they are not presses. Named, they
        # were a row each and read as "Island pressed N times" (2026-10-21
        # audit). A fly, a press, a let go and the view's reset are presses.
        if "steer" in a or (isinstance(a.get("look"), dict) and "drag" in a["look"]):
            return None
        return "island"
    if kind == "media":
        verb = a.get("verb")
        # A read and a scroll of the comments are not presses, like the
        # pointer's moves and the page's own scroll.
        if verb in tvos.MEDIA_READS + tvos.MEDIA_SCROLLS:
            return None
        if verb not in tvos.MEDIA_VERBS:
            return "other"
        to = a.get("to")
        if verb == "seek" and isinstance(to, (int, float)) and not isinstance(to, bool) and 0 <= to <= tvos.LONGEST_S:
            return f"media:seek:{int(to)}"
        return "media:" + verb
    if kind == "launch":
        if a.get("service") not in tvos.BY_ID:
            return "other"
        return ("launch:" + a["service"] + ("+search" if a.get("query") else "")
                + ("+resume" if a.get("resume") is True else ""))
    if kind in ("home", "ambient", "lightsync", "text", "open"):
        return kind
    if kind == "game":
        # One of the five games, or the list of them.
        game = a.get("id")
        return "game" if game is None else "game:" + game if game in OPENS else "other"
    if kind == "click":
        return "click:right" if a.get("button") == "right" else "click"
    if kind == "theme" and a.get("step") in (1, -1):
        return "theme:next" if a["step"] == 1 else "theme:back"
    if kind == "tv":
        if a.get("what") in ("on", "off"):
            return "tv:" + a["what"]
        if a.get("what") == "input" and a.get("input") in tvos.TV_INPUTS:
            return "tv:input:" + a["input"]
    if kind == "sleep" and _whole(a.get("minutes")) is not None:
        return f"sleep:{a['minutes']}"
    if kind == "ultra" and a.get("service") in tvos.ULTRA and _whole(a.get("count")) is not None:
        return f"ultra:{a['service']}:{a['count']}"
    if kind == "ultra_next" and a.get("way", "next") in ("next", "prev"):
        return "ultra_next:" + a.get("way", "next")
    if kind == "ultra_do" and a.get("do") in tvos.ULTRA_DO:
        return "ultra_do:" + a["do"]
    return "other"


# ------------------------------------------------------------- the recorder

class _Room:
    """What one room's TV was last seen showing, and what the file last said."""

    def __init__(self) -> None:
        self.screen: dict | None = None      # None: never seen
        self.screen_t = 0.0
        self.video: dict | None = None
        self.video_t = 0.0                   # 0: the video was never read
        self.said_screen: dict | None = None
        self.said_video: dict | None = None
        self.said_video_t = 0.0
        self.due: float | None = None        # a press waits for a look after this
        self.look_at = 0.0                   # when the slow clock looks next


class Recorder:
    """Writes the rows. One per server, shared by both rooms."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time):
        self.path = path or LOG
        self.clock = clock
        self.lock = threading.RLock()
        self.rooms: dict[str, _Room] = {}
        self.looks: dict[str, Callable[[], dict]] = {}
        self._wake = threading.Event()
        self.started = clock()
        self.press_at: dict[str, float] = {}

    def _room(self, room: str) -> _Room:
        return self.rooms.setdefault(room, _Room())

    def look(self, room: str, status: Callable[[], dict]) -> None:
        """A room whose status costs nothing to read (the bedroom, whose
        stage lives in this process). A press there reads it fresh."""
        self.looks[room] = status

    # ----------------------------------------------------------- sightings

    def saw(self, room: str, status=None, media=..., quiet: bool = False) -> None:
        """The TV was seen. `status` is a room's status answer. `media` is a
        video card row, or None for a page with nothing playing. A row is
        written when the screen changed, or when a press waits for its look.
        `quiet` notes the sighting and writes nothing (the press row holds it)."""
        try:
            with self.lock:
                self._saw(self._room(room), room, status, media, quiet)
        except Exception:
            pass

    def _saw(self, r: _Room, room: str, status, media, quiet: bool) -> None:
        now = self.clock()
        unseen = now - r.screen_t if r.screen_t else 0.0
        looked = status is not None
        if looked:
            new = screen_of(status)
            if r.screen is not None and (new.get("app"), new.get("url")) != (r.screen.get("app"), r.screen.get("url")):
                # Another page: the video last read belongs to the old one.
                r.video, r.video_t = None, 0.0
            r.screen, r.screen_t = new, now
        if media is not ...:
            r.video, r.video_t = video_of(media), now
        if r.screen is None:
            return                       # a video with no screen behind it yet
        if quiet:
            r.said_video, r.said_video_t = r.video, r.video_t
            return
        changed = self._changed(r)
        waited = looked and r.due is not None and now >= r.due
        if not changed and not waited:
            # The same video a few seconds on: the next read is measured
            # from this one, so slow drift never adds up to a jump.
            r.said_video, r.said_video_t = r.video, r.video_t
            return
        row = {"t": round(now, 3), "kind": "screen", "room": room,
               "screen": self._snapshot(r, now), "changed": changed}
        if looked and unseen > 30:
            # Nobody looked for this long, so the change has no exact time.
            row["unseen"] = int(unseen)
        if waited:
            r.due = None
        r.said_screen, r.said_video, r.said_video_t = r.screen, r.video, r.video_t
        self._write(row)

    def _changed(self, r: _Room) -> list[str]:
        if r.said_screen is None:
            return ["first"]
        out = [k for k in ("off", "app", "title", "url", "saver", "ultra")
               if r.screen.get(k) != r.said_screen.get(k)]
        old, new = r.said_video, r.video
        if not r.video_t or (old is None and new is None):
            return out
        if old is None or new is None:
            return out + ["video"]
        if new["title"] != old["title"]:
            out.append("video")
        if new["paused"] != old["paused"]:
            out.append("paused")
        if new.get("fullscreen") != old.get("fullscreen"):
            out.append("fullscreen")
        should_be = old["at"] + (0 if old["paused"] else r.video_t - r.said_video_t)
        if old["length"]:
            should_be = min(should_be, old["length"])
        if "video" not in out and abs(new["at"] - should_be) > JUMP_S:
            out.append("jumped")
        return out

    def _snapshot(self, r: _Room, now: float) -> dict | None:
        """The screen as last seen, with how old each part of the sighting is."""
        if r.screen is None:
            return None
        out = dict(r.screen, age=round(now - r.screen_t, 1))
        if r.video_t:
            out["video"] = r.video
            out["video_age"] = round(now - r.video_t, 1)
        return out

    # -------------------------------------------------------------- presses

    def press(self, room: str, actions=None, via: str = "", names: list[str] | None = None) -> "Press":
        """Call before a press runs, then `done(answer)` on what comes back.
        Never raises."""
        try:
            names = press_names(actions) if names is None else list(names)
            look = self.looks.get(room) if names else None
            if look:
                try:
                    self.saw(room, status=look())
                except Exception:
                    pass                 # the press is still worth its row
            with self.lock:
                now = self.clock()
                before = self._snapshot(self._room(room), now)
                if names:
                    self.press_at[room] = now
            return Press(self, room, names, via, now, before)
        except Exception:
            return Press(self, room, [], via, self.clock(), None)

    def home_quiet_s(self, room: str) -> float | None:
        """Seconds since the last press in a room whose TV app sits on its
        Home, or None when it shows anything else or was never seen. With
        no press since this server started, it counts from the start."""
        with self.lock:
            r = self.rooms.get(room)
            if r is None or r.screen is None or r.screen.get("app"):
                return None
            return self.clock() - self.press_at.get(room, self.started)

    def _pressed(self, p: "Press", answer) -> None:
        answer = answer if isinstance(answer, dict) else {}
        now = self.clock()
        if "media" in answer:
            # The TV's own read of the video, taken after the press.
            self.saw(p.room, media=answer["media"], quiet=bool(p.names))
        if not p.names:
            return
        row = {"t": round(p.t, 3), "kind": "press", "room": p.room, "via": p.via,
               "press": p.names, "ok": answer.get("ok") is not False,
               "said": str(answer.get("message") or answer.get("error") or "")[:160],
               "ms": round((now - p.t) * 1000), "screen": p.before}
        if "media" in answer:
            row["video"] = video_of(answer["media"])
        with self.lock:
            r = self._room(p.room)
            r.due = now + SETTLE_S
            r.look_at = r.due
        self._write(row)
        self._wake.set()

    def note(self, kind: str, **more) -> None:
        """A row that is neither: the server started."""
        self._write({"t": round(self.clock(), 3), "kind": kind, **more})

    # ------------------------------------------------------- the slow clock

    def watch(self, room: str, every: float = SAMPLE_S, stop: threading.Event | None = None) -> None:
        """Look at a room on a slow clock, and once more a moment after a
        press. Only for a room with a free `look`. Runs until `stop`."""
        look = self.looks[room]
        r = self._room(room)
        while not (stop and stop.is_set()):
            wait = r.look_at - self.clock()
            if wait > 0:
                self._wake.wait(min(wait, every))
                self._wake.clear()
                continue
            r.look_at = self.clock() + every
            try:
                self.saw(room, status=look())
            except Exception:
                pass

    # -------------------------------------------------------------- the file

    def _write(self, row: dict) -> None:
        try:
            with self.lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size > ROLL_BYTES:
                    stamp = time.strftime("%Y-%m-%d-%H%M%S", time.localtime())
                    dest = self.path.parent / "archive" / f"{self.path.stem}-{stamp}.jsonl"
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    self.path.replace(dest)
                # Titles and addresses of what was watched: the owner's alone.
                line = json.dumps(row, separators=(",", ":"), default=str) + "\n"
                fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "a") as f:
                    f.write(line)
        except Exception:
            pass


class Press:
    """One press between its start and its answer."""

    def __init__(self, rec: Recorder, room: str, names: list[str], via: str, t: float, before):
        self.rec, self.room, self.names, self.via, self.t, self.before = rec, room, names, via, t, before

    def done(self, answer) -> None:
        try:
            self.rec._pressed(self, answer)
        except Exception:
            pass


# ------------------------------------------------------------- reading it

def read(path: Path | None = None, since: float = 0.0) -> list[dict]:
    """The rows from `since` on, oldest first. A broken line is skipped."""
    path = path or LOG
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("t"), (int, float)) and row["t"] >= since:
            out.append(row)
    return sorted(out, key=lambda r: r["t"])


WATCHED_DAYS = 21         # how far back "the videos watched last" looks
WATCHED_LEAST_S = 30      # a video left sooner was not what he wanted


def videos_watched(room: str, path: Path | None = None, now: float | None = None) -> list[str]:
    """The YouTube videos that room watched, newest first, by their ids."""
    since = (time.time() if now is None else now) - WATCHED_DAYS * 86400
    last: dict[str, float] = {}
    for row in read(path, since):
        screen = row.get("screen")
        if row.get("room") != room or not isinstance(screen, dict) or screen.get("app") != "youtube":
            continue
        url = urllib.parse.urlsplit(str(screen.get("url") or ""))
        vid = dict(urllib.parse.parse_qsl(url.query)).get("v", "")
        video = screen.get("video")
        at = video.get("at") if isinstance(video, dict) else None
        if url.path == "/watch" and re.fullmatch(r"[\w-]{11}", vid) \
                and isinstance(at, (int, float)) and at >= WATCHED_LEAST_S:
            last[vid] = row["t"]
    return sorted(last, key=lambda v: -last[v])


# What a press is called in a sentence.
LABELS = {"enter": "OK", "escape": "Escape", "back": "Back", "home": "Home",
          "play_pause": "Play/pause", "media:toggle": "Play/pause",
          "fullscreen": "Full screen", "media:fullscreen": "Full screen",
          "media:exit_fullscreen": "Full screen", "click": "Click",
          "ambient": "Screensaver", "sleep_timer": "The sleep timer"}
# Presses a person repeats on purpose, so three in a row say nothing.
REPEATS = frozenset(("up", "down", "left", "right", "tab", "backspace", "space",
                     "volume_up", "volume_down", "rewind", "forward", "media:back",
                     "media:forward", "media:next", "media:previous", "media:skip",
                     "theme:next", "theme:back", "ultra_next:next", "ultra_next:prev",
                     "ultra_do:like", "ultra_do:save"))
# Answers that mean the button had nothing to work on.
NOTHING_FOR_IT = ("Open an app first.", "No video on this page",
                  "Open an app with a search box first.")
MASH_N, MASH_S = 3, 8.0
SLOW_MS = 1500
LOOK_WITHIN_S = 12.0      # a look later than this says nothing about the press
ALONE_S = 20.0            # a screen change this long after any press is not that press
FRESH_S = 15.0            # a video read older than this is not "before the press"


def label(name: str) -> str:
    if name in LABELS:
        return LABELS[name]
    if name.startswith("launch:"):
        return app_name(name.split(":")[1].split("+")[0])
    return name.replace("_", " ").replace(":", " ").capitalize()


def app_name(app_id) -> str:
    return tvos.BY_ID.get(app_id, {}).get("name") or (str(app_id) if app_id else "Home")


def clock(seconds) -> str:
    s = int(seconds or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def describe(screen) -> str:
    """A screen in a few words: the app, the page, the video's place."""
    if not screen:
        return "not seen"
    if screen.get("off"):
        return "the TV did not answer"
    if screen.get("saver"):
        return "Screensaver"
    name = app_name(screen.get("app")) if screen.get("app") else ""
    title = screen.get("title") or ""
    if screen.get("ultra"):
        name = f"{name or 'Ultra scroll'}, {screen['ultra']} feeds"
    if not name and title in ("", "Home"):
        out = "Home"
    else:
        out = name if not title or title == name else (f'{name} "{title}"' if name else f'"{title}"')
    video = screen.get("video")
    if video:
        where = clock(video["at"]) + (f" of {clock(video['length'])}" if video.get("length") else "")
        out += f", {'paused' if video['paused'] else 'playing'} at {where}"
    return out


def _done(press: dict) -> float:
    return press["t"] + press.get("ms", 0) / 1000


def _look_after(rows: list[dict], i: int) -> dict | None:
    """The first look at the room once a press had time to show, unless
    another press came first."""
    p = rows[i]
    for row in rows[i + 1:]:
        if row["t"] - _done(p) > LOOK_WITHIN_S or row.get("kind") == "press":
            return None
        if row.get("kind") == "screen" and row["t"] >= _done(p) + SETTLE_S - 0.2:
            return row
    return None


def _video_before(p: dict) -> dict | None:
    s = p.get("screen") or {}
    return s.get("video") if s.get("video") and s.get("video_age", 99) <= FRESH_S else None


def _video_after(p: dict, look: dict | None) -> dict | None:
    if p.get("video"):
        return p["video"]
    s = (look or {}).get("screen") or {}
    if s.get("video") and look["t"] - s.get("video_age", 0) > _done(p):
        return s["video"]
    return None


def _same_page(a: dict | None, b: dict | None) -> bool:
    return bool(a) and bool(b) and all(a.get(k) == b.get(k) for k in ("off", "app", "title", "url", "saver"))


def _judge(p: dict, look: dict | None) -> tuple[str, str] | None:
    """Why one press looks like it failed, as (kind, sentence), or None."""
    names, said = p.get("press") or [], p.get("said") or ""
    what = " + ".join(label(n) for n in names)
    if not p.get("ok", True):
        return "refused", f'{what}: the TV said no. "{said}"'
    if said in NOTHING_FOR_IT:
        return "nothing", f'{what} had nothing to work on. "{said}"'
    after = (look or {}).get("screen")
    before_video, after_video = _video_before(p), _video_after(p, look)
    for name in names:
        if name.startswith("launch:") and after and not after.get("off"):
            want = name.split(":")[1].split("+")[0]
            # The room names a page by its site, and two apps can share one:
            # YouTube TV's own front door reads as YouTube.
            reads_as = tvos.app_for(tvos.BY_ID.get(want, {}).get("url", "")) or want
            if after.get("app") not in (want, reads_as):
                return "nothing", f"{app_name(want)} did not open. The TV showed {describe(after)}."
        if name == "home" and after and after.get("app"):
            return "nothing", f"Home pressed. {app_name(after['app'])} stayed open."
        if name in ("play_pause", "media:toggle") and before_video and after_video \
                and before_video["paused"] == after_video["paused"]:
            state = "paused" if after_video["paused"] else "playing"
            return "nothing", f"Play/pause pressed. The video stayed {state}."
        if name in ("fullscreen", "media:fullscreen", "media:exit_fullscreen") and before_video \
                and after_video and before_video.get("fullscreen") == after_video.get("fullscreen"):
            return "nothing", "Full screen pressed. The video stayed the same size."
        if name.startswith("media:seek:") and after_video:
            to = int(name.rsplit(":", 1)[1])
            if abs(after_video["at"] - to) > JUMP_S + LOOK_WITHIN_S:
                return "nothing", f"Jump to {clock(to)} landed on {clock(after_video['at'])}."
    if p.get("ms", 0) >= SLOW_MS:
        return "slow", f"{what} took {p['ms'] / 1000:.1f} s on the Mini."
    return None


def problems(rows: list[dict]) -> list[dict]:
    """The rows that look like a fault, oldest first: {t, room, kind, what}.

    refused   the TV said no
    nothing   the press had nothing to work on, or the screen did not do it
    mashed    one button, three times or more, and the page stayed the same
    slow      the Mini took a long time over one press
    alone     an app closed or changed with no press behind it
    """
    out: list[dict] = []
    for room in sorted({r.get("room") for r in rows if r.get("room")}):
        mine = [r for r in rows if r.get("room") == room]
        last_press = 0.0
        mashed_until = 0.0
        for i, row in enumerate(mine):
            if row.get("kind") == "press":
                last_press = _done(row)
                why = _judge(row, _look_after(mine, i))
                if why:
                    out.append({"t": row["t"], "room": room, "kind": why[0], "what": why[1]})
                run = _mash(mine, i) if row["t"] >= mashed_until else None
                if run:
                    mashed_until = run["until"]
                    out.append({"t": row["t"], "room": room, "kind": "mashed", "what": run["what"]})
            elif row.get("kind") == "screen" and "app" in (row.get("changed") or []):
                if row["t"] - last_press > ALONE_S and i:
                    was = next((r["screen"] for r in reversed(mine[:i]) if r.get("screen")), None)
                    if was and was.get("app"):
                        when = (f" Nobody looked for {row['unseen'] // 60} min before that."
                                if row.get("unseen", 0) >= 60 else "")
                        out.append({"t": row["t"], "room": room, "kind": "alone",
                                    "what": f"{app_name(was['app'])} closed with no press from the remote. "
                                            f"The TV then showed {describe(row['screen'])}.{when}"})
    return sorted(out, key=lambda r: r["t"])


def _mash(rows: list[dict], i: int) -> dict | None:
    """One button pressed again and again from row i, with the page the same
    at the end as at the start."""
    first = rows[i]
    names = first.get("press") or []
    if len(names) != 1 or names[0] in REPEATS:
        return None
    run, last_i = [first], i
    for j in range(i + 1, len(rows)):
        row = rows[j]
        if row.get("kind") != "press":
            continue
        if row.get("press") != names or row["t"] - run[-1]["t"] > MASH_S:
            break
        run.append(row)
        last_i = j
    if len(run) < MASH_N:
        return None
    look = _look_after(rows, last_i)
    start = first.get("screen")
    if look and not _same_page(start, look.get("screen")):
        return None                           # the page moved: it worked
    took = max(1, round(run[-1]["t"] - first["t"]))
    tail = " The page stayed the same." if look else ""
    return {"until": run[-1]["t"] + 0.001,
            "what": f"{label(names[0])} pressed {len(run)} times in {took} s on {describe(start)}.{tail}"}
