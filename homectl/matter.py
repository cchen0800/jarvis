"""Matter: the local way to a light that has no LAN Control.

The six bulbs in the living room floor lamps (Govee H600B) take commands
through Govee's cloud and nothing faster: their page in the Govee app has no
LAN Control switch (Chris, 2026-10-10). It does have "Matter". Matter is a
standard that lets a controller on the same Wi-Fi command a light directly,
with no cloud in between, so a light show can send a lamp bulb a colour many
times a second, the way it does for the TV strip.

The controller is not in this repo. It is the Open Home Foundation's Matter
server (the npm package `matter-server`, the one Home Assistant uses), which
runs on the Mini from ~/apps/matter-server and listens on the Mini's own
address only (127.0.0.1:5580). This module is the small client for it: one
WebSocket, kept open, on a thread of its own.

A bulb is paired once with the code from its Matter page in the Govee app
(tools/matter_pair.py). The controller then calls it by a node number. A
bulb's network address (MAC) is the last six bytes of its Govee id, and the
bulb reports the same address over Matter, so which node is which bulb is
read, never asked.

No Matter server, or a bulb that is not paired, is not an error anywhere:
`node_for()` answers None and the light stays on the cloud.
"""
from __future__ import annotations

import asyncio
import colorsys
import itertools
import json
import threading
import time

from . import config, devmode

URL = "ws://127.0.0.1:5580/ws"
CONNECT_WAIT_S = 2.0
RETRY_S = 20.0              # after a failed connect, do not try again sooner
NODES_KEEP_S = 30.0

# Cluster numbers (the Matter name for a group of commands) and the
# attribute that holds a device's network interfaces.
ON_OFF, LEVEL, COLOUR = 6, 8, 768
MAC_PATH_CLUSTER = 51       # General Diagnostics; attribute 0 is NetworkInterfaces

_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None
_ws = None
_ids = itertools.count(1)
_waiting: dict[str, asyncio.Future] = {}
_unanswered: dict[int, tuple] = {}  # node -> (its last command's answer to come, when it was sent)
_turns: dict[int, threading.Lock] = {}
_failed_at = 0.0
_nodes: dict[str, dict] = {}        # MAC (upper, colons) -> {"node": id, "endpoint": n, "available": bool}
_nodes_at = 0.0


def enabled() -> bool:
    """Off in the dev profile and when settings say so: a test never talks
    to the real controller."""
    if devmode.PROFILE == "dev" or devmode.faking("lights"):
        return False
    return str(config.ENV.get("MATTER", "on")).lower() not in ("off", "0", "no", "false")


# ------------------------------------------------------------ the socket

_connect_lock = threading.Lock()


async def _reader(ws) -> None:
    global _ws
    try:
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            fut = _waiting.pop(str(msg.get("message_id", "")), None)
            if fut is not None and not fut.done():
                fut.set_result(msg)
    except Exception:
        pass
    finally:
        if _ws is ws:
            _ws = None
            for fut in list(_waiting.values()):
                if not fut.done():
                    fut.set_result({"error_code": -1, "details": "the Matter server went away"})
            _waiting.clear()


async def _open():
    global _ws
    import websockets
    ws = await asyncio.wait_for(websockets.connect(URL, max_size=None), CONNECT_WAIT_S)
    await asyncio.wait_for(ws.recv(), CONNECT_WAIT_S)        # the server's hello
    _ws = ws
    asyncio.ensure_future(_reader(ws))
    return ws


def _start_loop() -> asyncio.AbstractEventLoop:
    global _loop
    with _lock:
        if _loop is None or _loop.is_closed():
            loop = asyncio.new_event_loop()
            threading.Thread(target=loop.run_forever, daemon=True, name="matter").start()
            _loop = loop
        return _loop


def _connected() -> bool:
    """True with an open socket. A server that is not there is asked again
    only every RETRY_S, so a light command never waits on it twice."""
    global _failed_at
    if _ws is not None:
        return True
    if not enabled() or time.time() - _failed_at < RETRY_S:
        return False
    with _connect_lock:
        if _ws is not None:
            return True
        if time.time() - _failed_at < RETRY_S:
            return False
        loop = _start_loop()
        try:
            asyncio.run_coroutine_threadsafe(_open(), loop).result(CONNECT_WAIT_S * 2 + 1)
            return True
        except Exception:
            _failed_at = time.time()
            return False


