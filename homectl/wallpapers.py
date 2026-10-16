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
import re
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

# What a room's screensaver may be (tvos/standby.js): the Smiski clips taking
# turns by the hour or one of them held, a drawn scene, the photo scene, or
# one of the fifty designed themes. Smiski until somebody picks (Chris,
# 2026-10-02).
THEMES_FILE = config.APP_DIR / "design" / "screensavers" / "themes.js"
THEME_ID = re.compile(r"^\d\d-[a-z0-9-]{1,56}$")
SAVERS = ("smiski", "smiski-day", "smiski-night", "smiski-dark", "flow", "aurora", "sky", "photos")
SAVER = "smiski"
_themes: dict = {"at": None, "rows": []}


def themes() -> list[dict]:
    """The themes as the phone lists them, newest first: [{id, name, group}].

    Read from the list the TV itself loads (themes.js sets window.THEMES),
    so the phone can never offer a theme the TV does not have. Chris,
    2026-10-06: newest first, so a new theme is not at the far end of fifty.
    A new theme goes at the end of themes.js, so the last row is the newest.
    Not the highest number: 51 to 63 came after 98 (2026-10-15), and he did
    not find them under twenty-eight older ones. tvos/standby.js steps
    through them in the same order."""
    try:
        at = THEMES_FILE.stat().st_mtime
        if _themes["at"] != at:
            text = THEMES_FILE.read_text()
            rows = json.loads(text[text.index("["):text.rindex("]") + 1])
            _themes.update(at=at, rows=[
                {"id": r["id"], "name": str(r.get("name") or r["id"])[:60],
                 "group": str(r.get("group") or "")[:40],
                 "pitch": str(r.get("pitch") or "")[:240]}
                for r in reversed(rows) if isinstance(r, dict) and THEME_ID.match(str(r.get("id") or ""))
                and r["id"] != "00-example"])
    except (OSError, ValueError):
        return []
    return list(_themes["rows"])


# --- Where a picture theme's words stand ---------------------------------------
# Chris, 2026-10-05: "i can choose where i want the time news etc". A theme
# made from a picture (design/screensavers/picture.js) takes a layout: a look,
# a way of moving, and one of nine places (or off) for each of the time, the
# date, the weather, the news and the song. The phone sends one for a theme,
# both TVs read it from here, and the theme's own comes back when it is
# cleared. "auto:2" is the second other layout picture.js chooses.
LAYOUTS_FILE = config.APP_DIR / "var" / "theme_layouts.json"
LAYOUT = re.compile(r"^(auto(:\d{1,2})?|(glass|poster|serif|fine|block),(rise|fade|wipe|zoom|type)"
                    r"(,(tl|tc|tr|ml|mc|mr|bl|bc|br|off)){5})$")
_layouts_lock = threading.Lock()


def layouts() -> dict:
    """{theme id: layout} for every theme whose layout the phone changed."""
    try:
        row = json.loads(LAYOUTS_FILE.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(row, dict):
        return {}
    return {k: v for k, v in row.items()
            if isinstance(k, str) and THEME_ID.match(k) and isinstance(v, str) and LAYOUT.match(v)}


def set_layout(theme, layout) -> dict:
    """Keep `layout` for a picture theme, or give the theme its own back
    (`layout` empty). Only a theme in the Pictures group takes one, and only
    text in the layout's own grammar is kept, because a TV page reads it."""
    if not any(t["id"] == theme and t["group"] == "Pictures" for t in themes()):
        raise ValueError("That theme has no layout to change.")
    if layout not in (None, "") and not (isinstance(layout, str) and LAYOUT.match(layout)):
        raise ValueError("That is not a layout.")
    with _layouts_lock:
        row = layouts()
        if layout:
            row[theme] = layout
        else:
            row.pop(theme, None)
        LAYOUTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = LAYOUTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(row))
        tmp.replace(LAYOUTS_FILE)
    return {"ok": True, "theme": theme, "layout": layout or "", "layouts": row}


# --- Favourite and deleted themes ---------------------------------------------
# Chris, 2026-10-09: "a page ... where I can favorite and delete themes I don't
# like". One list for both rooms and the phone. A favourite comes first, on
# the phone and in both TVs' Left and Right. A deleted theme leaves the
# phone's lists and the TVs' Left and Right, and can be brought back: its
# files stay in design/screensavers until somebody removes them from the
# repo (tools/theme_prune.py). A room that rests on a theme keeps it until
# another is picked.
PREFS_FILE = config.APP_DIR / "var" / "theme_prefs.json"
_prefs_lock = threading.Lock()


