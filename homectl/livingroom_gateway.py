"""The living room TV's controls through the existing Google-gated public door.

For the owner, and since 2026-10-06 for a guest with the living room remote
(server.py REMOTE_PATHS). server.py decides who; this module decides what.

A closed list of P3 API calls. No arbitrary targets, headers, cookies, URLs,
TV display/PIN page, browser debugging or SSH access. The separate P3
credential stays on the Mini and P3, never in phone HTML.

Since 2026-10-01 the page itself is the Mini's own phone remote
(web/remote.html, served by server.py at /living-room/), so no P3 page,
script, style or font crosses this door any more: only the TV's API does.
"""
from __future__ import annotations

import ipaddress
import json
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PREFIX = "/living-room"
PUBLIC_ORIGIN = "https://jarvis.leveragedxlabs.com"
CONFIG = Path.home() / ".config/jarvis-livingroom/gateway.json"
# /api/shot is a still of what the living room TV shows, for the remote's
# picture (tap on it and the TV clicks there). Chris chose it on 2026-10-02.
GET_PATHS = frozenset({"/api/status", "/api/catalog", "/api/lights", "/api/ambient", "/api/looks",
                       "/api/shot", "/api/volume"})
POST_PATHS = frozenset({"/api/actions", "/api/command", "/api/wake", "/api/lights/set", "/api/looks/apply"})
MAX_BODY = 16384
MAX_RESPONSE = 2 * 1024 * 1024
# The intercom and the effects (homectl/fx.py). Not in the lists above: the
# phone never posts here itself. This machine checks what the phone asked
# for, then sends it, with up to 30 seconds of voice inside.
FX_PATH = "/api/fx"
FX_STOP_PATH = "/api/fx/stop"
FX_MAX_BODY = 2 * 1024 * 1024
# The lamp bulbs' Bluetooth senders (homectl/lampble.py). The phone never
# posts here: a show on this machine writes each bulb's lines.
LAMPBLE_PATH = "/api/lampble"
# The living room strip wears the screensaver while a theme plays: the P3
# streams it. When the Mini's show takes the strip back (he started a show of
# his own, or the theme's show ended), it tells the P3 to stop at once.
STRIP_OFF_PATH = "/api/standby/strip-off"
# Video sync (homectl/videosync.py): whether the P3 reads the playing video
# and may stream it to the strip. The P3 answers what the video is.
VIDEOSYNC_PATH = "/api/videosync"


def remote_path(path: str, method: str) -> str | None:
    if not path.startswith(PREFIX + "/"):
        return None
    tail = path[len(PREFIX):]
    if method == "GET" and tail in GET_PATHS:
        return tail
    if method == "POST" and tail in POST_PATHS:
        return tail
    return None


# The P3 has two addresses: the cable (192.168.1.148) and the Wi-Fi (.51).
# Its cable came and went on 2026-10-04, 10-14 and 10-15, and each time every
# press from the phone failed until somebody changed `target` by hand. So
# gateway.json may also name `also`: other addresses of the same P3. A request
# that cannot reach one tries the next, and the one that answered is used
# first from then on (in this process). Only a request that never reached a
# server moves on: an answer, even a refusal, is the P3's.
_answered_lock = threading.Lock()
_answered: dict[str, str] = {}      # the first target -> the address that last answered


def _checked(target: str) -> str:
    url = urllib.parse.urlsplit(target)
    try:
        local = ipaddress.ip_address(url.hostname).is_private
    except ValueError:
        local = False
    if (url.scheme != "http" or not local or url.port != 18140
            or url.username or url.password or url.path not in ("", "/")
            or url.query or url.fragment):
        raise ValueError("Invalid living-room gateway configuration")
    return target.rstrip("/")