async def _send(command: str, args: dict | None, wait: bool, mid: str | None = None):
    ws = _ws
    if ws is None:
        return {"error_code": -1, "details": "no Matter server"}
    mid = mid or str(next(_ids))
    fut = None
    if wait:
        fut = asyncio.get_running_loop().create_future()
        _waiting[mid] = fut
    await ws.send(json.dumps({"message_id": mid, "command": command, "args": args or {}}))
    return await fut if fut is not None else None


def ask(command: str, args: dict | None = None, timeout: float = 10.0) -> dict:
    """One command, and its answer: {"result": ...} or {"error_code", "details"}."""
    if not _connected():
        return {"error_code": -1, "details": "no Matter server"}
    mid = str(next(_ids))
    try:
        answer = asyncio.run_coroutine_threadsafe(_send(command, args, True, mid=mid), _loop)
        if command == "device_command" and args:
            _unanswered[args.get("node_id")] = (answer, time.time())
        return answer.result(timeout)
    except Exception as e:
        try:
            _loop.call_soon_threadsafe(_waiting.pop, mid, None)
        except Exception:
            pass
        return {"error_code": -1, "details": f"{type(e).__name__}: {e}"}


def tell(command: str, args: dict | None = None) -> bool:
    """One command with no wait for its answer: a frame of a light show."""
    if not _connected():
        return False
    asyncio.run_coroutine_threadsafe(_send(command, args, False), _loop)
    return True


# -------------------------------------------------------------- the nodes

def _mac_of(node: dict) -> str | None:
    """The bulb's Wi-Fi address, from what it reports about its network."""
    for path, value in (node.get("attributes") or {}).items():
        parts = path.split("/")
        if len(parts) == 3 and parts[1] == str(MAC_PATH_CLUSTER) and parts[2] == "0":
            for face in value or []:
                raw = face.get("4") if isinstance(face, dict) else None       # HardwareAddress
                raw = raw if raw is not None else (face.get("hardwareAddress") if isinstance(face, dict) else None)
                mac = _as_mac(raw)
                if mac:
                    return mac
    return None


def _as_mac(raw) -> str | None:
    """A hardware address in any of the shapes a Matter server gives it."""
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        data = bytes(raw)
    elif isinstance(raw, list):
        data = bytes(int(b) & 255 for b in raw)
    else:
        text = str(raw).strip()
        clean = text.replace(":", "").replace("-", "")
        if len(clean) == 12 and all(c in "0123456789abcdefABCDEF" for c in clean):
            data = bytes.fromhex(clean)
        else:
            import base64
            try:
                data = base64.b64decode(text, validate=True)
            except Exception:
                return None
    if len(data) != 6:
        return None
    return ":".join(f"{b:02X}" for b in data)


def _light_endpoint(node: dict) -> int:
    """Where on the device the light is: the first endpoint with on/off."""
    found = sorted({int(p.split("/")[0]) for p in (node.get("attributes") or {})
                    if p.split("/")[1:2] == [str(ON_OFF)] and p.split("/")[0] != "0"})
    return found[0] if found else 1


def nodes(refresh: bool = False) -> dict[str, dict]:
    """Every paired device by its Wi-Fi address."""
    global _nodes, _nodes_at
    if not refresh and time.time() - _nodes_at < NODES_KEEP_S:
        return _nodes
    got = ask("get_nodes", timeout=6.0)
    rows = got.get("result")
    if not isinstance(rows, list):
        _nodes_at = time.time() - NODES_KEEP_S + 5      # look again soon, not at once
        return _nodes
    out = {}
    for node in rows:
        mac = _mac_of(node)
        if mac:
            out[mac] = {"node": node.get("node_id"), "endpoint": _light_endpoint(node),
                        "available": bool(node.get("available"))}
    _nodes, _nodes_at = out, time.time()
    return out


