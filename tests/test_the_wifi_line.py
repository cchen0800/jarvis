"""The remote's own line over the Wi-Fi (homectl/rtc.py): a WebRTC data
channel that carries a press across the room instead of out to Cloudflare."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
import server
from homectl import livingroom_gateway as gw
from homectl import rtc

OWNER = "owner@example.com"
ROOT = Path(__file__).resolve().parent.parent


def home_address() -> str | None:
    """This machine's address on a home network, which a line needs."""
    import ifaddr
    for adapter in ifaddr.get_adapters():
        for ip in adapter.ips:
            if isinstance(ip.ip, str) and any(ipaddress.ip_address(ip.ip) in n for n in rtc.HOME_NETS):
                return ip.ip
    return None


class FakeRemote:
    def __init__(self):
        self.ran = []

    def run_all(self, actions, via=""):
        self.ran.append(actions)
        return {"ok": True, "message": "Opened Netflix"}


class FakeGateway:
    def __init__(self):
        self.asked = []

    def request(self, path, method, body=None):
        self.asked.append((path, method, json.loads(body)))
        return 200, b'{"ok":true,"message":"Opened YouTube"}', "application/json", None


class TheAnswer(unittest.TestCase):
    def test_only_home_addresses_go_out(self):
        rows = ["v=0", "m=application 9 UDP/DTLS/SCTP webrtc-datachannel"]
        addresses = {"192.168.1.142": True, "10.0.0.5": True, "172.20.1.1": True,
                     "100.101.102.103": False,   # Tailscale
                     "203.0.113.9": False, "8.8.8.8": False,
                     "fe80::1": False, "2600:1700::5": False}
        for n, address in enumerate(addresses):
            rows.append(f"a=candidate:{n} 1 udp 2130706431 {address} 5000{n} typ host")
        rows.append("a=candidate:junk")
        sdp = rtc.home_only("\r\n".join(rows) + "\r\n")
        for address, kept in addresses.items():
            self.assertEqual(f" {address} " in sdp, kept, address)
        self.assertNotIn("junk", sdp)
        self.assertTrue(sdp.startswith("v=0\r\nm=application"))


class AClaim(unittest.TestCase):
    def test_a_press_is_claimed_once(self):
        self.assertTrue(rtc.claim("claim-once-1"))
        self.assertFalse(rtc.claim("claim-once-1"))
        self.assertTrue(rtc.claim("claim-once-2"))

    def test_a_claim_is_forgotten_after_two_minutes(self):
        with patch.object(rtc.time, "monotonic", return_value=1000.0):
            self.assertTrue(rtc.claim("claim-later-1"))
        with patch.object(rtc.time, "monotonic", return_value=1000.0 + rtc.CLAIM_S + 1):
            self.assertTrue(rtc.claim("claim-later-1"))


