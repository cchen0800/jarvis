"""The TP-Link plug in the living room, over its own encrypted channel.

Two surprises live here, and both cost an afternoon on 2026-09-19.

The first: an EP10 looks like an old Kasa plug and is not one. Old plugs take
a command on port 9999 scrambled with a fixed key and no login at all. This
one refuses that port outright. On firmware 1.1.1 it listens on the ordinary
web port and speaks KLAP: a two-step hello that proves both sides know Chris's
TP-Link password, then AES for every message after it. So the password is not
optional and there is no anonymous way in.

The second: KLAP is the envelope, not the language. Ask it the modern question
(`get_device_info`, the one every Tapo device answers) and it replies "module
not support". Inside the new envelope it still wants the old Kasa words,
`{"system": {"get_sysinfo": {}}}`. New locks, old vocabulary.

The password never leaves the Mini and is never sent in the clear: only a hash
of it goes over the wire, and only as part of a number both sides compute.
"""
from __future__ import annotations

import hashlib
import http.cookiejar
import json
import secrets
import threading
import time
import urllib.request

from . import config

# Its own name for itself, read off the device. Kept here so a lookup by name
# works before the plug has ever answered.
ALIAS = "Living room ikea lamp"
MAC = "B8:FB:B3:1A:F1:A2"
MODEL = "EP10"

CACHE_FILE = config.APP_DIR / "var" / "kasa.cache.json"
# A KLAP session outlives a handful of commands but not a plug reboot, and the
# plug never says which. Re-greeting costs two quick calls, so the session is
# cheap to throw away and expensive to trust for long.
SESSION_TTL = 600
TIMEOUT = 8

_lock = threading.Lock()
_session: dict | None = None


def _sha1(b: bytes) -> bytes:
    return hashlib.sha1(b).digest()


def _sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def credentials() -> tuple[str, str]:
    """Chris's TP-Link login, from .env. He typed the keys in mixed case, so
    every spelling is accepted rather than failing on a capital letter."""
    def pick(*names):
        for n in names:
            for key, value in config.ENV.items():
                if key.lower() == n.lower() and value:
                    return value
        return ""
    user = pick("TPLink_User", "TPLINK_USER", "TP_LINK_USER")
    password = pick("TPLink_Pass", "TPLINK_PASS", "TP_LINK_PASSWORD")
    if not user or not password:
        raise RuntimeError(
            "TPLink_User and TPLink_Pass are missing from .env. The plug will "
            "not answer without them; there is no anonymous way in.")
    return user, password


# ---------------------------------------------------------------- finding it

def _cached_ip() -> str | None:
    try:
        return json.loads(CACHE_FILE.read_text()).get("ip") or None
    except Exception:
        return None


def _remember_ip(ip: str) -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps({"ip": ip, "at": time.time()}))
    except Exception:
        pass


# TP-Link's own "are you there" packet, the one the Kasa app sends. Sixteen
# bytes with a checksum baked in; the plug answers with its address, its model
# and its MAC. Discovery beats scanning on every count: it is one packet
# instead of 254 connections, it takes under a second, and it finds the plug
# wherever the router has moved it.
PROBE = bytes.fromhex("020000010000000000000000463cb5d3")
PROBE_PORT = 20002


def discover(timeout: float = 3.0) -> str | None:
    """Shout once and see if the plug answers. Returns its address, or None."""
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.4)
    want = MAC.lower().replace(":", "").replace("-", "")
    try:
        for target in ("255.255.255.255", "192.168.1.255"):
            for _ in range(2):
                try:
                    sock.sendto(PROBE, (target, PROBE_PORT))
                except OSError:
                    pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                packet, sender = sock.recvfrom(4096)
            except OSError:
                continue
            try:
                found = json.loads(packet[16:]).get("result", {})
            except Exception:
                continue
            mac = str(found.get("mac", "")).lower().replace(":", "").replace("-", "")
            if mac == want:
                return sender[0]
    finally:
        try:
            sock.close()
        except Exception:
            pass
    return None


def _reachable(ip: str) -> bool:
    """Does anything still answer at this address? A cached address goes stale
    the moment the router hands the plug a different one."""
    import socket
    sock = socket.socket()
    sock.settimeout(1.5)
    try:
        sock.connect((ip, 80))
        return True
    except Exception:
        return False
    finally:
        try:
            sock.close()
        except Exception:
            pass