def node_for(device: str, refresh: bool = False) -> dict | None:
    """The paired Matter device for a Govee light, by the light's id: the
    last six bytes of a Govee id are the bulb's Wi-Fi address. None when
    the light is not paired, is off the network, or no server answers."""
    if not enabled():
        return None
    mac = ":".join(str(device).upper().split(":")[-6:])
    found = nodes(refresh).get(mac)
    return found if found and found.get("available") else None


# ------------------------------------------------------------- commands

# A bulb answers "ok" before it has drawn the change. A change of another
# kind (a level after a colour, a colour after a level, a white after
# either) that reaches it in that time throws the first one away, and the
# bulb still answers "ok" to both. Measured on the six H600B on 2026-10-11
# against Govee's own read of each bulb: two changes sent at the same moment
# lost the first one 15 times of 15, and 0.2 s after the first answer both
# were kept 60 times of 60. So two kinds of change for one bulb go one after
# the other, with this long between.
GAP_S = 0.3
LIVE_WAIT_S = 1.4       # how long a live read of a bulb is waited for
ANSWER_WAIT_S = 5.0     # how long a command's answer is waited for

# A command with no answer in that time is not gone. The Matter server goes
# on sending it, and a bulb that was off the air takes it when it is back:
# of 7,000 commands on 2026-10-12, 20 were answered after more than 5 s, and
# the latest after 14 s. A newer command sent in that time lands at the same
# moment, and the bulb can take the old one last. That day a show's start
# level, 11 s old, landed on top of a level Chris had just set, and the bulb
# stayed at 100 %. So a bulb's next command waits for the one before it to
# be answered, up to this long after it was sent.
LATE_S = 15.0


def _settle(node_id) -> None:
    """Wait for this bulb's last command to be answered, if it has not been."""
    answer, sent = _unanswered.get(node_id) or (None, 0.0)
    if answer is None or answer.done():
        return
    try:
        answer.result(max(0.0, sent + LATE_S - time.time()))
    except Exception:
        pass


def _command(node: dict, cluster: int, name: str, payload: dict, wait: bool) -> dict | bool:
    args = {"node_id": node["node"], "endpoint_id": node["endpoint"], "cluster_id": cluster,
            "command_name": name, "payload": payload}
    if not wait:
        return tell("device_command", args)
    with _lock:
        turn = _turns.setdefault(node["node"], threading.Lock())
    with turn:      # one command at a time for a bulb, in the order they were asked for
        _settle(node["node"])
        return ask("device_command", args, timeout=ANSWER_WAIT_S)


def _ok(answer) -> bool:
    return answer is True or (isinstance(answer, dict) and "error_code" not in answer)


def turn(node: dict, on: bool, wait: bool = True) -> bool:
    return _ok(_command(node, ON_OFF, "On" if on else "Off", {}, wait))


def brightness(node: dict, pct: int, fade_s: float = 0.0, wait: bool = True) -> bool:
    level = max(1, min(254, round(max(1, min(100, int(pct))) * 2.54)))
    return _ok(_command(node, LEVEL, "MoveToLevelWithOnOff",
                        {"level": level, "transitionTime": round(fade_s * 10),
                         "optionsMask": 0, "optionsOverride": 0}, wait))


def hue_sat(r: int, g: int, b: int) -> tuple[int, int]:
    """A colour as the bulb takes it: hue and saturation, 0 to 254 each. Two
    colours with the same pair are one colour to the bulb."""
    h, s, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return round(h * 254), round(s * 254)


def color_hs(node: dict, hue: int, sat: int, fade_s: float = 0.0, wait: bool = True) -> bool:
    """A colour in the bulb's own numbers (see hue_sat), at full strength."""
    return _ok(_command(node, COLOUR, "MoveToHueAndSaturation",
                        {"hue": max(0, min(254, int(hue))), "saturation": max(0, min(254, int(sat))),
                         "transitionTime": round(fade_s * 10),
                         "optionsMask": 0, "optionsOverride": 0}, wait))


def stop_colour(node: dict, wait: bool = True) -> bool:
    """End a colour fade where it is. A level or a white sent into a fade is
    lost (see GAP_S), so a fade is stopped first and the next change waits
    GAP_S after this."""
    return _ok(_command(node, COLOUR, "StopMoveStep", {"optionsMask": 0, "optionsOverride": 0}, wait))