class Gateway:
    def __init__(self, target: str, key: str, opener=None, also=()):
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("Invalid living-room gateway configuration")
        self.first = _checked(target)
        self.targets = [self.first] + [t for t in (_checked(a) for a in also) if t != self.first]
        # The address that answered last goes first.
        with _answered_lock:
            best = _answered.get(self.first)
        if best in self.targets:
            self.targets.remove(best)
            self.targets.insert(0, best)
        self.target = self.targets[0]
        self.key = key
        # Redirects cannot send this appliance's credential to another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        self.opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open

    @classmethod
    def from_file(cls):
        try:
            data = json.loads(CONFIG.read_text())
            also = data.get("also") or []
            return cls(data["target"], data["key"], also=also if isinstance(also, list) else [])
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def request(self, path: str, method: str, body: bytes | None = None):
        tail = remote_path(path, method)
        if not tail:
            return 404, b'{"error":"No such living-room control."}', "application/json", None
        if method == "POST" and (body is None or len(body) > MAX_BODY):
            return 413, b'{"error":"Request too large."}', "application/json", None
        try:
            response = self._open(tail, method, body,
                                  30 if tail in ("/api/ambient", "/api/command", "/api/lights", "/api/lights/set") else 10)
            with response:
                status = response.code
                if 300 <= status < 400:
                    raise ValueError("Unexpected upstream redirect")
                data = response.read(MAX_RESPONSE + 1)
                if len(data) > MAX_RESPONSE:
                    raise ValueError("Unexpected upstream response")
                mime = response.headers.get("Content-Type", "application/octet-stream")
                csp = response.headers.get("Content-Security-Policy")
                return status, data, mime, csp
        except Exception as e:
            print(f"livingroom gateway {method} {tail} failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            return 503, b'{"error":"Living-room P3 is offline. Start Jarvis on its Windows desktop."}', "application/json", None


    def lampble(self, body: bytes, timeout: float = 3.0, path: str = LAMPBLE_PATH) -> tuple[int, bytes]:
        """Lines for the lamp bulbs' senders on the P3, and what they have
        printed. Answers (status, body); 503 when the P3 is off. The wait
        is short: a show must never stand still for a P3 that is away."""
        if len(body) > MAX_BODY:
            return 413, b'{"error":"Request too large."}'
        if path not in (LAMPBLE_PATH, STRIP_OFF_PATH, VIDEOSYNC_PATH):
            return 404, b'{"error":"No such living-room control."}'
        try:
            response = self._open(path, "POST", body, timeout)
            with response:
                if 300 <= response.code < 400:
                    raise ValueError("Unexpected upstream redirect")
                return response.code, response.read(MAX_RESPONSE + 1)[:MAX_RESPONSE]
        except Exception:
            return 503, b'{"error":"the P3 is off or not answering"}'

    def _open(self, path: str, method: str, body: bytes | None, timeout: float):
        """Send one request to the P3, at each of its addresses in turn until
        one answers. An HTTP error is an answer and comes back as the
        response. Raises when no address answered."""
        last: Exception | None = None
        for target in list(self.targets):
            headers = {"X-Jarvis-Gateway": self.key, "Accept": "*/*"}
            if method == "POST":
                headers.update({"Origin": target, "Content-Type": "application/json", "X-Jarvis-Remote": "1"})
            request = urllib.request.Request(target + path, data=body, method=method, headers=headers)
            try:
                try:
                    response = self.opener(request, timeout=timeout)
                except urllib.error.HTTPError as err:
                    response = err
            except (urllib.error.URLError, ConnectionRefusedError) as e:
                # For POST, only fail over to the second address when the TCP
                # connection itself never established (refused / unreachable),
                # never on a mid-flight read timeout or dropped response.
                reason = getattr(e, "reason", e)
                if method == "POST" and not isinstance(reason, (ConnectionRefusedError, OSError)):
                    raise
                if method == "POST" and isinstance(reason, TimeoutError):
                    raise
                last = e
                continue
            except Exception as e:
                # The press went out and no answer came in time (urllib
                # wraps only a failed connect or send in URLError). Both
                # addresses are the same P3, so sending it again ran it
                # twice: a second launch, or a second toggle that undid the
                # first. A read can go again; a press cannot.
                if method == "POST":
                    raise
                last = e
                continue
            if target != self.target:
                self.target = target
                self.targets.remove(target)
                self.targets.insert(0, target)
            with _answered_lock:
                _answered[self.first] = target
            return response
        raise last or OSError("no address for the P3")

    def videosync(self, body: bytes) -> tuple[int, bytes]:
        """Video sync's plan for the P3 ({"read", "send"}), and its answer.
        404 is an older P3 with no video sync; 503 a P3 that is off."""
        return self.lampble(body, timeout=2.0, path=VIDEOSYNC_PATH)

    def strip_off(self) -> int:
        """The P3 stops streaming the strip from its screensaver. The answer's
        status: 404 is an older P3 that never streams it."""
        return self.lampble(b"{}", timeout=2.0, path=STRIP_OFF_PATH)[0]

    def fx_stop(self) -> tuple[int, bytes]:
        """Stop whatever effect the living room TV is playing (server.py
        _fx_stop_living). Answers like fx()."""
        return self.fx(b"{}", path=FX_STOP_PATH)

    def fx(self, body: bytes, path: str = FX_PATH) -> tuple[int, bytes]:
        """One checked effect for the living room TV (server.py _fx_living).
        Answers (status, body); 503 with the usual words when the P3 is off."""
        if len(body) > FX_MAX_BODY:
            return 413, b'{"error":"Request too large."}'
        try:
            response = self._open(path, "POST", body, 10)
            with response:
                if 300 <= response.code < 400:
                    raise ValueError("Unexpected upstream redirect")
                return response.code, response.read(MAX_BODY + 1)[:MAX_BODY]
        except Exception:
            return 503, b'{"error":"the P3 is off or not answering"}'


def serve(handler, path: str, method: str, after_actions=None, watch=None, refuse=None,
          local=None, patch=None):
    """Called only AFTER Handler's own gate (api_allowed) has admitted the request.

    `after_actions` gets the body of a press the P3 took (server.py uses it
    to bring the TV itself to the Jarvis screen when an app opens).

    `watch` is the record of presses (server.py _living_watch): it sees the
    request before it goes and the P3's answer after. It never changes
    either, and a fault in it never reaches the phone.

    `refuse` reads the body of a press before it goes, and answers why this
    person may not send it, or None (server.py _island_refused).

    `local` may answer a request on this machine, so the P3 never sees it:
    (tail, method, body) -> (status, dict), or None to send it on (server.py
    _living_volume: the volume is the TV's own). `patch` may change a 200
    answer from the P3 before the phone gets it: (tail, data) -> data
    (server.py _living_status_volume)."""
    if not remote_path(path, method):
        return handler._reply(404, {"ok": False, "error": "No such living-room control."})
    body = None
    if method == "POST":
        # The iPhone app on the Wi-Fi talks to the Mini straight, so its
        # page's origin is the Mini's own address, not the public one.
        origins = {PUBLIC_ORIGIN}
        if not handler._proxied():
            origins.add("http://" + handler.headers.get("Host", ""))
        if (handler.headers.get("Origin") not in origins
                or handler.headers.get("X-Jarvis-Remote") != "1"
                or not handler.headers.get("Content-Type", "").startswith("application/json")
                or handler.headers.get("Transfer-Encoding")):
            return handler._reply(403, {"ok": False, "error": "Use the Jarvis living-room remote."})
        try:
            size = int(handler.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= MAX_BODY:
            return handler._reply(413, {"ok": False, "error": "Request too large."})
        body = handler.rfile.read(size)
        if len(body) != size:
            return handler._reply(400, {"ok": False, "error": "Incomplete request."})
    if refuse and body is not None and path == PREFIX + "/api/actions":
        why = refuse(body)
        if why:
            return handler._reply(403, {"ok": False, "error": why})
    tail = remote_path(path, method)
    try:
        answered = local(tail, method, body) if local else None
    except Exception:
        answered = None         # the P3 still gets it: never the reason a press goes unanswered
    gateway = None if answered else Gateway.from_file()
    if gateway is None and not answered:
        return handler._reply(503, {"ok": False, "error": "Living-room connection is not configured."})
    seen = None
    if watch:
        try:
            seen = watch(tail, body)
        except Exception:
            seen = None
    if answered:
        status, out = answered
        data, mime, csp = json.dumps(out).encode(), "application/json", None
    else:
        status, data, mime, csp = gateway.request(path, method, body)
    if patch and status == 200 and not answered:
        try:
            data = patch(tail, data)
        except Exception:
            pass
    if after_actions and status == 200 and method == "POST" and path == PREFIX + "/api/actions" and not answered:
        try:
            after_actions(body)
        except Exception:
            pass                # never the reason a press goes unanswered
    if seen:
        try:
            seen(status, data)
        except Exception:
            pass
    handler.send_response(status)
    handler.send_header("Content-Type", mime)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Referrer-Policy", "no-referrer")
    if csp:
        handler.send_header("Content-Security-Policy", csp)
    handler.end_headers()
    handler.wfile.write(data)
