"""Spotify for Jarvis: real playback control via the Web API (PKCE).

One-time: `cli.py spotify-auth` starts a loopback listener on 127.0.0.1:8988,
prints the authorize URL (open it in a browser ON THE MINI), and stores tokens
in var/spotify_tokens.json. After that everything is programmatic. Playback
control needs Spotify Premium.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import re
import secrets
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import config, devmode

CLIENT_ID = config.ENV.get("SPOTIFY_CLIENT_ID", "")
REDIRECT = "http://127.0.0.1:8988/callback"
SCOPES = ("user-modify-playback-state user-read-playback-state "
          "user-read-currently-playing playlist-read-private "
          "playlist-read-collaborative user-library-read "
          # The artists he follows, for the phone's library (spotlib.py).
          # The sign-in saved before 2026-12-03 does not have it.
          "user-follow-read")
TOKENS = config.APP_DIR / "var" / "spotify_tokens.json"
API = "https://api.spotify.com/v1"
AUTH_TIMEOUT_S = 300


# ---------- auth ----------

def auth() -> dict:
    """Interactive one-time PKCE flow. Blocks until the browser calls back."""
    if not CLIENT_ID:
        raise RuntimeError("SPOTIFY_CLIENT_ID missing from .env")
    verifier = secrets.token_urlsafe(64)[:64]
    state = secrets.token_urlsafe(24)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID, "response_type": "code",
        "redirect_uri": REDIRECT, "scope": SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge,
        "state": state})
    print("OPEN THIS ON THE MINI:\n" + url, flush=True)

    got: dict = {}

    class CB(BaseHTTPRequestHandler):
        def log_message(self, *a):  # noqa: N802
            pass

        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            received_state = (q.get("state") or [""])[0]
            if received_state != state:
                got["error"] = "Spotify callback state did not match"
            elif q.get("error"):
                got["error"] = (q.get("error_description")
                                or q.get("error") or ["authorization failed"])[0]
            else:
                got["code"] = (q.get("code") or [""])[0]
            ok = bool(got.get("code"))
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            message = (b"<h2>Jarvis is connected to Spotify. Close this tab.</h2>"
                       if ok else
                       b"<h2>Spotify connection failed. Return to Terminal.</h2>")
            self.wfile.write(message)

    with HTTPServer(("127.0.0.1", 8988), CB) as httpd:
        httpd.timeout = AUTH_TIMEOUT_S
        httpd.handle_request()
    if got.get("error"):
        raise RuntimeError(got["error"])
    if not got.get("code"):
        raise RuntimeError("Spotify authorization timed out")
    tok = _token_request({
        "grant_type": "authorization_code", "code": got["code"],
        "redirect_uri": REDIRECT, "client_id": CLIENT_ID,
        "code_verifier": verifier})
    _save(tok)
    return {"ok": True, "scopes": tok.get("scope", "")}


def _token_request(fields: dict) -> dict:
    req = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise RuntimeError(f"Spotify authorization failed ({e.code}): {detail}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Spotify authorization is unreachable: {e.reason}")


def _save(tok: dict) -> None:
    old = {}
    if TOKENS.exists():
        old = json.loads(TOKENS.read_text())
    old.update(tok)
    old["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 60
    TOKENS.parent.mkdir(parents=True, exist_ok=True)
    # A unique temp file, not spotify_tokens.tmp. The fixed name is one file
    # shared by every thread, and the ear runs the duck, the tool and the
    # watcher's poll at once: two refreshes overlap, the first rename moves
    # the temp away, and the second dies on a file that is no longer there.
    # It showed up as "could not pause music: No such file or directory"
    # several times a day, and read like a missing token rather than a race.
    fd, tmp_name = tempfile.mkstemp(dir=str(TOKENS.parent), suffix=".tmp")
    tmp = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(old, fh)
        tmp.chmod(0o600)
        tmp.replace(TOKENS)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _access(force_refresh: bool = False) -> str:
    if not TOKENS.exists():
        raise RuntimeError("Spotify is not connected yet; run spotify auth")
    tok = json.loads(TOKENS.read_text())
    if force_refresh or time.time() >= tok.get("expires_at", 0):
        if not CLIENT_ID or not tok.get("refresh_token"):
            raise RuntimeError("Spotify login cannot be refreshed; run spotify auth")
        fresh = _token_request({
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"], "client_id": CLIENT_ID})
        _save(fresh)
        tok = json.loads(TOKENS.read_text())
    return tok["access_token"]


# ---------- api ----------

def _call(method: str, path: str, body: dict | None = None,
          query: dict | None = None) -> dict:
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    access = _access()
    for attempt in range(2):
        req = urllib.request.Request(
            url, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {access}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read().strip()
                if not raw:
                    return {}
                try:
                    return json.loads(raw)
                except ValueError:
                    # Player command endpoints can return a bare text tag.
                    return {"raw": raw.decode(errors="replace")[:200]}
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code == 401 and attempt == 0:
                access = _access(force_refresh=True)
                continue
            if e.code == 403 and "PREMIUM" in detail.upper():
                raise RuntimeError(
                    "Spotify says Premium is required for playback")
            if e.code == 404 and "NO_ACTIVE_DEVICE" in detail.upper():
                raise RuntimeError("No active Spotify device; open Spotify "
                                   "somewhere or name a device")
            if e.code == 429:
                retry = ((e.headers or {}).get("Retry-After") or "a few")
                raise RuntimeError(
                    f"Spotify is rate limited; try again in {retry} seconds")
            raise RuntimeError(f"Spotify API {e.code}: {detail}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"Spotify is unreachable: {e.reason}")
    raise RuntimeError("Spotify request failed after refreshing the login")


def devices() -> list[dict]:
    if devmode.faking("music"):
        return [{"id": "dev", "name": "sim speaker", "is_active": True}]
    return [{"name": d["name"], "id": d["id"], "active": d["is_active"],
             "type": d["type"], "volume": d.get("volume_percent")}
            for d in _call("GET", "/me/player/devices").get("devices", [])]


def _why_no_speaker(name: str) -> str:
    """Why nothing can play, in words Chris can act on.

    "No Spotify device matching 'mac chen de marco mini'" is true and tells
    him nothing: he never chose that name and cannot do anything about it.
    Spotify needs SOMETHING running to play on, the bedroom's something is
    librespot, and librespot has never been signed in. That sign-in is the
    only step here a person has to do, so it is the sentence to say.

    Found 2026-09-03. Every "play some music" for days ended in this error,
    ninety seconds after he asked, into a session that had already closed.
    """
    try:
        from . import airmusic
        if not airmusic.available():
            return ("The bedroom has no Spotify player: "
                    + ", ".join(airmusic.missing()) + " is not installed")
        if not airmusic.signed_in():
            return ("The bedroom's Spotify player is not signed in yet. "
                    "That one is yours to do, in a browser")
        return "The bedroom's Spotify player is not running"
    except Exception:
        return f"No Spotify device matching {name!r}"


def _device_id(name: str | None) -> str | None:
    devs = devices()
    if name:
        want = name.strip().lower()
        match = next((d for d in devs if d["name"].lower() == want), None)
        if match:
            return match["id"]
        matches = [d for d in devs if want in d["name"].lower()]
        if len(matches) == 1:
            return matches[0]["id"]
        if matches:
            names = ", ".join(d["name"] for d in matches)
            raise RuntimeError(
                f"Spotify device {name!r} is ambiguous; matches: {names}")
        available = ", ".join(d["name"] for d in devs) or "none"
        raise RuntimeError(f"{_why_no_speaker(name)}; available: {available}")
    if not devs:
        return None
    for d in devs:
        if d["active"]:
            return d["id"]
    return devs[0]["id"]


def music_device() -> str:
    """Which speaker a music request should land on.

    The room's own player (homectl/airmusic.py) puts music on the HomePod, so
    it is the first choice whenever Spotify can see it. It is a real Spotify
    Connect device, which means it can also be missing: librespot not signed
    in, the bridge not running, the HomePod off the network. Falling back to
    the configured device is better than refusing to play, because the old
    behaviour (music out of the TV) is still music.

    Returns "" for "whatever is active", which is what `play` already means
    by an empty device.
    """
    # One name, from the bridge itself, so the player and the chooser cannot
    # disagree about what the speaker is called. No separate on switch: if the
    # bridge is running its device is in the list, and if it is not, it isn't.
    try:
        from .airmusic import DEVICE_NAME as want
        want = (want or "").strip()
    except Exception:
        want = ""
    if want:
        try:
            names = [d["name"].strip().lower() for d in devices()]
        except Exception:
            names = []
        if want.lower() in names:
            return want
    return (config.ENV.get("SPOTIFY_DEVICE") or "").strip()


def my_playlists() -> list[dict]:
    if devmode.faking("music"):
        return [dict(p) for p in devmode.FAKE_PLAYLISTS]
    out, offset = [], 0
    while True:
        data = _call("GET", "/me/playlists",
                     query={"limit": 50, "offset": offset})
        items = data.get("items") or []
        for p in items:
            if not p:
                continue
            out.append({"name": p["name"], "uri": p["uri"],
                        "tracks": (p.get("items") or p.get("tracks") or {}).get("total"),
                        "description": p.get("description", "")})
        if not data.get("next") or not items:
            break
        offset += len(items)
    return out


def _claim_speaker(device: str = "") -> None:
    """Music and podcasts are the HomePod's job, so take the system output
    back from the TV before playing. A video may have claimed it; see
    homectl/audioout.py for the whole rule.

    Not when the room's own player is the speaker. homectl/airmusic.py sends
    librespot's samples to the HomePod over AirPlay itself and deliberately
    leaves the system output alone, so that conversation stays on HDMI where
    it can be interrupted: AirPlay buffers about two seconds and cannot be cut
    mid-word. Claiming the output here would drag Jarvis's voice onto the
    HomePod too, which is the exact arrangement that module exists to avoid.

    It is also the slow path. When AirPlay has dropped off CoreAudio's device
    list the only way back is driving the System Settings GUI, and that took
    ninety seconds on 2026-09-03 while Chris waited for music that was never
    going to play. Ninety seconds is longer than the conversation that asked
    for it, so the answer arrived after the socket had closed and he heard
    nothing at all.
    """
    try:
        from .airmusic import DEVICE_NAME as bridge
        if device and device.strip().lower() == (bridge or "").strip().lower():
            return
    except Exception:
        pass
    try:
        from . import audioout
        audioout.to_speaker()
    except Exception:
        pass


# Words that mean a mood rather than a title. Of 58 real music requests Chris
# made, two named an artist and none named a song: the rest are "some rap",
# "soft chill music", "some jazz". A mood wants a playlist, not one track.
_MOOD_WORDS = frozenset((
    "some", "any", "a", "bit", "of", "chill", "chilled", "relaxing", "soft",
    "calm", "mellow", "upbeat", "background", "music", "radio", "vibes",
    "playlist", "something", "songs", "tunes", "mix", "station"))


def _pick(found: dict, query: str) -> dict:
    """What to play, and somewhere for the player to go next.

    A track used to be played as {"uris": [one]}, a queue exactly one song
    long, and everything downstream broke on it silently. `next` returned ok
    and stopped the music, because there was nothing after it. `pause` then
    answered 403 "Restriction violated", because a stopped player cannot be
    paused, and Burse turned that into "Spotify's being weird, but I paused
    it anyway" with the song still up. Chris said "I don't like this music",
    heard "Skipped.", and got silence.

    So: a track is played inside its own album, with the album as the context
    and the track as the offset. Spotify keeps a real queue and every control
    that follows works. And when the words are a mood rather than a title, a
    playlist wins outright, because "play some jazz" is a request for an
    evening of it and not for one song called Jazz.
    """
    def items(kind):
        return (found.get(kind + "s") or {}).get("items") or []

    words = {w for w in re.sub(r"[^a-z0-9 ]", " ", query.lower()).split()}
    mood = bool(words & _MOOD_WORDS) or len(words) <= 1
    order = (("playlist", "artist", "album", "track") if mood
             else ("track", "album", "playlist", "artist"))

    for kind in order:
        picked = [i for i in items(kind) if i and i.get("uri")]
        if not picked:
            continue
        first = picked[0]
        if kind != "track":
            return {"context_uri": first["uri"]}
        album = (first.get("album") or {}).get("uri")
        if album:
            return {"context_uri": album, "offset": {"uri": first["uri"]}}
        # A track with no album at all. Queue the rest of the search behind it
        # rather than handing the player a dead end.
        return {"uris": [i["uri"] for i in picked]}
    return {}


def play(query: str = "", playlist: str = "", device: str = "",
         claim_it: bool = True) -> dict:
    """Play a playlist by name, or search-and-play anything, or just resume."""
    if claim_it:
        claim("play")
    if devmode.faking("music"):
        return devmode.spotify_play(playlist or query or "",
                                    "playlist" if playlist else "search")
    # The device first. It is the step that fails, and it fails in a tenth of
    # a second, so it has to come before anything slow: on 2026-09-03 every
    # "play some music" spent ninety seconds claiming a speaker and THEN said
    # there was no player to play on, by which time the conversation was over
    # and Chris had been told nothing.
    dev = _device_id(device or None)
    _claim_speaker(device)
    q: dict = {"device_id": dev} if dev else {}
    body: dict = {}

    if playlist:
        want = playlist.strip().lower()
        if want in ("liked songs", "my liked songs", "likes", "liked",
                    "my likes", "favorites", "my favorites"):
            return play_liked(device=device)
        else:
            playlists = my_playlists()
            match = next(
                (p for p in playlists if p["name"].lower() == want), None)
            if match:
                matches = [match]
            else:
                matches = [
                    p for p in playlists if want in p["name"].lower()]
            if not matches:
                raise RuntimeError(f"No playlist matching {playlist!r}")
            if len(matches) > 1:
                names = ", ".join(p["name"] for p in matches[:5])
                raise RuntimeError(
                    f"Playlist {playlist!r} is ambiguous; matches: {names}")
            match = matches[0]
            body = {"context_uri": match["uri"]}
    elif query:
        found = _call("GET", "/search", query={
            "q": query, "type": "track,album,playlist,artist", "limit": 5})
        body = _pick(found, query)
        if not body:
            raise RuntimeError(f"Nothing found for {query!r}")

    _call("PUT", "/me/player/play", body=body or None, query=q)
    return {"ok": True, "playing": playlist or query or "resumed",
            "device": dev or "active"}


def play_show(query: str, device: str = "") -> dict:
    """Find a podcast and play it. A show match wins (Spotify resumes shows
    where Chris left off); a lone episode match plays that episode."""
    if devmode.faking("music"):
        return devmode.spotify_play(query, "podcast")
    if not query.strip():
        raise ValueError("Say which podcast.")
    dev = _device_id(device or None)       # fails fast; see play()
    _claim_speaker(device)
    q: dict = {"device_id": dev} if dev else {}
    found = _call("GET", "/search", query={
        "q": query, "type": "show,episode", "limit": 3})
    shows = (found.get("shows") or {}).get("items") or []
    episodes = (found.get("episodes") or {}).get("items") or []
    shows = [x for x in shows if x]
    episodes = [x for x in episodes if x]
    if shows:
        body = {"context_uri": shows[0]["uri"]}
        name = shows[0]["name"]
    elif episodes:
        body = {"uris": [episodes[0]["uri"]]}
        name = episodes[0]["name"]
    else:
        raise RuntimeError(f"No podcast found for {query!r}")
    _call("PUT", "/me/player/play", body=body, query=q)
    return {"ok": True, "playing": name, "kind": "podcast",
            "device": dev or "active"}


def find_playlists(query: str, limit: int = 10) -> list[dict]:
    """Spotify's playlists for a search, best first: {name, uri, owner}."""
    if devmode.faking("music"):
        return [{"name": f"{query.title()} {n}", "uri": f"spotify:playlist:dev{n}",
                 "owner": "dev"} for n in range(1, 4)]
    found = _call("GET", "/search", query={
        "q": query, "type": "playlist", "limit": limit})
    items = [x for x in ((found.get("playlists") or {}).get("items") or []) if x]
    return [{"name": x.get("name") or "", "uri": x["uri"],
             "owner": (x.get("owner") or {}).get("display_name") or ""}
            for x in items if x.get("uri")]


