#!/usr/bin/env python3
"""X's video feed through the real chain, on this machine.

The real room server (the dev profile, so no light, TV or speaker is real),
the real TV app in a window under the desktop picture, and a pretend X
(tests/fixtures/pages/x-feed.html) as the app called X. The presses are the
phone's own (/tvos/api/actions). No sound, nothing on the screen.

    tools/x_feed_real.py [--shots DIR]

It needs a built TV app (swift build -c release --package-path BurseStage).
About 45 seconds. It exits 1 when a check fails.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import remote_real  # noqa: E402
from tools.remote_real import find_stage, site_handler  # noqa: E402

BAD: list = []


def ok(good, what: str, extra: object = "") -> None:
    print(("  ok   " if good else "  FAIL ") + what + (f"   [{extra}]" if extra != "" else ""), flush=True)
    if not good:
        BAD.append(what)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18161)
    ap.add_argument("--stage")
    ap.add_argument("--shots")
    args = ap.parse_args()
    binary = find_stage(args.stage)
    if not binary:
        print("No built TV app: swift build -c release --package-path BurseStage")
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="x-feed-real-"))
    site = tmp / "site"
    site.mkdir()
    # At /home, as on X: the TV app knows a waiting page by its address.
    page = (ROOT / "tests/fixtures/pages/x-feed.html").read_text()
    (site / "home").write_text(page.replace("new URLSearchParams(location.search)",
                                            "new URLSearchParams('clips=/&wait=1200')"))
    remote_real.KINDS[""] = "text/html; charset=utf-8"
    for clip in ("wide.mp4", "tall.mp4"):
        shutil.copy(ROOT / "tests/fixtures/x" / clip, site / clip)
    (site / "other.html").write_text("<!doctype html><title>Another app</title><p>Another app")
    web = ThreadingHTTPServer(("127.0.0.1", args.port + 1), site_handler(site, {}))
    threading.Thread(target=web.serve_forever, daemon=True).start()

    from tests import support  # noqa: F401  the dev profile: nothing real
    from homectl import autofull, config
    config.ENV["HOMECTL_PORT"] = str(args.port)
    import server
    from homectl import stage, tvos
    autofull.ON = True          # the tests' own setting turns it off
    server.TOKEN = secrets.token_urlsafe(18)
    server.Handler.log_message = lambda *a: None
    room = server.QuietHTTPServer(("127.0.0.1", args.port), server.Handler)
    threading.Thread(target=room.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{args.port}"
    # Two names for this machine, so the room tells the two apps apart.
    tvos.BY_ID["x"]["url"] = f"http://localhost:{args.port + 1}/home"
    tvos.BY_ID["youtube"]["url"] = f"http://127.0.0.1:{args.port + 1}/other.html"
    server._tvos().recent = tvos.Recent(tmp / "recent.json")
    stage.show("idle")
    stage.on_close = server._before_close
    log = open(tmp / "stage.log", "w")
    app = subprocess.Popen([str(binary)], stdout=log, stderr=log, env=dict(
        os.environ, BURSE_STAGE_URL=base + "/stage", BURSE_MIC="0", BURSE_ROOM="0",
        BURSE_WINDOW="1536x864", BURSE_HIDDEN="1",
        BURSE_SHOT_S="0", BURSE_REPORT_DIR=str(tmp)))

    def call(path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                                              "Authorization": "Bearer " + server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return {"ok": False, "error": e.read().decode()[:200]}

    press = lambda *a: call("/tvos/api/actions", {"actions": list(a)})
    media = lambda verb: press({"type": "media", "verb": verb})

    def tv() -> dict:
        """What the TV's page says, whole."""
        return server._act({"do": "media", "verb": "status", "seconds": 10}, timeout=4)

    def shown() -> str:
        """The author the feed names on the TV: which post is up."""
        got = server._act({"do": "dom", "selector": "#jx .who"}, timeout=3)
        rows = got.get("dom") or []
        return rows[0]["text"] if rows else ""

    def until(test, seconds: float = 10.0):
        end = time.time() + seconds
        while time.time() < end:
            got = test()
            if got:
                return got
            time.sleep(0.15)
        return None

    def shot(name: str) -> None:
        if not args.shots:
            return
        try:
            req = urllib.request.Request(base + "/tvos/api/shot", headers={"Authorization": "Bearer " + server.TOKEN})
            data = urllib.request.urlopen(req, timeout=8).read()
            Path(args.shots).mkdir(parents=True, exist_ok=True)
            (Path(args.shots) / f"{name}.jpg").write_bytes(data)
        except Exception as e:
            print("       no picture:", e)

    try:
        ok(until(lambda: stage._ACK.get("screen") == "launcher", 25), "the TV app drew the home screen")
        t0 = time.time()
        got = press({"type": "launch", "service": "x"})
        ok(got.get("ok"), "the phone opens X", got.get("message") or got)
        ok(until(lambda: "author1" in shown(), 12), "the feed starts by itself, with no phone reading the TV",
           f"{time.time() - t0:.1f} s after the tap; its posts take 1.2 s")
        row = until(lambda: tv().get("paused") is False and tv(), 5) or tv()
        ok(row.get("app") == "x" and row.get("found") is False, "it plays, and is never a film to the phone",
           {k: row.get(k) for k in ("app", "found", "paused", "at")})
        time.sleep(1.2)
        shot("1-wide")
        press({"type": "key", "key": "down"})
        ok(until(lambda: "author3" in shown(), 5), "a swipe up is the next video, past the ad", shown())
        time.sleep(1.2)
        shot("2-tall")
        got = media("toggle")
        ok(got.get("ok") and tv().get("paused") is True, "a tap pauses", got)
        press({"type": "key", "key": "enter"})
        ok(until(lambda: tv().get("paused") is False, 3), "OK plays")
        got = media("like")
        ok(got.get("message") == "Liked." or "Liked" in str(got.get("message")), "Like", got.get("message"))
        got = media("save")
        ok("Saved" in str(got.get("message")), "Save", got.get("message"))
        got = media("speed")
        ok("2x" in str(got.get("message")), "2x speed", got.get("message"))
        media("speed")
        got = media("comments")
        ok(got.get("comments") is True, "Comments opens the replies", got)
        ok(until(lambda: "/status/1003" in str(call("/tvos/api/status")), 4) is not None or
           until(lambda: tv().get("comments") is True, 3), "on the post's own page")
        shot("3-replies")
        ok(media("comments_down").get("ok"), "the replies scroll")
        got = media("comments")
        ok(got.get("comments") is False, "Comments again closes them", got)
        ok(until(lambda: "author3" in shown() and tv().get("paused") is False, 6), "and the same video is back, playing", shown())
        press({"type": "key", "key": "up"})
        ok(until(lambda: "author1" in shown(), 5), "a swipe down is the one before", shown())
        press({"type": "key", "key": "down"})
        until(lambda: "author3" in shown(), 5)
        # Home and back: it waits behind Home and must not play there.
        press({"type": "home"})
        until(lambda: call("/tvos/api/status").get("app") is None, 6)
        time.sleep(1.5)
        got = press({"type": "launch", "service": "x"})
        ok(until(lambda: "author3" in shown() and tv().get("paused") is False, 10),
           "Home and back: the same video, playing", f"{shown()} {tv().get('paused')}")
        press({"type": "launch", "service": "youtube"})
        ok(until(lambda: call("/tvos/api/status").get("title") == "Another app", 8), "another app opens over it")
        time.sleep(1)
        press({"type": "launch", "service": "x"})
        ok(until(lambda: "author3" in shown() and tv().get("paused") is False, 10),
           "and X comes back from waiting, playing", f"{shown()} {tv().get('paused')}")
        # The Mini sends pause when a TV goes off: it must hold.
        media("pause")
        time.sleep(1.2)
        ok(tv().get("paused") is True, "a pause from the room holds")
        press({"type": "key", "key": "back"})
        ok(until(lambda: call("/tvos/api/status").get("app") is None, 6), "Back goes to the TV's home")
    finally:
        app.terminate()
        app.wait(10)
        room.shutdown()
        web.shutdown()
        if BAD:
            print("the TV app's log:", tmp / "stage.log")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(BAD)} failed" if BAD else "\nall passed")
    return 1 if BAD else 0


if __name__ == "__main__":
    raise SystemExit(main())