def address() -> str:
    ip = _cached_ip()
    if ip and _reachable(ip):
        return ip
    found = discover()
    if not found:
        raise RuntimeError(
            f"The {ALIAS} is not answering on this network. Its own app shows "
            "which wifi it is on.")
    _remember_ip(found)
    return found


# ------------------------------------------------------------- the handshake

def _greet(ip: str) -> dict:
    """Prove both sides know the password, then keep the keys that come of it."""
    user, password = credentials()
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def post(path: str, body: bytes, query: str = "") -> bytes:
        req = urllib.request.Request(f"http://{ip}/app/{path}{query}",
                                     data=body, method="POST")
        return opener.open(req, timeout=TIMEOUT).read()

    mine = secrets.token_bytes(16)
    reply = post("handshake1", mine)
    theirs, proof = reply[:16], reply[16:48]

    auth = _sha256(_sha1(user.encode()) + _sha1(password.encode()))
    if _sha256(mine + theirs + auth) != proof:
        raise RuntimeError(
            "The plug refused the TP-Link login in .env. Check TPLink_User "
            "and TPLink_Pass against the Kasa app.")
    post("handshake2", _sha256(theirs + mine + auth))

    seed = mine + theirs + auth
    iv_seq = _sha256(b"iv" + seed)
    return {
        "ip": ip, "opener": opener, "at": time.time(),
        "key": _sha256(b"lsk" + seed)[:16],
        "iv": iv_seq[:12],
        "seq": int.from_bytes(iv_seq[-4:], "big", signed=True),
        "sig": _sha256(b"ldk" + seed)[:28],
    }


def _session_now(fresh: bool = False) -> dict:
    global _session
    if fresh:
        _session = None
    if _session and time.time() - _session["at"] < SESSION_TTL:
        return _session
    _session = _greet(address())
    return _session


def _send(session: dict, payload: dict) -> dict:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    session["seq"] += 1
    counter = session["seq"].to_bytes(4, "big", signed=True)
    body = json.dumps(payload).encode()
    pad = 16 - len(body) % 16
    body += bytes([pad]) * pad
    nonce = session["iv"] + counter
    box = Cipher(algorithms.AES(session["key"]), modes.CBC(nonce))
    enc = box.encryptor()
    sealed = enc.update(body) + enc.finalize()
    signed = _sha256(session["sig"] + counter + sealed) + sealed
    req = urllib.request.Request(
        f"http://{session['ip']}/app/request?seq={session['seq']}",
        data=signed, method="POST")
    back = session["opener"].open(req, timeout=TIMEOUT).read()
    dec = box.decryptor()
    plain = dec.update(back[32:]) + dec.finalize()
    return json.loads(plain[:-plain[-1]])


def command(payload: dict) -> dict:
    """One command, re-greeting once if the plug has forgotten us."""
    with _lock:
        try:
            return _send(_session_now(), payload)
        except Exception:
            return _send(_session_now(fresh=True), payload)


# -------------------------------------------------------------- what it does

def sysinfo() -> dict:
    out = command({"system": {"get_sysinfo": {}}})
    info = out.get("system", {}).get("get_sysinfo")
    if not isinstance(info, dict) or info.get("err_code"):
        raise RuntimeError(f"The plug answered but would not say how it is: {out}")
    return info


def state() -> dict:
    """The plug in the same words a light is described in, so a caller that
    already knows how to read a bulb needs nothing new."""
    info = sysinfo()
    on = bool(info.get("relay_state"))
    return {
        "name": info.get("alias") or ALIAS,
        "transport": "lan",
        "reachable": True,
        "online": True,
        "on": on,
        # A plug has one knob. Saying 100% when it is on keeps every readout
        # and every meter on the phone honest without a special case.
        "brightness": 100 if on else 0,
        "supports": ["turn"],
        "model": info.get("model", MODEL),
        "mac": info.get("mac", MAC),
        "signal": info.get("rssi"),
    }


def set_on(on: bool) -> dict:
    out = command({"system": {"set_relay_state": {"state": 1 if on else 0}}})
    err = out.get("system", {}).get("set_relay_state", {}).get("err_code")
    if err:
        raise RuntimeError(f"The plug refused to switch: {out}")
    return {"ok": True, "name": ALIAS, "on": on}
