"""Probe the kiosk Chrome over the DevTools protocol: report the stage page's
internal state and save a screenshot of what the TV is actually showing."""
import asyncio
import base64
import json
import urllib.request

import websockets

EXPR = """JSON.stringify({
  version: typeof version === 'undefined' ? 'missing' : version,
  active: [...document.querySelectorAll('.mode.on')].map(e => e.id),
  srcdocLen: (document.getElementById('frame').srcdoc || '').length,
  frameSrc: document.getElementById('frame').src || '',
  lastError: window.__lastErr || ''
})"""


async def main():
    targets = json.loads(urllib.request.urlopen(
        "http://127.0.0.1:9223/json", timeout=5).read())
    page = next(t for t in targets
                if t["type"] == "page" and "/stage" in t["url"])
    async with websockets.connect(page["webSocketDebuggerUrl"],
                                  max_size=50 * 2**20) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                  "params": {"expression": EXPR,
                                             "returnByValue": True}}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 1:
                print("state:", msg["result"]["result"]["value"])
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
