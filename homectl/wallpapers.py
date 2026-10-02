"""The pool of pictures the idle deck shows, and where they come from.

Chris, 2026-09-02: "the photos you put in there kinda suck." They were
`picsum.photos`, which is random stock photography with no taste in it at
all. Then, twice, what he actually wanted: "almost like the Apple
backgrounds, really artistic shots that are really beautiful wallpapers",
and, holding up his Pinterest board, "more futuristic... stuff like my
Pinterest board".

Those are two different moods, so this is two sources.

- **Bing's daily wallpaper.** Commissioned landscape photography, one a day,
  3840x2160, no key and no account. Measured: Mont-Saint-Michel at high
  tide, auroras over Kirkjufell, a flamingo flock at sunrise on Lake Magadi.
  The archive endpoint only reaches back about a week, which is why the pool
  is kept on disk: a month of running and it holds a month of them.
- **Wallhaven**, on a curated tag list. This is the board he showed: neon
  cities, anime skies, monolithic architecture, retrowave. No key either.

Two rules that are not obvious and both cost something to learn.

**The pool lives on disk.** Every source here is somebody else's server, and
a screen that goes blank because a JSON call timed out is worse than a
screen showing yesterday's picture. Nothing is fetched on the path that
paints the deck; the deck reads the pool, and the pool is refilled on a
clock, in the background, and keeps what it already had if a refill fails.

**Wallhaven's CDN wants a browser.** `Python-urllib/3.x` gets a flat 403,
which reads exactly like the picture being gone. Everything here, and the
room's own /photo proxy, sends an ordinary User-Agent.
"""
from __future__ import annotations

import hashlib
import json
import random
import threading
import time
import urllib.parse
import urllib.request

from . import config, devmode

FILE = config.APP_DIR / "var" / "wallpapers.json"
POOL_MAX = 80              # a couple of months of Bing, plus a wall of art
REFRESH_S = 6 * 3600.0     # four times a day; the sources move slower than that
FETCH_TIMEOUT = 20.0

# A browser, because wallhaven's image host refuses anything else.
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")

# The hosts a wallpaper may come from. The room's /photo proxy holds the same
# list, and neither is a general proxy: an entry here is a decision.
HOSTS = ("www.bing.com", "w.wallhaven.cc")

# His board, in search terms. Read off the screenshot he sent: a cyberpunk
# bedroom over a neon city, anime clouds out of a bathroom window, white
# monoliths on an orange field, Los Angeles at dusk in flat colour.
TAGS = ("cyberpunk city", "anime scenery clouds", "futuristic architecture",
        "night city neon", "science fiction landscape", "retrowave",
        "brutalism", "space station", "solarpunk city", "vaporwave city")


