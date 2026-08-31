"""The wifi is shared, so the door needs a lock that is code, not a comment.

An audit on 2026-08-30 found that any device on the apartment wifi could
fetch /stage, read the control token baked into the page, and then read
/finances and drive the whole room. The ear was worse: port 18132 took a
hello from anyone and would pin the room's microphone to it. And an empty
HOMECTL_TOKEN authorised everybody instead of nobody.

The rules these tests pin down:

- A page that carries the token is only served to the machine itself, or to
  a client that already presented the token to get it.
- The API takes the token in the Authorization header or a ?token= query.
- No token configured means only the machine itself, never an open house.
- A remote ear client is admitted by the token in its hello, or not at all.
"""
from __future__ import annotations

import unittest
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401

import ears
import server


class PageGateTests(unittest.TestCase):
    def test_the_machine_itself_always_gets_its_pages(self) -> None:
        """The appliance and the kiosk load their page from loopback, with no
        token to offer: they are where the token comes FROM."""
        with mock.patch.object(server, "TOKEN", "secret"):
            self.assertTrue(server.page_allowed("127.0.0.1", ""))
            self.assertTrue(server.page_allowed("::1", ""))

    def test_a_stranger_on_the_wifi_gets_no_page(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"):
            self.assertFalse(server.page_allowed("192.168.1.99", ""))
            self.assertFalse(server.page_allowed("192.168.1.99", "wrong"))

    def test_the_phone_with_the_token_gets_its_page(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"):
            self.assertTrue(server.page_allowed("192.168.1.50", "secret"))

    def test_no_token_configured_fails_shut_not_open(self) -> None:
        """The old rule: an empty token authorised the whole wifi. The
        misconfigured direction must be the locked one."""
        with mock.patch.object(server, "TOKEN", ""):
            self.assertFalse(server.page_allowed("192.168.1.50", ""))
            self.assertTrue(server.page_allowed("127.0.0.1", ""))


class ApiGateTests(unittest.TestCase):
    def test_health_stays_open_for_the_watchdog(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"):
            self.assertTrue(server.api_allowed("/health", "192.168.1.99", ""))

    def test_everything_else_needs_the_token(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"):
            self.assertFalse(server.api_allowed("/finances", "192.168.1.99", ""))
            self.assertFalse(server.api_allowed("/set", "100.100.1.2", "wrong"))
            self.assertTrue(server.api_allowed("/set", "100.100.1.2", "secret"))

    def test_no_token_means_this_machine_only(self) -> None:
        with mock.patch.object(server, "TOKEN", ""):
            self.assertTrue(server.api_allowed("/set", "127.0.0.1", ""))
            self.assertFalse(server.api_allowed("/set", "192.168.1.50", ""))


class EarDoorTests(unittest.TestCase):
    def test_a_remote_hello_needs_the_exact_token(self) -> None:
        with mock.patch.object(ears, "TOKEN", "secret"):
            self.assertTrue(ears.admit_remote("secret"))
            self.assertFalse(ears.admit_remote("wrong"))
            self.assertFalse(ears.admit_remote(""))
            self.assertFalse(ears.admit_remote(None))

    def test_no_token_refuses_every_remote_client(self) -> None:
        """An unlocked microphone port fails shut. The room's own ear is a
        thread in this process, not a socket client, so the room still hears."""
        with mock.patch.object(ears, "TOKEN", ""):
            self.assertFalse(ears.admit_remote(""))
            self.assertFalse(ears.admit_remote("anything"))

    def test_the_machines_own_clients_are_trusted_on_sight(self) -> None:
        class Ws:
            remote_address = ("127.0.0.1", 55555)

        self.assertTrue(ears.Session(Ws()).authed)

    def test_a_network_client_starts_untrusted(self) -> None:
        class Ws:
            remote_address = ("192.168.1.99", 55555)

        self.assertFalse(ears.Session(Ws()).authed)


if __name__ == "__main__":
    unittest.main()
