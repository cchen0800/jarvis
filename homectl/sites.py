"""Per-site recipes for operating the TV's browser.

The driver in kiosk.py can click anything. Knowing *what* to click is the part
that differs per site, and that is what lives here: one small recipe each,
written so a redesign breaks one recipe rather than the feature.

Every recipe fronts its tab first. A hidden Chrome tab is throttled: its
timers are slowed, its renderer is paused, and synthetic input is dropped
entirely. Both were measured here, not assumed. A YouTube search in a
background tab returned zero results and an empty document title.

Recipes never accept a consent or cookie dialog. If one is in the way the
recipe says so and stops, because agreeing to terms on Chris's behalf is his
call, not Jarvis's.
"""
from __future__ import annotations

import asyncio
import re
import urllib.parse

from . import audioout, kiosk, tvlock

CONSENT = ('ytd-consent-bump-v2-lightbox, form[action*="consent"], '
           '[aria-label*="Accept all"], #onetrust-accept-btn-handler')


async def _blocked_by_consent(s) -> bool:
    try:
        return bool(await s.evaluate(
            f"!!document.querySelector({CONSENT!r})"))
    except kiosk.KioskError:
        return False


# --- YouTube ----------------------------------------------------------------

YT_RESULT = ("ytd-video-renderer a#video-title, a#video-title-link, "
             "a#video-title")
YT_SKIP = (".ytp-skip-ad-button, .ytp-ad-skip-button-modern, "
           ".ytp-ad-skip-button")


async def youtube_search(s, query: str) -> dict | None:
    """First video for a query, resolved by reading the results page.

    No API key: the Data API charges 100 units for a search, capping a free
    key at a hundred searches a day, and the browser is already open."""
    url = ("https://www.youtube.com/results?search_query="
           + urllib.parse.quote_plus(query))
    await s.navigate(url)
    if not await s.wait_for(YT_RESULT, timeout=20):
        if await _blocked_by_consent(s):
            return {"error": "YouTube is showing a consent dialog. Chris needs "
                             "to dismiss it once on the TV."}
        return None
    return await s.evaluate(f"""
      (() => {{ const a = document.querySelector({YT_RESULT!r});
        if (!a) return null;
        const href = a.getAttribute('href') || '';
        const id = (href.match(/[?&]v=([^&]+)/) || [])[1];
        return id ? {{id, title: (a.title || a.textContent || '').trim()}} : null;
      }})()""")


async def youtube_play(s, video_id: str, fullscreen: bool = True) -> dict:
    """Open a video and make sure it is actually rolling."""
    await s.navigate(f"https://www.youtube.com/watch?v={video_id}&autoplay=1")
    if not await s.wait_for("video", timeout=25):
        return {"ok": False, "error": "the player never appeared"}

    # An ad can sit in front of the video. Give the skip button a window to
    # appear (YouTube enforces about five seconds before it is offered).
    for _ in range(16):
        if await s.evaluate(f"!!document.querySelector({YT_SKIP!r})"):
            await s.click(YT_SKIP, timeout=3)
            break
        if await s.evaluate("!document.querySelector('.ad-showing')"):
            break
        await asyncio.sleep(0.5)

    # Autoplay is refused without a user gesture often enough to be worth
    # forcing. 'k' is YouTube's own play/pause key and survives redesigns
    # better than hunting for the button.
    for _ in range(3):
        if await s.evaluate("(() => { const v = document.querySelector('video');"
                            " return !!v && !v.paused && v.currentTime > 0; })()"):
            break
        await s.key("k")
        await asyncio.sleep(1.0)

    if fullscreen and not await s.evaluate("!!document.fullscreenElement"):
        await s.key("f")
        await asyncio.sleep(0.6)

    return {"ok": True, **(await status(s))}


async def status(s) -> dict:
    """What the player is actually doing, read from the video element."""
    return await s.evaluate("""
      (() => { const v = document.querySelector('video');
        return {playing: !!v && !v.paused && v.currentTime > 0,
                seconds: v ? Math.round(v.currentTime) : 0,
                duration: v && isFinite(v.duration) ? Math.round(v.duration) : 0,
                muted: !!v && (v.muted || v.volume === 0),
                fullscreen: !!document.fullscreenElement,
                title: document.title.replace(/ - YouTube$/, '')};
      })()""") or {}


# --- the public, synchronous surface ---------------------------------------



