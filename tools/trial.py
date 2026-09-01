#!/usr/bin/env python3
"""Say one thing out loud into the real bedroom, then report what happened.

The rig this belongs to: the MacBook is a speaker and nothing else. It says a
sentence at full volume, sitting next to the Mini's microphone, and the Mini
runs the production Burse untouched. No stage on the laptop, no borrowed ear,
no second client in the room. That is the only posture where what a scenario
observes is what Chris would have observed standing there.

The answer channel is `/conversation`, not `/tv/state`. A reply takes about a
second and a half, so a two second poll of `speaking` misses it completely,
and a missed reply reads exactly like a Jarvis that went quiet. The first two
trials this harness ever ran were both scored as silence and both had been
answered correctly. Read what he SAID.

    tools/trial.py "hey jarvis, what time is it"
    tools/trial.py "hey jarvis, are any lights on" 25

Nothing here judges. It prints what happened: what he heard, what he said,
which tools ran, how long each took, and the room log for the same window.
The judging is a person or a model reading that.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HOST = "mac-chen-de-marco-mini"
SSH = "mac-mini"
ROOT = Path(__file__).resolve().parent.parent
LOG = "~/apps/homectl/ears.log"


def _token() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("HOMECTL_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def _get(path: str, timeout: float = 8.0) -> dict:
    req = urllib.request.Request(f"http://{HOST}:18130{path}",
                                 headers={"Authorization": f"Bearer {_token()}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _turns() -> list[dict]:
    d = _get("/conversation")
    return d if isinstance(d, list) else (d.get("turns") or d.get("rows") or [])


def _ssh(cmd: str) -> str:
    return subprocess.run(["ssh", "-o", "ConnectTimeout=8", SSH, cmd],
                          capture_output=True, text=True).stdout


def trial(text: str, wait: float = 18.0) -> dict:
    """Say it, wait, and collect. `wait` has to outlast his slowest answer:
    with music in the room the transcript alone took ten seconds."""
    mark = int(_ssh(f"wc -c < {LOG}").strip() or 0)
    before = _get("/tv/state")
    seen = {r.get("t") for r in _turns()}
    subprocess.run(["osascript", "-e", "set volume output volume 100"])
    subprocess.run(["say", "-r", "165", text])
    said = time.time()
    time.sleep(wait)
    fresh = [r for r in _turns() if r.get("t") not in seen]
    after = _get("/tv/state")
    return {
        "said": text,
        "turns": [{"at": round(r["t"] - said, 1), "heard": r.get("heard"),
                   "answered": r.get("said"),
                   "tools": [t.get("name") for t in r.get("tools", [])],
                   "reply_ms": r.get("reply_ms"), "errors": r.get("errors")}
                  for r in fresh if r.get("kind") == "turn"],
        "session": [f"{r.get('kind')} {r.get('seconds')}s {r.get('turns')} turns"
                    for r in fresh if r.get("kind") in ("open", "close")],
        "stage": None if after["version"] == before["version"] else
                 {"version": after["version"], "kind": after["kind"],
                  "payload": str(after.get("payload"))[:80]},
        "log": [l for l in _ssh(f"tail -c +{mark + 1} {LOG}").splitlines() if l.strip()],
    }


def show(out: dict) -> None:
    print(f"\n{'=' * 70}\nSAID: {out['said']!r}")
    if not out["turns"]:
        print("  ** he heard nothing and answered nothing **")
    for t in out["turns"]:
        print(f"  +{t['at']}s heard {t['heard']!r}")
        print(f"        said  {t['answered']!r}")
        print(f"        tools {t['tools']}  reply {t['reply_ms']}ms  "
              f"errors {t['errors']}")
    print(f"  session: {out['session']}")
    print(f"  stage:   {out['stage']}")
    for line in out["log"]:
        print("   |", line)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    show(trial(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 18.0))
