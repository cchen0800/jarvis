"""His Spotify library on the phone remote.

Chris, 2026-12-03: "make the spotify app on the remote actually like the
mobile spotify app so i can choose songs from my phone and it is organized
just like how it is on my phone by song artist album etc".

The TV plays Spotify's own website. This module reads his library from
Spotify's Web API (playlists, saved albums, liked songs) for the phone to
list, and a tap plays the pick on the TV's own Spotify page: that page is a
Spotify player like any speaker, and the Web API can start a song on it.

- **Artists are worked out, not read.** The list of artists he follows needs
  a permission the saved sign-in does not have (`user-follow-read`). So an
  artist here is anyone with a liked song or a saved album. `following()`
  reads the real list once a new sign-in grants it.
- **The liked songs are kept on disk.** Reading 1,300 of them is 26 requests.
  The copy is served at once and read again behind the answer when it is
  older than ten minutes.
- **Spotify gives at most 10 rows** for a search and for an artist's albums.
- **Liked Songs is not a thing the Web API can play by name**
  (`spotify.play_liked`). A tap on a liked song sends that song and the
  hundred after it, in the order the phone showed them.
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, devmode, spotify

CACHE = config.APP_DIR / "var" / ("spotify_library.dev.json" if devmode.ACTIVE else "spotify_library.json")
FRESH_S = 600
PAGE = 100
# How many songs go to the player with one tap on a list that has no
# address of its own (Liked Songs, an artist's liked songs).
RUN = 100
# The TV's Spotify page, as Spotify names it in the list of players. The
# bedroom TV app is WebKit, the living room PC is Chrome.
PLAYERS = {
    "bedroom": (config.ENV.get("SPOTIFY_PLAYER_BEDROOM") or "Web Player (Safari)").strip(),
    "living": (config.ENV.get("SPOTIFY_PLAYER_LIVING") or "Web Player (Chrome)").strip(),
}
# A page that just opened takes a few seconds to show up as a player.
PLAYER_WAIT_S = 12.0
SORTS = ("added", "title", "artist", "album")

_lock = threading.Lock()
_refreshing = False
_memory: dict | None = None


# ------------------------------------------------------------ rows
def _art(images, want: int = 300) -> str:
    """The picture nearest `want` pixels wide. Spotify lists them largest
    first, and a playlist's mosaic has no sizes at all."""
    pics = [i for i in (images or []) if i and i.get("url")]
    if not pics:
        return ""
    sized = [i for i in pics if i.get("width")]
    if not sized:
        return pics[0]["url"]
    return min(sized, key=lambda i: abs(i["width"] - want))["url"]


def _names(artists) -> str:
    return ", ".join(a.get("name") or "" for a in artists or [] if a)


def _track(t: dict, added: str = "", album: dict | None = None) -> dict | None:
    if not t or not str(t.get("uri") or "").startswith("spotify:track:") or t.get("is_local"):
        return None
    album = t.get("album") or album or {}
    return {"uri": t["uri"], "name": t.get("name") or "", "artist": _names(t.get("artists")),
            "artists": [{"name": a.get("name") or "", "uri": a.get("uri") or ""}
                        for a in t.get("artists") or [] if a and a.get("uri")],
            "album": album.get("name") or "", "album_uri": album.get("uri") or "",
            "art": _art(album.get("images"), 64), "ms": int(t.get("duration_ms") or 0),
            "added": added, "explicit": bool(t.get("explicit")),
            "playable": t.get("is_playable") is not False}


def _album(a: dict, added: str = "") -> dict | None:
    if not a or not a.get("uri"):
        return None
    return {"uri": a["uri"], "name": a.get("name") or "", "artist": _names(a.get("artists")),
            "artists": [{"name": x.get("name") or "", "uri": x.get("uri") or ""}
                        for x in a.get("artists") or [] if x and x.get("uri")],
            "art": _art(a.get("images")), "year": str(a.get("release_date") or "")[:4],
            "tracks": a.get("total_tracks"), "kind": a.get("album_type") or "album", "added": added}


def _playlist(p: dict) -> dict | None:
    if not p or not p.get("uri"):
        return None
    return {"uri": p["uri"], "name": p.get("name") or "",
            "owner": (p.get("owner") or {}).get("display_name") or "",
            "art": _art(p.get("images")),
            "tracks": (p.get("items") or p.get("tracks") or {}).get("total")}


def _artist(a: dict) -> dict | None:
    if not a or not a.get("uri"):
        return None
    return {"uri": a["uri"], "name": a.get("name") or "", "art": _art(a.get("images"))}


