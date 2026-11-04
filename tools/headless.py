#!/usr/bin/env python3
"""Headless Chrome as a stand-in for the panel, over the DevTools protocol.

The real panel is a WKWebView inside BurseStage, which cannot run in a test
(it would light the room and take the microphone). The page-side code, the
walker `browse.SNAPSHOT_JS` above all, is plain JavaScript, and headless
Chrome runs it the same way with no window and no sound. This is the one
harness for that: open a page, run a script, take a picture, click a point.

    with headless.Chrome() as tab:
        tab.goto("file:///.../page.html")
        snap = tab.evaluate(browse.SNAPSHOT_JS)
        tab.screenshot("night/logs/shots/page.png")

`Chrome.available()` says whether the binary is on this machine; tests skip
without it rather than fail.

`Chrome(webgl=True)` draws with this machine's graphics, so a page has
WebGL: the screensaver's themes need it. The default has none.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class Chrome:
    """One headless Chrome with one tab, gone when the block ends."""

    def __init__(self, size: tuple[int, int] = (1920, 1080), webgl: bool = False) -> None:
        self.size = size
        self.webgl = webgl
        self.proc: subprocess.Popen | None = None
        self.ws_url = ""
        self._id = 0
        self._tmp: tempfile.TemporaryDirectory | None = None

    @staticmethod
    def available() -> bool:
        return os.path.exists(CHROME)

    def __enter__(self) -> "Chrome":
        self._tmp = tempfile.TemporaryDirectory(prefix="jarvis-headless-")
        self.proc = subprocess.Popen(
            [CHROME, "--headless=new",
             *(["--use-angle=metal", "--enable-unsafe-swiftshader"] if self.webgl else ["--disable-gpu"]),
             "--hide-scrollbars",
             "--mute-audio", "--no-first-run", "--remote-debugging-port=0",
             f"--user-data-dir={self._tmp.name}",
             f"--window-size={self.size[0]},{self.size[1]}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        deadline = time.time() + 20
        assert self.proc.stderr is not None
        while time.time() < deadline:
            line = self.proc.stderr.readline()
            m = re.search(r"DevTools listening on (ws://\S+)", line)
            if m:
                browser_ws = m.group(1)
                break
            if not line and self.proc.poll() is not None:
                raise RuntimeError("Chrome exited before it listened")
        else:
            raise RuntimeError("Chrome did not start listening in 20s")
        port = re.search(r":(\d+)/", browser_ws).group(1)
        import urllib.request
        for _ in range(50):
            try:
                targets = json.loads(urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/json", timeout=2).read())
                page = next(t for t in targets if t["type"] == "page")
                self.ws_url = page["webSocketDebuggerUrl"]
                break
            except Exception:
                time.sleep(0.1)
        if not self.ws_url:
            raise RuntimeError("no page target in headless Chrome")
        return self

    def __exit__(self, *exc) -> None:
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._tmp:
            self._tmp.cleanup()

    # --- the protocol ---------------------------------------------------

    @staticmethod
    def _run(coro):
        return asyncio.run(coro)

    async def _call(self, method: str, params: dict | None = None,
                    wait_event: str | None = None, timeout: float = 20):
        import websockets
        self._id += 1
        my_id = self._id
        async with websockets.connect(self.ws_url, max_size=50 * 2**20) as ws:
            if wait_event:
                # Events belong to the connection that enabled them, and
                # every call here is its own connection.
                await ws.send(json.dumps({"id": my_id + 100000,
                                          "method": "Page.enable"}))
            await ws.send(json.dumps({"id": my_id, "method": method,
                                      "params": params or {}}))
            result = None
            seen_event = wait_event is None
            end = time.time() + timeout
            while (result is None or not seen_event) and time.time() < end:
                msg = json.loads(await asyncio.wait_for(ws.recv(),
                                                        end - time.time()))
                if msg.get("id") == my_id:
                    if "error" in msg:
                        raise RuntimeError(f"{method}: {msg['error']}")
                    result = msg.get("result", {})
                elif msg.get("method") == wait_event:
                    seen_event = True
            return result

    def goto(self, url: str, settle_s: float = 0.5) -> None:
        self._run(self._call("Page.navigate", {"url": url},
                             wait_event="Page.loadEventFired"))
        time.sleep(settle_s)

    def evaluate(self, expression: str):
        """Run a script and hand back its value. A thrown script raises a
        RuntimeError carrying the exception text, the way WebKit hides it."""
        got = self._run(self._call("Runtime.evaluate",
                                   {"expression": expression,
                                    "returnByValue": True,
                                    "awaitPromise": True}))
        if got.get("exceptionDetails"):
            ex = got["exceptionDetails"]
            text = (ex.get("exception") or {}).get("description") \
                or ex.get("text") or "exception"
            raise RuntimeError(text)
        return got.get("result", {}).get("value")

    def screenshot(self, out: str | Path) -> Path:
        got = self._run(self._call("Page.captureScreenshot", {"format": "png"}))
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(got["data"]))
        return out

    def click(self, x: float, y: float) -> None:
        """A mouse click at a point in pixels."""
        for kind in ("mousePressed", "mouseReleased"):
            self._run(self._call("Input.dispatchMouseEvent",
                                 {"type": kind, "x": x, "y": y,
                                  "button": "left", "clickCount": 1}))


def file_url(path: str | Path) -> str:
    return "file://" + str(Path(path).resolve())
