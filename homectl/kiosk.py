"""Drive the TV's browser over the DevTools protocol.

HDMI 2 is the Mac Mini, and what it shows is a Chrome in kiosk mode with
`--remote-debugging-port=9223`. That browser is already on screen holding the
stage page, so putting a web page on the TV is not a matter of *launching*
anything. It is a matter of driving the browser that is already there.

This is why `firetv.show_page()` is the slow way. It pkills Chrome and
relaunches it, which costs several seconds, throws away the stage tab, and
leaves nothing to return to. Opening a second tab over CDP is immediate, and
the stage survives underneath, so closing a video puts the room back exactly
as it was.

Two details that decide whether this works at all:

- **Clicks are real mouse events.** `element.click()` produces an untrusted
  event, and every video player ignores those for play/fullscreen. So a click
  reads the element's own box and dispatches press/release at its centre.
- **Waiting is polled, not evented.** CDP load events fire before a single
  page application has painted anything, so a recipe waits for the element it
  actually needs instead of for the page.
"""
from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import config, devmode

PORT = int(config.ENV.get("KIOSK_CDP_PORT", "9223"))
BASE = f"http://127.0.0.1:{PORT}"
PROFILE = config.APP_DIR / "var" / "kiosk"
STAGE_MARK = "/stage"
OS_MARK = "/os"
# A "home" tab is the stage OR the OS: the stage hands its tab over to /os
# (location.replace) whenever Jarvis's face/home screen shows, so after that
# handover the home tab's URL is /os, not /stage. Anything that recognises
# "the tab to return to" must match both, or it treats the home screen as a
# stray video tab and closes it.
HOME_MARKS = (STAGE_MARK, OS_MARK)
# BurseStage.app owns the TV now, so the kiosk browser is retired. The module
# stays because server.py asks it three questions on the wake path, and every
# one of those must answer "nothing to do" rather than raise or relaunch
# Chrome behind the native window. Set KIOSK_ENABLED=1 to bring it back.
ENABLED = config.ENV.get("KIOSK_ENABLED", "0") != "0"

CHROME = config.ENV.get(
    "CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def _is_home(url: str) -> bool:
    return any(m in (url or "") for m in HOME_MARKS)


class KioskError(RuntimeError):
    """The browser could not be reached or a step did not land."""


# --- one background event loop, so the rest of homectl stays synchronous ----

class _Bg:
    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def run(self, coro, timeout: float = 60):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)


_BG: _Bg | None = None


def run(coro, timeout: float = 60):
    """Run one CDP coroutine from synchronous code."""
    global _BG
    if _BG is None:
        _BG = _Bg()
    return _BG.run(coro, timeout)


# --- talking to the browser -------------------------------------------------

def _http(path: str, timeout: float = 3) -> list | dict:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read())


def alive() -> bool:
    # Retired: answer True. This is only ever asked in order to decide
    # whether to relaunch Chrome, and the answer must be "do not".
    if not ENABLED:
        return True
    try:
        _http("/json/version")
        return True
    except Exception:
        return False


def present() -> bool:
    """Is there actually a television browser to talk to?

    Not `alive`, which answers True for a retired kiosk on purpose: its only
    question is "should Chrome be relaunched", and for a retired one the
    answer must be no. Read as "is there a screen", it says yes to a machine
    that has none, which is how pressing play on a laptop got as far as
    reaching for a tab.
    """
    return ENABLED and alive()


def pages() -> list[dict]:
    """Every open tab, newest last."""
    try:
        return [t for t in _http("/json") if t.get("type") == "page"]
    except Exception:
        return []


def stage_page() -> dict | None:
    return next((t for t in pages() if STAGE_MARK in t.get("url", "")), None)


def ensure_running(url: str | None = None, timeout: float = 20) -> bool:
    """Start the kiosk browser if it is not up. Returns True once CDP answers.

    Never restarts a live browser: the stage tab is in it, and Chrome takes
    seconds to release its profile lock."""
    if not ENABLED:
        return False
    if alive():
        return True
    args = [CHROME, f"--remote-debugging-port={PORT}",
            f"--user-data-dir={PROFILE}", "--no-first-run",
            "--disable-session-crashed-bubble",
            "--disable-features=Translate,MediaRouter"]
    # A windowed browser on the laptop, a fullscreen one on the TV.
    args.append("--kiosk" if not devmode.ACTIVE else "--window-size=1280,800")
    args.append(url or "about:blank")
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if alive():
            return True
        time.sleep(0.3)
    raise KioskError(f"kiosk Chrome did not answer on {BASE} within {timeout}s")


async def _browser_ws():
    info = _http("/json/version")
    return info["webSocketDebuggerUrl"]