def color(node: dict, r: int, g: int, b: int, fade_s: float = 0.0, wait: bool = True) -> bool:
    """A colour at full strength: how bright is the level's job."""
    return color_hs(node, *hue_sat(r, g, b), fade_s=fade_s, wait=wait)


def color_temp(node: dict, kelvin: int, fade_s: float = 0.0, wait: bool = True) -> bool:
    mireds = round(1_000_000 / max(1000, min(10000, int(kelvin))))
    return _ok(_command(node, COLOUR, "MoveToColorTemperature",
                        {"colorTemperatureMireds": mireds, "transitionTime": round(fade_s * 10),
                         "optionsMask": 0, "optionsOverride": 0}, wait))


def both(node: dict, rgb: tuple[int, int, int] | None, pct: int | None, fade_s: float = 0.0,
         colour_first: bool = False) -> bool:
    """A level and a colour for one bulb, one after the other with GAP_S
    between them. Never side by side: see GAP_S. The level goes first, so a
    bulb that is off is on when its colour arrives (a bulb that is off
    ignores a colour). `colour_first` is for a bulb known to be on."""
    steps = []
    if pct is not None:
        steps.append(lambda: brightness(node, pct, fade_s=fade_s))
    if rgb is not None:
        steps.append(lambda: color(node, *rgb, fade_s=fade_s))
    if colour_first:
        steps.reverse()
    for i, step in enumerate(steps):
        if i:
            time.sleep(GAP_S)
        if not step():
            return False
    return True


def state(node: dict, live: bool = False) -> dict | None:
    """What the bulb last reported: {"on", "brightness", and "color" or
    "colorTemInKelvin"}. None when the server does not answer.

    The server's copy is what the bulb last reported, and a bulb on a bad
    Wi-Fi link stops reporting for up to two minutes before the server
    notices. `live` asks the bulb itself (one command, so not for a page
    that asks every few seconds). None then means the bulb did not answer."""
    ep = node["endpoint"]
    if live:
        paths = [f"{ep}/{ON_OFF}/0", f"{ep}/{LEVEL}/0",
                 f"{ep}/{COLOUR}/0", f"{ep}/{COLOUR}/1", f"{ep}/{COLOUR}/7", f"{ep}/{COLOUR}/8"]
        got = ask("read_attribute", {"node_id": node["node"], "attribute_path": paths}, timeout=LIVE_WAIT_S)
        attrs = got.get("result") if isinstance(got.get("result"), dict) else None
        if not attrs or f"{ep}/{ON_OFF}/0" not in attrs:
            return None
    else:
        got = ask("get_node", {"node_id": node["node"]}, timeout=4.0)
        attrs = (got.get("result") or {}).get("attributes") if isinstance(got.get("result"), dict) else None
        if not attrs:
            return None

    def at(cluster: int, attribute: int):
        return attrs.get(f"{ep}/{cluster}/{attribute}")

    out: dict = {"on": bool(at(ON_OFF, 0))}
    level = at(LEVEL, 0)
    if isinstance(level, int):
        out["brightness"] = max(1, min(100, round(level / 2.54)))
    mode, mireds = at(COLOUR, 8), at(COLOUR, 7)
    if mode == 2 and isinstance(mireds, int) and mireds > 0:
        out["colorTemInKelvin"] = round(1_000_000 / mireds / 100) * 100
    elif mode == 0 and isinstance(at(COLOUR, 0), int) and isinstance(at(COLOUR, 1), int):
        r, g, b = colorsys.hsv_to_rgb(at(COLOUR, 0) / 254, at(COLOUR, 1) / 254, 1.0)
        out["color"] = {"r": round(r * 255), "g": round(g * 255), "b": round(b * 255)}
    return out


def pair(code: str, timeout: float = 120.0) -> dict:
    """Pair a device that is already on the Wi-Fi, with the code from its
    Matter page in the maker's app."""
    global _nodes_at
    got = ask("commission_with_code", {"code": "".join(str(code).split()).replace("-", ""),
                                      "network_only": True}, timeout=timeout)
    _nodes_at = 0.0
    return got
