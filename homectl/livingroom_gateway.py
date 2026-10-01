"""Owner-only phone controls through the existing Google-gated public door.

A closed list of P3 remote resources and API calls. No arbitrary targets,
headers, cookies, URLs, TV display/PIN page, browser debugging or SSH access.
The separate P3 credential stays on the Mini and P3, never in phone HTML.
"""
from __future__ import annotations

import ipaddress
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PREFIX = "/living-room"
PUBLIC_ORIGIN = "https://jarvis.leveragedxlabs.com"
CONFIG = Path.home() / ".config/jarvis-livingroom/gateway.json"
GET_PATHS = frozenset({"/remote", "/style.css", "/app.js", "/api/status", "/api/catalog", "/api/lights", "/api/ambient", "/api/looks"})
POST_PATHS = frozenset({"/api/actions", "/api/command", "/api/wake", "/api/lights/set", "/api/looks/apply"})
MAX_BODY = 16384
MAX_RESPONSE = 2 * 1024 * 1024


def remote_path(path: str, method: str) -> str | None:
    if path == PREFIX:
        return "/remote" if method == "GET" else None
    if not path.startswith(PREFIX + "/"):
        return None
    tail = path[len(PREFIX):]
    if method == "GET" and (tail in GET_PATHS or re.fullmatch(r"/fonts/[a-zA-Z0-9.-]+\.(woff2|ttf)", tail)):
        return tail
    if method == "POST" and tail in POST_PATHS:
        return tail
    return None


class Gateway:
    def __init__(self, target: str, key: str, opener=None):
        url = urllib.parse.urlsplit(target)
        try:
            local = ipaddress.ip_address(url.hostname).is_private
        except ValueError:
            local = False
        if (url.scheme != "http" or not local or url.port != 18140
                or url.username or url.password or url.path not in ("", "/")
                or url.query or url.fragment or not re.fullmatch(r"[a-f0-9]{64}", key)):
            raise ValueError("Invalid living-room gateway configuration")
        self.target = target.rstrip("/")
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
            return cls(data["target"], data["key"])
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def request(self, path: str, method: str, body: bytes | None = None):
        tail = remote_path(path, method)
        if not tail:
            return 404, b'{"error":"No such living-room control."}', "application/json", None
        headers = {"X-Jarvis-Gateway": self.key, "Accept": "*/*"}
        if method == "POST":
            if body is None or len(body) > MAX_BODY:
                return 413, b'{"error":"Request too large."}', "application/json", None
            headers.update({"Origin": self.target, "Content-Type": "application/json", "X-Jarvis-Remote": "1"})
        request = urllib.request.Request(self.target + tail, data=body, method=method, headers=headers)
        try:
            try:
                response = self.opener(request, timeout=30 if tail in ("/api/ambient", "/api/command", "/api/lights", "/api/lights/set") else 10)
            except urllib.error.HTTPError as err:
                response = err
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
        except Exception:
            return 503, b'{"error":"Living-room P3 is offline. Start Jarvis on its Windows desktop."}', "application/json", None


# TJ's tab. The script lives on the Mini (tvos/tj.js) and talks to the
# Mini's /feeder, so it is added here, on the way through, rather than
# installed on the P3: the P3 cannot reach the feeder's route anyway. Same
# origin as the page, so the P3's own script-src 'self' allows it.
TJ_TAG = b'<script src="/tvos/tj.js" defer></script>'


def with_tj_tab(html: bytes) -> bytes:
    if TJ_TAG in html or b"</head>" not in html:
        return html
    return html.replace(b"</head>", TJ_TAG + b"</head>", 1)


def serve(handler, path: str, method: str):
    """Called only AFTER Handler's normal owner gate has admitted the request."""
    if not remote_path(path, method):
        return handler._reply(404, {"ok": False, "error": "No such living-room control."})
    if method == "GET" and path == PREFIX and not handler.path.split("?", 1)[0].endswith("/"):
        handler.send_response(302)
        handler.send_header("Location", PREFIX + "/")
        handler.send_header("Content-Length", "0")
        handler.end_headers()
        return
    body = None
    if method == "POST":
        if (handler.headers.get("Origin") != PUBLIC_ORIGIN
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
    gateway = Gateway.from_file()
    if gateway is None:
        return handler._reply(503, {"ok": False, "error": "Living-room connection is not configured."})
    status, data, mime, csp = gateway.request(path, method, body)
    if remote_path(path, method) == "/remote" and status == 200:
        data = with_tj_tab(data)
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
