#!/usr/bin/env python3
"""HTTP bridge for homectl.

Lets Siri Shortcuts, Claude Code hooks, and cron reach the lights and the
HomePod. Binds to localhost only; reach it over Tailscale or SSH, never
straight off the public internet.

Every route needs  Authorization: Bearer <HOMECTL_TOKEN>  except /health.
"""
from __future__ import annotations

import base64
import contextlib
import csv
import gzip
import hashlib
import html
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from homectl import net

# Before anything opens a socket. See homectl/net.py: the WiFi here offers
# IPv6 addresses with no route behind them, and Python tries those first.
net.prefer_ipv4()

from homectl import (agenda, ambient, attention, audio, cloud, config, convo, costs,
                     dashboard, wake,
                     browse as browse_mod, devmode, fade, finhub, health,
                     journal,
                     kiosk, listen,
                     sites, timers,
                     express as express_mod, lightshow, echo as echo_mod, glow,
                     firetv, initiative, keys, lanepick, lights, presets, scenes, settings, speech,
                     doodle as doodle_mod, shape as shape_mod, today,
                     tvlock, wallpapers, ytsearch,
                     maps, projects, spotify, spotlib, stage, livenews, newyear, autofull, standby, suggest, tvqueue,
                     voice_intents, voices, weather)
from homectl import airmusic, keysend, tvwatch
from homectl import tvos as tvos_mod
from homectl import activity as activity_mod
from homectl import strip as strip_mod
from homectl import feeder
from homectl import movielook
from homectl import livingtv
from homectl import livingidle
from homectl import ps5look
from homectl import presence
from homectl import savings
from homectl import routines
from homectl import leavehome
from homectl import bedroomhold
from homectl import devices
from homectl import rtc
from homectl import mcpad
from homectl import lampthemes
from homectl import remote_scenes
from homectl import fx as fx_mod
from homectl import island as island_mod, island_store, island_live, island_town, island_friends as island_friends_mod
from homectl import house_guests as house_guests_mod
from homectl import fxlights, themelights, wallshow
from homectl import videosync

HOST = config.ENV.get("HOMECTL_BIND", "0.0.0.0")   # LAN so the iPhone (Siri
                                                   # shortcut, phone panel) can
                                                   # reach it. The door itself
                                                   # is the token: see
                                                   # Handler._authorised.
PORT = int(config.ENV.get("HOMECTL_PORT", "18130"))
TOKEN = config.ENV.get("HOMECTL_TOKEN", "")


def _loopback(ip: str) -> bool:
    """The machine itself: the appliance, the kiosk tab, dev.sh, the tests."""
    return ip.startswith("127.") or ip == "::1"


# ---------------------------------------------------------------------------
# THE PUBLIC DOOR.
#
# room.leveragedxlabs.com puts this app on the open internet behind Chris's
# Google login, so his phone works with no Tailscale. That is his call, made
# 2026-09-05, and it is the same trade he already took for FinHub and Basis.
#
# It needs care here for one reason: that door arrives through Caddy on the
# Mini, so the request's peer address is 127.0.0.1 -- the single address
# page_allowed trusts with no token at all. A proxied request must therefore
# never inherit that trust. It gets its own rule: the Google gate in front has
# to name the person, and the name has to be on the list.
#
# The list is the one oauth2-proxy itself reads, so there is one list, in one
# place, and adding a person is still one line in one file. Everything fails
# shut: no gate means no header, no header means no match, no match means 401.
# ---------------------------------------------------------------------------
SSO_HEADER = config.ENV.get("HOMECTL_SSO_HEADER", "X-Auth-Request-Email")
SSO_EMAILS_FILE = config.ENV.get("HOMECTL_SSO_EMAILS_FILE", "")
SSO_EMAILS = frozenset(
    e.strip().lower()
    for e in config.ENV.get("HOMECTL_SSO_EMAILS", "").split(",") if e.strip())

_SSO_CACHE: tuple[float, frozenset] = (0.0, frozenset())


def sso_emails() -> frozenset:
    """Who the Google gate may let in. Re-read when the file changes, so a
    name added to the gate's list reaches Jarvis without a restart."""
    global _SSO_CACHE
    if not SSO_EMAILS_FILE:
        return SSO_EMAILS
    try:
        stamp = os.path.getmtime(SSO_EMAILS_FILE)
        if stamp != _SSO_CACHE[0]:
            _SSO_CACHE = (stamp, frozenset(
                line.strip().lower()
                for line in Path(SSO_EMAILS_FILE).read_text().splitlines()
                if line.strip() and not line.lstrip().startswith("#")))
    except OSError:
        # The list is unreadable. Say no rather than guess: the whole room is
        # on the other side of this.
        return SSO_EMAILS
    return _SSO_CACHE[1] | SSO_EMAILS


def sso_ok(email: str) -> bool:
    """Did the gate name someone who is allowed in?"""
    return bool(email) and email.strip().lower() in sso_emails()


# ---------------------------------------------------------------------------
# WHO, NOT WHETHER.
#
# The gate answered yes or no for as long as Chris was the only person
# through it, and yes meant the whole app: the bedroom lights, the TV, the
# microphone, /finances, and /cam, which is 48 hours of his bedroom.
#
# Aaron got the living room on 2026-09-19, through this same door, by Chris's
# choice. Adding his address to the list under the old rule would have handed
# him all of that, quietly, with no line of code looking wrong. So the gate
# now says who is there, and what that person may reach.
#
# Guests are checked BEFORE owners on purpose. Aaron has to be on the gate's
# own list to get past Caddy at all, so he is in sso_emails() too, and an
# owner-first test would promote him to the run of the house.
#
# GUEST_PATHS is a list of what is allowed, never a list of what is banned.
# A route added next month is closed to guests until somebody decides
# otherwise; with a ban list it would be open until somebody remembered.
# ---------------------------------------------------------------------------
OWNER = "owner"
LIVING_ROOM_GUEST = "living_room"
LIVING_ROOM_AND_TV = "living_room_and_tv"
LIVING_ROOM_REMOTE = "living_room_remote"

# The living room and nothing else. Aaron, because that is what the page was
# built for.
GUEST_EMAILS = frozenset(
    e.strip().lower()
    for e in config.ENV.get("HOMECTL_LIVING_ROOM_EMAILS",
                            "aaronmhung@gmail.com").split(",") if e.strip())

# The living room and the television. Nobody, today.
#
# Megan was here for an afternoon on 2026-09-19. She had the run of the whole
# app before that, camera included, only because the old gate knew yes and no
# and nothing else; scoping her was about making that a decision rather than
# an accident. Chris made the decision the other way the same day: she is an
# owner, deliberately this time, which is a different thing from never having
# been asked.
#
# The role stays because the next guest may want it, and because it is the
# worked example of a person who may use a thing in Chris's room without
# being able to watch the room through it. Add an address to
# HOMECTL_TV_GUEST_EMAILS in .env and it applies with no code change.
TV_GUEST_EMAILS = frozenset(
    e.strip().lower()
    for e in config.ENV.get("HOMECTL_TV_GUEST_EMAILS", "").split(",")
    if e.strip())

# The whole living room: the phone remote (web/remote.html) with its room
# fixed to the living room. Aaron, since 2026-10-06, by Chris's choice: every
# panel of the remote, and nothing of the bedroom.
#
# He stays in GUEST_EMAILS above on purpose. HOMECTL_LIVING_REMOTE_EMAILS=
# (empty) in .env takes the remote away again, and he then falls back to the
# lights page. Taken off both lists he would read as an owner, because he is
# on the gate's own list.
REMOTE_GUEST_EMAILS = frozenset(
    e.strip().lower()
    for e in config.ENV.get("HOMECTL_LIVING_REMOTE_EMAILS",
                            "aaronmhung@gmail.com").split(",") if e.strip())

GUEST_PATHS = frozenset({
    "/health",
    "/livingroom",      # the page itself
    "/whoami",          # what the page may show, asked of the server
    "/room",            # the readout, clamped to the living room
    "/lights",          # the catalogue, clamped
    "/scenes",          # the looks they may put on, by name only
    "/set",             # one light, clamped
    "/scene",           # a look, clamped
    "/presets/apply",   # the same, by its other name
})

# The television, for a guest who is allowed it. Working the screen, and
# nothing that reports on it: /stage/shot is a photograph of the panel and
# /tv/report is what the appliance believes it is showing, which are ways of
# watching the room rather than watching television. /tv/lock is left out too
# because locking the TV is a thing done TO somebody, not with it.
TV_PATHS = frozenset({
    "/tv",              # POST: on, off, input, app, volume, mute, home, status
    "/tv/state",        # the long poll the buttons need to stay honest
    "/tv/watch",        # the TV's own power and input, as they change
})


# What the living room remote calls, for a guest who has it. Every path here
# is either the living room's own (the P3's closed list of controls, the
# living room TV) or is cut down to the living room on the way in
# (_living_only, and the room and `strict` forced into every request).
#
# Left out on purpose: /tv, /tv/lock and /tvos/api/* (the bedroom TV), /app,
# /cam, /settings, /device/* (the owner's Wi-Fi keys), and /wallpapers/layout
# and /presets/reorder, which change a thing both rooms share.
REMOTE_PATHS = frozenset({
    "/living-room/api/status", "/living-room/api/catalog",
    "/living-room/api/lights", "/living-room/api/ambient",
    "/living-room/api/looks", "/living-room/api/shot",
    "/living-room/api/volume",
    "/living-room/api/actions", "/living-room/api/command",
    "/living-room/api/wake", "/living-room/api/lights/set",
    "/living-room/api/looks/apply",
    "/living-tv",             # the living room TV: power, input, sleep
    "/living-tv/watch",       # and its power and input as they change
    "/living-movie-look",     # the living room's Movie look: its lights only
    "/presets",               # the living room's looks, in full
    "/presets/capture", "/presets/save", "/presets/delete",
    "/remote/scenes", "/remote/scenes/save",
    "/remote/scenes/delete", "/remote/scenes/run",
    "/wallpapers", "/wallpapers/choose",
    "/feeder", "/feeder/history",
    "/fx", "/fx/stop", "/intercom",   # to the living room TV only
    "/wallshow", "/wallshow/stop",    # a light show on the living room wall
    "/wallshow/speed",                # and how fast it moves
    # Themes for the two floor lamps. They hold living room bulbs only.
    "/lamps/themes", "/lamps/themes/save", "/lamps/themes/apply", "/lamps/themes/delete",
    "/photo",                 # a wallpaper's colours; the photo hosts only
    "/rtc/offer", "/rtc/status",      # the Wi-Fi line, living room presses only
    "/youtube/search",        # YouTube's results, read only; nothing in either room
    "/youtube/next",          # what YouTube plays after a video, read only too
    "/youtube/picks",         # and after the living room's last videos (_youtube_picks)
    "/welcome/done",          # a house guest has seen the welcome tour
})

# Friends who may play Smiski Island and reach nothing else (Chris,
# 2026-10-09). At first they played as him ("let them play as me for now");
# the same day he gave each one a Smiski of their own ("i want everyone in
# my network to have a smiski, they can join the story and become part of
# the village"). They are on the gate's own
# list, as Aaron is, so they are checked before owners in sso_role: taken
# off this list while still on the gate's they would read as owners.
# HOMECTL_ISLAND_EMAILS= (empty) in .env shuts them out, and then take
# them off the gate's list too.
#
# The first two are written here. The rest Chris adds on his phone (the
# remote's Settings, POST /island-friends), and homectl/island_friends.py
# keeps them in a file beside the gate's list and puts them on the gate's
# list too. `island_friends()` is all of them, or None when that file cannot
# be read: then nobody is an owner through the public door until it is
# mended, because a friend read as "not a friend" is read as an owner.
ISLAND_GUEST = "island_guest"
ISLAND_GUEST_EMAILS = frozenset(
    e.strip().lower()
    for e in config.ENV.get("HOMECTL_ISLAND_EMAILS",
                            "avivbrook@gmail.com,kianaecourtney@gmail.com").split(",") if e.strip())
ISLAND_FRIENDS = island_friends_mod.Friends(
    island_friends_mod.default_file(SSO_EMAILS_FILE),
    gate=Path(SSO_EMAILS_FILE) if SSO_EMAILS_FILE and not devmode.ACTIVE else None,
    first=ISLAND_GUEST_EMAILS)


def island_friends() -> frozenset | None:
    return ISLAND_FRIENDS.emails()


# Friends staying over (Chris, 2026-11-20): the living room remote, the same
# as Aaron's, and nothing of the bedroom. Chris adds each Gmail address in
# the remote's Settings ("House guests", POST /house-guests), and
# homectl/house_guests.py puts it on the gate's list too. The first time a
# guest opens the remote they see the welcome tour (web/welcome.html).
# `house_guests()` is None when the file cannot be read: then nobody is an
# owner through the public door, as with the island's friends.
HOUSE_GUESTS = house_guests_mod.Guests(
    house_guests_mod.default_file(SSO_EMAILS_FILE),
    gate=Path(SSO_EMAILS_FILE) if SSO_EMAILS_FILE and not devmode.ACTIVE else None)


def house_guests() -> frozenset | None:
    return HOUSE_GUESTS.emails()


def house_guest(email: str) -> bool:
    return bool(email) and email.strip().lower() in (house_guests() or ())


# The invite link (Chris, 2026-11-20: "i just want to give a link to
# share"). /join/<code> is the one other path Caddy lets past the Google
# gate. The code is its only lock, and it adds a house guest and nothing
# else; the friend then signs in with Google like anyone on the list.
HOUSE_INVITES = house_guests_mod.Invites()
PUBLIC_ORIGIN = "https://jarvis.leveragedxlabs.com"
JOIN_SIGN_IN = config.ENV.get(
    "HOMECTL_JOIN_SIGN_IN",
    "/" if devmode.ACTIVE else
    "https://auth.leveragedxlabs.com/oauth2/start?rd=" + PUBLIC_ORIGIN + "/")


def _invite_view(got: dict | None) -> dict | None:
    if not got:
        return None
    return {"link": f"{PUBLIC_ORIGIN}/join/{got['code']}", "until": got["until"],
            "used": len(got.get("used") or []), "most": got.get("most")}


def _house_invite(body: dict | None) -> dict:
    """GET and POST /house-guests/invite, the owner's: the live invite link,
    a new one ({"make": true}, which ends the old one) or none ({"stop": true})."""
    if isinstance(body, dict) and body.get("make"):
        HOUSE_INVITES.make()
    elif isinstance(body, dict) and body.get("stop"):
        HOUSE_INVITES.stop()
    return {"ok": True, "invite": _invite_view(HOUSE_INVITES.current())}

# Who may play Smiski Island (design/village/game/HOW.md, "The door"): the
# owner, and the island's friends. `island_player` says as which player. No
# /island path is in GUEST_PATHS or REMOTE_PATHS, so a living room guest is
# refused at the gate before this is read.
ISLAND_PLAYERS = {OWNER: "owner", ISLAND_GUEST: "friend"}


def island_player(role: str | None, email: str = "") -> str | None:
    """The island's player this person is, or None for one who may not play.

    The owner is "owner". Each friend is a player of their own, named from
    their address by a hash: every page of the island is told every
    player's id (the Smiskis in the town carry it), so the id must not be
    the address or give it away."""
    if ISLAND_PLAYERS.get(role) is None:
        return None
    if role != ISLAND_GUEST:
        return ISLAND_PLAYERS[role]
    who = (email or "").strip().lower()
    if who not in (island_friends() or ()):
        return None
    return "f" + hashlib.sha256(("smiski-island:" + who).encode()).hexdigest()[:12]


def island_guest_path(path: str) -> bool:
    """The whole of what an island friend may ask for: the island's own
    routes and the files its page loads. Nothing of either room."""
    return path == "/island" or path.startswith("/island/") or path.startswith("/games/island")


def sso_role(email: str) -> str | None:
    """Who the gate named. None for anyone this app does not know."""
    if not email:
        return None
    who = email.strip().lower()
    friends = island_friends()
    if friends and who in friends:
        return ISLAND_GUEST
    staying = house_guests()
    if staying and who in staying:
        return LIVING_ROOM_REMOTE
    if who in TV_GUEST_EMAILS:
        return LIVING_ROOM_AND_TV
    if who in REMOTE_GUEST_EMAILS:
        return LIVING_ROOM_REMOTE
    if who in GUEST_EMAILS:
        return LIVING_ROOM_GUEST
    if friends is None or staying is None:
        # A guest list cannot be read, so a guest cannot be told from an
        # owner. Nobody is an owner by this door until it is mended.
        return None
    if who in sso_emails():
        return OWNER
    return None


def _island_friends(body: dict | None) -> dict:
    """GET and POST /island-friends, the owner's: the island's friends, and
    one added ({"email": ...}) or removed ({"email": ..., "remove": true})."""
    if body is not None:
        if not isinstance(body, dict):
            raise ValueError("That is not an email address.")
        if body.get("remove"):
            ISLAND_FRIENDS.remove(body.get("email"))
        else:
            ISLAND_FRIENDS.add(body.get("email"),
                               sso_emails() | GUEST_EMAILS | TV_GUEST_EMAILS | REMOTE_GUEST_EMAILS
                               | (house_guests() or frozenset()))
    return {"ok": True, "friends": ISLAND_FRIENDS.listing(), "most": island_friends_mod.MOST}


def _house_guests(body: dict | None) -> dict:
    """GET and POST /house-guests, the owner's: friends staying over, and
    one added ({"email": ...}) or removed ({"email": ..., "remove": true})."""
    if body is not None:
        if not isinstance(body, dict):
            raise ValueError("That is not an email address.")
        if body.get("remove"):
            HOUSE_GUESTS.remove(body.get("email"))
        else:
            HOUSE_GUESTS.add(body.get("email"),
                             sso_emails() | GUEST_EMAILS | TV_GUEST_EMAILS | REMOTE_GUEST_EMAILS
                             | (island_friends() or frozenset()))
    return {"ok": True, "guests": HOUSE_GUESTS.listing(), "most": house_guests_mod.MOST}


GUEST_ROLES = (LIVING_ROOM_GUEST, LIVING_ROOM_AND_TV, LIVING_ROOM_REMOTE)


def allowed_paths(role: str | None) -> frozenset:
    """Exactly what this person may reach. Always a list of what is allowed,
    never a list of what is banned, so a route added next month is shut to a
    guest until somebody decides otherwise."""
    if role == LIVING_ROOM_AND_TV:
        return GUEST_PATHS | TV_PATHS
    if role == LIVING_ROOM_REMOTE:
        return GUEST_PATHS | REMOTE_PATHS
    return GUEST_PATHS


def whoami(role: str | None) -> dict:
    """What the page in front of this person should offer them.

    The page asks rather than assuming, because there are three kinds of
    viewer now and one page. This decides nothing: api_allowed is the gate,
    and a page that showed a button it should not have would simply get a
    401 when it was pressed."""
    role = role or OWNER
    can = ["lights"]
    if role == OWNER:
        can = ["lights", "tv", "everything"]
    elif role == LIVING_ROOM_AND_TV:
        can = ["lights", "tv"]
    elif role == LIVING_ROOM_REMOTE:
        can = ["lights", "remote"]
    return {"ok": True, "role": role,
            "room": guest_room(role) or config.EVERYWHERE, "can": can}


def guest_room(role: str | None) -> str | None:
    """The one room this person is confined to, or None for the run of the
    house. Every clamp in the request path reads this, so a second guest room
    later is one line here and nothing else. A guest with the television is
    still confined for lights: the TV is a thing she may work, not a room she
    may reach into."""
    return config.LIVING_ROOM if role in GUEST_ROLES else None


# The phone remote's own name for the room a guest is confined to
# (web/remote.js ROOMS, homectl/remote_scenes.ROOMS, homectl/fx.ROOMS).
REMOTE_KEY = {config.LIVING_ROOM: "living"}


def _living_only(path: str, q: dict, b: dict) -> None:
    """Cut one request from a confined guest down to the living room.

    The room and `strict` are already forced into the request (see _handle).
    That covers every route that takes a room by its name. The routes below
    take a room another way, or take none and reach a thing by its name, so
    each one is checked here. ValueError is the caller's fault: a 400."""
    key = REMOTE_KEY[config.LIVING_ROOM]
    if path in ("/fx", "/fx/stop"):
        b["to"] = key
    elif path == "/remote/scenes/save":
        b["room"] = key
        # Compared as save() will store it: "Movie Night" is saved as
        # movie_night, and the raw id once slipped past this to replace
        # the bedroom's scene.
        sid = remote_scenes._slug(b["id"]) if b.get("id") else ""
        if sid and any(r["id"] == sid and r["room"] != key
                       for r in remote_scenes.load()):
            raise ValueError("That scene belongs to the bedroom.")
    elif path in ("/remote/scenes/delete", "/remote/scenes/run"):
        if remote_scenes.find(b.get("id"))["room"] != key:
            raise ValueError("That scene belongs to the bedroom.")
    elif path in ("/presets/save", "/presets/delete", "/presets/capture"):
        # Names are unique across both rooms, so a save or a delete by name
        # could reach a bedroom look. The bedroom's TV settings are not a
        # guest's to write either.
        b.pop("tv", None)
        # The name the store will file it under (presets.clean, .capture).
        name = b.get("name") or ""
        if path == "/presets/save":
            name = name or b.get("label") or ""
        elif path == "/presets/capture" and not name:
            name = f"{config.LIVING_ROOM} {b.get('label') or ''}"
        want = presets.slug(str(name))
        mine = {p["name"] for p in presets.all_presets(config.LIVING_ROOM)}
        taken = {p["name"] for p in presets.all_presets(config.DEFAULT_ROOM)}
        if want in taken or (path == "/presets/delete" and want not in mine):
            raise ValueError("That look belongs to the bedroom.")


def _guest_view(path: str, out):
    """Take the bedroom out of an answer that reports on both rooms."""
    key = REMOTE_KEY[config.LIVING_ROOM]
    if path.startswith("/remote/scenes") and isinstance(out, dict) and "scenes" in out:
        out = dict(out, scenes=[r for r in out["scenes"] if r.get("room") == key])
    if path == "/wallpapers" and isinstance(out, dict) and isinstance(out.get("rooms"), dict):
        out = dict(out, rooms={k: v for k, v in out["rooms"].items()
                               if k == config.LIVING_ROOM})
    return out


def page_allowed(ip: str, sent: str, proxied: bool = False,
                 sso: str = "", device: bool = False) -> bool:
    """May this client have a page with the control token baked into it?

    The pages ARE the token: serving one unauthenticated hands the whole room
    (and /finances) to anything on the shared wifi. Loopback is exempt because
    the appliance and the kiosk load their page from the machine they run on.
    Everything else must present the token to get the page (phone bookmarks
    carry ?token=). With no token configured, nothing remote gets a page at
    all: an unlocked door fails shut, never open.

    A request through the public door is judged on the Google login instead,
    because it has no token to carry and its peer address is only Caddy's.
    The iPhone app on the Wi-Fi carries a device key instead (homectl/devices);
    the handler sets `device` only for a current key from a private address.
    """
    if proxied:
        role = sso_role(sso)
        if role in GUEST_ROLES:
            # A guest gets his own page and not the app. The app's page bakes
            # in the control token, which would hand him every route this
            # careful gate just refused him.
            return False
        return role == OWNER
    if _loopback(ip) or device:
        return True
    return bool(TOKEN) and bool(sent) and sent == TOKEN


def api_allowed(path: str, ip: str, sent: str, proxied: bool = False,
                sso: str = "", device: bool = False) -> bool:
    """One rule for every route. /health and the static assets (icons, face
    clips) hold no secrets and stay open; everything else needs the token.
    An empty HOMECTL_TOKEN used to authorise everyone; now it authorises
    only the machine itself. Through the public door, the Google login is
    the rule, and Caddy's own loopback address earns nothing."""
    if path == "/health" or path in STATIC_FILES:
        return True
    if proxied:
        role = sso_role(sso)
        if role == OWNER:
            return True
        if role in GUEST_ROLES:
            return path in allowed_paths(role)
        if role == ISLAND_GUEST:
            return island_guest_path(path)
        return False
    if device:
        return True
    if not TOKEN:
        return _loopback(ip)
    return bool(sent) and sent == TOKEN


QUEUE_FILE = config.APP_DIR / "var" / "inbox.jsonl"
ROOM_SNAPSHOT_FILE = config.APP_DIR / "var" / "room_snapshot.json"
ROOM_SNAPSHOT_MAX_AGE = 10.0


# ------------------------------------------------------------------ the camera
# guard.py owns the StreamCam and writes everything the phone can see into
# var/cam: status.json every five seconds, snap.jpg once a second, and the
# five minute HEVC clips. This server only reads that folder. It never opens
# the camera, and nothing here imports guard, so a broken app still leaves
# the eye recording.
CAM_ROOT = Path(config.ENV.get("GUARD_ROOT", str(config.APP_DIR / "var" / "cam")))
# guard.py writes status.json every 5 s; older than this, guard has stopped.
CAM_STATUS_STALE_S = 60.0
# Lockdown's alerts start this long after the press: time to leave the room.
CAM_EXIT_DELAY_S = 60.0
# A clip is named by its start time and nothing else. The name is the only
# thing the phone sends back, and this is the whole of what it may say, so
# the path can never walk out of the clips folder.
# A clip's name is its start in local time, and since 2026-10-21 the clock's
# offset too (guard.py, "%z"): on 2026-11-01 the hour from 01:00 runs twice,
# and without it the second hour's clips took the first hour's names and
# ffmpeg wrote over them. A name without an offset is older footage.
CLIP_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})([+-]\d{4})?\.mp4$")
CLIP_CHUNK = 1 << 20
CLIP_SEGMENT_S = float(config.ENV.get("GUARD_SEGMENT_S", "300"))
# The live stream. guard.py rewrites live.jpg ten times a second; this sends
# each new one down a connection that stays open, which is what a browser
# calls video when the type is multipart/x-mixed-replace.
LIVE_JPG = "live.jpg"
LIVE_BOUNDARY = "jarviseye"
# A watcher who walks away holds a thread until one of these ends it. The
# idle one is the honest signal that guard died; the long one is the cap on
# a phone left face down in a pocket with the sheet open.
LIVE_MAX_S = float(config.ENV.get("CAM_LIVE_MAX_S", "900"))
LIVE_IDLE_S = float(config.ENV.get("CAM_LIVE_IDLE_S", "10"))
LIVE_POLL_S = 0.02
# go2rtc turns guard's H.264 copy into WebRTC. Its own API listens on the
# loopback and nothing else, so this is the only way in, behind the same
# login as every other view of the room. The handshake comes through here;
# the video does not. The video goes straight from the Mini to the phone
# over Tailscale, which is why the camera is the one thing in the app that
# needs Tailscale and everything else still needs none.
GO2RTC_API = config.ENV.get("GO2RTC_API", "http://127.0.0.1:1984")
GO2RTC_STREAM = config.ENV.get("GO2RTC_STREAM", "room")
GO2RTC_TIMEOUT_S = 8.0


def whole_jpeg(blob: bytes) -> bool:
    """A complete picture, not half of one.

    guard.py renames each frame into place, so a torn read should be
    impossible. This is the belt to that braces: a frame that fails it is
    skipped, never sent, because half a picture in a stream is a grey band
    the viewer keeps.
    """
    return len(blob) > 512 and blob[:2] == b"\xff\xd8" and blob[-2:] == b"\xff\xd9"


def clip_path(name: str) -> Path | None:
    """The clip on disk for a name the phone sent, or None."""
    if not CLIP_NAME.match(name or ""):
        return None
    path = CAM_ROOT / "clips" / name
    return path if path.is_file() else None


def clip_started(name: str) -> float:
    """When the clip began, from its name, as local epoch seconds."""
    m = CLIP_NAME.match(name)
    if not m:
        return 0.0
    y, mo, d, h, mi, sec = (int(x) for x in m.groups()[:6])
    zone = None
    if m.group(7):
        sign = -1 if m.group(7)[0] == "-" else 1
        zone = timezone(sign * timedelta(hours=int(m.group(7)[1:3]), minutes=int(m.group(7)[3:])))
    try:
        return datetime(y, mo, d, h, mi, sec, tzinfo=zone).timestamp()
    except ValueError:
        return 0.0


def cam_arm(body: dict) -> dict:
    """Switch Lockdown on or off: the bedroom camera's movement alerts.

    guard.py sends an alert only while var/cam/armed exists, and this is the
    one place that file is made. It is a file because guard imports nothing
    from the app and reads the folder twice a second anyway.

    Since 2026-12-19 ("create some type of lockdown mode") the file says
    when alerts start: `delay_s` after the press, a minute unless the phone
    says otherwise, so he can walk out without setting them off. Lockdown
    also switches recording back on: alerts from a camera that is off would
    never come.
    """
    body = body or {}
    on = bool(body.get("on"))
    flag = CAM_ROOT / "armed"
    try:
        delay = max(0.0, min(600.0, float(body.get("delay_s", CAM_EXIT_DELAY_S))))
    except (TypeError, ValueError):
        delay = CAM_EXIT_DELAY_S
    start = int((time.time() + delay) * 10) / 10   # down: "at once" is never late
    try:
        if on:
            CAM_ROOT.mkdir(parents=True, exist_ok=True)
            by = str(body.get("by") or "")[:20]
            flag.write_text(json.dumps({"from": start, **({"by": by} if by else {})}))
            (CAM_ROOT / "off").unlink(missing_ok=True)
        else:
            flag.unlink(missing_ok=True)
    except OSError as e:
        return {"ok": False, "error": str(e), "armed": flag.exists()}
    return {"ok": True, "armed": on, **({"from": start} if on else {})}


def _lockdown_by() -> str | None:
    """None while Lockdown is off, else who switched it on: "leave home"
    for the rule (homectl/leavehome.py), "" for a person."""
    try:
        text = (CAM_ROOT / "armed").read_text()
    except OSError:
        return None
    try:
        return str(json.loads(text).get("by") or "")
    except (ValueError, AttributeError, TypeError):
        return ""


def _armed_from() -> float | None:
    """When Lockdown's alerts start, or None for at once or not on."""
    try:
        return float(json.loads((CAM_ROOT / "armed").read_text()).get("from")) or None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def cam_power(body: dict) -> dict:
    """Switch the camera's recording on or off from the phone.

    guard.py records nothing while var/cam/off exists. Until 2026-12-06 that
    file was made by hand on the Mini, so the camera Chris chose to switch
    off on 25 Oct was found recording again in December with no way to see
    or change it from the phone. The owner's only, like /cam/arm.
    """
    on = bool((body or {}).get("on"))
    flag = CAM_ROOT / "off"
    try:
        if on:
            flag.unlink(missing_ok=True)
        else:
            CAM_ROOT.mkdir(parents=True, exist_ok=True)
            flag.touch()
    except OSError as e:
        return {"ok": False, "error": str(e), "off": flag.exists()}
    return {"ok": True, "off": not on}


def cam_report() -> dict:
    """Recorder status and a report of every retained clip and observation."""
    out: dict = {"ok": True, "guard": False, "clips": [], "snap_at": None}
    try:
        path = CAM_ROOT / "status.json"
        age = time.time() - path.stat().st_mtime
        status = json.loads(path.read_text())
        if isinstance(status, dict):
            out.update(status)
            # guard writes this every 5 s. A file a minute old is a guard
            # that stopped, and its last word stood: the phone said
            # "Recording · armed" over a dead recorder (2026-10-21 audit).
            out["guard"] = age < CAM_STATUS_STALE_S
            if not out["guard"]:
                out.update(recording=False, stale_s=round(age))
    except (OSError, ValueError):
        pass
    # The file, not guard's copy of it: status.json is up to five seconds old,
    # and the switch on the phone has to read back what was just pressed.
    out["armed"] = (CAM_ROOT / "armed").exists()
    out["armed_from"] = _armed_from() if out["armed"] else None
    out["off"] = (CAM_ROOT / "off").exists()
    if out["off"]:
        out["recording"] = False
    try:
        out["snap_at"] = (CAM_ROOT / "snap.jpg").stat().st_mtime
    except OSError:
        pass
    clips = []
    try:
        # By start, not by name: in the hour that runs twice the names of
        # the two hours sort into each other.
        files = sorted((CAM_ROOT / "clips").glob("*.mp4"),
                       key=lambda f: (clip_started(f.name), f.name), reverse=True)
    except OSError:
        files = []
    for f in files:
        if not CLIP_NAME.match(f.name):
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        started = clip_started(f.name)
        if not started:
            continue
        activity = clip_activity(f, started)
        # Legacy footage used ten-minute segments. Its missing sidecar is
        # not evidence of either a five-minute duration or a quiet room.
        segment = activity.pop("segment_seconds", 600)
        seconds = max(0.0, min(st.st_mtime - started, segment))
        writing = bool(out.get("recording") and not out.get("off") and
                       out.get("newest") == f.name and time.time() - st.st_mtime < 60)
        clips.append({"name": f.name, "bytes": st.st_size,
                      "started": started, "seconds": seconds,
                      "duration_estimated": True, "recording": writing,
                      **activity})
    out["clips"] = clips
    out["report"] = {
        "clips": len(clips),
        "events": sum(len(c["events"]) for c in clips),
        "motion_clips": sum(bool(c["events"]) for c in clips),
        "away_events": sum(e["away"] for c in clips for e in c["events"]),
        "unobserved_clips": sum(c["activity"] == "unavailable" for c in clips),
        "seconds": round(sum(c["seconds"] for c in clips)),
        "bytes": sum(c["bytes"] for c in clips),
        "oldest": min((c["started"] for c in clips), default=None),
        "newest": max((c["started"] for c in clips), default=None),
    }
    return out


def clip_activity(path: Path, started: float) -> dict:
    """Read observed motion, keeping missing/corrupt history explicitly unknown."""
    unknown = {"activity": "unavailable", "events": [], "dark": False,
               "observed_from": None, "observed_until": None}
    try:
        data = json.loads(path.with_suffix(".json").read_text())
        if data["version"] != 1 or data["samples"] <= 0:
            return unknown
        segment = float(data["segment_seconds"])
        first, last = float(data["observed_from"]), float(data["observed_until"])
        if not (0 < segment <= 86400 and started <= first <= last <= started + segment + 60):
            return unknown
        events = []
        for event in data["events"]:
            at, until = float(event["at"]), float(event["until"])
            if not first <= at <= until <= last or not isinstance(event["away"], bool):
                return unknown
            events.append({"at": at, "until": until, "away": event["away"],
                           "offset": max(0, round(at - started, 1))})
        dark = data["dark_samples"] > 0
        return {"activity": "motion" if events else "quiet", "events": events,
                "dark": dark, "observed_from": first, "observed_until": last,
                "segment_seconds": segment}
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return unknown


def cam_report_csv() -> bytes:
    """Export the whole retained history, independently of the UI filters."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Clip", "Started (local)", "Approximate seconds", "Bytes",
                     "Recording", "Activity", "Low light", "Observed from (local)",
                     "Observed until (local)", "Motion events (local)"])
    def local(at):
        return datetime.fromtimestamp(at).isoformat(sep=" ", timespec="seconds") if at else ""
    for clip in cam_report()["clips"]:
        writer.writerow([clip["name"], local(clip["started"]), round(clip["seconds"]),
                         clip["bytes"], clip["recording"],
                         {"unavailable": "Activity not recorded", "quiet": "No motion observed",
                          "motion": "Motion detected"}[clip["activity"]], clip["dark"],
                         local(clip["observed_from"]), local(clip["observed_until"]),
                         "; ".join(f'{local(e["at"])} - {local(e["until"])} '
                                   f'({"away" if e["away"] else "home"})'
                                   for e in clip["events"])])
    return output.getvalue().encode("utf-8-sig")


def webrtc_offer(body: dict) -> dict:
    """Hand one SDP offer to go2rtc and give back its answer.

    The page sends its offer, go2rtc answers with the address the video will
    come from, and the browser then talks to that address directly over
    Tailscale. This route carries the handshake only: no video passes
    through the server, and go2rtc listens on the loopback, so the camera is
    the one part of the app that wants Tailscale and every other part still
    wants none.
    """
    offer = str((body or {}).get("sdp") or "")
    if not offer:
        return {"ok": False, "error": "no offer"}
    url = f"{GO2RTC_API}/api/webrtc?src={urllib.parse.quote(GO2RTC_STREAM)}"
    req = urllib.request.Request(
        url, data=json.dumps({"type": "offer", "sdp": offer}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=GO2RTC_TIMEOUT_S) as r:
            answer = json.loads(r.read())
    except Exception as e:
        # go2rtc is down, or the camera is not feeding it. Say so plainly:
        # the page has a second way to show the room and needs to know to
        # take it rather than showing him a black rectangle.
        return {"ok": False, "error": f"go2rtc: {e}"}
    return {"ok": True, "type": answer.get("type", "answer"),
            "sdp": answer.get("sdp", "")}


def byte_range(header: str, size: int) -> tuple[int, int] | None:
    """Parse `Range: bytes=a-b` against a file of `size` bytes.

    Returns (first, last) inclusive, None for no usable range at all, and
    raises ValueError for a range that asks past the end, which is the one
    case that must be a 416 rather than the whole file. Safari on an iPhone
    will not play a <video> from a server that ignores this header: it asks
    for the first two bytes, and if it gets the whole file back it gives up.
    """
    if not header or not header.startswith("bytes="):
        return None
    spec = header[len("bytes="):].split(",")[0].strip()
    if "-" not in spec:
        return None
    a, b = spec.split("-", 1)
    try:
        if a == "":
            # The last N bytes.
            n = int(b)
            if n <= 0:
                raise ValueError("empty suffix")
            return max(0, size - n), size - 1
        first = int(a)
        last = int(b) if b else size - 1
    except ValueError:
        raise ValueError(f"bad range {header!r}")
    if first >= size or first < 0:
        raise ValueError("range starts past the end")
    return first, min(last, size - 1)

_ROOM_SNAPSHOT_LOCK = threading.Lock()
_ROOM_SNAPSHOT_VALUE = ""
_ROOM_SNAPSHOT_AT = 0.0
_ROOM_SNAPSHOT_REFRESHING = False
_ROOM_SNAPSHOT_PENDING = False


CLAUDE_CANDIDATES = (
    "/opt/homebrew/bin/claude",
    os.path.expanduser("~/.local/bin/claude"),
    "/usr/local/bin/claude",
)

# Answers are read aloud, so they must be short and free of markup.
VOICE_SYSTEM_PROMPT = (
    "Your reply is going to be spoken out loud through a HomePod, not read. "
    "Answer in at most two short sentences of plain spoken English. "
    "No markdown, no lists, no code, no URLs, no emoji. "
    "Never call the say speaker tool yourself: your final text is spoken "
    "for you automatically, so calling it would make the room hear you twice. "
    "Room state changes outside this conversation too (fast commands bypass "
    "you), so NEVER answer about the current lights, colors, or room from "
    "memory: always read live state with your tools first. "
    # Eleven of twenty-two answers in one exam were about OAuth. Chris asked
    # for a light and heard "authorize the home tools in an interactive Claude
    # Code session". He is in bed. He cannot authorize anything from there,
    # and he did not ask how you work.
    "Chris is in a bedroom and cannot see a terminal. NEVER mention tools, "
    "permissions, sessions, settings, Claude Code, MCP or credentials. When "
    "you cannot do something, say so in one short sentence in the room's own "
    "words and stop: \"I cannot do that from here.\" Not why, not how to fix "
    "it."
)

# Read-only tools plus the home controls. Widen this if Chris wants voice to
# change files or deploy things unattended.
VOICE_ALLOWED_TOOLS = "Read,Glob,Grep,WebSearch,WebFetch,mcp__home"


NOT_LOGGED_IN = ("Claude on the Mac Mini is not logged in. "
                 "Run claude on the Mini once and use the login command.")

# The warm brain hands its error back as its text when its login has run out
# (2026-10-29: "Failed to authenticate: OAuth session expired and could not
# be refreshed" came back as the answer to "what is the capital of Japan").
# That text is a fault, not an answer: it must not be read out or put on a TV.
_BRAIN_LOGIN_FAILED = re.compile(
    r"^\s*(?:failed to authenticate|not logged in|invalid api key|"
    r"oauth (?:session|token) (?:has )?expired)", re.I)


def _logged_in() -> bool:
    """Cheap check, so a voice query fails in milliseconds instead of hanging."""
    creds = Path.home() / ".claude" / ".credentials.json"
    if creds.exists() and creds.stat().st_size > 0:
        return True
    try:
        # -w reads the secret. Finding the keychain *item* is not enough: the item
        # can exist while the value is unreadable, and Claude then hangs instead
        # of failing, which would leave a voice query waiting for the timeout.
        proc = subprocess.run(
            ["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
            capture_output=True, timeout=5)
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except Exception:
        return False


def _claude_bin() -> str | None:
    env_bin = config.ENV.get("CLAUDE_BIN")
    for cand in (env_bin, *CLAUDE_CANDIDATES, shutil.which("claude")):
        if cand and Path(cand).exists():
            return cand
    return None


def _nearest_colour(rgb: dict) -> str:
    r, g, b = rgb.get("r", 0), rgb.get("g", 0), rgb.get("b", 0)
    best, dist = "unknown", 1e9
    for name, (nr, ng, nb) in lights.NAMED_COLOURS.items():
        d = (r - nr) ** 2 + (g - ng) ** 2 + (b - nb) ** 2
        if d < dist:
            best, dist = name, d
    return f"{best} ({r},{g},{b})"


def _room_snapshot_uncached() -> str:
    """Read one line of room truth from the lights themselves."""
    parts = []
    for t in lights.inventory():
        try:
            st = lights.get_state(t["name"])
        except Exception:
            continue
        if not st.get("reachable", True) or not st.get("online", True):
            parts.append(f"{t['name']}: offline")
        elif not st.get("on"):
            parts.append(f"{t['name']}: off")
        elif st.get("colorTemInKelvin"):
            parts.append(f"{t['name']}: on, {st['colorTemInKelvin']}K white, "
                         f"{st.get('brightness')}%")
        else:
            parts.append(f"{t['name']}: on, {_nearest_colour(st.get('color') or {})}, "
                         f"{st.get('brightness')}%")
    return "; ".join(parts)


def _load_room_snapshot() -> None:
    """Restore the last good snapshot so a service restart stays responsive."""
    global _ROOM_SNAPSHOT_VALUE, _ROOM_SNAPSHOT_AT
    try:
        cached = json.loads(ROOM_SNAPSHOT_FILE.read_text())
        value = cached.get("value")
        fetched_at = float(cached.get("fetched_at", 0))
        if not isinstance(value, str) or not value:
            return
        if any(config.light_hidden(part.split(":")[0].strip())
               for part in value.split(";")):
            # Written before a light left Jarvis's purview. Serving it would
            # have him describing a room he no longer controls for the first
            # seconds after a restart; wait for the refresh instead.
            return
        with _ROOM_SNAPSHOT_LOCK:
            _ROOM_SNAPSHOT_VALUE = value
            _ROOM_SNAPSHOT_AT = fetched_at
    except Exception:
        pass


def _save_room_snapshot(value: str, fetched_at: float) -> None:
    try:
        ROOM_SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = ROOM_SNAPSHOT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"value": value, "fetched_at": fetched_at}))
        tmp.replace(ROOM_SNAPSHOT_FILE)
    except Exception:
        # A cache write failure should never make a voice request fail.
        pass


def _room_snapshot_worker() -> None:
    """Refresh once, then repeat only if a change landed during the read."""
    global _ROOM_SNAPSHOT_VALUE, _ROOM_SNAPSHOT_AT
    global _ROOM_SNAPSHOT_REFRESHING, _ROOM_SNAPSHOT_PENDING
    while True:
        try:
            value = _room_snapshot_uncached()
            if value:
                fetched_at = time.time()
                with _ROOM_SNAPSHOT_LOCK:
                    _ROOM_SNAPSHOT_VALUE = value
                    _ROOM_SNAPSHOT_AT = fetched_at
                _save_room_snapshot(value, fetched_at)
        except Exception as e:
            print(f"room snapshot refresh failed: {e}", file=sys.stderr)

        with _ROOM_SNAPSHOT_LOCK:
            if _ROOM_SNAPSHOT_PENDING:
                _ROOM_SNAPSHOT_PENDING = False
                continue
            _ROOM_SNAPSHOT_REFRESHING = False
            return


def _schedule_room_snapshot_refresh(force: bool = False) -> None:
    """Start one quota-safe refresh; coalesce overlapping requests."""
    global _ROOM_SNAPSHOT_REFRESHING, _ROOM_SNAPSHOT_PENDING
    with _ROOM_SNAPSHOT_LOCK:
        if _ROOM_SNAPSHOT_REFRESHING:
            if force:
                _ROOM_SNAPSHOT_PENDING = True
            return
        _ROOM_SNAPSHOT_REFRESHING = True
    threading.Thread(target=_room_snapshot_worker, daemon=True).start()


def _today_context() -> str:
    """Chris's day, in one parenthesis, riding with the room snapshot. The
    same facts the live persona and the morning brief speak from."""
    personal_block = ""
    try:
        from homectl import personal
        personal_block = personal.context()
    except Exception:
        pass
    try:
        line = today.inline()
    except Exception:
        line = ""
    return ((" (Today: " + line + ")") if line else "") + (
        "\n" + personal_block if personal_block else "")


def _room_snapshot() -> str:
    """Return cached room truth, naming stale data instead of laundering it."""
    with _ROOM_SNAPSHOT_LOCK:
        value = _ROOM_SNAPSHOT_VALUE
        fetched_at = _ROOM_SNAPSHOT_AT
    age = time.time() - fetched_at
    if not value or age > ROOM_SNAPSHOT_MAX_AGE:
        _schedule_room_snapshot_refresh()
    if not value:
        return "Room state is refreshing; no cached snapshot is available."
    if age > ROOM_SNAPSHOT_MAX_AGE:
        return (f"STALE room snapshot ({age:.0f}s old; refresh in progress): "
                f"{value}")
    return value


def _room_brightness() -> int | None:
    """How bright the room is now, from the cached line, or None if it is dark.

    "Make the lights brighter" is a step and a step needs a starting point.
    The snapshot is refreshed after every command that moves a light, so it
    is nearly always current, and a second-old read is worth far more here
    than the round trip to three bulbs that a live read would cost.
    """
    import re as _re
    value = _room_snapshot()
    if value.startswith("STALE") or value.startswith("Room state"):
        return None
    levels = [int(n) for n in _re.findall(r"(\d{1,3})%", value)]
    return max(levels) if levels else None


def _room(room: str | None = None, screen: bool = True) -> dict:
    """Every light and how it looks right now, in one call. The phone panel
    paints itself from this and nothing else, and the living room page paints
    itself from this with `room` set, which is the only thing it ever sees."""
    out = lights.snapshot(room=room)
    # `at` is an epoch float, which is the right thing for the phone panel
    # and unreadable to the model that calls this on nearly every turn. It
    # answered "6:28 AM, you're up early" at half past eleven at night,
    # because its own clock is UTC and nothing here was in local words.
    out_room = {"now": ambient.now_line(), "lights": out,
                "scene": scenes.current(room), "at": time.time()}
    if screen:
        # What the TV is doing, so "what are you doing?" is answered from
        # the screen's own record rather than from memory of intent. Left
        # out for a guest: the living room page has no business reporting
        # what is on the screen in Chris's bedroom.
        out_room["screen"] = stage.summary()
    return out_room


def _tv_action(b: dict) -> dict:
    act = b.get("action", "status")
    if act == "status":
        return firetv.status()
    if act == "home":
        return _go_home_action()
    # Checked here as well as inside firetv, because "on" answers optimistically
    # and hands the work to a thread. The guard in firetv.on() still refuses, so
    # the hardware was never at risk, but the caller was told it worked. A lie
    # about the television is how Burse ends up reporting a screen he never
    # touched.
    if act in ("on", "off", "input", "app", "page", "fire_home",
               "volume_up", "volume_down", "mute") and tvlock.locked():
        return tvlock.refuse(act)
    if act in ("on", "input", "app", "page", "fire_home"):
        _tv_acted()
    watch = TVWATCH["bedroom"]
    if act == "on":
        # Waking a dark panel and landing HDMI 2 takes seconds of hardware
        # time that no caller can shorten. The voice lane has always
        # answered first and let it land; the phone panel and the tv tool now
        # do the same, so a button press feels instant instead of hanging.
        # Pass wait=true when the answer actually depends on where it landed.
        # Every phone sees "Waking" at once (homectl/tvwatch.py).
        if b.get("wait"):
            with watch.acting("on"):
                return _bedroom_wake()

        def wake() -> None:
            with watch.acting("on"):
                _bedroom_wake()
        threading.Thread(target=wake, daemon=True).start()
        return {"ok": True, "tv": "on", "landing": True,
                "note": "waking and switching to the Mini in the background"}
    if act == "off":
        # The phone's power key comes here, not through the remote's batch,
        # so the bedroom's sleep timer is cancelled here too.
        if "remote" in _TVOS:
            _TVOS["remote"]._sleep(0)
        t0 = time.time()
        with watch.acting("off"):
            got = firetv.power(False)
        _tv_note("bedroom", "off", got, t0)
        return got
    if act == "fire_home":
        return firetv.home()
    if act in ("volume_up", "volume_down", "mute"):
        return firetv.volume(act.replace("volume_", ""))
    if act == "input":
        # The app's own input buttons. A finger on one of them is the whole
        # permission: this is the door Chris keeps when the rest are shut.
        value = str(b.get("value", "mini"))
        with watch.acting("input", value):
            return firetv.switch_input(value, asked=True)
    if act == "app":
        return firetv.launch(b.get("value", ""))
    if act == "page":
        return firetv.show_page(b.get("value", ""))
    if act == "page_close":
        return firetv.close_page()
    if act == "brightness":
        level = _tv_brightness_level(b.get("value"))
        if isinstance(level, dict):
            return level
        if level is not None:
            # A level he picks is his: Night's saved level must not put the
            # old one back at his next press (_tvos_lift_black).
            config.mutate_state(lambda state: state.pop("tv_brightness_saved", None))
        return firetv.brightness(level)
    raise ValueError(f"Unknown tv action {act!r}")


def _go_home_action() -> dict:
    """Publish Jarvis Home now; wake, select HDMI 2, and force the browser
    home off-thread.

    Publishing state alone is not enough: if the kiosk tab has navigated to a
    full page (a YouTube video), that tab no longer polls /tv/state, so it
    never sees "home". _home_offthread drives the browser directly, closing
    the video and bringing the home tab back in front.
    """
    # asked, but not wake: the hardware half runs off-thread below, because
    # publishing home has to be instant and a cold picker walk is not.
    shown = _stage_home(asked=True)
    _tv_acted()
    threading.Thread(target=_home_offthread, daemon=True).start()
    return {"ok": True, "screen": "home",
            "stage_version": shown["version"], "started": True}


def _home_offthread() -> None:
    """Force the OS home tab in front, then wake + HDMI 2.

    Browser first: closing the video and showing home over CDP is instant,
    and that is what "go home" means to Chris. The panel wake and input
    switch can be slow (a cold picker walk is ~20 s), and usually there is
    nothing to do anyway because he is already watching on HDMI 2. Doing the
    slow hardware step first left the video up for 20 s and read as broken."""
    try:
        kiosk.go_home(f"http://127.0.0.1:{PORT}/os")
    except Exception as e:
        print(f"go_home: {e}", file=sys.stderr)
    _ensure_stage(asked=True)


def _music_action(b: dict) -> dict:
    """Spotify over HTTP, so every surface reaches it the same way. The MCP
    tool and the voice fast lanes already had this; the live session needs it
    over the wire when it runs off the Mini."""
    act = b.get("action", "")
    value = str(b.get("value", "") or "")
    from homectl import musiccurator
    if act == "library":
        return musiccurator.library(value, offset=b.get("offset", 0))
    if act in ("next", "play") and voice_intents.is_music_change_request(b.get("heard", "")):
        act, value = "curate", ""
    dev = spotify.music_device()
    if act == "curate":
        return musiccurator.curate(value, device=dev)
    if act == "play":
        return spotify.play(query=value, device=dev)
    if act == "playlist":
        return spotify.play(playlist=value, device=dev)
    if act == "podcast":
        return spotify.play_show(value, device=dev)
    if act == "resume":
        return spotify.play(device=dev)
    if act == "pause":
        return spotify.pause()
    if act == "next":
        return spotify.skip()
    if act == "previous":
        return spotify.skip(back=True)
    if act == "volume":
        return spotify.set_volume(int(value or "50"))
    if act == "current":
        return spotify.current()
    if act == "devices":
        return spotify.devices()
    if act == "playlists":
        return spotify.my_playlists()
    if act == "bridge":
        # The room's own player, so "why is the HomePod quiet" has an answer
        # that is read rather than guessed.
        return airmusic.status()
    if act == "bridge_start":
        return airmusic.start()
    if act == "bridge_stop":
        return airmusic.stop()
    raise ValueError(f"Unknown music action {act!r}")


BRIEF_RE = (r"(?:whats |what s |give me |read me |run |tell me |do )?"
            r"(?:my |the )?(?:morning |daily )?(?:brief|briefing|rundown)"
            r"(?: me)?(?: please)?")

FAST_FILLER = (r"(?:hey |ok |okay |please |jarvis |so |now |can you |could you "
               r"|can we |would you |lets |let s )*")
# Spoken names that are not a preset's own name.
FAST_SCENE_ALIASES = {"deepwork": "deep_work", "winddown": "wind_down",
                      "blackout": "night", "black out": "night",
                      "lights out": "night", "pitch black": "night",
                      "go dark": "night", "go completely black": "night"}

_LEVEL_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_LEVEL_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
               "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_LEVEL_WORD_RE = (
    r"one hundred|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
    r"(?: (?:one|two|three|four|five|six|seven|eight|nine))?"
    r"|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
    r"|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
)


def _brightness_level(value: str) -> int:
    if value.isdigit():
        return min(100, int(value))
    if value == "one hundred":
        return 100
    words = value.split()
    if words[0] in _LEVEL_TENS:
        return _LEVEL_TENS[words[0]] + (_LEVEL_UNITS.get(words[1], 0)
                                        if len(words) > 1 else 0)
    return _LEVEL_UNITS[value]


# `watch`'s verbs in the panel's words. The two surfaces grew up apart and
# named the same four things differently; this is the whole difference.
_WATCH_TO_MEDIA = {"play": "play", "pause": "pause", "mute": "mute",
                   "unmute": "unmute",
                   "forward": "forward", "back": "back"}


def _watch_wait_for_results(seconds: float = 12.0) -> dict:
    """Hold until the panel has something countable on it.

    stage_search and stage_pick are two calls when a model makes them, seconds
    apart, and the page loads in the gap. Made back to back they race, and
    picking from a page that has not painted returns nothing with no hint that
    timing was the problem. So wait for the thing we are about to count.
    """
    deadline = time.time() + seconds
    seen = {}
    while time.time() < deadline:
        seen = _panel_where()
        if seen.get("ok") and int(seen.get("countable") or 0) > 0:
            return seen
        time.sleep(0.4)
    return seen


def _watch_on_panel(action: str, value: str, b: dict) -> dict:
    """`watch`, carried out by the stage panel instead of a Chrome kiosk.

    The television stopped being a Chrome kiosk when BurseStage took it, so
    `kiosk.present()` has been false ever since and `tools_here()` was
    stripping `watch` from the model entirely. It did not then say it could
    not play a video; it reached for whatever was left. Asked for one three
    times in ten minutes it answered with a Spotify podcast twice and a Google
    search once, and each time nothing appeared and Chris asked again.

    The panel can already do every one of these. It searches YouTube, it picks
    a result, it plays and pauses and seeks, and it fills the screen. So the
    tool stays and the surface underneath it changes, which is the fix; the
    two attempts before this one edited tool descriptions and neither worked,
    because the tool was never in the list to be described.
    """
    if action == "youtube":
        if not value:
            # No topic: _panel_search opens the site. Delegated rather than
            # repeated, because the first version of this rule lived here and
            # the bedroom never reached it: the model asks for browse with
            # stage_search, which goes straight to _panel_search.
            return _panel_search({"site": "youtube", "size": "full",
                                  "at": "center"})
        found = _panel_search({"site": "youtube", "value": value,
                               "size": "full", "at": "center"})
        if not found.get("ok"):
            return found
        ready = _watch_wait_for_results()
        if not ready.get("ok") or not int(ready.get("countable") or 0):
            # Say which half worked. "It did not play" sends the model back to
            # the search it already did right.
            return {"ok": False, "searched": value[:80],
                    "why": "the results are on screen but nothing countable "
                           "came back, so I did not pick one",
                    "note": "the panel is open; stage_pick or stage_read it."}
        # By what he asked for, never by position. The first countable thing
        # on a YouTube results page is the "Subscribe" button: nth=1 selected
        # it, the irreversible-control gate refused to click it, and the
        # search that had worked perfectly ended in a refusal about
        # subscribing. `like` matches on the words instead, which is both what
        # Chris said and what the video is called.
        #
        # A Short never counts unless he said "short": the shelf of them sits
        # between the first and second real result with the search words in
        # every title, and it won the word match every time (_IS_A_SHORT).
        shorts = bool(_ASKS_FOR_SHORTS.search(value))
        picked = _panel_pick({"like": value, "shorts": shorts})
        if not picked.get("ok"):
            # Position as a second try, since a title rarely repeats the query
            # exactly. The first countable thing is the first real video now
            # that adverts, channels and Shorts are out of the count.
            picked = _panel_pick({"nth": 1, "shorts": shorts})
        if not picked.get("ok"):
            return {**picked, "searched": value[:80],
                    "note": "the search worked and the results are up; only "
                            "choosing one failed. stage_read to see them."}
        # The observation, not the click. `landed` rode back on the click;
        # a click that reached anything but a video page is not "playing".
        landed_kind = picked.get("landed_kind") or ""
        landed_url = picked.get("landed") or ""
        title = (picked.get("landed_title") or picked.get("clicked")
                 or ready.get("title", ""))[:80]
        if landed_kind and landed_kind != "video":
            return {"ok": False, "searched": value[:80],
                    "clicked": picked.get("clicked", ""),
                    "landed": landed_url, "landed_kind": landed_kind,
                    "why": f"I clicked {picked.get('clicked', '')!r} and the "
                           f"screen went to a {landed_kind} page, not a video",
                    "note": "say that plainly; stage_read to see what is up."}
        # It is playing, and nothing will touch the screen again until it
        # ends. Without this the browser's one-minute idle clock (2026-09-08)
        # collects the video a minute in.
        stage.hold()
        out = {"ok": True, "playing": title, "on": "the screen",
               "landed": landed_url,
               "note": "playing on the TV, the screen Chris is looking at. "
                       "play, pause, forward, back and mute all work."}
        if _IS_A_SHORT.search(landed_url):
            out["short"] = True
            out["note"] = "this is a Short, because he asked for one. " + out["note"]
        return out
    if action == "page":
        if not value:
            return {"ok": False, "why": "say which page"}
        out = _stage_show({"kind": "panel", "src": value,
                           "size": "full", "at": "center"})
        return {"ok": True, "showing": (out.get("payload") or {}).get("src", "")}
    if action == "stage":
        return _panel_close({})
    if action == "status":
        return _panel_where()
    if action == "fullscreen":
        # The reason rides through, or the route clamps full back to half and
        # the answer becomes "It's full screen." over a half panel.
        return _stage_show({"kind": "move", "size": "full", "at": "center",
                            "because": b.get("because", "")})
    if action == "captions":
        return {"ok": False, "why": "the panel has no captions control yet",
                "the_real_ones": ["play", "pause", "forward", "back", "mute",
                                  "fullscreen", "youtube", "page", "stage"]}
    verb = _WATCH_TO_MEDIA.get(action)
    if not verb:
        return {"ok": False, "why": f"I cannot {action!r} on the stage",
                "the_real_ones": sorted(_WATCH_TO_MEDIA) + ["youtube", "page",
                                                            "fullscreen",
                                                            "status", "stage"]}
    return _panel_media({"verb": verb, "seconds": b.get("seconds") or 30})


def _said(out: dict, fallback: str = "") -> str:
    """The sentence a fast lane speaks: the action's own, else its reason,
    else a word. A refusal with no words would fall through to the model
    and be answered twice."""
    return (out.get("say") or out.get("said") or out.get("why")
            or fallback or ("Done." if out.get("ok") else "That did not work."))


def _project_action(b: dict | None = None) -> dict:
    """Where he left off, and what he says about a project.

    One function behind the fast lane, the route and both live doors, like
    `_weather_action`. `where` shows the card and returns the sentence; the
    rest write one line to the project's record and return a short
    confirmation. Nothing here is guessed: the answer is the record.
    """
    b = b or {}
    action = (b.get("action") or "where").strip().lower()
    name = (b.get("project") or "").strip() or None
    if action in ("where", "where_was_i", "resume"):
        w = projects.where_was_i(name)
        if not w.get("ok"):
            return w
        if b.get("show", True):
            try:
                w["shown"] = _stage_show({"kind": "text", **w["screen"],
                                          "because": "Chris asked where he was",
                                          "wake": bool(b.get("wake", True))})
            except Exception as e:
                w["shown"] = {"ok": False, "why": str(e)}
        w["say"] = w["said"]
        return w
    return projects.act(b)


def _queue_landed(item: dict, wait_s: float = 8.0) -> dict:
    """What the screen says it is showing, written onto the queue item.

    Read after the fact, never assumed: a page that failed to load and a
    video that is playing look the same from the request. Also how a search
    item learns its real URL, so it is a link next time.
    """
    deadline = time.time() + wait_s
    where = {}
    while time.time() < deadline:
        where = _panel_where()
        if where.get("ok") and where.get("url") and not \
                (item.get("url") and where["url"].startswith("about:")):
            break
        time.sleep(0.5)
    if where.get("ok"):
        tvqueue.landed(url=where.get("url") or "", title=where.get("title") or "")
    return where


def _queue_play(item: dict) -> dict:
    """Put one queue item on the screen and say what landed."""
    if item.get("url"):
        src = tvqueue.play_url(item)
        out = _stage_show({"kind": "panel", "src": src, "size": "full",
                           "at": "center", "because": "the TV queue",
                           # He asked to watch something. That is a request
                           # for the television, so it takes the input even
                           # from a programme already playing.
                           "asked": True})
        if not out.get("ok", True) and out.get("why"):
            return {"ok": False, "why": out["why"], "item": item,
                    "say": f"I could not open {tvqueue.label(item)}: {out['why']}."}
        where = _queue_landed(item)
        # A video page opened by navigation does not always start on its
        # own. Asking it to play costs nothing when it already is.
        played = _panel_media({"verb": "play"}) if where.get("kind") == "video" else {}
        if played.get("ok"):
            tvqueue.note_position(played.get("at"), played.get("length"))
    else:
        out = _watch_on_panel("youtube", item.get("query") or "", {})
        if not out.get("ok"):
            return {**out, "item": item,
                    "say": f"I could not find {tvqueue.label(item)}: "
                           f"{out.get('why') or 'the search did not land'}."}
        where = _queue_landed(item)
        played = {}
    _tv_acted()
    cur = tvqueue.now() or item
    title = where.get("title") or tvqueue.label(cur)
    say = f"Playing {tvqueue.label(cur)}."
    left = len(tvqueue.items())
    if left:
        say += f" {left} more in the queue."
    return {"ok": True, "playing": tvqueue.label(cur), "landed": title,
            "landed_url": where.get("url", ""), "left": left,
            "position": played.get("at"), "say": say}


def _queue_action(b: dict | None = None) -> dict:
    """The TV queue, one door for all of them.

    Voice, phone and screen all come through here, which is what makes the
    three agree. Playing goes through the stage panel and reads back where
    it landed. `clear` needs a spoken yes, carried as `confirm`.
    """
    b = b or {}
    action = (b.get("action") or "show").strip().lower()
    what = (b.get("what") or b.get("value") or "").strip()
    which = (b.get("which") or what or "").strip()
    if action == "add":
        if not what or what.lower() in ("this", "that", "this page", "this video",
                                        "the current page", "what's on"):
            # "Queue this": the page that is open on the stage.
            where = _panel_where()
            if not where.get("ok") or not where.get("url"):
                return {"ok": False, "why": "nothing is open on the screen to "
                                            "queue; say a link or a search"}
            out = tvqueue.add(where["url"], position=b.get("position") or "end",
                              source="screen", title=where.get("title") or "")
        else:
            out = tvqueue.add(what, position=b.get("position") or "end",
                              source=b.get("source") or "voice")
        _stage_queue_card(quiet=True)
        return out
    if action in ("show", "list"):
        card = tvqueue.screen()
        shown = None
        if b.get("show", True):
            shown = _stage_queue_card()
        return {"ok": True, **tvqueue.state(), "say": tvqueue.spoken_list(),
                "screen": card, "shown": shown}
    if action in ("next?", "whats_next", "peek"):
        return {"ok": True, "items": tvqueue.items()[:3], "say": tvqueue.spoken_next()}
    if action in ("play", "start"):
        item = tvqueue.take(which if which and which.lower() not in ("queue", "the queue") else "")
        if not item:
            return {"ok": False, "why": "the queue is empty" if not tvqueue.items()
                    else f"nothing in the queue matches {which!r}",
                    "say": "The queue is empty." if not tvqueue.items()
                    else f"I do not have {which} in the queue."}
        return _queue_play(item)
    if action in ("next", "skip"):
        if not tvqueue.items():
            tvqueue.finish()
            return {"ok": False, "why": "nothing left in the queue",
                    "say": "That was the last one."}
        return _queue_play(tvqueue.take())
    if action in ("pause", "resume", "toggle"):
        verb = {"resume": "play"}.get(action, action)
        out = _panel_media({"verb": verb})
        if out.get("ok"):
            tvqueue.note_position(out.get("at"), out.get("length"))
        return out
    if action in ("now", "playing"):
        cur = tvqueue.now()
        if not cur:
            return {"ok": True, "now": None, "say": "Nothing from the queue is playing."}
        return {"ok": True, "now": cur, "say": f"{tvqueue.label(cur)}."}
    if action in ("resume_watching", "continue"):
        row = tvqueue.resumable()
        if not row:
            return {"ok": False, "why": "nothing unfinished on the record",
                    "say": "I have nothing unfinished to go back to."}
        if tvqueue.now() and row.get("id") == tvqueue.now().get("id"):
            out = _panel_media({"verb": "play"})
            return {**out, "say": f"Back to {tvqueue.label(row)}."}
        tvqueue.requeue(row, position="next")
        return _queue_play(tvqueue.take())
    if action in ("stop", "close", "done"):
        cur = tvqueue.now()
        if cur:
            paused = _panel_media({"verb": "pause"})
            if paused.get("ok"):
                tvqueue.note_position(paused.get("at"), paused.get("length"))
        tvqueue.finish()
        _panel_close({})
        return {"ok": True, "say": "Stopped." if cur else "Nothing was playing."}
    if action == "remove":
        out = tvqueue.remove(which)
        _stage_queue_card(quiet=True)
        return out
    if action == "move":
        out = tvqueue.move(which, b.get("to") or "next")
        _stage_queue_card(quiet=True)
        return out
    if action in ("play_next", "up_next"):
        out = tvqueue.move(which, "next")
        _stage_queue_card(quiet=True)
        return out
    if action == "clear":
        out = tvqueue.clear(confirm=bool(b.get("confirm")))
        if out.get("ok"):
            _stage_queue_card(quiet=True)
        return out
    if action in ("watched", "unwatched", "mark"):
        watched = action != "unwatched" and bool(b.get("watched", True))
        return tvqueue.mark(which, watched=watched)
    return {"ok": False, "why": f"I cannot {action!r} the queue",
            "the_real_ones": ["add", "show", "play", "next", "pause", "resume",
                              "stop", "remove", "move", "play_next", "clear",
                              "watched", "unwatched", "resume_watching", "now"]}


def _stage_queue_card(quiet: bool = False) -> dict | None:
    """The queue on the screen. `quiet` only refreshes a queue card that is
    already up, so adding an item never interrupts what is playing."""
    st = stage.state() or {}
    showing_queue = st.get("kind") == "text" and \
        str((st.get("payload") or {}).get("title", "")).startswith("TV queue")
    if quiet and not showing_queue:
        return None
    try:
        return _stage_show({"kind": "text", **tvqueue.screen(),
                            "because": "the TV queue", "wake": not quiet})
    except Exception as e:
        return {"ok": False, "why": str(e)}


def _weather_action(b: dict | None = None) -> dict:
    """The forecast, on the screen, with one sentence out loud.

    Chris asked for this in one sentence: "if I ask him to show the weather, I
    want him to pull up a forecast, not just tell me." A week of weather read
    aloud is forty words nobody can hold. The screen holds it for him.

    One function, so the fast lane, the route and the live tool cannot drift
    apart the way six other capabilities in this file already have.
    """
    b = b or {}
    data = weather.forecast(days=int(b.get("days") or 7))
    if not data.get("days"):
        return {"ok": False, "why": data.get("why", "no forecast"),
                "said": weather.spoken(data)}
    # A page, not a card deck. Chris asked twice and the second time he was
    # specific: "I want him to show me like a webpage regarding the weather."
    # A deck shows one card at a time on a timer, so the week is never on the
    # screen at once and he cannot glance at it. `web/weather.html` puts the
    # whole forecast in one frame, including the shape of the day as a row of
    # bars, which is the thing neither a card nor a sentence can carry.
    #
    # Ours rather than a weather site: merrysky renders beautifully and keeps
    # its units in localStorage, so the television would read Celsius forever.
    # This one is already in his palette and needs no cookie banner dismissed.
    shown = _stage_show({"kind": "panel", "src": WEATHER_PAGE,
                         "size": "full", "at": "center",
                         "because": "Chris asked to see the weather"})
    return {"ok": True, "said": weather.spoken(data), "shown": shown,
            "place": data.get("place"), "now": data.get("now"),
            "days": data["days"], "fresh": data.get("fresh"),
            "age_s": data.get("age_s")}


def _directions_action(b: dict | None = None) -> dict:
    """Google Maps on the stage, showing the route and how long it takes.

    Chris asked for the screen specifically: "pull up google maps so i can see
    how long it takes as well." A spoken "twelve minutes" is one number with
    no route, no traffic and no alternative, and it is gone the moment he
    stops listening.

    One function, so the fast lane, the route and the live tool cannot drift.
    """
    b = b or {}
    where = str(b.get("destination") or b.get("value") or "").strip()
    if not where:
        return {"ok": False, "why": "say where to", "said": "Where to?"}
    mode = maps.mode_for(b.get("mode"))
    url = maps.directions_url(where, mode, origin=b.get("origin"))
    shown = _stage_show({"kind": "panel", "src": url, "size": "full",
                         "at": "center",
                         "because": f"Chris asked how to get to {where}"})
    return {"ok": True, "said": maps.spoken(where, mode), "shown": shown,
            "destination": where, "mode": mode, "url": url,
            "from_home": not b.get("origin") and bool(maps.home())}


# Where the deck's pictures may come from. Not a proxy: an entry here is a
# decision, and homectl/wallpapers.py holds the same list.
#
# The last four are the news feeds' image CDNs (dashboard.NEWS_FEEDS), and
# they are here rather than on the page for a reason. Chris asked for a header
# image on 2026-09-02; hotlinked from the television the LA Times CDN answered
# with a 1x1 pixel, which `onload` calls a success, so the card drew a grey
# smear where a photograph should be. The same URL fetched from here returns a
# 138 KB JPEG. So the room fetches it and the page loads it from its own
# origin, like every other picture on the deck.
PHOTO_HOSTS = ("www.bing.com", "w.wallhaven.cc", "th.wallhaven.cc",
               "picsum.photos", "fastly.picsum.photos",
               "ca-times.brightspotcdn.com", "cdn.arstechnica.net",
               "images.mktw.net", "www.engadget.com",
               # the screensaver's Onion gag (dashboard.onion)
               "theonion.com")
_PHOTOS: dict = {}          # src -> (bytes, content type); the last few only
_PHOTOS_LOCK = threading.Lock()


def _fetch_photo(src: str) -> tuple[bytes, str]:
    """One of the deck's photographs, as bytes. Refuses any other host."""
    from urllib.parse import urlparse
    u = urlparse(src or "")
    if u.scheme != "https" or u.hostname not in PHOTO_HOSTS:
        raise ValueError("only the deck's photo hosts are served here")
    with _PHOTOS_LOCK:
        hit = _PHOTOS.get(src)
    if hit:
        return hit
    # A browser User-Agent, because wallhaven's image host answers anything
    # else with a flat 403 -- which on the television reads exactly like the
    # picture having been deleted.
    req = urllib.request.Request(src, headers={
        "User-Agent": wallpapers.UA, "Referer": "https://wallhaven.cc/"})
    with urllib.request.urlopen(req, timeout=25) as r:
        body = r.read()
        ctype = r.headers.get("Content-Type") or "image/jpeg"
    with _PHOTOS_LOCK:
        _PHOTOS[src] = (body, ctype)
        # One deck holds a photograph and four news pictures, and the next
        # repaint slides the news window rather than replacing it, so a cache
        # of four threw away every picture still on the screen.
        while len(_PHOTOS) > 16:
            _PHOTOS.pop(next(iter(_PHOTOS)))
    return body, ctype


def _stage_ack(b: dict) -> dict:
    """What the page drew, and what colour it was. The colour feeds the glow."""
    out = stage.ack(b)
    try:
        out["glow"] = glow.on_ack(b.get("glow"))
    except Exception as e:
        out["glow"] = {"ok": False, "error": str(e)}
    return out


def _glow_action(b: dict | None = None) -> dict:
    """"Match the TV" / "glow off". Flips the setting and acts on it now,
    so the light moves with the word rather than on the next ack."""
    on = bool((b or {}).get("on", True))
    settings.update({"glow": on})
    out = glow.refresh()
    return dict(out, on=on, said="Glow on." if on else "Glow off.")


def _feeder_action(b: dict | None = None) -> dict:
    """"Feed TJ", "give TJ two", "did TJ eat". The caps live in
    homectl/feeder, so no door can feed past them."""
    b = b or {}
    action = (b.get("action") or "feed").lower()
    if action == "status":
        return feeder.status()
    if action == "schedule":
        return feeder.schedule(refresh=bool(b.get("refresh")))
    if action == "set_schedule":
        return feeder.set_schedule(b.get("meals"), by=b.get("by") or "app")
    if action != "feed":
        # A word this room does not know must never drop food.
        return {"ok": False, "said": f"I do not know how to {action} the feeder."}
    return feeder.feed(b.get("portions", 1), by=b.get("by") or "voice")


# TJ's feeder on a clock (the audit of 2026-10-25): the drop record used to
# be copied only when someone opened the TJ tab, so no warning could come in
# time. Every few minutes this decides whether a copy is due (about ten
# minutes after a meal, and at least every three hours), looks at the feeder
# over the Wi-Fi every fifteen minutes, and writes what it found to
# var/feeder_watch.json. watchdog.py reads that file and tells Chris on
# Telegram, so the warning goes out even if this server is the thing broken.
FEEDER_WATCH_FILE = config.APP_DIR / "var" / "feeder_watch.json"
FEEDER_TICK_S = 300
FEEDER_SYNC_EVERY_S = 3 * 3600
FEEDER_AFTER_MEAL_S = 10 * 60
FEEDER_LOOK_EVERY_S = 15 * 60


def _feeder_sync_due(meals: list[dict], synced_at: float, now: float) -> bool:
    """A copy is due when the last one is three hours old, or a meal time
    plus ten minutes has passed since it."""
    if now - synced_at >= FEEDER_SYNC_EVERY_S:
        return True
    for m in meals:
        if not m.get("on"):
            continue
        try:
            hour, minute = (int(x) for x in str(m["time"]).split(":"))
        except (KeyError, ValueError):
            continue
        for back in (0, 1):
            day = datetime.fromtimestamp(now) - timedelta(days=back)
            due = day.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()
            if synced_at < due + FEEDER_AFTER_MEAL_S <= now:
                return True
    return False


def _tj_missed() -> dict:
    """{"tj_missed": "06:30"} while the feeder watch says a meal did not
    drop, for the red dot on the phone's TJ tab; {} otherwise. A file read,
    no call to the feeder."""
    try:
        row = json.loads(FEEDER_WATCH_FILE.read_text())
    except (OSError, ValueError):
        return {}
    late = row.get("missed")
    if time.time() - float(row.get("at") or 0) > 3600 or not isinstance(late, dict):
        return {}
    return {"tj_missed": str(late.get("time") or "")[:5]}


def _feeder_watch() -> None:
    synced_at = looked_at = 0.0
    seen: dict = {"online": None, "offline_since": None}
    while True:
        now = time.time()
        try:
            row: dict = {}
            if _feeder_sync_due(feeder.schedule()["meals"], synced_at, now):
                row = feeder.watch()
                synced_at = now
            if now - looked_at >= FEEDER_LOOK_EVERY_S:
                looked_at = now
                try:
                    feeder._read(feeder._device())
                    seen.update(online=True, offline_since=None)
                except Exception:
                    feeder._forget_ip()
                    seen["online"] = False
                    seen["offline_since"] = seen["offline_since"] or now
            if row or seen["online"] is not None:
                try:
                    old = json.loads(FEEDER_WATCH_FILE.read_text())
                except (OSError, ValueError):
                    old = {}
                old.update({k: v for k, v in row.items()})
                old.update(seen, at=now)
                FEEDER_WATCH_FILE.parent.mkdir(parents=True, exist_ok=True)
                FEEDER_WATCH_FILE.write_text(json.dumps(old))
        except Exception as e:
            print(f"feeder watch: {e}", file=sys.stderr)
        time.sleep(FEEDER_TICK_S)


# The living room TV's sleep timer. Kept here and not on the P3: the P3 can
# close its app, but only this machine can turn the TV off.
_LIVING_SLEEP: dict = {"at": None, "timer": None}
LIVING_SLEEP_MAX = 240
# How the last Off ended: True, False (the TV stayed lit), None (none yet).
_LIVING_OFF: dict = {"ok": None}
# How the last input press ended, and the input it asked for.
_LIVING_INPUT: dict = {"ok": None, "to": None}
# An Off or an input that the TV confirms within this answers with the TV's own word.
# A slower one answers "on its way" now and the phone hears the end from the
# live picture (TVWATCH). The TV took 4.4 s typical, 11 s in the slowest
# tenth, over 14 days to 2026-12-08 (night/BACKLOG.md, SP-01). One read of
# the TV costs 0.3 s, so no real TV confirms inside this. The dev profile's
# pretend TV does, and keeps the answer it always had.
LIVING_ANSWER_WITHIN = 0.15


def _living_tv_state(tv: dict | None = None) -> dict:
    """What the living room TV says about itself, plus what this machine
    knows about it: the sleep timer, and how the last wake ended."""
    out = dict(livingtv.status() if tv is None else tv)
    out["sleep_at"] = _LIVING_SLEEP["at"]
    out["wake"] = livingtv.wake_state()
    out["off"] = "failed" if _LIVING_OFF["ok"] is False else ""
    out["input_failed"] = _LIVING_INPUT["to"] if _LIVING_INPUT["ok"] is False else ""
    return out


def _answer_soon(work, within: float, then=None) -> dict | None:
    """Run `work` in a thread and give its answer if it lands within
    `within` seconds. None when it is still running: it runs on, and says
    how it ended through the live picture. `then` gets the real end, in
    the thread, however long it took: the record of presses writes it, so
    a TV that never went dark reads as "the TV said no", not a fast yes."""
    box: dict = {}
    done = threading.Event()

    def run() -> None:
        try:
            box["got"] = work()
        except Exception as e:
            box["got"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            done.set()
        if then:
            then(box["got"])
    threading.Thread(target=run, daemon=True, name="living-tv-press").start()
    return box.get("got") if done.wait(within) else None


def _living_tv_off_now() -> dict:
    """The Off itself, to its end. How it ended is written before the press
    mark clears, so the live picture's closing read carries it."""
    t0 = time.time()
    with TVWATCH["living"].acting("off"):
        _LIVING_OFF["ok"] = None
        try:
            got = livingtv.off()
        except Exception as e:
            got = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        _LIVING_OFF["ok"] = bool(got.get("ok"))
    _tv_note("living", "off", got, t0)
    if got.get("ok"):
        # What is playing on the P3 would play on into a dark TV. Not
        # waited for: a P3 that is off takes ten seconds to say so.
        threading.Thread(target=_living_actions, daemon=True, kwargs={"via": "tv_off"},
                         args=([{"type": "media", "verb": "pause"}],)).start()
    return got


def _living_tv_input_now(value: str) -> dict:
    """The input press itself, to its end, written like the Off's."""
    with TVWATCH["living"].acting("input", value):
        _LIVING_INPUT.update(ok=None, to=value)
        try:
            got = livingtv.switch(value)
        except Exception as e:
            got = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        _LIVING_INPUT["ok"] = bool(got.get("ok"))
    if not got.get("ok"):
        print(f"living tv: input {value} failed: {got.get('error') or got}")
    return got


def _living_sleep(minutes: int) -> dict:
    """Off in N minutes: the app closes and the TV goes dark. 0 cancels."""
    timer = _LIVING_SLEEP["timer"]
    if timer:
        timer.cancel()
    _LIVING_SLEEP.update(at=None, timer=None)
    if not minutes:
        return {"ok": True, "message": "Sleep timer off", "sleep_at": None}
    if not livingtv.paired():
        return {"ok": False, "error": "Connect the living room TV first."}
    timer = threading.Timer(minutes * 60, _living_sleep_now)
    timer.daemon = True
    _LIVING_SLEEP.update(at=time.time() + minutes * 60, timer=timer)
    timer.start()
    return {"ok": True, "message": f"TV off in {minutes} min", "sleep_at": _LIVING_SLEEP["at"]}


def _living_sleep_now() -> None:
    _LIVING_SLEEP.update(at=None, timer=None)
    try:
        _living_actions([{"type": "home"}])
    except Exception as e:
        print(f"living tv sleep: home failed: {e}", flush=True)
    got = livingtv.off()
    print(f"living tv sleep: off {'ok' if got.get('ok') else got.get('error')}", flush=True)


# Presses that put something new on the living room TV. The bedroom turns
# its TV to the Mini for these (`asked=True`); the living room turns its TV
# to the Jarvis PC, and wakes it when it is off.
LIVING_TAKES_TV = frozenset({"launch", "open", "lightsync", "ultra", "game"})


def _living_tv_follow(actions) -> bool:
    """After the P3 took a press: if it opened something, bring the TV itself
    to the Jarvis screen. Not waited for, and nothing happens for a TV that
    was never connected. True when the TV was asked."""
    if isinstance(actions, (bytes, str)):
        try:
            actions = json.loads(actions).get("actions")
        except (ValueError, AttributeError):
            return False
    if not isinstance(actions, list):
        return False
    if not any(isinstance(a, dict) and a.get("type") in LIVING_TAKES_TV for a in actions):
        return False
    if not livingtv.paired():
        return False
    threading.Thread(target=livingtv.show_jarvis, daemon=True).start()
    return True


def _living_tv_action(b: dict | None = None, on_end=None) -> dict:
    """The living room TV itself, a Fire TV: power, the input, the sleep timer
    and the one-time pairing. The bedroom's `_tv_action`, for the other TV.

    Every action here follows a press on the phone remote. Nothing calls it
    on a timer but the sleep timer a press set. An unknown action does
    nothing."""
    b = b or {}
    action = str(b.get("action") or "status").lower()
    if action == "status":
        return _living_tv_state()
    _living_touched()
    if action == "pair":
        # The first time, the TV asks to allow this machine and waits a minute.
        return _living_tv_state(livingtv.pair())
    if action == "on":
        if not livingtv.paired():
            return _living_tv_state(livingtv.on())
        _living_sleep(0)
        watch = TVWATCH["living"]
        if b.get("wait"):
            with watch.acting("on"):
                return _living_tv_state(livingtv.on())
        # A TV takes a few seconds from the wake key to its picture.
        # The press is answered now, and every phone sees it land
        # (homectl/tvwatch.py).

        def wake() -> None:
            t0 = time.time()
            with watch.acting("on"):
                got = livingtv.on()
            _tv_note("living", "on", got, t0)
        threading.Thread(target=wake, daemon=True).start()
        return {"ok": True, "tv": "on", "landing": True}
    if action == "off":
        _living_sleep(0)
        if b.get("wait"):
            # Leave home and All off act on the answer (the living room
            # lights go off only with its TV), so they wait for the end.
            return _living_tv_state(_living_tv_off_now())
        got = _answer_soon(_living_tv_off_now, LIVING_ANSWER_WITHIN, then=on_end)
        if got is not None:
            return _living_tv_state(got)
        # Still going: the picture with the press mark on it, so the phone
        # keeps "Turning off" until the TV says dark or "off": "failed".
        return {**TVWATCH["living"].seen(), "ok": True, "landing": True,
                "_ends_later": True}
    if action == "input":
        value = str(b.get("value") or "")
        if not re.fullmatch(r"[A-Za-z0-9_]{1,24}", value):
            return {"ok": False, "error": "The TV has no input called that."}
        got = _answer_soon(lambda: _living_tv_input_now(value), LIVING_ANSWER_WITHIN,
                           then=on_end)
        if got is not None:
            return _living_tv_state(got)
        # Still going: the phone keeps the input lit until the TV shows it
        # or says "input_failed".
        return {**TVWATCH["living"].seen(), "ok": True, "landing": True,
                "_ends_later": True}
    if action == "sleep":
        try:
            minutes = int(b.get("minutes") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Sleep takes minutes."}
        if not 0 <= minutes <= LIVING_SLEEP_MAX:
            return {"ok": False, "error": f"Sleep takes 0 to {LIVING_SLEEP_MAX} minutes."}
        return _living_sleep(minutes)
    if action == "brightness":
        # The phone's slider (Chris, 2026-10-16). No value only reads.
        level = _tv_brightness_level(b.get("value"))
        if isinstance(level, dict):
            return level
        return livingtv.brightness(level)
    return {"ok": False, "error": f"Unknown living room TV action {action!r}."}


def _tv_brightness_level(value) -> int | None | dict:
    """The slider's level: None to only read, a whole number from 10 to 255,
    or the refusal to send back."""
    if value is None or str(value).strip() == "":
        return None
    try:
        level = int(value)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Brightness takes 10 to 255."}
    if isinstance(value, bool) or not 0 <= level <= 255:
        return {"ok": False, "error": "Brightness takes 10 to 255."}
    return level


def _settings_action(b: dict) -> dict:
    values = settings.update(b)
    if "glow" in b:
        glow.refresh()
    return {"ok": True, "values": values}


def _echo_action(b: dict | None = None) -> dict:
    """/echo Steven 🔥, from the Telegram bot or anywhere else.

    Three things at once: the word and the emoji scattered across the screen,
    the word said in eight octaves, and a light hit on every take. The
    screen goes up first and synchronously, so the Telegram reply can say
    what is on it; the sound and the lights run off-thread in homectl/echo.
    """
    b = b or {}
    parsed = echo_mod.parse(b.get("text") or f"{b.get('word', '')} {b.get('emoji', '')}")
    word, emoji = parsed["word"], parsed["emoji"]
    if not word and not emoji:
        return {"ok": False, "why": "say a word: /echo Steven 🔥",
                "said": "Echo what?"}
    shown = _stage_show({"kind": "echo", "word": word, "emoji": emoji,
                         "hold": echo_mod.hold_for(word)})
    started = echo_mod.start(word, emoji)
    label = " ".join(x for x in (word, emoji) if x)
    return {"ok": True, "word": word, "emoji": emoji,
            "takes": started["takes"], "seconds": started["seconds"],
            "stage_version": shown.get("version"),
            "said": f"{label}, {started['takes']} times." if word
            else f"{label} everywhere."}


def _watch_action(b: dict) -> dict:
    """Video and web pages on the TV.

    Through the Chrome kiosk when there is one, and through the stage panel
    when there is not, which on this machine is always: BurseStage owns the
    television now. See _watch_on_panel.
    """
    action = (b.get("action") or "").strip().lower()
    value = (b.get("value") or "").strip()
    if not kiosk.present():
        out = _watch_on_panel(action, value, b)
        if out.get("ok"):
            _tv_acted()
        return out
    if action == "youtube":
        out = sites.youtube(value)
    elif action == "page":
        out = sites.page(value)
    elif action == "stage":
        out = sites.stage()
    elif action == "status":
        out = sites.now()
    else:
        out = sites.control(action)
    if out.get("ok") or out.get("showing"):
        _tv_acted()
    return out


def _browse_action(b: dict) -> dict:
    """Read and operate a page on the TV. The safety gates live in
    homectl/browse.py, deliberately in code rather than in the prompt."""
    action = (b.get("action") or "").strip().lower()
    value = (b.get("value") or "").strip()
    ref = (b.get("ref") or "").strip()
    if action == "open":
        out = browse_mod.open_url(value) if value else {"error": "no url"}
    elif action == "read":
        out = browse_mod.read()
    elif action == "scroll":
        out = browse_mod.read(scroll=value or "down")
    elif action == "back":
        out = browse_mod.back()
    elif action == "click":
        out = (browse_mod.click(ref, confirm=bool(b.get("confirm")))
               if ref else {"error": "say which ref"})
    elif action == "type":
        out = browse_mod.type_text(value, ref=ref, enter=bool(b.get("enter")))
    else:
        out = {"error": f"unknown action {action!r}"}
    if not out.get("error"):
        _tv_acted()
    return out


def _scene_phrases() -> dict:
    """Every saved look is speakable by its own name, so a preset Chris makes
    on his phone becomes a voice command the moment he saves it."""
    phrases = {}
    try:
        for preset in presets.all_presets():
            phrases.setdefault(preset["name"].replace("_", " "), preset["name"])
            label = preset["label"].strip().lower()
            if len(label) >= 3:
                phrases.setdefault(label, preset["name"])
    except Exception:
        pass
    for phrase, name in FAST_SCENE_ALIASES.items():
        phrases.setdefault(phrase, name)
    return phrases
FAST_SPEECH_PREWARM = [
    "Lights on.", "Lights off.", "Blue.", "Green.", "Pink.", "White.",
    "Brightness 25.", "Brightness 90.", "TV on.", "TV off.", "Paused.",
    "Skipped.", "Back one.", "Resumed.", "Cleared.", "Clock is up.",
    "Home.", "I'm up.",
    "Goodnight.", "Morning.",
]


def _wake_screen() -> dict:
    """Turn Jarvis on: TV awake, Mini input, his face, panel back to normal.

    Night mode pins the panel at its floor, so an explicit "turn on" also hands
    the saved level back; the lights and the scene are left exactly as they are.
    """
    out: dict = {}
    saved = config.mutate_state(
        lambda state: state.pop("tv_brightness_saved", None))
    if saved is not None:
        try:
            out["brightness"] = firetv.brightness(saved)
        except Exception as e:
            out["brightness"] = {"ok": False, "error": str(e)}
    stage.show("face")
    # The stage state is already right, so the TV work (wake, picker, kiosk)
    # runs off-thread: "I'm up." must not wait on a 4K panel booting.
    _tv_acted()              # stamped now, so the wake watcher stays out of it
    threading.Thread(target=lambda: _ensure_stage(asked=True),
                     daemon=True).start()
    return out


def _speaking_now() -> bool:
    """True while Jarvis's own voice may still be in the room."""
    try:
        return time.time() < float((config.APP_DIR / "var" /
                                    "speaking_until").read_text())
    except Exception:
        return False


def _speak_opener() -> None:
    """Compose the real greeting and say it once "I'm up." has left the room.
    The brain takes a few seconds, which is exactly the gap that makes the
    two-part answer sound like a person collecting their thoughts."""
    text = _wake_greeting()
    for _ in range(60):
        if not _speaking_now():
            break
        time.sleep(0.25)
    try:
        speech.announce(text)
    except Exception as e:
        print(f"wake opener: {e}", file=sys.stderr)


def _wake_greeting() -> str:
    """Jarvis opening a conversation instead of answering one. His reply is
    spoken, which opens the follow-up window, so Chris can just talk back."""
    try:
        room = _room_snapshot() + " " + _screen_line() + _today_context()
    except Exception:
        room = ""
    text = ambient.brain(
        "Chris just turned you on in the bedroom and your face is up on the "
        "TV. Open the conversation yourself: greet him in at most two short "
        "spoken sentences, work in anything he would actually want right now, "
        "and end with one question worth answering. No lists, no markdown. "
        "(Room right now: " + room + ")", timeout=25.0)
    return text or "I'm up. What are we doing?"


def _light_lanes(q: str, the: str, bedroom: bool = True) -> str | None:
    """The lights lanes: on and off, a colour, a level, dimmer or brighter,
    and mixed colours. "All" with no room named is the room he is asking
    from (config.here), so the same words work in either room. Returns the
    short answer, or None when the sentence is not about the lights."""
    import re as _re
    m = (_re.fullmatch(FAST_FILLER + r"(?:turn |switch |power )?" + the +
                       r"lights? ?(?:all )?(on|off)(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?:turn|switch|power) ?(on|off) ?" + the +
                       r"lights?(?: please)?", q))
    if m:
        lights.set_light("all", on=(m.group(1) == "on"))
        return f"Lights {m.group(1)}."

    # The colour is whatever he said, handed to parse_colour rather than picked
    # from a list of words baked into this regex. That list was 17 names, so
    # "make the lights turquoise" fell through to the model and came back as a
    # coin flip. Anything parse_colour cannot read falls through to the rules
    # below (brightness, dim/brighten) and then to the model, as before.
    m = _re.fullmatch(FAST_FILLER + r"(?:turn |make |set |change )?" + the +
                      r"lights? ?(?:to |into )?([a-z0-9# ,]+?)(?: please)?", q)
    if m:
        want = m.group(1).strip()
        try:
            lights.parse_colour(want)
        except ValueError:
            want = None
        if want:
            lights.set_light("all", on=True, color=want)
            return f"{want.capitalize()}."

    m = _re.fullmatch(
        FAST_FILLER + r"(?:set |change )?" + the +
        r"(?:lights? brightness ?(?:to |at )?"
        r"|lights? (?:to |at )"
        r"|brightness ?(?:to |at )?)(\d{1,3}|" + _LEVEL_WORD_RE + r") ?"
        r"(?:%|percent)?"
        r"(?: please)?", q)
    if m:
        level = _brightness_level(m.group(1))
        if level == 0:
            # Govee's brightness range starts at one. In room language zero
            # percent means dark, so make it a real power-off instead of
            # silently turning every light on at one percent.
            lights.set_light("all", on=False)
            return "Lights off."
        lights.set_light("all", on=True, brightness=level)
        return f"Brightness {level}."

    # "Dim the lights" is a level; "make the lights brighter" is a step, and
    # for three weeks only the first one was a lane. The second cost 9.1s
    # through the model on 2026-09-01 and came back as a coin flip. A step
    # needs somewhere to step from, and the cached room line already carries
    # it, so this costs no extra call to a bulb.
    m = (_re.fullmatch(FAST_FILLER + r"(dim|brighten|darken) " + the +
                       r"lights?(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?:make |turn |set |get )?" + the +
                       r"lights? (?:all |a bit |a little |a lot |much |way )*"
                       r"(dimmer|darker|brighter|dim|bright)(?: please)?", q))
    if m:
        word = m.group(1)
        up = word.startswith("bright")
        if word in ("dim", "bright", "brighten", "darken"):
            level = 90 if up else 25
        else:
            # The cached room line is the bedroom's. Elsewhere a step
            # starts from the plain level, as when the line is stale.
            now = _room_brightness() if bedroom else None
            level = (90 if up else 25) if now is None else max(
                5, min(100, now + (25 if up else -25)))
        lights.set_light("all", on=True, brightness=level)
        return f"Brightness {level}."

    if _re.fullmatch(FAST_FILLER + r"(?:make |turn |set |give me )?" + the +
                     r"lights? ?(?:all )?(?:different|random|rainbow) "
                     r"colou?rs?(?: please)?", q):
        import random as _rnd
        pool = [c for c in lights.NAMED_COLOURS
                if c not in ("white", "coolwhite", "warm")]
        picks = _rnd.sample(pool, k=3)
        i = 0
        for t in lights.inventory():
            try:
                lights.set_light(t["name"], on=True, color=picks[i % len(picks)])
                i += 1
            except Exception:
                pass
        return "Mixed it up: " + ", ".join(picks[:i]) + "."
    return None


def _fast_elsewhere(q: str, the: str, room: str, bedroom: bool = False) -> str | None:
    """The lanes for a question asked from a room that is not the bedroom
    (the living room's Ask button): its lights, its looks by name, and
    "everything off" or "goodnight" as its Off look. Nothing here reaches the
    bedroom's TV, screen or music; a sentence that is not one of these goes
    to the model, which is told which room he is in."""
    import re as _re
    said = _light_lanes(q, the, bedroom=bedroom)
    if said is not None:
        return said
    looks = presets.all_presets(room)
    if (_re.fullmatch(FAST_FILLER + r"(?:turn |shut |switch |power )?"
                      r"(?:off )?(?:everything|it all|all of it|the whole room)"
                      r"(?: off)?(?: please)?", q) and "off" in q) \
            or voice_intents.bedtime_lane(q) == "night":
        off = next((p for p in looks if p["label"].strip().lower() == "off"
                    or p["name"].endswith("_off")), None)
        if off is None:
            lights.set_light("all", on=False, room=room)
            return "Everything off."
        presets.apply(off["name"], room=room)
        return "Everything off."
    # A look by its own name: "movie", "put on hangout", "chill mode". Exact
    # names only, as for the living room lane in the bedroom: the fuzzy match
    # is the model's, which can ask.
    m = _re.fullmatch(FAST_FILLER + r"(?:set |apply |start |play |put on )?(?:the )?"
                      r"(?:living room )?(?P<said>[a-z ]+?)(?: in the living room)?"
                      r"(?: scene| mode| look| time| lights)?(?: please)?", q)
    if m:
        want = m.group("said").strip()
        for preset in looks:
            if want in (preset["label"].strip().lower(), preset["name"].replace("_", " ")):
                out = presets.apply(preset["name"], room=room)
                return f"{out.get('label') or preset['label']}."
    return None


def _fast_intent(question: str, speak: bool = True,
                 by: str = "voice", lights_only: bool = False) -> str | None:
    """Execute unambiguous room commands directly. Returns the short answer,
    or None to fall through to Claude. The caller speaks a cached acknowledgment.

    `by` is the door the words came through, as the server judged it: "voice"
    for anything the room heard, "text" only for Chris's own signed-in page.
    It decides nothing but whether a yes may answer the pilot."""
    import re as _re
    q = _re.sub(r"[^a-z0-9% ]", " ", question.lower())
    q = _re.sub(r"\s+", " ", q).strip()
    # Parakeet writes the box as "T V", and "turn on the T V" fell through to
    # the model for 14.6s on 2026-09-01 because every lane below spells it
    # "tv". Spelling is the ear's problem, so it is fixed once, here.
    q = _re.sub(r"\bt (?:v|vee)\b|\btee ve+\b", "tv", q)
    the = r"(?:the |all |all of |my )*"
    # Asked from the living room's remote (config.asked_from). The lights
    # lanes below follow the room on their own, because "all" with no room
    # named is the room he is in. Every lane that works the bedroom's TV, its
    # screen, its music or its own lights by name is the bedroom's only, and
    # is skipped: "TV off" said on the couch must never turn off the bedroom.
    bedroom = config.here() == config.DEFAULT_ROOM

    # The ear in lights-only mode (settings voice_lights_only): the lights,
    # the room's looks by name and everything off, and nothing else.
    if lights_only:
        return _fast_elsewhere(q, the, config.here(), bedroom=bedroom)

    if q in ("what time is it", "what is the time", "tell me the time"):
        return "It is " + time.strftime("%I:%M %p").lstrip("0") + "."
    if q in ("what is today s date", "what date is it", "what is the date today"):
        return time.strftime("Today is %A, %B %d.").replace(" 0", " ")

    if not bedroom:
        return _fast_elsewhere(q, the, config.here())

    if q in ("previous answer", "show the previous answer", "go back to the previous answer"):
        return _answer_action({"action": "previous"})["said"]
    if q in ("keep this up", "keep that up", "keep this on screen"):
        return _answer_action({"action": "keep"})["said"]
    if q in ("send this to my phone", "send that to my phone", "send this result to my phone"):
        return _answer_action({"action": "send"})["said"]
    if q in ("stop reminders", "stop the reminders", "pause reminders", "turn off reminders"):
        settings.update({"proactive": False})
        return "Reminders paused."
    if q in ("resume reminders", "turn on reminders"):
        settings.update({"proactive": True})
        return "Reminders on."
    if q in ("pause personal tasks", "pause personal follow through"):
        _personal_task({"action": "pause"})
        return "Personal follow-through paused."
    if q in ("resume personal tasks", "resume personal follow through"):
        _personal_task({"action": "resume"})
        return "Personal follow-through resumed."

    # "Stop", "wait", "hold on" while the pilot is working a page, or while
    # the page is scrolling for him. Before every other lane: the thing that
    # must never wait on a model is the word that stops the machine.
    if _re.fullmatch(FAST_FILLER + r"(?:stop|wait|hold on|hang on|cancel|never mind|"
                     r"stop it|stop that|stop scrolling|that's enough|enough)"
                     r"(?: jarvis| please| now)?", q):
        from homectl.pilot import job as pilot_job
        cur = pilot_job.current()
        if cur and cur["status"] == "running":
            pilot_job.stop("Chris said stop")
            return "Stopped."
        if _SCROLLING["on"]:
            _panel_scroll_run({"action": "stop"})
            return "Okay."
    # A question the pilot is holding open takes his yes or no, from the
    # text door too. The ceremony speaks for itself, so nothing is said here.
    # The door is passed through as the server judged it. This lane used to
    # call every answer "text", and the ear posts what the room heard to
    # /ask, so any voice in the room could say yes to a purchase. The ear
    # sends no fingerprint, so a yes it heard is refused; the live session's
    # fingerprinted yes and Chris's own page still work.
    from homectl.pilot import ceremony as pilot_ceremony, job as pilot_job
    cur = pilot_job.current()
    if cur and cur["status"] == "running" and cur.get("waiting") and (
            pilot_ceremony.policy.YES.search(q) or pilot_ceremony.policy.NO.search(q)):
        pilot_ceremony.answer(cur, q, by=by)
        return ""
    if (stage.state() or {}).get("kind") == "panel":
        # "Twelve", "click twelve", "press 12", "one two": the badge number
        # from HINTS_JS is the walker's ref, so the click needs no model.
        # A number the page no longer carries is refused in one sentence; a
        # click that needs his yes falls through to the model, which asks.
        n = voice_intents.click_number(q)
        if n:
            return _click_number(n)
        if _re.fullmatch(FAST_FILLER + r"(?:keep |start )?scroll(?:ing)? (?:for me|down for me|"
                         r"slowly|slow|fast|faster|quickly)(?: please)?", q):
            pace = "fast" if _re.search(r"fast|quick", q) else "slow" if "slow" in q else "normal"
            _panel_scroll_run({"action": "start", "rate": pace})
            return "Scrolling."
        m = _re.fullmatch(FAST_FILLER + r"(?:scroll |go |page )(down|up|to the top|to the bottom|top|bottom)"
                          r"(?: a bit| a little| more| please)?", q)
        if m:
            to = m.group(1).replace("to the ", "")
            _panel_scroll({"to": to})
            return ""
        if _re.fullmatch(FAST_FILLER + r"(?:go )?back(?: a page| please)?", q):
            _panel_nav({"how": "back"})
            return ""
        m = _re.fullmatch(FAST_FILLER + r"(?:make (?:the |it )?)?(?:(bigger|larger|smaller) ?(?:text|font|words)?"
                          r"|zoom (in|out)|(?:text|font|words) (bigger|larger|smaller))(?: please)?", q)
        if m:
            word = next(g for g in m.groups() if g)
            level = "smaller" if word in ("smaller", "out") else "bigger"
            _panel_zoom({"level": level})
            return ""

    # "Match the TV", "tv glow on", "stop following the screen": the light
    # behind the TV takes the colour of the picture. A setting, flipped here.
    m = (_re.fullmatch(FAST_FILLER + r"(?:turn |switch |put )?(?:the )?(?:tv |television |screen )?"
                       r"glow (on|off)(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?:turn |switch )?(on|off) (?:the )?(?:tv |television |screen )?"
                       r"glow(?: please)?", q))
    if m:
        return _glow_action({"on": m.group(1) == "on"})["said"]
    if _re.fullmatch(FAST_FILLER + r"(?:make (?:the )?lights? )?(?:match|follow|copy) (?:the )?"
                     r"(?:tv|television|screen|picture|photo)(?: colou?rs?)?(?: please)?", q):
        return _glow_action({"on": True})["said"]
    if _re.fullmatch(FAST_FILLER + r"(?:stop|quit) (?:matching|following|copying) (?:the )?"
                     r"(?:tv|television|screen|picture|photo)(?: please)?", q):
        return _glow_action({"on": False})["said"]

    # "Put on a really cool light show", "do a wave with the lights", "make
    # the lights dance", "stop the light show". The show runs in this process,
    # so a stop from any door finds it. Before the colour lane: "wave" is not
    # a colour, but "fire" is close enough to one to be worth settling here.
    if _re.fullmatch(FAST_FILLER + r"(?:stop|end|kill|cancel|turn off) (?:the |that )?"
                     r"(?:lights? ?show|show|wave|party)(?: please)?", q):
        return lightshow.stop()["said"]
    adj = r"(?:really |super |very |pretty |kind of |kinda |cool |fun |crazy |big |little |quick |nice |sick |awesome )*"
    howlong = r"(?: for (?P<n>\d{1,3}) ?(?P<unit>second|sec|minute|min)s?)?"
    m = (_re.fullmatch(FAST_FILLER + r"(?P<lead>put on |do |start |run |play |give me |show me |throw )?"
                       r"(?:a |the |me a |us a )?" + adj +
                       r"(?P<show>lights? ?show|" + "|".join(_re.escape(w) for w in lightshow.SHOWS) +
                       r")(?: (?:with|on|in|across|through) (?:the |all |my )*lights?)?"
                       + howlong + r"(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?P<lead>make |have |let )?(?:the |all |my )*lights? "
                       r"(?:do |put on |go )?(?:a |the )?" + adj +
                       r"(?P<show>lights? ?show|" +
                       "|".join(_re.escape(w) for w in list(lightshow.SHOWS) +
                                ["dance", "disco", "rave", "flicker", "wave around"]) +
                       r")" + howlong + r"(?: please)?", q))
    # "Play the fire" and "show me fire" are a song and a search. A bare show
    # word rides those openers only when it is literally a light show.
    if m and m.group("lead") in ("play ", "show me ") and "show" not in m.group("show"):
        m = None
    if m:
        want = m.group("show").replace("wave around", "wave").replace("flicker", "fire")
        secs = None
        if m.group("n"):
            secs = int(m.group("n")) * (60 if m.group("unit").startswith("min") else 1)
        try:
            return lightshow.start(want, seconds=secs)["said"]
        except ValueError as e:
            return str(e)

    said = _light_lanes(q, the)
    if said is not None:
        return said

    m = (_re.fullmatch(FAST_FILLER + r"(?:turn |switch |power )?(?:the )?tv "
                       r"(on|off)(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?:turn|switch|power) (on|off) "
                       r"(?:the )?tv(?: please)?", q))
    if m:
        if m.group(1) == "on":
            # Landing on the Mini's input can take ~10s on a cold panel;
            # answer now, let it land.
            threading.Thread(target=firetv.on, daemon=True).start()
        else:
            firetv.power(False)
        return f"TV {m.group(1)}."

    # "Turn everything off." 24.0s through the model on 2026-09-01, and his
    # next sentence was "that puts the TV into standby and turns everything
    # off", so he was told about standby. Standby is the one thing it must not
    # do: the TV is the speaker, and a dark panel makes Jarvis mute. This is
    # the night preset, which is lights off and a black frame on a TV left on.
    if _re.fullmatch(FAST_FILLER + r"(?:turn |shut |switch |power )?"
                     r"(?:off )?(?:everything|it all|all of it|the whole room)"
                     r"(?: off)?(?: please)?", q) and "off" in q:
        presets.apply("night")
        return "Everything off."

    if _re.fullmatch(FAST_FILLER + r"(?:put on |open |launch |play |start )"
                     r"(spotify|netflix|youtube|hulu|disney)(?: plus)?"
                     r"(?: on the tv)?(?: please)?", q):
        app = _re.search(r"spotify|netflix|youtube|hulu|disney", q).group(0)
        firetv.launch(app)
        return f"{app.capitalize()} on the TV."

    if _re.fullmatch(FAST_FILLER + r"(?:switch |go |flip )?(?:back )?(?:the tv )?"
                     r"(?:to )?the (?:mac|mac mini|mini|computer)"
                     r"(?: input| screen)?(?: please)?", q):
        firetv.switch_input("mini", asked=True)
        return "TV on the Mac."

    if _re.fullmatch(FAST_FILLER + r"(?:show |put up )?(?:me )?the orb"
                     r"(?: on the tv)?(?: please)?", q):
        firetv.show_page("http://localhost:18130/jarvis", asked=True)
        return "Orb up."

    # "show me the weather", "what's the weather", "weather". All the same
    # thing and all of them get the screen: he asked to SEE it even when he
    # did not use the word.
    if _re.fullmatch(
            FAST_FILLER + r"(?:show (?:me )?)?(?:the |what ?s the |what is "
            r"the )?weather(?: (?:today|outside|forecast|like))?"
            r"(?: please)?", q) \
            or _re.fullmatch(FAST_FILLER + r"(?:show (?:me )?)?the forecast"
                             r"(?: please)?", q):
        try:
            return _weather_action({})["said"]
        except Exception as e:
            return f"I could not get the forecast: {e}"

    # "directions to X", "how do i get to X", "how long to X", "take me to X".
    # All the same question and all of them get the map, because the answer he
    # wants is a duration he can look at while he finds his keys.
    m = (_re.fullmatch(
            FAST_FILLER + r"(?:give me |get me |show me )?(?:the )?directions "
            r"(?:to|for) (.+?)(?: please)?", q) or
         _re.fullmatch(
            FAST_FILLER + r"how (?:do i|can i|would i) get to (.+?)"
            r"(?: please)?", q) or
         _re.fullmatch(
            FAST_FILLER + r"how (?:long|far) (?:is it |does it take )?"
            r"to (?:get to )?(.+?)(?: from here)?(?: please)?", q) or
         _re.fullmatch(FAST_FILLER + r"(?:take|get) me to (.+?)(?: please)?", q))
    if m:
        where = m.group(1).strip()
        # "how long to walk to the gym" carries its own mode.
        mode = "driving"
        for word, gmode in maps.MODES.items():
            if where.startswith(word + " to "):
                mode, where = gmode, where[len(word) + 4:]
            elif where.endswith(" on foot") and word == "on foot":
                mode, where = gmode, where[: -len(" on foot")]
        try:
            return _directions_action({"destination": where, "mode": mode})["said"]
        except Exception as e:
            return f"I could not pull up the map: {e}"

    m = _re.fullmatch(FAST_FILLER + r"(?:the )?tv volume (up|down)(?: please)?", q)
    if m:
        firetv.volume(m.group(1))
        return f"TV volume {m.group(1)}."

    if _re.fullmatch(FAST_FILLER + r"(?:mute|unmute) (?:the )?tv(?: please)?", q):
        firetv.volume("mute")
        return "TV muted or unmuted."

    # "Goodnight Jarvis" is the whole shutdown in one phrase: lights out, black
    # frame, TV left on so his voice still has a speaker. It is the night
    # preset, so editing that edits this.
    # The phrases live in voice_intents so the live session hears the same.
    lane = voice_intents.bedtime_lane(q)
    if lane == "night":
        presets.apply("night", fade_s=fade.GOODNIGHT_S)
        return "Goodnight."

    # "Good morning Jarvis" is the mirror: the wake look on the lights, the TV
    # up on the Mini, and a cached "Morning." back, all before any model runs.
    # Only the bare greeting lands here; "good morning, what's the weather" is
    # a question and goes to the model like any other.
    if lane == "morning":
        presets.apply(ambient.WAKE_SCENE)
        _wake_screen()
        return "Morning."

    for phrase, scene in _scene_phrases().items():
        if _re.fullmatch(FAST_FILLER + r"(?:set |apply |start |play )?(?:the )?" +
                         _re.escape(phrase) + r"(?: scene| mode| look| time)?"
                         r"(?: please)?", q):
            out = presets.apply(scene)
            # Say the look's own label, not whichever synonym he happened to use.
            return f"{out.get('label') or phrase.capitalize()}."

    # "Living room movie": the living room's own looks, named with the room
    # in front or behind. A bare "movie" stays the bedroom's, as it always was.
    m = _re.fullmatch(FAST_FILLER + r"(?:set |apply |start |play |put on )?(?:the )?"
                      r"(?:living room (?P<a>[a-z ]+?)|(?P<b>[a-z ]+?) in the living room)"
                      r"(?: scene| mode| look| time| lights)?(?: please)?", q)
    if m:
        said = _re.sub(r" (?:scene|mode|look|time|lights)$", "",
                       (m.group("a") or m.group("b")).strip())
        # Exact names only. The fuzzy match is right for the model, which can
        # ask, and wrong here: "living room TV" scores as the Game look.
        for preset in presets.all_presets(config.LIVING_ROOM):
            if said in (preset["label"].strip().lower(),
                        preset["name"].replace("_", " ")):
                out = presets.apply(preset["name"], room=config.LIVING_ROOM)
                return f"Living room, {out.get('label') or said}."

    # "Jarvis, turn on": the screen comes up and he opens the conversation.
    if (_re.fullmatch(FAST_FILLER + r"(?:turn|switch|power) ?(?:yourself )?on"
                      r"(?: yourself)?(?: jarvis)?(?: please)?", q)
            or _re.fullmatch(FAST_FILLER + r"(?:wake up|wake|you up|are you up|"
                             r"you there|are you there)(?: jarvis)?"
                             r"(?: please)?", q)):
        _wake_screen()
        # "I'm up." is cached, so it lands now; the real opener follows it.
        if speak:
            threading.Thread(target=_speak_opener, daemon=True).start()
        return "I'm up."

    # --- the TV stage ---
    if _re.fullmatch(FAST_FILLER + r"(?:clear|clean|wipe) (?:the )?"
                     r"(?:tv|screen|stage|display)(?: please)?", q):
        stage.show("idle")
        return "Cleared."

    if _re.fullmatch(FAST_FILLER + r"(?:show |put up )?(?:me )?the "
                     r"(?:time|clock)(?: on the tv)?(?: please)?", q):
        stage.show("idle")
        _ensure_stage(asked=True)
        return "Clock is up."

    if _re.fullmatch(FAST_FILLER + r"(?:show |put up )?(?:me )?(?:your |the )?"
                     r"face(?: on the tv)?(?: please)?", q):
        stage.show("face")
        _ensure_stage(asked=True)
        return "Face on."

    # Home is a navigation command, not an open-ended model turn. Publish the
    # OS state synchronously so a TV that is already on repaints immediately;
    # cold-wake/input/kiosk work continues in the background and never delays
    # the acknowledgement.
    if _re.fullmatch(
            FAST_FILLER +
            r"(?:(?:go|come|take me|bring me)(?: back)? home"
            r"|(?:show|open|load|put up)(?: me)? (?:the )?"
            r"(?:jarvis )?(?:home|home screen|ui|interface)"
            r"|home)(?: on (?:the )?tv)?(?: please)?", q):
        _go_home_action()
        return "Home."

    # --- the TV queue and where he left off ---
    # Above the music block on purpose: a bare "next" and "pause" belong to
    # Spotify, and every lane here carries a noun (queue, video) that the
    # Spotify lanes do not accept, so neither steals from the other.
    m = _re.fullmatch(FAST_FILLER + r"where (?:was i|did i leave off|did i stop)"
                      r"(?: (?:with|on|in) (?:the )?(.+?))?(?: please)?", q)
    if m:
        return _said(_project_action({"action": "where", "project": m.group(1) or ""}))

    if _re.fullmatch(FAST_FILLER + r"what(?: ?s| is) next(?: (?:on|in) "
                     r"(?:the |my )?(?:tv )?queue)?(?: please)?", q):
        return tvqueue.spoken_next()

    if _re.fullmatch(FAST_FILLER + r"(?:what(?: ?s| is) (?:on|in) (?:the |my )?"
                     r"(?:tv )?queue|show (?:me )?(?:the |my )?(?:tv )?queue"
                     r"|(?:tv )?queue)(?: please)?", q):
        return _said(_queue_action({"action": "show"}))

    if _re.fullmatch(FAST_FILLER + r"(?:play|start|run) (?:the |my )?(?:tv )?queue"
                     r"(?: please)?", q):
        return _said(_queue_action({"action": "play"}))

    if _re.fullmatch(FAST_FILLER + r"(?:(?:play|skip to) (?:the )?next (?:video|one)"
                     r"(?: (?:on|in) (?:the |my )?queue)?"
                     r"|next (?:video|one in the queue)"
                     r"|skip (?:this|the|that) (?:video|one))(?: please)?", q):
        return _said(_queue_action({"action": "next"}))

    if _re.fullmatch(FAST_FILLER + r"pause (?:the |this |that )?(?:video|tv|youtube"
                     r"|screen)(?: please)?", q):
        return _said(_queue_action({"action": "pause"}), "Paused.")

    if _re.fullmatch(FAST_FILLER + r"(?:resume|unpause|play|continue) (?:the |this "
                     r"|that )?(?:video|tv|youtube)(?: please)?", q):
        return _said(_queue_action({"action": "resume"}), "Playing.")

    if _re.fullmatch(FAST_FILLER + r"(?:resume|continue|go back to) what i was "
                     r"watching(?: please)?", q):
        return _said(_queue_action({"action": "resume_watching"}))

    # --- music (Spotify Web API) ---
    dev = spotify.music_device()
    if voice_intents.is_music_change_request(q):
        from homectl import musiccurator
        return _said(musiccurator.curate(device=dev))
    # A bare "Pause." took 8.2s through the model on 2026-09-01. It is not
    # ambiguous: nothing else in this room pauses. A bare "stop" is left to
    # the model on purpose, because that one really can mean the light show,
    # the talking, or the conversation.
    if _re.fullmatch(FAST_FILLER + r"(?:pause|stop) (?:the )?(?:music|song|"
                     r"spotify)(?: please)?", q) or \
       _re.fullmatch(FAST_FILLER + r"pause(?: it| that| this)?(?: please)?", q):
        spotify.pause()
        return "Paused."

    if _re.fullmatch(FAST_FILLER + r"(?:next|skip)(?: this)?"
                     r"(?: song| track)?(?: please)?", q):
        out = spotify.skip()
        return _said(out, "Skipped." if out.get("ok") else out.get("error", "The track did not change."))

    if _re.fullmatch(FAST_FILLER + r"(?:previous|last|go back a?) ?"
                     r"(?:song|track)(?: please)?", q):
        out = spotify.skip(back=True)
        return _said(out, "Back one." if out.get("ok") else out.get("error", "The track did not change."))

    # "what's" arrives as "what s" once the apostrophe is stripped above,
    # so all three spellings are accepted: what's, whats, what is.
    if _re.fullmatch(FAST_FILLER + r"what(?: song)?(?: is| s|s) "
                     r"(?:this|playing)(?: right now)?", q):
        watching = tvqueue.now()
        if watching and (stage.state() or {}).get("kind") == "panel":
            return f"{tvqueue.label(watching)}, on the TV."
        cur = spotify.current()
        if not cur.get("playing"):
            return "Nothing is playing."
        return f"{cur['track']} by {cur['artist']}."

    m = _re.fullmatch(FAST_FILLER + r"(?:music|spotify) volume ?(?:to |at )?"
                      r"(\d{1,3}) ?%?(?: please)?", q)
    if m:
        spotify.set_volume(int(m.group(1)))
        return f"Music volume {m.group(1)}."

    m = _re.fullmatch(FAST_FILLER + r"play my (.+?)(?: playlist)?"
                      r"(?: please)?", q)
    if m:
        r = spotify.play(playlist=m.group(1), device=dev)
        return f"Playing your {m.group(1)}."

    m = _re.fullmatch(FAST_FILLER + r"play (?:some |a little )?(.+?)"
                      r"(?: please)?", q)
    if m and m.group(1) not in ("it", "that"):
        spotify.play(query=m.group(1), device=dev)
        return f"Playing {m.group(1)}."

    if _re.fullmatch(FAST_FILLER + r"(?:resume|unpause|keep playing)"
                     r"(?: the)?(?: music| song)?(?: please)?", q):
        spotify.play(device=dev)
        return "Resumed."
    return None


def _jev_intent(question: str) -> str | None:
    """The guess between the regex lanes and the brain. See lanepick.py.

    Returns the short answer when Jev is sure the sentence was a lights,
    music or TV command and the room has done it, or None to fall through.
    It never silences him: a sentence Jev thinks was not for Jarvis still
    goes to the brain, and only the log knows what Jev thought.
    """
    d = lanepick.decide(voice_intents.strip_wake_prefix(question))
    if not d:
        return None
    said = None
    if d.get("sure"):
        try:
            said = _jev_execute(d)
        except Exception as e:
            lanepick.log(d, acted=False, error=str(e)[:200])
            return None
    lanepick.log(d, acted=bool(said), said=said)
    return said


def _jev_execute(d: dict) -> str | None:
    """Run a sure guess the way the matching regex lane would. Same calls,
    same short answers, so the room cannot tell which one heard him."""
    lane, action = d.get("lane"), d.get("action")
    if lane == "lights":
        if action == "on":
            lights.set_light("all", on=True)
            return "Lights on."
        if action == "off":
            lights.set_light("all", on=False)
            return "Lights off."
        if action in ("brighter", "dimmer"):
            up = action == "brighter"
            now = _room_brightness()
            level = (90 if up else 25) if now is None else max(
                5, min(100, now + (25 if up else -25)))
            lights.set_light("all", on=True, brightness=level)
            return f"Brightness {level}."
        if action == "colour" and d.get("colour"):
            lights.set_light("all", on=True, color=d["colour"])
            return f"{d['colour'].capitalize()}."
    elif lane == "music":
        if action == "pause":
            spotify.pause()
            return "Paused."
        if action == "resume":
            spotify.play(device=spotify.music_device())
            return "Resumed."
        if action == "next":
            out = spotify.skip()
            return _said(out, "Skipped." if out.get("ok")
                         else out.get("error", "The track did not change."))
        if action == "previous":
            out = spotify.skip(back=True)
            return _said(out, "Back one." if out.get("ok")
                         else out.get("error", "The track did not change."))
    elif lane == "tv":
        if action == "on":
            threading.Thread(target=firetv.on, daemon=True).start()
            return "TV on."
        if action == "off":
            firetv.power(False)
            return "TV off."
        if action == "louder":
            firetv.volume("up")
            return "TV volume up."
        if action == "quieter":
            firetv.volume("down")
            return "TV volume down."
        if action == "mute":
            firetv.volume("mute")
            return "TV muted or unmuted."
    return None


BURSE_BIN = config.ENV.get("BURSE_BIN", str(Path.home() / "apps" / "burse" / "burse"))
BURSE_TIMEOUT = float(config.ENV.get("BURSE_TIMEOUT", "90"))

# One ceiling for a whole spoken question, however many things it tries.
# Every stage below used to carry its own timeout and nothing added them up:
# Burse 120 plus the warm brain 75 plus the cold CLI 75 is four minutes of
# silence, and a silent exam run measured eleven. A voice answer that arrives
# after a minute has already failed, so the stages share one budget and the
# last of it is spent saying so out loud.
ASK_DEADLINE = float(config.ENV.get("ASK_DEADLINE", "60"))
# What any one stage may take if the whole budget is still there.
ASK_STAGE_TIMEOUT = float(config.ENV.get("ASK_STAGE_TIMEOUT", "75"))
OUT_OF_TIME = "Sorry, I could not work that out in time. Ask me again."


def _run_capped(cmd: list[str], timeout: float, cwd: str | None = None):
    """subprocess.run, but the cap survives a child that will not die.

    `subprocess.run` kills only the process it started. This command is a
    shell wrapper around ssh, and a wrapper that forks rather than execs
    leaves the real work running with the pipe still open, so the read that
    was supposed to time out waits on a grandchild nobody is watching.

    `start_new_session` puts the whole tree in its own process group and the
    timeout kills the group. Nothing the room starts outlives its cap.
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True,
                            cwd=cwd, start_new_session=True)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
        proc.communicate()
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


class _Clock:
    """What is left of the budget, and where the budget went.

    The second half matters as much as the first. When a question took a long
    time there was no way to tell which stage ate it, so every diagnosis
    started with a guess. `spent()` prints the whole trail on one line.
    """

    def __init__(self, total: float):
        self.total, self.started = total, time.perf_counter()
        self.marks: list[tuple[str, float]] = []

    def left(self) -> float:
        return self.total - (time.perf_counter() - self.started)

    def give(self, want: float, floor: float = 0.0) -> float | None:
        """Hand a stage the smaller of what it wants and what is left.

        None means do not start: a stage given two seconds cannot answer, and
        starting it only delays the honest reply.
        """
        room = self.left()
        return min(want, room) if room > floor else None

    def mark(self, stage: str) -> None:
        self.marks.append((stage, time.perf_counter() - self.started))

    def trail(self) -> str:
        out, last = [], 0.0
        for name, at in self.marks:
            out.append(f"{name} {at - last:.1f}s")
            last = at
        return " -> ".join(out) or "nothing"


def _ask_burse(question: str, cap: float | None = None) -> str | None:
    """Put a spoken question to Burse himself, and return what he says.

    This is the link that was missing. The room could hear, transcribe, and
    speak, and the transcript went to a brain on port 18134 that stopped
    running weeks ago. Everything worked except the part that thinks, so a
    spoken question reached a mailbox nobody empties.

    The main session on purpose. Voice, Telegram and the laptop are front
    doors to one agent, not three copies of him, so asking out loud and then
    asking on his phone should be the same conversation.

    Slow, and honestly so: ten to fifteen seconds, because the agent reloads
    its workspace every turn. The regex fast path above still answers the
    common room commands instantly, and this only carries what actually needs
    a brain. Returns None when Burse is unreachable, so the old paths below
    still get their turn.
    """
    if devmode.faking("brain"):
        # The simulated room fakes the lights, the TV and Spotify, and then
        # this reached past all three: `burse` is an ssh wrapper, the agent it
        # reaches lives on the Mini, and the Mini's home tools drive the actual
        # bedroom. A run that promised to touch nothing turned the real TV
        # backlight on at 02:45 while Chris was asleep (var/light_claims.json
        # on the Mini, 2026-09-01).
        #
        # Say it rather than fail quietly, or the next person reads a low score
        # as Jarvis being bad at his job.
        print("dev profile: not asking Burse, he lives on the Mini and drives "
              "the real bedroom", file=sys.stderr)
        return None
    if not Path(BURSE_BIN).exists():
        return None
    try:
        out = _run_capped(
            [BURSE_BIN, "agent", "--agent", "main", "-m", question],
            BURSE_TIMEOUT if cap is None else cap)
    except subprocess.TimeoutExpired:
        print("burse: timed out", file=sys.stderr)
        return None
    except Exception as exc:
        print(f"burse: {exc}", file=sys.stderr)
        return None
    answer = (out.stdout or "").strip()
    if out.returncode != 0 or not answer:
        print(f"burse: rc={out.returncode} {(out.stderr or '')[:200]!r}",
              file=sys.stderr)
        return None
    return answer


def _brain_word(hedge_id: str, go: bool) -> None:
    """The word on Burse for one hedged question (brain.Hedge). Loopback and
    short: a brain that never hears it refuses the held command, which is
    the safe way round, so a failure here is only logged."""
    import http.client
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 18134, timeout=1.0)
        try:
            conn.request("POST", "/hedge",
                         body=json.dumps({"id": hedge_id, "go": bool(go)}),
                         headers={"Content-Type": "application/json"})
            conn.getresponse().read()
        finally:
            conn.close()
    except Exception as e:
        print(f"warm brain: the word on Burse did not arrive ({e!r})",
              file=sys.stderr)


class _WarmStream:
    """The warm brain, generating while Burse is still thinking.

    It runs with its mouth shut, and that is the whole point. Two answers
    must never reach the room, and Burse is the one that should reach it: he
    is the main session, so asking out loud and then asking on the phone is
    one conversation, and this daemon is Haiku on a forty-turn thread. So the
    two are a hedge, not a race. Text is held until `open_mouth` says Burse
    is out; then everything generated so far goes out in one flush and the
    rest streams as it arrives, exactly as the serial version did.

    `discard` is the other half. When Burse answers, this answer is unspoken
    and unwanted, and the brain holds ONE session behind a lock -- so reading
    it to the end would make the next question queue behind an answer nobody
    is ever going to hear. Dropping the connection is what tells the brain to
    stop generating.

    The words were held; the room commands were not. Burse and the brain
    both have the room's tools, so a spoken "skip" or "feed TJ" that missed
    the lanes ran twice (2026-10-21 audit). The question now carries a hedge
    id, the brain holds every room command until it hears which way this
    went (brain.Hedge), and `open_mouth` and `discard` are that word.
    """

    URL = "http://127.0.0.1:18134/ask-stream"

    def __init__(self, text: str, clock: "_Clock", cap: float | None,
                 speak: bool, speaker: str | None) -> None:
        self._text, self._clock, self._cap = text, clock, cap
        self._speak, self._speaker = speak, speaker
        self.answer = ""
        self.error: Exception | None = None
        self.first_delta: float | None = None
        self.elapsed = 0.0
        self._held = ""
        self._streamer = None
        self._lock = threading.Lock()
        self._open = False
        self._dropped = False
        self.hedge_id = os.urandom(8).hex()
        self._worded = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _word(self, go: bool) -> None:
        """Tell the brain once whether its room commands may run."""
        with self._lock:
            if self._worded:
                return
            self._worded = True
        _brain_word(self.hedge_id, go)

    def open_mouth(self) -> None:
        """Burse is out. Say what is already written, then keep streaming."""
        self._word(True)
        with self._lock:
            if self._open or self._dropped:
                return
            self._open = True
            if not self._speak:
                return
            self._streamer = speech.SentenceSpeaker(speaker=self._speaker)
            if self._held:
                self._streamer.feed(self._held)
                self._held = ""

    def discard(self) -> None:
        """Burse answered, so nothing here reaches the room, and no command
        it was about to run does either. After `open_mouth` the word is
        already given, and this only stops the feed."""
        self._word(False)
        with self._lock:
            self._dropped = True

    def wait(self) -> None:
        """Join for whatever is left of the whole question's budget."""
        self._thread.join(max(0.0, self._clock.left()))

    def close(self) -> tuple[str, dict | None, bool]:
        """What it produced, what went out, and whether it is only a fragment.

        Three outcomes, all of which the serial version had: a whole answer,
        the part of one that made it out before the stream broke, and nothing.
        """
        # Nothing more may be fed after this. The read thread can still be
        # alive here, because `wait` only joins for what is left of the
        # budget, and a `finish` racing a `feed` loses text or says it twice.
        self.discard()
        text, fragment = self.answer, False
        if not text and self._streamer is not None:
            text = self._streamer.streamed.strip()
            fragment = bool(text)
        spoken = self._streamer.finish(text) if self._streamer else None
        return text, spoken, fragment

    def _feed(self, delta: str) -> bool:
        """False once the answer is not wanted, which ends the read."""
        with self._lock:
            if self._dropped:
                return False
            if not self._open:
                self._held += delta
            elif self._streamer:
                self._streamer.feed(delta)
            return True

    def _run(self) -> None:
        started = time.perf_counter()
        try:
            if self._cap is None:
                raise TimeoutError("no budget left for the warm brain")
            req = urllib.request.Request(
                self.URL, data=json.dumps({"text": self._text,
                                           "hedge": self.hedge_id}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=self._cap) as r:
                for raw in r:
                    # The socket timeout covers one read, not the stream. A
                    # brain that trickles a token a second forever never
                    # trips it, so the loop watches the clock itself.
                    if self._clock.left() <= 0:
                        raise TimeoutError("the brain ran past the deadline")
                    event = json.loads(raw)
                    kind = event.get("type")
                    if kind == "delta":
                        if self.first_delta is None:
                            self.first_delta = time.perf_counter() - started
                        if not self._feed(event.get("text", "")):
                            return
                    elif kind == "final":
                        self.answer = (event.get("answer") or "").strip()
                    elif kind == "error":
                        raise RuntimeError(event.get("error")
                                           or "brain stream failed")
        except Exception as e:
            self.error = e
        finally:
            self.elapsed = time.perf_counter() - started


def ask(question: str, speak: bool = True, speaker: str | None = None,
        by: str = "voice") -> dict:
    """Answer a spoken question, and write the turn down.

    The conversation log used to hold only the Gemini-live half of the day:
    nothing on this path (the fallback whenever live is off or the cloud is
    down) ever wrote a turn, so the nightly journal, the persona and
    "earlier today" were blind to anything asked through it. One wrapper
    covers every source this router answers from.
    """
    turn = convo.Turn("voice-ask")
    turn.hear(question)
    try:
        result = _ask_route(question, speak=speak, speaker=speaker, by=by)
    except Exception as e:
        turn.error(str(e))
        turn.write()
        raise
    if result.get("answer"):
        # The house style, on the way out rather than on the way to the
        # speaker. speech.say() already strips em dashes, so anything SPOKEN
        # was clean, and the text returned here was not: it goes to the phone
        # shortcut, to the conversation log and to anything reading the HTTP
        # response. The silent exam caught two in one run of eight questions,
        # "Also — I'm Burse, not Jarvis" among them. Chris reads this surface.
        from homectl import style
        result["answer"] = style.no_plumbing(
            style.no_offer(style.plain(str(result["answer"]))))
        turn.say(result["answer"], timed=False)
    if result.get("warning"):
        turn.error(str(result["warning"]))
    turn.session = f"ask/{result.get('source', 'unknown')}"
    turn.write()
    return result


def _watch_reminder(b):
    from homectl import watches
    return watches.action(**{k: v for k, v in b.items() if k in
        ("action", "text", "due_at", "url", "contains", "watch_id", "minutes")})


def _personal_task(b):
    from homectl import personal
    return personal.action(**{k: v for k, v in b.items() if k in
        ("action", "task_id", "title", "project", "next_action", "follow_up_at",
         "work", "priority", "minutes")})


def _confirm_answer(out):
    until = time.monotonic() + 2.5
    while time.monotonic() < until:
        ack = stage.last_ack()
        if (ack.get("answer_id") == out["answer_id"] and ack.get("ok")
                and int(ack.get("version") or 0) >= int(out.get("version") or 0)
                and 0 <= time.time() - ack.get("t", 0) < 45):
            return dict(out, rendered=True)
        time.sleep(0.05)
    return dict(out, rendered=False,
                note="Saved, but the screen has not confirmed this answer. Do not claim it is displayed.")


def _answer_action(b):
    from homectl import answers, messaging
    action = b.get("action", "show")
    if action == "show":
        return _confirm_answer(_stage_show(dict(b, kind="answer")))
    rows = answers.history()
    if action == "list":
        return {"ok": True, "answers": rows}
    current = (stage.state().get("payload") or {}).get("answer_id")
    at = next((i for i, r in enumerate(rows) if r["answer_id"] == current), -1)
    if action == "previous":
        if at + 1 >= len(rows):
            return {"ok": False, "said": "There is no earlier saved answer."}
        row = rows[at + 1]
        out = _confirm_answer(dict(stage.show("answer", row), ok=True,
                                   answer_id=row["answer_id"]))
        return dict(out, said="Previous answer." if out["rendered"] else
                    "The previous answer is saved, but the screen has not confirmed it.")
    if at < 0:
        return {"ok": False, "said": "There is no saved answer on screen."}
    if action == "keep":
        stage.hold(3600)
        return {"ok": True, "said": "Keeping this up for an hour."}
    if action == "send":
        row = rows[at]
        msg = messaging.send("chris", answers.written(row), "answer:" + row["answer_id"], kind="requested_result")
        return {"ok": msg["state"] == "sent", "message": msg,
                "said": "Sent to your phone." if msg["state"] == "sent" else "Phone delivery is " + msg["state"] + "."}
    raise ValueError("use show, list, previous, keep or send")


def ask_fast(question: str, speak: bool = True, by: str = "voice",
             lights_only: bool = False) -> dict:
    """Execute a complete local command once; a miss never calls a model.
    `lights_only` runs the lights lanes and nothing else."""
    turn = convo.Turn("ask/local-first")
    turn.hear(question)
    try:
        answer = _fast_intent(question, speak=speak, by=by, lights_only=lights_only)
    except Exception as e:
        turn.error(type(e).__name__)
        turn.write()
        return {"matched": True, "ok": False,
                "answer": "That command did not finish. Check the room before trying again."}
    if answer is None:
        return {"ok": True, "matched": False}
    config.update_state(last_voice_at=time.time())
    _schedule_room_snapshot_refresh(force=True)
    spoken = speech.say_cached(answer) if speak and answer else None
    turn.say(answer, timed=False)
    turn.write()
    return {"ok": True, "matched": True, "source": "local-first",
            "answer": answer, "spoken": spoken}


def _ask_route(question: str, speak: bool = True,
               speaker: str | None = None, by: str = "voice") -> dict:
    """Route one spoken question: brief, fast lanes, Burse, warm brain, cold
    CLI, queue, in that order."""
    import re as _re
    # Asked from the living room's remote: the models are told so, with the
    # question, because their light tool means the bedroom when no room is
    # named. Jev is skipped there: its lanes run the bedroom's music and TV.
    room = config.here()
    elsewhere = room != config.DEFAULT_ROOM
    where = (f"\n\n(Chris is asking from the {room} phone remote. \"The "
             f"lights\" and a look mean the {room}: use apply_scene with "
             f"room=\"{room}\", or name the {room}'s lights. Leave the "
             f"bedroom's TV, music and lights alone unless he names the "
             f"bedroom.)") if elsewhere else ""
    # The ambient brief waits for Chris to stir, so every voice turn is a stir.
    config.update_state(last_voice_at=time.time())
    plain = _re.sub(r"\s+", " ", _re.sub(r"[^a-z0-9% ]", " ",
                                         question.lower())).strip()
    if _re.fullmatch(FAST_FILLER + BRIEF_RE, plain):
        out = ambient.deliver_brief(asked=True, speak=speak, speaker=speaker)
        return {"ok": True, "source": "brief", "question": question,
                "answer": out["brief"], "spoken": out.get("spoken")}
    # A stale login makes claude hang rather than fail, and no pre-check can tell
    # a valid credential from an expired one without calling it. So cap the wait
    # and remember the failure briefly, or every voice query pays the full timeout.
    try:
        fast = _fast_intent(question, speak=speak, by=by)
    except Exception as e:
        fast = f"That did not work: {e}"
    if fast is not None:
        _schedule_room_snapshot_refresh(force=True)
        spoken = speech.say_cached(fast, speaker=speaker) if speak else None
        return {"ok": True, "source": "fast-path", "question": question,
                "answer": fast, "spoken": spoken}

    clock = _Clock(ASK_DEADLINE)
    # The near misses. A sentence the lanes above did not recognise used to
    # go straight to the brain, and the ear log priced that at nine to
    # twenty-four seconds for "make the lights brighter". Jev is a tenth of a
    # second's guess at which lane he meant (lanepick.py); a sure guess about
    # the lights, the music or the TV runs here, and anything else, or any
    # failure, goes to the brain exactly as before. It cannot silence him.
    try:
        guessed = None if elsewhere else _jev_intent(question)
    except Exception:
        guessed = None
    clock.mark("jev")
    if guessed is not None:
        _schedule_room_snapshot_refresh(force=True)
        print(f"ask: {clock.trail()}", file=sys.stderr)
        spoken = speech.say_cached(guessed, speaker=speaker) if speak else None
        return {"ok": True, "source": "jev-lane", "question": question,
                "answer": guessed, "spoken": spoken, "spent": clock.trail()}

    ASK_TIMEOUT = ASK_STAGE_TIMEOUT
    COOLDOWN = 600
    # Follow-ups should work ("what about tomorrow?"), but a thread from this
    # morning should not colour tonight's question.
    CONTINUE_WINDOW = 1800

    # Burse and the warm brain start together, and Burse still owns the
    # answer: he is the main session, so asking out loud and then asking on
    # the phone is one conversation, and the warm daemon is Haiku. What is
    # gone is the WAITING. They used to run one after the other, and the ear
    # log's whole history says what that cost: 24 answers from the warm
    # brain, 8 from the fast lanes, and NOT ONE from Burse. He was tried
    # first on every spoken question, answered none of them, and the brain
    # could not start until he had finished not answering. Now the brain has
    # usually finished by the time he gives up, and its answer goes out at
    # once. The room line is read here rather than after Burse, so it is up
    # to a Burse's worth older; the prompt already tells the model to take a
    # live read when it says STALE.
    try:
        live = ("\n\n(Room snapshot: " + _room_snapshot() + " " +
                _screen_line() + " Trust a current snapshot over conversation "
                "memory. If it says STALE, or the question asks for current "
                "room state, use the home tools for a live read.)"
                + _today_context())
    except Exception:
        live = ""
    warm = _WarmStream(question + where + live, clock,
                       clock.give(ASK_TIMEOUT, floor=6.0), speak, speaker)
    warm.start()

    answer = None
    burse_cap = clock.give(BURSE_TIMEOUT, floor=5.0)
    if burse_cap is not None:
        answer = _ask_burse(question + where, cap=burse_cap)
    clock.mark("burse")
    if answer:
        warm.discard()
        _schedule_room_snapshot_refresh(force=True)
        # `trail()` existed for a month and printed on two paths that never
        # run (the cold CLI and the queue), so the one question that mattered
        # -- which stage ate the twenty seconds -- had no answer in any log.
        # Every stage that answers prints it now.
        print(f"ask: {clock.trail()}", file=sys.stderr)
        spoken = speech.say(answer, speaker=speaker) if speak else None
        return {"ok": True, "source": "burse", "question": question,
                "answer": answer, "spoken": spoken, "spent": clock.trail()}

    # Burse is out, so the brain has the room. Anything it wrote while he was
    # still thinking goes out now, and the rest streams.
    warm.open_mouth()
    warm.wait()
    text, spoken, fragment = warm.close()
    clock.mark("warm-brain")
    if text and _BRAIN_LOGIN_FAILED.search(text):
        # Said as the fault it is. The cold CLI shares the login, so it is
        # not tried: that would only add its wait to the same answer.
        print(f"ask: the brain is not logged in ({text[:80]!r})", file=sys.stderr)
        config.update_state(claude_unavailable_at=time.time())
        spoken = speech.say(NOT_LOGGED_IN, speaker=speaker) if speak else None
        return {"ok": True, "source": "not-logged-in", "question": question,
                "answer": NOT_LOGGED_IN, "spoken": spoken, "spent": clock.trail()}
    print(f"warm stream first={warm.first_delta!r}s "
          f"total={warm.elapsed:.2f}s", file=sys.stderr)
    if text:
        # A tool call may have changed the room while Claude was answering.
        _schedule_room_snapshot_refresh(force=True)
        print(f"ask: {clock.trail()}", file=sys.stderr)
        out = {"ok": True, "question": question, "answer": text,
               "spoken": spoken, "spent": clock.trail(),
               "source": "warm-brain-partial" if fragment else "warm-brain"}
        if fragment and warm.error:
            out["warning"] = str(warm.error)
        return out
    # Brain down, or an old version with no streaming: fall through to the
    # cold CLI, exactly as before.

    st = config.read_state()
    broken_at = st.get("claude_unavailable_at", 0)
    if time.time() - broken_at < COOLDOWN:
        answer = NOT_LOGGED_IN
        spoken = speech.say(answer, speaker=speaker) if speak else None
        return {"ok": True, "source": "cooldown", "question": question,
                "answer": answer, "spoken": spoken}

    binary = _claude_bin()
    sealed = False
    # Eight seconds is the least that has ever produced an answer here. Below
    # that the only thing starting it buys is a longer silence.
    cold_cap = clock.give(ASK_TIMEOUT, floor=8.0)
    if cold_cap is None:
        binary, forced_answer = None, OUT_OF_TIME
    elif binary and not _logged_in():
        binary = None
        forced_answer = NOT_LOGGED_IN
    else:
        forced_answer = None

    if forced_answer:
        answer = forced_answer
        source = "out-of-time" if forced_answer is OUT_OF_TIME else "not-logged-in"
    elif binary:
        unavailable = False
        # In the user turn, not the system prompt: --continue keeps the
        # original system prompt, so per-turn truth must ride with the question.
        try:
            live = ("\n\n(Room snapshot: " + _room_snapshot() + " " +
                    _screen_line() + " Trust a current snapshot over "
                    "conversation memory. If it says STALE, or the question "
                    "asks for current room state, use the home tools for a "
                    "live read.)" + _today_context())
        except Exception:
            live = ""
        # Same reach, one layer down: mcp__home is an ssh to the Mini, so a
        # simulated run could still move a real light through it.
        allowed = VOICE_ALLOWED_TOOLS
        if devmode.faking("brain"):
            allowed = ",".join(t for t in allowed.split(",")
                               if not t.startswith("mcp__home"))
            sealed = True
        cmd = [binary, "-p", question + where + live,
               "--model", "claude-haiku-4-5-20251001",  # voice favours latency
               "--output-format", "text",
               "--append-system-prompt", VOICE_SYSTEM_PROMPT,
               "--allowedTools", allowed]
        last_ask = st.get("last_ask_at", 0)
        if time.time() - last_ask < CONTINUE_WINDOW:
            cmd.append("--continue")
        try:
            # Same group kill as Burse: `claude -p` starts its MCP servers
            # as children, and they hold the pipe open after it is gone.
            proc = _run_capped(cmd, cold_cap,
                               cwd=os.path.expanduser("~/context"))
            answer = (proc.stdout or proc.stderr).strip() or "I could not work that out."
        except subprocess.TimeoutExpired:
            # A slow answer is not a broken login; do not start the cooldown.
            answer = "Sorry, that took me too long to work out. Ask me again."
        except Exception as e:
            answer = f"I hit an error: {e}"
        if "Not logged in" in answer:
            answer, unavailable = NOT_LOGGED_IN, True

        if unavailable:
            config.update_state(claude_unavailable_at=time.time())
        else:
            def mark_available(state: dict) -> None:
                state["last_ask_at"] = time.time()
                state.pop("claude_unavailable_at", None)

            config.mutate_state(mark_available)
        source = "claude-local"
    else:
        QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with QUEUE_FILE.open("a") as fh:
            fh.write(json.dumps({"at": time.time(), "question": question}) + "\n")
        answer = "Got it. I have written that down for Claude to pick up."
        source = "queued"

    clock.mark(source)
    print(f"ask: {clock.trail()}", file=sys.stderr)
    spoken = None
    if speak:
        try:
            spoken = speech.say(answer[:900], speaker=speaker)
        except Exception as e:
            spoken = {"ok": False, "error": str(e)}
    out = {"ok": True, "source": source, "question": question,
           "answer": answer, "spoken": spoken, "spent": clock.trail()}
    # Say when the answer came from a brain with no hands. In the dev profile
    # the room tools are stripped, so "he did not turn the light on" is not a
    # fact about Jarvis, and anything grading this run has to know that.
    if sealed:
        out["sealed"] = True
    return out


def inbox(clear: bool = False) -> list[dict]:
    if not QUEUE_FILE.exists():
        return []
    items = [json.loads(l) for l in QUEUE_FILE.read_text().splitlines() if l.strip()]
    if clear:
        QUEUE_FILE.unlink(missing_ok=True)
    return items


# Served without a token so the home-screen install can fetch them.
STATIC_FILES = {
    "/manifest.webmanifest": "application/manifest+json",
    "/icon-180.png": "image/png",
    "/icon-192.png": "image/png",
    "/icon-512.png": "image/png",
    # The orb's gradient (ui/src/Circle.jsx). A file rather than something
    # baked into web/os.html: vite inlines every asset into that one page, so
    # 600 KB of video would arrive as 800 KB of base64 on every single load
    # of the stage, and it could never be cached on its own. Unauthenticated,
    # like the icons and the face clips, because the page that wants it is.
    "/orb.mp4": "video/mp4",
}
EARS_CLIENTS_FILE = config.APP_DIR / "var" / "ears_clients.json"

# The hold-to-talk cap, in bytes of 16 kHz mono 16-bit PCM: 32,000 a second.
# Thirty seconds is a long sentence and a small upload (960 KB); the ear cuts
# at the same number, so a phone that ignores this gets a shortened clip
# rather than a refused one.
LISTEN_MAX_BYTES = int(listen.MAX_S * listen.RATE) * 2


def _power_action(body: dict) -> dict:
    """The off switch, from the phone or the OS screen.

    Off is hard and it is deliberate: the wake word is not scored, nothing is
    announced, the alarm does not fire, and a conversation in flight is closed.
    Only this route turns him back on, because an off switch you can shout at
    is not an off switch.
    """
    want = body.get("on")
    if want is None:
        row = standby.toggle(by=str(body.get("by", "app"))[:32])
    else:
        row = standby.set_power(bool(want), by=str(body.get("by", "app"))[:32])
    if row["on"]:
        # Coming back should look like coming back. His face returns to the
        # screen; the lights and the scene are left exactly as they are.
        try:
            stage.show("face")
        except Exception:
            pass
    else:
        try:
            speech.stop_playback()
        except Exception:
            pass
    return {"ok": True, "power": row}


def _power_state() -> dict:
    row = standby.state()
    row["announcements"] = ambient.announce_enabled()
    return row


def _speech_voice_action(body: dict) -> dict:
    """Which voice Jarvis speaks in. `/voices` above names the people he hears;
    this one is his own mouth. Empty name reads back instead of changing."""
    name = (body.get("name") or "").strip()
    if not name:
        out = dict(speech.current_voice())
        out["choices"] = [speech.short_name(v["name"])
                          for v in speech.voice_catalog()]
        return {"ok": True, **out}
    return speech.set_voice(name)


def _voice_action(body: dict) -> dict:
    """Name or forget a voice Jarvis has learned."""
    sid = str(body.get("id", ""))
    if body.get("forget"):
        return voices.forget(sid)
    if "name" in body:
        return voices.label(sid, body.get("name", ""))
    if "note" in body:
        return voices.note(sid, body.get("note", ""))
    raise ValueError("say name, note or forget")


def _devices() -> dict:
    """Which phones are connected right now, and which one holds the mic.
    ears.py owns the connection list; this only reads what it published."""
    try:
        devices = json.loads(EARS_CLIENTS_FILE.read_text()).get("devices", [])
    except Exception:
        devices = []
    return {"ok": True, "mic": settings.get("mic_device"), "devices": devices}


def _set_mic(body: dict) -> dict:
    device_id = str(body.get("id", "")).strip()
    if not device_id:
        raise ValueError("id is required")
    settings.update({"mic_device": device_id})
    return {"ok": True, "mic": device_id}


_VOICE_CACHE: dict = {"at": 0.0, "voices": []}


def _voice_options() -> dict:
    """The ElevenLabs library, cached: the picker asks on every panel open."""
    import time as _time
    if _time.time() - _VOICE_CACHE["at"] > 600:
        try:
            _VOICE_CACHE["voices"] = [
                {"id": v["id"], "name": (v["name"] or "").split(" -")[0]}
                for v in speech.eleven_voices()]
            _VOICE_CACHE["at"] = _time.time()
        except Exception as e:
            return {"ok": False, "error": str(e),
                    "voices": _VOICE_CACHE["voices"]}
    return {"ok": True, "voices": _VOICE_CACHE["voices"]}


def _settings_preview(body: dict) -> dict:
    text = (body.get("text") or "").strip() or (
        "Right, this is how I sound now. Say when it feels right.")
    return speech.say(text)


# One definition of "home", firetv's. A second copy here is what let the two
# ways into the room drift apart: "go home" opened the OS while a cold turn-on
# opened the old stage page.
STAGE_URL = firetv.HOME_URL
WEATHER_PAGE = (f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}"
                "/weather-page")


def _ensure_stage(asked: bool = False) -> dict:
    """Make the TV show the Mini: wake the panel, flip to HDMI 2, and make
    sure the kiosk browser is up. Never closes tabs and never relaunches a
    live browser: this runs on the wake word too, and must not kill a video
    Chris is watching. Use kiosk.alive(), not the Chrome process cmdline: the
    cmdline still shows the launch URL after the tab has navigated away, which
    used to fool this into thinking the browser was gone (or present).

    `asked` is the difference between Chris moving the television and Jarvis
    moving it for him. Without it the input only lands on a panel that is dark
    or already on the Mini; Netflix, YouTube and another socket are his, and
    the stage paints behind them. With it (he said so, or he pressed it in the
    app) the input moves whatever is on.

    Returns what actually happened, because the caller has to be able to tell
    Burse he did not get the screen. A confirmation that the TV moved, when it
    did not, is the failure this room keeps paying for.
    """
    # The TV watcher read the panel a moment ago. When that read says it is
    # lit and on the Mini, there is nothing to move, and the two adb reads
    # that would say so again cost 0.2 s of every press (audit 2026-10-25).
    seen = TVWATCH["bedroom"].seen()
    if (seen.get("reachable") and seen.get("awake") and seen.get("hw") == firetv.MINI_HW
            and seen.get("age") is not None and seen["age"] < TV_READ_TRUST_S):
        sw = {"ok": True, "via": "the watcher's read"}
    else:
        try:
            sw = firetv.switch_input("mini", asked=asked)
        except Exception:
            sw = {}
    if sw.get("held") is True or sw.get("locked") is True:
        return {"took_tv": False, "why": sw.get("why", "the TV is not free")}
    try:
        if not kiosk.alive():
            firetv.show_page(STAGE_URL, asked=asked)
    except Exception:
        pass
    _tv_acted()
    return {"took_tv": True, "why": ""}


# A read of the panel younger than this stands in for a new one.
TV_READ_TRUST_S = 2.0
# How long a press waits for the TV to come to the Mini before it answers.
# The wake goes on after the answer. On 20 Oct, with the TV off the Wi-Fi,
# one Home waited 76 s for it.
WAKE_ANSWER_S = 1.0
_WAKING = threading.Lock()


def _ensure_stage_soon(asked: bool = False, cap: float = WAKE_ANSWER_S) -> dict:
    """_ensure_stage for a press on the remote: the answer waits `cap`
    seconds at most, and the wake finishes on its own. One wake at a time:
    two input-picker walks trade keys and land on the wrong socket, and a
    press that finds a wake on its way needs nothing more. An answer that
    came too late says nothing about the TV, so it holds no note."""
    if not _WAKING.acquire(blocking=False):
        return {"took_tv": True, "why": "", "later": True}
    box: dict = {}

    def run() -> None:
        try:
            box["got"] = _ensure_stage(asked=asked)
        except Exception as e:
            print(f"tv wake: {e}", file=sys.stderr)
        finally:
            _WAKING.release()

    t = threading.Thread(target=run, daemon=True, name="tv-wake")
    t.start()
    t.join(cap)
    return box.get("got") or {"took_tv": True, "why": "", "later": True}


# --- the active screen ---
# The screen the TV holds when Jarvis has nothing else to show: his face, plus
# the handful of numbers worth a glance. The page polls /screen for the data
# and decides when to trade the face for the dashboard.
SCREEN_TTL = {"playing": 15.0, "money": 60.0, "fin": 300.0,
              "queue": 5.0, "desk": 30.0}
PNL_API = config.ENV.get("PNL_API", "http://127.0.0.1:5054/api/overview")
_SCREEN_CACHE: dict[str, tuple[float, dict]] = {}


def _screen_cached(key: str, fn) -> dict:
    """Poll-friendly cache: the TV asks often, the sources are metered."""
    hit = _SCREEN_CACHE.get(key)
    if hit and time.time() - hit[0] < SCREEN_TTL[key]:
        return hit[1]
    try:
        value = fn()
    except Exception as e:
        value = {"error": str(e)[:120]}
    _SCREEN_CACHE[key] = (time.time(), value)
    return value


def _screen_fin() -> dict:
    """FinHub for the board tile: three numbers, not the books."""
    m = finhub.summary()
    return {"net_worth": m["net_worth"],
            "change": m.get("change_vs_last_month", 0),
            "unpaid": len(m["unpaid_bills"])}


def _screen_playing() -> dict:
    """What Spotify is playing, and where it is coming out.

    Chris, 2026-09-02: "sometimes he'll say now playing and nothing is
    playing." Spotify was telling the truth every time; the sound was not
    arriving. The Mini's output is the television over HDMI, where macOS
    reports no software volume at all, so the only knobs are Spotify's own
    device volume and the TV's, and the room is silent whenever either one is
    down. `device` and `volume` come along now so the screen and the answer
    can say which speaker and how loud instead of just "now playing".
    """
    st = spotify.player_state()
    if not st.get("track"):
        return {"playing": False}
    return {"playing": bool(st.get("playing")), "track": st.get("track"),
            "artist": st.get("artist"), "art": st.get("art"),
            "device": st.get("device"), "volume": st.get("volume")}


def _screen_money() -> dict:
    """Read-only equity and today's P&L from the Kalshi P&L dashboard."""
    with urllib.request.urlopen(PNL_API, timeout=5) as r:
        data = json.loads(r.read().decode())
    return {"equity": data.get("total_equity_usd"),
            "today": data.get("today_pnl_usd")}


def _host(url: str | None) -> str:
    from urllib.parse import urlparse
    try:
        return (urlparse(url or "").hostname or "").lower().removeprefix("www.")
    except Exception:
        return ""


# What the browser panel is showing, in words, as the appliance last read it.
#
# Pushed rather than pulled. A synchronous "ask the screen what it says" would
# be a round trip through the long-poll, the page and the app while a voice
# answer waits on it. The appliance reads the page after every navigation and
# every scroll and posts it here, so reading is a lookup and staleness is
# visible instead of being hidden behind a timeout.
#
# In memory, not on disk: it is a cache of somebody else's screen, it is
# meaningless after a restart, and it can be a page from Chris's inbox.
_PANEL_TEXT: dict = {"text": "", "url": "", "at": 0.0, "y": 0, "end": True,
                     "by": "", "elements": []}
PANEL_TEXT_MAX = 4000
# When the server asked the app for its first read since it started.
_PANEL_ASKED = {"at": 0.0}

# One click at a time, and the caller waits for the screen to say what it did.
# What the appliance last said it did. There is deliberately no id counter
# here: stage.act stamps the id, and a second counter beside it was the bug.
# The two only agreed while every act was a click; one scroll moved stage's
# counter and not this one, and from then on every click and every keystroke
# reported "the screen did not answer" while working perfectly. Burse was
# told his own successful actions had failed, so he retried them or invented
# a way around them.
_CLICK: dict = {"result": None}
_CLICK_LOCK = threading.Lock()
_ACT_RESULTS: dict[int, dict] = {}
_ACT_RESULT_COND = threading.Condition()
CLICK_WAIT_S = 6.0

# How many screens down a described pick will look before it gives up. Four
# is roughly a page of YouTube results. Unbounded looking on an infinite feed
# never ends, and one screen is not looking at all.
PICK_SCROLLS = 4


def _panel_js() -> dict:
    """The one snapshot script, handed to the appliance.

    Deliberately not a copy in Swift. `browse.py` runs this same script in the
    Chrome on the Mini, and the whole value of `ref_7` is that it means the
    same thing wherever it came from. Two copies of a DOM walker drift, and
    the drift shows up as a click landing on the wrong element.
    """
    from homectl import browse
    return {"ok": True, "js": browse.SNAPSHOT_JS}


def _back_item(item) -> dict:
    """The page behind the panel's page, as the appliance reported it: a
    title and an address, or {} for none."""
    if not isinstance(item, dict) or not str(item.get("url") or "").startswith(("http://", "https://")):
        return {}
    return {"title": str(item.get("title") or "")[:120], "url": str(item["url"])[:500]}


def _panel_text_put(body: dict) -> dict:
    """The appliance reporting what its panel says. Observation, not intent."""
    text = str(body.get("text") or "")
    els = body.get("elements") or []
    def _box(b):
        if not isinstance(b, dict):
            return None
        try:
            return {k: round(max(0.0, min(1.0, float(b.get(k) or 0))), 3)
                    for k in ("x", "y", "w", "h")}
        except (TypeError, ValueError):
            return None

    def _int(v):
        try:
            return int(v or 0)
        except (TypeError, ValueError):
            return 0

    _PANEL_TEXT.update({
        "text": text[:PANEL_TEXT_MAX],
        "truncated": len(text) > PANEL_TEXT_MAX,
        # What is in front of him now, as opposed to the top of the document.
        "visible": str(body.get("visible") or "")[:3000],
        "headings": [{"level": _int(h.get("level")),
                      "text": str(h.get("text") or "")[:80],
                      "y": round(float(h.get("y") or 0), 3)}
                     for h in (body.get("headings") or [])[:24]
                     if isinstance(h, dict)],
        "height": _int(body.get("height")),
        "viewport": {"w": _int((body.get("viewport") or {}).get("w")),
                     "h": _int((body.get("viewport") or {}).get("h"))},
        "url": str(body.get("url") or "")[:500],
        "title": str(body.get("title") or "")[:200],
        "y": int(body.get("y") or 0),
        "end": bool(body.get("end", True)),
        "by": str(body.get("by") or "")[:40],
        # The page Back goes to, for the phone's Back key to name
        # (BrowserPanel.backReport): {} on an app's first page. A TV app
        # built before 2026-10-26 sends none, and None means "not known".
        "back": _back_item(body.get("back")) if "back" in body else None,
        # `where` carries through. It is what separates a search result from
        # the site's own furniture, and dropping it here is what left Burse
        # clicking YouTube's hamburger when Chris asked for the first video.
        "elements": [{"ref": str(e.get("ref") or "")[:12],
                      "kind": str(e.get("kind") or "")[:24],
                      "label": str(e.get("label") or "")[:70],
                      "where": ("chrome" if e.get("where") == "chrome"
                                else "content"),
                      "area": max(0, int(e.get("area") or 0)),
                      # How far down the page it sits. The order already
                      # carries it, but a number that never arrives cannot be
                      # checked, and "the first one" is a claim about this.
                      "top": int(e.get("top") or 0),
                      "left": int(e.get("left") or 0),
                      # Where it goes. Not to follow, and never trusted as an
                      # instruction: it is how a result is told apart from a
                      # link to a person, which is a distinction the label
                      # cannot make.
                      "href": str(e.get("href") or "")[:200],
                      "onscreen": bool(e.get("onscreen")),
                      **({"sponsored": True} if e.get("sponsored") else {}),
                      **({"newtab": True} if e.get("newtab") else {}),
                      **({"box": _box(e.get("box"))} if _box(e.get("box")) else {}),
                      **({"value": str(e["value"])[:40]} if e.get("value") else {}),
                      **({"state": str(e["state"])[:32]} if e.get("state") else {}),
                      **({"options": [str(o)[:30] for o in e["options"][:12]]}
                         if isinstance(e.get("options"), list) else {})}
                     for e in els if isinstance(e, dict)][:120],
        "at": time.time(),
    })
    return {"ok": True, "chars": len(_PANEL_TEXT["text"]),
            "elements": len(_PANEL_TEXT["elements"])}


def _not_an_image(url: str) -> str:
    """Why this URL cannot go on the screen, or "" if it can.

    Chris asked for a photo of a panda and got the broken-image glyph. The
    model had supplied a Wikimedia thumbnail path out of its own memory, and
    a remembered image URL is a guess: the hash directories in that path have
    to match the file, and this one returned 400. Nothing checked, so the
    screen showed the failure and said nothing, and Burse said "there you go".

    The fetch is the same request the screen was about to make anyway, one
    second earlier and with somewhere to report the answer.
    """
    if (url or "").startswith("data:image/"):
        return ""            # carries its own bytes; there is nothing to miss
    if not re.match(r"^https?://", url or ""):
        return "an image needs a full http or https address"
    try:
        req = urllib.request.Request(url, method="HEAD", headers={
            # Some hosts refuse an unknown client outright, and a refusal
            # here would read as a dead link rather than a shy server.
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                          "AppleWebKit/605.1.15 (KHTML, like Gecko)"})
        with urllib.request.urlopen(req, timeout=6) as r:
            kind = (r.headers.get("Content-Type") or "").split(";")[0].strip()
    except Exception as e:
        code = getattr(e, "code", None)
        return (f"that image address does not work ({code or e}). Do not "
                "guess image addresses from memory; they are almost always "
                "wrong. Use look_up with kind images to find a real one, or "
                "browse to show a page.")
    if not kind.startswith("image/"):
        return (f"that address is {kind or 'not an image'}, so it cannot go "
                "up as one. Use browse to show a page, or look_up with kind "
                "images to find a picture.")
    return ""


def _panel_text_get(full: bool = False) -> dict:
    """What the panel says, with its age, because a stale answer read out loud
    as if it were live is worse than no answer.

    `full` carries everything the walker saw: boxes, values, the visible
    text. The voice gets the compact read, because a tool result is context
    the model has to read past before it can speak."""
    from homectl import browse
    # A closed page is not a stale page, it is no page. The cache used to
    # outlive the panel: seconds after "close that page" this still handed
    # back 1766 characters of the Mango article with age 5s and stale False,
    # and the only thing reading it is Burse answering "what's on the screen"
    # and "read it to me". The age check cannot catch this, because the ghost
    # is young. Ask what the stage is actually drawing.
    kind = (stage.state() or {}).get("kind")
    if kind and kind != "panel":
        return {"ok": False, "text": "",
                "why": f"no page is open; the screen is showing {kind}"}
    row = dict(_PANEL_TEXT)
    if not row["at"]:
        # Nothing cached. That is the ordinary state after homectl restarts,
        # because this cache lives in memory: the panel is still up on the
        # screen, showing a page, and the room has simply forgotten what it
        # says. Every deploy left Burse blind to a page Chris could see, until
        # something happened to make the panel navigate. Ask the screen.
        row = _read_panel_now() or row
    if not row["at"]:
        return {"ok": False, "why": "the appliance has not read a page yet",
                "text": ""}
    # Fenced on the way out, the same way browse.read() fences Chrome's. This
    # is a web page, and a web page can be an email somebody else wrote.
    row["text"] = browse._fence(row["text"])
    if full:
        row["visible"] = browse._fence(row.get("visible") or "")
    else:
        row.pop("visible", None)
        row.pop("viewport", None)
        row["elements"] = [{k: v for k, v in e.items() if k != "box"}
                           for e in row.get("elements") or []]
    row["age_s"] = round(time.time() - row["at"], 1)
    row["stale"] = row["age_s"] > 60
    # The same list stage_pick counts, with the same numbers on it. These were
    # computed apart: the read handed back sixty handles ranked by prominence
    # and the pick counted a deduplicated dozen by position, so "the third
    # one" meant two different things depending on which call was made. One
    # list, numbered once, and the read now shows what the ordinal will hit.
    row["numbered"] = [{"n": i, "label": e.get("label") or "", "ref": e["ref"]}
                       for i, e in enumerate(_results(row.get("elements") or []),
                                             start=1)]
    row["kind"] = _page_kind(row)
    row["ok"] = True
    return row


def _read_panel_now(wait_s: float = 4.0) -> dict | None:
    """Ask the screen to read the page it is showing, and wait for it.

    Returns the fresh row, or None if no panel is open or the screen did not
    answer. The read is pushed as an act and comes back as its own POST, so
    there is nothing to await but the cache changing.

    Waits for a read NEWER than the one already in hand. It used to return the
    moment the cache held anything at all, which after a restart was right and
    at every other moment was wrong: the cache is nearly always full, so this
    handed back the page from before the click and called it fresh. That is
    exactly the read `landed` is built on, and a stale one there reports the
    old page as the place the click went.
    """
    if (stage.state() or {}).get("kind") != "panel":
        return None
    before = _PANEL_TEXT["at"]
    stage.act({"do": "read"})
    deadline = time.time() + wait_s
    while time.time() < deadline:
        time.sleep(0.05)
        if _PANEL_TEXT["at"] and _PANEL_TEXT["at"] != before:
            return dict(_PANEL_TEXT)
    return None


# Links that lead to somebody rather than to something.
#
# Deliberately only the unambiguous ones. "c/" and "u/" are also channel
# prefixes on YouTube and are single letters that mean something else on
# plenty of other sites, and wrongly hiding a real result is worse than
# occasionally offering a profile.
_IS_SOMEBODY = re.compile(r"(^|/)(@[^/]+|channel/|user/|profile/)")

# A vertical clip, not a video. YouTube puts a shelf of five Shorts between
# the first and second real result, and their titles are stuffed with the
# words people search for. Asked for "how to ollie on a skateboard" the
# 4-minute lesson scored two words of three and the Short "How to Ollie on a
# Skateboard in Slow Motion" scored three, so `like` picked the Short. Every
# time. Chris, 2026-09-04: "every time I ask Jarvis to play a YouTube video,
# he always plays a short." A Short is only a result when he says the word.
_IS_A_SHORT = re.compile(r"youtube\.com/shorts/|(^|/)shorts/", re.I)
_ASKS_FOR_SHORTS = re.compile(r"\bshorts?\b", re.I)


def _is_short(e: dict) -> bool:
    return bool(_IS_A_SHORT.search(e.get("href") or ""))


def _results(els: list[dict], shorts: bool = False) -> list[dict]:
    """The things on the page a person would count, top to bottom.

    `shorts` lets a Short count. Off by default: see _IS_A_SHORT.

    A page offers the same card under several handles: YouTube gives one
    search result a thumbnail link, a title link and a channel link, all
    starting at the same height. Counting handles therefore counts nothing
    Chris can see, so cards at the same height collapse to the biggest one,
    which is the one worth clicking.

    Ordered by position, never by size. "The first one" is a claim about the
    top of the screen, and the ranked read is deliberately not in that order:
    it puts the most prominent thing first so a model reading it starts
    somewhere sensible.

    Links to one address are one thing, whatever cell they sit in. YouTube's
    thumbnail and title are a hand's width apart and both open the same
    video, so on 2026-09-04 "the first one" was the thumbnail ("14:38 Now
    playing") and "the second one" was the same video again. The one that
    carries words wins over the one that is a picture: it is the name he
    hears, and the click lands on the same page.
    """
    best: dict[tuple, dict] = {}
    # The addresses that a picture link opens. Only those fold: the walker
    # marks the thumbnail, and any link with words to the same place is its
    # title.
    pictured = {e.get("href") for e in els if e.get("picture") and e.get("href")}
    for e in els:
        if e.get("where") != "content" or not (e.get("label") or "").strip():
            continue
        if e.get("kind") != "link":
            continue          # a control is not a result, whatever its size
        if e.get("sponsored"):
            continue          # an advert is not a result either
        if _IS_SOMEBODY.search(e.get("href") or ""):
            # A channel banner is the biggest thing at the top of a YouTube
            # search and it is not something you can play. Asked for "the
            # first one" Burse opened /@KOTARO_OTTER and reported it as a
            # video coming right up. A link to a person is navigation.
            continue
        if not shorts and _is_short(e):
            continue          # a Short is not a video unless he asked for one
        # Both axes. Keying on height alone was right for a list and wrong
        # for a grid: YouTube's home page puts three videos in a row at the
        # same height, and they collapsed into one.
        cell = (int(e.get("top") or 0) // 24, int(e.get("left") or 0) // 40)
        key = ("href", e["href"]) if e.get("href") in pictured else ("cell",) + cell
        cur = best.get(key)
        if cur is None or _worth_more(e, cur):
            best[key] = e
    return sorted(best.values(),
                  key=lambda e: (int(e.get("top") or 0) // 24,
                                 int(e.get("left") or 0) // 40))


def _worth_more(e: dict, cur: dict) -> bool:
    """Which of two handles to one thing stands for it: words before a
    picture, then the bigger one."""
    if bool(cur.get("picture")) != bool(e.get("picture")):
        return not e.get("picture")
    return e["area"] > cur["area"]


# Words that carry no meaning in "the one about spy cameras". Stripping them
# is what lets a spoken description match a written title: nobody says the
# words a page uses, they say the two that matter.
_NOISE = {"the", "a", "an", "one", "ones", "that", "this", "those", "these",
          "it", "of", "for", "about", "with", "and", "to", "on", "in", "at",
          "is", "was", "my", "his", "her", "their", "video", "vid", "clip",
          "thing", "item", "result", "link", "page", "please", "click",
          "play", "open", "pick", "choose", "select", "watch", "show", "me"}


def _stem(word: str) -> str:
    """Enough of a word to match its plural. Chris says "cameras", the title
    says "camera", and no match at all is a worse answer than a loose one."""
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9']+", (text or "").lower())
            if w not in _NOISE}


def _like(want: str, found: list[dict]) -> list[dict]:
    """The countable things that match a description, best first.

    Counting works and it is not how anyone talks. "Play the one about spy
    cameras" is the ordinary sentence, and it used to mean: read sixty
    entries, decide which is which, produce a number. This scores the labels
    instead, so the page does the matching against words Chris actually said.

    Half the asked-for words have to land. A single common word matching is
    how you click the wrong video with confidence.
    """
    want_w = _words(want)
    if not want_w:
        return []
    scored = []
    for e in found:
        hit = want_w & _words(e.get("label") or "")
        if not hit:
            continue
        score = len(hit) / len(want_w)
        if score < 0.5:
            continue
        scored.append((score, e))
    scored.sort(key=lambda r: (-r[0], int(r[1].get("top") or 0)))
    return [e for _, e in scored]


def _clickable_like(want: str, els: list[dict]) -> dict | None:
    """The one control on the page that a description means, or None.

    `_like` scores the countable results, which are links. This scores every
    control the page has (a button, a tab, a checkbox, a link in the header),
    because "press continue" is about a button and "the first one" is about
    a result, and they are different lists.

    When several match, choose; never ask. Ranked:
      an exact phrase over a partial one ("I am 18 or older" over "18"),
      the whole description over half of it,
      on the screen over off it,
      the content over the chrome,
      bigger over smaller (a button over the same word in a footer link),
      higher over lower.
    """
    want_w = _words(want)
    phrase = re.sub(r"\s+", " ", (want or "").strip().lower())
    if not want_w and not phrase:
        return None
    scored = []
    for e in els:
        label = (e.get("label") or "").strip()
        if not label:
            continue          # an unlabelled control cannot be clicked safely
        low = re.sub(r"\s+", " ", label.lower())
        exact = 1 if phrase and phrase in low else 0
        hit = want_w & _words(label)
        score = len(hit) / len(want_w) if want_w else 0.0
        if not exact and score < 0.5:
            continue
        scored.append(((exact, score, 1 if e.get("onscreen", True) else 0,
                        1 if e.get("where", "content") == "content" else 0,
                        int(e.get("area") or 0), -int(e.get("top") or 0)), e))
    if not scored:
        return None
    scored.sort(key=lambda r: r[0], reverse=True)
    best = dict(scored[0][1])
    best["others"] = len(scored) - 1
    # Two buttons that say the same words ("Continue" and "Continue") are a
    # tie that only their position breaks, and position is a guess. The
    # caller turns the numbers on for a tie instead of guessing.
    same = re.sub(r"\s+", " ", (best.get("label") or "").strip().lower())
    best["ties"] = sum(1 for _, e in scored[1:]
                       if e.get("onscreen", True)
                       and re.sub(r"\s+", " ", (e.get("label") or "").strip().lower()) == same)
    return best


def _page_mark(row: dict | None) -> tuple:
    """What a page looks like from here: address, title and its first words.
    Two marks that agree mean the click changed nothing he can see."""
    row = row or {}
    return (row.get("url") or "", row.get("title") or "",
            (row.get("text") or "")[:2000])


def _landed(wait_s: float = 3.0, before: tuple | None = None) -> dict:
    """Where the page ended up, read off the screen after the fact.

    Every action here used to answer with its own request: "clicked" is a
    description of what was sent, and Burse read it as an outcome and said
    "first one, coming right up" about a channel page with no video on it.
    This is the observation instead, and it is deliberately the same three
    fields everywhere so there is one thing to say and no arithmetic.

    `before` is the page's mark from just before the act. With it, the
    answer also says whether anything he can see changed, so "Clicked
    Continue" and "the page did not change" arrive in the same breath.
    """
    time.sleep(1.2)
    row = _read_panel_now(wait_s=wait_s)
    if not row:
        return {"landed": "", "landed_title": "",
                "landed_note": "the screen did not say where it went"}
    out = {"landed": row.get("url") or "",
           "landed_title": row.get("title") or "",
           "landed_kind": _page_kind(row)}
    if before is not None:
        out["landed_changed"] = _page_mark(row) != before
    return out


def _click_sentence(out: dict, before_url: str) -> str:
    """The one sentence a click earns, built from the read after it.

    "Opened <page>" when the address moved, "Clicked <label>, but the page
    did not change" when the read after looks like the read before, and
    "Clicked <label>" when it changed in place (a menu, a modal, a tab).
    Never a claim followed by a correction.
    """
    title = _SITE_SUFFIX.sub("", (out.get("landed_title") or "").strip())
    # The words on the element, not its screen-reader name after them:
    # "etnies PROMO / etnies PROMO 14 minutes, 38 seconds" is one title said
    # twice, and he hears it once.
    label = str(out.get("clicked") or "").split(" / ")[0][:60]
    if out.get("landed") and out["landed"] != before_url and title:
        return f"Opened {title[:60]}."
    if out.get("landed_changed") is False:
        return f"Clicked {label}, but the page did not change."
    return f"Clicked {label}."


# A page whose address carries a query. Deliberately the parameter names, not
# the paths: every site invents its own path and they all agree on this.
_RESULTS_URL = re.compile(
    r"[?&](q|query|search_query|search|keyword|term|k)=", re.I)

# A page that is one video. A YouTube watch URL also carries a query, so this
# is tested first or every video reads as a search.
_VIDEO_URL = re.compile(
    r"youtube\.com/watch|youtu\.be/|youtube\.com/shorts|vimeo\.com/\d|"
    r"netflix\.com/watch|twitch\.tv/videos|/video/|\.mp4", re.I)


def _page_kind(row: dict) -> str:
    """What sort of page this is, in one word.

    Burse treats every page the same because he cannot tell them apart, and
    "the first one" means a different thing on a results page than it does on
    an article. Read off the address and the shape, so it costs nothing.

    Honest about its limits: this is a guess from the URL and the counts, not
    a question put to the page. `page` is the answer whenever it does not
    know, and `page` is not a failure.
    """
    url = row.get("url") or ""
    if _VIDEO_URL.search(url):
        return "video"
    if _RESULTS_URL.search(url) or re.search(r"/(search|results)\b", url, re.I):
        return "results"
    n = len(_results(row.get("elements") or []))
    if len(row.get("text") or "") > 1500 and n < 12:
        return "article"
    return "page"


def _panel_where(body: dict | None = None) -> dict:
    """What page is up, without reading the whole thing out.

    A full read is thousands of characters into the model's context, and most
    of the time the question is smaller than that: what am I looking at, and
    how many things can I count on it. Answering that cheaply is what stops
    the expensive call from being made out of habit.
    """
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    row = _read_panel_now() or (dict(_PANEL_TEXT) if _PANEL_TEXT["at"] else None)
    if not row:
        return {"ok": False, "why": "the screen did not answer; try again"}
    found = _results(row.get("elements") or [])
    out = {"ok": True,
           "kind": _page_kind(row),
           "title": row.get("title") or "",
           "url": row.get("url") or "",
           "countable": len(found),
           "at_end": bool(row.get("end")),
           "scrolled": int(row.get("y") or 0),
           "note": "countable is what stage_pick counts. Use stage_read for "
                   "what the page says."}
    shorts = sum(1 for e in row.get("elements") or [] if _is_short(e))
    if shorts:
        out["shorts_skipped"] = shorts
    return out


def _panel_summary(now: float | None = None) -> dict:
    """What the browser panel shows, for room_state.screen, from the cache.

    Every turn the model reads room_state, and until now a browser on the
    screen came back as `showing: panel` and nothing else. So "click the
    third one" or "the one about otters" cost a read of four thousand
    characters first, or more often did not happen: the model answered from
    memory of what it had opened, which is how "I put some examples on the
    screen" got said about a screen showing the news.

    This is the cheap version, from the last read the screen posted, with no
    round trip: the page, what kind of page, and the first few things a
    person would count on it, numbered the way stage_pick counts them. A
    Short is named as one, so he can be asked for by name and never by
    accident.
    """
    now = now or time.time()
    row = _PANEL_TEXT
    # The cache outlives the panel. A closed browser must read as closed.
    if not row.get("at") or (stage.state() or {}).get("kind") != "panel":
        return {}
    out: dict = {"showing": "panel",
                 "page": (row.get("title") or "")[:120],
                 "on_screen_url": row.get("url") or "",
                 "page_kind": _page_kind(row),
                 "read_ago_s": int(max(0.0, now - float(row.get("at") or now)))}
    els = row.get("elements") or []
    found = _results(els)
    if found:
        out["choices"] = [f"{i}. {(e.get('label') or '')[:70]}"
                          for i, e in enumerate(found[:8], 1)]
        out["countable"] = len(found)
    shorts = [e for e in els if _is_short(e) and (e.get("label") or "").strip()]
    if shorts:
        out["shorts"] = [(e.get("label") or "")[:50] for e in shorts[:4]]
        out["shorts_note"] = ("Shorts are not counted and never picked unless "
                              "Chris says the word short")
    heads = [h.get("text") for h in row.get("headings") or [] if h.get("text")]
    if heads:
        out["headings"] = [str(h)[:80] for h in heads[:6]]
    return out


# The stage's own summary carries this when a panel is up. Registered rather
# than imported: stage.py must not know server.py, and the cache lives here.
stage.panel_summary = _panel_summary


# Where a search goes, per site. The model names the site and says the words;
# it never writes the address. Asked to search YouTube for otters, Burse built
# a Google image search and put that on the screen, and nothing could catch it
# because a URL from a model is indistinguishable from a URL from anywhere.
# Where a site lives when Chris names it without naming a topic. "Put on some
# YouTube" is a real request for a real screen, and answering it with "what are
# you looking for?" is a refusal in a friendly voice.
_SITE_HOMES = {
    "google": "https://www.google.com",
    "web": "https://www.google.com",
    "images": "https://images.google.com",
    "news": "https://news.google.com",
    "maps": "https://www.google.com/maps",
    "youtube": "https://www.youtube.com",
    "wikipedia": "https://en.wikipedia.org",
}

_SEARCH_SITES = {
    "google":    "https://www.google.com/search?q={q}",
    "web":       "https://www.google.com/search?q={q}",
    "images":    "https://www.google.com/search?tbm=isch&q={q}",
    "news":      "https://www.google.com/search?tbm=nws&q={q}",
    "maps":      "https://www.google.com/maps/search/{q}",
    "youtube":   "https://www.youtube.com/results?search_query={q}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
}


def _search_url(site: str, what: str) -> str:
    from urllib.parse import quote_plus
    tmpl = _SEARCH_SITES[site]
    return tmpl.format(q=quote_plus(what[:300]))


def _panel_search(body: dict) -> dict:
    _person_took_page(body)
    """Search a named site, on the screen Chris is looking at."""
    site = str(body.get("site") or "google").strip().lower()
    what = str(body.get("what") or body.get("value") or "").strip()
    if site not in _SEARCH_SITES:
        return {"ok": False,
                "why": f"there is no site called {site!r}",
                "the_real_ones": sorted(set(_SEARCH_SITES) - {"web"})}
    if not what:
        # "Hey Jarvis, put on some YouTube." "Throw some YouTube." His words,
        # and the answer used to be {"ok": False, "why": "say what to search
        # for"}, which came out of his mouth as "You gotta tell me what to
        # search for, dude. Nothing showed up." He is in front of a screen he
        # owns. Put the site on it and let him choose from a page.
        #
        # This is the door the bedroom actually uses. The same refusal was
        # fixed first in _watch_on_panel, and the model never went near it:
        # it reaches for browse with action stage_search, which lands here.
        home = _SITE_HOMES.get(site)
        if not home:
            return {"ok": False, "why": "say what to search for"}
        out = _stage_show({"kind": "panel", "src": home,
                           "size": body.get("size") or "full",
                           "at": body.get("at") or "center",
                           "source": body.get("source")})
        return {"ok": True, "opened": site,
                "showing": (out.get("payload") or {}).get("src", ""),
                "note": f"{site} is up on his screen. He can name something "
                        "from the page, or ask for a search.",
                "say": f"{site.title()} is up."}
    out = _stage_show({"kind": "panel", "src": _search_url(site, what),
                       "size": body.get("size") or "half",
                       "at": body.get("at") or "bottom-right",
                       "source": body.get("source")})
    return {"ok": True, "searched": site, "for": what[:80],
            "showing": (out.get("payload") or {}).get("src", ""),
            "note": "the page is on his screen. Use stage_pick to choose one, "
                    "or stage_where to see what came back."}


def _panel_pick(body: dict) -> dict:
    """Click the Nth thing on the page, counted the way Chris counts.

    "Click the first one" used to mean: read the page, find the first entry
    in a list of sixty, and click its handle. Every step of that was the
    model's to get right, and it got it wrong twice on the same page, so the
    ordinal is arithmetic the room does now.

    The read is taken fresh. A handle is only true against the read it came
    from, and a page that is being scrolled and clicked is exactly the page
    where the last read is stale.

    Two ways to say which one, because Chris uses both. `nth` is the ordinal.
    `like` is a description, which is what people actually say: "play the one
    about spy cameras" needs no counting at all, and when nothing on screen
    matches, this scrolls and looks again rather than refusing.
    """
    _person_took_page(body)
    like = str(body.get("like") or "").strip()
    raw = body.get("nth")
    nth = 1
    if not like:
        try:
            # Not `or 1`. Zero is falsy, so that quietly turned "the zeroth
            # one" into "the first one" and the refusal below could never be
            # reached.
            nth = 1 if raw is None or raw == "" else int(raw)
        except (TypeError, ValueError):
            return {"ok": False, "why": "nth must be a number"}
        if nth < 1:
            return {"ok": False, "why": "counting starts at one"}
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    row = _read_panel_now() or (dict(_PANEL_TEXT) if _PANEL_TEXT["at"] else None)
    if not row:
        return {"ok": False, "why": "the screen did not answer; try again"}
    # A Short only counts when he said the word. `shorts` on the body is the
    # watch route passing his words along; `like` is his words themselves.
    shorts = bool(body.get("shorts")) or bool(_ASKS_FOR_SHORTS.search(like))
    found = _results(row.get("elements") or [], shorts=shorts)
    if not found:
        return {"ok": False, "why": "nothing on this page is countable; "
                                    "read it and click a ref instead"}

    looked = 1
    if like:
        # Look down the page before giving up. What Chris asks for is often
        # two rows below the fold, and "I cannot find it" on a page where it
        # is plainly there is the answer that makes the room look broken.
        hits = _like(like, found)
        while not hits and looked <= PICK_SCROLLS and not row.get("end"):
            stage.act({"do": "scroll", "to": "down", "amount": 0.8})
            looked += 1
            row = _read_panel_now() or row
            found = _results(row.get("elements") or [], shorts=shorts)
            hits = _like(like, found)
        if not hits:
            return {"ok": False, "why": f"nothing on this page matches "
                                        f"{like!r}", "looked_screens": looked,
                    "offered": len(found),
                    "note": "read the page and pick a ref, or say which "
                            "number you mean"}
        hit = hits[0]
    else:
        if nth > len(found):
            return {"ok": False, "why": f"there are only {len(found)} to "
                                        "choose from", "offered": len(found)}
        hit = found[nth - 1]
    out = _panel_click({"ref": hit["ref"], "confirm": bool(body.get("confirm"))})
    out["offered"] = len(found)
    if like:
        out["matched"] = hit.get("label") or ""
        out["looked_screens"] = looked
    else:
        out["nth"] = nth
    # `landed` rides on the click itself now, so there is nothing to add here.
    return out


def _panel_click(body: dict) -> dict:
    """Click one element in the browser panel, by the handle from the last read.

    The gate is the same one `browse.py` uses on Chrome, and it is the same
    code rather than a second copy of the idea: a label that reads
    irreversible, or any page where his mail or his money lives, needs Chris
    to have said yes out loud first.

    What is different here is that the decision is made against the labels
    from the last read, not against the live DOM. So the expected label goes
    with the click and the appliance refuses if the element no longer says
    that. Otherwise a page that changed between the read and the click could
    move an innocent label onto a button that sends something.
    """
    _person_took_page(body)
    ref = str(body.get("ref") or "").strip()
    like = str(body.get("like") or "").strip()
    if not ref and not like:
        return {"ok": False, "why": "say which ref, or the words on it"}
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    chose = None
    if not ref:
        # By its words. "Press continue", "click I am 18 or older": Chris
        # names the control, and the model used to hand that name to a route
        # that only took handles, get "say which ref" back, and tell him
        # "which Continue? there are a couple." There was one on the screen.
        # Choosing is the room's job; a description picks the best match and
        # never asks him to count.
        row = _read_panel_now() or (dict(_PANEL_TEXT) if _PANEL_TEXT["at"] else None)
        if not row:
            return {"ok": False, "why": "the screen did not answer; try again"}
        chose = _clickable_like(like, row.get("elements") or [])
        # Nothing says it, or two things say exactly it: the numbers come on
        # and he says one. Tonight 2026-09-04 both cases ended with the model
        # asking "which one?" and him answering a question the screen could
        # have settled. The badge number is the ref, so his answer is a click
        # with no model in it (OP-03b).
        if not chose:
            return dict(_hints_on(), ok=False,
                        why=f"nothing on the screen says {like!r}",
                        say=f"Nothing here says {like[:30]}, say the number.",
                        note="stage_read to see what is there, or stage_find")
        if chose.get("ties"):
            n = int(chose["ties"]) + 1
            return dict(_hints_on(), ok=False, several=n,
                        why=f"{n} things on the screen say {like!r}",
                        say=f"{_count_word(n)} say {like[:30]}, say the number.")
        ref = chose["ref"]
    if not _PANEL_TEXT["at"]:
        return {"ok": False, "why": "nothing has been read yet; read first"}

    found = next((e for e in _PANEL_TEXT["elements"] if e["ref"] == ref), None)
    if not found:
        # A handle from a read that is gone. The page moved since, and the
        # model is not wrong to have used what it was given. One fresh read
        # before refusing: the same ref is usually still there.
        row = _read_panel_now()
        if row:
            found = next((e for e in row.get("elements") or [] if e["ref"] == ref), None)
    if not found:
        return {"ok": False, "why": f"{ref} is not on the page any more; read again"}

    label, url = found["label"], _PANEL_TEXT["url"]
    from homectl.pilot import ceremony as pilot_ceremony, policy as pilot_policy
    tier = pilot_policy.tier(label, url)
    permission = body.get("permission") if isinstance(body.get("permission"), dict) else None
    allowed = False
    order_selector = ""
    order_review: list[str] = []
    if permission:
        capability = str(permission.get("capability") or "")
        supplied = permission.get("action") if isinstance(permission.get("action"), dict) else {}
        actual = pilot_policy.click_action(ref, label, url)
        action_valid = tier != "ceremony"
        if tier == "ceremony" and capability == "purchase":
            order_selector = pilot_policy.order_selector(url)
            structured = (_act({"do": "dom", "selector": order_selector})
                          if order_selector else {"ok": False})
            structured_elements = structured.get("dom") or []
            order_review = [str(e.get("text") or "") for e in structured_elements]
            raw = pilot_policy.order_fact_text(url, structured_elements)
            order = pilot_ceremony.read_order(raw)
            valid, _ = pilot_ceremony.valid_order(order)
            items = pilot_policy.reviewed_items(url, structured_elements)
            if (valid and pilot_policy.trusted_order_page(url)
                    and pilot_policy.ORDER_BUTTON.search(label)
                    and items):
                actual = pilot_policy.purchase_action(ref, label, url, order,
                                                      items, order_review)
                action_valid = True
        required = "purchase" if tier == "ceremony" else "browser_click"
        if capability == required and action_valid and supplied == actual:
            from homectl import permissions
            allowed = permissions.use(capability, actual).get("decision") == "allow"
    # The live conversational tool still carries its old boolean confirmation
    # for ordinary risky clicks. The pilot must use an exact permission, and a
    # ceremony action never accepts a boolean from any caller.
    if tier == "confirm" and not allowed:
        allowed = bool(body.get("confirm")) and body.get("source") != "pilot"
    if tier == "ceremony" and not allowed:
        return {"ok": False, "needs_ceremony": True, "ref": ref, "label": label,
                "say": f"{label!r} is a ceremony action; use place_order."}
    if tier == "confirm" and not allowed:
        return {"ok": False, "needs_confirm": True, "ref": ref, "label": label,
                "say": f"Ask Chris out loud before clicking {label!r}."}

    click_act = {"do": "click", "ref": ref, "expect": label,
                 "expect_url": url}
    if tier == "ceremony":
        click_act.update(order_selector=order_selector,
                         expect_order=order_review)
    before = _page_mark(_PANEL_TEXT)
    got = _act(click_act)
    if not got.get("answered", True):
        return {"ok": False, "ref": ref, "label": label,
                "why": f"the screen did not answer within {CLICK_WAIT_S:g}s. "
                       "It may or may not have clicked; read the panel."}
    if not got.get("ok"):
        return {"ok": False, "ref": ref,
                "why": _act_why(got, ref, label) + "; read again"}
    # Where it actually went, not where it was aimed. Asked to play the first
    # one, Burse clicked a channel banner, landed on a page with no video on
    # it and said "first one, coming right up". A click that reports only its
    # own label lets him narrate the intention; this hands him the outcome.
    out = dict({"ok": True, "clicked": label, "ref": ref},
               **_landed(before=before))
    # Look, then speak: the sentence is the observation, and it carries the
    # "nothing changed" in the same breath instead of a correction later.
    out["say"] = _click_sentence(out, url)
    if chose is not None:
        out["matched"] = label
        out["others"] = int(chose.get("others") or 0)
    return out


# "Skateboarding Tricks 101 - YouTube": the site's name after the dash is
# not something to say out loud.
_SITE_SUFFIX = re.compile(r"\s+[-|:]\s+[^-|:]{1,40}$")


def _click_number(n: int) -> str | None:
    """Click badge `n` and say where it landed, in one short sentence.

    The sentence is built from the observation after the click, never from
    the request: "Opened <new page>" when the address changed, "Clicked
    <label>" when it did not. Returns None only when the click needs his yes,
    so the model can ask him the way it always has.
    """
    if not _PANEL_TEXT["at"]:
        _read_panel_now()
    before = _PANEL_TEXT["url"]
    out = _panel_click({"ref": f"ref_{n}"})
    if out.get("needs_confirm") or out.get("needs_ceremony"):
        return None
    if not out.get("ok"):
        why = str(out.get("why") or "")
        if "not on the page any more" in why or "nothing has been read" in why:
            return "The page changed, say the number again."
        return "That did not click, say the number again."
    return _click_sentence(out, before)


def _panel_type(body: dict) -> dict:
    """Type into a field in the browser panel.

    Two different refusals, and they are different on purpose.

    A password or payment field is refused outright and cannot be confirmed
    past. Chris types those himself; there is no sentence he could say out
    loud that should make this willing to.

    Pressing Enter is what turns typing into an action, so on his mail or his
    money it needs him first. Typing without Enter there is just filling a box
    he can still look at.
    """
    _person_took_page(body)
    from homectl import browse
    ref = str(body.get("ref") or "").strip()
    text = str(body.get("text") or body.get("value") or "")
    enter = bool(body.get("enter"))
    if not ref:
        return {"ok": False, "why": "say which ref"}
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    if not _PANEL_TEXT["at"]:
        return {"ok": False, "why": "nothing has been read yet; read first"}

    found = next((e for e in _PANEL_TEXT["elements"] if e["ref"] == ref), None)
    if not found:
        return {"ok": False, "why": f"{ref} was not in the last read; read again"}

    # The field's own words: its label, and what kind of field the snapshot
    # said it was. `password field` comes straight from the input's type.
    about = f"{found['label']} {found['kind']}"
    if browse.SECRET_FIELD.search(about):
        return {"ok": False, "refused": True, "ref": ref,
                "why": "that is a password or payment field. Chris types "
                       "those himself, never me. This one cannot be confirmed "
                       "past; do not ask him, just say you will not."}

    url = _PANEL_TEXT["url"]
    from homectl.pilot import policy as pilot_policy
    if enter and pilot_policy.is_checkout_url(url):
        return {"ok": False, "needs_ceremony": True, "ref": ref,
                "label": found["label"],
                "say": "Enter is disabled on a checkout page; use place_order."}
    if enter and browse.SENSITIVE.search(url or "") and not bool(body.get("confirm")):
        return {"ok": False, "needs_confirm": True, "ref": ref,
                "label": found["label"],
                "say": "Typing here is fine, but pressing Enter on his mail or "
                       "his money can send something. Ask Chris out loud, and "
                       "call again with confirm true only if he says yes."}

    got = _act({"do": "type", "ref": ref, "expect": found["label"],
                "expect_url": url, "text": text, "enter": enter})
    if not got.get("answered", True):
        return {"ok": False, "ref": ref,
                "why": f"the screen did not answer within {CLICK_WAIT_S:g}s; "
                       "read the panel"}
    if not got.get("ok"):
        return {"ok": False, "ref": ref,
                "why": _act_why(got, ref, found["label"]) + "; read again"}
    # Same reason as click. Enter on a search box is a navigation, and
    # "typed" is a description of the keystroke, not of the page that came
    # back. Only Enter can move the page, so only Enter pays for the read.
    if not enter:
        return {"ok": True, "typed": text[:60], "ref": ref, "enter": False,
                "note": "nothing was submitted; the box now holds that text"}
    return dict({"ok": True, "typed": text[:60], "ref": ref, "enter": True},
                **_landed())


def _act_id(snap: dict) -> int:
    """The id the appliance will echo back for this act.

    stage.act stamps its own id over whatever the payload carried, so reading
    it back off the returned snapshot is the only way to wait on the right
    number. Passing an id in and hoping it survives is what broke.
    """
    return int(((snap or {}).get("act") or {}).get("id") or 0)


def _await_act(act_id: int, timeout: float | None = None):
    """Wait for the screen to say what it did. None means it never said.

    Answering without this would be answering with the request. This route has
    no idea whether the element was still there, and "typed" for a keystroke
    that never landed is the worst direction to be wrong in.

    `timeout` is for the acts that are slow by design: a wait, a photograph.
    Everything else keeps the click's six seconds.
    """
    deadline = time.time() + (timeout or CLICK_WAIT_S)
    with _ACT_RESULT_COND:
        while time.time() < deadline:
            got = _ACT_RESULTS.pop(act_id, None)
            if got is not None:
                return got
            # Compatibility for old test fakes and an appliance answering
            # during a rolling deploy. Production answers also live above.
            with _CLICK_LOCK:
                got = _CLICK["result"]
                if got and got.get("id") == act_id:
                    return got
            _ACT_RESULT_COND.wait(min(0.05, max(0.0, deadline - time.time())))
    return None


def _act_why(got: dict, ref: str, label: str) -> str:
    return {"gone": f"{ref} is not on the page any more",
            "changed": f"{ref} no longer says {label!r}, it says "
                       f"{got.get('now', '')!r}. The page changed under the "
                       "read, so nothing happened"}.get(
                           got.get("why", ""), got.get("why", "it failed"))


def _video_row(v) -> dict | None:
    """One video of a YouTube page's list, in a fixed shape, or None. The
    id is YouTube's eleven letters and the list a playlist's own, so a tap
    on the phone can only ever open a YouTube video."""
    if not isinstance(v, dict) or not re.fullmatch(r"[\w-]{11}", str(v.get("id") or "")):
        return None
    lst = str(v.get("list") or "")
    return {"id": v["id"], "title": str(v.get("title") or "")[:200],
            "channel": str(v.get("channel") or "")[:80], "views": str(v.get("views") or "")[:40],
            "age": str(v.get("age") or "")[:40],
            "length": str(v.get("length") or "") if re.fullmatch(r"\d{1,3}(:\d\d){1,2}", str(v.get("length") or "")) else "",
            "live": bool(v.get("live")), "short": bool(v.get("short")),
            "list": lst if re.fullmatch(r"[\w-]{2,64}", lst) else "", "mix": bool(v.get("mix"))}


def _episode_row(ep) -> dict | None:
    """Which episode of a show is on (tvos/media.js, episode). Two names and
    two numbers, each checked: a streaming site's page wrote them.
    livingroom/server.mjs episodeRow is the same."""
    if not isinstance(ep, dict):
        return None

    def number(v, most):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= most
        return int(v) if ok else None
    row = {"show": str(ep.get("show") or "")[:120], "season": number(ep.get("season"), 999),
           "number": number(ep.get("number"), 9999), "name": str(ep.get("name") or "")[:120]}
    return row if row["number"] is not None or row["name"] else None


def _act_result(body: dict) -> dict:
    """The appliance saying what a click, a keystroke or a video actually did.

    The extra fields are the whole point for media: whether the video is
    paused is something only the page can answer, and a fixed four-key shape
    dropped it on the floor, so the room reported "playing" because playing
    was what it asked for. Whitelisted and coerced rather than merged: this
    body arrives over HTTP and is not a trusted shape.
    """
    got = {"id": int(body.get("id") or 0),
           "ok": bool(body.get("ok")),
           "why": str(body.get("why") or "")[:120],
           "now": str(body.get("now") or "")[:70]}
    for key in ("paused", "muted", "moved", "running", "stopped", "secret",
                "silent", "next", "previous", "fullscreen", "retry", "comments", "signed", "home_wait",
                "ad", "skippable"):
        if key in body:
            got[key] = bool(body.get(key))
    for key in ("url", "clicked", "chose", "label", "tag", "href"):
        if body.get(key):
            got[key] = str(body[key])[:300]
    # A page that asks the room for a real arrow key (tvos/media.js on
    # YouTube Shorts). Two names and nothing else.
    if body.get("key") in ("up", "down"):
        got["key"] = body["key"]
    # Where a step through the screensaver's themes landed (tvos/os.js,
    # theme()). It was dropped here, so the bedroom's phone said "The
    # screensaver did not answer." after a step the TV had taken. The pretend
    # TV skips this filter; tools/remote_real.py found it on 2026-10-04.
    # A name, a short label and two small numbers, and nothing else.
    t = body.get("theme")
    if isinstance(t, dict) and re.fullmatch(r"[a-z0-9-]{1,40}", str(t.get("scene") or "")):
        try:
            got["theme"] = {"scene": str(t["scene"]), "name": str(t.get("name") or "")[:60],
                            "n": max(0, min(999, int(t.get("n") or 0))),
                            "of": max(0, min(999, int(t.get("of") or 0)))}
        except (TypeError, ValueError):
            pass
    # The phone's video buttons (tvos/media.js). These fields were dropped
    # here, so the bedroom's phone never heard "no video on this page" and
    # showed the playback buttons over every menu, with no title and no
    # Next, Skip or Captions (Chris, 2026-10-02: "playback is very buggy").
    if isinstance(body.get("found"), bool):
        got["found"] = body["found"]
    for key in ("app", "kind", "title", "artist", "skip", "say", "verb"):
        if body.get(key):
            got[key] = str(body[key])[:200]
    ep = _episode_row(body.get("episode"))
    if ep:
        got["episode"] = ep
    for key in ("captions", "liked", "shuffle"):
        # Three answers: on, off, and "this video has none" (null).
        if key in body:
            got[key] = None if body[key] is None else bool(body[key])
    for key in ("at", "length", "w", "h", "ms", "waited", "of", "pressed", "ad_left"):
        try:
            if body.get(key) is not None:
                got[key] = int(body[key])
        except (TypeError, ValueError):
            pass
    try:
        if body.get("zoom") is not None:
            got["zoom"] = round(float(body["zoom"]), 2)
    except (TypeError, ValueError):
        pass
    # Where to click, as a share of the screen (tvos/media.js skip_at).
    spot = body.get("click")
    if isinstance(spot, dict):
        try:
            got["click"] = {k: max(0.0, min(1.0, float(spot[k]))) for k in ("x", "y")}
        except (KeyError, TypeError, ValueError):
            pass
    if isinstance(body.get("options"), list):
        got["options"] = [str(o)[:60] for o in body["options"][:20]]
    # The videos a YouTube page shows (tvos/media.js, list): the phone draws
    # them as its own list. Each one checked, since a page wrote them.
    # `home` is the TV's own picks while a video is on.
    for key in ("videos", "home"):
        if isinstance(body.get(key), list):
            got[key] = [row for row in (_video_row(v) for v in body[key][:40]) if row]
    for key, pattern in (("page", r"[a-z]{1,12}"), ("playing", r"[\w-]{11}")):
        if re.fullmatch(pattern, str(body.get(key) or "")):
            got[key] = str(body[key])
    if isinstance(body.get("dom"), list):
        got["dom"] = [{"tag": str(e.get("tag") or "")[:16],
                       "id": str(e.get("id") or "")[:120],
                       "testid": str(e.get("testid") or "")[:120],
                       "cls": str(e.get("cls") or "")[:120],
                       "text": str(e.get("text") or "")[:500],
                       "box": e.get("box") if isinstance(e.get("box"), dict) else {}}
                      for e in body["dom"][:120] if isinstance(e, dict)]
    if isinstance(body.get("found"), list):
        # The same shape the read hands out, so a ref found here is a ref
        # the click gate will recognise.
        got["found"] = [{"ref": str(e.get("ref") or "")[:12],
                         "label": str(e.get("label") or "")[:70],
                         "kind": str(e.get("kind") or "")[:24],
                         "where": str(e.get("where") or "")[:8],
                         "onscreen": bool(e.get("onscreen")),
                         "top": int(e.get("top") or 0)}
                        for e in body["found"][:12] if isinstance(e, dict)]
    if body.get("jpeg"):
        # A photograph rides in as base64. Decoded here, once, and kept as
        # bytes: nothing downstream should ever see a 130KB string.
        try:
            got["jpeg"] = base64.b64decode(str(body["jpeg"]), validate=False)
        except Exception:
            got["ok"] = False
            got["why"] = "the photograph did not decode"
    # A read of the video (tvos/media.js status, or the look after a press):
    # the newest one stands in when a close cannot wait for its own.
    if got["ok"] and isinstance(got.get("found"), bool) and "at" in got:
        _LAST_VIDEO.update(t=time.time(), row=dict(got))
        if got["found"] and got.get("paused") is False:
            _LAST_VIDEO["played"] = time.time()
    with _CLICK_LOCK:
        _CLICK["result"] = got
    with _ACT_RESULT_COND:
        _ACT_RESULTS[got["id"]] = got
        # A dead caller cannot make this cache grow forever.
        for old in sorted(_ACT_RESULTS)[:-64]:
            _ACT_RESULTS.pop(old, None)
        _ACT_RESULT_COND.notify_all()
    return {"ok": True}


# What the room can do to a video. Deliberately verbs a person would say out
# loud, not the site's controls: every site draws its own play button and moves
# it on a redesign, while the video element behaves the same everywhere.
MEDIA_VERBS = ("play", "pause", "toggle", "forward", "back", "restart",
               "mute", "unmute",
               # The phone's video card (tvos/media.js): a status read, a jump
               # to a time, and the site's own next, skip, captions and full
               # screen buttons, plus the music player's heart and shuffle.
               "status", "seek", "next", "previous", "skip", "captions", "fullscreen",
               "exit_fullscreen", "like", "shuffle",
               # Where the Skip button is, for a real click (homectl/tvos.py
               # Remote._skip). The room's own, never sent by the phone.
               "skip_at",
               # TikTok's and Reels' own comments and save buttons, and 2x.
               # Comments open on YouTube too.
               "comments", "save", "speed",
               # The videos a YouTube page shows, for the phone's own list,
               # and a scroll of the open comments (2026-10-25).
               "list", "comments_up", "comments_down")
NAV_WAYS = ("back", "forward", "reload")


def _clock(seconds) -> str:
    """Seconds as a person says them. 3723 is "1:02:03", not "3723 seconds"."""
    try:
        n = max(0, int(seconds))
    except (TypeError, ValueError):
        return "0:00"
    h, m, sec = n // 3600, (n % 3600) // 60, n % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


# Where a spoken question actually gets looked up. Maps for anything that is
# a journey, the plain web for everything else.
LOOKUP_KINDS = ("web", "maps", "images", "news")
_MAPS_WORDS = ("directions", "how do i get", "how to get", "drive to",
               "walk to", "route to", "way to", "near me", "nearest",
               "close to me", "around here")
# Asking to SEE something is an image search, not a web search. Chris asked
# for a photo of a panda; the model reached for a remembered image address
# instead, which was a guess, and the screen showed a broken-image glyph.
_IMAGE_WORDS = ("photo of", "photos of", "picture of", "pictures of",
                "image of", "images of", "pic of", "pics of",
                "what does", "show me a", "show me some")


def _lookup_url(what: str, kind: str) -> str:
    """Where a look-up goes. One table with stage_search, so the two cannot
    drift into sending the same words to different places."""
    return _search_url(kind if kind in _SEARCH_SITES else "google", what)


def _guess_kind(what: str) -> str:
    low = what.lower()
    if any(w in low for w in _MAPS_WORDS):
        return "maps"
    if any(w in low for w in _IMAGE_WORDS):
        return "images"
    return "web"


def _lookup(body: dict) -> dict:
    """Look something up, on the screen Chris is looking at.

    The point is that showing him is not a separate step Burse has to
    remember. He already has a grounded search that runs inside the model, and
    it answers perfectly while showing Chris nothing: he asks where the happy
    hours are and gets a paragraph read at him. Asked for directions he got
    prose, which is the least useful possible shape for directions.

    So this is one call that does both. It puts the real results page on the
    stage and hands the same text back to Burse, which means the showing
    cannot be forgotten: it is how he finds out. A rule he can read is a
    suggestion. A tool that only works this way is not.
    """
    what = str(body.get("what") or body.get("query") or "").strip()
    if not what:
        return {"ok": False, "why": "say what to look up"}
    kind = str(body.get("kind") or "").strip().lower()
    if kind not in LOOKUP_KINDS:
        kind = _guess_kind(what)

    url = _lookup_url(what, kind)
    _stage_show({"kind": "panel", "size": "half", "at": "bottom-right",
                 "url": url})
    # Wait for the screen to have actually read it, rather than answering the
    # instant the request is sent. Burse needs the words, and Chris needs the
    # page to be up before the answer starts.
    row = _read_panel_now(wait_s=8.0) or {}
    text = (row.get("text") or "")[:6000]
    if not text:
        return {"ok": True, "showing": url, "kind": kind,
                "say": "It is on the screen, but I could not read it back. "
                       "Tell Chris what is up and offer to read it."}
    from homectl import browse
    return {"ok": True, "showing": url, "kind": kind,
            "text": browse._fence(text),
            "elements": (row.get("elements") or [])[:40],
            "say": "This is up on the stage in front of him. Talk about what "
                   "it says rather than reading it out; he can see it."}


def _panel_close(body: dict) -> dict:
    """Put the page away.

    `show` opens the panel and `move` resizes it, and nothing took it away.
    Asked to close it, Burse invented `page_close`, got "unknown action", and
    the page stayed on the screen. A surface you can open and cannot shut is
    not finished.

    Closing is going home, which is the one definition of "stop showing that"
    and is never a blank screen. `asked` because a person is behind this: he
    is awake and looking at it, so the quiet-hours clock would be wrong.
    """
    _person_took_page(body)
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": True, "note": "there was no page open"}
    _stage_home(asked=True)
    return {"ok": True, "closed": True, "say": "The page is put away."}


# A Short changes 0.28 to 0.38 s after its key (the bedroom TV, 2026-10-04).
# The room looks for STEP_WAIT_S before it calls a key lost. The wait is in
# seconds, not in looks: one look took 0.01 s on a quiet page and 0.1 s on a
# Short that had just opened, and eleven looks came to 1.5 s.
STEP_WAIT_S, STEP_LOOK_S = 0.75, 0.05
_step_clock = time.monotonic


def _step_key(key: str) -> dict:
    """Press the arrow key a page asked for, and say what is on after it.

    A Short opened from a link (Continue, or a link from the phone) loses
    its first Down key: on the bedroom TV on 2026-10-04 the first press of
    Next did nothing, five times in five, and every press after it worked.
    A Short opened with a click on its tile loses none. So the room looks at
    the clip before the key and after it, and a key that changed nothing is
    pressed once more. It used to press once and wait 0.8 s, which was both
    slower and blind. A page that does not say what is on gets one key and
    no guess.
    """
    look = lambda: _act({"do": "media", "verb": "status", "seconds": 1.0})  # noqa: E731
    clip = lambda row: (row.get("title"), row.get("length"))               # noqa: E731
    was = now = look()
    for _ in range(2):
        _panel_key({"keys": "arrow" + key, "quick": True, "confirm": True})
        end = _step_clock() + STEP_WAIT_S
        while True:
            time.sleep(STEP_LOOK_S)
            now = look()
            if now.get("ok") and clip(now) != clip(was):
                return now
            if _step_clock() >= end:
                break
        if not (was.get("ok") and now.get("ok")):
            break
    return now


# A read of the video this new says what it was doing before a press.
MEDIA_BEFORE_S = 6.0
MEDIA_READ_S = 2.0
MEDIA_SECOND_LOOK_S = 0.6


def _media_missed(verb: str, before: dict | None, got: dict) -> str:
    """Why a video press did not do its job, or "" when it did or when the
    page cannot say. Until 2026-12-06 a press that changed nothing answered
    "Full screen" in green, and a Play that stayed paused answered nothing:
    the TV app looks six times in 0.4 s and then says ok whatever it saw.
    Only the page's own words count: no `paused` or `fullscreen` in the
    answer means no verdict."""
    if got.get("found") is False or got.get("ad"):
        return ""
    if verb in ("fullscreen", "exit_fullscreen") and isinstance(got.get("fullscreen"), bool):
        want = verb == "fullscreen"
        if got["fullscreen"] != want:
            return "The video did not go full screen." if want else "The video stayed full screen."
    if verb in ("play", "pause") and isinstance(got.get("paused"), bool):
        if got["paused"] != (verb == "pause"):
            return "The video did not pause." if verb == "pause" else "The video did not play."
    if (verb == "toggle" and isinstance(got.get("paused"), bool) and before
            and before.get("found") and isinstance(before.get("paused"), bool)
            and before.get("title") == got.get("title")
            and before["paused"] == got["paused"]):
        return "The video stayed paused." if got["paused"] else "The video kept playing."
    return ""


def _panel_media(body: dict) -> dict:
    """Play, pause or seek the video in the browser panel.

    The panel could open a video and then only stare at it. Chris could ask
    for a film and not pause it, which made the whole feature a demo rather
    than something to use.
    """
    verb = str(body.get("verb") or "toggle").strip().lower()
    # Reading the video, or the list beside it, is not taking the page from
    # the pilot.
    if verb not in ("status", "list"):
        _person_took_page(body)
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    if verb not in MEDIA_VERBS:
        return {"ok": False, "why": f"I can {', '.join(MEDIA_VERBS)}"}
    try:
        seconds = float(body.get("seconds") or 30)
    except (TypeError, ValueError):
        seconds = 30.0
    act = {"do": "media", "verb": verb, "seconds": max(1.0, min(600.0, seconds))}
    if verb == "seek":
        try:
            act["to"] = max(0.0, min(86400.0, float(body.get("to"))))
        except (TypeError, ValueError):
            return {"ok": False, "why": "say a time to jump to"}

    # What the video was doing before the press, when a read of this page
    # from a moment ago says so. A toggle is checked against it below.
    before = (_LAST_VIDEO["row"] if time.time() - _LAST_VIDEO["t"] < MEDIA_BEFORE_S
              and _LAST_VIDEO["t"] > _LAST_VIDEO.get("touched", 0.0) else None)
    # A read of the video waits 2 s at most. It holds the same lock as a
    # press, and a page that did not answer held every press behind it for
    # 6 s (audit 2026-12-06).
    got = _act(act, timeout=MEDIA_READ_S if verb in ("status", "list", "skip_at") else None)
    if got.get("retry"):
        # The player's controls were asleep and the page has just woken them.
        time.sleep(0.4)
        got = _act(dict(act, again=True))
    if got.get("ok") and got.get("answered", True):
        missed = _media_missed(verb, before, got)
        if missed:
            # The TV app looks for 0.4 s and then answers either way. One
            # more look, later, before the phone is told the press failed.
            time.sleep(MEDIA_SECOND_LOOK_S)
            now = _act({"do": "media", "verb": "status", "seconds": 1.0}, timeout=MEDIA_READ_S)
            if now.get("ok") and now.get("answered", True) and now.get("found", True):
                got = {**got, **{k: now[k] for k in ("paused", "fullscreen", "at") if k in now}}
                missed = _media_missed(verb, before, got)
            if missed:
                return {"ok": False, "verb": verb, "why": missed, "missed": True}
    # A read, and where the Skip button is: the caller wants the page's whole
    # answer (an ad, its seconds left, the spot to click).
    if verb in ("status", "list", "skip_at"):
        return got
    if not got.get("ok") and got.get("ad"):
        return {"ok": False, "verb": verb, "why": got.get("why", "it failed"), "ad": True,
                "skippable": bool(got.get("skippable"))}
    if got.get("ok") and got.get("key") in ("up", "down"):
        # The page asked for a real key: YouTube Shorts step with the arrow
        # keys, and a script cannot press one. Then a look at what is on,
        # since the page's own look came before the key.
        now = _step_key(got["key"])
        if now.get("ok"):
            got = {**got, **{k: v for k, v in now.items() if k not in ("id", "say", "verb", "key")}}
    if not got.get("answered", True):
        return {"ok": False, "verb": verb,
                "why": f"the screen did not answer within {CLICK_WAIT_S:g}s"}
    if not got.get("ok"):
        return {"ok": False, "verb": verb, "why": got.get("why", "it failed")}

    # What the video is doing, read back off the page after the fact. Saying
    # "paused" because pause was asked for is saying the request out loud.
    if "paused" in got and got.get("found", True):
        stage.video(playing=not got["paused"])
    where = _clock(got.get("at"))
    total = _clock(got.get("length"))
    state = "paused" if got.get("paused") else "playing"
    out = {k: got[k] for k in ("app", "kind", "title", "artist", "skip", "next", "previous",
                               "captions", "fullscreen", "liked", "shuffle", "found", "comments")
           if k in got}
    return {**out, "ok": True, "verb": verb, "paused": bool(got.get("paused")),
            "muted": bool(got.get("muted")),
            "at": got.get("at"), "length": got.get("length"),
            "say": got.get("say") or (f"{state} at {where}"
                                      + (f" of {total}" if got.get("length") else ""))}


def _panel_nav(body: dict) -> dict:
    """Back, forward or reload inside the browser panel.

    Not the same `back` the headless browser has. Clicking a search result
    used to be a one-way door: the only way out of the page was to name
    another whole URL, which nobody does out loud.
    """
    _person_took_page(body)
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    how = str(body.get("how") or "back").strip().lower()
    if how not in NAV_WAYS:
        return {"ok": False, "why": f"I can go {', '.join(NAV_WAYS)}"}

    got = _act({"do": "nav", "how": how})
    if not got.get("answered", True):
        return {"ok": False, "how": how,
                "why": f"the screen did not answer within {CLICK_WAIT_S:g}s"}
    if not got.get("ok"):
        out = {"ok": False, "how": how, "why": got.get("why", "it failed")}
        if got.get("first"):
            # The app's first page: there is no page behind it to go back to.
            out["first"] = True
        return out
    moved = got.get("moved", True)
    return {"ok": True, "went": how, "moved": bool(moved),
            "url": got.get("url", ""),
            "say": f"went {how}" if moved else
                   "the page did not move; some sites keep their own history "
                   "inside one page, so ask again to step further",
            "note": "the panel re-reads itself; read again to see where it "
                    "landed"}


def _panel_scroll(body: dict) -> dict:
    """Scroll the page in the panel. Nothing else on the screen changes."""
    _person_took_page(body)
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    how = str(body.get("to") or body.get("direction") or "down").strip().lower()
    if how not in ("up", "down", "top", "bottom"):
        how = "down"
    # Pages, not pixels: Burse says "down", the screen decides how far, and
    # the same word works on a television and in a laptop window.
    amount = max(0.1, min(1.0, float(body.get("amount") or 0.8)))
    with _ACT_LOCK:
        stage.act({"do": "scroll", "to": how, "amount": amount})
    # The same shape as click, type, media and nav. This one used to answer
    # with the raw stage snapshot: no `ok` at all, so anything checking the
    # obvious field read every successful scroll as a failure, and the whole
    # screen state landed in the model's context for no reason.
    # A scroll does not change the page, so the observation that matters is
    # position: how far down, and whether there is any more of it. Answering
    # "scrolled: down" says only that the request was sent, and Burse read
    # that as having reached the bottom of things he had not seen.
    row = _read_panel_now(wait_s=2.5)
    if not row:
        return {"ok": True, "scrolled": how,
                "note": "the screen did not say where it stopped; read it"}
    return {"ok": True, "scrolled": how,
            "at_end": bool(row.get("end")),
            "countable": len(_results(row.get("elements") or [])),
            "note": "stage_read for what is on screen now"}


# --- the hands ---------------------------------------------------------------
# The physical acts the pilot (homectl/pilot) is built on: keys, a click at a
# point, a photograph, a wait, a find, a scroll to a phrase, a running scroll,
# zoom. See design/BROWSER.md. Each one is one act on the long poll, one
# answer on /stage/act-result, and one observation back to the caller.

# The last photograph of the panel, for GET /stage/panel-shot.
_PANEL_SHOT: dict = {"bytes": b"", "at": 0.0, "w": 0, "h": 0}
_PANEL_ZOOM: dict = {"level": 1.0}
# Whether the page is scrolling on its own, so "stop" can find it.
_SCROLLING: dict = {"on": False}
# A reading pace, in pixels a second. Slow is a dense page across a room;
# fast is skimming. The names are what he says; the numbers are ours.
SCROLL_RATES = {"slow": 70.0, "normal": 130.0, "fast": 320.0}


def _no_panel() -> dict | None:
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no browser panel is open"}
    return None


def _person_took_page(body: dict | None) -> None:
    """A direct room action owns the page and ends any autonomous pilot.

    The pilot marks all of its own mutating calls. Everything else is Chris
    taking the controls through the live session or a fast lane. Setting the
    stop flag before the direct act, plus the act lock below, prevents the
    pilot from fighting the person for focus or navigation.
    """
    body = body or {}
    if body.get("source") == "pilot" or body.get("because") == "the pilot":
        return
    try:
        from homectl.pilot import job as pilot_job
        cur = pilot_job.current()
        if cur and cur.get("status") == "running":
            pilot_job.stop("Chris took control of the page")
    except Exception:
        pass


# One answered act at a time. Results are keyed by act id, but WebKit itself
# is still one page with one focus and one navigation stream; serializing an
# act through its answer keeps a pilot and a fast lane from interleaving the
# physical effects.
_ACT_LOCK = threading.Lock()
_ACT_BG = threading.local()


def _act(payload: dict, timeout: float | None = None, background: bool = False) -> dict:
    """Send one act to the screen and wait for its answer.

    The answer, never the request: a missing one is reported as exactly that,
    with the seconds it was given, so the caller can read the panel rather
    than assume. `background` gives way after 0.5 s when a foreground press
    already holds _ACT_LOCK, so pollers cannot starve user taps."""
    bg = background or bool(getattr(_ACT_BG, "on", False))
    if bg:
        if not _ACT_LOCK.acquire(timeout=0.5):
            return {"ok": False, "answered": False, "busy": True,
                    "why": "the screen is busy with another press"}
    else:
        _ACT_LOCK.acquire()
    try:
        with _CLICK_LOCK:
            _CLICK["result"] = None
        # A click, a key or a video press may change what the video does, so
        # a read from before it no longer says "before" (_media_missed).
        if payload.get("do") != "peek" and not (
                payload.get("do") == "media" and payload.get("verb") in ("status", "list", "skip_at")):
            _LAST_VIDEO["touched"] = time.time()
        act_id = _act_id(stage.act(payload))
        got = (_await_act(act_id, timeout) if timeout is not None
               else _await_act(act_id))
    finally:
        _ACT_LOCK.release()
    if got is None:
        return {"ok": False, "answered": False,
                "why": f"the screen did not answer within "
                       f"{timeout or CLICK_WAIT_S:g}s; read the panel"}
    return got


def _fraction(body: dict, key: str) -> float | None:
    try:
        v = float(body.get(key))
    except (TypeError, ValueError):
        return None
    # Percent is the way he says it out loud; a fraction is the way the
    # screen takes it. Both land.
    if v > 1.0:
        v = v / 100.0
    return max(0.0, min(1.0, v))


def _panel_key(body: dict) -> dict:
    """Press keys on the page: arrows for a game, Enter for a search box,
    Escape for a dialog, or a run of text into whatever has focus.

    Enter on his mail or money is an action, the same as it is for `type`,
    so it needs the same yes. A password field refuses on the screen side,
    where the focused element can actually be seen.
    """
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    keys = " ".join(str(body.get("keys") or "").split())
    text = str(body.get("text") or "")[:500]
    if not keys and not text:
        return {"ok": False, "why": "say which keys, e.g. ArrowLeft, or text"}
    url = _PANEL_TEXT.get("url") or ""
    from homectl.pilot import policy as pilot_policy
    names = {part.rsplit("+", 1)[-1].lower() for part in keys.split()}
    activation = bool(names & {"enter", "return", "space"})
    pilot_safe = {"arrowleft", "arrowright", "arrowup", "arrowdown", "escape",
                  "tab", "pageup", "pagedown", "home", "end"}
    if body.get("source") == "pilot" and (text or not names or not names <= pilot_safe):
        return {"ok": False, "refused": True,
                "why": "the pilot key tool only moves focus, pages or games; use a checked ref to type or activate"}
    human = bool(body.get("human"))
    if pilot_policy.is_checkout_url(url) and (activation or text) and not human:
        return {"ok": False, "needs_ceremony": True,
                "why": "keyboard activation is disabled on checkout pages; use place_order"}
    acts = "enter" in keys.lower() or "return" in keys.lower() or bool(text)
    if acts and browse_mod.SENSITIVE.search(url) and not bool(body.get("confirm")):
        return {"ok": False, "needs_confirm": True, "keys": keys,
                "say": "Ask Chris out loud first: this is his mail or money, "
                       "and a keystroke here can send something. Call again "
                       "with confirm true only if he says yes."}
    got = _act({"do": "key", "keys": keys, "text": text, "human": human})
    if not got.get("ok"):
        return {"ok": False, "keys": keys, "why": got.get("why", "it failed")}
    out = {"ok": True, "pressed": got.get("pressed", 0), "keys": keys}
    if body.get("quick"):
        # A game sends four of these a second. The read that `landed`
        # waits for would make every move cost a page.
        return out
    return dict(out, **_landed())


def _panel_peek(body: dict) -> dict:
    """What is under a point, without touching it."""
    if (why := _no_panel()):
        return why
    x, y = _fraction(body, "x"), _fraction(body, "y")
    if x is None or y is None:
        return {"ok": False, "why": "say x and y as fractions of the page"}
    got = _act({"do": "peek", "x": x, "y": y})
    return {k: got.get(k) for k in ("ok", "label", "tag", "href", "secret", "why")
            if k in got}


def _panel_click_at(body: dict) -> dict:
    """Click a point on the page, given as fractions of what is visible.

    For the things a handle cannot reach: a canvas, a map, a video player, a
    board. The gate is the same as a handle click, and it runs BEFORE the
    click: the screen is asked what is under the point, and a risky label
    or a money site needs Chris's yes first. A click cannot be taken back.
    """
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    x, y = _fraction(body, "x"), _fraction(body, "y")
    if x is None or y is None:
        return {"ok": False, "why": "say x and y as fractions of the page"}
    peek = _act({"do": "peek", "x": x, "y": y})
    if not peek.get("ok"):
        return {"ok": False, "why": peek.get("why", "could not see the point")}
    label = peek.get("label") or ""
    url = _PANEL_TEXT.get("url") or ""
    from homectl.pilot import policy as pilot_policy
    tier = pilot_policy.tier(label, url)
    if tier == "ceremony":
        return {"ok": False, "needs_ceremony": True, "label": label,
                "x": x, "y": y,
                "say": "Point clicks are disabled for ceremony actions; use place_order."}
    why = ("this is his mail or money, where a button's words do not reliably "
           "say what it does" if browse_mod.SENSITIVE.search(url) else
           f"{label!r} reads like something I cannot undo"
           if tier == "confirm" else "")
    if why and not (bool(body.get("confirm")) and body.get("source") != "pilot"):
        return {"ok": False, "needs_confirm": True, "label": label,
                "x": x, "y": y,
                "say": f"Ask Chris out loud before clicking {label!r}: {why}. "
                       "Call this again with confirm true only if he says yes."}
    got = _act({"do": "click_at", "x": x, "y": y,
                "expect": label, "expect_url": url})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    out = {"ok": True, "clicked": got.get("clicked", label), "x": x, "y": y}
    if body.get("quick"):
        return out
    return dict(out, **_landed())


def _panel_hover(body: dict) -> dict:
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    x, y = _fraction(body, "x"), _fraction(body, "y")
    if x is None or y is None:
        return {"ok": False, "why": "say x and y as fractions of the page"}
    got = _act({"do": "hover", "x": x, "y": y})
    return {"ok": bool(got.get("ok")), "why": got.get("why", "")} if not got.get("ok") \
        else dict({"ok": True, "x": x, "y": y}, **_landed(2.0))


def _panel_shot(body: dict | None = None) -> dict:
    """Photograph the panel now. The bytes wait at GET /stage/panel-shot.

    This is how the pilot sees a page whose meaning is in its layout. It is
    asked for, never streamed: a photo costs the appliance real work, and
    the room only needs one when it is about to decide something.
    """
    if (why := _no_panel()):
        return why
    try:
        width = float((body or {}).get("width") or 1280)
    except (TypeError, ValueError):
        width = 1280.0
    got = _act({"do": "shot", "width": max(320.0, min(1600.0, width))}, timeout=10)
    if not got.get("ok") or not got.get("jpeg"):
        return {"ok": False, "why": got.get("why", "no photograph came back")}
    _PANEL_SHOT.update(bytes=got["jpeg"], at=time.time(),
                       w=got.get("w", 0), h=got.get("h", 0))
    return {"ok": True, "w": got.get("w", 0), "h": got.get("h", 0),
            "kb": len(got["jpeg"]) // 1024, "ms": got.get("ms", 0),
            "url": "/stage/panel-shot"}


def _panel_wait(body: dict) -> dict:
    """Wait for the page to show a phrase, reach an address, or go quiet."""
    if (why := _no_panel()):
        return why
    try:
        seconds = float(body.get("seconds") or 8)
    except (TypeError, ValueError):
        seconds = 8.0
    seconds = max(0.5, min(30.0, seconds))
    got = _act({"do": "wait", "text": str(body.get("text") or "")[:120],
                "url": str(body.get("url") or "")[:200], "seconds": seconds},
               timeout=seconds + 3)
    out = {"ok": bool(got.get("ok")), "url": got.get("url", "")}
    if got.get("ok"):
        out["waited_ms"] = got.get("waited", 0)
    else:
        out["why"] = got.get("why", "it failed")
    return out


def _panel_find(body: dict) -> dict:
    """Every element on the page whose words contain a phrase, with handles
    the click gate will accept. The read is refreshed after, so the handles
    and the cache agree."""
    if (why := _no_panel()):
        return why
    text = str(body.get("text") or "").strip()
    if not text:
        return {"ok": False, "why": "say what to look for"}
    got = _act({"do": "find", "text": text[:120]})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    _read_panel_now(wait_s=2.5)
    found = got.get("found") or []
    return {"ok": True, "found": found, "count": len(found),
            "of": got.get("of", 0),
            "say": "" if found else f"nothing on the page says {text!r}"}


def _panel_scroll_to(body: dict) -> dict:
    """Scroll a handle or a phrase into the middle of the view."""
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    ref = str(body.get("ref") or "").strip()
    text = str(body.get("text") or "").strip()
    if not ref and not text:
        return {"ok": False, "why": "say a ref or the words to scroll to"}
    got = _act({"do": "scroll_to", "ref": ref, "text": text[:120]})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    row = _read_panel_now(wait_s=2.5) or {}
    return {"ok": True, "at_end": bool(row.get("end")),
            "note": "stage_read for what is on screen now"}


def _panel_scroll_run(body: dict) -> dict:
    """Keep scrolling at a reading pace, or stop. "Scroll for me" is this.

    A running scroll ends by itself at the bottom of the page, on "stop", or
    the moment any other act needs the page still.
    """
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    action = str(body.get("action") or "start").strip().lower()
    if action in ("stop", "off", "halt"):
        got = _act({"do": "scroll_stop"})
        _SCROLLING["on"] = False
        return {"ok": bool(got.get("ok")), "stopped": bool(got.get("stopped"))}
    rate = body.get("rate") or "normal"
    try:
        px = float(rate)
    except (TypeError, ValueError):
        px = SCROLL_RATES.get(str(rate).strip().lower(), SCROLL_RATES["normal"])
    got = _act({"do": "scroll_run", "rate": max(10.0, min(1500.0, px))})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    _SCROLLING["on"] = True
    return {"ok": True, "running": True, "rate": px,
            "say": "scrolling; say stop to stop"}


def _panel_zoom(body: dict) -> dict:
    """How big the page draws. "Bigger text" is this, not a bigger panel."""
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    level = body.get("level")
    if isinstance(level, str):
        word = level.strip().lower()
        cur = float(_PANEL_ZOOM["level"])
        level = {"bigger": cur * 1.2, "smaller": cur / 1.2, "reset": 1.0,
                 "normal": 1.0}.get(word)
        if level is None:
            try:
                level = float(word.rstrip("%")) / (100 if word.endswith("%") else 1)
            except ValueError:
                return {"ok": False, "why": "say bigger, smaller, reset or a level like 1.5"}
    try:
        level = max(0.5, min(3.0, float(level if level is not None else 1.0)))
    except (TypeError, ValueError):
        level = 1.0
    got = _act({"do": "zoom", "level": level})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    _PANEL_ZOOM["level"] = float(got.get("zoom") or level)
    return {"ok": True, "zoom": _PANEL_ZOOM["level"]}


def _panel_note(body: dict) -> dict:
    """A line on the panel's bar: what the pilot is doing. Fire and forget."""
    if (why := _no_panel()):
        return why
    stage.act({"do": "note", "text": str(body.get("text") or "")[:60]})
    return {"ok": True}


def _panel_dom(body: dict) -> dict:
    """Every element matching a selector, read-only, for a skill that knows
    the site. A selector, never a script."""
    if (why := _no_panel()):
        return why
    sel = str(body.get("selector") or "").strip()[:200]
    if not sel:
        return {"ok": False, "why": "say a selector"}
    got = _act({"do": "dom", "selector": sel})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "it failed")}
    return {"ok": True, "found": got.get("dom") or [], "of": got.get("of", 0)}


def _panel_silence(body: dict) -> dict:
    """Suspend page-produced sound while a browser confirmation is open."""
    if (why := _no_panel()):
        return why
    got = _act({"do": "silence", "on": bool(body.get("on"))})
    if not got.get("ok"):
        return {"ok": False, "why": got.get("why", "could not silence the page")}
    return {"ok": True, "silent": bool(got.get("silent", body.get("on")))}


def _count_word(n: int) -> str:
    return {2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(n, str(n))


def _hints_on() -> dict:
    """Turn the numbers on for a refusal, and say how many were drawn.

    A failure here must not hide the refusal it decorates, so it answers
    `hints: 0` instead of raising."""
    got = _panel_hints({"on": True})
    return {"hints": int(got.get("drawn") or 0)}


def _panel_hints(body: dict) -> dict:
    """A number on everything clickable, or none.

    The script is `browse.HINTS_JS`, the same one the headless harness proves,
    handed to the appliance inside the act so there is no second copy in
    Swift. The number it draws is the walker's ref, so "twelve" is `ref_12`
    with no model in between.
    """
    if (why := _no_panel()):
        return why
    on = body.get("on", True)
    if isinstance(on, str):
        on = on.strip().lower() not in ("off", "false", "no", "0", "hide", "away")
    on = bool(on)
    from homectl import browse
    got = _act({"do": "hints", "on": on,
                "js": browse.HINTS_JS if on else browse.HINTS_OFF_JS}, timeout=3.0)
    if not got.get("ok"):
        return {"ok": False, "on": on,
                "why": got.get("why", "the screen did not draw the numbers")}
    drawn = int(got.get("drawn") or 0)
    return {"ok": True, "on": on, "drawn": drawn,
            "say": (f"Numbers are on, {drawn} of them, say one." if on
                    else "Numbers are off.")}


def _panel_select(body: dict) -> dict:
    """Choose an option in a select by its words: a size, a colour, a count."""
    _person_took_page(body)
    if (why := _no_panel()):
        return why
    ref = str(body.get("ref") or "").strip()
    option = str(body.get("option") or body.get("value") or "").strip()
    if not ref or not option:
        return {"ok": False, "why": "say the ref of the select and the option"}
    url = _PANEL_TEXT.get("url") or ""
    from homectl.pilot import policy as pilot_policy
    found = next((e for e in _PANEL_TEXT.get("elements") or []
                  if e.get("ref") == ref), None)
    if not found:
        return {"ok": False, "why": f"{ref} was not in the last read; read again"}
    if pilot_policy.is_checkout_url(url) or browse_mod.SENSITIVE.search(url):
        return {"ok": False, "refused": True,
                "why": "dropdown changes are disabled on checkout, mail and money pages"}
    if pilot_policy.tier(f"{found.get('label', '')} {option}", url) != "free":
        return {"ok": False, "refused": True,
                "why": "that dropdown choice reads like an irreversible action"}
    got = _act({"do": "select", "ref": ref, "expect": found.get("label", ""),
                "expect_url": url, "option": option[:80]})
    if not got.get("ok"):
        out = {"ok": False, "why": got.get("why", "it failed")}
        if got.get("options"):
            out["options"] = got["options"]
        return out
    return dict({"ok": True, "chose": got.get("chose", option)}, **_landed())


# --- the pilot ---------------------------------------------------------------
# A goal in Chris's words, worked as a job (homectl/pilot). Three routes and
# one blocking one: /pilot/run starts the job and holds the request until it
# ends, which is what lets the live session's slow-tool race say "on it" and
# deliver the result when it lands, with no new plumbing.

def _pilot_start(body: dict) -> dict:
    from homectl.pilot import job as pilot_job
    return pilot_job.start(str(body.get("goal") or ""),
                           skill=str(body.get("skill") or ""),
                           voice=bool(body.get("voice", True)))


def _pilot_status() -> dict:
    from homectl.pilot import job as pilot_job
    return pilot_job.status()


def _pilot_stop(body: dict | None = None) -> dict:
    from homectl.pilot import job as pilot_job
    return pilot_job.stop(str((body or {}).get("why") or "asked to stop"))


def _say(b: dict) -> dict:
    """POST /say: one line out loud, if the room may speak now.

    The ear marks its own lines `asked` ("Yes?", an answer, "my voice just
    dropped out"): Chris spoke first, so they speak at any hour. Anything
    else here (the pilot's narration among them) is speech nobody asked for,
    so quiet hours hold it back, and off is off for both (speech.hush)."""
    why = speech.hush(asked=bool(b.get("asked")))
    if why:
        return {"ok": True, "spoken": False, "reason": why,
                "text": str(b.get("text") or "")}
    return speech.announce(b["text"], speaker=b.get("speaker"),
                           volume=b.get("volume"))


def _ask_door(query: dict) -> str:
    """How words posted to /ask count for the pilot's yes. Chris's own
    signed-in page is the text door. Everything else is something the room
    heard: the ear on this machine, the phone's hold-to-talk, the live
    session asking the brain."""
    return "text" if query.get("door") == "owner" else "voice"


def _pilot_yes(body: dict, door: str = "") -> dict:
    """His answer to a question the pilot is holding open.

    The server names the door, never the body; the handler puts it in the
    query (`Handler._door`). A yes in the voice's name counts only from this
    machine, where the live session posts the fingerprint of the exact
    words. Chris's own signed-in page or app is the text door, whatever its
    body says. A test yes counts only in the dev profile, from here.
    Anything else reaches the ceremony with no door, and it refuses a yes."""
    from homectl.pilot import ceremony, job as pilot_job
    claimed = str(body.get("by") or "").strip().lower()
    by, speaker = "", ""
    if door == "owner":
        by = "text"
    elif door == "local" and claimed == "voice":
        by, speaker = "voice", str(body.get("speaker") or "")
    elif door == "local" and claimed == "test" and devmode.ACTIVE:
        by = "test"
    return ceremony.answer(pilot_job.current(), str(body.get("words") or ""),
                           by=by, speaker=speaker)


def _pilot_run(body: dict) -> dict:
    """Start a job and wait for it. The long door, for tools that want the
    answer in their result rather than a status to poll."""
    from homectl.pilot import job as pilot_job, loop as pilot_loop
    out = _pilot_start(dict(body, voice=body.get("voice", False)))
    if not out.get("ok"):
        return out
    job_id = out["id"]
    active = pilot_job.current() or {}
    deadline = time.time() + float(active.get("max_seconds") or
                                   pilot_job.MAX_SECONDS) + 40
    while time.time() < deadline:
        st = pilot_job.status()
        if st.get("id") != job_id or not st.get("running"):
            return pilot_loop.describe_for_tool(st)
        time.sleep(0.5)
    pilot_job.stop("the synchronous pilot request timed out")
    active = pilot_job.current()
    if active and active.get("id") == job_id:
        active.get("_done", threading.Event()).wait(5.0)
        if active.get("status") == "running":
            pilot_job.end(active, "failed",
                          summary="the model session did not stop after its deadline",
                          say="The browser job ran out of time.")
    return pilot_loop.describe_for_tool(pilot_job.status())


def _stage_report() -> dict:
    """What the appliance says it is ACTUALLY showing, and whether that matches
    what the room asked for.

    Every other signal here reports intent. `/tv/state` says what was published,
    and the app log says what was requested. Both read perfectly while the
    screen shows something else entirely, which is exactly what happened when
    the retired kiosk came back and sat on top of the appliance. Only the app
    can see the difference, so it writes down observations and this compares
    them.
    """
    path = config.APP_DIR / "BurseStage" / "status.json"
    try:
        row = json.loads(path.read_text())
    except Exception as e:
        return _page_drawn({"hosting": False, "agrees": False,
                            "why": "the appliance has never reported "
                                   f"({type(e).__name__})"})

    age = time.time() - float(row.get("at") or 0)
    row["age_s"] = round(age, 1)
    if age > 12:
        # It beats every 3 seconds. Four missed beats means it is gone, and a
        # stale file must never read as a healthy screen.
        row["hosting"] = False
        row["agrees"] = False
        row["why"] = f"the appliance stopped reporting {int(age)}s ago"
        return _page_drawn(row)

    want = stage.state()
    kind = want.get("kind")
    src = (want.get("payload") or {}).get("src")
    row["expected"] = {"kind": kind, "src": src}
    panel = row.get("panel") or {}
    if kind == "panel":
        row["agrees"] = bool(panel.get("showing")) and _host(panel.get("url")) == _host(src)
        if not row["agrees"]:
            row["why"] = ("the panel is not showing that page: room wants "
                          f"{_host(src) or src!r}, screen has "
                          f"{_host(panel.get('url')) or 'nothing'}")
    else:
        row["agrees"] = not panel.get("showing")
        if not row["agrees"]:
            row["why"] = (f"a browser panel is still up on {_host(panel.get('url'))} "
                          f"while the room is showing {kind!r}")
    return _page_drawn(row)


def _page_drawn(row: dict) -> dict:
    """Add what the page itself confirmed drawing.

    The appliance's report proves the window and the panel; it cannot prove
    the named screen rendered, so "Systems is up" could be believed while the
    TV showed the face. The page acks every version it commits, and this is
    where the claim is checked. `drawn` is None while a fresh publish is
    still inside its settling window, because a page needs a moment to draw
    before its silence means anything.
    """
    want = stage.state()
    page = stage.last_ack()
    if page:
        page["age_s"] = round(time.time() - float(page.get("t") or 0), 1)
        row["page"] = page
    if not page or int(page.get("version") or 0) < int(want.get("version") or 0):
        if time.time() - float(want.get("at") or 0) < 5.0:
            row["drawn"] = None   # too soon to call silence a failure
        else:
            row["drawn"] = False
            row["why_page"] = (
                f"no page confirmed drawing version {want.get('version')}; "
                + (f"last ack was v{page.get('version')}" if page
                   else "no page has ever acked"))
    else:
        answer_id = (want.get("payload") or {}).get("answer_id")
        if answer_id and page.get("answer_id") != answer_id:
            row["drawn"] = False
            row["why_page"] = "the page has not confirmed this answer"
            return row
        row["drawn"] = bool(page.get("ok", True)) and page["age_s"] <= 45.0
        if page["age_s"] > 45.0:
            row["why_page"] = f"the page stopped confirming its render {int(page['age_s'])}s ago"
        elif not row["drawn"]:
            row["why_page"] = page.get("why") or "the page reported a failed render"
    return row


TV_HELD_SAY = ("Do not say it is on the television. He is watching something "
               "there and the input stayed put. It is on the stage behind it, "
               "and he can pull it up from his phone or by asking for the TV.")


def _held_note(out: dict, got: dict) -> dict:
    """Attach the fact that the TV did not move. Reporting the observation
    rather than the intent is the whole rule here: a spoken "it's on the TV"
    over a screen still playing Netflix is worse than saying nothing."""
    if got.get("took_tv"):
        return out
    return dict(out, tv_held=True, tv=got.get("why", ""), say=TV_HELD_SAY)


def _stage_home(wake: bool = False, asked: bool = False) -> dict:
    """Go home: put the room's own ambient screen back.

    This is the one definition of home, and everything that means "stop showing
    that" comes through here: Chris asking, Burse deciding he is done, and a
    lease running out on its own. Home is the ambient deck built from what the
    room already knows, so going home is never a blank screen.

    In quiet hours home is the clock instead, because a deck cycling at three
    in the morning is a light source and a screen going home on its own should
    never light up a dark bedroom.

    Unless somebody asked. `asked` means a person is behind this: Chris said
    go home, or Burse is answering him. Then he is awake and looking at the
    screen, and handing him a clock because of the hour is just wrong. A lease
    running out is not somebody asking.

    `asked` and `wake` are deliberately separate. Waking the panel and walking
    the input picker can take twenty seconds; deciding what home looks like
    costs nothing. Only the caller that can afford the wait asks for it.
    """
    # Home is the room's own deck: what it knows and what it found, one thing
    # at a time on a bare screen (see ambient.ambient_cards). In quiet hours
    # it is the circle alone, unless somebody asked.
    cards = []
    if asked or not ambient.is_quiet():
        try:
            cards = ambient.ambient_cards(_screen_data(), time.time())
        except Exception as e:
            print(f"home: {e}", file=sys.stderr)
    if cards:
        out = stage.show("cards", {
            "title": datetime.fromtimestamp(time.time()).strftime("%A"),
            "dwell": 12, "cards": cards, "ambient": True})
    else:
        out = stage.show("idle")
    if wake:
        out = _held_note(out, _ensure_stage(asked=asked))
    return out


def _airmusic_boot() -> None:
    """Bring up the room's own Spotify player, if this machine has one.

    Off unless librespot is installed AND signed in, which is only true on the
    Mini and only after Chris has done the one-time sign-in. Everywhere else
    this is a no-op, so a laptop run does not put a second speaker called
    "Bedroom" on his Spotify account.
    """
    if not airmusic.available():
        return
    if not airmusic.signed_in():
        print("airmusic: librespot has no cached login; run "
              f"`{airmusic.oauth_cmd()}` once", file=sys.stderr)
        return
    try:
        out = airmusic.start()
        print(f"airmusic: {out['name']} -> {out['speaker']}", file=sys.stderr)
    except Exception as e:
        print(f"airmusic: will not start ({e})", file=sys.stderr)


def _pilot_is_working() -> bool:
    """True while the browser pilot has a job in flight.

    The panel's lease is a minute since 2026-09-08, and one pilot step can
    take longer than that: it photographs the page, asks a model what to do,
    and acts. Collecting the browser between two steps of a job Chris asked
    for would read as a crash. A job waiting on his voice for a purchase
    counts as in flight too, which is the case that matters most.
    """
    try:
        from homectl import jobs
        return any(j.get("kind") == "browser" for j in jobs.active())
    except Exception:
        return False        # never let the guard be the thing that breaks


# How far apart the sweeper's two looks at a video are. A video that plays
# moved on between them; one that ended or stalled did not.
VIDEO_LOOK_GAP_S = 2.5


def _video_now() -> dict | None:
    """The video on the panel if the page says one is running, else None."""
    _ACT_BG.on = True
    try:
        got = _act({"do": "media", "verb": "status"}, timeout=3.0)
    finally:
        _ACT_BG.on = False
    if not got.get("ok") or not got.get("found", True) or got.get("paused", True):
        return None
    return got


def _video_probe() -> bool | None:
    """True when a video is playing, False when confirmed not playing, None on
    a transient timeout/busy error so the sweeper waits instead of closing."""
    snap = stage.state() or {}
    if snap.get("kind") != "panel" or (snap.get("payload") or {}).get("ultra"):
        return False
    _ACT_BG.on = True
    try:
        first = _act({"do": "media", "verb": "status"}, timeout=3.0)
        if first.get("answered") is False:
            return None
        if not first.get("ok") or not first.get("found", True) or first.get("paused", True):
            return False
        time.sleep(VIDEO_LOOK_GAP_S)
        second = _act({"do": "media", "verb": "status"}, timeout=3.0)
        if second.get("answered") is False:
            return None
        if not second.get("ok") or not second.get("found", True):
            return False
        return second.get("at") != first.get("at")
    finally:
        _ACT_BG.on = False


# The newest read of the video on the bedroom's page (tvos/media.js status),
# whoever asked for it: the phone's card asks every few seconds while it is
# open, and every press on it reads the video back. _act_result keeps it.
_LAST_VIDEO: dict = {"t": 0.0, "row": None}
LAST_VIDEO_FRESH_S = 10.0
# The most a close waits for the page to say where the video is. A live page
# answers in about 70 ms. 1.5 s made 1 Home press in 10 take 1.3 to 1.8 s
# (the record of presses, 27 Nov to 4 Dec), and a slower page falls back
# to the last read anyway.
PLACE_READ_S = 0.6
# A read this new is the same page at near enough the same second, so a close
# takes it and sends nothing. The phone reads the video every 4 s while it is
# open, and every press reads it back, so Home almost always has one in hand.
PLACE_FRESH_S = 4.5
# Why the app is closing, set by the caller that closes it (_closing_because),
# for the record of presses. A close with none set names its callers instead.
_CLOSE_WHY = threading.local()


@contextlib.contextmanager
def _closing_because(why: str):
    _CLOSE_WHY.why = why
    try:
        yield
    finally:
        _CLOSE_WHY.why = None


def _tvos_place_now() -> dict | None:
    """One fresh read of the video on the open page, for the place a close
    saves (homectl/tvos.py Remote._leaving): its address, title and second.
    A read under 4.5 s old is used as it is, and nothing is sent: that is the
    difference between Home at once and Home after a second and a half. An
    older one stands in only when the page is too slow to answer. None with no
    app open or no TV page to ask, so a test or a dead app costs no wait."""
    st = stage.state() or {}
    if st.get("kind") != "panel" or not stage.page_seen():
        return None
    # A read from a moment ago, of this page, stands in for its own. Home is
    # the most pressed button in the room, and it used to wait up to 1.5 s
    # here before the screen changed: 1 Home press in 10 took over 1.4 s, and
    # a slow one gets mashed (the record of presses, 30 Oct to 13 Nov).
    row, at = _LAST_VIDEO["row"], _LAST_VIDEO["t"]
    if row and time.time() - at < PLACE_FRESH_S and at >= float(st.get("at") or 0):
        return row
    _ACT_BG.on = True
    try:
        got = _act({"do": "media", "verb": "status", "seconds": 1.0}, timeout=PLACE_READ_S)
    finally:
        _ACT_BG.on = False
    if got.get("ok"):
        return got
    if row and time.time() - at < LAST_VIDEO_FRESH_S:
        return row
    return None


def _before_close() -> None:
    """The stage is about to close or replace the bedroom's app
    (stage.on_close). Save its page and second, and say why it closed.
    Two closes on 23 and 25 Oct left no reason in any log: a close with no
    reason set now names the functions that asked for it."""
    why = getattr(_CLOSE_WHY, "why", None)
    if not why:
        names = [f.name for f in traceback.extract_stack()[:-3]
                 if f.filename.endswith("server.py") and not f.name.startswith("_stage_")][-3:]
        why = "other: " + (" < ".join(reversed(names)) or "unknown")
    # A press saved its own close a moment ago; then there is nothing to say.
    if _tvos()._leaving(why) and why.startswith("other: "):
        print(f"tvos: the app closed with no reason given ({why})", file=sys.stderr)
    # The film is over: the lights from before the Movie look come back.
    if _MOVIE.on:
        threading.Thread(target=_MOVIE.end, args=("the app closed",), daemon=True).start()


def _video_is_playing() -> bool:
    """True when the browser panel has a video that is moving.

    The sweeper asks before it sends an expired panel home. An app holds the
    screen for three hours, and a long film or a run of episodes outlasts
    that; going home in the middle of one reads as a crash. Two looks, a
    moment apart: a video that plays has moved on, and one that ended or
    stalled has not, so an end screen does not hold the TV for ever.
    """
    snap = stage.state() or {}
    if snap.get("kind") != "panel" or (snap.get("payload") or {}).get("ultra"):
        return False
    try:
        first = _video_now()
        if first is None:
            return False
        time.sleep(VIDEO_LOOK_GAP_S)
        second = _video_now()
        return second is not None and second.get("at") != first.get("at")
    except Exception:
        return False        # never let the guard be the thing that breaks


def _on_a_call() -> bool:
    """The TV app says a Teams call has its camera or microphone
    (BurseStage Calls.swift), in a report from the last 12 seconds."""
    try:
        row = json.loads((config.APP_DIR / "BurseStage" / "status.json").read_text())
        return bool(row.get("call")) and time.time() - float(row.get("at") or 0) <= 12
    except Exception:
        return False


_STAGE_APP = {"at": 0.0, "off": False}


def _stage_app_off() -> bool:
    """The bedroom TV app is not running, so no press can reach the screen.

    Two witnesses, because a wrong "off" would refuse a press that works: its
    report (every 3 seconds) is over 12 seconds old, and no such process
    exists. A slow or hung app still counts as on, and so does a machine
    where the app has never reported (a laptop, a test)."""
    try:
        beat = (config.APP_DIR / "BurseStage" / "status.json").stat().st_mtime
    except OSError:
        return False
    now = time.time()
    if now - beat <= 12:
        return False
    if now - _STAGE_APP["at"] > 2:
        try:
            gone = subprocess.run(["pgrep", "-x", "BurseStage"], capture_output=True,
                                  timeout=2).returncode == 1
        except Exception:
            gone = False
        _STAGE_APP.update(at=now, off=gone)
    return _STAGE_APP["off"]


def _sweep_once() -> str:
    """One pass of the lease rule. Returns what it did, so this is a thing a
    test can ask rather than a thing a test has to read the source of."""
    if not stage.expired():
        return "fresh"
    if _on_a_call():
        # A call is not idle, however long nobody presses anything.
        stage.hold()
        return "call"
    # Not while he is talking to it, and not mid-job. The wake screen has a
    # lease now, so this collects the circle as well as Burse's pages, and a
    # question Chris is halfway through asking must not send the screen home
    # under him.
    if stage.busy() or _pilot_is_working():
        # Held, and the clock starts again: the screen gets a full term after
        # the conversation ends rather than dying the instant he stops
        # speaking. At fifteen minutes nobody noticed; with the browser at one
        # minute, a page he just asked about would vanish mid-sentence.
        stage.touch()
        return "held"
    verdict = _video_is_playing()
    if verdict is None:
        # Transient timeout or busy lock: wait for the next sweep rather than
        # closing a film that may still be playing.
        return "held"
    if verdict:
        # The film's hours, and no claim that a person opened the page: a
        # page the room opened itself still gets its minute back on a pause.
        stage.video(playing=True)
        return "playing"
    # Said out loud in the log: a press that sends the TV home leaves a line
    # of its own, so "it closed by itself" can be told from "he closed it".
    was = stage.state() or {}
    print(f"lease sweeper: {was.get('kind')} went home after its idle time"
          f" ({str((was.get('payload') or {}).get('src') or '')[:80]})", file=sys.stderr)
    with _closing_because("idle clock"):
        _stage_home()
    return "home"


def _lease_sweeper() -> None:
    """Send the screen home when whatever is on it has outlived its lease.

    Without this every screen Burse paints is permanent, because the ambient
    painter deliberately refuses to overwrite his work. A page opened at nine
    was still up at three, and nobody asked for that."""
    while True:
        time.sleep(5)
        try:
            _sweep_once()
        except Exception as e:
            print(f"lease sweeper: {e}", file=sys.stderr)


SPAWN_CHECK_S = 30.0


def _spawn_check() -> None:
    """Restart this server when it can no longer start a helper.

    On 2026-11-01 the Mini's network dropped for a moment at 03:18. From
    then on every program this process started (adb, above all) crashed
    before it ran: macOS's network code crashes the child of a fork once
    the network has changed under a process with many threads ("crashed on
    child side of fork pre-exec", 77 crash reports that day). Both TVs read
    as off and Turn on failed for eighteen hours, until a restart. A new
    process is fine, so one that fails this twice in a row exits, and
    launchd starts a fresh one in a few seconds."""
    bad = 0
    while True:
        time.sleep(SPAWN_CHECK_S)
        try:
            code = subprocess.run(["/usr/bin/true"], timeout=10).returncode
        except Exception:
            continue                    # busy or slow is not this fault
        bad = bad + 1 if code < 0 else 0
        if bad < 2:
            continue
        print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} spawn check: helpers die '
              f'before they run (signal {-code}); restarting', file=sys.stderr, flush=True)
        if config.ENV.get("JARVIS_PROFILE") == "dev":
            return                      # nothing restarts a dev run
        os._exit(1)


def _screen_data() -> dict:
    st = config.read_state()
    word = st.get("last_announce") or {}
    return {"at": time.time(), "scene": scenes.current(),
            "playing": _screen_cached("playing", _screen_playing),
            "money": _screen_cached("money", _screen_money),
            "fin": _screen_cached("fin", _screen_fin),
            "word": {"text": word.get("text", ""), "at": word.get("at"),
                     "kind": word.get("kind", "")},
            "held": len(ambient.held()),
            "queue": _screen_cached("queue", tvqueue.card),
            "desk": _screen_cached("desk", projects.card)}


# --- what the panel itself is doing ----------------------------------------
# The stage says what is drawn. This says whether Chris can see any of it: a
# black panel or another input makes the whole stage invisible to him. The
# wake watcher below already polls the TV every few seconds, so the voice path
# reads that last poll instead of paying a second of adb on every question.
# The cost is lag: for a few seconds after a power or input change, this still
# describes the TV as it was.
TV_SEEN_MAX_AGE = 30
_TV_SEEN: dict = {"awake": None, "input": None, "at": 0.0}
_TV_SEEN_LOCK = threading.Lock()


def _tv_observe() -> bool | None:
    """Read the panel, plus its input while it is on, into the cache. The
    read is the live picture's (TVWATCH below): while a phone is looking,
    the TV is already read every 1.5 s, and this reuses that read."""
    seen = TVWATCH["bedroom"].fresh(0 if devmode.ACTIVE else TV_POLL_SECONDS - 1)
    awake = seen.get("awake") if seen.get("reachable") else None
    hw = seen.get("hw") if awake else None
    with _TV_SEEN_LOCK:
        _TV_SEEN.update(awake=awake, input=hw, at=time.time())
    return awake


def _tv_seen() -> dict:
    """The last poll. Power reads unknown when no poll has landed lately,
    which is honest: a dead watcher must not freeze Jarvis on old news."""
    with _TV_SEEN_LOCK:
        seen = dict(_TV_SEEN)
    if time.time() - seen["at"] > TV_SEEN_MAX_AGE:
        seen.update(awake=None, input=None)
    return seen


def _screen_line() -> str:
    """One sentence telling Jarvis what the TV is doing right now: whether the
    panel is on, which input it shows, and what is on the stage. This rides
    with every question, so he never has to guess what Chris can see."""
    seen = _tv_seen()
    awake = seen["awake"]
    hw = seen["input"]
    stage_kind = (stage.state() or {}).get("kind")
    if awake is False:
        if stage_kind == "black":
            return "The TV is off and blacked out for night mode."
        return ("The TV panel is off, so Chris sees nothing on it; your stage "
                f"holds {_stage_line()}.")
    if awake is None:
        return ("The TV is not answering over adb, so its power and input are "
                f"unknown; your stage holds {_stage_line()}.")
    if hw != firetv.MINI_HW:
        where = (f"HDMI {firetv.PORT[hw]}" if hw in firetv.PORT
                 else "a Fire TV app")
        return (f"The TV is on but showing {where}, not the Mac Mini, so "
                f"Chris cannot see your stage; it holds {_stage_line()}.")
    return f"The TV is on and showing the Mac Mini: {_stage_line()}."


def _stage_line() -> str:
    """What is drawn on the stage, as a phrase, whether or not anyone sees it."""
    shown = stage.state()
    kind = shown.get("kind")
    payload = shown.get("payload") or {}
    if kind == "black":
        return "a completely black screen (night mode)"
    if kind == "text":
        return f"your text card titled {payload.get('title', 'untitled')!r}"
    if kind == "html":
        return "a visual you built with the display tool"
    if kind == "image":
        return "an image you put up"
    if kind == "url":
        return f"the embedded page {payload.get('src', '')}"
    d = _screen_data()
    bits = ["the dashboard with your face in the corner"
            if kind == "dashboard" else
            "your face on the active screen"]
    if d["scene"]:
        bits.append(f"the {d['scene'].replace('_', ' ')} scene")
    play = d["playing"]
    if play.get("track"):
        verb = "playing" if play.get("playing") else "paused on"
        bits.append(f"{verb} {play['track']} by {play.get('artist', 'someone')}")
    money = d["money"]
    if money.get("equity") is not None:
        bits.append(f"Kalshi equity ${money['equity']:,.2f}, "
                    f"${money.get('today', 0):+,.2f} today")
    if d["word"].get("text"):
        bits.append(f"and the last thing you said out loud: {d['word']['text'][:90]}")
    return ", ".join(bits)


# --- the TV wake protocol ---
# When the TV comes on and lands on the Mini, Jarvis puts his face up. A wake
# that Jarvis caused himself is left alone, so a dashboard, an app or a page he
# just opened is never overwritten.
#
# It used to flip the input as well, and that was the bug Chris reported on
# 2026-09-19: he turned the TV on for Netflix, and five seconds later he was
# looking at HDMI 2. Powering on a television is not a request for Jarvis. The
# input now moves only when Chris asks for it or presses it in the app.
TV_POLL_SECONDS = 5
TV_SETTLE_SECONDS = 6        # let a TV that just woke land on its own app

# The live picture of each TV's power and input, for the phone
# (homectl/tvwatch.py). The bedroom's slow pace is long because the wake
# watcher below reads it through _tv_observe every TV_POLL_SECONDS anyway.
TVWATCH = {
    "bedroom": tvwatch.Watch("bedroom", lambda: firetv.read(), slow=30.0),
    "living": tvwatch.Watch("living", lambda: _living_tv_state(), slow=30.0),
}


# How the bedroom's last Turn on ended, for the phone ("It did not turn on").
# The living room keeps its own (livingtv.wake_state).
_BEDROOM_WAKE: dict = {"at": 0.0, "ok": None}


def _bedroom_wake() -> dict:
    t0 = time.time()
    _BEDROOM_WAKE.update(at=t0, ok=None)
    try:
        got = firetv.on()
    except Exception as e:
        got = {"ok": False, "error": str(e)[:160]}
    _BEDROOM_WAKE.update(ok=bool(got.get("ok")))
    _tv_note("bedroom", "on", got, t0)
    return got


def _tv_note(room: str, what: str, got: dict, t0: float) -> None:
    """One line in the log for each Turn on and Off, so "it did not turn
    on" can be read back: how long, and which way it went."""
    if config.ENV.get("JARVIS_PROFILE") == "dev":
        return
    bits = [f"{k}={got[k]}" for k in ("ok", "via", "key", "error") if got.get(k) not in (None, "")]
    print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} tv {room} {what}: '
          f'{time.time() - t0:.1f} s {" ".join(bits)}', file=sys.stderr, flush=True)


def _tv_watch(room: str, q: dict) -> dict:
    """GET /tv/watch and /living-tv/watch: the TV's picture once its
    version is not `after`, or after `wait` seconds (25 at most)."""
    watch = TVWATCH[room]
    watch.start()
    after = q.get("after")
    try:
        wait = float(q.get("wait") or 0)
    except ValueError:
        wait = 0.0
    seen = watch.wait(int(after) if str(after or "").isdigit() else None, wait)
    # Whether the fast key program runs on this TV, and how often it started.
    seen["fast_keys"] = (firetv._FAST if room == "bedroom" else livingtv._FAST).state()
    if room == "bedroom":
        seen["lock"] = tvlock.state()
        if time.time() - _BEDROOM_WAKE["at"] < 300:
            seen["wake"] = {None: "waking", True: "woke", False: "failed"}[_BEDROOM_WAKE["ok"]]
    return {"ok": True, "version": seen["version"], "tv": seen}
TV_ACT_GRACE = 45            # hands off this long after a Jarvis TV action
TV_ON_KEEPS_APP_S = 600      # an app that played this recently survives the TV coming on
_TV_ACT_AT = 0.0


def _tv_acted() -> None:
    """Mark the TV as Jarvis's own doing, so the watcher stays out of it."""
    global _TV_ACT_AT
    _TV_ACT_AT = time.time()


def _tv_wake_worker() -> None:
    was = None
    _tv_observe()                # warm the cache before the first poll lands
    while True:
        time.sleep(TV_POLL_SECONDS)
        now = _tv_observe()
        if now is None:
            was = None           # unreachable: rebuild the baseline on return
            continue
        edge = was is False and now
        was = now
        if not edge or time.time() - _TV_ACT_AT < TV_ACT_GRACE:
            continue
        try:
            # Let the panel finish coming up. A TV resumes its last app a
            # second or two after the screen lights, so reading the input any
            # sooner answers with whatever was on last night, and Netflix
            # looks like an empty screen worth taking.
            time.sleep(TV_SETTLE_SECONDS)
            # Night's black frame and the morning screen stay until a person
            # lifts them (a press, the alarm). On 2026-10-30 at 01:31 a TV
            # short of memory gave one bad read, it looked like the TV coming
            # on, and this rule put Home over Night: the screensaver lit the
            # bedroom until he woke at 5. The TV had not slept in four days.
            kind = (stage.state() or {}).get("kind")
            if kind in ("black", "morning"):
                print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} tv wake protocol: '
                      f'the TV came on during {kind}; left it', file=sys.stderr)
                continue
            if firetv.his_screen():
                continue         # Netflix, YouTube, another socket: his.
            # An app on the Mini's input is his too, unless its time ran out
            # or nothing played in it for ten minutes: then it is last
            # night's page, and the morning clears it. This rule closed an
            # app with no word in any log on 23 and 25 Oct (the audit's
            # best guess for both).
            snap = stage.state() or {}
            played = max(float(_LAST_VIDEO.get("played") or 0), float(snap.get("at") or 0))
            if (snap.get("kind") == "panel" and not stage.expired()
                    and (time.time() - played < TV_ON_KEEPS_APP_S
                         or bool(snap.get("held"))
                         or _video_probe() is not False)):
                print("tv wake protocol: the TV came on with an app open; left it", file=sys.stderr)
                continue
            print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} tv wake protocol: '
                  f'the TV came on; Home put up over {kind}', file=sys.stderr)
            with _closing_because("tv-on rule"):
                stage.show("face")
            _ensure_stage()          # this marks the action as Jarvis's own
        except Exception as e:
            print(f"tv wake protocol: {e}", file=sys.stderr)


_POP_LOCK = threading.Lock()


def _tv_pop() -> dict:
    """The wake word claims the screen with the OS. The taste rules live here,
    in code: a tab Jarvis opened keeps the screen (the conversation is likely
    about it), a screen watching another input or a Fire TV app is Chris's to
    keep, a blackout stays black, and quiet hours never light the room.
    ears.py fires this on session open and does not wait: the ADB wake takes
    seconds and the conversation must not.

    A DARK panel is the exception to the screen-stealing rules. Chris says the
    name most often with the TV off, and Home is where he interacts with
    Jarvis, so a wake word then means "bring the screen back". The tab and the
    other input are stale state behind a black panel, not a screen he is
    using. Quiet hours and a blackout still hold either way: both are
    deliberate "keep the room dark" instructions about the room, not about who
    owns the screen."""
    if ambient.is_quiet():
        return {"popped": False, "why": "quiet hours"}
    if (stage.state() or {}).get("kind") == "black":
        return {"popped": False, "why": "the screen is blacked out"}
    # One walk at a time. Two overlapping input-picker walks trade D-pad keys
    # and land the TV on the wrong socket, which is exactly the flakiness this
    # is meant to remove. A second wake mid-walk needs nothing done anyway.
    if not _POP_LOCK.acquire(blocking=False):
        return {"popped": False, "why": "already claiming the screen"}
    try:
        try:
            lit = firetv.awake()      # True, False, or None when unreachable
        except Exception:
            lit = None
        dark = lit is False
        # Only a panel we KNOW is lit can be a screen Chris is using. An
        # unreachable TV answers None, and guessing "it is busy" from that
        # would leave the wake word doing nothing whenever adb hiccups.
        if lit:
            try:
                from homectl import kiosk
                if kiosk.mine():
                    return {"popped": False, "why": "a tab is open on the TV"}
            except Exception:
                pass
            try:
                if firetv.current_input() != firetv.MINI_HW:
                    return {"popped": False,
                            "why": "the TV is showing something else"}
            except Exception:
                pass
        kind = (stage.state() or {}).get("kind")
        # A page Burse put up is a screen Chris is USING, and more certainly
        # than a tab or another input: it is there because he asked for it,
        # and the reason he is saying the name again is almost always to talk
        # about it. Replacing it with Home meant he could never do that. He
        # asked for a video off a YouTube page, said the name, and the whole
        # thing vanished before he could name the one he wanted.
        #
        # Dark is the exception, the same way it is for a tab: a panel behind
        # a black screen is stale state, not something he is looking at.
        if kind == "panel" and not dark:
            return {"popped": False, "why": "a page is open on the stage"}
        if kind != "os":
            stage.show("os", {"screen": "home"})
        if dark:
            # firetv.on() is the whole job: wake the panel, land HDMI 2, and
            # make sure the kiosk browser is actually drawing the page.
            firetv.on()
            _tv_acted()
        else:
            _ensure_stage()
        return {"popped": True, "was": kind, "woke": dark}
    finally:
        _POP_LOCK.release()


SIZES = ("tiny", "card", "half", "wide", "full")
ANCHORS = ("top-left", "top", "top-right", "left", "center", "right",
           "bottom-left", "bottom", "bottom-right")
SHAPES = ("circle", "box", "underline", "arrow", "point")


def _frac(body: dict, key: str):
    """A 0..1 fraction, or None. Burse never sends pixels: the same words have
    to land right on a 1080p TV and on a laptop simulator."""
    try:
        v = float(body[key])
    except (KeyError, TypeError, ValueError):
        return None
    return max(0.0, min(1.0, v))


def _panel_ceiling(size: str, body: dict) -> str:
    """How big the panel may actually get, whatever was asked for.

    There used to be two rules here and they both cost Chris something. A
    page could never OPEN bigger than half, and growing it past half needed
    a `because` naming the words that earned it, so "make it full screen"
    took two tools and an argument. He asked for the opposite on 2026-09-02:
    "make it really easy for him to go full screen and dynamically size."

    One guard survives, and it is the only one that was ever about anybody
    else: a locked television is Megan's, and Jarvis does not take all of
    somebody else's screen. `tvlock` already knows that, so it is read here
    rather than explained to a model in a docstring it may not follow.
    """
    if size in ("wide", "full") and tvlock.locked():
        print("panel held at half: the TV is locked", file=sys.stderr)
        return "half"
    because = str(body.get("because") or "").strip()
    if because and size == "full":
        # Kept purely as an audit trail. It no longer gates anything, and a
        # caller that does not send it is not refused.
        print(f"panel filled because: {because[:120]!r}", file=sys.stderr)
    return size


def _panel_place(body: dict) -> dict:
    place = {"size": "card", "at": "bottom-right"}
    size = str(body.get("size") or "").strip().lower()
    if size in SIZES:
        place["size"] = size
    at = str(body.get("at") or body.get("where") or "").strip().lower()
    if at in ANCHORS:
        place["at"] = at
    free = {k: _frac(body, k) for k in ("x", "y", "w", "h")}
    if all(v is not None for v in free.values()):
        place.update(free)
    return place


def _stage_mark(body: dict) -> dict:
    """Draw a mark on top of whatever is showing."""
    if body.get("strokes") is not None:
        # Jarvis drawing freehand, his other hand. Back on 2026-09-08 at
        # Chris's ask; the grammar lives in homectl/doodle.py, and the page
        # owns the pen -- the taper, the tremor and the pacing that keep it
        # from looking like a plotter.
        return stage.mark(doodle_mod.normalize(body))
    if body.get("objects") is not None:
        # Jarvis drawing, in three dimensions: his one drawing system since
        # 2026-09-02, when the freehand doodle and the 2D scene both went.
        # The grammar lives in homectl/shape.py: the model names the shapes
        # and the page owns the camera, the glow and every frame.
        return stage.mark(shape_mod.normalize(body))
    shape = str(body.get("shape") or "circle").strip().lower()
    if shape not in SHAPES:
        shape = "circle"
    out = {"shape": shape,
           "hold": max(1, min(30, int(body.get("hold") or 6))),
           "label": str(body.get("label") or "").strip()[:80]}
    text = str(body.get("text") or "").strip()
    if text:
        # Let the page find it. Burse cannot see the screen, so a coordinate
        # he invents is a guess, and a phrase he read is not.
        out["text"] = text[:120]
    else:
        free = {k: _frac(body, k) for k in ("x", "y", "w", "h")}
        if any(v is None for v in free.values()):
            raise ValueError("mark needs text, or all of x/y/w/h as 0-1 fractions")
        out.update(free)
    return stage.mark(out)


def _stage_show(body: dict) -> dict:
    """Paint the stage, and say whether the television came with it.

    The painting happens in _stage_paint. This wrapper exists only to carry
    one fact back out of it: when Chris is watching Netflix the stage still
    updates, but the TV does not turn to it, and Burse has to hear that or he
    will tell Chris to look at a screen showing something else.
    """
    held: dict = {}
    out = _stage_paint(body, held)
    return dict(out, **held) if held else out


def _stage_paint(body: dict, held: dict) -> dict:
    _person_took_page(body)
    kind = (body.get("kind") or "text").strip().lower()

    # "wake" is the difference between changing the screen and seizing it.
    # _ensure_stage() switches the TV to HDMI 2, which takes the panel away
    # from whatever Chris is watching. That is right when he asked Burse for
    # something, and wrong when a developer is testing the page from a laptop
    # or a browser elsewhere. Default stays True so nothing changes for Burse.
    wake = bool(body.get("wake", True))
    # `asked` is narrower than `wake`, and it is the one that moves the
    # television off a programme. Chris asking a question Burse answers with a
    # card is not asking for the TV; asking to watch something is. Almost
    # nothing sets this, and that is the point.
    asked = bool(body.get("asked"))
    # Burse can hold the screen longer than the default for this kind, or ask
    # for it to stay until something replaces it. Capped: "forever" has to be
    # deliberate, and an hour is already a long time to leave a room alone.
    ttl: float | None = -1.0
    if "ttl" in body or "hold" in body:
        raw = body.get("ttl", body.get("hold"))
        ttl = None if raw in (0, "0", None, False) else max(10.0, min(3600.0, float(raw)))

    def settle() -> None:
        if not wake:
            return
        # A press on the remote answers within a second, and the TV wake
        # finishes after it (_ensure_stage_soon).
        got = _ensure_stage_soon(asked=asked) if body.get("press") else _ensure_stage(asked=asked)
        if not got["took_tv"]:
            held.update(tv_held=True, tv=got["why"], say=TV_HELD_SAY)

    if kind == "answer":
        from homectl import answers
        payload = answers.save(body.get("payload") or body)
        out = stage.show("answer", payload, ttl=ttl)
        settle()
        return dict(out, ok=True, answer_id=payload["answer_id"], submitted=True)
    if kind == "clear" and body.get("why") == "look":
        # A look leaving Night (homectl/presets.py). Only a black frame is
        # Night's to clear: an app opened since then stays, which it did not
        # until 2026-10-25. A look Chris picked brings back the app Night
        # closed; one the clock picked goes home, and Continue keeps the place.
        if (stage.state() or {}).get("kind") != "black":
            return {"ok": True, "skipped": "the screen is not Night's black frame"}
        if body.get("chosen") and (back := _tvos_reopen_after_black()):
            return back
    if kind in ("clear", "idle", "home"):
        out = _stage_home(wake=wake, asked=asked)
        if out.pop("tv_held", False):
            held.update(tv_held=True, tv=out.pop("tv", ""), say=out.pop("say", ""))
        return out
    if kind == "face":
        out = stage.show("face")
        settle()
        return out
    if kind in ("dashboard", "dash"):
        out = stage.show("dashboard")
        settle()
        return out
    if kind == "os":
        # The stage at web/os.html (built from ui/). It is one screen now, the
        # circle, so `screen` is kept for old callers and ignored by the page:
        # any name lands on the circle rather than going blank.
        screen = (body.get("screen") or body.get("payload", {}).get("screen") or "home")
        out = stage.show("os", {"screen": str(screen).strip().lower()})
        settle()
        return out
    if kind in ("cards", "deck", "present"):
        # A deck of cards, presented one at a time. The model supplies data
        # only: the page owns the layout, the motion and the pacing. That is
        # deliberate. Letting it post freehand HTML gave a different-looking
        # screen every time and no way to make five answers read as one system.
        raw = body.get("cards") or body.get("payload", {}).get("cards") or []
        if not isinstance(raw, list) or not raw:
            raise ValueError("cards needs a non-empty cards list")
        deck = []
        for row in raw[:12]:
            if not isinstance(row, dict):
                continue
            head = str(row.get("headline") or row.get("title") or "").strip()
            if not head:
                continue
            card = {"headline": head[:180]}
            for src, dst, cap in (("eyebrow", "eyebrow", 40),
                                  ("body", "body", 400),
                                  ("meta", "meta", 60)):
                val = str(row.get(src) or "").strip()
                if val:
                    card[dst] = val[:cap]
            accent = str(row.get("accent") or "").strip().lower()
            if accent in ("good", "bad", "warn"):
                card["accent"] = accent
            deck.append(card)
        if not deck:
            raise ValueError("no card had a headline")
        out = stage.show("cards", {
            "title": str(body.get("title") or "")[:60],
            "dwell": max(2, min(60, int(body.get("dwell") or 7))),
            "cards": deck,
            # Marks a deck the room painted itself, so the next ambient tick
            # knows it may replace its own work and nothing else.
            "ambient": bool(body.get("ambient")),
        })
        settle()
        return out
    if kind in ("move", "panel_move"):
        # Move an open panel without reloading it. Called repeatedly, this is
        # how Burse makes the browser drift around the screen.
        place = _panel_place(body)
        # Growing used to need a `because`, and opening was capped at half, so
        # the only route to a full screen was one tool with a password on it.
        # Chris, 2026-09-02: "make it really easy for him to go full screen
        # and dynamically size." So the friction is gone and the guard is the
        # one that was ever really about other people: a locked television is
        # somebody else's, and nothing seizes all of it. That is a fact about
        # the room, not a sentence the model has to remember.
        place["size"] = _panel_ceiling(place["size"], body)
        # The place and nothing else. This used to show the panel again on
        # the address it opened with, which loaded that address over the
        # page the person was on and cut an app's hours to a minute
        # (2026-10-04, see stage.move).
        out = stage.move(place)
        if out is None:
            # It used to open an empty panel here, for a minute.
            return {"ok": False, "why": "no browser panel is open"}
        settle()
        return out
    if kind in ("panel", "browser", "browse"):
        # The browser panel. BurseStage.app draws a real web view over the
        # stage at this size; anything else falls back to an iframe. Burse
        # picks card, half or full and never a pixel.
        src = str(body.get("src") or body.get("url")
                  or body.get("payload", {}).get("src") or "").strip()
        if not src.lower().startswith(("http://", "https://")):
            raise ValueError("panel needs an http or https src")
        place = _panel_place(body)
        place["size"] = _panel_ceiling(place["size"], body)
        ultra = _ultra_grid(body.get("ultra"))
        out = stage.show("panel", dict(place, src=src, **({"ultra": ultra} if ultra else {})))
        settle()
        return out
    if kind in ("symbol", "emote", "react"):
        # A symbol interrupts, plays, and hands the screen back. Burse picks
        # the glyph and the intent; the page owns the timing and the easing,
        # so he can never ask for a 9-second wobble.
        glyph = str(body.get("glyph") or body.get("payload", {}).get("glyph") or "").strip()
        if not glyph:
            raise ValueError("symbol needs a glyph")
        motion = str(body.get("motion") or "pop").strip().lower()
        if motion not in ("pop", "shake", "spin", "drift", "pulse"):
            motion = "pop"
        out = stage.show("symbol", {
            "glyph": glyph[:8],
            "label": str(body.get("label") or "").strip()[:60],
            "motion": motion,
            "hold": max(1, min(30, int(body.get("hold") or 3))),
        })
        settle()
        return out
    if kind == "echo":
        # The iMessage echo: a word and an emoji scattered across the frame.
        # An overlay like symbol, so whatever was up stays underneath. The
        # page owns the scatter, the sizes and the timing.
        word = str(body.get("word") or "").strip()[:echo_mod.MAX_WORD]
        emoji = str(body.get("emoji") or "").strip()[:echo_mod.MAX_EMOJI]
        if not word and not emoji:
            raise ValueError("echo needs a word or an emoji")
        try:
            count = int(body.get("count") or echo_mod.SCREEN_COUNT)
        except (TypeError, ValueError):
            count = echo_mod.SCREEN_COUNT
        try:
            hold = float(body.get("hold") or echo_mod.hold_for(word))
        except (TypeError, ValueError):
            hold = echo_mod.hold_for(word)
        out = stage.show("echo", {
            "word": word, "emoji": emoji,
            "count": max(8, min(80, count)),
            "hold": max(2.0, min(30.0, hold)),
            # A new seed per show, so "/echo Steven" twice scatters twice.
            "seed": int(time.time() * 1000) % 100000,
        })
        settle()
        return out
    if kind in ("black", "blackout", "dark"):
        was = stage.state() or {}
        with _closing_because(str(body.get("why") or "black frame")[:20]):
            out = stage.show("black")
        if was.get("kind") == "panel":
            _night_keeps(str((was.get("payload") or {}).get("src") or ""))
        elif was.get("kind") != "black":
            _NIGHT_PLACE.clear()
        # wake=false paints the frame without waking a sleeping TV. Night mode
        # keeps the TV on (it is the speaker), but "turn off the TV" over a
        # black frame is still a state this has to leave alone.
        settle()
        return out
    payload = {k: body[k] for k in ("title", "body", "html", "src")
               if body.get(k)}
    need = {"text": ("title", "body"), "html": ("html",),
            "image": ("src",), "url": ("src",)}.get(kind)
    if need is None:
        raise ValueError(
            f"unknown kind {kind!r}; "
            "use cards/symbol/panel/text/html/image/url/os/dashboard/black/clear")
    if not any(payload.get(k) for k in need):
        raise ValueError(f"{kind} needs {' or '.join(need)}")
    if kind == "image":
        why = _not_an_image(payload.get("src", ""))
        if why:
            raise ValueError(why)
    if kind == "text":
        from homectl import answers
        saved = answers.save(payload)
        payload["answer_id"] = saved["answer_id"]
    out = stage.show(kind, payload)
    settle()
    return out


def _mic_get() -> dict:
    """The inputs ears can see, and which one is wanted. ears owns PortAudio
    (a second init in this process would deafen it), so this only reads the
    list ears publishes to var/mics.json."""
    try:
        data = json.loads((config.APP_DIR / "var" / "mics.json").read_text())
    except Exception:
        data = {"devices": [], "active": None}
    data["local"] = config.ENV.get("EARS_MIC", "").strip().lower() == "local"
    data["wanted"] = (str(config.read_state().get("mic_name") or "").strip()
                      or config.ENV.get("EARS_MIC_NAME", "streamcam"))
    return data


def _mic_set(body: dict) -> dict:
    """Choose the microphone by loose name. ears watches this state key and
    reopens its capture stream on the new device within a couple of seconds."""
    name = str(body.get("name") or "").strip().lower()
    if not name:
        raise ValueError("mic needs a name")
    config.update_state(mic_name=name)
    return {"ok": True, "mic_name": name}


def _voice_health():
    try:
        row = json.loads(EARS_CLIENTS_FILE.read_text())
    except (OSError, ValueError):
        return {"ok": False, "why": "The ear has not published its status."}
    age = max(0, time.time() - float(row.get("at") or 0))
    gate = row.get("voice_gate") or {}
    active = next((d for d in row.get("devices", []) if d.get("role") == "ears"), None)
    return {**row, "age_s": round(age, 1), "ok": bool(age < 45 and active
            and active.get("frames") and active.get("speech_windows")
            and not active.get("speech_gate_failed") and row.get("transcriber_ready")
            and gate.get("loaded") and not gate.get("failed"))}


# --- the TV OS remote ---------------------------------------------------------
# The phone remote and the home screen the bedroom shares with the living room
# (tvos/, homectl/tvos.py). homectl/tvos.py checks every action; this is where
# each one meets the stage functions above. A person is behind every one of
# them, so opening something may turn the TV to the Mini (asked=True), and a
# keystroke on his own mail does not stop to ask him out loud.

TVOS_HOME = f"http://127.0.0.1:{PORT}/tvos/home"
# Served open, like the icons: nothing in them is secret.
def _media_script() -> str:
    """The video controls as the bedroom's TV gets them: tvos/media.js, and
    on X's own address tvos/xfeed.js in front of it, which plays X's videos
    as a feed and answers null for a press that is not its own.

    Put together here and not in tvos/bridge.js, because the TV reads this
    file again every minute, and it reads bridge.js only when its page loads.
    The living room PC has its own copy of media.js and none of this."""
    from urllib.parse import urlparse
    media = (config.APP_DIR / "tvos" / "media.js").read_text().strip()
    feed = (config.APP_DIR / "tvos" / "xfeed.js").read_text().strip()
    host = (urlparse(tvos_mod.BY_ID["x"]["url"]).hostname or "").removeprefix("www.")
    return ("(function (verb, arg) {\n"
            f"var h = location.hostname.replace(/^www\\./, ''), x = {json.dumps(host)};\n"
            "if (h === x || h.slice(-x.length - 1) === '.' + x) {\n"
            f"var own = (\n{feed}\n)(verb, arg);\nif (own) return own;\n}}\n"
            f"return (\n{media}\n)(verb, arg);\n}})")


TVOS_ASSETS = {"/tvos/os.css": "text/css; charset=utf-8",
               "/tvos/os.js": "text/javascript; charset=utf-8",
               "/tvos/bridge.js": "text/javascript; charset=utf-8",
               "/tvos/media.js": "text/javascript; charset=utf-8",
               "/tvos/lightsync.js": "text/javascript; charset=utf-8",
               "/tvos/feed.js": "text/javascript; charset=utf-8",
               "/tvos/ultra.js": "text/javascript; charset=utf-8",
               "/tvos/fx.js": "text/javascript; charset=utf-8",
               "/tvos/standby.js": "text/javascript; charset=utf-8",
               "/tvos/standby.css": "text/css; charset=utf-8",
               # The app tiles wear the theme (tvos/skins.css).
               "/tvos/skins.css": "text/css; charset=utf-8",
               "/tvos/skins.js": "text/javascript; charset=utf-8",
               "/tvos/skins-data.js": "text/javascript; charset=utf-8",
               "/tvos/fonts/geist-latin.woff2": "font/woff2",
               "/tvos/fonts/geist-latin-ext.woff2": "font/woff2",
               **{f"/tvos/fonts/{name}-latin.woff2": "font/woff2" for name in (
                   "anton", "nunito", "instrument-serif", "bricolage-grotesque",
                   "unbounded", "big-shoulders-display")}}
_TVOS: dict = {}
# The screensaver's video clips, at /tvos/video/.
TVOS_VIDEO_DIR = config.APP_DIR / "tvos" / "video"
TVOS_VIDEO = re.compile(r"^[a-z0-9-]+\.mp4$")
# One still of each clip, and of each theme, for the phone's Settings page.
TVOS_STILL = re.compile(r"^[a-z0-9-]+\.jpg$")
THEME_THUMB = re.compile(r"^thumbs/\d\d-[a-z0-9-]+\.jpg$")
# A large still of each screensaver choice (tools/theme_posters.mjs): the
# phone wears the TV's screensaver behind its glass, and the Themes page shows
# them big. `-tall` is cut for a phone held upright, `-tile` is for the grid.
THEME_POSTER = re.compile(r"^posters/(\d\d-[a-z0-9-]+|smiski-(day|night|dark)|flow|aurora|sky)(-tall|-tile)?\.jpg$")
# The fifty screensaver themes in design/screensavers. tvos/standby.js shows
# one at a time in a frame, from /tvos/themes/. Only names in the folder's
# own pattern are served, and a theme page may load Google Fonts and cdnjs
# (the README's rule) but talk to nothing.
THEMES_DIR = config.APP_DIR / "design" / "screensavers"
THEME_FILE = re.compile(r"^(\d\d-[a-z0-9-]+\.html|(frame|picture|city)\.(js|css)|(themes|court|lettering)\.js)$")
# What a theme made from a picture loads (picture.js): the backdrop, its
# blurred copy, the picture of where its sky is, and its loop of video. The
# picture as it came (-source) is not served.
THEME_PICTURE = re.compile(r"^pictures/(?![a-z0-9-]*-source\.)[a-z0-9-]+\.(jpg|png|mp4)$")
THEME_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
             "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
             "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https:; "
             "connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
# The phone remote (web/remote.html) for both rooms. Its script and style hold
# nothing secret, so they are open like the icons. The page asks for them by
# a hash of their bytes, so a phone can cache them until they change.
REMOTE_ASSETS = {"/remote.js": "text/javascript; charset=utf-8",
                 "/remote.css": "text/css; charset=utf-8",
                 # the island's small map, made from its plan (T029b)
                 "/island-map.js": "text/javascript; charset=utf-8",
                 # Framer Motion, for the TV screen's wake and sleep
                 # (tools/motion_build.sh)
                 "/motion.js": "text/javascript; charset=utf-8",
                 # the worker that keeps a copy of the page on the phone, so
                 # an open draws at once (web/remote-sw.js, 2026-12-02)
                 "/remote-sw.js": "text/javascript; charset=utf-8"}
# The island's phone page script and style. Code, no secrets, so open like
# the remote's; the page itself (GET /island) carries the token.
ISLAND_ASSETS = {"/island.js": "text/javascript; charset=utf-8",
                 "/island.css": "text/css; charset=utf-8",
                 # the things a Smiski collects: the list and a picture of each
                 # (design/village/items_json.mjs)
                 "/island-items.js": "text/javascript; charset=utf-8",
                 "/island-items.webp": "image/webp"}
# The figure of a Smiski, the same files theme 78 is built from, so the
# phone draws the Smiski the TV draws. A closed list: the name cannot walk.
ISLAND_ART = {f"/island-art/{n}": config.APP_DIR / "design" / "village" / n
              for n in ("figure.js", "ink.js", "smiski.js", "gear.js", "items.js")}


def _remote_version() -> str:
    import hashlib
    h = hashlib.sha1()
    for path in REMOTE_ASSETS:
        h.update((config.APP_DIR / "web" / path.lstrip("/")).read_bytes())
    return h.hexdigest()[:12]


def _tvos_fill_body() -> dict:
    # The whole screen, edge to edge, so a player's controls are not under
    # the orb. Every caller is a person's press on the remote (an app, a
    # link, a game, light sync, Ultra scroll, Full screen), so "Hands off
    # the TV" does not shrink it: the lock keeps Jarvis from taking the TV
    # by himself, and his own pages still stop at half (_panel_ceiling).
    # Until 2026-10-26 a locked TV opened every app as a card in the middle,
    # and a stray tap on the switch made YouTube look broken for two hours
    # (Chris: "turn it off and build all three").
    return {"x": 0, "y": 0, "w": 1, "h": 1}


def _tvos_show(url: str) -> dict:
    out = _stage_show(dict(_tvos_fill_body(), kind="panel", src=url, asked=True, press=True))
    # A film runs longer than the panel's one-minute idle clock.
    stage.hold()
    return dict(out, ok=True)


LIGHTSYNC_PAGE = f"http://127.0.0.1:{PORT}/tvos/lightsync"

# The five games (design/GAMES.md). One set of files for both TVs, kept in
# the living room's folder because its P3 serves them from there. This
# machine serves them to its own TV only: the pages hold no token and
# control nothing, and the public door has no use for them.
GAMES_DIR = config.APP_DIR / "livingroom" / "public" / "games"
GAMES_PAGE = f"http://127.0.0.1:{PORT}/games/"
# Minecraft is a Mac app (homectl/mcpad.py). Its page is what the TV app
# shows behind the game, and what the TV shows once Chris leaves it.
MINECRAFT_APP = Path("/Applications/Minecraft.app")
MINECRAFT_PAGE = config.APP_DIR / "tvos" / "minecraft.html"
GAME_FILE = re.compile(r"/games/([a-z]+)\.(js|css)")
# A game loads from this machine and talks to nothing.
GAME_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'")
# Smiski Island's page (T071) is built from theme 78, which loads three.js
# from cdnjs. It still talks to nothing.
# Minecraft's page is one file with its style inside it, and no script.
MINECRAFT_CSP = GAME_CSP.replace("style-src 'self';", "style-src 'unsafe-inline';")
ISLAND_CSP = GAME_CSP.replace("script-src 'self';", "script-src 'self' https://cdnjs.cloudflare.com;")
# The same page on a phone or a computer, away from the TV (/island/play,
# Chris 2026-10-08: "an app that we can use to visit the islands when we are
# away from the tv"). It reads the saved island itself (GET /island/tv), so
# it may ask this server, and nothing else.
ISLAND_WEB_CSP = ISLAND_CSP.replace("connect-src 'none';", "connect-src 'self';")
ISLAND_WEB_FILES = ("/games/island.js", "/games/island.css")
# The island's script is 4 MB. Through the public door it goes gzipped (2 MB),
# made once for each version of the file, and a second visit with the
# same version gets "not changed" and no body (Chris, 2026-10-08: "laggy").
_ISLAND_GZ: dict[str, tuple[str, bytes]] = {}


def _island_web_tag(file: Path) -> str:
    st = file.stat()
    return f'"{st.st_mtime_ns:x}-{st.st_size:x}"'


def _island_gzipped(file: Path, tag: str) -> bytes:
    kept = _ISLAND_GZ.get(file.name)
    if not kept or kept[0] != tag:
        kept = _ISLAND_GZ[file.name] = (tag, gzip.compress(file.read_bytes(), 6))
    return kept[1]


def _game_file(path: str) -> tuple[Path, str] | None:
    """The file behind a games address, with its type, or None. /games/ is
    the list, /games/tennis is tennis, and both are one page."""
    if (game := tvos_mod.game_at("http://127.0.0.1" + path)):
        if game in tvos_mod.MINECRAFT:
            return MINECRAFT_PAGE, "text/html; charset=utf-8"
        page = "island.html" if game in tvos_mod.ISLAND else "game.html"
        return GAMES_DIR / page, "text/html; charset=utf-8"
    m = GAME_FILE.fullmatch(path)
    if not m:
        return None
    kind = "text/css; charset=utf-8" if m.group(2) == "css" else "text/javascript; charset=utf-8"
    return GAMES_DIR / f"{m.group(1)}.{m.group(2)}", kind


def _tvos_game(game: str | None) -> dict:
    """Put a game on the TV, or the list of games. A person pressed it, so
    it fills the screen the way an app does, and the TV may turn to the Mini."""
    got = _tvos_show(GAMES_PAGE + (game or ""))
    if game in tvos_mod.ISLAND and got.get("ok") is not False:
        _island_tv_push()
    return got


def _tvos_island(msg: dict) -> None:
    """The island's message to its page (tvos.IslandDoor), one way. The page
    runs it as `window.island.take(msg)` (tvos/bridge.js), and nothing waits
    for an answer, so a drag never queues behind the TV."""
    stage.act({"do": "island", "msg": msg})


def _island_tv_push(isl: dict | None = None, now: datetime | None = None) -> None:
    """The saved island's message (island.tv) to the page, while the island
    is the app on the TV. The page asks for nothing by itself (HOW.md)."""
    door = _tvos().door
    if door is None:
        return
    now = now or datetime.now(island_store.LA)
    isl = isl or ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    door.state(island_mod.tv(isl, now))


# The living room's island (Chris, 2026-10-07: "Deploy again for both"). The
# P3 serves the same page and keeps the same door (IslandDoor in
# livingroom/server.mjs). The saved island lives here, so this machine sends
# it there as one more island press, {"type": "island", "state": ...}.


def _island_refused(actions, player: bool) -> str | None:
    """Why the living room's door turns a list of presses away, or None.
    The saved island's state comes from this machine, never from a phone. The
    island is for the people ISLAND_PLAYERS names: a guest's remote has no
    Island button, and a press sent by hand does not open it either."""
    if isinstance(actions, (bytes, str)):
        try:
            actions = json.loads(actions).get("actions")
        except (ValueError, AttributeError):
            # Refused here, not left to the P3: Node reads a bad UTF-8 byte
            # as U+FFFD and parses what Python could not, so a hand-made
            # press with one bad byte once walked past this door.
            return "The living room could not read that press."
    for a in actions if isinstance(actions, list) else []:
        if not isinstance(a, dict):
            continue
        if a.get("type") == "island" and "state" in a:
            return "The island's state comes from the Mini."
        if not player and (a.get("type") == "island"
                           or (a.get("type") == "game" and a.get("id") in tvos_mod.ISLAND)):
            return "The island is not open to you yet."
    return None


def _living_island_push(isl: dict | None = None, now: datetime | None = None) -> None:
    """The saved island's message (island.tv) to the living room's island.
    One way, on a thread: the P3 may be off, and a press never waits for it.
    A P3 without the island open keeps it for when the island opens.
    A dev run sends nothing: its island is island.dev.json, not the room's."""
    if devmode.faking("tv"):
        return
    def go() -> None:
        from homectl import livingroom_gateway as gw
        gate = gw.Gateway.from_file()
        if gate is None:
            return
        at = now or datetime.now(island_store.LA)
        here = isl or ISLAND_STORE.load() or island_mod.new(int(at.timestamp()), at)
        body = json.dumps({"actions": [{"type": "island", "state": island_mod.tv(here, at)}]}).encode()
        gate.request(gw.PREFIX + "/api/actions", "POST", body)
    threading.Thread(target=go, daemon=True).start()


# The living room's volume is the TV's own since 2026-10-13 (livingtv.py,
# "the volume"). The phone's slider, its plus and minus and its mute pass
# through this machine on their way to the P3. They are answered here, from
# the TV, and the P3 never sees them. A dev run, or a TV that has not
# allowed this machine, keeps the old way: the P3's Windows volume.
LIVING_VOLUME_KEYS = {"volume_up": "up", "volume_down": "down", "mute": "mute"}


def _is_living_volume(a) -> bool:
    return isinstance(a, dict) and (a.get("type") == "volume" or (
        a.get("type") == "key" and a.get("key") in LIVING_VOLUME_KEYS))


def _living_volume(tail: str, method: str, body: bytes | None) -> tuple[int, dict] | None:
    """A living room volume request answered from the TV itself, or None
    for a request that goes on to the P3 as it is. The phone sends the
    presses made in one moment together, so a Mute can ride with an arrow:
    the volume goes to the TV here and the rest goes on to the P3
    (_living_volume_rest). Before (to 2026-10-21) such a press went to the
    P3 whole, and its Mute muted Windows."""
    if tail == "/api/volume" and method == "GET":
        if not livingtv.has_volume():
            return None
        got = livingtv.volume_level()
        return (200 if got["ok"] else 503), got
    if tail != "/api/actions" or method != "POST" or not body:
        return None
    _living_touched()
    try:
        actions = json.loads(body).get("actions")
    except (ValueError, AttributeError):
        return None
    if not isinstance(actions, list):
        return None
    mine = [a for a in actions if _is_living_volume(a)]
    if not mine or not livingtv.has_volume():
        return None
    for a in mine:
        level = a.get("level") if a["type"] == "volume" else 0
        if type(level) not in (int, float) or level != level or not 0 <= level <= 100:
            return 400, {"ok": False, "error": "Set the volume from 0 to 100."}
    out: dict = {"ok": True}
    for a in mine:
        if a["type"] == "volume":
            out = livingtv.volume_set(round(a["level"]))
        else:
            out = livingtv.volume_key(LIVING_VOLUME_KEYS[a["key"]])
        if not out.get("ok"):
            break
    shown = out.get("volume") if out.get("ok") else None
    if isinstance(shown, dict) and shown.get("level") is not None:
        _volume_bar("living", 100 * shown["level"] / max(1, shown.get("max") or 100),
                    bool(shown.get("muted")))
    code = 200 if out.get("ok") or "volume" in out else 503
    rest = [a for a in actions if not _is_living_volume(a)]
    if not rest:
        return code, out
    try:
        return _living_volume_rest(rest, code, out)
    except Exception as e:
        # The volume already went: never let the gateway send the press
        # on whole, Mute and all.
        return 503, {"ok": False, "error": f"The living room did not take that: {e}"}


def _living_volume_rest(rest: list, code: int, out: dict) -> tuple[int, dict]:
    """The presses sent with the volume, on to the P3 after the TV took
    the volume. One answer for both: the P3's, with the TV's level, and
    the TV's error when its part failed."""
    from homectl import livingroom_gateway as gw
    gateway = gw.Gateway.from_file()
    if gateway is None:
        return 503, {"ok": False, "error": "Living-room connection is not configured."}
    sent, data, _mime, _csp = gateway.request(gw.PREFIX + "/api/actions", "POST",
                                              json.dumps({"actions": rest}).encode())
    try:
        there = json.loads(data)
    except ValueError:
        there = None
    if not isinstance(there, dict):
        there = {"ok": sent < 400}
    if sent == 200:
        try:
            _living_after(rest)
        except Exception:
            pass                # never the reason a press goes unanswered
    if "volume" in out:
        there["volume"] = out["volume"]
    if not out.get("ok"):
        there.update(ok=False, error=out.get("error") or "The living room TV did not take the volume.")
    elif out.get("message") and there.get("message") in (None, "", "Sent", "Sent."):
        there["message"] = out["message"]
    return (sent if sent != 200 else code), there


def _living_status_volume(tail: str, data: bytes) -> bytes:
    """The P3's status as the phone gets it: the TV's volume in place of
    Windows', and a slider with a number. Asks the TV nothing: the level
    is the last one read or set, with its age."""
    if tail != "/api/status":
        return data
    try:
        out = json.loads(data)
    except ValueError:
        return data
    if not isinstance(out, dict):
        return data
    # Whether the living room's Movie look is on, so the phone does not
    # offer it again (it is the Mini's, not the P3's).
    out["movie_look"] = _MOVIE_LIVING.status()
    if not livingtv.has_volume():
        return json.dumps(out).encode()
    out.pop("volume", None)
    known = livingtv.volume_known()
    if known:
        out["volume"] = known
    have = [f for f in out.get("features") or [] if isinstance(f, str)]
    out["features"] = have + [f for f in ("volume", "volume_level") if f not in have]
    return json.dumps(out).encode()


def _living_after(actions) -> None:
    """After the P3 took a press: the TV itself (_living_tv_follow), and the
    saved island when the press opened the island."""
    _living_tv_follow(actions)
    if isinstance(actions, (bytes, str)):
        try:
            actions = json.loads(actions).get("actions")
        except (ValueError, AttributeError):
            return
    if any(isinstance(a, dict) and a.get("type") == "game" and a.get("id") in tvos_mod.ISLAND
           for a in actions if isinstance(actions, list)):
        _living_island_push()
    # A screensaver picked on the remote: the room's lights may wear it again
    # (themelights, "the remote is the master"). The idle rule's standby
    # names no scene, so it is not a pick.
    if any(isinstance(a, dict) and ((a.get("type") == "ambient_settings" and a.get("saver"))
                                    or (a.get("type") == "standby" and a.get("scene")))
           for a in actions if isinstance(actions, list)):
        config.theme_picked(config.LIVING_ROOM)
    # Light sync on the living room TV streams to the strip from the P3. A
    # light show streams to the same strip from here, and two streams on one
    # strip flicker. The one he pressed last wins: the show ends.
    if any(isinstance(a, dict) and a.get("type") == "lightsync"
           for a in actions if isinstance(actions, list)):
        threading.Thread(target=wallshow.stop, args=(config.LIVING_ROOM,), daemon=True).start()



def _lightsync_url(body: dict) -> str:
    """The page's address. mode holds one effect; lead (seconds, -1.5 to
    0.5) says how far the strips trail the screen, for tuning by eye."""
    from urllib.parse import urlencode
    body = body or {}
    q = {}
    if body.get("mode"):
        q["mode"] = str(body["mode"])[:20]
    if body.get("lead") is not None:
        lead = float(body["lead"])          # ValueError is a 400
        if not -1.5 <= lead <= 0.5:
            raise ValueError("lead is -1.5 to 0.5 seconds")
        q["lead"] = f"{lead:g}"
    return LIGHTSYNC_PAGE + (f"?{urlencode(q)}" if q else "")


def _strip_frame(body: dict) -> dict:
    """A frame of light sync for the bedroom strip. A light show streams to
    the same strip, and two streams on one strip flicker. The one he pressed
    last wins, as in the living room (_living_after): the show ends."""
    if not strip_mod.SYNC.status()["running"] and wallshow.showing(config.DEFAULT_ROOM):
        wallshow.stop(config.DEFAULT_ROOM)
    return strip_mod.SYNC.frame(body)


def _lightsync_show(body: dict) -> dict:
    """Put light sync on the TV. A person pressed it, so it fills the screen
    the way an app does, and the TV may turn to the Mini."""
    return _tvos_show(_lightsync_url(body))


def _tvos_home() -> dict:
    """Close any app. The launcher is the stage page itself, so home is
    simply no panel, and a person asked, so the TV may turn to the Mini.
    It paints "idle", not _stage_home's card deck: the launcher never draws
    the deck, and building it cost 0.8 s of every Home (audit 2026-10-25)."""
    out = _held_note(stage.show("idle"), _ensure_stage_soon(asked=True))
    held = {k: out[k] for k in ("tv_held", "tv") if k in out}
    return dict(held, ok=True)


def _tvos_launcher(payload: dict) -> dict:
    """An act for the launcher page (tvos/bridge.js): a click or a key,
    which waits for the page's answer."""
    got = _act(payload, timeout=3.0)
    if not got.get("answered", True):
        return {"ok": False, "why": "the TV screen did not answer; is the Jarvis app running?"}
    return got


def _tvos_lift_black() -> None:
    """A press on the bedroom remote after Night: the black frame lifts and
    the panel goes back to the brightness it had, so the press lands on a
    screen Chris can see. On any other screen it does nothing. The
    brightness takes the TV about a second, so it runs off-thread.
    The morning screen lifts the same way, at the press after the alarm
    (homectl/wake.py): the TV is bright already."""
    if wake.lift():
        _stage_home()
        return
    if (stage.state() or {}).get("kind") != "black":
        return
    _stage_home()
    saved = config.mutate_state(lambda state: state.pop("tv_brightness_saved", None))
    if saved is not None:
        threading.Thread(target=firetv.brightness, args=(saved,), daemon=True).start()


# The app Night's black frame closed, and where: reopened at that second when
# a press lifts the black, or a look Chris picks replaces it (fix plan step
# 6, 2026-10-25). On 23 Oct a Night tap closed a video at 0:43, and getting
# back to it took 7 presses and 20 s.
_NIGHT_PLACE: dict = {}


def _night_keeps(src: str) -> None:
    """Remember the place the black frame just closed. The close itself
    saved it in Continue (stage.on_close), so this reads it back."""
    _NIGHT_PLACE.clear()
    app = tvos_mod.app_for(src)
    remote = _tvos()
    url = remote.recent.url_for(app) if app else None
    if url:
        _NIGHT_PLACE.update(t=time.time(), app=app, url=url, seek=remote.recent.seek_for(app),
                            title=(remote.recent.resume().get(app) or {}).get("title") or "")


def _tvos_reopen_after_black() -> dict | None:
    """Lift Night's black frame by opening the app it closed, at its second.
    None when the screen is not black or Night closed nothing."""
    if (stage.state() or {}).get("kind") != "black":
        return None
    place = dict(_NIGHT_PLACE)
    _NIGHT_PLACE.clear()
    if not place or time.time() - place["t"] > tvos_mod.PLACE_MAX_AGE_S:
        return None
    saved = config.mutate_state(lambda state: state.pop("tv_brightness_saved", None))
    if saved is not None:
        threading.Thread(target=firetv.brightness, args=(saved,), daemon=True).start()
    got = _tvos_show(place["url"])
    if place.get("seek") and got.get("ok") is not False:
        _tvos()._seek_when_back(*place["seek"])
    if got.get("ok") is not False and autofull.video_of(place["url"]):
        h = _tvos().hands
        autofull.follow("bedroom", place["url"], lambda: h.media("status"), lambda: h.media("fullscreen"))
    name = tvos_mod.BY_ID[place["app"]]["name"]
    return dict(got, say=f"Back to {place['title'] or name}")


def _tvos_selected() -> dict | None:
    """What the app's page has selected, for an app that moves its own
    highlight with the arrow keys (homectl/tvos.py _wake_highlight):
    {"tag": "a", "text": its words}, {} for nothing, or None when the screen
    did not say. The words tell a "Skip to Main Content" link from a tile."""
    got = _act({"do": "dom", "selector": ":focus"}, timeout=1.5)
    if not got.get("ok"):
        return None
    found = got.get("dom") or []
    if not found:
        return {}
    return {"tag": str(found[0].get("tag") or ""), "text": str(found[0].get("text") or "")[:80]}


# The most a click waits to learn what is under the pointer.
CLICK_NAME_S = 0.4


def _tvos_click_at(x: float, y: float) -> dict:
    """A press of the remote with an app open. The person is pointing, so
    the click goes straight in: no peek first, no quarter-second finger, and
    none of the gates in _panel_click_at. Those exist because the model
    cannot see the screen and must be told what is under the point; he can,
    and a remote that stops to ask whether he meant it is not a remote."""
    if (stage.state() or {}).get("kind") != "panel":
        return {"ok": False, "why": "no app is open"}
    # What is under the pointer, read just before the click, so the phone can
    # say what was hit. In 30 days he pressed Click 220 times on Netflix,
    # Prime and Hulu, often 3 to 15 times in a row with the page the same: a
    # click on a button and a click on nothing looked alike on the phone
    # (audit 2026-12-06). One short read (about 15 ms); a page too slow to
    # say is clicked anyway. A password or card field is never named.
    hit = None
    seen = _act({"do": "peek", "x": x, "y": y}, timeout=CLICK_NAME_S)
    if seen.get("ok") and seen.get("answered", True) and not seen.get("secret"):
        hit = " ".join(str(seen.get("label") or "").split())[:60]
    got = _act({"do": "click_at", "x": x, "y": y, "direct": True}, timeout=3.0)
    if not got.get("answered", True):
        return {"ok": False, "why": "The TV did not answer. Try again."}
    if got.get("ok") is False and "not over the app" in str(got.get("why") or ""):
        return {**got, "why": "The pointer is off the app. Slide it back on."}
    if hit is not None and got.get("ok") is not False:
        got = {**got, "hit": hit}
    return got


def _ultra_grid(raw) -> dict | None:
    """Ultra scroll's grid as the panel carries it: which site, how many
    feeds. Anything else is dropped, so a stray value is a plain panel."""
    if not isinstance(raw, dict) or raw.get("service") not in tvos_mod.ULTRA:
        return None
    count = raw.get("count")
    if type(count) is not int or not 1 <= count <= tvos_mod.ULTRA_MAX:
        return None
    return {"service": raw["service"], "count": count}


def _tvos_ultra(url: str, count: int, service: str) -> dict:
    """Ultra scroll on the bedroom TV: a person pressed it, so it fills the
    screen the way an app does, and a film-length lease keeps it up."""
    out = _stage_show(dict(_tvos_fill_body(), kind="panel", src=url, asked=True, press=True,
                           ultra={"service": service, "count": count}))
    stage.hold()
    return dict(out, ok=True)


def _tvos_ultra_key(way: str, feed: int | None) -> None:
    """Next or previous video on one feed, or on every feed."""
    if ((stage.state() or {}).get("payload") or {}).get("ultra"):
        stage.act({"do": "ultra_key", "way": way, **({"feed": feed} if feed else {})})


def _tvos_ultra_do(verb: str, feed: int | None) -> dict:
    """Like, comments, save or pause on one feed, or on every feed. The app
    runs tvos/feed.js in each and answers with what the page said."""
    if not ((stage.state() or {}).get("payload") or {}).get("ultra"):
        return {"ok": False, "why": "Ultra scroll is not on."}
    return _act({"do": "ultra_do", "verb": verb, **({"feed": feed} if feed else {})}, timeout=4)


def _tvos_panel() -> dict:
    st = stage.state() or {}
    if st.get("kind") != "panel":
        return {"open": False}
    src = (st.get("payload") or {}).get("src", "")
    from urllib.parse import urlparse
    if not _PANEL_TEXT["at"] and not _PANEL_ASKED["at"] and stage.page_seen():
        # A restart forgets the page the app is on (it lives in memory), and
        # the next close would save the address the app first opened. One
        # read, the first time anyone asks after the start.
        _PANEL_ASKED["at"] = time.time()
        stage.act({"do": "read"})
    seen, title, read_at = _PANEL_TEXT.get("url") or "", _PANEL_TEXT.get("title") or "", _PANEL_TEXT["at"]
    # The newest read of the video says the page too (tvos/media.js url),
    # and it follows autoplay and Next, which load no page.
    video = _LAST_VIDEO.get("row") or {}
    if video.get("url") and _LAST_VIDEO["t"] > read_at:
        seen, title, read_at = video["url"], video.get("title") or title, _LAST_VIDEO["t"]
    # The last read may be of the page before this one; only trust its title
    # when it is the same site. The same app counts as the same site: HBO
    # Max opens at www.hbomax.com and moves to play.hbomax.com by itself, so
    # the phone never got its title, and its address stayed the front door.
    # A read from before this app opened is the app before (the phone named
    # the old video for about 5 s after a fresh open).
    app = tvos_mod.app_for(src)
    same = bool(seen) and read_at >= float(st.get("at") or 0) and (
        urlparse(seen).hostname == urlparse(src).hostname
        or (app is not None and tvos_mod.app_for(seen) == app))
    out = {"open": True, "src": src, "url": seen if same else src,
           "title": title if same else "", "opened": st.get("at")}
    # The page behind, only from a read of the page on the screen now. A
    # newer read of the video on another address (autoplay, Next) means
    # the page moved after it, and then nothing is known.
    back = _PANEL_TEXT.get("back")
    if same and back is not None and seen == (_PANEL_TEXT.get("url") or ""):
        out["back"] = dict(back)
    ultra = (st.get("payload") or {}).get("ultra")
    if ultra:
        out["ultra"] = ultra
    return out


def _tvos_pointer(x: float, y: float) -> None:
    """Where the pointer is. State on the stage, so the appliance reads the
    newest position on its next poll and draws it itself (StateFeed and
    DoodleLayer in BurseStage). This used to be a 100 ms timer, then an act
    that ran a drawing script inside the streaming site, three hops later:
    that was the lag, and the dot it drew was never a mouse."""
    stage.point(x, y)


# The remote's wheel on the bedroom TV. The TV app scrolls with real wheel
# events, a little each frame (BurseStage BrowserPanel+Wheel.swift), and reads
# these two numbers from each act, so they change with a push and need no new
# build of the app. WHEEL_SPEED is the most screens in a second: a faster
# scroll outruns what the page can draw and load, and far down YouTube the
# screen went black (2026-10-04). WHEEL_HOLD is the most screens the page may
# still owe, so it stops about a third of a second after the finger does.
WHEEL_SPEED = 4.0
WHEEL_HOLD = 1.5


def _tvos_scroll(to: str, amount: float) -> None:
    if (stage.state() or {}).get("kind") == "panel":
        with _ACT_LOCK:
            stage.act({"do": "scroll", "to": to, "amount": amount, "glide": True,
                       "speed": WHEEL_SPEED, "hold": WHEEL_HOLD})


def _tvos_volume(direction: str) -> dict:
    # Answered at once and sent in the background: a key costs this TV about
    # a second, and the remote's other presses must not wait behind it.
    try:
        return firetv.volume_soon(direction)
    except Exception as e:
        return {"ok": False, "why": f"the TV did not take the volume: {e}"}


def _tvos_volume_set(level: int) -> dict:
    # The phone's slider. Answered at once like a key; the newest level wins.
    try:
        return firetv.volume_set_soon(level)
    except Exception as e:
        return {"ok": False, "why": f"the TV did not take the volume: {e}"}


def _tvos_volume_read() -> dict:
    """GET /tvos/api/volume: the TV asked for its volume now, for the moment
    the slider opens. The status carries the last answer in between."""
    return firetv.volume_level()


# The bedroom's lights, in the shape the shared pages already read for the
# living room (livingroom/bridge/lights_bridge.py is the model). Every call is
# clamped to the bedroom: `room` is fixed here and `strict` keeps "all" from
# meaning the apartment.

def _tvos_lights() -> dict:
    return {"ok": True, "scene": scenes.current(config.DEFAULT_ROOM),
            "lights": [tvos_mod.light_row(l)
                       for l in lights.snapshot(room=config.DEFAULT_ROOM)]}


def _tvos_looks() -> dict:
    return {"ok": True, "looks": scenes.list_scenes(config.DEFAULT_ROOM)}


def _tvos_light_set(body: dict) -> dict:
    names = {l["name"] for l in lights.inventory(room=config.DEFAULT_ROOM)}
    patch = tvos_mod.validate_light(body, names)
    name = patch.pop("name")
    got = lights.set_light(name, room=config.DEFAULT_ROOM, strict=True, **patch)
    if not got.get("ok"):
        # Some lights may have moved; say so rather than claim the room.
        return {"ok": False, "error": "A light did not take that. The list shows what the room did."}
    return {"ok": True, "message": tvos_mod.light_message(dict(patch, name=name))}


def _tvos_look(body: dict) -> dict:
    name = tvos_mod.validate_look(body)
    got = scenes.apply_scene(name, room=config.DEFAULT_ROOM)
    if not got.get("ok"):
        return {"ok": False, "error": "A light did not take the look. The list shows what the room did."}
    return {"ok": True, "message": f"{got.get('label') or 'Look'} is on."}


def _tvos_weather() -> dict:
    """Now, for the home screen's weather card: the room's own forecast.
    `days` is today and the six days after it, `hours` the next twelve, for
    the screensaver's forecast panel and a theme's own forecast
    (tvos/standby.js). Chris, 2026-10-31: "a bigger expanded forecast"."""
    got = weather.forecast(7)
    if not got.get("now"):
        return {"ok": False, "error": got.get("why") or "no forecast"}
    days = [{k: d.get(k) for k in ("date", "high", "low", "sky", "rain")}
            for d in (got.get("days") or [])[:7] if isinstance(d, dict)]
    hours = [{k: h.get(k) for k in ("at", "temp", "sky", "rain")}
             for h in (got.get("hours") or [])[:12] if isinstance(h, dict)]
    today = days[0] if days else {}
    return {"ok": True, "temp": got["now"].get("temp"), "sky": got["now"].get("sky"),
            "wind": got["now"].get("wind"), "high": today.get("high"), "low": today.get("low"),
            "days": days, "hours": hours}


# How many real stories the screensaver turns through.
STANDBY_STORIES = 16


def _tvos_headlines() -> dict:
    """The screensaver's stories, real ones with two Onion stories among
    them (a gag Chris asked for). The living room asks through its bridge,
    the bedroom through _tvos_standby."""
    try:
        try:
            joke = dashboard.onion()
        except Exception:
            joke = []
        # A long rotation, one story at a time (Chris, 2026-10-12: "I want
        # just more news in the rotation"): sixteen real stories and three
        # jokes, about six minutes for the whole round.
        return {"ok": True, "headlines": tvos_mod.standby_headlines(
            dashboard.news(keep=dashboard.NEWS_POOL).get("items"), joke, hosts=PHOTO_HOSTS,
            count=STANDBY_STORIES, jokes=3)}
    except Exception as e:
        print(f"tvos headlines: {e}", file=sys.stderr)
        return {"ok": True, "headlines": []}


def _tvos_standby() -> dict:
    """What the bedroom's screensaver shows besides the clock and the
    weather: the wallpaper pool (or the phone's pick from it, with `pick`
    for standby.js), what Spotify is playing, the headlines.
    Each part fails on its own, and the screensaver draws what came back."""
    out = {"ok": True, "photos": [], "music": None, "headlines": []}
    try:
        pool = json.loads((config.APP_DIR / "var" / "wallpapers.json").read_text()).get("pool", [])
        out["photos"] = tvos_mod.standby_photos(pool)
    except Exception:
        pass
    # Once the phone picks a bedroom wallpaper, the photo scene follows it:
    # that picture held up, or its collection in the phone's order.
    try:
        follow = wallpapers.screensaver(config.DEFAULT_ROOM)
    except Exception:
        follow = None
    if follow:
        out.update(follow)
    # The layouts the phone chose for themes made from a picture.
    try:
        out["layouts"] = wallpapers.layouts()
    except Exception:
        pass
    # The favourite and deleted themes: Left and Right follow them.
    try:
        out["themePrefs"] = wallpapers.theme_prefs()
    except Exception:
        pass
    try:
        out["music"] = tvos_mod.standby_music(spotify.current(), time.time())
    except Exception:
        pass
    out["headlines"] = _tvos_headlines()["headlines"]
    # The lines for the screensaver's "For you" panel (homectl/suggest.py).
    # What is kept comes back at once; the next read runs behind it.
    try:
        out["suggestions"] = _tvos_suggestions()["suggestions"]
    except Exception:
        pass
    return out


def _tvos_suggestions(fresh: bool = False) -> dict:
    """What Jarvis would tell Chris unasked. `fresh` waits for the model
    (up to a few minutes), for a look at what it writes."""
    if fresh:
        return suggest.refresh(force=True)
    return suggest.current(watching=_tvos_standby_now()["on"])


# Whether the bedroom's screensaver is up. Only the TV page knows (the
# launcher starts it after five idle minutes, or when asked), so tvos/os.js
# says so when it comes up and goes away, and once a minute while it shows.
# A report older than three minutes is a page that stopped talking.
_TVOS_STANDBY = {"on": False, "view": None, "at": 0.0}
STANDBY_FRESH_S = 180


def _tvos_standby_state(body: dict) -> dict:
    body = body or {}
    view, under = body.get("view"), body.get("under")
    if not isinstance(view, str) or not re.fullmatch(r"[a-z0-9-]{1,60}", view):
        view = None
    if not isinstance(under, str) or not re.fullmatch(r"[a-z0-9-]{1,60}", under):
        under = None
    _TVOS_STANDBY.update(on=bool(body.get("on")), view=view, under=under, at=time.time())
    if "fault" in body:
        row = _theme_fault(config.DEFAULT_ROOM, body.get("fault"))
        if row and not devmode.ACTIVE:
            _stage_restart_for(row)
    # The bedroom's lights wear the theme on the screen (homectl/themelights.py).
    # Off the request's thread: a show takes a moment to start.
    threading.Thread(target=_theme_lights, args=(bool(body.get("on")), view), daemon=True,
                     name="theme-lights").start()
    return {"ok": True}


# A theme that stopped drawing on the bedroom TV (tvos/standby.js, the
# watchdog, reloads it or puts the flow of light in its place). Chris,
# 2026-11-03: "sometimes the screen in the background is just black". Each
# fault is one row here, so the next black screen can be read, not guessed.
THEME_FAULTS_FILE = config.APP_DIR / "var" / (
    "theme_faults.dev.jsonl" if devmode.ACTIVE else "theme_faults.jsonl")
THEME_FAULT_WHY = ("silent", "lost", "error", "frozen", "blank", "picture")
THEME_FAULTS_MAX_BYTES = 1024 * 1024


def _theme_fault(room: str, fault) -> dict | None:
    """Write one row for a fault the TV page sent, and hand it back. A fault
    that is not in the watchdog's own words is dropped (None). Only numbers,
    a closed list of words and the first line of the theme's error get in."""
    if not isinstance(fault, dict):
        return None
    theme, why, did = fault.get("theme"), fault.get("why"), fault.get("did")
    if not isinstance(theme, str) or not re.fullmatch(r"\d\d-[a-z0-9-]{1,57}", theme):
        return None
    if why not in THEME_FAULT_WHY or did not in ("reload", "fallback"):
        return None
    beat = fault.get("beat") if isinstance(fault.get("beat"), dict) else {}

    def number(v):
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and -1e12 < v < 1e12
        return max(0, min(int(v), 1_000_000)) if ok else None

    error = beat.get("error") if isinstance(beat.get("error"), str) else ""
    row = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "room": room,
           "theme": theme, "why": why, "did": did, "faults": number(fault.get("faults")),
           "under": bool(fault.get("under")), "frames": number(beat.get("frames")),
           "lost": number(beat.get("lost")), "losses": number(beat.get("losses")),
           "blank": beat.get("blank") if isinstance(beat.get("blank"), bool) else None,
           "pic": number(beat.get("pic")), "error": re.sub(r"[\x00-\x1f\x7f]", " ", error)[:200]}
    try:
        THEME_FAULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        # The file keeps its last megabyte or so: the one before is .1.
        if THEME_FAULTS_FILE.exists() and THEME_FAULTS_FILE.stat().st_size > THEME_FAULTS_MAX_BYTES:
            THEME_FAULTS_FILE.replace(THEME_FAULTS_FILE.with_name(THEME_FAULTS_FILE.name + ".1"))
        with THEME_FAULTS_FILE.open("a") as f:
            f.write(json.dumps(row) + "\n")
    except OSError as e:
        print(f"theme fault: {e}", file=sys.stderr)
    return row


# The bedroom TV app's graphics can go bad for good: on 2026-12-10 a theme
# lost its WebGL picture, and every WebGL picture made after that was lost
# from the start, for 21 hours, until the TV app was restarted. The page
# cannot mend that. So when a theme whose picture is lost has been reloaded
# and is lost again (the watchdog's "fallback") with the screensaver showing,
# the Mini restarts the TV app. Only then: nobody is watching an app, and
# the screensaver comes back by itself. At most once in six hours, so a
# theme that is itself broken cannot restart the TV again and again.
STAGE_AGENT = "com.chris.burse-stage"
STAGE_RESTART_GAP_S = 6 * 3600
STAGE_RESTART_FILE = config.APP_DIR / "var" / "stage_restart.json"


def _stage_restart_for(row: dict, run=subprocess.run, now=time.time) -> bool:
    """Restart the bedroom TV app for a lost picture that a reload did not
    bring back. True when the restart was asked for."""
    if (row.get("room") != config.DEFAULT_ROOM or row.get("why") != "lost"
            or row.get("did") != "fallback" or row.get("under")):
        return False
    try:
        last = float(json.loads(STAGE_RESTART_FILE.read_text()).get("at", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0.0
    if now() - last < STAGE_RESTART_GAP_S:
        return False
    try:
        STAGE_RESTART_FILE.parent.mkdir(parents=True, exist_ok=True)
        STAGE_RESTART_FILE.write_text(json.dumps({"at": now(), "theme": row.get("theme")}))
    except OSError as e:
        # No record means no limit, so no restart.
        print(f"stage restart: {e}", file=sys.stderr)
        return False
    print(f"stage restart: {row.get('theme')} lost its picture twice; restarting the TV app", file=sys.stderr)
    try:
        out = run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{STAGE_AGENT}"],
                  capture_output=True, text=True, timeout=20)
        ok = out.returncode == 0
        if not ok:
            print(f"stage restart: launchctl said {out.returncode}: {(out.stderr or '').strip()[:200]}", file=sys.stderr)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"stage restart: {e}", file=sys.stderr)
        ok = False
    try:
        with THEME_FAULTS_FILE.open("a") as f:
            f.write(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"),
                                "room": row.get("room"), "theme": row.get("theme"), "why": "lost",
                                "did": "restart" if ok else "restart-failed"}) + "\n")
    except OSError:
        pass
    return ok


def _tvos_standby_strip(body: dict) -> dict:
    """The bedroom screensaver's own picture where each piece of the strip
    sits, many times a second, while it shows a theme. The theme's show puts
    it on the strip (wallshow.screen_frame). `take` False: no theme's show
    plays, and the page stops sending."""
    return wallshow.screen_frame(config.DEFAULT_ROOM, (body or {}).get("strips"))


def _living_standby_state(body: dict) -> dict:
    """The living room PC says what its screensaver shows, through the
    lights bridge (livingroom/bridge/lights_bridge.py, "standby"). Its lamps
    wear the theme as the bedroom's do. `strip`: the PC drives the strip
    from its own screen, so the theme's show leaves it out. The answer says
    whether the room follows the theme now, so the PC knows to start."""
    body = body or {}
    view = body.get("view")
    if not isinstance(view, str) or not re.fullmatch(r"[a-z0-9-]{1,60}", view):
        view = None
    on, screen_strip = bool(body.get("on")), bool(body.get("strip"))
    try:
        got = themelights.follow(config.LIVING_ROOM, on, view, screen_strip=screen_strip)
    except Exception as e:
        print(f"theme lights (living room): {e}", file=sys.stderr)
        got = {"following": None}
    _new_year_sound(on, view)
    following = got.get("following")
    return {"ok": True, "following": following, "strip": bool(following and screen_strip)}


_NEW_YEAR_SOUND = {"view": None}


def _new_year_p3() -> dict | None:
    """What the living room PC shows, whole. Not a press."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return None
    status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/status", "GET", None)
    return json.loads(data or b"{}") if status == 200 else None


def _new_year_show() -> dict:
    """The countdown on the living room PC, over whatever is there, and
    kept as its screensaver."""
    _living_actions([{"type": "ambient_settings", "saver": newyear.ID}], via="new year")
    got = _living_actions([{"type": "standby", "scene": newyear.ID}], via="new year")
    config.theme_picked(config.LIVING_ROOM)
    return got


def _new_year_lamps() -> list[str]:
    """The lamp bulbs that do not play the countdown's own programs."""
    got = wallshow.status(config.LIVING_ROOM)
    want = {b["name"] for b in wallshow.cast(config.LIVING_ROOM) if b.get("matter")}
    ours = got.get("running") and got.get("show") == wallshow.THEME_PREFIX + newyear.ID
    return sorted(want - set(got.get("program") or ())) if ours else ["the show is not on"]


def _new_year_relink() -> dict:
    """The countdown's light show from the start, which links every lamp."""
    wallshow.stop(config.LIVING_ROOM)
    config.theme_picked(config.LIVING_ROOM)
    return _living_standby_state({"on": True, "view": newyear.ID, "strip": True})


def _new_year_first() -> dict:
    """The living room's lights are the countdown's: a show of his ends,
    and a light set by hand since the pick no longer holds the room."""
    playing = wallshow.playing(config.LIVING_ROOM)
    if playing and not playing.startswith(wallshow.THEME_PREFIX):
        wallshow.stop(config.LIVING_ROOM)
    config.theme_picked(config.LIVING_ROOM)
    return {"ok": True, "ended": playing}


def _new_year_sound(on: bool, view: str | None) -> None:
    """Chrome on the living room PC keeps a page silent until somebody has
    pressed something in it, and a theme picked on the phone is no press. An
    effect is sent as one (livingroom/browser.mjs fx), so when the New Year
    countdown comes on, the volume bar is shown once. After it the
    countdown can be heard. The bar says what the TV said last."""
    view = view if on and newyear.covers(view) else None
    if view == newyear.ID:
        # And once more in the last minutes: the page may have loaded anew
        # since, and a page that loads anew is silent again.
        now = time.time()
        view += " near" if -150 <= now - newyear.midnight(now) < 0 else ""
    if view == _NEW_YEAR_SOUND["view"]:
        return
    _NEW_YEAR_SOUND["view"] = view
    if view is None:
        return

    def press() -> None:
        try:
            got = livingtv.volume_level()
            level = got.get("level")
            if not isinstance(level, (int, float)):
                level = (livingtv.volume_known() or {}).get("level") or 0
            out = _fx_living(fx_mod.volume(level, bool(got.get("muted"))))
            print(f"new year sound (living room): {out}", file=sys.stderr)
            if not out.get("ok"):
                _NEW_YEAR_SOUND["view"] = None      # the TV says it again within a minute
        except Exception as e:
            _NEW_YEAR_SOUND["view"] = None
            print(f"new year sound (living room): {e}", file=sys.stderr)
    threading.Thread(target=press, daemon=True, name="new-year-sound").start()


def _theme_lights(on: bool, view: str | None) -> None:
    try:
        themelights.follow(config.DEFAULT_ROOM, on, view)
    except Exception as e:
        print(f"theme lights: {e}", file=sys.stderr)


def _tvos_standby_now() -> dict:
    s = _TVOS_STANDBY
    on = bool(s["on"]) and time.time() - s["at"] < STANDBY_FRESH_S
    return {"on": on, "view": s["view"] if on else None, "under": s.get("under")}


def _tvos_shot() -> tuple[bytes | None, str]:
    """A still of the app on the bedroom TV, for the phone's picture: tap
    on it and the TV clicks there. One photograph per ask, never a stream
    (a screen capture made this TV lag once), and it never touches the
    pilot's own photograph at /stage/panel-shot."""
    if _no_panel():
        return None, "Open an app first. The picture is for an app's menus."
    got = _act({"do": "shot", "width": 960}, timeout=10)
    if not got.get("ok") or not got.get("jpeg"):
        why = str(got.get("why") or "no picture came back")
        return None, why[:1].upper() + why[1:] + "."
    return got["jpeg"], ""


# What was pressed and what each TV showed (homectl/activity.py). The
# bedroom's presses reach it inside tvos.Remote. The living room's pass
# through this machine on their way to the P3, and _living_watch reads them
# there.
_ACTIVITY = activity_mod.Recorder()


def _bedroom_tv_awake() -> bool | None:
    seen = TVWATCH["bedroom"].seen()
    return seen.get("awake") if seen.get("reachable") else None


# The Movie look the phone offers when a film plays (homectl/movielook.py).
_MOVIE = movielook.MovieLook(
    presets, lights, read_media=_tvos_place_now, tv_awake=_bedroom_tv_awake,
    app_open=lambda: (stage.state() or {}).get("kind") == "panel",
    note=lambda kind, **more: _ACTIVITY.note(kind, room="bedroom", **more),
    showing=lambda: wallshow.showing(config.DEFAULT_ROOM))


def _movie_look(b: dict, movie=None) -> dict:
    """POST /tvos/api/movie-look {answer: "yes" | "no"}: the phone's answer
    to "Movie look?". {action: "off"} puts the room back now. The living
    room's comes to /living-movie-look."""
    movie = movie or _MOVIE
    if (b or {}).get("action") == "off":
        return movie.end("he asked")
    return movie.answer((b or {}).get("answer") == "yes")


# The living room's Movie look (Chris, 2026-12-18). Its TV is read through the
# P3, the same two reads the phone makes. Only while the look is on, every 20
# seconds, to know when the video is over.
def _living_read(path: str, body: dict | None = None) -> dict | None:
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return None
    raw = json.dumps(body).encode() if body is not None else None
    code, data, _mime, _csp = gate.request(gw.PREFIX + path, "POST" if raw else "GET", raw)
    if code != 200:
        return None
    try:
        out = json.loads(data)
    except ValueError:
        return None
    return out if isinstance(out, dict) else None


def _living_app_open() -> bool:
    """An app is open on the living room TV, as the phone decides it
    (web/remote.js appOpen). A P3 that does not answer is not a closed app:
    the look stays until the TV goes off."""
    x = _living_read("/api/status")
    if x is None:
        return True
    if not x.get("connected") or x.get("ultra") or x.get("game") or (x.get("ambient") or {}).get("sleeping"):
        return False
    return bool(x.get("app")) or (x.get("title") or "Home") != "Home"


def _living_tv_awake() -> bool | None:
    seen = TVWATCH["living"].seen()
    return seen.get("awake") if seen.get("reachable") else None


_MOVIE_LIVING = movielook.MovieLook(
    presets, lights, read_media=lambda: _living_media(), tv_awake=_living_tv_awake,
    app_open=_living_app_open, room=config.LIVING_ROOM, look="living_room_movie",
    tv_name="living room TV",
    note=lambda kind, **more: _ACTIVITY.note(kind, room="living", **more),
    showing=lambda: wallshow.showing(config.LIVING_ROOM))


def _ps5_on() -> bool:
    """The PS5 is on. A second ask when the first finds no PS5, so one lost
    packet does not end its Game look."""
    got = livingidle.ps5_state()
    if got is None:
        got = livingidle.ps5_state()
    return got == "on"


# The living room's Game look while the PS5 is on (homectl/ps5look.py,
# Chris 2026-12-18). Put on by itself when the PS5 wakes; the lights from
# before come back when it rests.
_PS5_LOOK = movielook.MovieLook(
    presets, lights, read_media=lambda: None, tv_awake=_living_tv_awake,
    app_open=_ps5_on, room=config.LIVING_ROOM, look=ps5look.LOOK, tv_name="PS5",
    note=lambda kind, **more: _ACTIVITY.note(kind, room="living", via="ps5", **more),
    showing=lambda: wallshow.showing(config.LIVING_ROOM))


# When a person last pressed anything for the living room, for its idle rule
# (homectl/livingidle.py). The rule's own press does not count.
_LIVING_PRESS: dict = {"at": 0.0}


def _living_touched(via: str = "") -> None:
    if via != "idle":
        _LIVING_PRESS["at"] = time.time()


def _living_watch(tail: str, body: bytes | None, via: str = "web"):
    """The living room's half of the record of presses. Call it before a
    request goes to the P3. It answers a function for the P3's answer
    (status, data), or None for a request that is not kept. Never raises: the
    record must not cost a press."""
    def read(data) -> dict:
        try:
            out = json.loads(data or b"{}")
        except ValueError:
            out = {}
        return out if isinstance(out, dict) else {}
    try:
        if tail == "/api/status":
            return lambda status, data: _ACTIVITY.saw(
                "living", status=read(data) if status == 200 else {"connected": False})
        if tail == "/api/actions":
            _living_touched(via)
            acts = read(body).get("actions")
            press = _ACTIVITY.press("living", acts, via)
            opened = [a.get("url") for a in acts or [] if isinstance(a, dict) and a.get("type") == "open"]
            launched_yt = any(isinstance(a, dict) and a.get("type") == "launch" and a.get("service") == "youtube"
                              for a in acts or [])
            if opened or launched_yt:
                def done(status, data):
                    ans = read(data)
                    press.done(dict(ans, ok=False) if status >= 400 else ans)
                    # A YouTube video goes full screen once it plays
                    # (homectl/autofull.py), as in the bedroom.
                    if status < 400 and ans.get("ok") is not False:
                        target = str(opened[-1] or "") if opened else str(
                            ans.get("url") or (ans.get("media") or {}).get("url") or "")
                        if autofull.video_of(target):
                            autofull.follow("living", target, _living_media, _living_full)
                return done
        elif tail == "/api/command":
            # "Ask Jarvis" in words. The words are typed text and stay out.
            _living_touched(via)
            press = _ACTIVITY.press("living", via="words", names=["words"])
        else:
            return None
        return lambda status, data: press.done(
            dict(read(data), ok=False) if status >= 400 else read(data))
    except Exception:
        return None


def _room_tv_off(room: str, press: bool = False) -> dict:
    """One room's TV off: "bedroom" or "living". `press` when a person's tap
    asked for it, so the record of presses has it."""
    if room == "living":
        # wait: the caller acts on how it ended, so "on its way" is no answer.
        return (_living_tv_press if press else _living_tv_action)({"action": "off", "wait": True})
    if press:
        p = _ACTIVITY.press("bedroom", via="web", names=["tv:off"])
        got = _tv_action({"action": "off"})
        p.done(got)
        return got
    return _tv_action({"action": "off"})


def _room_lights_off(where: str) -> dict:
    """Every light in one room off ("bedroom" or "living room"). A light show
    there ends first, or it paints the bulbs again. The lamp plug stays on
    (lights.feeds_lamps), as with the phone's All off."""
    try:
        wallshow.stop(where)
    except Exception:
        pass
    return lights.set_light("all", on=False, room=where, strict=True, fade_s=fade.OFF_S)


def _routine_room(row: dict) -> str:
    return config.LIVING_ROOM if row["room"] == "living" else "bedroom"


# What a timed light does (homectl/routines.py), each through the function
# the phone's own press calls. Lights only: nothing here touches a TV.
_ROUTINE_DOERS = {
    "look": lambda row: scenes.apply_scene(row["name_of"], room=_routine_room(row), tv=False),
    "lamp_theme": lambda row: lampthemes.apply(row["name_of"]),
    "show": lambda row: _routine_show(row),
    "off": lambda row: _room_lights_off(_routine_room(row)),
}


def _routine_show(row: dict) -> dict:
    """A timed show starts, or at its end (FT-04, `stop`) stops, through the
    phone's own POST /wallshow. The stop ends only the show this row
    started: one Chris picked himself since then plays on."""
    if not row.get("stop"):
        body = {"show": row["name_of"], "room": row["room"]}
        end = routines.ends_at(row, datetime.now().astimezone().date())
        if end is not None:
            # Play to the row's end, a minute past it so the end above is
            # what stops it: left alone, a show stops at its own 2 hours
            # (wallshow.DEFAULT_MIN) and a 19:00 to 23:00 show ended at 21:00.
            left = (end.timestamp() - time.time()) / 60 + 1
            body["minutes"] = round(min(wallshow.MAX_MIN, max(1.0, left)), 1)
        return _wallshow(body)
    now = _wallshow_status(row["room"])
    try:
        mine = wallshow.pick(row["name_of"])      # "Aurora" and "aurora" are one show
    except ValueError:
        mine = row["name_of"]
    if not now.get("running") or now.get("show") != mine:
        return {"ok": True, "stopped": False, "why": "another show, or none"}
    return _wallshow({"action": "stop", "room": row["room"]})


def _all_off(b: dict | None = None) -> dict:
    """The master switch on the phone's power sheet (Chris, 2026-12-02):
    `room` "bedroom" or "living" for that room's TV and lights, or none for
    both rooms."""
    room = (b or {}).get("room") if isinstance(b, dict) else None
    rooms = (room,) if room in leavehome.ROOMS else leavehome.ROOMS
    return leavehome.everything_off(tv_off=lambda r: _room_tv_off(r, press=True),
                                    lights_off=_room_lights_off, rooms=rooms)


def _living_tv_press(b: dict | None) -> dict:
    """A press on the living room TV itself (power, input, sleep), kept in
    the record of presses like the bedroom's. The phone's own looks at the
    TV are not presses."""
    b = b if isinstance(b, dict) else {}
    action = str(b.get("action") or "status").lower()
    names = {"on": ["tv:on"], "off": ["tv:off"], "pair": ["tv:pair"],
             "input": ["tv:input"]}.get(action)
    if action == "sleep" and type(b.get("minutes")) is int and 0 <= b["minutes"] <= 1440:
        names = [f"sleep:{b['minutes']}"]
    press = _ACTIVITY.press("living", via="web", names=names) if names else None
    # An Off or input that answers early writes its row when the TV is done,
    # with the TV's own word and time, as it did when the press waited.
    once = threading.Lock()

    def finish(answer: dict) -> None:
        if press and once.acquire(blocking=False):    # one row per press
            press.done(answer)
    out = _living_tv_action(b, on_end=finish)
    if not out.pop("_ends_later", False):
        finish(out)
    return out


def _living_actions(actions: list, via: str = "scene") -> dict:
    """Actions for the living room TV, sent the way the phone sends them:
    through the gateway to the P3, under its own key. `via` is who asked,
    for the record of presses."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return {"ok": False, "error": "The living room connection is not set up."}
    body = json.dumps({"actions": actions}).encode()
    seen = _living_watch("/api/actions", body, via=via)
    status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/actions", "POST", body)
    if seen:
        seen(status, data)
    try:
        out = json.loads(data or b"{}")
    except ValueError:
        out = {}
    if status != 200 or out.get("ok") is False:
        return {"ok": False, "error": out.get("error") or "The living room TV did not answer."}
    _living_tv_follow(actions)
    return out


def _living_full() -> dict:
    """Full screen on the living room PC's video, sent the way the phone
    sends it. Not a press of his, so not in the record of presses."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return {"ok": False}
    body = json.dumps({"actions": [{"type": "media", "verb": "fullscreen"}]}).encode()
    status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/actions", "POST", body)
    try:
        return json.loads(data or b"{}") if status == 200 else {"ok": False}
    except ValueError:
        return {"ok": False}


def _living_p3() -> dict | None:
    """What the living room PC shows, for its idle rule: None when it did
    not answer. Not a press, so not in the record of presses."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return None
    status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/status", "GET", None)
    if status != 200:
        return {"connected": False}
    try:
        s = json.loads(data or b"{}")
    except ValueError:
        return {"connected": False}
    return {"connected": bool(s.get("connected")), "sleeping": bool((s.get("ambient") or {}).get("sleeping")),
            "app": s.get("app"), "game": s.get("game"), "ultra": s.get("ultra"), "title": s.get("title")}


def _living_media() -> dict | None:
    """The video on the living room PC, read the way the phone reads it:
    it never wakes the screen. None when there is none."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return None
    body = json.dumps({"actions": [{"type": "media", "verb": "status"}]}).encode()
    status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/actions", "POST", body)
    if status != 200:
        return None
    try:
        return json.loads(data or b"{}").get("media")
    except (ValueError, AttributeError):
        return None


def _kept_standby(ambient: dict | None, chosen: dict | None) -> dict:
    """The standby action for the screensaver the living room was given.

    A standby with no scene is "auto" on the P3 (livingroom/browser.mjs),
    which rotates its scenes and opens on Smiski. The idle rule sent that
    16 times from 2026-11-04 to 12-02, and each time the TV dropped the
    theme Chris picked (12-02: "I specifically chose a theme for the living
    room"). So it names the pick, as the phone's own hold for night does:
    the TV's own word for it first, then the pick this machine keeps."""
    a = ambient if isinstance(ambient, dict) else {}
    scene, photo = a.get("saver"), a.get("saverWallpaper")
    if not isinstance(scene, str) or not scene:
        scene = (chosen or {}).get("saver") if isinstance(chosen, dict) else None
        photo = None
    out = {"type": "standby"}
    # Nothing known here: a bare standby, which the P3 page shows as its
    # own kept pick. Never "auto", which starts on Smiski.
    if isinstance(scene, str) and scene:
        out["scene"] = scene
    if isinstance(photo, str) and re.fullmatch(r"[a-f0-9]{16}", photo):
        out["wallpaper"] = photo
    return out


def _living_kept_standby() -> dict:
    """_kept_standby, read now from the P3 and this machine."""
    ambient = None
    try:
        from homectl import livingroom_gateway as gw
        gate = gw.Gateway.from_file()
        if gate is not None:
            status, data, _mime, _csp = gate.request(gw.PREFIX + "/api/status", "GET", None)
            if status == 200:
                ambient = (json.loads(data or b"{}") or {}).get("ambient")
    except Exception:
        ambient = None
    try:
        chosen = wallpapers.chosen().get(config.LIVING_ROOM)
    except Exception:
        chosen = None
    return _kept_standby(ambient, chosen)


def _living_idle_start() -> None:
    if config.ENV.get("JARVIS_PROFILE") == "dev" or not livingtv.paired():
        return
    livingidle.start(
        seen=lambda: TVWATCH["living"].seen(),
        read_tv=livingtv.use_read,
        read_p3=_living_p3,
        read_media=_living_media,
        ps5=livingidle.ps5_state,
        standby=lambda: _living_actions([_living_kept_standby()], via="idle"),
        to_pc=lambda: _living_tv_switch_watched("pc"),
        phone_press=lambda: _LIVING_PRESS["at"])
    ps5look.start(look=_PS5_LOOK, ps5=livingidle.ps5_state,
                  showing=lambda: wallshow.showing(config.LIVING_ROOM),
                  note=lambda kind, **more: _ACTIVITY.note(kind, room="living", **more))


def _bedroom_hold_start() -> None:
    """The bedroom TV goes back to Jarvis when it is left lit on Amazon's
    own Home (homectl/bedroomhold.py). Chris asked for it, 2026-11-04."""
    if config.ENV.get("JARVIS_PROFILE") == "dev":
        return

    def to_jarvis() -> dict:
        _tv_acted()
        with TVWATCH["bedroom"].acting("on"):
            return _bedroom_wake()
    bedroomhold.start(
        seen=lambda: TVWATCH["bedroom"].seen(),
        read_tv=firetv.use_read,
        to_jarvis=to_jarvis,
        moved_at=lambda: _TV_ACT_AT)


def _living_tv_switch_watched(to: str) -> dict:
    """The idle rule's input change, shown on every phone as it lands."""
    with TVWATCH["living"].acting("input", to):
        return livingtv.switch(to)


def _remote_scene_run(body: dict) -> dict:
    """One scene, done the way the phone's own buttons do each part: the
    look (on its own thread, since bulbs can take seconds), then the app,
    then the sleep timer. A part that fails is named; the rest still run."""
    scene = remote_scenes.find((body or {}).get("id"))
    room, trouble = scene["room"], []

    def look() -> None:
        try:
            got = presets.apply(scene["look"], room=remote_scenes.ROOMS[room])
            if isinstance(got, dict) and got.get("ok") is False:
                trouble.append("a light did not take the look")
        except Exception as e:
            trouble.append(f"the look did not go on ({e})")

    lights_thread = None
    if scene.get("look"):
        lights_thread = threading.Thread(target=look, daemon=True)
        lights_thread.start()
    if scene.get("app"):
        act = {"type": "launch", "service": scene["app"]}
        if scene.get("resume"):
            act["resume"] = True
        try:
            got = (_tvos().run_all([act], via="scene") if room == "bedroom"
                   else _living_actions([act]))
        except Exception as e:
            got = {"ok": False, "error": str(e)}
        if got.get("ok") is False:
            trouble.append(got.get("error") or "the app did not open")
    if scene.get("sleep") and room == "bedroom":
        got = _tvos().run_all([{"type": "sleep", "minutes": scene["sleep"]}], via="scene")
        if got.get("ok") is False:
            trouble.append(got.get("error") or "the sleep timer did not start")
    if lights_thread:
        lights_thread.join(timeout=10)
    if trouble:
        return {"ok": False, "error": scene["name"] + ": " + "; ".join(trouble) + "."}
    return {"ok": True, "message": scene["name"] + " is on", "room": room}


def _remote_boot(only: str | None = None) -> str:
    """What the remote needs before its first request, baked into the page:
    the apps (no address, only how each tile looks), the bedroom's status,
    and the scenes. It saves a round trip through the public door, which is
    the slow part of every press (100 to 260 ms).

    `only` is the one room a guest's page is fixed to ("living"). That page
    gets its own room's scenes and nothing about the bedroom."""
    apps = [{k: a[k] for k in ("id", "name", "group", "color", "ink") if k in a}
            | {"search": bool(a.get("search"))}
            | ({"arrows": True} if a.get("arrows") else {})
            | ({"keys": True} if a.get("keys") else {})
            | ({"feed": True} if a.get("feed") else {})
            | ({"feed_in": a["feed_in"]} if a.get("feed_in") else {})
            | ({"rooms": a["rooms"]} if a.get("rooms") else {}) for a in tvos_mod.APPS]
    boot = {"apps": apps, "groups": tvos_mod.GROUPS, "scenes": remote_scenes.load()}
    # Each room's screensaver pick, so the phone's first picture is the
    # room's theme and not a guess (Chris, 2026-11-06: the phone showed
    # Smiski while the TV showed Pinwheel, for the seconds the page took
    # to ask /wallpapers through the public door).
    try:
        rooms = wallpapers.chosen()
        boot["rooms"] = ({k: v for k, v in rooms.items() if k == config.LIVING_ROOM}
                         if only else rooms)
    except Exception:
        pass
    if only:
        boot["scenes"] = [r for r in boot["scenes"] if r["room"] == only]
    else:
        try:
            boot["bedroom"] = _tvos().status()
        except Exception:
            pass
    # In a <script> block: no "</" may close it early.
    return json.dumps(boot, separators=(",", ":")).replace("<", "\\u003c")


def _rtc_run_living(room: str, actions: list) -> tuple[int, dict]:
    """The Wi-Fi line of a guest confined to the living room: a press for any
    other room is refused, whatever the page on the other end sent."""
    if room != REMOTE_KEY[config.LIVING_ROOM]:
        return 403, {"ok": False, "error": "This remote is the living room's."}
    # Only a guest's line is confined, so the island is open on it only if
    # ISLAND_PLAYERS names a guest's role.
    why = _island_refused(actions, any(r in ISLAND_PLAYERS for r in GUEST_ROLES))
    if why:
        return 403, {"ok": False, "error": why}
    return _rtc_run(room, actions)


def _line_lights(path: str, body: dict, confined: str | None = None) -> tuple[int, dict]:
    """One light call from the Wi-Fi line (homectl/rtc.py LIGHT_PATHS), run
    the way the door runs it: a confined guest's room and `strict` forced in,
    then _living_only and _guest_view, and the door's error codes."""
    from homectl import rtc
    handler = ROUTES.get("POST", {}).get(path)
    if path not in rtc.LIGHT_PATHS or handler is None or not isinstance(body, dict):
        return 400, {"ok": False, "error": "That is not a light press."}
    query: dict = {"door": "wifi"}
    try:
        if confined:
            body = {**body, "room": confined, "strict": True}
            _living_only(path, query, body)
            return 200, _guest_view(path, handler(query, body))
        return 200, handler(query, body)
    except KeyError as e:
        return 400, {"ok": False, "error": f"missing field {e}"}
    except ValueError as e:
        return 400, {"ok": False, "error": str(e)}
    except Exception as e:
        return 500, {"ok": False, "error": str(e)}


def _rtc_run(room: str, actions: list) -> tuple[int, dict]:
    """One press from the Wi-Fi line (homectl/rtc.py), run the way the door
    runs /tvos/api/actions or /living-room/api/actions, errors included."""
    try:
        if room == "bedroom":
            return 200, _tvos().run_all(actions, via="wifi")
        from homectl import livingroom_gateway as gw
        if (why := _island_refused(actions, True)):
            return 403, {"ok": False, "error": why}
        body = json.dumps({"actions": actions}).encode()
        here = _living_volume("/api/actions", "POST", body)
        if here:
            seen = _living_watch("/api/actions", body, via="wifi")
            if seen:
                seen(here[0], json.dumps(here[1]).encode())
            return here
        gateway = gw.Gateway.from_file()
        if gateway is None:
            return 503, {"ok": False, "error": "Living-room connection is not configured."}
        seen = _living_watch("/api/actions", body, via="wifi")
        code, data, _mime, _csp = gateway.request(gw.PREFIX + "/api/actions", "POST", body)
        if seen:
            seen(code, data)
        try:
            out = json.loads(data)
        except ValueError:
            out = None
        if code == 200:
            _living_after(actions)
        return code, out if isinstance(out, dict) else {"ok": code < 400}
    except KeyError as e:
        return 400, {"ok": False, "error": f"missing field {e}"}
    except ValueError as e:
        return 400, {"ok": False, "error": str(e)}
    except Exception as e:
        return 500, {"ok": False, "error": str(e)}


def _tvos() -> "tvos_mod.Remote":
    if "remote" not in _TVOS:
        _TVOS["remote"] = tvos_mod.Remote(tvos_mod.Hands(
            show_page=_tvos_show,
            home=_tvos_home,
            home_quiet=lambda: _stage_home(wake=False),
            launcher=_tvos_launcher,
            panel=_tvos_panel,
            keys=lambda k: _panel_key({"keys": k, "quick": True, "confirm": True, "human": True}),
            type_text=lambda t: _panel_key({"text": t, "quick": True, "confirm": True, "human": True}),
            click_at=_tvos_click_at,
            pointer=_tvos_pointer,
            scroll=_tvos_scroll,
            media=lambda verb, seconds=30, to=None: _panel_media(
                {"verb": verb, "seconds": seconds, "to": to}),
            nav=lambda how: _panel_nav({"how": how}),
            fill=lambda: _stage_show(dict(_tvos_fill_body(), kind="move")),
            volume=_tvos_volume,
            volume_set=_tvos_volume_set,
            volume_known=firetv.volume_known,
            # A button in the app is a person asking, which is the one thing
            # that may move the television's input (firetv.his_screen).
            tv_power=lambda on: firetv.on() if on else firetv.power(False),
            tv_input=lambda which: firetv.switch_input(which, asked=True),
            lightsync=lambda: _lightsync_show({}),
            game=_tvos_game if (GAMES_DIR / "game.html").is_file() else None,
            island=_tvos_island,
            # Minecraft on this Mac, played from the phone (homectl/mcpad.py).
            minecraft=mcpad.send if MINECRAFT_APP.is_dir() else None,
            ultra=_tvos_ultra,
            ultra_key=_tvos_ultra_key,
            ultra_do=_tvos_ultra_do,
            standby=_tvos_standby_now,
            selected=_tvos_selected,
            lift_black=_tvos_lift_black,
            reopen_after_black=_tvos_reopen_after_black,
            alarm_off=lambda volume: wake.press(volume=volume),
            app_off=_stage_app_off,
            place_now=_tvos_place_now), activity=_ACTIVITY)
        # The bedroom's status is this process's own memory, so the record
        # of presses reads it fresh at every press and on its slow clock.
        _ACTIVITY.look("bedroom", lambda: _tvos().status())
    return _TVOS["remote"]


def _tvos_command(text) -> dict:
    """"Ask Jarvis" on the bedroom remote: an app, a search inside one, or
    the lights. Deterministic words, no model. The app grammar is shared
    with the living room; the light words are the bedroom's own."""
    try:
        return _tvos().run_all([tvos_mod.command(text)], via="words")
    except ValueError as not_an_app:
        asked = tvos_mod.light_command(text, scenes.list_scenes(config.DEFAULT_ROOM))
        if not asked:
            raise not_an_app
        if "look" in asked:
            return _tvos_look({"name": asked["look"]})
        return _tvos_light_set(asked["set"])


# ---------------------------------------------- the intercom and the effects
# homectl/fx.py checks what the phone asked for; this is where it reaches the
# two TVs. Each room answers for itself, and the phone is told what each one
# said (fx.summary), never that something was "sent".
_FX_CLIPS = fx_mod.Clips()


def _fx_pattern(spec: dict, room: str) -> str | None:
    """What the room's lights play for this effect (homectl/fxlights.py).
    The bedroom's echo is homectl/echo.py's own: it plays the voice and the
    lights together, so no pattern is added on top of it."""
    kind = spec["kind"]
    if kind in ("intercom", "message"):
        return "chime"
    if kind == "echo":
        return None if room == "bedroom" else "echo"
    return spec.get("name")


# The answers worth a card on the TV: what a model or the brief said. A
# quick command's answer is the room changing ("Lights off."), which the
# room already shows, and a failure ("not logged in") is the phone's to say.
ANSWER_SOURCES = ("brief", "burse", "warm-brain", "warm-brain-partial", "claude-local")


def _listen_room(said) -> str:
    """The room an Ask came from, as the effects name it: "bedroom" or
    "living". Anything else is the bedroom, as before rooms were sent."""
    return "living" if str(said or "").strip().lower() in ("living", "living room") else "bedroom"


def _answer_on_tv(heard: str, result: dict, room: str) -> dict:
    """The answer to the phone's Ask button as a card on that room's TV
    (tvos/fx.js), and what the TV said. A TV is a screen a guest can see, so
    an answer that names money, drinks or a knee score stays on the phone
    (suggest.private, the same rule as "For you")."""
    text = str(result.get("answer") or "").strip()
    if not text or result.get("source") not in ANSWER_SOURCES:
        return {"ok": False, "skipped": True}
    if suggest.private(heard + " " + text):
        return {"ok": False, "skipped": True, "private": True,
                "message": "Kept off the TV: it is about money or health."}
    try:
        out = _fx_send(fx_mod.answer(heard, text), room)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    # A TV page from before the answer card refuses it by kind: the P3
    # until its files are copied, the bedroom until the Jarvis app restarts.
    old = ("Unsupported effect", "Invalid effect", "does not know that effect")
    for key in ("error", "message"):
        if any(w in str(out.get(key, "")) for w in old):
            out[key] = ("The " + fx_mod.ROOM_NAMES[room] + " TV shows answers "
                        "after its next update.")
    return out


def _bedroom_misses() -> str | None:
    """Why nobody in the bedroom sees or hears the Mini right now, or None.
    The TV is the Mini's screen and its speaker, so a TV that is off or on
    another input shows and plays nothing of this. Nothing here turns the TV
    on or moves its input: that stays his (firetv.his_screen)."""
    try:
        awake = firetv.awake()
        if awake is False:
            return "The bedroom TV is off, so nobody sees or hears it"
        if awake and firetv.current_input() != firetv.MINI_HW:
            return "The bedroom TV is on another input, so nobody sees or hears it"
    except Exception:
        pass
    return None


def _fx_bedroom(spec: dict, clip_id: str | None = None) -> dict:
    """One effect on the bedroom TV: an act for the launcher page
    (tvos/bridge.js), which answers once tvos/fx.js has started it."""
    page = dict(spec)
    if clip_id:
        page["clip"] = {"url": "/intercom/clip?id=" + clip_id}
    if spec["kind"] == "echo":
        page["speak"] = False           # homectl/echo.py is the voice in here
    missed: dict = {}
    tv_check = threading.Thread(target=lambda: missed.update(why=_bedroom_misses()), daemon=True)
    tv_check.start()
    pattern = _fx_pattern(spec, "bedroom")
    lights_on = fxlights.prepare("bedroom", pattern) if pattern else None
    got = _act({"do": "tvos_fx", "fx": page}, timeout=3.0)
    if not got.get("answered", True) or got.get("ok") is False:
        if lights_on:
            lights_on.cancel()
        if not got.get("answered", True):
            return {"ok": False, "why": "the TV page did not answer. Restart the Jarvis app on the Mini"}
        return {"ok": False, "why": got.get("why") or "the TV page refused it"}
    # What the page said about its sound: "audio running", or "audio
    # suspended" when the browser would not start it.
    out: dict = {"ok": True, "audio": str(got.get("now") or "").removeprefix("audio ").strip() or None}
    notes = []
    if lights_on:
        out["lights"] = lights_on()
    if spec["kind"] == "echo":
        try:
            echo_mod.start(spec.get("word", ""), spec.get("emoji", ""))
        except Exception as e:
            notes.append(f"The bedroom's voice did not start ({e})")
    tv_check.join(1.5)
    if missed.get("why"):
        notes.append(missed["why"])
    elif out["audio"] == "suspended":
        notes.append("The bedroom TV page could not play sound")
    if notes:
        out["note"] = ". ".join(notes)
    return out


def _fx_living(spec: dict, wav: bytes | None = None) -> dict:
    """One effect on the living room TV, through the gateway to the P3. The
    voice clip rides inside the request: the P3's TV page may only load from
    the P3 itself, so it cannot fetch the clip from this machine."""
    from homectl import livingroom_gateway as gw
    gate = gw.Gateway.from_file()
    if gate is None:
        return {"ok": False, "why": "the living room connection is not set up"}
    page = dict(spec)
    if wav:
        page["clip"] = {"b64": base64.b64encode(wav).decode()}
    if spec["kind"] == "echo":
        page["speak"] = True
    pattern = _fx_pattern(spec, "living")
    lights_on = fxlights.prepare("living", pattern) if pattern else None
    status, data = gate.fx(json.dumps({"fx": page}).encode())
    try:
        got = json.loads(data or b"{}")
    except ValueError:
        got = {}
    if status != 200 or got.get("ok") is False:
        if lights_on:
            lights_on.cancel()
        if status == 404:
            return {"ok": False, "why": "the P3 does not have the intercom files yet"}
        return {"ok": False, "why": got.get("error") or "the living room TV did not answer"}
    out: dict = {"ok": True}
    if lights_on:
        out["lights"] = lights_on()
    if got.get("note"):
        out["note"] = str(got["note"])[:160]
    return out


def _fx_send(spec: dict, to, wav: bytes | None = None) -> dict:
    """The checked effect to each room asked for, both at once, and one
    answer for the phone."""
    rooms = fx_mod.targets(to)
    clip_id = _FX_CLIPS.put(wav) if wav and "bedroom" in rooms else None
    results: dict = {}

    def go(room: str) -> None:
        try:
            results[room] = (_fx_bedroom(spec, clip_id) if room == "bedroom"
                             else _fx_living(spec, wav))
        except Exception as e:
            results[room] = {"ok": False, "why": str(e)}

    threads = [threading.Thread(target=go, args=(r,), daemon=True) for r in rooms]
    for t in threads:
        t.start()
    for t in threads:
        t.join(12)
    for room in rooms:
        results.setdefault(room, {"ok": False, "why": "it took too long to answer"})
    return fx_mod.summary(results)


def _wallshow_status(room: str | None) -> dict:
    """GET /wallshow: the shows a room has and the one that is on. A room
    with no floor lamps has none, which is an answer and not an error: the
    phone asks for whichever room it is showing."""
    try:
        return wallshow.status(room)
    except ValueError:
        return {"ok": True, "room": config.resolve_room(room), "shows": [],
                "running": False, "show": None, "lights": [], "slow": []}


def _wallshow_speed(b: dict) -> dict:
    """POST /wallshow/speed {speed, room}: how fast the room's shows move.
    The phone's slider sends it. A show that is playing takes it at once."""
    return wallshow.set_speed(b.get("speed"), b.get("room"))


def _all_fade(b: dict) -> float | None:
    """All off and All on glide like a look: the room goes dark gently.
    A tap on one light, a colour or a drag follows the finger at once."""
    if b.get("name", "all") != "all" or b.get("on") is None:
        return None
    if any(b.get(k) is not None for k in ("brightness", "color", "color_temp")):
        return None
    return fade.OFF_S if b["on"] is False else fade.LOOK_S


def _wallshow(b: dict) -> dict:
    """POST /wallshow {show, room, minutes, speed}: a light show on a room's
    wall (homectl/wallshow.py). {action: "stop"} ends it, {action: "speed",
    speed} only sets how fast the shows move, {action: "status"} only reads,
    and {action: "ready"} links the lamp bulbs so the next show starts at
    once (the phone sends it when it shows the shows). A question must never
    start a show: on 2026-10-12 one did, and it replaced the show Chris had
    on with Aurora."""
    action = (b.get("action") or "").lower()
    if action == "stop":
        return wallshow.stop(b.get("room"))
    if action == "speed":
        return _wallshow_speed(b)
    if action == "status":
        return _wallshow_status(b.get("room"))
    if action == "ready":
        try:
            return wallshow.ready(b.get("room"))
        except ValueError:
            return {"ok": True, "linking": []}
    # An effect's light pattern puts the room back when it ends, which would
    # land on top of the show. End it first; this answers at once when none
    # is playing.
    try:
        where = config.resolve_room(b.get("room")) if b.get("room") else config.LIVING_ROOM
        fxlights.stop("bedroom" if where == config.DEFAULT_ROOM else "living")
    except Exception:
        pass
    return wallshow.start(b.get("show") or b.get("name"), room=b.get("room"),
                          minutes=b.get("minutes"), speed=b.get("speed"))


# The volume bar (fx.volume): after a change from the phone, each TV draws
# the level it read back, over whatever is on screen. One sender per room,
# and only the newest level is sent, so a dragged slider is one bar that
# moves, not a queue of them. Never the reason a volume change fails.
_VOLUME_BAR: dict = {"bedroom": None, "living": None}
_VOLUME_BAR_COND = threading.Condition()


def _volume_bar(room: str, level, muted: bool = False) -> None:
    try:
        spec = fx_mod.volume(level, muted)
    except (TypeError, ValueError):
        return
    with _VOLUME_BAR_COND:
        busy = _VOLUME_BAR[room] is not None
        _VOLUME_BAR[room] = spec
        if busy:
            return
    threading.Thread(target=_volume_bar_send, args=(room,), daemon=True,
                     name=f"volume-bar-{room}").start()


def _volume_bar_send(room: str) -> None:
    while True:
        with _VOLUME_BAR_COND:
            spec = _VOLUME_BAR[room]
            if spec is None or spec == "sent":
                _VOLUME_BAR[room] = None
                return
            _VOLUME_BAR[room] = "sent"
        try:
            if room == "bedroom":
                _act({"do": "tvos_fx", "fx": spec}, timeout=2.0)
            else:
                from homectl import livingroom_gateway as gw
                gate = gw.Gateway.from_file()
                if gate is not None:
                    gate.fx(json.dumps({"fx": spec}).encode())
        except Exception:
            pass
        with _VOLUME_BAR_COND:
            if _VOLUME_BAR[room] == "sent":
                _VOLUME_BAR[room] = None
                return


firetv.on_level = lambda level: _volume_bar("bedroom", level)


def _fx_action(b: dict | None = None) -> dict:
    """POST /fx {to, kind, ...}: a typed message, an echo, a burst or a
    sound, on one TV or both."""
    b = b or {}
    return _fx_send(fx_mod.validate(b), b.get("to"))


def _fx_lights_back(room: str, out: dict) -> None:
    """End the room's light pattern (and the bedroom's echo) and say what
    came of it: `lights` is "back" once they are as they were."""
    try:
        got = fxlights.stop(room)
        voice = echo_mod.stop() if room == "bedroom" else {}
        if got.get("stopped") or voice.get("stopped"):
            back = got.get("restored", True) and voice.get("restored", True)
            out["lights"] = "back" if back else "still going back"
    except Exception as e:
        out["lights_error"] = str(e)[:120]


def _fx_stop_bedroom() -> dict:
    """Stop in the bedroom: the lights and the echo's voice end here, and
    the TV page ends its picture and its sound (tvos/bridge.js). Both at
    once, so the lights do not wait for the page."""
    out: dict = {}
    lights_off = threading.Thread(target=_fx_lights_back, args=("bedroom", out), daemon=True)
    lights_off.start()
    got = _act({"do": "tvos_fx_stop"}, timeout=3.0)
    lights_off.join(fxlights.STOP_WAIT_S + 1)
    if not got.get("answered", True):
        return {**out, "ok": False, "why": "the TV page did not answer. Restart the Jarvis app on the Mini"}
    if got.get("ok") is False:
        return {**out, "ok": False, "why": got.get("why") or "the TV page refused it"}
    out["ok"] = True
    # What the page said it is drawing after the stop.
    if "running" in got:
        out["screen"] = "still drawing" if got["running"] else "clear"
    if out.get("lights") == "still going back":
        out["note"] = "The bedroom lights are still going back"
    return out


def _fx_stop_living() -> dict:
    from homectl import livingroom_gateway as gw
    out: dict = {}
    lights_off = threading.Thread(target=_fx_lights_back, args=("living", out), daemon=True)
    lights_off.start()
    gate = gw.Gateway.from_file()
    if gate is None:
        lights_off.join(fxlights.STOP_WAIT_S + 1)
        return {**out, "ok": False, "why": "the living room connection is not set up"}
    status, data = gate.fx_stop()
    lights_off.join(fxlights.STOP_WAIT_S + 1)
    try:
        got = json.loads(data or b"{}")
    except ValueError:
        got = {}
    if status == 404:
        return {**out, "ok": False, "why": "the P3 does not have Stop yet"}
    if status != 200 or got.get("ok") is False:
        return {**out, "ok": False, "why": got.get("error") or "the living room TV did not answer"}
    out["ok"] = True
    if out.get("lights") == "still going back":
        out["note"] = "The living room lights are still going back"
    return out


def _fx_stop(b: dict | None = None) -> dict:
    """POST /fx/stop {to}: end whatever effect is playing on one TV or both.
    The picture and the sound stop, and the lights go back as they were."""
    rooms = fx_mod.targets((b or {}).get("to") or "both")
    results: dict = {}

    def go(room: str) -> None:
        try:
            results[room] = _fx_stop_bedroom() if room == "bedroom" else _fx_stop_living()
        except Exception as e:
            results[room] = {"ok": False, "why": str(e)}

    threads = [threading.Thread(target=go, args=(r,), daemon=True) for r in rooms]
    for t in threads:
        t.start()
    for t in threads:
        t.join(12)
    for room in rooms:
        results.setdefault(room, {"ok": False, "why": "it took too long to answer"})
    return fx_mod.stopped(results)


def _intercom_send(pcm: bytes, to, voice) -> dict:
    """POST /intercom: what the phone recorded while the button was down,
    played on one TV or both after a chime."""
    fx_mod.targets(to)                  # a bad room fails before any work
    spec = fx_mod.intercom(fx_mod.measure(pcm), voice or "normal")
    return _fx_send(spec, to, fx_mod.wav(pcm))


def _intercom_say(b: dict | None = None) -> dict:
    """POST /fx/say {to, text, voice}: a typed line spoken in Jarvis's voice on
    one TV or both, after the intercom's chime. For the agents behind the door
    (Chris, 2026-12-09: "can it speak for me, can we give it a voice?"). The
    room renders the speech (homectl/speech.py: ElevenLabs, then Kokoro, then
    the Mac's voice) and it then goes out exactly as a phone clip does."""
    b = b or {}
    to = b.get("to")
    fx_mod.targets(to)                  # a bad room fails before any work
    text = fx_mod.spoken(b.get("text"))
    voice = b.get("voice") or "normal"
    if voice not in fx_mod.VOICES:
        raise ValueError("Pick a voice: " + ", ".join(fx_mod.VOICES) + ".")
    audio = speech.synthesize(text)
    try:
        pcm = fx_mod.pcm_from(audio)
    finally:
        audio.unlink(missing_ok=True)
    return _intercom_send(pcm, to, voice)


# ------------------------------------------------------------ Smiski Island
# The door only. Every rule is in homectl/island.py, and the saved island is
# homectl/island_store.py's (var/island.dev.json in the dev profile).
ISLAND_STORE = island_store.Store()


def _island_now(q: dict) -> datetime:
    """The clock for this request: now, or the test clock _handle let through."""
    sent = q.get("now")
    if not sent:
        return datetime.now(island_store.LA)
    try:
        now = datetime.fromisoformat(sent)
    except ValueError:
        raise ValueError("The test clock is not a time.") from None
    if now.tzinfo is None:
        raise ValueError("The test clock needs a time zone.")
    return now.astimezone(island_store.LA)


def _island(q: dict, body: dict | None) -> dict:
    """GET /island/state (body None) and POST /island/act: the view after it.

    A look writes nothing. An action is done under the store's lock, and a
    refusal (island.Refused, a ValueError) leaves the file as it was."""
    now, player = _island_now(q), q["player"]
    if body is None:
        isl = ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    else:
        if not isinstance(body, dict):
            raise ValueError("That is not something it can do.")
        isl = ISLAND_STORE.update(lambda old: island_mod.act(
            old or island_mod.new(int(now.timestamp()), now), player, body, now))
        if _tvos()._game(_tvos_panel()) in tvos_mod.ISLAND:
            _island_tv_push(isl, now)
        _living_island_push(isl, now)
        ISLAND_TOWN.tell_island()
    out = island_mod.view(isl, player, now)
    if ISLAND_STORE.broken:
        out["broken"] = ISLAND_STORE.broken.name
    return out


def _island_story(q: dict) -> dict:
    """GET /island/story: the Story tab, the 26 weeks and the lines of each day played."""
    now = _island_now(q)
    isl = ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    return island_mod.path(isl, q["player"], now)


def _island_friends_tab(q: dict) -> dict:
    """GET /island/friends: the Friends tab, the other players and the hearts between you."""
    now = _island_now(q)
    isl = ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    return island_mod.friends(isl, q["player"], now)


def _island_playback(q: dict) -> dict:
    """GET /island/playback: the 180 days played back after the feast, scene by scene."""
    now = _island_now(q)
    isl = ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    return island_mod.playback(isl, q["player"], now)


def _island_tv(q: dict) -> dict:
    """GET /island/tv: what theme 78 draws (HOW.md "The message the TV page takes").

    The bedroom TV's home page reads it every few seconds while theme 78 is
    on the screen (tvos/standby.js). A look writes nothing."""
    now = _island_now(q)
    isl = ISLAND_STORE.load() or island_mod.new(int(now.timestamp()), now)
    return island_mod.tv(isl, now)


# One town for every screen: this machine runs it while a web page watches
# (homectl/island_town.py), and GET /island/town hands its lines to each page.
ISLAND_TOWN = island_town.Town(config.APP_DIR / "design" / "village" / "town_sim.mjs",
                               island=lambda: _island_tv({}), reports=lambda: island_live.wait(-1)["at"])


def _island_at(q: dict, body) -> dict:
    """POST /island/at: where a player's Smiski stands (island_live.py), told to the town too."""
    out = island_live.put(q["player"], body)
    ISLAND_TOWN.tell({"at": island_live.wait(-1)["at"]})
    return out


def _youtube_search(q: dict) -> dict:
    """GET /youtube/search?q=words[&shorts=1][&warm=a|b|c][&prime=1].

    `warm` names the phone's top suggestions, fetched in the background so a
    tap on one finds its list here. `prime` alone opens the connection to
    YouTube ahead of the first search."""
    if q.get("warm"):
        ytsearch.warm(str(q["warm"]).split("|"))
    if not q.get("q"):
        if q.get("prime") or q.get("warm"):
            ytsearch.prime()
            return {"ok": True}
        raise ValueError("Type something to search for.")
    return ytsearch.search(q["q"], shorts=q.get("shorts") in ("1", "true"))


def _youtube_next(q: dict) -> dict:
    """GET /youtube/next?v=id: what YouTube plays after that video, for the
    phone's "up next" when the TV's page has no list to read (a Short)."""
    if not q.get("v"):
        raise ValueError("Name a video.")
    return ytsearch.related(q["v"])


def _youtube_picks(q: dict) -> dict:
    """GET /youtube/picks?room=bedroom|living: what YouTube plays after the
    videos watched last in that room, for the phone's YouTube Home. A guest
    gets the living room's, whatever he asks for."""
    room = "bedroom" if q.get("room") == "bedroom" and q.get("role") not in GUEST_ROLES else "living"
    watched = activity_mod.videos_watched(room)
    return ytsearch.picks(watched)


def _spotify_play(b: dict) -> dict:
    """POST /spotify/play {room, uri, track, shuffle, sort}: a pick from the
    phone's Spotify library, played on that room's TV (homectl/spotlib.py).
    It is a press, so it gets a row in the record of presses: the name only,
    never the song."""
    room = str(b.get("room") or "")
    press = _ACTIVITY.press(room, via="web", names=["spotify:play"]) if room in spotlib.PLAYERS else None
    try:
        out = spotlib.play(room, str(b.get("uri") or ""), str(b.get("track") or ""),
                           b.get("shuffle") if isinstance(b.get("shuffle"), bool) else None,
                           str(b.get("sort") or "added"))
    except Exception as e:
        if press:
            press.done({"ok": False, "error": str(e)})
        raise
    if press:
        press.done({"ok": True, "message": "Playing on " + str(out.get("device") or "the TV")})
    return out


ROUTES = {
    "GET": {
        "/health":   lambda q, b: {"ok": True, "service": "homectl",
                                   "profile": devmode.PROFILE or "prod",
                                   "announce": speech.far_status()},
        "/voice/health": lambda q, b: _voice_health(),
        "/presence": lambda q, b: presence.status(),
        "/dev/room": lambda q, b: devmode.wait(int(q.get("since", "0")),
                                               float(q.get("wait", "0"))),
        "/tv/report": lambda q, b: _stage_report(),
        "/stage/panel-text": lambda q, b: _panel_text_get(full=q.get("full") in ("1", "true")),
        "/pilot/status": lambda q, b: _pilot_status(),
        "/stage/where": lambda q, b: _panel_where(),
        "/tvos/api/catalog": lambda q, b: tvos_mod.catalog(),
        "/remote/scenes": lambda q, b: {"ok": True, "scenes": remote_scenes.load()},
        # `night`: the bedroom screen is Night's black frame, so the phone's
        # first Lights chip reads Morning on any phone (web/remote.js).
        "/tvos/api/status": lambda q, b: dict(_tvos().status(), movie_look=_MOVIE.status(),
                                              night=(stage.state() or {}).get("kind") == "black",
                                              **_tj_missed()),
        "/tvos/api/volume": lambda q, b: _tvos_volume_read(),
        "/tvos/api/weather": lambda q, b: _tvos_weather(),
        "/tvos/api/standby": lambda q, b: _tvos_standby(),
        "/tvos/api/suggestions": lambda q, b: _tvos_suggestions(
            fresh=q.get("fresh") in ("1", "true")),
        "/tvos/api/headlines": lambda q, b: _tvos_headlines(),
        # Live news channels for the phone's Home (homectl/livenews.py).
        "/news/live": lambda q, b: livenews.channels(),
        "/tvos/api/strip/layout": lambda q, b: strip_mod.page_layout(),
        "/tvos/api/strip/status": lambda q, b: strip_mod.SYNC.status(),
        # The TV app asks this every few seconds while an app is open: read
        # the video for the strip or not, and the script that reads it.
        "/tvos/api/videosync/page": lambda q, b: videosync.page(),
        "/tvos/api/lights": lambda q, b: _tvos_lights(),
        "/tvos/api/looks": lambda q, b: _tvos_looks(),
        # The brain runs in its own process and has no panel cache; this is
        # how its room_state learns what the browser shows. {} when no panel.
        "/stage/summary": lambda q, b: {"ok": True, **_panel_summary()},
        "/stage/panel-js": lambda q, b: _panel_js(),
        "/tv/state": lambda q, b: stage.wait(int(q.get("since", "0")),
                                             float(q.get("wait", "0"))),
        "/settings": lambda q, b: settings.describe(),
        "/queue":    lambda q, b: tvqueue.state(),
        "/where":    lambda q, b: _project_action({"action": "where",
                                                   "project": q.get("project", ""),
                                                   "show": q.get("show", "1") not in ("0", "no")}),
        "/projects": lambda q, b: _project_action({"action": "projects"}),
        "/weather":  lambda q, b: weather.forecast(
            days=int(q.get("days") or 5)),   # a string: [0] read "10" as 1
        "/power":    lambda q, b: _power_state(),
        "/voices":   lambda q, b: dict(voices.roster(), **voices.clips()),
        "/settings/voices": lambda q, b: _voice_options(),
        "/devices": lambda q, b: _devices(),
        "/lights":   lambda q, b: lights.inventory(
                        refresh=q.get("refresh") == "1",
                        room=q.get("room", config.EVERYWHERE)),
        "/scenes":   lambda q, b: scenes.list_scenes(q.get("room")),
        # What the two floor lamps wore, kept by name (homectl/lampthemes.py).
        "/lamps/themes": lambda q, b: {"themes": lampthemes.all_themes(), "names": list(lampthemes.NAMES)},
        "/whoami":   lambda q, b: whoami(q.get("role")),
        "/speakers": lambda q, b: speech.speakers(),
        "/airmusic": lambda q, b: airmusic.status(),
        "/quota":    lambda q, b: cloud.usage_today(),
        "/state":    lambda q, b: lights.get_state(q["name"]),
        # The looks numbered for a keyboard; JarvisKeys reads this at launch.
        "/keys":     lambda q, b: keys.keyed(),
        "/inbox":    lambda q, b: inbox(clear=q.get("clear") == "1"),
        "/attention": lambda q, b: attention.status(),
        "/reactive": lambda q, b: audio.status(),
        "/lightshow": lambda q, b: lightshow.status(),
        "/wallshow": lambda q, b: _wallshow_status(q.get("room")),
        "/routines": lambda q, b: routines.status(),   # timed lights, the owner's only
        # Video sync: the strip behind the TV copies the video (homectl/videosync.py).
        "/videosync": lambda q, b: videosync.status(q.get("room")),
        "/echo":     lambda q, b: echo_mod.status(),
        "/glow":     lambda q, b: glow.status(),
        "/feeder":   lambda q, b: feeder.status(),
        "/living-tv": lambda q, b: _living_tv_state(),
        # The living room's idle rule: what it last saw, and the TV's link.
        "/bedroom-hold": lambda q, b: bedroomhold.state(),
        "/savings": lambda q, b: savings.state(),
        "/leave-home": lambda q, b: leavehome.state(),
        "/living-idle": lambda q, b: {**livingidle.state(), "link": livingtv.link_state(), "ps5_look": ps5look.state()},
        # The TV's power and input the moment they change: the phone holds
        # one of these open (homectl/tvwatch.py).
        "/living-tv/watch": lambda q, b: _tv_watch("living", q),
        "/tv/watch": lambda q, b: _tv_watch("bedroom", q),
        # YouTube's results for the phone, so a tap opens the one video he
        # chose (homectl/ytsearch.py). Also rides the Wi-Fi line (rtc.py).
        "/youtube/search": lambda q, b: _youtube_search(q),
        "/youtube/next": lambda q, b: _youtube_next(q),
        "/youtube/picks": lambda q, b: _youtube_picks(q),
        # His Spotify library for the phone (homectl/spotlib.py). The
        # owner's only: no guest list names these paths.
        "/spotify/library": lambda q, b: spotlib.library(q.get("fresh") in ("1", "true")),
        "/spotify/tracks": lambda q, b: spotlib.tracks(q.get("uri", ""), q.get("offset") or 0,
                                                       q.get("sort", "added")),
        "/spotify/search": lambda q, b: spotlib.search(q.get("q", "")),
        # A path of its own, and a GET: a room that predates the history
        # answers 404 here. Sent as a POST action it would have fed him.
        "/feeder/history": lambda q, b: feeder.history(
            q.get("days") or feeder.HISTORY_DAYS,
            refresh=q.get("refresh") == "1"),
        "/tv":       lambda q, b: dict(firetv.status(), lock=tvlock.state()),
        "/tv/lock":  lambda q, b: tvlock.state(),
        "/audio-devices": lambda q, b: audio.devices(),
        "/mic/inputs": lambda q, b: _mic_get(),
        "/screen":   lambda q, b: _screen_data(),
        "/ambient":  lambda q, b: ambient.status(),
        "/dashboard": lambda q, b: dashboard.snapshot(),
        "/held":     lambda q, b: ambient.held(clear=q.get("clear") == "1"),
        "/initiative": lambda q, b: {
            "ceiling": initiative.ceiling(),
            "means": initiative.RUNGS[initiative.ceiling()],
            "recent": initiative.recent(int(q.get("limit", "40")),
                                        float(q.get("hours", "72")))},
        "/room":     lambda q, b: _room(room=q.get("room"),
                                        screen=q.get("guest") != "1"),
        "/presets":  lambda q, b: presets.all_presets(q.get("room")),
        # The phone remote's pictures, and which one each room wears.
        "/wallpapers": lambda q, b: {"ok": True, "wallpapers": wallpapers.gallery(),
                                     "rooms": wallpapers.chosen(),
                                     "themes": wallpapers.themes(),
                                     "layouts": wallpapers.layouts(),
                                     "prefs": wallpapers.theme_prefs()},
        "/timers":   lambda q, b: timers.list_timers(),
        "/costs":    lambda q, b: costs.summary(),
        "/conversation": lambda q, b: (
            convo.problems(int(q.get("limit", "20")),
                           float(q.get("hours", "24")))
            if q.get("problems") == "1"
            else convo.read(int(q.get("limit", "40")),
                            float(q.get("hours", "12")))),
        "/finances": lambda q, b: (finhub.details() if q.get("full") == "1"
                                   else finhub.summary()),
        # Not /health: that is the unauthenticated liveness probe, and his
        # body is not.
        "/body": lambda q, b: health.run({"action": q.get("what", "today")}),
        # Today's and tomorrow's meetings from all his calendars
        # (homectl/agenda.py). The owner's only, like /body: a title can name
        # a client. No guest list has it, and none may: ?titles=0 is the same
        # rows with the words taken out, for a screen a guest can see.
        "/agenda": lambda q, b: agenda.agenda(titles=q.get("titles") != "0"),
        # The bedroom's wake up (homectl/wake.py): the alarm and where it is.
        "/wake": lambda q, b: wake.status(),
        "/recall": lambda q, b: journal.recall(q.get("q", ""),
                                               int(q.get("limit", "6"))),
        "/personal": lambda q, b: _personal_task({"action": "list"}),
        "/island/state": lambda q, b: _island(q, None),
        "/island/story": lambda q, b: _island_story(q),
        "/island/friends": lambda q, b: _island_friends_tab(q),
        "/island/playback": lambda q, b: _island_playback(q),
        "/island/tv": lambda q, b: _island_tv(q),
        "/island-friends": lambda q, b: _island_friends(None),
        "/house-guests": lambda q, b: _house_guests(None),
        "/house-guests/invite": lambda q, b: _house_invite(None),
        # One Smiski on every screen: news of where each one stands (island_live.py).
        "/island/live": lambda q, b: island_live.wait(int(q.get("after") or 0), float(q.get("wait") or 0)),
    },
    "POST": {
        "/dev/reset": lambda q, b: devmode.reset(),
        "/island/act": lambda q, b: _island(q, b),
        "/island/at": lambda q, b: _island_at(q, b),
        "/island-friends": lambda q, b: _island_friends(b),
        "/house-guests": lambda q, b: _house_guests(b),
        "/house-guests/invite": lambda q, b: _house_invite(b),
        # A gradient is for a floor lamp: its bulbs from top to bottom.
        "/set":      lambda q, b: lights.set_gradient(
                        b.get("name", "the lamps"), list(b["gradient"])[:8], room=b.get("room"),
                        strict=bool(b.get("strict")), brightness=b.get("brightness"),
                        fade_s=fade.LOOK_S)
                     if isinstance(b.get("gradient"), (list, tuple)) and b.get("gradient")
                     else lights.set_light(
                        b.get("name", "all"), on=b.get("on"),
                        brightness=b.get("brightness"), color=b.get("color"),
                        color_temp=b.get("color_temp"),
                        keep=b.get("keep"), room=b.get("room"),
                        strict=bool(b.get("strict")), fade_s=_all_fade(b),
                        verify=not b.get("quick")),
        # ctrl+option+<key> on the laptop: the look in that place on the phone.
        "/keys/press": lambda q, b: keys.press(b["key"]),
        "/cam/webrtc": lambda q, b: webrtc_offer(b),
        "/cam/arm": lambda q, b: cam_arm(b),
        "/cam/power": lambda q, b: cam_power(b),
        "/scene":    lambda q, b: scenes.apply_scene(b["name"],
                                                     room=b.get("room")),
        "/express":  lambda q, b: (express_mod.signal(b["state"])
                                   if b["state"] in express_mod.SIGNALS
                                   else express_mod.express(
                                       b["state"], hold=float(b.get("hold", 2.5)))),
        "/signal":   lambda q, b: express_mod.signal(b["state"]),
        "/lightshow": lambda q, b: (lightshow.stop()
                                    if (b.get("action") or "").lower() == "stop"
                                    else lightshow.start(b.get("show") or b.get("name"),
                                                         seconds=b.get("seconds"))),
        "/lightshow/stop": lambda q, b: lightshow.stop(),
        "/wallshow": lambda q, b: _wallshow(b),
        "/wallshow/stop": lambda q, b: wallshow.stop(b.get("room")),
        "/routines": lambda q, b: routines.change(b),   # timed lights, the owner's only
        "/wallshow/speed": lambda q, b: _wallshow_speed(b),
        "/videosync": lambda q, b: videosync.set_on(b.get("room"), bool(b.get("on"))),
        "/lamps/themes/save": lambda q, b: lampthemes.save(b.get("label") or b.get("name") or ""),
        "/lamps/themes/apply": lambda q, b: lampthemes.apply(b.get("name") or ""),
        "/lamps/themes/delete": lambda q, b: lampthemes.delete(b.get("name") or ""),
        "/echo":     lambda q, b: _echo_action(b),
        "/attention/start": lambda q, b: attention.start(b.get("reason", "")),
        "/attention/stop":  lambda q, b: attention.stop(),
        "/reactive/start":  lambda q, b: audio.start(b.get("device"),
                                                     float(b.get("seconds", 0))),
        "/reactive/stop":   lambda q, b: audio.stop(),
        "/home":     lambda q, b: _go_home_action(),
        "/tv":       lambda q, b: _tv_action(b),
        # The power sheet's master switch: both TVs, both rooms' lights.
        "/all-off":  lambda q, b: _all_off(b),
        "/music":    lambda q, b: _music_action(b),
        # A pick from the phone's Spotify library, played on that room's TV.
        "/spotify/play": lambda q, b: _spotify_play(b),
        "/watch":    lambda q, b: _watch_action(b),
        "/browse":   lambda q, b: _browse_action(b),
        "/remember": lambda q, b: journal.remember(b.get("fact", b.get("text", ""))),
        "/journal/distill": lambda q, b: journal.distill(b.get("day")),
        "/tv/home":  lambda q, b: _stage_home(wake=bool(b.get("wake")),
                                              asked=bool(b.get("asked",
                                                               b.get("wake")))),
        "/tv/mark":  lambda q, b: _stage_mark(b),
        "/tv/show":  lambda q, b: _stage_show(b),
        "/stage/scroll": lambda q, b: _panel_scroll(b),
        "/stage/media": lambda q, b: _panel_media(b),
        "/stage/lookup": lambda q, b: _lookup(b),
        "/stage/close": lambda q, b: _panel_close(b),
        "/stage/ack": lambda q, b: _stage_ack(b),
        "/stage/nav": lambda q, b: _panel_nav(b),
        "/stage/click": lambda q, b: _panel_click(b),
        "/stage/pick": lambda q, b: _panel_pick(b),
        "/stage/search": lambda q, b: _panel_search(b),
        "/stage/type": lambda q, b: _panel_type(b),
        "/stage/act-result": lambda q, b: _act_result(b),
        # The pilot. See design/BROWSER.md.
        "/pilot/start": lambda q, b: _pilot_start(b),
        "/pilot/stop": lambda q, b: _pilot_stop(b),
        "/pilot/yes": lambda q, b: _pilot_yes(b, door=q.get("door", "")),
        "/pilot/run": lambda q, b: _pilot_run(b),
        # The hands. See design/BROWSER.md.
        "/stage/key": lambda q, b: _panel_key(b),
        "/stage/peek": lambda q, b: _panel_peek(b),
        "/stage/click-at": lambda q, b: _panel_click_at(b),
        "/tvos/api/actions": lambda q, b: _tvos().run_all(b.get("actions"), via="web"),
        "/tvos/api/movie-look": lambda q, b: _movie_look(b),
        "/living-movie-look": lambda q, b: _movie_look(b, _MOVIE_LIVING),
        "/tvos/api/command": lambda q, b: _tvos_command(b.get("text")),
        "/tvos/api/standby/state": lambda q, b: _tvos_standby_state(b),
        "/tvos/api/standby/strip": lambda q, b: _tvos_standby_strip(b),
        "/tvos/api/standby/living": lambda q, b: _living_standby_state(b),
        # The remote's scenes (homectl/remote_scenes.py), for both rooms.
        "/remote/scenes/save": lambda q, b: remote_scenes.save(b),
        "/remote/scenes/delete": lambda q, b: remote_scenes.delete(b.get("id")),
        "/remote/scenes/run": lambda q, b: _remote_scene_run(b),
        "/wallpapers/choose": lambda q, b: wallpapers.choose(
                        b.get("room"), wallpaper=b.get("id"),
                        source=b.get("source"),
                        rotate=b.get("rotate") if "rotate" in b else None,
                        saver=b.get("saver")),
        # Where a picture theme's words stand (design/screensavers/picture.js).
        "/wallpapers/layout": lambda q, b: wallpapers.set_layout(b.get("theme"), b.get("layout")),
        # Favourite and deleted themes, for both rooms (the Themes page).
        "/wallpapers/themes": lambda q, b: wallpapers.set_theme_pref(
                        b.get("theme"),
                        favorite=bool(b["favorite"]) if "favorite" in b else None,
                        deleted=bool(b["deleted"]) if "deleted" in b else None),
        # Light sync (tvos/lightsync.html). The page posts each frame's strip
        # colours here; homectl/strip.py streams them and ends the sync when
        # the page goes quiet.
        "/tvos/api/strip/frame": lambda q, b: _strip_frame(b),
        "/tvos/api/strip/stop": lambda q, b: strip_mod.SYNC.stop(),
        # What the TV app read off the video, 20 times a second while one plays.
        "/tvos/api/videosync/frame": lambda q, b: videosync.frame(None, b),
        "/tvos/api/strip/show": lambda q, b: _lightsync_show(b),
        "/tvos/api/lights/set": lambda q, b: _tvos_light_set(b),
        "/tvos/api/looks/apply": lambda q, b: _tvos_look(b),
        "/stage/hover": lambda q, b: _panel_hover(b),
        "/stage/shot": lambda q, b: _panel_shot(b),
        "/stage/wait": lambda q, b: _panel_wait(b),
        "/stage/find": lambda q, b: _panel_find(b),
        "/stage/scroll-to": lambda q, b: _panel_scroll_to(b),
        "/stage/scroll-run": lambda q, b: _panel_scroll_run(b),
        "/stage/zoom": lambda q, b: _panel_zoom(b),
        "/stage/select": lambda q, b: _panel_select(b),
        "/stage/note": lambda q, b: _panel_note(b),
        "/stage/hints": lambda q, b: _panel_hints(b),
        "/stage/dom": lambda q, b: _panel_dom(b),
        "/stage/silence": lambda q, b: _panel_silence(b),
        # The appliance pushes here; nothing else should.
        "/stage/panel-text": lambda q, b: _panel_text_put(b),
        "/tv/pop":   lambda q, b: _tv_pop(),
        "/tv/lock":  lambda q, b: (tvlock.lock(why=b.get("why", ""),
                                               hours=b.get("hours"),
                                               by=b.get("by", ""))
                                   if b.get("on", True)
                                   else tvlock.unlock(by=b.get("by", ""))),
        "/settings":  lambda q, b: _settings_action(b),
        # The wake up and Night (homectl/wake.py, design/WAKE_AND_SLEEP.md).
        "/wake":       lambda q, b: wake.change(b),
        "/wake/start": lambda q, b: wake.morning_now(),
        "/wake/stop":  lambda q, b: wake.stop(why="the phone"),
        "/wake/music": lambda q, b: wake.set_music(b),
        "/night":      lambda q, b: wake.night(),
        "/glow":      lambda q, b: _glow_action(b),
        "/feeder":    lambda q, b: _feeder_action(b),
        "/living-tv": lambda q, b: _living_tv_press(b),
        "/fx":        lambda q, b: _fx_action(b),
        "/fx/stop":   lambda q, b: _fx_stop(b),
        "/fx/say":    lambda q, b: _intercom_say(b),
        "/weather":   lambda q, b: _weather_action(b),
        "/queue":     lambda q, b: _queue_action(b),
        "/project":   lambda q, b: _project_action(b),
        "/directions": lambda q, b: _directions_action(b),
        "/power":     lambda q, b: _power_action(b),
        "/voices":    lambda q, b: _voice_action(b),
        "/speech/voice": lambda q, b: _speech_voice_action(b),
        "/settings/preview": lambda q, b: _settings_preview(b),
        "/devices/mic": lambda q, b: _set_mic(b),
        "/mic/inputs": lambda q, b: _mic_set(b),
        "/say":      lambda q, b: _say(b),
        "/answers": lambda q, b: _answer_action(b),
        "/watches": lambda q, b: _watch_reminder(b),
        "/personal": lambda q, b: _personal_task(b),
        "/ask/fast": lambda q, b: ask_fast(b["text"], speak=b.get("speak", True),
                                           by=_ask_door(q),
                                           lights_only=bool(b.get("lights_only"))),
        "/ask":      lambda q, b: ask(b["text"], speak=b.get("speak", True),
                                      speaker=b.get("speaker"), by=_ask_door(q)),
        "/initiative": lambda q, b: initiative.notice(
                        b.get("text", ""), int(b.get("rung", 0)),
                        reason=b.get("reason", ""),
                        watching=b.get("watching", ""),
                        urgent=bool(b.get("urgent")),
                        dry=bool(b.get("dry"))),
        "/initiative/ceiling": lambda q, b: initiative.set_ceiling(
                        int(b["rung"]), by=b.get("by", "")),
        "/finances/balance": lambda q, b: finhub.set_balance(
                        b["account"], float(b["amount"])),
        "/finances/bill": lambda q, b: finhub.set_bill_paid(
                        b["bill"], paid=bool(b.get("paid", True))),
        "/body/log": lambda q, b: health.run(dict(b)),
        "/finances/owes": lambda q, b: (
            finhub.owes_paid(b["person"], float(b["amount"]),
                             note=b.get("note", ""))
            if b.get("action") == "paid"
            else finhub.owes_add(b["person"], float(b["amount"]),
                                 direction=b.get("direction", "in"),
                                 description=b.get("description", ""))),
        "/announce": lambda q, b: ambient.announce(
                        b.get("text", ""), signal=b.get("signal", "alert"),
                        urgent=bool(b.get("urgent"))),
        "/brief":    lambda q, b: ambient.deliver_brief(),
        "/presets/apply":   lambda q, b: presets.apply(b["name"],
                                                       room=b.get("room")),
        "/presets/capture": lambda q, b: presets.capture(
                        b["label"], desc=b.get("desc", ""),
                        name=b.get("name"), tv=b.get("tv"), room=b.get("room")),
        "/presets/save":    lambda q, b: presets.upsert(b),
        "/presets/delete":  lambda q, b: presets.delete(b["name"]),
        "/presets/reorder": lambda q, b: presets.reorder(b["names"]),
        "/timers/set":    lambda q, b: timers.set_timer(
                        minutes=b.get("minutes"), at=b.get("at"),
                        label=b.get("label", "")),
        "/timers/cancel": lambda q, b: timers.cancel(b.get("which", "all")),
        "/dashboard/tasks/add": lambda q, b: dashboard.add_task(
                        b.get("text", b.get("task", ""))),
        "/dashboard/tasks/done": lambda q, b: dashboard.complete_task(
                        b.get("which", b.get("task", ""))),
    },
}


# A client that walks away mid-response. The stage, the phone and the room
# simulator all sit on long polls, so this is the single most common way a
# request ends here. It is not an error and it never reaches the log.
GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)
# The largest JSON body a route takes. The stage's 4K photograph rides in as
# base64 (a few MB); everything else is far smaller.
MAX_POST_BYTES = 16 * 1024 * 1024
# How long a connection may sit with nothing arriving or leaving. A long
# poll waits in the handler, not on the socket, so it is not cut by this.
# Without it a client that connected and sent nothing (a phone dropping off
# the Wi-Fi, or anyone on the LAN) held a thread for the life of the server.
SOCKET_IDLE_S = 120


class QuietHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that does not print a traceback when a client
    disconnects. Without this, every locked phone screen wrote a two-deep
    stack trace into homectl.log and buried the real errors."""

    # The default, 5, resets some of the 12 logos the phone asks for at once.
    request_queue_size = 64

    def handle_error(self, request, client_address) -> None:
        if issubclass(sys.exc_info()[0] or Exception, GONE):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = "homectl/1.0"
    timeout = SOCKET_IDLE_S

    QUIET_PATHS = ("/tv/state", "/screen", "/dev/room", "/tvos/api/strip/frame", "/tvos/api/standby/strip",
                   "/tvos/api/videosync/frame", "/tvos/api/videosync/page", "/island/live", "/island/at", "/island/town")

    def log_message(self, fmt, *args):
        # The stage polls a couple of paths several times a second. Logging
        # those buries everything worth reading.
        line = fmt % args
        if any(f" {path}" in line for path in self.QUIET_PATHS):
            return
        # A page opened as /app?token=... would otherwise write the control
        # token into the log with every request. The words of a search
        # (/youtube/search?q=..., asked at every few letters he types) stay
        # out the same way: names only, never the text typed.
        line = re.sub(r"\b(token|q|query|search_query)=[^ &\"]+", r"\1=***", line)
        sys.stderr.write(f"{self.log_date_time_string()} {line}\n")

    def _reply(self, code: int, payload) -> None:
        body = json.dumps(payload, indent=2, default=str).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except GONE:
            # The phone locked, the stage reloaded, or a long-poll was
            # abandoned. There is no one left to reply to, so writing is not
            # an error and must not become one for the caller.
            self.close_connection = True

    def _page_denied(self, path: str) -> None:
        """Turn a caller away in words that fit the caller.

        Two different people are refused here. A client on the wifi is
        missing the token, and a token is a thing it can go and get. Someone
        who arrived through the public door has already signed in with
        Google and can fix nothing: the gate said yes and this room's own
        list said no. That person used to be handed JSON telling them to
        append a secret they will never have. Megan read exactly that on her
        phone on 2026-09-06, which is the whole reason this method exists.

        So name her, name the one person who can change it, and stop. The
        list itself stays where it is: this is only the wording of a no.
        """
        if not self._proxied():
            return self._reply(401, {
                "ok": False,
                "error": "this page carries the control token, so the "
                         "token is needed to fetch it: open "
                         f"{path}?token=<HOMECTL_TOKEN>"})
        # Her own address, echoed back so she can see which account signed
        # in -- the usual cause is the wrong one of several Google accounts.
        who = (self._sso().strip()
               .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
        signed = (f"You are signed in as <b>{who}</b>." if who
                  else "You are signed in.")
        body = ("<!doctype html><meta charset=utf-8>"
                "<meta name=viewport content=\"width=device-width,"
                "initial-scale=1\"><title>Jarvis</title>"
                "<style>html{background:#000;color:#eee;"
                "font:17px/1.5 -apple-system,system-ui,sans-serif}"
                "body{margin:0;min-height:100vh;display:flex;"
                "align-items:center;justify-content:center;padding:28px}"
                "div{max-width:22em;text-align:center}"
                "h1{font-size:19px;margin:0 0 14px}"
                "p{margin:0 0 10px;color:#aaa}b{color:#eee;"
                "font-weight:600;word-break:break-all}</style>"
                f"<div><h1>Jarvis is Chris's room.</h1><p>{signed} "
                "That is not on the list of people this room answers to, so "
                "there is nothing here for you to open.</p>"
                "<p>Chris can add you. Nobody else can.</p></div>").encode()
        try:
            # 403, not 401: we know who this is, and the answer is still no.
            # A 401 would invite the browser to try another credential.
            self.send_response(403)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except GONE:
            self.close_connection = True

    def _serve_app(self, name: str = "index.html",
                   token: str | None = None) -> bool:
        """Serve a phone page with the token baked in.

        A guest's page gets an empty one. His requests are authorised by the
        Google gate's own header, which Caddy puts on and a client cannot,
        so he needs no token; handing him one would give him the very routes
        the gate refuses him.
        """
        page = config.APP_DIR / "web" / name
        if not page.exists():
            return False
        baked = self._baked_token() if token is None else token
        body = page.read_text().replace("__TOKEN__", baked).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        return True

    def _serve_tvos(self, name: str, stage: bool = False) -> None:
        """A bedroom TV page (the launcher or light sync), filled in: where
        its API is, which room it is, and the token. The phone remote for
        both rooms is web/remote.html (_serve_remote)."""
        text = (config.APP_DIR / "tvos" / name).read_text()
        for key, value in (("__TVOS_API__", "/tvos/api"),
                           ("__TVOS_ASSETS__", "/tvos"),
                           ("__TVOS_ROOM__", "Bedroom"),
                           ("__TVOS_PAIRING__", "0"),
                           ("__TVOS_TITLE__", "Jarvis TV"),
                           ("__TVOS_BRIDGE__", '<script src="/tvos/bridge.js" defer></script>'
                            if stage else ""),
                           ("__TOKEN__", self._baked_token())):
            text = text.replace(key, value)
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_welcome(self) -> None:
        """The welcome tour (web/welcome.html): how a friend staying over
        uses the living room remote. Pictures and words only; nothing in it
        reaches a light or a TV."""
        text = (config.APP_DIR / "web" / "welcome.html").read_text()
        text = text.replace("__REMOTE_VERSION__", _remote_version())
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _serve_remote(self, room: str, locked: bool = False) -> None:
        """The phone remote (web/remote.html), for both rooms.

        One page. The room picker at its top switches rooms without a
        reload, so the address only says which room opens first: /remote is
        the bedroom, /living-room/ the living room. The living room's TV is
        reached through livingroom_gateway; its lights, looks, wallpaper and
        TJ's feeder live on this machine, so they are called here directly
        and keep working while the P3 is off.

        `locked` is a guest's copy: the room is fixed to `room`, the page
        holds no token (the gate's own header authorises his requests, as on
        web/livingroom.html), and nothing about the other room is in it."""
        text = (config.APP_DIR / "web" / "remote.html").read_text()
        if locked or ISLAND_PLAYERS.get(sso_role(self._sso()) if self._proxied() else OWNER) is None:
            # Smiski Island is the owner's (ISLAND_PLAYERS). A guest never
            # sees its button.
            text = re.sub(r"<!--island-->.*?<!--/island-->", "", text, flags=re.S)
        # The house guests' list is the owner's; the tour link is a guest's.
        text = re.sub(r"<!--owner-->.*?<!--/owner-->" if locked else r"<!--guest-->.*?<!--/guest-->",
                      "", text, flags=re.S)
        if locked and self._proxied() and house_guest(self._sso()):
            # House guests get the living room remote, never TJ's feeder.
            text = text.replace('<body ', '<body data-guest="1" ', 1)
        for key, value in (("__REMOTE_ROOM__", room),
                           ("__REMOTE_LOCK__", room if locked else ""),
                           ("__REMOTE_VERSION__", _remote_version()),
                           ("__REMOTE_BOOT__", _remote_boot(room if locked else None)),
                           ("__TOKEN__", "" if locked else self._baked_token())):
            text = text.replace(key, value)
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _serve_live(self) -> None:
        """The room as video: every new live.jpg, down one open connection.

        multipart/x-mixed-replace is the oldest trick in the camera book and
        the only moving picture that needs no player, no second daemon and no
        port of its own: an <img> holds the connection open and repaints on
        every part. The lag is the camera's own, about two seconds, where
        asking for a still once a second through the tunnel was ten and grew.

        The loop sends a frame only when the file's mtime moves, so a phone
        watching costs one read per frame written and nothing in between.
        """
        live = CAM_ROOT / LIVE_JPG
        try:
            seen = live.stat().st_mtime_ns
        except OSError:
            return self._reply(404, {"ok": False,
                                     "error": "the camera has no picture"})
        self.send_response(200)
        self.send_header("Content-Type",
                         f"multipart/x-mixed-replace; boundary={LIVE_BOUNDARY}")
        self.send_header("Cache-Control", "no-store")
        # Nothing between here and the phone may hold frames back waiting for
        # a buffer to fill: a stream that arrives in bursts is worse to watch
        # than the still it replaced.
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        started = time.time()
        last_frame = started
        seen = 0
        try:
            while time.time() - started < LIVE_MAX_S:
                try:
                    stamp = live.stat().st_mtime_ns
                except OSError:
                    stamp = 0
                if stamp and stamp != seen:
                    seen = stamp
                    blob = live.read_bytes()
                    if whole_jpeg(blob):
                        last_frame = time.time()
                        head = (f"--{LIVE_BOUNDARY}\r\n"
                                f"Content-Type: image/jpeg\r\n"
                                f"Content-Length: {len(blob)}\r\n\r\n")
                        self.wfile.write(head.encode())
                        self.wfile.write(blob)
                        self.wfile.write(b"\r\n")
                        continue
                # The eye stopped writing. Hang up rather than hold a dead
                # connection open: the page falls back to the last still and
                # says so, which is the true state of the room.
                if time.time() - last_frame > LIVE_IDLE_S:
                    break
                time.sleep(LIVE_POLL_S)
        except GONE:
            # He closed the sheet, or the phone went to sleep. Normal.
            pass
        self.close_connection = True

    def _serve_clip(self, name: str) -> None:
        """One clip, with HTTP ranges, streamed a megabyte at a time.

        A ten minute clip is about 60 MB. Read whole, that is 60 MB of
        memory per viewer and a phone that cannot seek; streamed in ranges
        it is what <video> on an iPhone actually asks for. The server is
        threaded, so a slow download blocks nothing else in the room.
        """
        clip = clip_path(name)
        if clip is None:
            return self._reply(404, {"ok": False, "error": "no such clip"})
        # The newest clip is still being written; a cached copy of it would
        # be a shorter clip than the one on disk.
        self._send_mp4(clip, "no-store")

    def _send_jpeg(self, still: Path, kind: str = "image/jpeg", cache: str = "max-age=86400") -> None:
        """A small still, kept by the phone for a day. A picture theme's
        backdrop goes out the same way, kept five minutes."""
        body = still.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_mp4(self, clip: Path, cache: str) -> None:
        """An MP4 file with HTTP ranges, a megabyte at a time (_serve_clip)."""
        size = clip.stat().st_size
        try:
            span = byte_range(self.headers.get("Range", ""), size)
        except ValueError:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        first, last = span if span else (0, size - 1)
        length = last - first + 1
        self.send_response(206 if span else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(max(length, 0)))
        if span:
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Cache-Control", cache)
        self.end_headers()
        try:
            with clip.open("rb") as fh:
                fh.seek(first)
                left = length
                while left > 0:
                    chunk = fh.read(min(CLIP_CHUNK, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except GONE:
            # The viewer scrubbed or closed the player. Normal.
            self.close_connection = True

    def _sent_token(self, query: dict) -> str:
        sent = self.headers.get("Authorization", "")
        if sent.startswith("Bearer "):
            return sent[7:]
        return str(query.get("token", ""))

    def _proxied(self) -> bool:
        """Did this arrive through the Mini's Caddy rather than straight at
        the port? Caddy always sets X-Forwarded-For, and only the machine
        itself can be 127.0.0.1, so nothing on the wifi can pretend to be the
        proxy. A forged header from the LAN leaves the client on the ordinary
        token rule, where it started."""
        return (bool(self.headers.get("X-Forwarded-For"))
                and _loopback(self.client_address[0]))

    def _sso(self) -> str:
        """The person the Google gate says is on the other side. Caddy strips
        any copy the client sent before the gate runs, so this is the gate's
        word, not the caller's."""
        return self.headers.get(SSO_HEADER, "")

    def _device(self) -> str | None:
        """The iPhone app's device name, if it sent a current device key
        straight to this port from the Wi-Fi. Never through Caddy: a request
        from the public door is judged on the Google login and nothing else."""
        if not hasattr(self, "_device_name"):
            self._device_name = None
            if not self._proxied() and devices.on_wifi(self.client_address[0]):
                key = self.headers.get(devices.HEADER, "")
                # A cookie rides along on any request, even one another site
                # starts. remote.js marks its POSTs with X-Jarvis-Remote, which
                # a page on another site cannot add without asking first.
                if (not key and (self.command != "POST"
                                 or self.headers.get("X-Jarvis-Remote") == "1")):
                    from http.cookies import SimpleCookie
                    jar = SimpleCookie()
                    try:
                        jar.load(self.headers.get("Cookie", ""))
                    except Exception:
                        pass
                    key = jar[devices.COOKIE].value if devices.COOKIE in jar else ""
                self._device_name = devices.check(key)
        return self._device_name

    def _by_device(self) -> bool:
        return self._device() is not None

    def _door(self, query: dict) -> str:
        """Where an authorised request came from, as the pilot's yes needs it.

        "local": a process on this machine, straight at the port (the ear,
        the live session). "owner": Chris's own page or app from anywhere
        else, signed in a way a page on another site cannot borrow (the
        remote's header or the token through the public door; the token or a
        device key on the Wi-Fi). "" for anyone else, a guest among them."""
        if self._proxied():
            if sso_role(self._sso()) != OWNER:
                return ""
            if (self.headers.get("X-Jarvis-Remote") == "1"
                    or (TOKEN and self._sent_token(query) == TOKEN)):
                return "owner"
            return ""
        if _loopback(self.client_address[0]):
            return "local"
        return "owner"

    def _serve_town(self) -> None:
        """GET /island/town: the one town as it goes, down one open connection.

        Each line the town writes (homectl/island_town.py) goes out as one
        server-sent event, so nothing between here and the page holds it
        back. The connection ends when the town stops, and the page then
        runs its own town and asks again."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            for line in ISLAND_TOWN.watch():
                self.wfile.write(b"data: " + line + b"\n\n")
        except OSError:
            pass   # the page closed, or the phone went to sleep
        self.close_connection = True

    def _island_web_file(self, file: Path, kind: str) -> None:
        """The island's script or style through the public door (/island/play).

        Tagged with its version: a browser that has it asks with the tag and
        gets 304 and no body. Cloudflare marks a tag it compresses as weak
        (W/), so the tag is matched without that mark."""
        tag = _island_web_tag(file)
        sent = [t.strip().removeprefix("W/") for t in (self.headers.get("If-None-Match") or "").split(",")]
        if tag in sent:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", "private, no-cache")
            self.end_headers()
            return
        zipped = "gzip" in (self.headers.get("Accept-Encoding") or "")
        body = _island_gzipped(file, tag) if zipped else file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("ETag", tag)
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("Content-Security-Policy", GAME_CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _island_player(self) -> str | None:
        """The island player this caller is (ISLAND_PLAYERS), or None: a
        person the page rules let in and the island names. An island
        friend is let in by name: no page of the house is his."""
        if self._island_guest():
            return island_player(ISLAND_GUEST, self._sso())
        if not page_allowed(self.client_address[0], self._sent_token(getattr(self, "_query", {})),
                            self._proxied(), self._sso(), self._by_device()):
            return None
        return ISLAND_PLAYERS.get(sso_role(self._sso()) if self._proxied() else OWNER)

    def _island_guest(self) -> bool:
        """Is this a friend of the island, through the public door?"""
        return self._proxied() and sso_role(self._sso()) == ISLAND_GUEST

    def _baked_token(self) -> str:
        """The token a page carries. A page fetched with a device key carries
        none: its requests send the key's cookie instead, so forgetting the
        device shuts it out, which a copy of the token would not. An island
        friend's page carries none either: the token opens the whole house,
        and the gate's own header authorises his requests."""
        if self._island_guest():
            return ""
        if self._by_device() and self._sent_token(getattr(self, "_query", {})) != TOKEN:
            return ""
        return TOKEN

    def _authorised(self, path: str, query: dict) -> bool:
        return api_allowed(path, self.client_address[0],
                           self._sent_token(query),
                           self._proxied(), self._sso(), self._by_device())

    def _handle(self, method: str) -> None:
        from urllib.parse import parse_qs, urlparse
        parsed = urlparse(self.path)
        # The bare root is the app, because that is what typing the address
        # into a phone means. It used to default to /health, which made the
        # "/" entry in the page list below dead code and answered Chris's
        # first visit to jarvis.leveragedxlabs.com with a JSON health blob.
        # Nothing depends on the old default: the watchdog asks for /health
        # by name, and so does every tool.
        path = parsed.path.rstrip("/") or "/"
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        self._query = query
        # One request per handler instance is not true under keep-alive, so
        # the device answer from the last request must not carry over.
        self.__dict__.pop("_device_name", None)

        # Who is home (homectl/presence.py). The one path Caddy lets past the
        # Google gate, for a phone Shortcut that cannot sign in to Google. Its
        # own key is the lock, and that key opens nothing but this.
        if path == "/presence/report":
            return self._presence_report(method)
        # The invite link: the other path Caddy lets past the Google gate.
        # Its code is the lock, and it only adds a house guest.
        if path.startswith("/join/"):
            return self._join(method, path[len("/join/"):])

        # The face clips for /os, packed into web/face/ by tools/facegen.py.
        # A prefix rule rather than six STATIC_FILES entries, and the name is
        # matched against the known states so the path cannot walk anywhere:
        # this route is unauthenticated, like the pages that use it.
        if method == "GET" and path.startswith("/face/"):
            name = path[len("/face/"):]
            clip = config.APP_DIR / "web" / "face" / name
            if name in {f"{s}.mp4" for s in
                        ("idle", "listening", "thinking", "speaking",
                         "wake", "sleep")} and clip.exists():
                body = clip.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(body)
                return
            # A missing clip is normal, not an error: the page falls back to the
            # CSS orb, which is the whole reason that orb still exists.
            return self._reply(404, {"ok": False, "error": f"no clip {name}"})

        # The TV OS screens (tvos/), shared with the living room. The script
        # and the style carry nothing secret and are open like the icons; the
        # two pages carry the token and pass the ordinary page rule. The home
        # screen is what the stage's own browser panel loads, from loopback.
        # The one-colour logo a theme paints in its own ink
        # (tools/logo_marks.mjs), the same rule as the brand logo below.
        if method == "GET" and path.startswith("/tvos/logos/marks/"):
            name = path.removeprefix("/tvos/logos/marks/")
            if not name.endswith(".png") or name[:-4] not in tvos_mod.BY_ID:
                return self._reply(404, {"ok": False, "error": "unknown app logo"})
            asset = config.APP_DIR / "livingroom" / "public" / "logos" / "marks" / name
            if not asset.is_file():
                return self._reply(404, {"ok": False, "error": "missing app logo"})
            body = asset.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and path.startswith("/tvos/logos/"):
            name = path.removeprefix("/tvos/logos/")
            if not name.endswith(".svg") or name[:-4] not in tvos_mod.BY_ID:
                return self._reply(404, {"ok": False, "error": "unknown app logo"})
            asset = config.APP_DIR / "livingroom" / "public" / "logos" / name
            if not asset.is_file():
                return self._reply(404, {"ok": False, "error": "missing app logo"})
            body = asset.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(body)))
            # A logo does not change, and the phone shows up to 32 of them
            # (800 KB) each time its list of apps is drawn. Kept for a day.
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and path.startswith("/games") and (found := _game_file(path)):
            # Only the TV app on this machine gets these. Through the public
            # door, or from the wifi, there is no such page. The island's
            # script and style are the exception: /island/play loads them
            # too, for a player.
            web = path in ISLAND_WEB_FILES and self._island_player() is not None
            if (not web and (self._proxied() or not _loopback(self.client_address[0]))) or not found[0].is_file():
                return self._reply(404, {"ok": False, "error": "No such page."})
            if web and self._proxied():
                return self._island_web_file(*found)
            body = found[0].read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", found[1])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             ISLAND_CSP if found[0].name == "island.html"
                             else MINECRAFT_CSP if found[0] == MINECRAFT_PAGE else GAME_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and path in TVOS_ASSETS:
            asset = config.APP_DIR / "tvos" / path.removeprefix("/tvos/")
            body = _media_script().encode() if path == "/tvos/media.js" else asset.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", TVOS_ASSETS[path])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and path.startswith("/tvos/video/"):
            # The screensaver's Smiski clips (tvos/standby.js). WebKit plays
            # a <video> only from a server that answers byte ranges.
            name = path.removeprefix("/tvos/video/")
            asset = TVOS_VIDEO_DIR / name
            if TVOS_STILL.match(name) and asset.is_file():
                return self._send_jpeg(asset)
            if not TVOS_VIDEO.match(name) or not asset.is_file():
                return self._reply(404, {"ok": False, "error": "unknown video"})
            return self._send_mp4(asset, "max-age=300")
        if method == "GET" and path.startswith("/tvos/themes/"):
            name = path.removeprefix("/tvos/themes/")
            asset = THEMES_DIR / name
            if THEME_THUMB.match(name) and asset.is_file():
                return self._send_jpeg(asset)
            if THEME_POSTER.match(name) and asset.is_file():
                return self._send_jpeg(asset, "image/jpeg", "max-age=3600")
            if THEME_PICTURE.match(name) and asset.is_file():
                if name.endswith(".mp4"):
                    return self._send_mp4(asset, "max-age=300")
                return self._send_jpeg(asset, "image/png" if name.endswith(".png") else "image/jpeg", "max-age=300")
            if not THEME_FILE.match(name) or not asset.is_file():
                return self._reply(404, {"ok": False, "error": "unknown theme"})
            body = asset.read_bytes()
            kind = {"html": "text/html", "js": "text/javascript", "css": "text/css"}[name.rsplit(".", 1)[1]]
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", THEME_CSP)
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and (path in ISLAND_ASSETS or path in ISLAND_ART):
            art = ISLAND_ART.get(path)
            body = (art or config.APP_DIR / "web" / path.lstrip("/")).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ISLAND_ASSETS.get(path, "text/javascript; charset=utf-8"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        # Smiski Island's phone page: the owner's, like the remote, with the
        # token baked in. ISLAND_PLAYERS decides who plays, as on its routes.
        if method == "GET" and path == "/island":
            if not self._island_guest() and not page_allowed(
                    self.client_address[0], self._sent_token(query),
                    self._proxied(), self._sso(), self._by_device()):
                return self._page_denied(path)
            if ISLAND_PLAYERS.get(sso_role(self._sso()) if self._proxied() else OWNER) is None:
                return self._reply(403, {"ok": False, "error": "The island is not open to you yet."})
            body = (config.APP_DIR / "web" / "island.html").read_text() \
                .replace("__TOKEN__", self._baked_token()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)
            return
        # Smiski Island itself on a phone or a computer, away from the TV
        # (Chris, 2026-10-08): the TV's island page, for a player. It carries
        # the token and the player's id, reads the saved island itself, and
        # takes its own stick, Do and keys (design/village/app.js, web mode).
        if method == "GET" and path == "/island/play":
            who = self._island_player()
            if who is None:
                if not page_allowed(self.client_address[0], self._sent_token(query),
                                    self._proxied(), self._sso(), self._by_device()):
                    return self._page_denied(path)
                return self._reply(403, {"ok": False, "error": "The island is not open to you yet."})
            page = GAMES_DIR / "island.html"
            if not page.is_file():
                return self._reply(404, {"ok": False, "error": "No such page."})
            meta = (f'<meta name="island-token" content="{html.escape(self._baked_token())}">\n'
                    f'<meta name="island-who" content="{html.escape(who)}">\n'
                    # A pinch is the island's, not the page's, and the hands
                    # keep clear of the iPhone's rounded corners.
                    '<meta name="viewport" content="width=device-width,initial-scale=1,'
                    'maximum-scale=1,user-scalable=no,viewport-fit=cover">\n'
                    '<meta name="apple-mobile-web-app-capable" content="yes">\n'
                    '<meta name="theme-color" content="#1479f2">\n</head>')
            body = page.read_text().replace("</head>", meta, 1).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", ISLAND_WEB_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return
        if method == "GET" and path in REMOTE_ASSETS:
            body = (config.APP_DIR / "web" / path.lstrip("/")).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", REMOTE_ASSETS[path])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control",
                             "public, max-age=31536000, immutable"
                             if query.get("v") == _remote_version() else "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        # The site IS the remote (Chris, 2026-10-01): the bare address lands
        # an owner on the phone remote (web/remote.html). /living-room/ opens
        # the same page on the living room, and so does `?room=livingroom`,
        # the address a phone may have saved from the first version.
        # The old phone panel stays at /app for what the remote does not do
        # yet (the camera, settings, money). A guest typing the bare address
        # was sent to his own page above, before this.
        guest_at_the_door = (path == "/" and self._proxied()
                             and sso_role(self._sso()) in GUEST_ROLES)
        # A guest with the living room remote (Aaron, 2026-10-06). Every
        # address he may have saved lands on it, and it is served fixed to
        # the living room, with no token in it.
        if (method == "GET" and self._proxied()
                and sso_role(self._sso()) == LIVING_ROOM_REMOTE):
            # A friend staying over sees the welcome tour once, the first
            # time they open the remote (Chris, 2026-11-20).
            if path == "/welcome":
                return self._serve_welcome()
            if (path in ("/", "/app", "/remote", "/livingroom", "/living-room", "/living-room/remote")
                    and house_guest(self._sso()) and not HOUSE_GUESTS.welcomed(self._sso())):
                self.send_response(302)
                self.send_header("Location", "/welcome")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path in ("/living-room", "/living-room/remote"):
                return self._serve_remote("living", locked=True)
            if path in ("/", "/app", "/remote", "/livingroom"):
                self.send_response(302)
                self.send_header("Location", "/living-room/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        if (method == "GET" and not guest_at_the_door
                and path in ("/", "/remote", "/tvos/home", "/stage", "/tvos/lightsync",
                             "/living-room", "/living-room/remote")):
            if not page_allowed(self.client_address[0], self._sent_token(query),
                                self._proxied(), self._sso(), self._by_device()):
                return self._page_denied(path)
            if path == "/tvos/lightsync":
                return self._serve_tvos("lightsync.html")
            if path in ("/", "/remote", "/living-room", "/living-room/remote"):
                living = path.startswith("/living-room") or query.get("room") == "livingroom"
                return self._serve_remote("living" if living else "bedroom")
            # /stage is what BurseStage.app opens. Since 2026-09-30 that is
            # the launcher itself, with the bridge to the app's panel in it;
            # the old stage (web/os.html) still answers /tv and /os.
            return self._serve_tvos("home.html", stage=path == "/stage")

        # The welcome tour, for the owner to look at what a guest sees.
        if method == "GET" and path == "/welcome" and not guest_at_the_door:
            if not page_allowed(self.client_address[0], self._sent_token(query),
                                self._proxied(), self._sso(), self._by_device()):
                return self._page_denied(path)
            return self._serve_welcome()

        if method == "GET" and path in STATIC_FILES:
            asset = config.APP_DIR / "web" / path.lstrip("/")
            if asset.exists():
                body = asset.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", STATIC_FILES[path])
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(body)
                return
            return self._reply(404, {"ok": False, "error": f"{path} missing"})

        # Aaron typing the bare address gets his own room, not a refusal.
        # The door is shared, so the address is shared; what differs is where
        # it lands you.
        if (method == "GET" and path in ("/", "/app") and self._proxied()
                and sso_role(self._sso()) in GUEST_ROLES):
            self.send_response(302)
            self.send_header("Location", "/livingroom")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if method == "GET" and path in ("/app", "/mic", "/jarvis",
                                        "/tv", "/room-sim", "/os",
                                        "/weather-page", "/2048-page", "/shop"):
            # Two pages carry no token and control nothing: the room's own
            # 2048 and the pretend shop. The panel loads them with no
            # header, and a token in their address would end up in a read
            # the pilot's model sees.
            public = path in ("/2048-page", "/shop")
            if not public and not page_allowed(self.client_address[0],
                                               self._sent_token(query),
                                               self._proxied(), self._sso(), self._by_device()):
                return self._page_denied(path)
            page = {"/mic": "mic.html", "/jarvis": "jarvis.html",
                    # One stage page. The OS (built from ui/ into one
                    # self-contained file, no build step on the Mini) renders
                    # every kind now, so /stage, /tv and /os are the same
                    # screen: the appliance loads /stage, old bookmarks and
                    # the kiosk land on /tv, and both get the real thing.
                    "/tv": "os.html",
                    "/room-sim": "room.html",
                    "/weather-page": "weather.html",
                    # The room's own 2048 (design/BROWSER.md, Part 5) and
                    # the pretend shop the buying ceremony is proved on.
                    "/2048-page": "2048.html",
                    "/shop": "shop.html",
                    "/os": "os.html"}.get(
                        path, "index.html")
            if self._serve_app(page):
                return
            return self._reply(404, {"ok": False, "error": f"web/{page} missing"})

        # Aaron's page. Served to him through the public door, and to Chris
        # on the ordinary rule so he can see what his roommate sees. It is a
        # separate file from the app on purpose: the app's page is a key ring,
        # and this one has a single key on it.
        if method == "GET" and path == "/livingroom":
            role = sso_role(self._sso()) if self._proxied() else None
            if role in GUEST_ROLES:
                if self._serve_app("livingroom.html", token=""):
                    return
                return self._reply(404, {"ok": False,
                                         "error": "web/livingroom.html missing"})
            if not page_allowed(self.client_address[0],
                                self._sent_token(query),
                                self._proxied(), self._sso(), self._by_device()):
                return self._page_denied(path)
            if self._serve_app("livingroom.html"):
                return
            return self._reply(404, {"ok": False,
                                     "error": "web/livingroom.html missing"})

        if not self._authorised(path, query):
            return self._reply(401, {"ok": False, "error": "bad or missing token"})

        # A press the Wi-Fi line may already have carried (homectl/rtc.py).
        # The page sends one through the door only after the line went quiet,
        # and the copy that arrives second is answered without running.
        press = self.headers.get(rtc.PRESS_HEADER, "")
        if (method == "POST" and path in rtc.PRESS_PATHS
                and rtc.PRESS_ID.fullmatch(press) and not rtc.claim(press)):
            self._drain()
            return self._reply(200, {"ok": True, "message": "Sent", "again": True})
        if path.startswith("/rtc/"):
            return self._rtc_route(method, path)

        # The phone remote reaches the P3 through this same door: the owner,
        # and a guest with the living room remote (REMOTE_PATHS). The gate
        # above already refused everyone else.
        if path == "/living-room" or path.startswith("/living-room/"):
            from homectl import livingroom_gateway
            player = ISLAND_PLAYERS.get(sso_role(self._sso()) if self._proxied() else OWNER) is not None
            return livingroom_gateway.serve(self, path, method, after_actions=_living_after,
                                            watch=_living_watch,
                                            refuse=lambda body: _island_refused(body, player),
                                            local=_living_volume, patch=_living_status_volume)

        # A guest is confined to one room. Two things get forced into his
        # request: the room, so "all" cannot mean the apartment, and strict,
        # so naming a light in another room is refused rather than helpfully
        # found. The query can be done here; the body is not read until
        # further down, and is clamped the moment it is.
        here = sso_role(self._sso()) if self._proxied() else None
        # Only the server may say who this is. A client sending ?role=owner
        # would change nothing that matters, because api_allowed is the gate
        # and not this, but a page drawing buttons off a forged answer is a
        # confusing way to find that out.
        query.pop("role", None)
        if here:
            query["role"] = here
        # The same for the door a request came through. The pilot's yes reads
        # it (`_pilot_yes`, `_ask_door`), and neither the body nor the address
        # may name it: this overwrites any ?door= the client sent.
        query["door"] = self._door(query)
        # Smiski Island: the server names the player, never the page. A test
        # player and a test clock count only in the dev profile, from this
        # machine, straight at the port.
        if path.startswith("/island/"):
            sent_as, sent_at = query.pop("as", None), query.pop("at", None)
            query.pop("now", None)
            player = island_player(here or OWNER, self._sso() if here else "")
            if player is None:
                self._drain()
                return self._reply(403, {"ok": False, "error": "The island is not open to you yet."})
            if method == "POST" and self._proxied() and self.headers.get("X-Jarvis-Remote") != "1":
                # The Google cookie rides on a post another site starts.
                self._drain()
                return self._reply(403, {"ok": False, "error": "Use the island page."})
            if devmode.ACTIVE and _loopback(self.client_address[0]) and not self._proxied():
                player = sent_as or player
                if sent_at:
                    query["now"] = sent_at
            query["player"] = player
        confined = guest_room(here)
        if confined:
            query["room"] = confined
            query["guest"] = "1"
            # The intercom reads its room from the address.
            query["to"] = REMOTE_KEY[confined]

        # The photograph the stage takes of itself, straight through as
        # bytes. Behind the token, like every other page that can see the
        # room. `/tv/report` says what the appliance believes it is showing;
        # this is the picture, and the two disagreeing is the whole reason it
        # exists. Its age comes from the file, not from a field the writer
        # chose, so a stopped app reads as stale rather than as fresh.
        # The deck's photograph, fetched by the room and handed to the page
        # from its own origin. The page samples the picture for the TV glow,
        # and a canvas may only read pixels from an image it is allowed to:
        # picsum sends no CORS header, so the picture comes through here.
        # Only the photo hosts the deck uses; this is not a proxy.
        if method == "GET" and path == "/island/town":
            return self._serve_town()

        if method == "GET" and path == "/photo":
            src = str(query.get("src") or "")
            try:
                body, ctype = _fetch_photo(src)
            except ValueError as e:
                return self._reply(400, {"ok": False, "error": str(e)})
            except Exception as e:
                return self._reply(502, {"ok": False, "error": f"photo: {e}"})
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(body)
            return


        # The camera, read only. guard.py writes the folder; the phone reads
        # it here, behind the same token or Google login as every other view
        # of the room. Two days of the bedroom are on the other side of
        # this, which is why none of it is in STATIC_FILES.
        if method == "GET" and path == "/cam":
            return self._reply(200, cam_report())

        if method == "GET" and path == "/cam/report.csv":
            body = cam_report_csv()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="camera-report.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if method == "GET" and path == "/cam/snap.jpg":
            try:
                body = (CAM_ROOT / "snap.jpg").read_bytes()
            except OSError:
                return self._reply(404, {"ok": False,
                                         "error": "the camera has no picture"})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if method == "GET" and path == "/cam/live.mjpg":
            return self._serve_live()

        if method == "GET" and path == "/cam/clip":
            return self._serve_clip(str(query.get("name") or ""))

        # Hold-to-talk. The phone posts what it recorded while the button
        # was down: raw 16 kHz mono 16-bit PCM, no container, so nothing here
        # has to decode anything. The words come from ears.py, which is the
        # only process in the house with a speech model in it; after that
        # this is an ordinary question, answered by the same router the text
        # box on the Talk screen already uses.
        #
        # This is what makes the camera microphone optional. With the room
        # microphone off, nothing in the bedroom is listening, and Chris can
        # still say a sentence by holding a button.
        if method == "POST" and path == "/listen":
            if self._proxied() and self.headers.get("X-Jarvis-Remote") != "1" \
                    and not self.headers.get("Authorization"):
                # Through the public door the Google cookie signs the
                # request, so only a page of ours may post a voice: another
                # site cannot add either header.
                self._drain()
                return self._reply(403, {"ok": False, "error": "Use the Jarvis remote."})
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return self._reply(400, {"ok": False,
                                         "error": "no audio was posted"})
            if length > LISTEN_MAX_BYTES:
                # Hang up rather than read a clip this size to throw it away.
                # The body is still arriving, and leaving it in the socket
                # would make the next request start halfway through somebody's
                # audio.
                self.close_connection = True
                return self._reply(413, {
                    "ok": False,
                    "error": f"that clip is {length // 32000}s; "
                             f"{int(LISTEN_MAX_BYTES // 32000)}s is the cap"})
            pcm = self.rfile.read(length)
            # Where the answer comes out, on the phone's own terms: the same
            # "Answer on the TV" switch the typed question obeys.
            speak = str(query.get("speak", "")) in ("1", "true", "yes")
            try:
                heard = listen.transcribe(pcm)
            except listen.NotHeard as e:
                return self._reply(200, {"ok": False, "heard": "",
                                         "error": str(e)})
            if not heard:
                # Parakeet answers a silent clip with an empty string, and an
                # empty answer on the phone reads as a dead app. Say what
                # happened instead of asking the router to answer nothing.
                return self._reply(200, {
                    "ok": False, "heard": "",
                    "error": "nothing was said; hold the button while you talk"})
            # The room the phone's remote is on (the Ask button sends it).
            # A light or a look with no room named means that room.
            room = _listen_room(query.get("room"))
            try:
                with config.asked_from(fx_mod.ROOM_NAMES[room]):
                    result = ask(heard, speak=speak)
            except Exception as e:
                return self._reply(200, {"ok": False, "heard": heard,
                                         "room": room, "error": str(e)})
            out = {**result, "heard": heard, "room": room}
            if query.get("show") in ("1", "true", "yes"):
                out["tv"] = _answer_on_tv(heard, result, room)
            return self._reply(200, out)

        # The intercom (homectl/fx.py). The phone posts what it recorded
        # while the button was down, the same raw 16 kHz PCM hold-to-talk
        # sends, with the room and the voice in the address. The bedroom's TV
        # page fetches its clip back by id; nothing is written to disk.
        if method == "POST" and path in ("/intercom", "/fx", "/fx/stop", "/fx/say", "/island-friends", "/house-guests", "/house-guests/invite", "/welcome/done") and self._proxied() \
                and self.headers.get("X-Jarvis-Remote") != "1":
            # Through the public door the Google cookie signs the request, so
            # only the remote page may ask: another site cannot add this header.
            self._drain()
            return self._reply(403, {"ok": False, "error": "Use the Jarvis remote."})
        if method == "POST" and path == "/welcome/done":
            # The tour's last button. Only a house guest is written down;
            # the owner looking at the tour changes nothing.
            self._drain()
            if self._proxied():
                HOUSE_GUESTS.mark_welcomed(self._sso())
            return self._reply(200, {"ok": True})
        if method == "POST" and path == "/intercom":
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                return self._reply(400, {"ok": False, "error": "No audio arrived. Hold the button while you talk."})
            if length > fx_mod.MAX_BYTES:
                self.close_connection = True
                return self._reply(413, {"ok": False,
                                         "error": f"That is longer than {fx_mod.MAX_S:g} seconds."})
            pcm = self.rfile.read(length)
            try:
                return self._reply(200, _intercom_send(pcm, query.get("to"), query.get("voice")))
            except ValueError as e:
                return self._reply(400, {"ok": False, "error": str(e)})
            except Exception as e:
                return self._reply(500, {"ok": False, "error": str(e)})

        if method == "GET" and path == "/intercom/clip":
            clip = _FX_CLIPS.get(query.get("id"))
            if not clip:
                return self._reply(404, {"ok": False, "error": "That clip is gone."})
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(clip)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(clip)
            return

        if method == "GET" and path == "/tvos/api/shot":
            jpeg, why = _tvos_shot()
            if not jpeg:
                return self._reply(409, {"ok": False, "error": why})
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(jpeg)
            return

        if method == "GET" and path == "/stage/panel-shot":
            if not _PANEL_SHOT["bytes"]:
                return self._reply(404, {"ok": False,
                                         "error": "no photograph of the panel yet",
                                         "why": "POST /stage/shot asks for one"})
            body = _PANEL_SHOT["bytes"]
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Shot-Age", f"{time.time() - _PANEL_SHOT['at']:.1f}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if method == "GET" and path == "/stage/shot":
            shot = config.APP_DIR / "BurseStage" / "shot.jpg"
            if not shot.exists():
                return self._reply(404, {"ok": False,
                                         "error": "the stage has taken no photograph",
                                         "why": "BURSE_SHOT_S=0, or the app is old"})
            body = shot.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Shot-Age", f"{time.time() - shot.stat().st_mtime:.1f}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/device/"):
            return self._device_route(method, path)

        handler = ROUTES.get(method, {}).get(path)
        if handler is None:
            known = sorted(k for m in ROUTES.values() for k in m)
            return self._reply(404, {"ok": False, "error": f"no route {method} {path}",
                                     "routes": known})
        body = {}
        if method == "POST":
            # A cap, and a 400 for a length or a body that cannot be read.
            # The read had no limit, so one post through the public door (an
            # island friend's, or anyone's with the token) could hold 100 MB
            # three times over on a Mini short of memory. The largest real
            # body is the stage's 4K photograph as base64, a few MB.
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_POST_BYTES:
                self.close_connection = True
                return self._reply(413 if length > 0 else 400,
                                   {"ok": False, "error": "That request is too large or unreadable."})
            try:
                raw = self.rfile.read(length).decode() if length else ""
            except UnicodeDecodeError:
                return self._reply(400, {"ok": False, "error": "That request is not text."})
            if raw:
                try:
                    body = json.loads(raw)
                except ValueError:
                    # Shortcuts sometimes posts form-encoded text; treat it as the text field.
                    body = {"text": raw}
        if confined and isinstance(body, dict):
            body["room"] = confined
            body["strict"] = True
        if (path in ("/feeder", "/feeder/history") and self._proxied()
                and house_guest(self._sso())):
            return self._reply(403, {"ok": False, "error": "Only Chris and Aaron can change TJ's feeder."})
        try:
            if confined:
                if not isinstance(body, dict):
                    raise ValueError("That is not a request this remote sends.")
                _living_only(path, query, body)
                return self._reply(200, _guest_view(path, handler(query, body)))
            self._reply(200, handler(query, body))
        except GONE:
            # The client hung up while the handler was still working. Nothing
            # to report and nothing to log: this is the normal end of a
            # long-poll, not a failure of the request.
            self.close_connection = True
        except KeyError as e:
            self._reply(400, {"ok": False, "error": f"missing field {e}"})
        except ValueError as e:
            # The caller asked for something that does not exist or is not
            # theirs: an unknown light, a light in a room they are confined
            # out of. That is a bad request, not a broken server, and a guest
            # page reading 500 would tell Aaron to report a fault when the
            # answer is simply no.
            self._reply(400, {"ok": False, "error": str(e)})
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            self._reply(500, {"ok": False, "error": str(e)})

    def _join(self, method: str, code: str) -> None:
        """A friend opens the invite link (GET) and sends their Gmail (POST).
        Judged on the link's code alone, wherever it came from. A good code
        adds the address to the house guests and answers where to sign in."""
        if code in ("icon.png", "consent.js") and method == "GET":
            # The page's picture (the app's icon, which is behind the gate at
            # its usual address) and the joke it opens with (web/consent.js,
            # which the welcome tour loads from here too).
            name, kind = (("icon-180.png", "image/png") if code == "icon.png"
                          else ("consent.js", "text/javascript; charset=utf-8"))
            body = (config.APP_DIR / "web" / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            # The joke can change; the icon does not.
            self.send_header("Cache-Control", "public, max-age=86400" if code == "icon.png" else "no-cache")
            self.end_headers()
            self.wfile.write(body)
            return
        if HOUSE_INVITES.too_many_misses():
            self._drain()
            return self._reply(429, {"ok": False, "error": "Too many tries. Wait a minute."})
        got = HOUSE_INVITES.open(code)
        if method == "GET":
            text = (config.APP_DIR / "web" / "join.html").read_text()
            text = text.replace("__JOIN_OPEN__", "1" if got and not HOUSE_INVITES.full(got) else "")
            body = text.encode()
            self.send_response(200 if got else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)
            return
        if method != "POST":
            self._drain()
            return self._reply(405, {"ok": False, "error": "Open the link."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= 1024:
            self.close_connection = True
            return self._reply(413, {"ok": False, "error": "Just the email address."})
        raw = self.rfile.read(length) if length else b""
        if not got:
            return self._reply(404, {"ok": False, "error": "This link has run out. Ask for a new one."})
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        who = str(body.get("email") or "").strip().lower() if isinstance(body, dict) else ""
        if not house_guests_mod.EMAIL.fullmatch(who) or len(who) > 120:
            return self._reply(400, {"ok": False, "error": "That is not an email address."})
        if sso_role(who) is None and not house_guest(who):
            if HOUSE_INVITES.full(got):
                return self._reply(403, {"ok": False, "error": "This link is full. Ask for a new one."})
            try:
                HOUSE_GUESTS.add(who, sso_emails() | GUEST_EMAILS | TV_GUEST_EMAILS | REMOTE_GUEST_EMAILS
                                 | (island_friends() or frozenset()))
            except house_guests_mod.Refused as e:
                return self._reply(400, {"ok": False, "error": str(e)})
            HOUSE_INVITES.used_by(got["code"], who)
        # Already able to sign in, or just added: either way, sign in next.
        return self._reply(200, {"ok": True, "go": JOIN_SIGN_IN})

    def _presence_report(self, method: str) -> None:
        """One phone says home or away. Judged on its presence key alone,
        wherever it came from: the Google login and the control token earn
        nothing here, and the key earns nothing anywhere else."""
        if method != "POST":
            self._drain()
            return self._reply(405, {"ok": False, "error": "POST home or away."})
        if presence.too_many_misses():
            self._drain()
            return self._reply(429, {"ok": False, "error": "Too many wrong keys. Wait a minute."})
        who = presence.who_has(self.headers.get(presence.HEADER, ""))
        if not who:
            presence.missed()
            self._drain()
            return self._reply(401, {"ok": False, "error": "Wrong key."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= 1024:
            self.close_connection = True
            return self._reply(413, {"ok": False, "error": "Say home or away, nothing more."})
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        state = body.get("state") if isinstance(body, dict) else None
        try:
            out = presence.report(who, state or self._query.get("state", ""))
        except ValueError as e:
            return self._reply(400, {"ok": False, "error": str(e)})
        return self._reply(200, {"ok": True, "who": who,
                                 "state": out["people"][who]["state"],
                                 "anyone_home": out["anyone_home"]})

    def _drain(self) -> None:
        """Reads a body the reply does not need, so the next request on this
        connection starts where it should."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if 0 <= length <= 65536:
            self.rfile.read(length)
        else:
            self.close_connection = True

    def _rtc_route(self, method: str, path: str) -> None:
        """The remote's own line over the Wi-Fi (homectl/rtc.py).

        POST /rtc/offer {sdp}   the Mini's answer, with home addresses only
        GET  /rtc/status        lines open now, and whether aiortc is here
        """
        if method == "GET" and path == "/rtc/status":
            return self._reply(200, {"ok": True, **rtc.status()})
        if method != "POST" or path != "/rtc/offer":
            return self._reply(404, {"ok": False, "error": f"no route {method} {path}"})
        # Only the remote page asks. A page on another site cannot add this
        # header without asking first, and this server never says yes.
        if (self.headers.get("X-Jarvis-Remote") != "1"
                or not self.headers.get("Content-Type", "").startswith("application/json")):
            self._drain()
            return self._reply(403, {"ok": False, "error": "Use the Jarvis remote."})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= rtc.MAX_OFFER:
            self.close_connection = True
            return self._reply(413, {"ok": False, "error": "That offer is too large."})
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            body = None
        sdp = body.get("sdp") if isinstance(body, dict) else None
        if not isinstance(sdp, str) or not sdp.startswith("v=0"):
            return self._reply(400, {"ok": False, "error": "That is not an offer."})
        try:
            # A confined guest's line carries his own room's presses only.
            confined = guest_room(sso_role(self._sso()) if self._proxied() else None)
            run = _rtc_run_living if confined else _rtc_run
            return self._reply(200, {"ok": True, "type": "answer", "sdp": rtc.answer(
                sdp, run, lights=lambda path, body: _line_lights(path, body, confined))})
        except rtc.Unavailable as e:
            return self._reply(503, {"ok": False, "error": str(e)})
        except Exception as e:
            print(f"rtc: no line: {e!r}", flush=True)
            return self._reply(500, {"ok": False, "error": "The Wi-Fi line did not open."})

    def _device_route(self, method: str, path: str) -> None:
        """The iPhone app's keys for the Wi-Fi (homectl/devices).

        POST /device/key {name}   a new key, for the owner behind Google
        GET  /device/check        200 while this key is current, else 401
        GET  /device/lan          where the app finds this machine on the Wi-Fi
        GET  /device/list         every device, never a key
        POST /device/forget {name}
        """
        body = {}
        if method == "POST":
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(min(length, 4096)) or b"{}")
            except ValueError:
                body = {}
            if not isinstance(body, dict):
                body = {}
        if method == "GET" and path == "/device/check":
            return self._reply(200, {"ok": True, "device": self._device()})
        if method == "GET" and path == "/device/lan":
            return self._reply(200, {"ok": True, "lan": devices.lan_url(PORT)})
        if method == "GET" and path == "/device/list":
            return self._reply(200, {"ok": True, "devices": devices.listing()})
        if method == "POST" and path == "/device/key":
            # A key cannot mint a key. Forgetting a device has to stop it,
            # and a device that could make itself a new one would not stop.
            if self._by_device() and self._sent_token(getattr(self, "_query", {})) != TOKEN:
                return self._reply(403, {"ok": False, "error": "Sign in with Google to add a device."})
            try:
                key = devices.mint(str(body.get("name") or "iPhone"))
            except ValueError as e:
                return self._reply(400, {"ok": False, "error": str(e)})
            return self._reply(200, {"ok": True, "key": key, "lan": devices.lan_url(PORT)})
        if method == "POST" and path == "/device/forget":
            gone = devices.forget(str(body.get("name") or ""))
            return self._reply(200 if gone else 404, {"ok": gone})
        return self._reply(404, {"ok": False, "error": f"no route {method} {path}"})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def main() -> int:
    if not TOKEN:
        print("WARNING: HOMECTL_TOKEN is not set, so only this machine can "
              "use the API. Set it in .env to let the phone in.",
              file=sys.stderr)
    speech.clear_stale_speaking_flag()
    # TV keys through one program kept running on each TV. Only this
    # process turns it on, so a TV never runs two copies, and only for the
    # TVs named in TV_FAST_KEYS (homectl/keysend.py).
    keysend.enable(r.strip() for r in config.ENV.get("TV_FAST_KEYS", "").split(",") if r.strip())
    for watch in TVWATCH.values():
        watch.start()
    timers.start_watcher()
    _load_room_snapshot()
    _schedule_room_snapshot_refresh(force=True)
    srv = QuietHTTPServer((HOST, PORT), Handler)
    threading.Thread(target=speech.prewarm, args=(FAST_SPEECH_PREWARM,),
                     daemon=True).start()
    threading.Thread(target=_tv_wake_worker, daemon=True).start()
    threading.Thread(target=echo_mod.prewarm, daemon=True).start()
    threading.Thread(target=_lease_sweeper, daemon=True).start()
    threading.Thread(target=_spawn_check, daemon=True).start()
    threading.Thread(target=_airmusic_boot, daemon=True).start()
    if not devmode.faking("feeder"):
        threading.Thread(target=_feeder_watch, daemon=True).start()
    # A light show the last server was playing when it stopped: put the
    # living room back the way it was before the show.
    wallshow.recover_in_background()
    # Video sync left on in the living room: its PC hears it again.
    videosync.start()
    # His calendars, fetched every ten minutes so /agenda never waits on a
    # link. No AGENDA_ICS_ line in .env means no thread.
    agenda.start()
    # The bedroom's alarm. A person set it, so it may bring the TV onto the
    # Mini when the TV is not his; the first press after it never reopens
    # the app Night closed.
    wake.on_tv = lambda: _ensure_stage(asked=True)
    wake.on_ring = _NIGHT_PLACE.clear
    wake.start()
    # The living room TV goes back to its screensaver when nobody uses it
    # (Chris, 2026-11-03). Never on a dev run.
    _living_idle_start()
    # The bedroom TV goes back to Jarvis when a reboot leaves it on Amazon's
    # Home (Chris, 2026-11-04). Never on a dev run.
    _bedroom_hold_start()
    # When a TV WOULD go off to save power (Chris, 2026-11-14). It only
    # writes it down, from what the two rules above already read.
    savings.start(
        living=lambda: livingidle.state().get("last"),
        bedroom=lambda: bedroomhold.state().get("last"),
        # The page says so at each new theme while it shows, about every
        # 5.5 minutes (read off the Mini's log, 2026-11-15; its once a minute
        # line does not run). 150 s here made the bedroom read "in use" for
        # two days. Past 12 minutes the page has gone quiet, and a quiet page
        # is not a screensaver.
        bedroom_saver=lambda: bool(_TVOS_STANDBY.get("on"))
        and time.time() - _TVOS_STANDBY.get("at", 0.0) < 20 * 60,
        home=lambda: presence.status().get("anyone_home"),
        bedroom_home_quiet=lambda: _ACTIVITY.home_quiet_s("bedroom"))
    # When Chris leaves, his room goes dark, and an unwatched TV goes off
    # (Chris, 2026-12-02). It acts on the watch's verdict above. Never on a
    # dev run.
    leavehome.start(home=lambda: presence.status().get("anyone_home"),
                    judged=lambda: savings.state().get("last"),
                    tv_off=_room_tv_off, lights_off=_room_lights_off,
                    lock=lambda on: cam_arm({"on": on, "delay_s": 0, "by": leavehome.BY}),
                    lockdown=_lockdown_by)
    # The New Year countdown shows in the living room for the last minutes of
    # the year (Chris, 2026-12-31). Never on a dev run.
    newyear.start(p3=_new_year_p3, tv=livingtv.status, show=_new_year_show,
                  tv_on=livingtv.show_jarvis, first=_new_year_first,
                  lamps=_new_year_lamps, relink=_new_year_relink)
    # Timed lights (Labs, off by default; Chris, 2026-12-08). Each row acts
    # through the phone's own presses. None of them reaches a TV.
    routines.start(_ROUTINE_DOERS)
    # The record of presses: a line for this start, then a look at the
    # bedroom's own stage state every few seconds. No TV is asked anything.
    _ACTIVITY.note("start")
    _tvos()
    # Every close of the bedroom's app saves its page and second first,
    # whoever closed it: a press, a look, the idle clock, Burse.
    stage.on_close = _before_close
    threading.Thread(target=_ACTIVITY.watch, args=("bedroom",), daemon=True).start()
    print(f"homectl listening on http://{HOST}:{PORT}", file=sys.stderr)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