def _pages(path: str, limit: int = 50, query: dict | None = None) -> list[dict]:
    """Every row of a list. The first page says how many there are, and the
    rest are read four at a time."""
    q = dict(query or {})
    first = spotify._call("GET", path, query={**q, "limit": limit, "offset": 0})
    rows = list(first.get("items") or [])
    total = int(first.get("total") or len(rows))
    offsets = list(range(limit, total, limit))
    if offsets:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for page in pool.map(lambda o: spotify._call(
                    "GET", path, query={**q, "limit": limit, "offset": o}), offsets):
                rows.extend(page.get("items") or [])
    return rows


def following() -> list[dict] | None:
    """The artists he follows, or None when the sign-in may not read them."""
    out, after = [], None
    try:
        while True:
            q = {"type": "artist", "limit": 50}
            if after:
                q["after"] = after
            page = (spotify._call("GET", "/me/following", query=q).get("artists") or {})
            rows = page.get("items") or []
            out.extend(a for a in map(_artist, rows) if a)
            after = (page.get("cursors") or {}).get("after")
            if not after or not rows:
                return out
    except RuntimeError:
        return None


# ------------------------------------------------------------ the library
def _read() -> dict:
    playlists = [p for p in map(_playlist, _pages("/me/playlists")) if p]
    albums = [a for a in (_album(r.get("album"), r.get("added_at") or "")
                          for r in _pages("/me/albums")) if a]
    liked = [t for t in (_track(r.get("track"), r.get("added_at") or "")
                         for r in _pages("/me/tracks")) if t]
    return {"at": time.time(), "playlists": playlists, "albums": albums, "liked": liked,
            "following": following()}


def _fake() -> dict:
    """A small library for the dev profile, so the phone page can be pressed
    with no Spotify behind it."""
    people = ["Frank Ocean", "Radiohead", "Mac DeMarco", "Khruangbin", "Tame Impala", "Men I Trust"]
    records = [("Blonde", 0, "2016"), ("In Rainbows", 1, "2007"), ("Salad Days", 2, "2014"),
               ("Con Todo El Mundo", 3, "2018"), ("Currents", 4, "2015"), ("Oncle Jazz", 5, "2019")]
    words = ["Ivy", "Nights", "Pink + White", "Nude", "Reckoner", "Weird Fishes", "Chamber of Reflection",
             "Salad Days", "Maria También", "Evan Finds the Third Room", "Let It Happen", "Eventually",
             "Show Me How", "Tailwhip", "Numb", "Seven", "Brother", "August 10"]
    artist = lambda i: {"name": people[i], "uri": f"spotify:artist:dev{i}"}
    albums = [{"uri": f"spotify:album:dev{i}", "name": name, "artist": people[who], "artists": [artist(who)],
               "art": "", "year": year, "tracks": 3, "kind": "album", "added": f"2026-0{i + 1}-01T00:00:00Z"}
              for i, (name, who, year) in enumerate(records)]
    liked = []
    for i, name in enumerate(words):
        who = i // 3
        liked.append({"uri": f"spotify:track:dev{i}", "name": name, "artist": people[who],
                      "artists": [artist(who)], "album": records[who][0],
                      "album_uri": f"spotify:album:dev{who}", "art": "", "ms": 180000 + i * 7000,
                      "added": f"2026-11-{28 - i:02d}T00:00:00Z", "explicit": i % 5 == 0, "playable": True})
    playlists = [{"uri": p["uri"], "name": p["name"], "owner": "Chris Chen", "art": "", "tracks": p["tracks"]}
                 for p in devmode.FAKE_PLAYLISTS if ":playlist:" in p["uri"]]
    playlists += [{"uri": f"spotify:playlist:dev{i}", "name": n, "owner": o, "art": "", "tracks": 40 + i}
                  for i, (n, o) in enumerate([("Latin jazz mornings", "Chris Chen"), ("Daily Mix 1", "Spotify"),
                                              ("Discover Weekly", "Spotify"), ("bassanova", "Chris Chen")], 3)]
    return {"at": time.time(), "playlists": playlists, "albums": albums, "liked": liked, "following": None}


def _save(data: dict) -> None:
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=CACHE.parent, delete=False) as f:
            json.dump(data, f)
            tmp = Path(f.name)
        tmp.replace(CACHE)
    except OSError:
        pass  # A disk that cannot be written must not hide the library.


def _refresh() -> dict:
    global _memory, _refreshing
    try:
        data = _read()
        with _lock:
            _memory = data
        _save(data)
        return data
    finally:
        _refreshing = False