def play_uri(uri: str, device: str = "", name: str = "") -> dict:
    """Play one playlist or album by its Spotify address, on one speaker
    (the wake up's music, homectl/wake.py)."""
    claim("play")
    if devmode.faking("music"):
        return devmode.spotify_play(name or uri, "playlist")
    dev = _device_id(device or None)       # fails fast; see play()
    _claim_speaker(device)
    _call("PUT", "/me/player/play", body={"context_uri": uri},
          query={"device_id": dev} if dev else {})
    return {"ok": True, "playing": name or uri, "device": dev or "active"}


def play_liked(device: str = "") -> dict:
    """Play Liked Songs.

    Spotify documents spotify:collection:tracks, but the Web API will not
    resolve it as a playback context: the request succeeds and nothing plays,
    which is exactly what Chris saw. The saved tracks have to be read and sent
    as an explicit URI list instead. A random window plus a shuffle means
    "play my liked songs" does not open on the same track every time.
    """
    import random
    if devmode.faking("music"):
        return devmode.spotify_play("Liked Songs", "liked")
    dev = _device_id(device or None)       # fails fast; see play()
    _claim_speaker(device)
    q: dict = {"device_id": dev} if dev else {}
    total = _call("GET", "/me/tracks", query={"limit": 1}).get("total", 0)
    if not total:
        raise RuntimeError("You have no liked songs saved")
    window = min(50, total)
    start = random.randint(0, max(0, total - window))
    items = _call("GET", "/me/tracks",
                  query={"limit": window, "offset": start}).get("items", [])
    uris = [i["track"]["uri"] for i in items
            if i.get("track") and i["track"].get("uri")]
    if not uris:
        raise RuntimeError("Could not read your liked songs")
    random.shuffle(uris)
    _call("PUT", "/me/player/play", body={"uris": uris}, query=q)
    # Shuffle only sticks once something is playing, so it goes after.
    try:
        _call("PUT", "/me/player/shuffle", query={"state": "true", **q})
    except Exception:
        pass
    return {"ok": True, "playing": "your liked songs", "shuffled": True,
            "queued": len(uris), "of": total, "device": dev or "active"}