def youtube(query: str = "", video_id: str = "") -> dict:
    """Put a YouTube video on the TV and start it."""
    if tvlock.locked():
        return tvlock.refuse_screen("youtube", "a video")
    # The answer was thrown away, so a machine with no kiosk browser waited
    # out the whole timeout and then raised a connection error.
    if not kiosk.ensure_running():
        return tvlock.no_screen("youtube", "a video")
    # Claim the TV speakers before the first frame, not after: this browser
    # runs on the Mini, so its sound follows the Mini's system output, and
    # that output is the HomePod. Without this the picture is on the TV and
    # the audio is across the room. See homectl/audioout.py. Done out here
    # because switching CoreAudio blocks, and the kiosk loop must not.
    audioout.to_tv()

    async def go():
        tab = await kiosk.agent_tab()
        async with await kiosk.attach(tab) as s:
            await s.front()
            vid, name = video_id, ""
            if not vid:
                hit = await youtube_search(s, query)
                if hit is None:
                    return {"ok": False, "error": f"nothing found for {query!r}"}
                if hit.get("error"):
                    return {"ok": False, **hit}
                vid, name = hit["id"], hit.get("title", "")
            out = await youtube_play(s, vid)
            out.setdefault("asked", query)
            if name:
                out["match"] = name
            return out

    return kiosk.run(go(), timeout=120)


def page(url: str) -> dict:
    """Open any URL on the TV, on top of the stage."""
    if tvlock.locked():
        return tvlock.refuse_screen("page", "the page")
    # The answer was thrown away, so a machine with no kiosk browser waited
    # out the whole timeout and then raised a connection error.
    if not kiosk.ensure_running():
        return tvlock.no_screen("page", "the page")
    audioout.to_tv()      # the picture is on the TV, so the sound is too

    async def go():
        tab = await kiosk.agent_tab()
        async with await kiosk.attach(tab) as s:
            await s.front()
            await s.navigate(url)
            return {"ok": True, "url": await s.url(),
                    "title": await s.evaluate("document.title")}

    return kiosk.run(go(), timeout=90)


def control(action: str, value: str = "") -> dict:
    """Play, pause, seek, mute, or leave, on whatever is on screen."""
    if tvlock.locked():
        return tvlock.refuse_screen(action)
    if not kiosk.present():
        return tvlock.no_screen(action, "what is playing")
    if action == "play":
        audioout.to_tv()      # a resumed video takes the TV speakers back

    async def go():
        tab = kiosk.mine()
        if not tab:
            # Nothing on the television. The panel is a different screen and
            # has its own controls, so say which one this was about.
            return {"ok": False, "retry": False,
                    "error": "nothing is open on the television",
                    "instead": "stage_media controls the video in the browser "
                               "panel, which is a different screen."}
        async with await kiosk.attach(tab) as s:
            await s.front()
            keys = {"play": "k", "pause": "k", "mute": "m", "next": "n",
                    "fullscreen": "f", "captions": "c"}
            if action in ("forward", "back"):
                await s.key("ArrowRight" if action == "forward" else "ArrowLeft",
                            code="ArrowRight" if action == "forward" else "ArrowLeft")
            elif action in keys:
                await s.key(keys[action])
            else:
                return {"ok": False, "error": f"unknown action {action!r}"}
            await asyncio.sleep(0.4)
            return {"ok": True, "action": action, **(await status(s))}

    return kiosk.run(go(), timeout=40)


def now() -> dict:
    """What the TV is showing, read only. Asking must never press a key."""
    async def go():
        tab = kiosk.mine()
        if not tab:
            return {"playing": False, "showing": "the stage"}
        async with await kiosk.attach(tab) as s:
            return {"showing": await s.evaluate("document.title"),
                    "url": await s.url(), **(await status(s))}

    return kiosk.run(go(), timeout=30)


def stage() -> dict:
    """Give the TV back to Jarvis: close what is open, show the home screen.

    The home tab is the stage OR the OS (kiosk._is_home): the stage hands its
    tab over to /os when Jarvis's face shows, so matching only "/stage" would
    treat the home screen as a stray and close it, leaving nothing on the TV.
    """
    # Nothing with a picture is playing any more, so sound goes home to the
    # HomePod. Doing it here (rather than on pause) means a paused video does
    # not click the output back and forth.
    audioout.to_speaker()

    async def go():
        closed, target = [], None
        for t in kiosk.pages():
            if kiosk._is_home(t.get("url", "")):
                target = t["id"]
            else:
                await kiosk.close_tab(t["id"])
                closed.append(t.get("title") or t.get("url", "")[:40])
        kiosk.forget_tab()
        if target:
            await kiosk.activate_tab(target)
        return {"ok": True, "closed": closed, "stage": bool(target)}

    return kiosk.run(go(), timeout=40)
