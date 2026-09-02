#!/usr/bin/env python3
"""Everything observable about the room, read from places Jarvis does not write.

The rule that makes this worth having: never ask Jarvis what happened. Asking
him to describe the screen is asking the defendant to testify. Every field here
is read back from a witness: the server's own state, the appliance's report,
the conversation log, the lights, the speaking flag on disk.

    tools/eyes.py                       one JSON blob, against 127.0.0.1
    tools/eyes.py --host mac-chen-de-marco-mini
    tools/eyes.py --shot var/shot.jpg   also save the stage's photograph

`look()` is what `tools/acoustic_e2e.py` calls before and after every
scenario. It is also the thing to run when Chris says "what is it doing".
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 18130


def token() -> str:
    got = os.environ.get("HOMECTL_TOKEN", "")
    if not got and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith("HOMECTL_TOKEN="):
                got = line.split("=", 1)[1].strip().strip('"')
                break
    os.environ["HOMECTL_TOKEN"] = got
    return got


def get(host: str, path: str, timeout: float = 8.0):
    """One GET, never raising. A witness that is unreachable says so."""
    req = urllib.request.Request(f"http://{host}:{PORT}{path}",
                                 headers={"Authorization": f"Bearer {token()}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def post(host: str, path: str, body: dict, timeout: float = 15.0):
    req = urllib.request.Request(
        f"http://{host}:{PORT}{path}", data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token()}",
                 "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def is_local(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def speaking_until(host: str) -> float:
    """Epoch until which his own voice may still be in the room.

    On this machine the file is the truth and costs nothing. Elsewhere the
    stage state carries a `speaking` flag, which is only a boolean.
    """
    if is_local(host):
        try:
            return float((ROOT / "var" / "speaking_until").read_text())
        except Exception:
            return 0.0
    st = get(host, "/tv/state", timeout=3)
    return time.time() + 1.0 if st.get("speaking") else 0.0


def conversation(host: str, hours: float = 1.0, limit: int = 200) -> list:
    rows = get(host, f"/conversation?limit={limit}&hours={hours}")
    return rows if isinstance(rows, list) else []


def lights(host: str) -> dict:
    """name -> {on, brightness, color}, so a scenario can compare two reads."""
    room = get(host, "/room")
    out = {}
    for l in room.get("lights", []) if isinstance(room, dict) else []:
        out[l.get("name", "?")] = {"on": l.get("on"),
                                   "brightness": l.get("brightness"),
                                   "color": l.get("color")}
    return out


def stage(host: str) -> dict:
    """What the TV is showing, as the server believes it and as the
    appliance reports it. `blob` is the whole thing lowercased, for a
    contains-check that does not care which field the word landed in."""
    st = get(host, "/tv/state", timeout=4)
    rep = get(host, "/tv/report", timeout=4)
    txt = get(host, "/stage/panel-text", timeout=4)
    kind = st.get("kind") if isinstance(st, dict) else None
    payload = st.get("payload") if isinstance(st, dict) else None
    return {"kind": kind, "payload": payload,
            "version": st.get("version") if isinstance(st, dict) else None,
            "hosting": rep.get("hosting") if isinstance(rep, dict) else None,
            "agrees": rep.get("agrees") if isinstance(rep, dict) else None,
            "panel_text": (txt.get("text") or "")[:400]
            if isinstance(txt, dict) else "",
            "blob": json.dumps({"state": st, "panel": txt}).lower()}


def look(host: str = "127.0.0.1") -> dict:
    """One call, everything observable."""
    health = get(host, "/health", timeout=4)
    ears_clients = {}
    if is_local(host):
        try:
            ears_clients = json.loads(
                (ROOT / "var" / "ears_clients.json").read_text())
        except Exception:
            ears_clients = {}
    return {
        "at": time.time(),
        "host": host,
        "health": health,
        "profile": health.get("profile") if isinstance(health, dict) else None,
        "speaking_until": speaking_until(host),
        "lights": lights(host),
        "stage": stage(host),
        "timers": get(host, "/timers", timeout=4),
        "ears_clients": ears_clients.get("devices", []),
    }


def shot(host: str, into: Path) -> dict:
    """The photograph the stage takes of itself, with its true age."""
    req = urllib.request.Request(f"http://{host}:{PORT}/stage/shot",
                                 headers={"Authorization": f"Bearer {token()}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body, age = r.read(), r.headers.get("X-Shot-Age", "?")
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    into.parent.mkdir(parents=True, exist_ok=True)
    into.write_bytes(body)
    return {"ok": True, "file": str(into), "bytes": len(body), "age_s": age}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--shot", default="", help="save the stage photo here")
    args = ap.parse_args()
    out = look(args.host)
    out["stage"].pop("blob", None)
    if args.shot:
        out["shot"] = shot(args.host, Path(args.shot))
    print(json.dumps(out, indent=2, default=str))
    return 0 if out["health"].get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
