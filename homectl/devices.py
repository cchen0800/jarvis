"""Device keys: the iPhone app's own way in on the home Wi-Fi.

The public door is slow for a remote. Every press goes out to Cloudflare and
back, 100 to 260 ms, where the same press over the Wi-Fi takes about 20 ms
(measured 2026-10-02). So the iPhone app talks to the Mini straight over the
Wi-Fi when it is home, and through the public door when it is not.

On the Wi-Fi there is no Google login, so the app needs a key of its own.
It is not HOMECTL_TOKEN on purpose:
- **One key per device.** Forget the phone and only the phone stops working.
- **Only a hash is stored.** var/devices.json cannot be read back into a key.
- **The Wi-Fi only.** server.py accepts a key from a private address that
  did not come through Caddy, and nowhere else.
- **Minted behind Google.** Only the owner, signed in through the public door
  (or holding the token), gets a new key. A key cannot mint another key.

Delete var/devices.json to forget every device at once.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import secrets
import socket
import threading
import time
from pathlib import Path

from . import config

FILE = config.APP_DIR / "var" / "devices.json"
COOKIE = "jarvis_device"
HEADER = "X-Jarvis-Device"
NAME = re.compile(r"^[\w .'-]{1,40}$")
KEY = re.compile(r"^[a-f0-9]{64}$")
# "last used" is written at most this often, so a remote press is not a disk write.
TOUCH_EVERY_S = 300

_lock = threading.Lock()
# A home network's own addresses. Not ipaddress.is_private, which also
# counts the documentation ranges and other addresses no Wi-Fi hands out.
HOME_NETS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7", "fe80::/10"))


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _load(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or FILE).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict, path: Path | None = None) -> None:
    path = path or FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.chmod(0o600)
    tmp.replace(path)


def mint(name: str, path: Path | None = None) -> str:
    """A new key for this device. The same name again replaces the old key,
    so reinstalling the app leaves one entry, not two."""
    name = name.strip()
    if not NAME.match(name):
        raise ValueError("A device name is 1 to 40 letters, digits or spaces.")
    key = secrets.token_hex(32)
    with _lock:
        data = {h: d for h, d in _load(path).items() if d.get("name") != name}
        data[_hash(key)] = {"name": name, "made": int(time.time()), "used": 0}
        _save(data, path)
    return key


def check(key: str, path: Path | None = None) -> str | None:
    """The device's name if this key is current, else None."""
    if not key or not KEY.match(key):
        return None
    h = _hash(key)
    with _lock:
        data = _load(path)
        entry = data.get(h)
        if not entry:
            return None
        now = int(time.time())
        if now - int(entry.get("used") or 0) > TOUCH_EVERY_S:
            entry["used"] = now
            try:
                _save(data, path)
            except OSError:
                pass
        return str(entry.get("name") or "device")


def listing(path: Path | None = None) -> list[dict]:
    return sorted(({"name": d.get("name"), "made": d.get("made"), "used": d.get("used")}
                   for d in _load(path).values()), key=lambda d: d["made"] or 0)


def forget(name: str, path: Path | None = None) -> bool:
    with _lock:
        data = _load(path)
        kept = {h: d for h, d in data.items() if d.get("name") != name}
        if len(kept) == len(data):
            return False
        _save(kept, path)
        return True


def on_wifi(ip: str) -> bool:
    """A private address: the home network, never the internet, and never
    loopback, which is Caddy (and so the public door) on this machine."""
    try:
        addr = ipaddress.ip_address(ip.removeprefix("::ffff:"))
    except ValueError:
        return False
    return any(addr in net for net in HOME_NETS if net.version == addr.version)


def lan_url(port: int) -> str:
    """Where the phone finds this machine on the Wi-Fi. HOMECTL_LAN_URL wins;
    otherwise the address the Mini uses to reach the network. The UDP connect
    sends nothing, it only picks the route."""
    fixed = config.ENV.get("HOMECTL_LAN_URL", "").strip().rstrip("/")
    if fixed:
        return fixed
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()
    return f"http://{ip}:{port}" if on_wifi(ip) else ""
