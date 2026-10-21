"""One owner login reaches two setups; guests retain their existing scope."""
from __future__ import annotations

import io
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from tests import support  # noqa: F401
import server
from homectl import livingroom_gateway as gw


class PublicRoomGateway(unittest.TestCase):
    def test_only_the_tvs_closed_controls_can_cross(self):
        # The page is the Mini's own remote since 2026-10-01 (web/remote.html),
        # so no P3 page, script, style or font crosses the door any more.
        for path in ('/living-room/api/status', '/living-room/api/looks', '/living-room/api/ambient'):
            self.assertIsNotNone(gw.remote_path(path, 'GET'), path)
        for path in ('/living-room', '/living-room/remote', '/living-room/app.js', '/living-room/style.css', '/living-room/fonts/geist.woff2',
                     '/living-room/tv', '/living-room/api/display', '/living-room/api/pair', '/living-room/api/unpair', '/living-room/json/list', '/living-room/../cam', '/living-room/fonts/../../server.py'):
            self.assertIsNone(gw.remote_path(path, 'GET'), path)
            self.assertIsNone(gw.remote_path(path, 'POST'), path)
        for path in ('/living-room/api/actions', '/living-room/api/command', '/living-room/api/wake', '/living-room/api/lights/set', '/living-room/api/looks/apply'):
            self.assertIsNotNone(gw.remote_path(path, 'POST'), path)

    def test_targets_are_configured_private_appliances_not_caller_urls(self):
        for target in ('https://evil.example:18140', 'http://8.8.8.8:18140', 'http://192.168.1.148:9225', 'http://owner:password@192.168.1.148:18140', 'http://192.168.1.148:18140/other'):
            with self.assertRaises(ValueError):
                gw.Gateway(target, 'a' * 64)

    def test_backend_identity_is_private_and_only_selected_headers_return(self):
        seen = []
        class Reply(io.BytesIO):
            code = 200
            headers = {'Content-Type': 'application/json', 'Set-Cookie': 'private-cookie', 'X-Private': 'private'}
        def opener(request, timeout):
            seen.append(request)
            return Reply(b'{"ok":true}')
        gateway = gw.Gateway('http://192.168.1.148:18140', 'a' * 64, opener=opener)
        status, body, mime, csp = gateway.request('/living-room/api/actions', 'POST', b'{"actions":[{"type":"home"}]}')
        self.assertEqual(status, 200)
        self.assertEqual(body, b'{"ok":true}')
        self.assertNotIn(b'private', body)
        self.assertEqual(seen[0].full_url, 'http://192.168.1.148:18140/api/actions')
        self.assertEqual(seen[0].get_header('X-jarvis-gateway'), 'a' * 64)
        self.assertEqual(seen[0].get_header('Origin'), 'http://192.168.1.148:18140')
        self.assertIsNone(seen[0].get_header('Cookie'))

    def test_upstream_failures_do_not_leak_diagnostics(self):
        def fail(*args, **kwargs):
            raise OSError('private credential diagnostic')
        gateway = gw.Gateway('http://192.168.1.148:18140', 'a' * 64, opener=fail)
        status, body, *_ = gateway.request('/living-room/api/status', 'GET')
        self.assertEqual(status, 503)
        self.assertNotIn(b'private', body)

    def test_owner_guest_missing_identity_and_csrf_through_real_http_handler(self):
        seen = []
        class Backend:
            def request(self, path, method, body):
                seen.append((path, method, body))
                return 200, b'{"ok":true}', 'application/json', None
        srv = server.QuietHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = 'http://127.0.0.1:' + str(srv.server_address[1])
        def request(path, owner='owner@example.com', method='GET', extra=None, body=b'{}'):
            headers = {'X-Forwarded-For': '203.0.113.50', 'X-Auth-Request-Email': owner}
            if method == 'POST':
                headers.update({'Origin': gw.PUBLIC_ORIGIN, 'X-Jarvis-Remote': '1', 'Content-Type': 'application/json'})
            headers.update(extra or {})
            req = urllib.request.Request(base + path, data=body if method == 'POST' else None, headers=headers, method=method)
            try:
                response = urllib.request.urlopen(req, timeout=3)
            except urllib.error.HTTPError as err:
                response = err
            with response:
                return response.code, response.read()
        try:
            # A guest with only the lights page. Aaron has the living room remote
            # since 2026-10-06 (tests/test_aaron_has_the_living_room_remote.py).
            with patch.object(server, 'sso_emails', return_value=frozenset({'owner@example.com','aaronmhung@gmail.com'})), patch.object(server, 'REMOTE_GUEST_EMAILS', frozenset()), patch.object(gw.Gateway, 'from_file', return_value=Backend()):
                self.assertEqual(request('/living-room/api/status')[0], 200)
                for who in ('', 'stranger@example.com', 'aaronmhung@gmail.com'):
                    self.assertEqual(request('/living-room/api/status', who)[0], 401)
                self.assertEqual(len(seen), 1)
                self.assertEqual(request('/living-room/api/actions', method='POST', extra={'Origin':'https://evil.example'})[0], 403)
                self.assertEqual(request('/living-room/api/actions', method='POST', extra={'X-Jarvis-Remote':''})[0], 403)
                self.assertEqual(request('/living-room/api/actions', method='POST', body=b'x'*16385)[0], 413)
                self.assertEqual(len(seen), 1)
                self.assertEqual(request('/living-room/api/actions', method='POST')[0], 200)
                self.assertEqual(request('/living-room/api/display')[0], 404)
                self.assertEqual(request('/living-room/tv')[0], 404)
                self.assertEqual(len(seen), 2)
        finally:
            srv.shutdown()
            srv.server_close()