def _get(url: str, timeout: float = FETCH_TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Referer": "https://wallhaven.cc/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _bing() -> list[dict]:
    """The last week of Bing's daily wallpaper, at 4K."""
    url = ("https://www.bing.com/HPImageArchive.aspx"
           "?format=js&idx=0&n=8&mkt=en-US")
    data = json.loads(_get(url))
    out = []
    for im in data.get("images", []):
        base = str(im.get("urlbase") or "")
        if not base.startswith("/"):
            continue
        # The copyright line is the only place the location is named, and it
        # is the interesting half: "Auroras over Kirkjufell, Iceland".
        credit = str(im.get("copyright") or "")
        out.append({
            "src": "https://www.bing.com" + base + "_UHD.jpg",
            "title": str(im.get("title") or "")[:80],
            "credit": credit.split("(")[0].strip()[:120],
            "from": "bing",
        })
    return out


def _wallhaven(tag: str, limit: int = 8) -> list[dict]:
    """One tag's worth of wallpapers, big enough and shaped for a television.

    `purity=100` is SFW and stays that way. This is a wall of other people's
    uploads pointed at a bedroom, so the filter is not a preference.
    """
    q = urllib.parse.urlencode({
        "q": tag, "categories": "111", "purity": "100",
        "atleast": "1920x1080", "ratios": "16x9",
        "sorting": "toplist", "topRange": "1y",
    })
    data = json.loads(_get("https://wallhaven.cc/api/v1/search?" + q))
    out = []
    for w in (data.get("data") or [])[:limit]:
        path = str(w.get("path") or "")
        if not path.startswith("https://w.wallhaven.cc/"):
            continue
        # The tag is the only description these carry, and it is a better
        # line under a picture than the name of the site it came from.
        out.append({"src": path, "title": tag, "credit": tag,
                    "from": "wallhaven"})
    return out


def _read() -> dict:
    try:
        row = json.loads(FILE.read_text())
        if isinstance(row, dict) and isinstance(row.get("pool"), list):
            return row
    except Exception:
        pass
    return {"pool": [], "at": 0.0}


def _write(row: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(row))
    tmp.replace(FILE)


def refresh(now: float | None = None) -> dict:
    """Top the pool up from both sources. Never empties it.

    A source that fails is skipped and the pool keeps what it had. That is
    the whole reason this is a pool and not a fetch: the deck repaints every
    few minutes, and it must never wait on, or be emptied by, somebody
    else's outage.
    """
    now = now or time.time()
    if devmode.ACTIVE:
        # The simulator does not reach the internet, for the same reason it
        # does not reach the bulbs: a run that promises to touch nothing has
        # to touch nothing. The suite caught this as itself taking twice as
        # long, which is what a hundred tests each making two HTTP calls
        # looks like from the outside.
        return {"ok": True, "added": 0, "pool": len(_read()["pool"]),
                "trouble": ["dev profile: not fetching"]}
    row = _read()
    have = {p.get("src") for p in row["pool"]}
    fresh: list[dict] = []
    trouble: list[str] = []
    for name, fn in (("bing", _bing),
                     ("wallhaven", lambda: _wallhaven(random.choice(TAGS)))):
        try:
            fresh.extend(fn())
        except Exception as e:
            trouble.append(f"{name}: {type(e).__name__}")
    added = 0
    for p in fresh:
        if p["src"] in have:
            continue
        have.add(p["src"])
        p["at"] = now
        row["pool"].append(p)
        added += 1
    # Oldest out first, so the wall turns over rather than freezing on the
    # first eighty pictures it ever saw.
    row["pool"] = row["pool"][-POOL_MAX:]
    row["at"] = now
    _write(row)
    return {"ok": True, "added": added, "pool": len(row["pool"]),
            "trouble": trouble}


def stale(now: float | None = None) -> bool:
    """Whether the pool is due a refill. Asked by the ambient clock, which is
    the only thing allowed to do anything about it."""
    return (now or time.time()) - float(_read().get("at") or 0) > REFRESH_S


def pool(now: float | None = None) -> list[dict]:
    """Every picture the deck may show. Reads the file and nothing else.

    This used to refill itself when it found the pool stale, which broke the
    promise at the top of this file inside an hour of making it: `pick` is
    called while the deck is being painted, so a stale pool put two HTTP
    round trips on the path that draws the screen. The suite caught it as a
    latency budget and as itself taking twice as long to run. Refilling
    belongs to the ambient clock, in the background, where nothing waits.
    """
    return _read()["pool"]


def pick(seed: int, now: float | None = None) -> dict | None:
    """One picture, chosen by a seed the page and the brain both know.

    Seeded rather than random, because the deck asks for this on every
    repaint and the room's own description of what is on screen has to name
    the same picture the television is showing.
    """
    got = pool(now)
    if not got:
        return None
    return got[seed % len(got)]


# --- One picture per room, on the phone and the TV ---------------------------
# Chris, 2026-10-01: the phone remote should "match the theme that's gonna be
# on the page of the TV", with "synchronized wallpapers for both". The phone
# shows the room's picture behind its glass. The living room TV shows the same
# one when its screensaver runs, because it reads the same pool through the
# P3's helper (livingroom/bridge/lights_bridge.py). The bedroom TV has no
# wallpaper yet, so there only the phone changes.

CHOICES_FILE = config.APP_DIR / "var" / "room_wallpapers.json"
SOURCES = ("bing", "wallhaven")
GALLERY_MAX = 32          # per source; the living room helper sends the same 32
_choices_lock = threading.Lock()


def wallpaper_id(src: str) -> str:
    """The id the living room TV knows a picture by. Same rule as the P3's
    helper, so an id read off the TV's status finds its picture here."""
    return hashlib.sha256(src.encode()).hexdigest()[:16]


def _sizes(row: dict) -> dict | None:
    """The three sizes the phone wants, or None for an address we refuse.

    A Bing address names its size at the end, so the phone gets the tall
    1080x1920 cut (about 300 KB) instead of the 4K one. Wallhaven has one big
    file and two small previews on its own preview host."""
    src = str(row.get("src") or "")
    url = urllib.parse.urlsplit(src)
    host = {"bing": "www.bing.com", "wallhaven": "w.wallhaven.cc"}.get(row.get("from"))
    # The P3's helper refuses exactly these, so both lists keep one order.
    if (url.scheme != "https" or url.hostname != host or url.username
            or url.password or url.port or len(src) > 2048):
        return None
    if host == "www.bing.com":
        tall = src[:-len("_UHD.jpg")] + "_1080x1920.jpg" if src.endswith("_UHD.jpg") else src
        thumb = tall + ("&" if "?" in tall else "?") + "w=240&h=426&c=7"
        return {"phone": tall, "thumb": thumb, "sample": thumb}
    name = url.path.rsplit("/", 1)[-1]
    code = name[len("wallhaven-"):].split(".", 1)[0] if name.startswith("wallhaven-") else ""
    if len(code) < 2 or not code.isalnum():
        return {"phone": src, "thumb": src, "sample": src}
    return {"phone": src,
            "thumb": f"https://th.wallhaven.cc/lg/{code[:2]}/{code}.jpg",
            "sample": f"https://th.wallhaven.cc/small/{code[:2]}/{code}.jpg"}


def gallery() -> list[dict]:
    """The pictures a room may wear, in the living room TV's own order.

    Bing first, then Wallhaven, each newest first, 32 of each. The TV picks
    its "every 3 minutes" picture by position in this same list, so the
    phone can work out which one the TV shows without asking it."""
    rows = pool()
    out: list[dict] = []
    for source in SOURCES:
        picked = [p for p in rows if isinstance(p, dict) and p.get("from") == source]
        for row in picked[-GALLERY_MAX:][::-1]:
            sizes = _sizes(row)
            if not sizes:
                continue
            src = str(row["src"])
            out.append({"id": wallpaper_id(src), "src": src, "from": source,
                        "title": str(row.get("title") or "")[:120],
                        "credit": str(row.get("credit") or "")[:200], **sizes})
    return out


def _room_key(room: str | None) -> str:
    where = config.resolve_room(room)
    if where not in (config.DEFAULT_ROOM, config.LIVING_ROOM):
        raise ValueError("Pick the bedroom or the living room.")
    return where


def chosen() -> dict:
    """Each room's picture as last picked: {room: {id, source, rotate, at}}.
    A room nobody picked for yet shows the newest Bing photo."""
    try:
        row = json.loads(CHOICES_FILE.read_text())
    except (OSError, ValueError):
        row = {}
    out = {}
    for room in (config.DEFAULT_ROOM, config.LIVING_ROOM):
        got = row.get(room) if isinstance(row.get(room), dict) else {}
        source = got.get("source") if got.get("source") in SOURCES else "bing"
        out[room] = {"id": got.get("id") if isinstance(got.get("id"), str) else None,
                     "source": source, "rotate": bool(got.get("rotate")),
                     "at": float(got.get("at") or 0)}
    return out


def choose(room: str | None, wallpaper: str | None = None,
           source: str | None = None, rotate: bool | None = None) -> dict:
    """Pin one picture to a room, or let it change every 3 minutes.

    Only an id from the gallery is taken, never an address, so the phone
    cannot put an arbitrary picture in front of anyone."""
    where = _room_key(room)
    with _choices_lock:
        try:
            row = json.loads(CHOICES_FILE.read_text())
            if not isinstance(row, dict):
                row = {}
        except (OSError, ValueError):
            row = {}
        mine = chosen()[where]
        if wallpaper is not None:
            match = next((w for w in gallery() if w["id"] == wallpaper), None)
            if not match:
                raise ValueError("That picture is not in the gallery any more.")
            mine.update(id=match["id"], source=match["from"], rotate=False)
        if source is not None:
            if source not in SOURCES:
                raise ValueError("Pick Bing photos or curated art.")
            mine["source"] = source
        if rotate is not None:
            mine["rotate"] = bool(rotate)
        mine["at"] = time.time()
        row[where] = mine
        CHOICES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CHOICES_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(row))
        tmp.replace(CHOICES_FILE)
    return {"ok": True, "room": where, **mine}