def claim(action: str) -> None:
    """Record that a person asked for this, not that the machinery did it.

    A conversation pauses the music on its way in and plays it again on its
    way out, and for a while that resume fired even when the thing Chris said
    during the conversation was "pause the music". Seven seconds of quiet,
    then the song came back.

    Stamping is the DEFAULT on every command in this module, and the ducking
    inside `ears.py` is the one caller that passes claim=False. It is that way
    round on purpose: the first version stamped inside `server._music_action`
    instead, and `live.Tools._music` calls this module directly without ever
    touching the server, so the bedroom kept the old behaviour and the fix
    passed its tests while the room ignored it. The same duplication had cost
    a day on the lights that morning. A rule that lives at one boundary is a
    rule two boundaries can miss.
    """
    config.update_state(music_asked=action, music_asked_at=time.time())


def asked_at() -> float:
    """When a person last told the music what to do."""
    return float(config.read_state().get("music_asked_at") or 0.0)


def pause(claim_it: bool = True) -> dict:
    """Stop the music, and treat already-stopped as stopped.

    Spotify answers a pause on a player that is not playing with 403 "Player
    command failed: Restriction violated". That is not a fault, it is the
    thing Chris asked for having already happened, and passing it up the
    stack made Burse apologise for a room that was already quiet.
    """
    if claim_it:
        claim("pause")
    if devmode.faking("music"):
        return {"ok": True, **devmode.music(playing=False)}
    try:
        _call("PUT", "/me/player/pause")
    except RuntimeError as e:
        if "403" not in str(e) or current().get("playing"):
            raise
        # Quiet already, so the thing he asked for has happened. The first
        # version said so in an "already" field and Burse read it out: "Paus-
        # oh. Wait. It was already paused." From the bed the music HAD been
        # playing a second earlier; the session's own duck stopped it. Any
        # key in a tool result can end up spoken, so a result carries only
        # what Chris would want said.
        pass
    return {"ok": True, "paused": True}


