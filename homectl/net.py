"""Reach the internet the way curl does.

Jarvis went completely deaf on Chris's own WiFi one Sunday: every live
session died with "timed out during opening handshake", while `curl` to the
same host answered in a third of a second. The network advertises IPv6
addresses and has no IPv6 route (`networksetup -getinfo Wi-Fi` says "IPv6
Router: none"), so the v6 connect hangs until it times out.

curl survives that because it races the two families and takes whichever
answers first. Python's `create_connection` walks the resolver's list in
order, and the resolver puts IPv6 first, so every outbound connection paid a
twenty second stall before falling back. Twenty seconds is longer than any
timeout in this house, so nothing ever got to the fallback.

The whole fix is to hand the list back with IPv4 first. Nothing is removed,
so a genuinely IPv6-only network still works; it is only the ORDER that was
costing the room its voice.
"""
from __future__ import annotations

import socket

_real = socket.getaddrinfo
_on = False


def prefer_ipv4() -> bool:
    """Put IPv4 addresses first for every outbound connection this process
    makes. Idempotent, and safe to call before anything else has connected."""
    global _on
    if _on:
        return False

    def ordered(host, port, family=0, type=0, proto=0, flags=0):
        got = _real(host, port, family, type, proto, flags)
        return ([a for a in got if a[0] == socket.AF_INET]
                + [a for a in got if a[0] != socket.AF_INET])

    socket.getaddrinfo = ordered
    _on = True
    return True
