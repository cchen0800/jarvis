"""A YouTube video opened on a TV goes full screen as soon as it plays.

Chris, 2026-12-04: "QC all YouTube videos including the news thing not
going to full screen immediately. My guess is that you're hitting the F
... too soon when the video loads."

Until then only the phone pressed full screen, once its own read showed
the video had played a second. The record of presses that morning: an
ordinary video went full screen 2 to 3 s after it started. A live channel
was worse: its clock reads 13:00:00 from the first frame, so the phone
pressed at once, before YouTube had a player on the page. The TV said "No
video on this page", and the next try came 8 s later.

So the Mini follows each YouTube video it opens. It reads the TV page every
quarter second. When the page's address holds the opened video and it has
played FULL_PLAYED_S, it presses full screen, then looks again and presses
once more if it did not hold. A press in a video's first half second left
the player small on the bedroom's engine (tvos/media.js, ytStuck), so it
waits for the video to play, never for the page to load.

`read()` answers the TV page's status (tvos/media.js status) or None;
`press()` sends the page's full screen verb and answers its reply.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse

LOOK_S = 0.25          # how often the page is read while a video starts
WAIT_S = 20.0          # give up after this: a video that never plays is stuck
FULL_PLAYED_S = 0.8    # how long the video plays before the press
LAND_S = 1.8           # a press needs this long to show on the page
TRIES = 3

# Off in the tests (tests/support.py), which open YouTube links on pretend TVs.
ON = True
_LOCK = threading.Lock()
_RUN: dict = {}        # room -> the video id followed now


def video_of(url: str) -> str:
    """The YouTube video a link opens: watch?v=, /live/ or youtu.be. Shorts
    have no full screen, so they answer ""."""
    try:
        u = urllib.parse.urlparse(str(url or ""))
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if u.path.startswith("/shorts/"):
            return ""
        m = re.match(r"^/(?:live|embed)/([\w-]{11})", u.path)
        vid = m.group(1) if m else (urllib.parse.parse_qs(u.query).get("v") or [""])[0]
    else:
        return ""
    return vid if re.fullmatch(r"[\w-]{11}", vid or "") else ""


def follow(room: str, url: str, read, press, *, sleep=time.sleep, now=time.monotonic) -> bool:
    """Start following the video `url` opens in `room`, off the caller's
    thread. A newer video in the same room takes over. True when a video was
    followed."""
    vid = video_of(url)
    if not vid or not ON:
        return False
    with _LOCK:
        _RUN[room] = vid
    threading.Thread(target=run, args=(room, vid, read, press),
                     kwargs={"sleep": sleep, "now": now}, daemon=True).start()
    return True


def run(room: str, vid: str, read, press, *, sleep=time.sleep, now=time.monotonic) -> str:
    """The follow itself. Answers why it stopped: "full", "already",
    "left", "newer", "gave up". Never raises."""
    end = now() + WAIT_S
    playing_since = None
    tries = 0
    while now() < end:
        with _LOCK:
            if _RUN.get(room) != vid:
                return "newer"
        try:
            s = read() or {}
        except Exception:
            s = {}
        # The page's address says which video is on. A read with no address
        # (a living room PC before 2026-12-04) is never pressed: the video
        # before could still be the one answering.
        here = vid in str(s.get("url") or "")
        found = bool(s) and s.get("found", True) and s.get("ok") is not False
        if s and s.get("url") and not here and playing_since is not None:
            return "left"                 # he moved on before it went full
        if here and found and s.get("fullscreen"):
            return "full" if tries else "already"
        if here and found and not s.get("paused") and not s.get("ad"):
            if playing_since is None:
                playing_since = now()
            elif now() - playing_since >= FULL_PLAYED_S and tries < TRIES:
                tries += 1
                try:
                    press()
                except Exception:
                    pass
                sleep(LAND_S)
                continue
        elif s:
            playing_since = None
        sleep(LOOK_S)
    return "gave up"


def wake(room: str, app: str, read, *, sleep=time.sleep, now=time.monotonic) -> bool:
    """X's video feed (tvos/xfeed.js) starts once its script has run on the
    page. The script rides in with a read, so the Mini reads the page after
    it opens X, until the feed answers. Without this the feed waited for the
    phone's next read, or for ever with no phone on the remote. Opening
    anything else in the room takes over."""
    if not ON:
        return False
    with _LOCK:
        _RUN[room] = app
    threading.Thread(target=run_wake, args=(room, app, read),
                     kwargs={"sleep": sleep, "now": now}, daemon=True).start()
    return True


def run_wake(room: str, app: str, read, *, sleep=time.sleep, now=time.monotonic) -> str:
    """The reads themselves: "on", "newer" or "gave up" (a sign-in page).
    Never raises."""
    end = now() + WAIT_S
    while now() < end:
        with _LOCK:
            if _RUN.get(room) != app:
                return "newer"
        try:
            if (read() or {}).get("app") == app:
                return "on"
        except Exception:
            pass
        sleep(LOOK_S * 2)
    return "gave up"
