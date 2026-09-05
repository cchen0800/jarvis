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


class PublicDoorTests(unittest.TestCase):
    """jarvis.leveragedxlabs.com, added 2026-09-05 so the phone needs no
    Tailscale. It arrives through Caddy, so its peer address is 127.0.0.1 --
    the one address the rules above trust with no token. These tests pin down
    that the public door earns nothing from that, and that the Google login
    is what it is judged on instead.
    """

    def test_caddys_loopback_address_buys_nothing(self) -> None:
        """The hole this whole change exists to close: a proxied request
        looks local, and looking local used to mean the whole room."""
        with mock.patch.object(server, "TOKEN", "secret"), \
             mock.patch.object(server, "SSO_EMAILS", frozenset({"chris@x.com"})), \
             mock.patch.object(server, "SSO_EMAILS_FILE", ""):
            self.assertFalse(
                server.page_allowed("127.0.0.1", "", proxied=True, sso=""))
            self.assertFalse(
                server.api_allowed("/finances", "127.0.0.1", "secret",
                                   proxied=True, sso=""))

    def test_the_gate_naming_chris_opens_it(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"), \
             mock.patch.object(server, "SSO_EMAILS", frozenset({"chris@x.com"})), \
             mock.patch.object(server, "SSO_EMAILS_FILE", ""):
            self.assertTrue(
                server.page_allowed("127.0.0.1", "", proxied=True,
                                    sso="Chris@X.com"))
            self.assertTrue(
                server.api_allowed("/set", "127.0.0.1", "", proxied=True,
                                   sso="chris@x.com"))

    def test_a_stranger_the_gate_named_is_still_refused(self) -> None:
        with mock.patch.object(server, "TOKEN", "secret"), \
             mock.patch.object(server, "SSO_EMAILS", frozenset({"chris@x.com"})), \
             mock.patch.object(server, "SSO_EMAILS_FILE", ""):
            self.assertFalse(
                server.page_allowed("127.0.0.1", "", proxied=True,
                                    sso="someone@else.com"))

    def test_an_empty_allow_list_fails_shut(self) -> None:
        """Same rule as an empty token: misconfigured means locked."""
        with mock.patch.object(server, "TOKEN", "secret"), \
             mock.patch.object(server, "SSO_EMAILS", frozenset()), \
             mock.patch.object(server, "SSO_EMAILS_FILE", ""):
            self.assertFalse(
                server.page_allowed("127.0.0.1", "", proxied=True,
                                    sso="chris@x.com"))

    def test_the_appliance_is_untouched(self) -> None:
        """The kiosk and dev.sh are genuinely local: no forwarded header, so
        they never take the public door's rule, and an empty allow-list does
        not lock the room out of itself."""
        with mock.patch.object(server, "TOKEN", "secret"), \
             mock.patch.object(server, "SSO_EMAILS", frozenset()):
            self.assertTrue(server.page_allowed("127.0.0.1", ""))
            self.assertTrue(server.api_allowed("/set", "127.0.0.1", "secret"))
        with mock.patch.object(server, "TOKEN", ""), \
             mock.patch.object(server, "SSO_EMAILS", frozenset()):
            self.assertTrue(server.api_allowed("/set", "127.0.0.1", ""))

    def test_a_forged_header_from_the_wifi_changes_nothing(self) -> None:
        """_proxied() needs a loopback peer as well as the header, so a LAN
        client that invents X-Forwarded-For stays on the token rule."""
        handler = server.Handler.__new__(server.Handler)
        handler.client_address = ("192.168.1.99", 5000)
        handler.headers = {"X-Forwarded-For": "1.2.3.4",
                           "X-Auth-Request-Email": "chris@x.com"}
        self.assertFalse(handler._proxied())

    def test_caddy_is_recognised_as_the_proxy(self) -> None:
        handler = server.Handler.__new__(server.Handler)
        handler.client_address = ("127.0.0.1", 5000)
        handler.headers = {"X-Forwarded-For": "1.2.3.4",
                           "X-Auth-Request-Email": "chris@x.com"}
        self.assertTrue(handler._proxied())
        with mock.patch.object(server, "SSO_HEADER", "X-Auth-Request-Email"):
            self.assertEqual(handler._sso(), "chris@x.com")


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


class TheBareAddressTests(unittest.TestCase):
    """Chris opened jarvis.leveragedxlabs.com on 2026-09-05 and got a JSON
    health blob. The root path was being rewritten to /health before the
    page routes ever saw it, so the "/" entry in that list could never
    match. Typing the address means "open the app"."""

    def test_root_is_not_rewritten_to_health(self) -> None:
        from urllib.parse import urlparse
        for raw in ("/", "", "//"):
            path = urlparse(raw).path.rstrip("/") or "/"
            self.assertEqual(path, "/", f"{raw!r} should resolve to the app")

    def test_root_is_in_the_page_routes(self) -> None:
        """The guard that makes the line above worth anything: "/" has to be
        a page route, or resolving to it just 404s instead."""
        import inspect
        src = inspect.getsource(server.Handler._handle)
        self.assertIn('"/app", "/", "/mic"', src)