def _data(fresh: bool = False) -> dict:
    """The kept copy at once. Older than ten minutes, it is read again behind
    the answer, so the next look has it. Only the first read ever waits."""
    global _memory, _refreshing
    if devmode.faking("music"):
        with _lock:
            if _memory is None:
                _memory = _fake()
            return _memory
    with _lock:
        data = _memory
    if data is None:
        try:
            data = json.loads(CACHE.read_text())
            if not isinstance(data.get("liked"), list):
                data = None
        except (OSError, ValueError, AttributeError):
            data = None
        with _lock:
            _memory = data
    if data is None or fresh:
        return _refresh()
    if time.time() - float(data.get("at") or 0) > FRESH_S:
        with _lock:
            start, _refreshing = not _refreshing, True
        if start:
            threading.Thread(target=_refresh, daemon=True, name="spotify-library").start()
    return data


def _artists(data: dict) -> list[dict]:
    """Everyone with a liked song or a saved album, most liked songs first.
    An artist he follows is in the list even with neither."""
    seen: dict[str, dict] = {}

    def row(a: dict) -> dict:
        return seen.setdefault(a["uri"], {"uri": a["uri"], "name": a["name"], "art": "",
                                          "songs": 0, "albums": 0, "followed": False})
    for t in data["liked"]:
        for a in t["artists"]:
            r = row(a)
            r["songs"] += 1
            r["art"] = r["art"] or t["art"]
    for al in data["albums"]:
        for a in al["artists"]:
            r = row(a)
            r["albums"] += 1
            r["art"] = al["art"] or r["art"]
    for a in data.get("following") or []:
        r = row(a)
        r["followed"] = True
        r["art"] = a.get("art") or r["art"]
    return sorted(seen.values(), key=lambda r: (-r["songs"], -r["albums"], r["name"].lower()))


def library(fresh: bool = False) -> dict:
    data = _data(fresh)
    return {"ok": True, "at": data["at"], "playlists": data["playlists"], "albums": data["albums"],
            "artists": _artists(data), "liked": len(data["liked"]),
            "follows": data.get("following") is not None}


# ------------------------------------------------------------ one list
def _sorted_liked(data: dict, sort: str) -> list[dict]:
    rows = data["liked"]
    low = lambda s: str(s or "").lower()
    if sort == "title":
        return sorted(rows, key=lambda t: low(t["name"]))
    if sort == "artist":
        return sorted(rows, key=lambda t: (low(t["artist"]), low(t["album"]), low(t["name"])))
    if sort == "album":
        return sorted(rows, key=lambda t: (low(t["album"]), low(t["artist"])))
    return rows  # Spotify's own order: the newest like first.


def _kind(uri: str) -> tuple[str, str]:
    parts = str(uri or "").split(":")
    if uri == "liked":
        return "liked", ""
    if len(parts) == 3 and parts[0] == "spotify" and parts[1] in ("playlist", "album", "artist") \
            and parts[2].isalnum():
        return parts[1], parts[2]
    raise ValueError("That is not a playlist, an album or an artist.")


def tracks(uri: str, offset: int = 0, sort: str = "added") -> dict:
    """The songs of one list: "liked", a playlist, an album, or an artist
    (his liked songs by that artist, and that artist's records)."""
    kind, ident = _kind(uri)
    offset = max(0, int(offset or 0))
    sort = sort if sort in SORTS else "added"
    data = _data()
    if kind == "liked":
        rows = _sorted_liked(data, sort)
        return {"ok": True, "kind": kind, "tracks": rows[offset:offset + PAGE], "total": len(rows),
                "next": offset + PAGE if offset + PAGE < len(rows) else None}
    if kind == "artist":
        mine = [t for t in data["liked"] if any(a["uri"] == uri for a in t["artists"])]
        saved = [a for a in data["albums"] if any(x["uri"] == uri for x in a["artists"])]
        more, art, name = [], "", ""
        if not devmode.faking("music"):
            try:
                rows = spotify._call("GET", f"/artists/{ident}/albums", query={
                    "limit": 10, "include_groups": "album,single"}).get("items") or []
                have = {a["uri"] for a in saved}
                more = [a for a in map(_album, rows) if a and a["uri"] not in have]
                who = spotify._call("GET", f"/artists/{ident}")
                art, name = _art(who.get("images")), who.get("name") or ""
            except RuntimeError:
                pass  # His own songs and records still show.
        return {"ok": True, "kind": kind, "tracks": mine, "total": len(mine), "next": None,
                "saved": saved, "albums": more, "art": art, "name": name}
    if devmode.faking("music"):
        rows = [t for t in data["liked"] if kind == "playlist" or t["album_uri"] == uri]
        return {"ok": True, "kind": kind, "tracks": rows, "total": len(rows), "next": None}
    if kind == "playlist":
        page = spotify._call("GET", f"/playlists/{ident}/items", query={"limit": 50, "offset": offset})
        rows = [_track(r.get("item") or r.get("track") or {}, r.get("added_at") or "")
                for r in page.get("items") or []]
    else:
        page = spotify._call("GET", f"/albums/{ident}/tracks", query={"limit": 50, "offset": offset})
        rows = [_track(r) for r in page.get("items") or []]
    got = len(page.get("items") or [])
    total = int(page.get("total") or got)
    return {"ok": True, "kind": kind, "tracks": [t for t in rows if t], "total": total,
            "next": offset + got if got and offset + got < total else None}


