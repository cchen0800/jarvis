"""A pass-through in front of the phone remote's preview (remote_preview.py),
for sim.sh. It adds probe.html to the page's <head>, so the page reports what
it measures and runs what sim.sh asks. The page in the repo stays untouched.

    python3 proxy.py <work folder> [port] [preview port]

In the work folder: log.jsonl is what the page reported, cmd.js is the next
script for the page to run, and try.html (when you make one) is added to the
<head> too, to try a fix before it goes in the repo.
"""
from __future__ import annotations

import http.client
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent
WORK = Path(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18978
PREVIEW = int(sys.argv[3]) if len(sys.argv) > 3 else 18977
SKIP = ("content-length", "transfer-encoding", "connection", "content-encoding")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    def answer(self, status: int, data: bytes = b"", heads: list | None = None) -> None:
        self.send_response(status)
        for key, value in heads or []:
            if key.lower() not in SKIP:
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def go(self) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else None
        if self.path.startswith("/__log"):
            with open(WORK / "log.jsonl", "a") as log:
                log.write(time.strftime("%H:%M:%S ") + (body or b"").decode() + "\n")
            return self.answer(204)
        if self.path.startswith("/__cmd"):
            cmd = WORK / "cmd.js"
            return self.answer(200, cmd.read_bytes() if cmd.exists() else b"")
        heads = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "accept-encoding", "connection")}
        heads["Host"] = f"127.0.0.1:{PREVIEW}"
        up = http.client.HTTPConnection("127.0.0.1", PREVIEW, timeout=30)
        up.request(self.command, self.path, body=body, headers=heads)
        got = up.getresponse()
        data = got.read()
        if "text/html" in (got.getheader("Content-Type") or "") and b"</head>" in data:
            extra = (HERE / "probe.html").read_bytes()
            if (WORK / "try.html").exists():
                extra += (WORK / "try.html").read_bytes()
            data = data.replace(b"</head>", extra + b"</head>", 1)
        self.answer(got.status, data, got.getheaders())

    do_GET = do_POST = do_PUT = do_DELETE = go


ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
