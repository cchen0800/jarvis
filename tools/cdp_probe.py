"""Probe the kiosk Chrome over the DevTools protocol: report the stage page's
internal state and save a screenshot of what the TV is actually showing."""
import asyncio
import base64
import json
import urllib.request

import websockets

# Runs on either home page. /stage exposes `version` and a #frame iframe; the
# OS is a React tree with neither, so every lookup is guarded. An unguarded
# expression threw on /os and the probe died with a bare KeyError instead of
# reporting the screen.
EXPR = """(() => {
  const frame = document.getElementById('frame');
  return JSON.stringify({
    page: location.pathname,
    version: typeof version === 'undefined' ? 'n/a' : version,
    active: [...document.querySelectorAll('.mode.on')].map(e => e.id),
    srcdocLen: frame ? (frame.srcdoc || '').length : 0,
    frameSrc: frame ? (frame.src || '') : '',
    title: document.title,
    text: (document.body.innerText || '').trim().slice(0, 120),
    lastError: window.__lastErr || ''
  });
})()"""


async def main():
    targets = json.loads(urllib.request.urlopen(
        "http://127.0.0.1:9223/json", timeout=5).read())
    # Either page is home: the OS is what the TV lands on, and it hands off to
    # /stage whenever a text card, image or the face is shown. Matching only
    # /stage made this probe fail to find a TV that was working fine.
    page = next(t for t in targets
                if t["type"] == "page"
                and any(m in t["url"] for m in ("/os", "/stage")))
    async with websockets.connect(page["webSocketDebuggerUrl"],
                                  max_size=50 * 2**20) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                  "params": {"expression": EXPR,
                                             "returnByValue": True}}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 1:
                result = msg.get("result", {})
                # A thrown expression comes back as exceptionDetails with no
                # value. Say so, and still go on to the screenshot: a picture
                # of the real screen is the more useful half of this tool.
                if "value" in result.get("result", {}):
                    print("state:", result["result"]["value"])
                else:
                    print("state: unavailable ->",
                          json.dumps(result.get("exceptionDetails", result))[:200])
                break
        await ws.send(json.dumps({"id": 2, "method": "Page.captureScreenshot",
                                  "params": {"format": "png"}}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 2:
                png = base64.b64decode(msg["result"]["data"])
                open("/tmp/tv_actual.png", "wb").write(png)
                print(f"screenshot saved ({len(png)} bytes)")
                break


asyncio.run(main())