def skip(back: bool = False, claim_it: bool = True) -> dict:
    """Next track, and check one actually started.

    A skip at the end of the queue returns 204 like any other, and leaves the
    room silent. Reporting ok for that is how "Skipped." came to mean "the
    music stopped and the same song is still on the screen".
    """
    if claim_it:
        claim("previous" if back else "next")
    if devmode.faking("music"):
        return devmode.spotify_play("skip-back" if back else "skip", "skip")
    before = current()
    _call("POST", "/me/player/previous" if back else "/me/player/next")
    return verify_change(before, allow_restart=back)


def verify_change(before: dict, allow_restart: bool = False,
                  context_uri: str = "") -> dict:
    """A successful command is not proof that the audible track changed."""
    def identity(track):
        return track.get("uri") or ((track.get("track"), track.get("artist"))
                                     if track.get("track") else None)
    now = {}
    for delay in (0.4, 0.6, 1.0):
        time.sleep(delay)
        now = current()
        changed = bool(identity(now) and identity(now) != identity(before))
        restarted = (allow_restart and (before.get("progress_ms") or 0) > 3000 and
                     now.get("progress_ms") is not None and
                     now["progress_ms"] < before["progress_ms"] - 1500)
        context_ok = not context_uri or now.get("context_uri") == context_uri
        if now.get("playing") and (changed or restarted) and context_ok:
            return {"ok": True, "verified": True, "track": now.get("track"),
                    "artist": now.get("artist"), "uri": now.get("uri"),
                    "say": f'Playing {now.get("track")}.'}
    error = ("The music stopped; choose something else to play." if not now.get("playing")
             else "Spotify has not confirmed a different track yet.")
    return {"ok": False, "verified": False, "playing": bool(now.get("playing")),
            "error": error, "say": error}


