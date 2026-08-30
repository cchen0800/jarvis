"""Jarvis went deaf on Chris's own WiFi, and it was the address family.

Every live session died with "timed out during opening handshake" while
`curl` to the same host answered in a third of a second. The network hands
out IPv6 addresses and has no IPv6 route (`IPv6 Router: none`), so a v6
connect hangs until it gives up. curl races both families and takes whichever
answers; Python walks the resolver's list in order and the resolver puts IPv6
first, so every outbound connection paid a twenty second stall. Twenty
seconds is longer than any timeout in this house, so the fallback was never
reached: a TLS handshake that normally takes 0.03 s took 64.
"""
from __future__ import annotations

import socket
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import net


class PreferringIPv4Tests(unittest.TestCase):

    def setUp(self) -> None:
        self.live, self.real = socket.getaddrinfo, net._real
        net._on = False

    def tearDown(self) -> None:
        socket.getaddrinfo, net._real = self.live, self.real
        net._on = False

    def _fake(self, *families):
        # The module keeps its own handle on the real resolver so the
        # replacement cannot call itself. That is the handle a test has to
        # stand in front of; patching socket alone reaches nothing and the
        # test quietly does a real DNS lookup instead.
        rows = [(f, socket.SOCK_STREAM, 6, "", ("addr", 443)) for f in families]
        net._real = lambda *a, **k: list(rows)

    def test_ipv4_goes_first(self) -> None:
        self._fake(socket.AF_INET6, socket.AF_INET6, socket.AF_INET)
        net.prefer_ipv4()
        got = socket.getaddrinfo("example.com", 443)
        self.assertEqual(got[0][0], socket.AF_INET)

    def test_nothing_is_thrown_away(self) -> None:
        # A genuinely IPv6-only network must still work. This changes the
        # ORDER, never the list: removing v6 would trade one outage for
        # another one nobody would think to look for.
        self._fake(socket.AF_INET6, socket.AF_INET, socket.AF_INET6)
        net.prefer_ipv4()
        got = socket.getaddrinfo("example.com", 443)
        self.assertEqual(len(got), 3)
        self.assertEqual([a[0] for a in got].count(socket.AF_INET6), 2)

    def test_an_ipv6_only_host_is_left_alone(self) -> None:
        self._fake(socket.AF_INET6, socket.AF_INET6)
        net.prefer_ipv4()
        self.assertEqual(len(socket.getaddrinfo("example.com", 443)), 2)

    def test_applying_it_twice_does_not_stack(self) -> None:
        # Both entry points call it, and one of them imports the other.
        self._fake(socket.AF_INET6, socket.AF_INET)
        self.assertTrue(net.prefer_ipv4())
        self.assertFalse(net.prefer_ipv4())
        self.assertEqual(len(socket.getaddrinfo("example.com", 443)), 2)

    def test_both_front_doors_ask_for_it(self) -> None:
        # It has to happen before anything opens a socket, so it lives at the
        # top of the two processes that talk to the world.
        for path in ("ears.py", "server.py"):
            with open(path) as f:
                self.assertIn("net.prefer_ipv4()", f.read(), path)
