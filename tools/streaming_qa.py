#!/usr/bin/env python3
"""The phone remote against the real sites, round after round.

tools/remote_real.py proves the chain with pages of its own, which behave the
same every time. The faults of 2026-10-04 were in what the real sites do: a
TikTok clip over four minutes turned the phone's arrows into playback
buttons, a Full screen press on YouTube's menu pinned the page so it could
not scroll, and Next did nothing on Shorts. This tool opens the real YouTube,
TikTok and Instagram in the TV app's own browser, on this Mac, and presses
what the phone presses (/tvos/api/actions), then reads the page to see what
the press did.

    tools/streaming_qa.py                    one round of every site
    tools/streaming_qa.py --rounds 5         five rounds, then a table
    tools/streaming_qa.py --only youtube     one site: youtube, tiktok or reels
    tools/streaming_qa.py --shots DIR        a picture of the TV app after each site

It runs the real room server in the dev profile (no light, TV or speaker is
real) and the TV app in a small window that stays above the others, in the
bottom right corner, with every page muted. The window is 768 by 460 and its
pages are shrunk by half, so a site sees the TV's 1536 by 864. It must stay
in view: WebKit stops the clock of a covered page, and a feed then never
moves. It needs a built TV app: swift build -c release --package-path
BurseStage.

What it cannot see: nothing here is signed in. TikTok and Instagram put a
first-visit sheet and then a sign-in sheet over the feed after a clip or two,
Instagram may refuse to play a clip at all, and YouTube may hand a visitor a
Shorts feed of one. The checks behind those are counted as "not run", never
as passed, and the table says how many times each one ran. HBO Max shows nothing
without a sign-in, so its rule is proven by tools/remote_real.py's page of
tiles and on the bedroom TV itself.

It exits 1 when a check failed in any round, and 2 when this machine cannot
run it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SITES = ("youtube", "tiktok", "reels")
WATCH = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"     # Big Buck Bunny, 10:35, no age gate


class Round:
    """One round's results: (site, check) -> True, False, or None for not run."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], tuple[bool | None, str]] = {}
        self.ms: dict[str, list[float]] = {}
        self.site = ""

    def ok(self, good, what: str, extra: object = "") -> bool:
        self.rows[(self.site, what)] = (bool(good), str(extra))
        print(f"  {'ok  ' if good else 'FAIL'}  {what}" + (f"  ({extra})" if extra != "" else ""), flush=True)
        return bool(good)

    def skip(self, what: str, why: str) -> None:
        self.rows[(self.site, what)] = (None, why)
        print(f"  --    {what}  (not run: {why})", flush=True)

    def timed(self, kind: str, ms: float) -> None:
        self.ms.setdefault(kind, []).append(ms)


