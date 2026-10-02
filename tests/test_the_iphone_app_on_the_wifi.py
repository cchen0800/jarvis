"""The iPhone app's device key: the remote over the Wi-Fi, without the token."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
import server
from homectl import devices
from homectl import livingroom_gateway as gw

OWNER = "owner@example.com"


class TheKeyFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.file = Path(self.dir.name) / "devices.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_a_key_works_until_its_device_is_forgotten(self):
        key = devices.mint("iPhone", self.file)
        self.assertEqual(devices.check(key, self.file), "iPhone")
        self.assertTrue(devices.forget("iPhone", self.file))
        self.assertIsNone(devices.check(key, self.file))

    def test_the_file_holds_no_key(self):
        key = devices.mint("iPhone", self.file)
        self.assertNotIn(key, self.file.read_text())

    def test_the_same_name_replaces_the_old_key(self):
        old = devices.mint("iPhone", self.file)
        new = devices.mint("iPhone", self.file)
        self.assertIsNone(devices.check(old, self.file))
        self.assertEqual(devices.check(new, self.file), "iPhone")
        self.assertEqual(len(devices.listing(self.file)), 1)

    def test_junk_is_no_key(self):
        devices.mint("iPhone", self.file)
        for junk in ("", "x", "a" * 64, "../../etc"):
            self.assertIsNone(devices.check(junk, self.file))

    def test_only_a_private_address_is_the_wifi(self):
        for ip in ("192.168.1.162", "10.0.0.5", "::ffff:192.168.1.218"):
            self.assertTrue(devices.on_wifi(ip), ip)
        for ip in ("127.0.0.1", "::1", "8.8.8.8", "203.0.113.50", "junk"):
            self.assertFalse(devices.on_wifi(ip), ip)


class TheDoorOnTheWifi(unittest.TestCase):
    """Through the real handler. The test server runs on loopback, so the
    Wi-Fi is pretended: loopback counts as a phone on 192.168.x."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patches = [
            patch.object(devices, "FILE", Path(self.dir.name) / "devices.json"),
            patch.object(server, "sso_emails", return_value=frozenset({OWNER})),
            patch.object(server, "TOKEN", "t" * 32),
        ]
        for p in self.patches:
            p.start()
        self.srv = server.QuietHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:" + str(self.srv.server_address[1])

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        for p in reversed(self.patches):
            p.stop()
        self.dir.cleanup()

    def ask(self, path, method="GET", headers=None, body=None):
        req = urllib.request.Request(self.base + path, method=method, headers=headers or {},
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            response = urllib.request.urlopen(req, timeout=3)
        except urllib.error.HTTPError as err:
            response = err
        with response:
            return response.code, response.read()

    def through_google(self, path, method="GET", body=None, who=OWNER):
        return self.ask(path, method, {"X-Forwarded-For": "203.0.113.50",
                                       "X-Auth-Request-Email": who,
                                       "Content-Type": "application/json"}, body)

    def on_wifi(self):
        """The handler sees a phone on the Wi-Fi instead of loopback."""
        return [patch.object(server, "_loopback", return_value=False),
                patch.object(devices, "on_wifi", return_value=True)]

    def mint(self):
        code, raw = self.through_google("/device/key", "POST", {"name": "iPhone"})
        self.assertEqual(code, 200, raw)
        out = json.loads(raw)
        self.assertRegex(out["key"], r"^[a-f0-9]{64}$")
        self.assertIn("lan", out)
        return out["key"]

    def test_only_the_owner_behind_google_gets_a_key(self):
        self.assertEqual(self.through_google("/device/key", "POST", {}, who="stranger@example.com")[0], 401)
        self.assertEqual(self.through_google("/device/key", "POST", {}, who="aaronmhung@gmail.com")[0], 401)
        self.mint()

    def test_the_key_opens_the_remote_without_the_token(self):
        key = self.mint()
        cookie = {"Cookie": f"{devices.COOKIE}={key}"}
        with self.on_wifi()[0], self.on_wifi()[1]:
            self.assertEqual(self.ask("/")[0], 401)
            code, page = self.ask("/", headers=cookie)
            self.assertEqual(code, 200)
            self.assertNotIn(server.TOKEN.encode(), page)
            self.assertEqual(self.ask("/whoami", headers=cookie)[0], 200)
            self.assertEqual(self.ask("/device/check", headers={devices.HEADER: key})[0], 200)

    def test_a_key_cannot_mint_another(self):
        key = self.mint()
        with self.on_wifi()[0], self.on_wifi()[1]:
            code, _ = self.ask("/device/key", "POST", {devices.HEADER: key,
                                                       "Content-Type": "application/json"}, {"name": "spare"})
            self.assertEqual(code, 403)

    def test_a_forgotten_device_is_shut_out(self):
        key = self.mint()
        self.assertEqual(self.through_google("/device/forget", "POST", {"name": "iPhone"})[0], 200)
        with self.on_wifi()[0], self.on_wifi()[1]:
            self.assertEqual(self.ask("/device/check", headers={devices.HEADER: key})[0], 401)
            self.assertEqual(self.ask("/", headers={"Cookie": f"{devices.COOKIE}={key}"})[0], 401)

    def test_a_post_on_the_cookie_alone_needs_the_remote_mark(self):
        # Another site can make the phone send the cookie, but not this header.
        key = self.mint()
        cookie = {"Cookie": f"{devices.COOKIE}={key}", "Content-Type": "application/json"}
        with self.on_wifi()[0], self.on_wifi()[1]:
            self.assertEqual(self.ask("/scene", "POST", cookie, {"name": "x"})[0], 401)
            with patch.dict(server.ROUTES["POST"], {"/scene": lambda q, b: {"ok": True}}):
                self.assertEqual(self.ask("/scene", "POST", dict(cookie, **{"X-Jarvis-Remote": "1"}),
                                          {"name": "x"})[0], 200)

    def test_the_key_counts_for_nothing_through_the_public_door(self):
        key = self.mint()
        code, _ = self.ask("/whoami", headers={"X-Forwarded-For": "203.0.113.50",
                                               "X-Auth-Request-Email": "stranger@example.com",
                                               devices.HEADER: key})
        self.assertEqual(code, 401)

    def test_the_living_room_answers_the_wifi_page(self):
        key = self.mint()
        seen = []

        class Backend:
            def request(self, path, method, body):
                seen.append(path)
                return 200, b'{"ok":true}', "application/json", None

        host = self.base.removeprefix("http://")
        headers = {"Cookie": f"{devices.COOKIE}={key}", "X-Jarvis-Remote": "1",
                   "Content-Type": "application/json", "Origin": "http://" + host}
        with self.on_wifi()[0], self.on_wifi()[1], \
                patch.object(gw.Gateway, "from_file", return_value=Backend()):
            self.assertEqual(self.ask("/living-room/api/actions", "POST", headers, {"actions": []})[0], 200)
            evil = dict(headers, Origin="http://evil.example")
            self.assertEqual(self.ask("/living-room/api/actions", "POST", evil, {"actions": []})[0], 403)
        self.assertEqual(seen, ["/living-room/api/actions"])


if __name__ == "__main__":
    unittest.main()