def screensaver(room: str | None) -> dict | None:
    """The photo scene of a room's screensaver, as the phone chose it, so the
    TV follows the phone (web/remote.html, Settings, Wallpaper).

    None until somebody picks: the screensaver keeps its own list and lets
    its scenes take turns. After a pick: {"photos": [...], "pick": {...}} for
    tvos/standby.js, whose `show(pick)` keeps the photo scene up.

    The rule is the phone's own (currentWall in web/remote.js), so both show
    the same picture. With "Change every 3 minutes" on, the photos are the
    collection in the phone's order, and both take the picture at
    now // 3 minutes, counted round the list. With it off, `pick.photo`
    holds one up: the picked one, or else the collection's newest."""
    mine = chosen()[_room_key(room)]
    if not mine["at"]:
        return None
    rows = gallery()
    if not rows:
        return None
    hit = None if mine["rotate"] else next((w for w in rows if w["id"] == mine["id"]), None)
    source = hit["from"] if hit else mine["source"]
    kind = [w for w in rows if w["from"] == source]
    photos = [{"id": w["id"], "src": w["src"], "title": w["title"],
               "credit": w["credit"], "from": w["from"]} for w in (kind or rows)]
    if mine["rotate"] and kind:
        return {"photos": photos, "pick": {"scene": "photos"}}
    held = hit or (kind or rows)[0]
    return {"photos": photos, "pick": {"scene": "photos", "photo": held["src"]}}