def find_stage(given: str | None) -> Path | None:
    for p in (given, os.environ.get("BURSE_STAGE_BIN"), ROOT / "BurseStage/.build/release/BurseStage",
              ROOT / "BurseStage/.build/arm64-apple-macosx/release/BurseStage"):
        if p and Path(p).is_file():
            return Path(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--only", choices=SITES, action="append", help="one site; may be given more than once")
    ap.add_argument("--port", type=int, default=18171)
    ap.add_argument("--stage", help="the built TV app (the BurseStage program)")
    ap.add_argument("--shots", help="a folder for pictures of the TV app")
    ap.add_argument("--json", help="write every round's results to this file")
    args = ap.parse_args()
    sites = args.only or list(SITES)

    binary = find_stage(args.stage)
    if binary is None:
        print("No built TV app. Run: swift build -c release --package-path BurseStage", file=sys.stderr)
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="jarvis-streaming-"))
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
        BURSE_WINDOW="768x460", BURSE_ZOOM="0.5", BURSE_FRONT="1", BURSE_SHOT_S="0", BURSE_QUIET="1",
        BURSE_REPORT_DIR=str(tmp)))

    def call(path: str, body: dict | None = None, timeout: float = 30) -> dict:
        req = urllib.request.Request(
            base + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                     "Authorization": "Bearer " + server.TOKEN})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    r = Round()

    def press(*actions: dict, kind: str = "") -> dict:
        """What the phone sends, and how long the answer took."""
        t0 = time.time()
        try:
            got = call("/tvos/api/actions", {"actions": list(actions)})
        except Exception as e:                 # a refusal arrives as an HTTP error
            got = {"ok": False, "error": str(e)}
            if hasattr(e, "read"):
                try:
                    got = json.loads(e.read())
                except Exception:
                    pass
        if kind:
            r.timed(kind, (time.time() - t0) * 1000)
        return got

    key = lambda k: press({"type": "key", "key": k}, kind="key")                      # noqa: E731
    media = lambda verb, **more: press({"type": "media", "verb": verb, **more}, kind="video button")  # noqa: E731

    def phone() -> dict | None:
        """The video as the phone is told of it: None means it keeps its pad."""
        return press({"type": "media", "verb": "status"}).get("media")

    def page() -> dict:
        """The video on screen as the page itself says, film or not."""
        return call("/stage/media", {"verb": "status"})

    def dom(selector: str) -> list[dict]:
        return call("/stage/dom", {"selector": selector}).get("found") or []

    def status() -> dict:
        return call("/tvos/api/status")

    def until(test, seconds: float = 12.0, every: float = 0.3):
        deadline = time.time() + seconds
        while time.time() < deadline:
            got = test()
            if got:
                return got
            time.sleep(every)
        return None

    def picture(name: str) -> None:
        if not args.shots:
            return
        req = urllib.request.Request(base + "/tvos/api/shot", headers={"Authorization": "Bearer " + server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=20) as got:
                Path(args.shots).mkdir(parents=True, exist_ok=True)
                (Path(args.shots) / f"{name}.jpg").write_bytes(got.read())
        except Exception as e:
            print(f"      (no picture of the TV: {e})")

    def a_short() -> str | None:
        """The address of one real Short, read off a public page of results."""
        req = urllib.request.Request(
            "https://www.youtube.com/results?search_query=%23shorts+skateboarding",
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                                   "(KHTML, like Gecko) Version/18.0 Safari/605.1.15"})
        try:
            with urllib.request.urlopen(req, timeout=20) as got:
                found = re.search(r"/shorts/[A-Za-z0-9_-]{11}", got.read().decode("utf-8", "replace"))
        except Exception:
            return None
        return "https://www.youtube.com" + found.group(0) if found else None

    def pinned() -> bool:
        """The whole page pinned as "full screen", which stops it scrolling."""
        return bool(dom("html[data-jarvis-fullscreen]"))

    def on_screen(selector: str) -> dict | None:
        """The match that lies across the middle of the screen."""
        for el in dom(selector):
            box = el.get("box") or {}
            if box.get("h", 0) > 0.2 and box.get("y", 9) <= 0.5 <= box.get("y", 9) + box.get("h", 0):
                return el
        return None

    # ------------------------------------------------------------- YouTube
    def youtube() -> None:
        got = press({"type": "launch", "service": "youtube", "query": "big buck bunny"})
        r.ok(got.get("ok") is not False, "YouTube opens on a search", got.get("message") or got.get("error"))
        results = until(lambda: dom("ytd-video-renderer"), 25)
        if not r.ok(bool(results), "the results load"):
            return
        r.ok(phone() is None, "a page of results shows no playback buttons")
        top = lambda: ((dom("ytd-video-renderer") or [{}])[0].get("box") or {}).get("y")  # noqa: E731
        got = key("fullscreen")
        r.ok(got.get("message") == "No video on this page" and not pinned(),
             "Full screen on the results is refused, and the page is not pinned",
             f"{got.get('message') or got.get('error')}, pinned {pinned()}")
        y0 = top()
        press({"type": "scroll", "dx": 0, "dy": 600})
        moved = until(lambda: top() is not None and y0 is not None and top() < y0 - 0.05, 4)
        r.ok(bool(moved), "and the results still scroll", f"first result at {y0}, then {top()}")

        got = press({"type": "open", "url": WATCH})
        row = until(lambda: (lambda m: m if m and m.get("length") else None)(phone()), 25)
        if not r.ok(bool(row), "a video opens, and the phone is told", got.get("message") or got.get("error")):
            return
        advert = abs((row.get("length") or 0) - 635) > 3
        if advert:
            # An advert plays first. Its length is the advert's own.
            row = until(lambda: (lambda m: m if m and abs((m.get("length") or 0) - 635) <= 3 else None)(phone()), 45, 1.0)
        if not row:
            for what in ("Pause pauses and Play plays", "a jump on the bar lands there",
                         "Full screen fills the screen, and Window takes it back",
                         "the pad's Full screen button does the same, both ways"):
                r.skip(what, "an advert played for 45 s")
        else:
            r.ok("Big Buck Bunny" in (row.get("title") or ""), "its title reaches the phone", row.get("title"))
            was = bool(row.get("paused"))
            a = media("toggle").get("media") or {}
            b = media("toggle").get("media") or {}
            r.ok(a.get("paused") is (not was) and b.get("paused") is was, "Pause pauses and Play plays",
                 f"paused {was}, then {a.get('paused')}, then {b.get('paused')}")
            at = (media("seek", to=120).get("media") or {}).get("at") or 0
            r.ok(abs(at - 120) <= 4, "a jump on the bar lands there", f"at {at} s")
            share = lambda: (lambda b: round(b.get("w", 0) * b.get("h", 0), 2))((dom("#movie_player") or [{}])[0].get("box") or {})  # noqa: E731
            small = share()
            got = media("fullscreen")
            time.sleep(0.8)
            big = share()
            full = (phone() or {}).get("fullscreen")
            got2 = media("exit_fullscreen")
            time.sleep(0.8)
            r.ok(big >= 0.97 and full is True and abs(share() - small) < 0.02 and (phone() or {}).get("fullscreen") is False,
                 "Full screen fills the screen, and Window takes it back",
                 f"{small:.0%} of the screen, then {big:.0%}, then {share():.0%}; said {got.get('message')!r}, {got2.get('message')!r}")
            a = key("fullscreen")
            time.sleep(0.8)
            mid = share()
            b = key("fullscreen")
            time.sleep(0.8)
            r.ok(mid >= 0.97 and abs(share() - small) < 0.02 and not pinned(),
                 "the pad's Full screen button does the same, both ways",
                 f"{mid:.0%}, then {share():.0%}; said {a.get('message')!r}, {b.get('message')!r}")
        picture("youtube-video")

        # Shorts: no full screen, and Next is the real Down key.
        link = a_short()
        if not link:
            for what in ("a Short opens, and the phone is told", "Next goes to the next Short",
                         "Full screen on a Short is refused in words, and the page is not pinned"):
                r.skip(what, "no Short was found to open")
            return
        press({"type": "open", "url": link})
        short = until(lambda: (lambda m: m if m and m.get("title") and 0 < (m.get("length") or 0) <= 190 else None)(phone()), 25)
        if not r.ok(bool(short), "a Short opens, and the phone is told", (short or {}).get("title")):
            return
        got = media("fullscreen")
        r.ok(got.get("ok") is False and "Shorts" in (got.get("error") or "") and not pinned(),
             "Full screen on a Short is refused in words, and the page is not pinned",
             f"{got.get('error') or got.get('message')}, pinned {pinned()}")
        time.sleep(2.0)
        if len(dom("ytd-reel-video-renderer")) < 2:
            r.skip("Next goes to the next Short", "YouTube gave this visitor a feed of one Short")
        else:
            first = short.get("title")
            got = media("next")
            second = until(lambda: (lambda m: m.get("title") if m and m.get("title") not in ("", first) else None)(phone()), 8)
            r.ok(bool(second), "Next goes to the next Short",
                 f"{first!r} then {second!r}; said {got.get('message') or got.get('error')!r}")
        picture("youtube-shorts")

    # ------------------------------------------------------- TikTok, Reels
    def feed(app: str, name: str, here, wall: str, guide: str = "", presses: int = 5) -> None:
        """`here` names the clip on screen, `wall` is the site's sign-in
        sheet, `guide` is a first-visit sheet that takes one key press, and
        `presses` is how many clips the site gives a visitor to step through."""
        got = press({"type": "launch", "service": app})
        r.ok(got.get("ok") is not False, f"{name} opens", got.get("message") or got.get("error"))
        st = status()
        r.ok(st.get("app") == app and "feed" in st.get("features", []),
             "the room knows it is a feed, where OK may pause", f"app {st.get('app')}")
        loaded = until(lambda: (lambda m: m if (m.get("length") or 0) > 0 else None)(page()), 30)
        if not r.ok(bool(loaded), "a clip loads"):
            return
        time.sleep(2.0)                                   # the site's first-visit sheets come up
        blocked = lambda: bool(wall and dom(wall))        # noqa: E731
        sheet = lambda: bool(guide and dom(guide))        # noqa: E731
        r.ok(phone() is None, "the phone keeps its pad on the first clip",
             f"a clip of {loaded.get('length')} s")
        # OK, on the first clip, while the site still lets it play.
        time.sleep(1.5)
        if blocked() or page().get("paused"):
            r.skip("OK pauses the clip on screen, and OK again plays it",
                   f"{name} asked for a sign-in" if blocked() else f"{name} would not play a clip for a visitor")
        else:
            key("enter")
            time.sleep(0.6)
            a = bool(page().get("paused"))
            key("enter")
            time.sleep(0.6)
            b = bool(page().get("paused"))
            r.ok(a is True and b is False, "OK pauses the clip on screen, and OK again plays it",
                 f"playing, then paused {a}, then paused {b}")
        # Down and Up, for as long as no sheet is over the feed.
        if sheet():
            key("down")                                   # the first-visit sheet takes this one
            time.sleep(1.2)
        flips = longs = moved = tried = 0
        for _ in range(presses):
            if blocked() or sheet():
                break
            was = here()
            key("down")
            now = until(lambda: (lambda t: t if t and t != was else None)(here()), 5)
            if not now and (blocked() or sheet()):
                break                                     # the sheet took the press
            tried += 1
            moved += bool(now)
            time.sleep(0.6)
            longs += (page().get("length") or 0) >= 240
            flips += phone() is not None
        if not tried:
            for what in ("Down goes to the next clip", "the phone keeps its pad on every clip", "Up goes back a clip"):
                r.skip(what, f"{name} put a sheet over the feed")
        else:
            r.ok(moved == tried, "Down goes to the next clip", f"{moved} of {tried} presses")
            r.ok(flips == 0, "the phone keeps its pad on every clip",
                 f"{tried} clips, {longs} over four minutes, playback buttons on {flips}")
            if blocked() or sheet():
                r.skip("Up goes back a clip", f"{name} put a sheet over the feed")
            else:
                was = here()
                key("up")
                r.ok(bool(until(lambda: (lambda t: t if t and t != was else None)(here()), 5)), "Up goes back a clip")
        picture(app)

    # TikTok numbers the clips of its feed (one-column-item-3). Instagram
    # keeps the Reels it has shown in the page above the screen, so the
    # number of clips above, with the length of the one on screen, names it.
    runs = {"youtube": youtube,
            "tiktok": lambda: feed("tiktok", "TikTok",
                                   lambda: (on_screen('[id^="one-column-item-"]') or {}).get("id", ""),
                                   '[data-e2e="login-modal"], #loginContainer', "#new-user-guide-overlay"),
            "reels": lambda: feed("instagram", "Instagram Reels",
                                  lambda: "%d above, %s s" % (
                                      sum((v.get("box") or {}).get("y", 0) < -0.3 for v in dom("main video")),
                                      page().get("length")),
                                  '[role="dialog"]', presses=3)}     # a visitor gets four Reels

    rounds: list[Round] = []
    try:
        if not until(lambda: stage._ACK.get("screen") == "launcher", 25):
            print("The TV app did not draw its home screen.", file=sys.stderr)
            return 2
        for n in range(1, args.rounds + 1):
            r = Round()
            for site in sites:
                r.site = site
                print(f"\n== round {n} of {args.rounds}: {site}", flush=True)
                try:
                    runs[site]()
                except Exception as e:          # one site's fault must not end the loop
                    r.ok(False, "the checks ran to the end", f"{type(e).__name__}: {e}")
                press({"type": "home"})
                time.sleep(1.0)
            rounds.append(r)
    finally:
        app.terminate()

    # ---------------------------------------------------------------- table
    names: list[tuple[str, str]] = []
    for one in rounds:
        for k in one.rows:
            if k not in names:
                names.append(k)
    failed = 0
    print(f"\n== {len(rounds)} round{'s' if len(rounds) != 1 else ''}")
    for k in names:
        got = [one.rows[k][0] for one in rounds if k in one.rows]
        good, bad, none = got.count(True), got.count(False), got.count(None)
        failed += bad
        mark = "FAIL" if bad else "ok  " if good else "--  "
        print(f"{mark}  {k[0]:8} {k[1]}  {good}/{good + bad}" + (f", not run {none}" if none else ""))
    print("\nhow long a press took, in ms (the room, the TV app and the page; no network to the phone)")
    for kind in sorted({k for one in rounds for k in one.ms}):
        all_ms = sorted(ms for one in rounds for ms in one.ms.get(kind, []))
        p95 = all_ms[min(len(all_ms) - 1, int(len(all_ms) * 0.95))]
        print(f"      {kind:13} {len(all_ms):3} presses   middle {statistics.median(all_ms):4.0f}   "
              f"95 in 100 under {p95:4.0f}   slowest {all_ms[-1]:4.0f}")
    if args.json:
        Path(args.json).write_text(json.dumps([
            {"rows": [{"site": k[0], "check": k[1], "ok": v[0], "note": v[1]} for k, v in one.rows.items()],
             "ms": one.ms} for one in rounds], indent=1))
    print(f"\n{failed} check(s) failed" if failed else "\nevery check that ran passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
