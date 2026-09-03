"""The pilot's line to the room: the same HTTP API every other door uses.

Loopback, with the room token, and never an import of server.py: the
server imports homectl, so homectl importing the server would be a circle,
and a pilot that reached into the server's globals would only ever work in
that one process. Over HTTP it works from anywhere the room does.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .. import config

PORT = int(config.ENV.get("HOMECTL_PORT", "18130"))
BASE = f"http://127.0.0.1:{PORT}"


def _token() -> str:
    return config.ENV.get("HOMECTL_TOKEN", "") or ""


def _req(method: str, path: str, body: dict | None = None,
         timeout: float = 40.0):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {_token()}",
                 "Content-Type": "application/json"},
        method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def post(path: str, body: dict | None = None, timeout: float = 40.0) -> dict:
    """POST and read the JSON answer. A dead route or a hung room is an
    answer too: {"ok": False, "why": ...}, never an exception up the loop."""
    try:
        with _req("POST", path, body or {}, timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"ok": False, "why": f"the room answered {e.code} on {path}"}
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def get(path: str, timeout: float = 20.0) -> dict:
    try:
        with _req("GET", path, None, timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"ok": False, "why": f"the room answered {e.code} on {path}"}
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def get_bytes(path: str, timeout: float = 20.0) -> bytes:
    try:
        with _req("GET", path, None, timeout) as r:
            return r.read()
    except Exception:
        return b""
