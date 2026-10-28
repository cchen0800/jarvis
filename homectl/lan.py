"""Govee LAN control: local, instant, and not rate limited.

Needs 'LAN Control' switched on per device in the Govee app. Devices that do not
support it simply never answer the scan, and the caller falls back to cloud.
"""
from __future__ import annotations

import fcntl
import json
import socket
import struct
import threading
import time

from . import config

MCAST = "239.255.255.250"
QUIET_ENOUGH = 0.6          # no new light for this long ends the scan early
SCAN_PORT = 4001
LISTEN_PORT = 4002
CONTROL_PORT = 4003

_cache: dict[str, dict] = {}
_cache_at = 0.0
_scanned_at = 0.0           # the last scan, heard or not: a quiet one is not run again at once
# A light's IP does not move on a home LAN with reserved leases, but the scan
# to find it costs three seconds. Serving a stale map instantly and refreshing
# behind the request is the difference between a command that feels instant
# and one that waits three seconds because nobody spoke for five minutes.
CACHE_TTL = 6 * 3600        # how long a map may be SERVED
REFRESH_AFTER = 600         # how old before a background rescan is kicked off
CACHE_FILE = config.APP_DIR / "var" / "lan.cache.json"
# Every Claude session gets its own mcp_server.py over SSH, so several of these
# processes run at once, each with its own copy of this module. A Govee scan
# reply always lands on LISTEN_PORT, never on whichever ephemeral port a socket
# happens to pick, so two processes scanning at the same moment are two sockets
# bound to that one port fighting over the same reply: only one of them ever
# sees it, and it is not always this one. A light that answers can then look
# permanently cloud-only to a process that lost that coin flip. This lock makes
# the scan itself exclusive across processes, so there is only ever one socket
# on LISTEN_PORT to begin with.
LAN_SCAN_LOCK_FILE = config.APP_DIR / "var" / "lan.scan.lock"
_refreshing = threading.Lock()


def _load_cache() -> None:
    """Warm the map from disk, so a daemon restart is not a three second wait."""
    global _cache, _cache_at
    if _cache:
        return
    try:
        blob = json.loads(CACHE_FILE.read_text())
        if time.time() - blob.get("at", 0) < CACHE_TTL:
            _cache, _cache_at = blob.get("map") or {}, blob["at"]
    except Exception:
        pass


def _save_cache() -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": _cache_at, "map": _cache}))
        tmp.replace(CACHE_FILE)
    except Exception:
        pass


def _rescan_soon() -> None:
    """Refresh the map off the request path. Only one at a time."""
    if not _refreshing.acquire(blocking=False):
        return

    def work() -> None:
        try:
            discover(refresh=True)
        except Exception:
            pass
        finally:
            _refreshing.release()

    threading.Thread(target=work, daemon=True, name="lan-rescan").start()


def _socket() -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    except OSError:
        pass
    s.bind(("0.0.0.0", LISTEN_PORT))
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                     struct.pack("4sl", socket.inet_aton(MCAST), socket.INADDR_ANY))
    except OSError:
        pass
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)
    s.settimeout(0.5)
    return s


def discover(timeout: float = 3.0, refresh: bool = False) -> dict[str, dict]:
    """Map of device id -> {ip, sku}. Cached, since scanning costs a few seconds."""
    global _cache, _cache_at, _scanned_at
    if not refresh:
        _load_cache()
        if _cache and time.time() - _cache_at < CACHE_TTL:
            if time.time() - max(_cache_at, _scanned_at) > REFRESH_AFTER:
                _rescan_soon()      # returns the old map now, fresh one later
            return _cache
        if time.time() - _scanned_at < REFRESH_AFTER:
            return {}               # a scan heard no light a moment ago: nobody waits for another

    LAN_SCAN_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LAN_SCAN_LOCK_FILE, "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            # Another process may have just finished the scan we were about to
            # do while we were waiting for the lock. Its answer is as fresh as
            # ours would be, so use it instead of keying up the radio twice.
            if not refresh:
                _load_cache()
                if _cache and time.time() - _cache_at < REFRESH_AFTER:
                    return _cache

            msg = json.dumps({"msg": {"cmd": "scan",
                                       "data": {"account_topic": "reserve"}}}).encode()
            found: dict[str, dict] = {}
            s = _socket()
            try:
                deadline = time.time() + timeout
                next_send = 0.0
                last_new = time.time()
                while time.time() < deadline:
                    if time.time() >= next_send:
                        s.sendto(msg, (MCAST, SCAN_PORT))
                        next_send = time.time() + 1.0
                    try:
                        data, addr = s.recvfrom(4096)
                    except socket.timeout:
                        # Everything that was going to answer has answered: a
                        # full three second window is only needed when the
                        # room is silent.
                        if found and time.time() - last_new > QUIET_ENOUGH:
                            break
                        continue
                    try:
                        d = json.loads(data.decode()).get("msg", {}).get("data", {})
                        if d.get("device"):
                            if d["device"] not in found:
                                last_new = time.time()
                            found[d["device"]] = {"ip": d.get("ip", addr[0]),
                                                   "sku": d.get("sku", "?")}
                    except (ValueError, KeyError):
                        continue
            finally:
                s.close()

            _scanned_at = time.time()
            # A scan that heard nothing is a quiet radio, not a room with no
            # lights. Saved, the empty map made every later inventory wait
            # for a scan of its own (2026-10-21 audit). The map stays, and
            # it still ends at CACHE_TTL from the last scan that heard a light.
            if not found:
                return _cache if time.time() - _cache_at < CACHE_TTL else {}
            _cache, _cache_at = found, time.time()
            _save_cache()
            return found
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