class Session:
    """One open connection to one Chrome target (a tab, or the browser)."""

    def __init__(self, ws_url: str) -> None:
        self.ws_url = ws_url
        self.ws = None
        self._id = 0
        self._fronted = False

    async def __aenter__(self) -> "Session":
        import websockets
        self.ws = await websockets.connect(self.ws_url, max_size=64 * 2 ** 20)
        return self

    async def __aexit__(self, *_) -> None:
        try:
            await self.ws.close()
        except Exception:
            pass

    async def send(self, method: str, params: dict | None = None,
                   timeout: float = 20) -> dict:
        self._id += 1
        mine = self._id
        await self.ws.send(json.dumps(
            {"id": mine, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise KioskError(f"{method} timed out after {timeout}s")
            raw = await asyncio.wait_for(self.ws.recv(), timeout=left)
            msg = json.loads(raw)
            if msg.get("id") != mine:
                continue                      # an event; not our answer
            if "error" in msg:
                raise KioskError(f"{method}: {msg['error'].get('message')}")
            return msg.get("result", {})

    # --- reading the page ---

    async def evaluate(self, js: str, timeout: float = 20):
        out = await self.send("Runtime.evaluate", {
            "expression": js, "returnByValue": True, "awaitPromise": True},
            timeout=timeout)
        if out.get("exceptionDetails"):
            detail = out["exceptionDetails"]
            text = (detail.get("exception") or {}).get("description") \
                or detail.get("text") or "evaluate failed"
            raise KioskError(str(text)[:200])
        return (out.get("result") or {}).get("value")

    async def url(self) -> str:
        return await self.evaluate("location.href")

    async def wait_for(self, selector: str, timeout: float = 15,
                       visible: bool = True) -> bool:
        """Poll until the selector exists (and has a box, if visible)."""
        js = (f"(() => {{ const e = document.querySelector({selector!r}); "
              "if (!e) return false; "
              + ("const r = e.getBoundingClientRect(); "
                 "return r.width > 0 && r.height > 0; " if visible
                 else "return true; ")
              + "})()")
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if await self.evaluate(js):
                    return True
            except KioskError:
                pass
            await asyncio.sleep(0.25)
        return False

    async def box(self, selector: str) -> dict | None:
        return await self.evaluate(
            f"(() => {{ const e = document.querySelector({selector!r}); "
            "if (!e) return null; const r = e.getBoundingClientRect(); "
            "return {x: r.x + r.width / 2, y: r.y + r.height / 2, "
            "w: r.width, h: r.height}; })()")

    # --- driving the page ---

    async def front(self) -> None:
        """Put this tab on screen. A background renderer drops every synthetic
        input event on the floor: the coordinates are right, elementFromPoint
        agrees, and the handler simply never runs. Measured, not assumed."""
        if not self._fronted:
            await self.send("Page.bringToFront")
            self._fronted = True
            await asyncio.sleep(0.1)

    async def js_click(self, selector: str, timeout: float = 15) -> bool:
        """An untrusted click, for a tab deliberately left off screen. Fine for
        ordinary buttons and links; video players ignore it."""
        if not await self.wait_for(selector, timeout=timeout):
            return False
        return bool(await self.evaluate(
            f"(() => {{ const e = document.querySelector({selector!r}); "
            "if (!e) return false; e.click(); return true; })()"))

    async def click(self, selector: str, timeout: float = 15) -> bool:
        """A real mouse press and release at the element's centre.

        element.click() dispatches an untrusted event, which every video
        player ignores for play and fullscreen. This is why the driver clicks
        by coordinate rather than by handle."""
        if not await self.wait_for(selector, timeout=timeout):
            return False
        await self.front()
        await self.evaluate(
            f"document.querySelector({selector!r})"
            ".scrollIntoView({block: 'center', behavior: 'instant'})")
        await asyncio.sleep(0.15)
        spot = await self.box(selector)
        if not spot:
            return False
        return await self.click_at(spot["x"], spot["y"])

    async def click_at(self, x: float, y: float) -> bool:
        await self.front()
        for kind in ("mousePressed", "mouseReleased"):
            await self.send("Input.dispatchMouseEvent", {
                "type": kind, "x": x, "y": y, "button": "left",
                "clickCount": 1, "buttons": 1 if kind == "mousePressed" else 0})
        return True

    async def key(self, key: str, code: str = "", text: str = "") -> None:
        """One keystroke. Players expose most of their controls this way
        (k play/pause, f fullscreen, m mute), which is steadier than hunting
        for a button that moves between redesigns."""
        await self.front()
        base = {"key": key, "code": code or f"Key{key.upper()}",
                "windowsVirtualKeyCode": ord(key.upper()) if len(key) == 1 else 0}
        await self.send("Input.dispatchKeyEvent",
                        {"type": "keyDown", "text": text or key, **base})
        await self.send("Input.dispatchKeyEvent", {"type": "keyUp", **base})

    async def type_text(self, text: str) -> None:
        await self.front()
        await self.send("Input.insertText", {"text": text})

    async def navigate(self, url: str, timeout: float = 30) -> None:
        await self.send("Page.enable")
        await self.send("Page.navigate", {"url": url}, timeout=timeout)
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if await self.evaluate("document.readyState") in ("interactive",
                                                                 "complete"):
                    return
            except KioskError:
                pass                          # mid-navigation, context swapped
            await asyncio.sleep(0.2)

    async def screenshot(self) -> bytes:
        out = await self.send("Page.captureScreenshot", {"format": "png"},
                              timeout=30)
        return base64.b64decode(out["data"])


# --- tabs -------------------------------------------------------------------

async def open_tab(url: str, activate: bool = True) -> str:
    """A new tab, left in the background unless asked for. Developing a recipe
    against a background tab keeps the TV on whatever it was showing."""
    async with Session(await _browser_ws()) as browser:
        out = await browser.send("Target.createTarget",
                                 {"url": url, "background": not activate})
        target = out["targetId"]
        if activate:
            await browser.send("Target.activateTarget", {"targetId": target})
        return target


async def activate_tab(target_id: str) -> None:
    async with Session(await _browser_ws()) as browser:
        await browser.send("Target.activateTarget", {"targetId": target_id})


async def close_tab(target_id: str) -> None:
    async with Session(await _browser_ws()) as browser:
        await browser.send("Target.closeTarget", {"targetId": target_id})


def ws_for(target_id: str) -> str:
    for t in pages():
        if t.get("id") == target_id:
            return t["webSocketDebuggerUrl"]
    raise KioskError(f"no open tab {target_id}")


async def attach(target_id: str) -> Session:
    return Session(ws_for(target_id))


# --- the one tab Jarvis works in -------------------------------------------
# Tracked here rather than per feature, so playing a video and reading a page
# use the same tab instead of each opening their own and fighting for the
# screen. Deliberately never "the first tab that is not the stage": a tab
# Chris opened himself is his, and navigating it away once already cost him
# an open inbox.

# On disk, not in memory. A browsing session outlives the process driving it:
# the server restarts on every deploy, and an in-memory id would orphan the
# tab Jarvis was working in, leaving it on the TV with no way to reach it.
_TAB_FILE = config.APP_DIR / "var" / "kiosk_tab"


def mine() -> str:
    """Jarvis's tab, if it is still open."""
    if not ENABLED:
        return ""
    try:
        want = _TAB_FILE.read_text().strip()
    except Exception:
        return ""
    if want and any(t.get("id") == want for t in pages()):
        return want
    forget_tab()
    return ""


async def agent_tab(activate: bool = True) -> str:
    """Jarvis's tab, opened if he does not have one."""
    tab = mine()
    if not tab:
        tab = await open_tab("about:blank", activate=activate)
        try:
            _TAB_FILE.parent.mkdir(parents=True, exist_ok=True)
            _TAB_FILE.write_text(tab)
        except Exception:
            pass
    if activate:
        await activate_tab(tab)
    return tab


def forget_tab() -> None:
    _TAB_FILE.unlink(missing_ok=True)


def go_home(home_url: str) -> dict:
    """Force the OS home in front, wherever the browser wandered.

    "Go home" cannot just publish stage state: a tab that navigated to a
    full page (a YouTube video, any site) no longer polls /tv/state, so it
    never sees the new state. This drives the browser directly instead.

    - Browser down: launch it at home.
    - A home tab exists (/stage or /os): bring it to the front and close the
      other tabs (the video Chris was watching), so home is all that is left.
    - No home tab left (the only tab was navigated away): navigate it home.

    Always forgets Jarvis's tracked working tab, so the next video opens a
    fresh tab instead of reusing one that is now closed or showing home.
    """
    if not ENABLED:
        return {"ok": True, "via": "retired"}
    if not alive():
        ensure_running(home_url)
        forget_tab()
        return {"ok": True, "via": "launched"}

    ps = pages()
    home = next((t for t in ps if _is_home(t.get("url", ""))), None)

    async def go():
        if home:
            for t in ps:
                if t.get("id") != home["id"]:
                    try:
                        await close_tab(t["id"])
                    except Exception:
                        pass
            await activate_tab(home["id"])
            return "activated"
        target = ps[0]["id"] if ps else await open_tab(home_url)
        for t in ps[1:]:
            try:
                await close_tab(t["id"])
            except Exception:
                pass
        async with await attach(target) as s:
            await s.navigate(home_url)
        return "navigated"

    via = run(go(), timeout=30)
    forget_tab()
    return {"ok": True, "via": via}