def set_volume(percent: int) -> dict:
    if devmode.faking("music"):
        return {"ok": True, **devmode.music(volume=max(0, min(100, int(percent))))}
    percent = max(0, min(100, int(percent)))
    _call("PUT", "/me/player/volume",
          query={"volume_percent": percent})
    return {"ok": True, "volume": percent}


def player_state() -> dict:
    """One call: what is playing, on what device, at what volume.

    /me/player carries the track as well as the device, so this answers both
    questions. The screen used to ask twice, once here and once through
    `current`, which put two round trips on a path that has a 25 ms budget.
    """
    if devmode.faking("music"):
        m = devmode.snapshot()["music"]
        cur = devmode.spotify_current()
        return {"playing": m["playing"], "volume": m["volume"],
                "device": "sim speaker", "track": cur.get("track"),
                "artist": cur.get("artist"), "album": cur.get("album"),
                "art": cur.get("art")}
    data = _call("GET", "/me/player")
    if not data:
        return {"playing": False, "volume": None}
    dev = data.get("device") or {}
    out = {"playing": data.get("is_playing", False),
           "volume": dev.get("volume_percent"),
           "device": dev.get("name")}
    item = data.get("item") or {}
    if item:
        album = item.get("album") or {}
        images = album.get("images") or []
        art = (images[len(images) // 2] if images else {}).get("url")
        out.update(track=item.get("name"),
                   artist=", ".join(a["name"] for a in item.get("artists", [])),
                   album=album.get("name"), art=art)
    return out


def current() -> dict:
    if devmode.faking("music"):
        return devmode.spotify_current()
    data = _call("GET", "/me/player/currently-playing")
    if not data or not data.get("item"):
        return {"playing": False}
    item = data["item"]
    album = item.get("album") or {}
    images = album.get("images") or []
    # Spotify returns images largest first; the middle one (~300 px) is plenty
    # for a TV tile and a lot less to pull on every poll.
    art = (images[len(images) // 2] if images else {}).get("url")
    return {"playing": data.get("is_playing", False),
            "track": item.get("name"),
            "uri": item.get("uri"), "progress_ms": data.get("progress_ms"),
            "context_uri": (data.get("context") or {}).get("uri"),
            "artist": ", ".join(a["name"] for a in item.get("artists", [])),
            "album": album.get("name"),
            "art": art}