# One reusable send socket. Creating and closing a socket per packet capped
# animation at about 5 fps, which is far too choppy for sound-reactive lighting.
_send_sock: socket.socket | None = None
_send_lock = threading.Lock()


def _sender() -> socket.socket:
    global _send_sock
    if _send_sock is None:
        _send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _send_sock.setblocking(False)
    return _send_sock


def _send(ip: str, payload: dict, repeat: int = 2) -> None:
    """LAN control is fire-and-forget UDP, so a dropped packet is a silently
    ignored command. Discrete changes are sent twice; the devices are idempotent.
    Animation frames pass repeat=1, since a missed frame is invisible."""
    blob = json.dumps({"msg": payload}, separators=(",", ":")).encode()
    with _send_lock:
        sock = _sender()
        for i in range(max(1, repeat)):
            try:
                sock.sendto(blob, (ip, CONTROL_PORT))
            except BlockingIOError:
                return          # kernel buffer full: drop this frame, not a crash
            except OSError:
                return          # unreachable right now; discovery will re-resolve
            if i + 1 < repeat:
                time.sleep(0.04)


# What each light was last sent, so a glide (homectl/fade.py) knows where it
# starts without asking the light. Asking costs a read on the shared reply
# port, and two reads at once lose one (the 2026-10-26 lights audit).
_last: dict[str, dict] = {}
# A glide holds a turn number for its light. Any other command for that light
# takes a new number, and the glide sees it and stops: a look, a show or a
# stream that comes in the middle of a glide always wins.
_turns: dict[str, int] = {}
_turns_lock = threading.Lock()


def claim(ip: str) -> int:
    """A new turn for this light. A glide that holds an older one stops."""
    with _turns_lock:
        _turns[ip] = _turns.get(ip, 0) + 1
        return _turns[ip]


def holds(ip: str, turn_no: int) -> bool:
    return _turns.get(ip, 0) == turn_no


def last(ip: str) -> dict | None:
    """What this light was last sent, and when ("at"). None if nothing yet."""
    got = _last.get(ip)
    return dict(got) if got else None


def _mark(ip: str, **fields) -> None:
    entry = _last.setdefault(ip, {})
    entry.update(fields)
    entry["at"] = time.time()


def _go(ip: str, glide: int | None) -> bool:
    """A plain command takes a new turn. A glide's step goes only while its
    turn is still the light's."""
    if glide is None:
        claim(ip)
        return True
    return holds(ip, glide)


def turn(ip: str, on: bool, repeat: int = 2, glide: int | None = None) -> bool:
    if not _go(ip, glide):
        return False
    _send(ip, {"cmd": "turn", "data": {"value": 1 if on else 0}}, repeat=repeat)
    _mark(ip, on=bool(on))
    return True


def brightness(ip: str, pct: int, repeat: int = 2, glide: int | None = None) -> bool:
    if not _go(ip, glide):
        return False
    pct = max(1, min(100, int(pct)))
    _send(ip, {"cmd": "brightness", "data": {"value": pct}}, repeat=repeat)
    _mark(ip, brightness=pct)
    return True


def color(ip: str, r: int, g: int, b: int, repeat: int = 2, glide: int | None = None) -> bool:
    if not _go(ip, glide):
        return False
    _send(ip, {"cmd": "colorwc",
               "data": {"color": {"r": int(r), "g": int(g), "b": int(b)},
                        "colorTemInKelvin": 0}},
          repeat=repeat)
    _mark(ip, rgb=(int(r), int(g), int(b)), kelvin=None)
    return True


def color_temp(ip: str, kelvin: int, repeat: int = 2, glide: int | None = None) -> bool:
    if not _go(ip, glide):
        return False
    _send(ip, {"cmd": "colorwc",
               "data": {"color": {"r": 0, "g": 0, "b": 0},
                        "colorTemInKelvin": int(kelvin)}},
          repeat=repeat)
    _mark(ip, kelvin=int(kelvin), rgb=None)
    return True


def status(ip: str, timeout: float = 1.5) -> dict | None:
    """Ask a LAN device for its real state.

    Cloud state reads do NOT reflect LAN-set values: Govee's servers never see a
    LAN command, so /devices/state keeps returning whatever was last set through
    the cloud. For LAN devices this is the only accurate read.
    """
    s = _socket()
    try:
        s.sendto(json.dumps({"msg": {"cmd": "devStatus", "data": {}}}).encode(),
                 (ip, CONTROL_PORT))
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                continue
            if addr[0] != ip:
                continue
            try:
                msg = json.loads(data.decode()).get("msg", {})
                if msg.get("cmd") == "devStatus":
                    return msg.get("data", {})
            except ValueError:
                continue
    finally:
        s.close()
    return None