class Served(unittest.TestCase):
    """Through the real handler on loopback."""

    def setUp(self):
        self.remote, self.gateway = FakeRemote(), FakeGateway()
        self.patches = [
            patch.object(server, "sso_emails", return_value=frozenset({OWNER})),
            patch.object(server, "TOKEN", "t" * 32),
            patch.object(server, "_tvos", lambda: self.remote),
            patch.object(gw.Gateway, "from_file", staticmethod(lambda: self.gateway)),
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

    def through_google(self, path, body, who=OWNER, **headers):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        sent = {"X-Forwarded-For": "203.0.113.50", "X-Auth-Request-Email": who,
                "Content-Type": "application/json", "X-Jarvis-Remote": "1",
                "Origin": gw.PUBLIC_ORIGIN, **headers}
        req = urllib.request.Request(self.base + path, method="POST", headers=sent, data=data)
        try:
            response = urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as err:
            response = err
        with response:
            raw = response.read()
            return response.code, json.loads(raw or b"{}")


class TheDoor(Served):
    def test_only_the_owner_gets_a_line(self):
        # A guest with only the lights page. The living room remote has a
        # line of its own (tests/test_aaron_has_the_living_room_remote.py).
        with patch.object(server, "REMOTE_GUEST_EMAILS", frozenset()):
            for who in ("aaronmhung@gmail.com", "stranger@example.com"):
                code, _ = self.through_google("/rtc/offer", {"sdp": "v=0\r\n"}, who=who)
                self.assertEqual(code, 401, who)

    def test_the_offer_must_come_from_the_remote(self):
        code, _ = self.through_google("/rtc/offer", {"sdp": "v=0\r\n"}, **{"X-Jarvis-Remote": "0"})
        self.assertEqual(code, 403)

    def test_junk_is_not_an_offer(self):
        self.assertEqual(self.through_google("/rtc/offer", {"sdp": "hello"})[0], 400)
        self.assertEqual(self.through_google("/rtc/offer", b"not json")[0], 400)
        self.assertEqual(self.through_google("/rtc/offer", {"sdp": "v=0" + "x" * rtc.MAX_OFFER})[0], 413)

    def test_a_mini_without_the_library_says_so(self):
        with patch.object(rtc, "available", return_value=False):
            code, out = self.through_google("/rtc/offer", {"sdp": "v=0\r\n"})
        self.assertEqual(code, 503)
        self.assertIn("door", out["error"])

    def test_a_press_the_line_carried_is_not_run_again(self):
        press = {"actions": [{"type": "home"}]}
        rtc.claim("carried-bedroom-1")
        code, out = self.through_google("/tvos/api/actions", press, **{rtc.PRESS_HEADER: "carried-bedroom-1"})
        self.assertEqual((code, out.get("again")), (200, True))
        self.assertEqual(self.remote.ran, [])
        # A fresh one runs, once, however many times it arrives.
        for _ in range(2):
            self.through_google("/tvos/api/actions", press, **{rtc.PRESS_HEADER: "fresh-bedroom-1"})
        self.assertEqual(self.remote.ran, [[{"type": "home"}]])

    def test_the_living_room_is_guarded_the_same_way(self):
        press = {"actions": [{"type": "home"}]}
        for _ in range(2):
            code, _ = self.through_google("/living-room/api/actions", press,
                                          **{rtc.PRESS_HEADER: "fresh-living-1"})
            self.assertEqual(code, 200)
        self.assertEqual(len(self.gateway.asked), 1)

    def test_an_odd_press_id_changes_nothing(self):
        press = {"actions": [{"type": "home"}]}
        for _ in range(2):
            self.through_google("/tvos/api/actions", press, **{rtc.PRESS_HEADER: "x"})
        self.assertEqual(len(self.remote.ran), 2)


@unittest.skipUnless(rtc.available(), "aiortc is not installed")
@unittest.skipUnless(home_address(), "this machine is on no home network")
class TheLine(Served):
    """A real WebRTC peer on this machine, the way the phone opens a line."""

    def test_a_line_carries_presses_for_both_rooms_and_nothing_else(self):
        replies = asyncio.run(self.talk([
            {"id": "ping-0001", "ping": True},
            {"id": "press-0001", "room": "bedroom", "actions": [{"type": "launch", "service": "netflix"}]},
            {"id": "press-0002", "room": "living", "actions": [{"type": "launch", "service": "youtube"}]},
            {"id": "press-0001", "room": "bedroom", "actions": [{"type": "launch", "service": "netflix"}]},
            {"id": "press-0003", "room": "kitchen", "actions": [{"type": "home"}]},
            {"id": "press-0004", "path": "/finances", "actions": [{"type": "home"}]},
        ]))
        self.assertTrue(replies["answer"], "the answer named no home address")
        self.assertTrue(all(any(ipaddress.ip_address(a) in n for n in rtc.HOME_NETS) for a in replies["answer"]))
        self.assertEqual(replies["ping-0001"], [{"id": "ping-0001", "pong": True}])
        self.assertEqual(replies["press-0001"][0], {"id": "press-0001", "got": True})
        self.assertEqual(replies["press-0001"][1]["out"]["message"], "Opened Netflix")
        self.assertTrue(replies["press-0001"][-1]["out"].get("again"))
        self.assertEqual(self.remote.ran, [[{"type": "launch", "service": "netflix"}]])
        self.assertEqual(self.gateway.asked, [("/living-room/api/actions", "POST",
                                               {"actions": [{"type": "launch", "service": "youtube"}]})])
        self.assertEqual(replies["press-0003"][-1]["status"], 400)
        self.assertEqual(replies["press-0004"][-1]["status"], 400)

    def test_a_line_carries_one_light_and_one_look_and_no_other_path(self):
        # Chris, 2026-12-18: "I want no latency between a button press and
        # the lights". Two light calls ride the line, run as the door runs them.
        seen = []
        routes = dict(server.ROUTES["POST"])
        routes["/set"] = lambda q, b: seen.append(("/set", dict(b))) or {"ok": True}
        routes["/presets/apply"] = lambda q, b: seen.append(("/presets/apply", dict(b))) or {"ok": True, "scene": b["name"]}
        with patch.dict(server.ROUTES, {"POST": routes}):
            replies = asyncio.run(self.talk([
                {"id": "light-0001", "light": {"path": "/set", "body": {"name": "Bedroom lamp", "brightness": 40, "quick": True}}},
                {"id": "light-0002", "light": {"path": "/presets/apply", "body": {"name": "movie", "room": "bedroom"}}},
                {"id": "light-0001", "light": {"path": "/set", "body": {"name": "Bedroom lamp", "brightness": 40}}},
                {"id": "light-0003", "light": {"path": "/finances", "body": {}}},
                {"id": "light-0004", "light": {"path": "/set", "body": "all"}},
            ]))
        self.assertEqual(replies["light-0001"][0], {"id": "light-0001", "got": True})
        self.assertEqual(replies["light-0001"][1]["status"], 200)
        self.assertTrue(replies["light-0001"][-1]["out"].get("again"))
        self.assertEqual(replies["light-0002"][-1]["out"]["scene"], "movie")
        self.assertEqual([path for path, _ in seen], ["/set", "/presets/apply"])
        self.assertEqual(replies["light-0003"][-1]["status"], 400)
        self.assertEqual(replies["light-0004"][-1]["status"], 400)

    async def talk(self, messages):
        from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        channel = pc.createDataChannel("remote")
        opened, inbox = asyncio.Event(), asyncio.Queue()
        channel.on("open", opened.set)
        channel.on("message", lambda m: inbox.put_nowait(json.loads(m)))
        await pc.setLocalDescription(await pc.createOffer())
        loop = asyncio.get_running_loop()
        code, out = await loop.run_in_executor(
            None, self.through_google, "/rtc/offer", {"sdp": pc.localDescription.sdp})
        self.assertEqual(code, 200, out)
        replies = {"answer": [row.split()[4] for row in out["sdp"].splitlines()
                              if row.startswith("a=candidate:")]}
        await pc.setRemoteDescription(RTCSessionDescription(sdp=out["sdp"], type="answer"))
        await asyncio.wait_for(opened.wait(), 10)
        for message in messages:
            channel.send(json.dumps(message))
            want = 1 if message.get("ping") else 2
            got = replies.setdefault(message["id"], [])
            start = len(got)
            while len(got) - start < want:
                reply = await asyncio.wait_for(inbox.get(), 5)
                replies.setdefault(reply["id"], []).append(reply)
        await pc.close()
        return replies


class ThePage(unittest.TestCase):
    def test_the_page_sends_the_same_presses_the_mini_takes(self):
        js = (ROOT / "web" / "remote.js").read_text()
        table = re.search(r"const WIFI_ROOM = \{([^}]*)\}", js).group(1)
        self.assertEqual(set(re.findall(r"'([^']+)':", table)), set(rtc.PRESS_PATHS))
        self.assertIn("headers['X-Jarvis-Press'] = press", js)
        self.assertIn("iceServers: []", js)

    def test_the_page_sends_the_light_calls_the_mini_takes(self):
        js = (ROOT / "web" / "remote.js").read_text()
        table = re.search(r"const WIFI_LIGHT = new Set\(\[([^\]]*)\]\)", js).group(1)
        self.assertEqual(set(re.findall(r"'([^']+)'", table)), set(rtc.LIGHT_PATHS))
        self.assertIn("{id, light: {path, body: payload}}", js)

    def test_settings_says_which_way_presses_go(self):
        html = (ROOT / "web" / "remote.html").read_text()
        self.assertIn('id="wifi-line"', html)


if __name__ == "__main__":
    unittest.main()