def search(words: str) -> dict:
    """Spotify's own search: songs, artists, albums and playlists."""
    words = " ".join(str(words or "").split())[:120]
    if not words:
        raise ValueError("Type something to search for.")
    if devmode.faking("music"):
        data, low = _data(), words.lower()
        hit = lambda r: low in (r["name"] + " " + r.get("artist", "")).lower()
        return {"ok": True, "tracks": [t for t in data["liked"] if hit(t)],
                "artists": [a for a in _artists(data) if hit(a)],
                "albums": [a for a in data["albums"] if hit(a)],
                "playlists": [p for p in data["playlists"] if hit(p)]}
    found = spotify._call("GET", "/search", query={
        "q": words, "type": "track,artist,album,playlist", "limit": 10})
    rows = lambda key, make: [r for r in map(make, (found.get(key) or {}).get("items") or []) if r]
    return {"ok": True, "tracks": rows("tracks", _track), "artists": rows("artists", _artist),
            "albums": rows("albums", _album), "playlists": rows("playlists", _playlist)}


# ------------------------------------------------------------ playing
def player(room: str, wait: float = PLAYER_WAIT_S) -> dict:
    """The TV's own Spotify page in this room, as a Spotify player. It waits
    for a page that just opened. No page signed in to his account: an error
    that says so."""
    want = PLAYERS.get(room)
    if not want:
        raise ValueError("Name a room.")
    until = time.time() + max(0.0, wait)
    seen: list[dict] = []
    while True:
        seen = spotify.devices()
        exact = [d for d in seen if d["name"].strip().lower() == want.lower()]
        if exact:
            return exact[0]
        if time.time() >= until:
            break
        time.sleep(1.0)
    names = ", ".join(d["name"] for d in seen) or "none"
    raise RuntimeError("Spotify on this TV is not ready. Open Spotify on the TV and sign in. "
                       f"(Players Spotify sees: {names}.)")


def play(room: str, uri: str = "", track: str = "", shuffle: bool | None = None,
         sort: str = "added", wait: float = PLAYER_WAIT_S) -> dict:
    """Play a pick on the TV's Spotify page.

    `uri` is the list: "liked", a playlist, an album or an artist. `track` is
    the song tapped in it, and the list goes on from there. A song with no
    list (a search result) plays alone."""
    track = str(track or "")
    if room not in PLAYERS:
        raise ValueError("Name a room.")
    if track and not track.startswith("spotify:track:"):
        raise ValueError("That is not a song.")
    kind, _ = _kind(uri) if uri else ("", "")
    if not uri and not track:
        raise ValueError("Pick something to play.")
    spotify.claim("play")
    if devmode.faking("music"):
        name = track or uri
        for t in _data()["liked"]:
            if t["uri"] == track:
                name = t["name"]
        return {**devmode.spotify_play(name, kind or "track"), "shuffle": bool(shuffle)}
    dev = player(room, wait)
    q = {"device_id": dev["id"]}
    if kind in ("playlist", "album"):
        body: dict = {"context_uri": uri}
        if track:
            body["offset"] = {"uri": track}
    elif kind == "artist" and not track:
        body = {"context_uri": uri}
    elif kind in ("liked", "artist"):
        data = _data()
        rows = _sorted_liked(data, sort if sort in SORTS else "added") if kind == "liked" else \
            [t for t in data["liked"] if any(a["uri"] == uri for a in t["artists"])]
        uris = [t["uri"] for t in rows if t["playable"]]
        if not uris:
            raise RuntimeError("There are no songs in that list.")
        if shuffle and not track:
            import random
            random.shuffle(uris)
        at = uris.index(track) if track in uris else 0
        body = {"uris": uris[at:at + RUN]}
    else:
        body = {"uris": [track]}
    if shuffle is not None and "context_uri" in body:
        # Before the play, so a shuffled list starts on a song of its own
        # choice. It fails on a player with nothing on it yet: then after.
        try:
            spotify._call("PUT", "/me/player/shuffle", query={"state": str(bool(shuffle)).lower(), **q})
            shuffle = None
        except RuntimeError:
            pass
    spotify._call("PUT", "/me/player/play", body=body, query=q)
    if shuffle is not None:
        try:
            spotify._call("PUT", "/me/player/shuffle", query={
                "state": str(bool(shuffle) and "context_uri" in body).lower(), **q})
        except RuntimeError:
            pass
    return {"ok": True, "device": dev["name"], "queued": len(body.get("uris") or []) or None}
