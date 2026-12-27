"""The remote's own line over the home Wi-Fi: a WebRTC data channel.

Every press from the website went out to Cloudflare and back, 100 to 260 ms
(measured 2026-10-02), while the same press across the Wi-Fi takes about
20 ms. The iPhone app takes the short way by loading the remote from this
Mini's Wi-Fi address, but a page on https may not call a plain http address.
It may open a WebRTC data channel, because that is encrypted, so the website
takes the short way too. Chris chose this on 2026-10-02.

How a line opens:
1. The page sends an offer to POST /rtc/offer through the public door, like
   any other call, so only the owner behind Google gets a line (server.py).
2. The answer names this Mini's home addresses and nothing else. There is no
   STUN or TURN server, so nothing outside the house can reach a line. Away
   from home the line never opens, and the page keeps using the door.
3. Safari hides the phone's own address behind a made-up .local name. aioice
   asks the Wi-Fi for it (mDNS), the same way a browser does.

What travels on a line, one JSON message each:
- page {"id", "ping": true}                       Mini {"id", "pong": true}
- page {"id", "room": "bedroom"|"living", "actions": [...]}
  Mini {"id", "got": true} at once, then {"id", "status", "out"}
- page {"id", "yt": {"q", "shorts", "warm"}}       a YouTube search, read only
  Mini {"id", "got": true} at once, then {"id", "status", "out"}
- page {"id", "light": {"path", "body"}}           one light or one look
  Mini {"id", "got": true} at once, then {"id", "status", "out"}

Only the two rooms' presses, a YouTube search and the two light calls in
LIGHT_PATHS ride a line, never any other path. The lights came on
2026-12-18 (Chris: "I want no latency between a button press and the
lights"): through the door a light waited 100 to 860 ms for Cloudflare. A
light call runs through the server's own checks for the door, a confined
guest's room included (server.py _line_lights).
A line runs with the owner's rights, so it must not become a way into the
rest of the server. A search reads YouTube and touches neither room, so a
guest's line may carry one too (homectl/ytsearch.py).

Every press has an id, and claim() remembers ids for two minutes. When the
page gives up on a quiet line, it sends the same press through the door with
the id in X-Jarvis-Press, and the copy that arrives second is answered
without running. A slow line never presses a key twice.

aiortc is imported only when a line is asked for. A Mini without it still
starts, /rtc/offer answers 503, and the page keeps using the door.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

ROOMS = ("bedroom", "living")
# The door's calls that a press from a line may also arrive on, with its id.
PRESS_PATHS = frozenset({"/tvos/api/actions", "/living-room/api/actions"})
# The light calls a line carries: one light, and one look. Closed on purpose.
LIGHT_PATHS = frozenset({"/set", "/presets/apply"})
PRESS_HEADER = "X-Jarvis-Press"
PRESS_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
MAX_OFFER = 16384      # an offer from Safari is about 1 KB
MAX_MESSAGE = 16384    # the living room gateway's own limit for a press
MAX_REPLY = 60000      # under the 64 KB that Safari takes in one message
MAX_LINES = 6          # phones and tabs with a line at the same time
CONNECT_S = 15.0       # a line that has not connected by then is closed
IDLE_S = 30 * 60.0     # a line that carried nothing for this long is closed
CLAIM_S = 120.0
CLAIM_MAX = 4096
# The home network's own addresses, IPv4 only: the home Wi-Fi hands out IPv6
# with no route behind it, and whatever tries IPv6 there stalls.
HOME_NETS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))

# Runs one press for a room: (room, actions) -> (HTTP status, the answer).
Run = Callable[[str, list], "tuple[int, dict]"]
# Runs one light call: (path, body) -> (HTTP status, the answer).
LightRun = Callable[[str, dict], "tuple[int, dict]"]


class Unavailable(RuntimeError):
    """This machine has no WebRTC library (aiortc)."""


_lock = threading.Lock()
_claims: dict[str, float] = {}
_loop: asyncio.AbstractEventLoop | None = None
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rtc-press")
# Searches wait on YouTube for half a second, so they never hold up a press.
_search_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="rtc-search")
_lines: dict[int, "_Line"] = {}   # changed only on the loop's own thread


def claim(press_id: str) -> bool:
    """True the first time a press id arrives within CLAIM_S, else False."""
    now = time.monotonic()
    with _lock:
        # Ids arrive in time order, so the oldest is always first.
        while _claims:
            oldest = next(iter(_claims))
            if now - _claims[oldest] <= CLAIM_S and len(_claims) < CLAIM_MAX:
                break
            del _claims[oldest]
        if press_id in _claims:
            return False
        _claims[press_id] = now
        return True


def home_only(sdp: str) -> str:
    """The answer with every address that is not the home network's taken
    out: no public address, no Tailscale address and no IPv6."""
    kept = []
    for row in sdp.splitlines():
        if row.startswith("a=candidate:"):
            parts = row.split()
            try:
                address = ipaddress.ip_address(parts[4])
            except (IndexError, ValueError):
                continue
            if not any(address in net for net in HOME_NETS):
                continue
        kept.append(row)
    return "\r\n".join(kept) + "\r\n"


def available() -> bool:
    try:
        import aiortc  # noqa: F401
    except ImportError:
        return False
    return True


def answer(offer_sdp: str, run: Run, timeout: float = 8.0, lights: LightRun | None = None) -> str:
    """The Mini's answer to a page's offer, with home addresses only.

    Blocks the calling thread (a request's own), never the line's loop.
    Raises Unavailable when aiortc is not installed."""
    if not available():
        raise Unavailable("This Mini has no WebRTC library (aiortc), so presses use the door.")
    return asyncio.run_coroutine_threadsafe(_open(offer_sdp, run, lights), _start()).result(timeout)


def status() -> dict:
    """How many lines are open and connected, for /rtc/status."""
    loop = _loop
    if loop is None:
        return {"available": available(), "lines": 0, "connected": 0, "presses": 0}
    return asyncio.run_coroutine_threadsafe(_status(), loop).result(2)


class _Line:
    def __init__(self, pc):
        self.pc = pc
        self.made = self.used = time.monotonic()
        self.connected = False
        self.presses = 0

    async def close(self) -> None:
        _lines.pop(id(self), None)
        try:
            await self.pc.close()
        except Exception:
            pass


def _start() -> asyncio.AbstractEventLoop:
    """The one loop every line lives on, in its own thread."""
    global _loop
    with _lock:
        if _loop is None:
            loop = asyncio.new_event_loop()
            threading.Thread(target=loop.run_forever, name="rtc", daemon=True).start()
            asyncio.run_coroutine_threadsafe(_reap(), loop)
            _loop = loop
        return _loop


async def _open(offer_sdp: str, run: Run, lights: LightRun | None = None) -> str:
    from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

    while len(_lines) >= MAX_LINES:
        await min(_lines.values(), key=lambda line: line.used).close()
    # An empty list, never None: aiortc fills None with Google's STUN server,
    # and a public address in the answer is the one thing it must not have.
    pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    line = _Line(pc)
    _lines[id(line)] = line

    @pc.on("connectionstatechange")
    async def _state():
        if pc.connectionState == "connected":
            line.connected = True
        elif pc.connectionState in ("failed", "closed"):
            await line.close()

    @pc.on("datachannel")
    def _channel(channel):
        @channel.on("message")
        def _message(message):
            line.used = time.monotonic()
            asyncio.ensure_future(_hear(line, channel, message, run, lights))

    try:
        await pc.setRemoteDescription(RTCSessionDescription(sdp=offer_sdp, type="offer"))
        await pc.setLocalDescription(await pc.createAnswer())
    except Exception:
        await line.close()
        raise
    return home_only(pc.localDescription.sdp)


def _say(channel, message: dict) -> None:
    if channel.readyState != "open":
        return
    text = json.dumps(message, separators=(",", ":"), default=str)
    if len(text) > MAX_REPLY:
        out = dict(message.get("out") or {})
        if isinstance(out.get("results"), list) and out["results"]:
            # Trim YouTube search/next results to fit one message instead of
            # silently dropping every result while answering ok: true.
            trimmed = list(out["results"])
            while trimmed and len(text) > MAX_REPLY:
                trimmed = trimmed[:max(1, len(trimmed) - max(1, len(trimmed) // 4))] if len(trimmed) > 1 else []
                out["results"] = trimmed
                text = json.dumps({**message, "out": out}, separators=(",", ":"), default=str)
        if len(text) > MAX_REPLY:
            # The page reads only these from a press's answer.
            slim = {k: out[k] for k in ("ok", "message", "error", "woke", "tv_held") if k in out}
            text = json.dumps({**message, "out": slim}, separators=(",", ":"), default=str)
    channel.send(text)


async def _hear(line: _Line, channel, message, run: Run, lights: LightRun | None = None) -> None:
    if not isinstance(message, str) or len(message) > MAX_MESSAGE:
        return
    try:
        msg = json.loads(message)
    except ValueError:
        return
    if not isinstance(msg, dict) or not PRESS_ID.fullmatch(str(msg.get("id", ""))):
        return
    press = msg["id"]
    if msg.get("ping"):
        return _say(channel, {"id": press, "pong": True})
    # The Minecraft pad (Chris, 2026-11-08: "too much delay"). Its presses
    # come one after another with no wait on the phone, so they are run
    # here, at once and in the order they came, never in the pool, where
    # a key's up could pass its down. Each is one small datagram to the TV
    # app (mcpad), and nothing goes back.
    acts = msg.get("actions")
    if (msg.get("room") == "bedroom" and isinstance(acts, list) and 0 < len(acts) <= 8
            and all(isinstance(a, dict) and a.get("type") == "mc" for a in acts)):
        line.presses += 1
        try:
            run("bedroom", acts)
        except Exception:
            pass
        return
    _say(channel, {"id": press, "got": True})
    if isinstance(msg.get("yt"), dict):
        return await _youtube(channel, press, msg["yt"])
    if isinstance(msg.get("light"), dict):
        return await _light(line, channel, press, msg["light"], lights)
    room, actions = msg.get("room"), msg.get("actions")
    if room not in ROOMS or not isinstance(actions, list) or not actions:
        return _say(channel, {"id": press, "status": 400, "out": {"ok": False, "error": "That is not a press."}})
    if not claim(press):
        return _say(channel, {"id": press, "status": 200, "out": {"ok": True, "message": "Sent", "again": True}})
    line.presses += 1
    try:
        code, out = await asyncio.get_running_loop().run_in_executor(_pool, run, room, actions)
    except Exception as e:
        code, out = 500, {"ok": False, "error": str(e)}
    _say(channel, {"id": press, "status": code, "out": out})


async def _light(line: _Line, channel, press: str, ask: dict, lights: LightRun | None) -> None:
    """One light or one look from the line, answered as the door answers it."""
    path, body = ask.get("path"), ask.get("body")
    if lights is None or path not in LIGHT_PATHS or not isinstance(body, dict):
        return _say(channel, {"id": press, "status": 400, "out": {"ok": False, "error": "That is not a light press."}})
    if not claim(press):
        return _say(channel, {"id": press, "status": 200, "out": {"ok": True, "message": "Sent", "again": True}})
    line.presses += 1
    try:
        code, out = await asyncio.get_running_loop().run_in_executor(_pool, lights, path, dict(body))
    except Exception as e:
        code, out = 500, {"ok": False, "error": str(e)}
    _say(channel, {"id": press, "status": code, "out": out})


async def _youtube(channel, press: str, ask: dict) -> None:
    """A YouTube search on the line: the same answer as GET /youtube/search,
    or with `next`, as GET /youtube/next."""
    from homectl import ytsearch
    if isinstance(ask.get("next"), str):
        try:
            out = await asyncio.get_running_loop().run_in_executor(
                _search_pool, lambda: ytsearch.related(ask["next"]))
        except Exception as e:
            out = {"ok": False, "error": str(e)}
        return _say(channel, {"id": press, "status": 200, "out": out})
    warm = ask.get("warm")
    if isinstance(warm, list):
        ytsearch.warm([w for w in warm if isinstance(w, str)])
    words = ask.get("q")
    if not isinstance(words, str) or not words.strip():
        ytsearch.prime()
        return _say(channel, {"id": press, "status": 200, "out": {"ok": True}})
    try:
        out = await asyncio.get_running_loop().run_in_executor(
            _search_pool, lambda: ytsearch.search(words, shorts=ask.get("shorts") is True))
    except Exception as e:
        out = {"ok": False, "error": str(e)}
    _say(channel, {"id": press, "status": 200, "out": out})


async def _reap() -> None:
    """Closes lines that never connected, and lines nobody used for a while."""
    while True:
        await asyncio.sleep(5)
        now = time.monotonic()
        for line in list(_lines.values()):
            if (not line.connected and now - line.made > CONNECT_S) or now - line.used > IDLE_S:
                await line.close()


async def _status() -> dict:
    lines = list(_lines.values())
    return {"available": available(), "lines": len(lines),
            "connected": sum(1 for line in lines if line.connected),
            "presses": sum(line.presses for line in lines)}