class TheP3HasTwoAddresses(unittest.TestCase):
    """2026-10-15 22:03: the P3's cable came back and its Wi-Fi went, so
    every press went to an address nobody held. gateway.json names both."""

    def setUp(self):
        gw._answered.clear()
        self.addCleanup(gw._answered.clear)

    def reply(self, seen, down):
        class Reply(io.BytesIO):
            code = 200
            headers = {'Content-Type': 'application/json'}

        def opener(request, timeout):
            seen.append(request)
            if any(request.full_url.startswith(d) for d in down):
                # What urllib raises when the connect fails: the press never left.
                raise urllib.error.URLError(OSError('no route to host'))
            return Reply(b'{"ok":true}')
        return opener

    def test_a_press_that_went_out_is_not_sent_again(self):
        # A slow P3 (ten Ultra windows loading) is not a dead one. The press
        # reached it, so the second address, the same P3, must not get it too.
        seen = []

        def opener(request, timeout):
            seen.append(request)
            raise TimeoutError('timed out')        # urllib's read timeout is not wrapped
        gate = gw.Gateway('http://192.168.1.148:18140', 'a' * 64, opener=opener, also=['http://192.168.1.51:18140'])
        status, *_ = gate.request('/living-room/api/actions', 'POST', b'{"actions":[{"type":"key","key":"enter"}]}')
        self.assertEqual(status, 503)
        self.assertEqual(len(seen), 1, 'one press, one send')
        seen.clear()
        gate.request('/living-room/api/status', 'GET')
        self.assertEqual(len(seen), 2, 'a read may still try the other address')

    def test_a_press_goes_to_the_other_address_and_stays_there(self):
        seen = []
        opener = self.reply(seen, ['http://192.168.1.51:'])
        gate = gw.Gateway('http://192.168.1.51:18140', 'a' * 64, opener=opener, also=['http://192.168.1.148:18140'])
        status, *_ = gate.request('/living-room/api/actions', 'POST', b'{"actions":[{"type":"home"}]}')
        self.assertEqual(status, 200)
        self.assertEqual([r.full_url for r in seen], ['http://192.168.1.51:18140/api/actions', 'http://192.168.1.148:18140/api/actions'])
        self.assertEqual(seen[1].get_header('Origin'), 'http://192.168.1.148:18140', 'the P3 checks the Origin against its own address')
        seen.clear()
        again = gw.Gateway('http://192.168.1.51:18140', 'a' * 64, opener=opener, also=['http://192.168.1.148:18140'])
        again.lampble(b'{}')
        self.assertEqual([r.full_url for r in seen], ['http://192.168.1.148:18140/api/lampble'], 'the one that answered goes first')

    def test_an_answer_even_a_refusal_does_not_move_on(self):
        seen = []

        def opener(request, timeout):
            seen.append(request)
            raise urllib.error.HTTPError(request.full_url, 403, 'Unknown host', {}, io.BytesIO(b'{"error":"Unknown host."}'))
        gate = gw.Gateway('http://192.168.1.148:18140', 'a' * 64, opener=opener, also=['http://192.168.1.51:18140'])
        status, *_ = gate.request('/living-room/api/status', 'GET')
        self.assertEqual(status, 403)
        self.assertEqual(len(seen), 1)

    def test_no_address_answers_is_the_usual_offline(self):
        gate = gw.Gateway('http://192.168.1.148:18140', 'a' * 64, opener=self.reply([], ['http://']),
                          also=['http://192.168.1.51:18140'])
        self.assertEqual(gate.request('/living-room/api/status', 'GET')[0], 503)
        self.assertEqual(gate.fx(b'{}')[0], 503)

    def test_every_address_is_checked_like_the_first(self):
        for bad in ('http://8.8.8.8:18140', 'http://192.168.1.51:22', 'https://192.168.1.51:18140'):
            with self.subTest(bad), self.assertRaises(ValueError):
                gw.Gateway('http://192.168.1.148:18140', 'a' * 64, also=[bad])