def theme_prefs() -> dict:
    """{"favorites": [ids], "deleted": [ids]}, each in the order marked."""
    try:
        row = json.loads(PREFS_FILE.read_text())
    except (OSError, ValueError):
        row = {}
    if not isinstance(row, dict):
        row = {}
    known = {t["id"] for t in themes()}
    keep = lambda v: list(dict.fromkeys(i for i in v if isinstance(i, str) and i in known)) \
        if isinstance(v, list) else []
    return {"favorites": keep(row.get("favorites")), "deleted": keep(row.get("deleted"))}


def set_theme_pref(theme, favorite=None, deleted=None) -> dict:
    """Mark a theme a favourite or not, deleted or back. Deleting takes it
    off the favourites, and a favourite is never deleted."""
    if not any(t["id"] == theme for t in themes()):
        raise ValueError("That theme is not on the TV.")
    if favorite is None and deleted is None:
        raise ValueError("Say favorite or deleted.")
    with _prefs_lock:
        row = theme_prefs()
        favs, gone = row["favorites"], row["deleted"]
        if favorite is not None:
            if favorite and theme not in favs:
                favs.append(theme)
            if favorite and theme in gone:
                gone.remove(theme)
            if not favorite and theme in favs:
                favs.remove(theme)
        if deleted is not None:
            if deleted and theme not in gone:
                gone.append(theme)
            if deleted and theme in favs:
                favs.remove(theme)
            if not deleted and theme in gone:
                gone.remove(theme)
        PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PREFS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(row))
        tmp.replace(PREFS_FILE)
    return {"ok": True, "theme": theme, "favorite": theme in favs, "deleted": theme in gone, "prefs": row}


def _saver(value) -> str | None:
    """`value` if it names a screensaver a TV has, else None."""
    if value in SAVERS:
        return value
    if isinstance(value, str) and any(t["id"] == value for t in themes()):
        return value
    return None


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
    """Each room's picture and screensaver as last picked:
    {room: {id, source, rotate, saver, at}}. A room nobody picked for yet
    shows the newest Bing photo, and its screensaver is Smiski."""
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
                     "saver": _saver(got.get("saver")) or SAVER,
                     "at": float(got.get("at") or 0)}
    return out


def choose(room: str | None, wallpaper: str | None = None,
           source: str | None = None, rotate: bool | None = None,
           saver: str | None = None) -> dict:
    """Pin one picture to a room, or let it change every 3 minutes, or pick
    its screensaver (`saver`: one of SAVERS, or a theme's id).

    Only an id from the gallery is taken, never an address, so the phone
    cannot put an arbitrary picture in front of anyone. A picture picked is
    a picture wanted on the TV, so it also makes the photo scene the
    screensaver."""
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
        if saver is not None:
            if not _saver(saver):
                raise ValueError("That screensaver is not on the TV.")
            mine["saver"] = saver
        elif wallpaper is not None or rotate is not None:
            mine["saver"] = "photos"
        mine["at"] = time.time()
        row[where] = mine
        CHOICES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CHOICES_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(row))
        tmp.replace(CHOICES_FILE)
    return {"ok": True, "room": where, **mine}


def screensaver(room: str | None) -> dict | None:
    """A room's screensaver as the phone chose it, so the TV follows the
    phone (web/remote.html, Settings, Wallpaper).

    None until somebody picks: the screensaver keeps its own list and starts
    on Smiski. After a pick: {"photos": [...], "pick": {...}} for
    tvos/standby.js, whose `show(pick)` keeps that scene up. `pick.scene` is
    the screensaver; `pick.photo` is the room's picture, which the photo
    scene holds up and the home screen wears behind its apps.

    The rule is the phone's own (currentWall in web/remote.js), so both show
    the same picture. With "Change every 3 minutes" on, the photos are the
    collection in the phone's order, and both take the picture at
    now // 3 minutes, counted round the list. With it off, `pick.photo`
    holds one up: the picked one, or else the collection's newest."""
    mine = chosen()[_room_key(room)]
    if not mine["at"]:
        return None
    rows = gallery()
    scene = mine["saver"]
    if not rows:
        return None if scene == "photos" else {"pick": {"scene": scene}}
    hit = None if mine["rotate"] else next((w for w in rows if w["id"] == mine["id"]), None)
    source = hit["from"] if hit else mine["source"]
    kind = [w for w in rows if w["from"] == source]
    photos = [{"id": w["id"], "src": w["src"], "title": w["title"],
               "credit": w["credit"], "from": w["from"]} for w in (kind or rows)]
    if mine["rotate"] and kind:
        return {"photos": photos, "pick": {"scene": scene}}
    held = hit or (kind or rows)[0]
    return {"photos": photos, "pick": {"scene": scene, "photo": held["src"]}}
