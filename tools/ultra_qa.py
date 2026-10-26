#!/usr/bin/env python3
"""Ultra scroll against the real TikTok and Reels, on this Mac.

Chris, 2026-10-25: "the whole entire thing is not cropped properly, i just
want to see the video only and when i add reels or toks it takes too long,
i want to make it instant, also when i add multiple they all lag and start
on the same one". This tool presses what the phone presses
(/tvos/api/actions) and reads what the TV app says each feed shows (its
status file, the "ultra" part): which video, which box of the page, whether
it is on screen yet, and the video's clock.

    tools/ultra_qa.py                  Reels, then TikTok
    tools/ultra_qa.py --only reels     one site
    tools/ultra_qa.py --shots DIR      a picture of the TV app after each site

It runs the real room server in the dev profile (no light, TV or speaker is
real) and the TV app in a window that stays above the others, with every
video muted. The feeds play with this Mac's screen locked too
(BURSE_ALWAYS_VISIBLE): WebKit pauses every video in a window nobody can
see. It needs a built TV app: swift build -c release --package-path
BurseStage.

Nothing here is signed in. TikTok puts a sign-in sheet over the feed for a
visitor and will not move to the next video under it, so the TV shows that
page whole and the checks that need a move are "not run", never passed.

It exits 1 when a check failed, and 2 when this machine cannot run it.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SITES = ("reels", "tiktok")
INSTANT_S = 1.5            # "instant": a feed added with a spare waiting


def find_stage(given: str | None) -> Path | None:
    for p in (given, os.environ.get("BURSE_STAGE_BIN"), ROOT / "BurseStage/.build/release/BurseStage",
              ROOT / "BurseStage/.build/arm64-apple-macosx/release/BurseStage"):
        if p and Path(p).is_file():
            return Path(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", choices=SITES, action="append")
    ap.add_argument("--port", type=int, default=18177)
    ap.add_argument("--stage", help="the built TV app (the BurseStage program)")
    ap.add_argument("--shots", help="a folder for pictures of the TV app")
    ap.add_argument("--hold", type=float, default=0, help="seconds to leave four feeds up, to look at them")
    args = ap.parse_args()

    binary = find_stage(args.stage)
    if binary is None:
        print("No built TV app. Run: swift build -c release --package-path BurseStage", file=sys.stderr)
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="jarvis-ultra-"))
    from tests import support  # noqa: F401  the dev profile, before any hardware module
    from homectl import config
    config.ENV["HOMECTL_PORT"] = str(args.port)
    import server
    from homectl import stage, tvos
    server.TOKEN = secrets.token_urlsafe(18)
    room = server.QuietHTTPServer(("127.0.0.1", args.port), server.Handler)
    threading.Thread(target=room.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{args.port}"
    server._tvos().recent = tvos.Recent(tmp / "recent.json")
    stage.show("idle")
    log = open(tmp / "stage.log", "w")
    app = subprocess.Popen([str(binary)], stdout=log, stderr=subprocess.STDOUT, env=dict(
        os.environ, BURSE_STAGE_URL=base + "/stage", BURSE_MIC="0", BURSE_ROOM="0",
        BURSE_WINDOW="1152x648", BURSE_ZOOM="0.6", BURSE_FRONT="1", BURSE_SHOT_S="12" if args.shots else "0", BURSE_QUIET="1", BURSE_ALWAYS_VISIBLE="1",
        BURSE_REPORT_DIR=str(tmp)))
    failed = 0

    def call(path: str, body: dict | None = None, timeout: float = 30) -> dict:
        req = urllib.request.Request(
            base + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                     "Authorization": "Bearer " + server.TOKEN})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    def press(*actions: dict) -> dict:
        try:
            return call("/tvos/api/actions", {"actions": list(actions)})
        except Exception as e:
            got = {"ok": False, "error": str(e)}
            if hasattr(e, "read"):
                try:
                    got = json.loads(e.read())
                except Exception:
                    pass
            return got

    def grid() -> dict:
        """What the TV app says each feed shows, as it last read it."""
        try:
            return json.loads((tmp / "status.json").read_text()).get("ultra") or {}
        except Exception:
            return {}

    def feeds() -> list[dict]:
        return grid().get("feeds") or []

    def until(test, seconds: float = 12.0, every: float = 0.1):
        deadline = time.time() + seconds
        while time.time() < deadline:
            got = test()
            if got:
                return got
            time.sleep(every)
        return None

    def ok(good, what: str, extra: object = "") -> bool:
        nonlocal failed
        print(f"  {'ok  ' if good else 'FAIL'}  {what}" + (f"  ({extra})" if extra != "" else ""), flush=True)
        failed += 0 if good else 1
        return bool(good)

    def skip(what: str, why: str) -> None:
        print(f"  --    {what}  (not run: {why})", flush=True)

    def picture(name: str) -> None:
        """The TV app's own photograph of itself (BURSE_SHOT_S), which draws
        each feed as the part of its page that shows. One every 12 seconds:
        one a second froze three of four feeds (2026-10-25), and the Mini
        takes none."""
        if not args.shots:
            return
        time.sleep(13)
        try:
            Path(args.shots).mkdir(parents=True, exist_ok=True)
            (Path(args.shots) / f"{name}.jpg").write_bytes((tmp / "shot.jpg").read_bytes())
        except OSError as e:
            print(f"      (no picture of the TV: {e})")

    def add(site: str, n: int) -> float | None:
        """Ask for n feeds; seconds until feed n is on screen."""
        t0 = time.time()
        got = press({"type": "ultra", "service": site, "count": n})
        if got.get("ok") is False:
            print(f"      the room said: {got.get('error')}")
            return None
        shown = until(lambda: len(feeds()) >= n and feeds()[n - 1].get("shown"), 20, 0.05)
        return round(time.time() - t0, 2) if shown else None

    def videos() -> list[str]:
        return [f.get("video") or "" for f in feeds()]

    def distinct() -> bool:
        v = videos()
        return all(v) and len(set(v)) == len(v)

    def spares_ready() -> bool:
        """Every spare the grid keeps is loaded: three while there is room."""
        spares = grid().get("spares") or []
        return len(spares) >= 3 and all(s.get("crop") or s.get("open") for s in spares)

    def run(site: str) -> None:
        print(f"\n{site}", flush=True)
        t = add(site, 1)
        ok(t is not None, "one feed comes on screen", f"{t} s")
        if t is None:
            return
        f = feeds()[0]
        if f.get("open"):
            ok(True, "a sheet is over the page, so the page shows whole", "signed out")
        moves = not f.get("open")
        if moves:
            crop = until(lambda: feeds() and feeds()[0].get("crop"), 8)
            ok(bool(crop) and crop[2] < 608 and crop[3] < 1080 and abs(crop[2] / crop[3] - 9 / 16) < 0.03,
               "the TV shows only the video's box of the page", f"box {crop} of 608 by 1080")
        else:
            skip("the TV shows only the video's box of the page", "a sheet is over the page")
        ok(until(spares_ready, 25) is not None, "three spare feeds wait, loaded and silent",
           f"{len(grid().get('spares') or [])} spare(s)")
        t = add(site, 2)
        ok(t is not None and t <= INSTANT_S, f"a second feed is on screen at once (under {INSTANT_S} s)", f"{t} s")
        if moves:
            ok(until(distinct, 8) is not None, "the two feeds play two different videos", videos())
        else:
            skip("the two feeds play two different videos", "the sign-in sheet stops a feed moving on")
        # Two more, quickly, the way he taps +.
        t3 = add(site, 3)
        t4 = add(site, 4)
        ok(t3 is not None and t3 <= INSTANT_S, "a third feed, tapped straight after, is on screen at once", f"{t3} s")
        ok(t4 is not None and t4 <= INSTANT_S, "and a fourth, tapped straight after that, is on screen at once", f"{t4} s")
        if moves:
            ok(until(distinct, 15) is not None, "four feeds, four different videos", videos())
            # Every feed's video moves on its own: none stands on one frame.
            time.sleep(3)
            a = [f.get("t") for f in feeds()]
            time.sleep(2.5)
            b = [f.get("t") for f in feeds()]
            still = [i + 1 for i, (x, y) in enumerate(zip(a, b)) if x is None or y is None or x == y]
            ok(not still, "every feed's video is playing, none stands still", f"clocks {a} then {b}")
            # Lag: frames the videos dropped over 5 s, while the spares fill.
            a = feeds()
            time.sleep(5)
            b = feeds()
            pairs = [(x, y) for x, y in zip(a, b) if x.get("video") == y.get("video") and y.get("frames", 0) > x.get("frames", 0)]
            drawn = sum(y["frames"] - x["frames"] for x, y in pairs)
            lost = sum(max(0, y.get("dropped", 0) - x.get("dropped", 0)) for x, y in pairs)
            ok(drawn > 0 and lost / drawn < 0.03, "no lag: the videos drop under 3 in 100 frames",
               f"{lost} of {drawn} frames dropped, {len(pairs)} feeds measured")
            before = videos()
            press({"type": "ultra_next", "way": "next", "feed": "all"})
            moved = until(lambda: all(x and x != y for x, y in zip(videos(), before)) and distinct(), 10)
            sheets = [i + 1 for i, f in enumerate(feeds()) if f.get("open")]
            if moved is None and sheets:
                skip("Next on all moves every feed, and they stay different",
                     f"a sign-in sheet came over feed(s) {sheets}")
            else:
                ok(moved is not None, "Next on all moves every feed, and they stay different", f"{before} -> {videos()}")
        else:
            for what in ("four feeds, four different videos", "every feed's video is playing, none stands still",
                         "Next on all moves every feed, and they stay different"):
                skip(what, "the sign-in sheet stops a feed moving on")
        # Ten, the most there can be, tapped up one after another.
        if moves:
            slow = [n for n in range(5, 11) if (add(site, n) or 99) > INSTANT_S]
            ok(len(feeds()) == 10, "ten feeds come on screen", f"slower than {INSTANT_S} s: feeds {slow or 'none'}")
            ok(until(distinct, 30) is not None, "ten feeds, ten different videos", f"{len(set(videos()))} different")
            a = feeds()
            time.sleep(5)
            b = feeds()
            pairs = [(x, y) for x, y in zip(a, b) if x.get("video") == y.get("video") and y.get("frames", 0) > x.get("frames", 0)]
            drawn = sum(y["frames"] - x["frames"] for x, y in pairs)
            lost = sum(max(0, y.get("dropped", 0) - x.get("dropped", 0)) for x, y in pairs)
            ok(drawn > 0 and lost / drawn < 0.03 and len(pairs) >= 8, "no lag with ten: under 3 in 100 frames dropped",
               f"{lost} of {drawn} frames dropped, {len(pairs)} feeds measured")
        # One fewer, then one more: the feed taken away comes back at once.
        top = len(feeds())
        add(site, top - 1)
        time.sleep(1.0)
        t = add(site, top)
        ok(t is not None and t <= INSTANT_S, "- then + puts a feed back at once", f"{t} s")
        picture(f"ultra-{site}-{len(feeds())}")
        if args.hold:
            print(f"      the feeds stay up for {args.hold:g} s", flush=True)
            time.sleep(args.hold)
        got = press({"type": "key", "key": "back"})
        gone = until(lambda: not feeds(), 6)
        ok(gone is not None and got.get("ok") is not False, "Back with nothing open leaves for Home",
           got.get("message") or got.get("error"))

    try:
        if until(lambda: (tmp / "status.json").exists(), 20) is None:
            print("The TV app did not start.", file=sys.stderr)
            return 2
        time.sleep(2)
        for site in args.only or SITES:
            run(site)
    finally:
        app.terminate()
        try:
            app.wait(5)
        except subprocess.TimeoutExpired:
            app.kill()
        room.shutdown()
        print(f"\nThe TV app's log: {tmp / 'stage.log'}")
    print("\nall passed" if not failed else f"\n{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
