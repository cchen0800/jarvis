"""The wake packet (Wake-on-LAN) for a Fire TV asleep past the reach of adb.

Both Fire TVs leave the Wi-Fi in deep standby. The living room's answers this
packet by bringing its Wi-Fi back (proven 2026-10-15), and then an adb key
lights the panel. One function for both TVs, so they cannot drift apart.
"""
from __future__ import annotations

import re
import socket


def packet(mac: str) -> bytes | None:
    """Six 0xff bytes, then the card number sixteen times. None for a card
    number that is not six bytes."""
    try:
        raw = bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", mac or ""))
    except ValueError:
        return None
    return b"\xff" * 6 + raw * 16 if len(raw) == 6 else None


def send(mac: str, host: str, repeat: int = 1) -> bool:
    """One packet to the TV's own address, to the network's broadcast and to
    everyone, in case its address moved. `repeat` sends each that many
    times. False when nothing went out."""
    data = packet(mac)
    if data is None:
        return False
    targets = [host, ".".join(host.split(".")[:3] + ["255"]), "255.255.255.255"]
    sent = False
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(max(1, repeat)):
            for target in targets:
                try:
                    sock.sendto(data, (target, 9))
                    sent = True
                except OSError:
                    pass
    return sent
