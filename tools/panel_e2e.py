#!/usr/bin/env python3
"""Drive the browser panel the way Burse does, and check what the screen did.

The voice harness in `e2e.py` proves Burse hears and answers, and every run
costs a live model session. This one skips the voice and exercises the thing
underneath: open a page, read it, search, click a result, play, skip, pause,
go back. It is fast and free, so it can run on every change to the panel.

Each step asserts what Chris could see for himself. Nothing here trusts a
route's own word for it: a click is confirmed by the page having moved, and
"paused" is read back off the video rather than assumed from the request.

    tools/panel_e2e.py                 the whole journey
    tools/panel_e2e.py --soak 3        a long research session, three laps
    tools/panel_e2e.py --host mac-chen-de-marco-mini
    tools/panel_e2e.py --json          machine readable, for a fixing loop

Exit code is the number of failures, so a loop can branch on it.

Needs BurseStage running and pointed at the same homectl:
BurseStage/laptop.sh --local install
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEO_WORDS = "lofi hip hop radio"


def _token() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("HOMECTL_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def _call(host: str, path: str, body=None, timeout: float = 25.0) -> dict:
    req = urllib.request.Request(
        f"http://{host}:18130{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {_token()}",
                 "Content-Type": "application/json"},
        method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:      # a dead route is a failed step, not a crash
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def _pick(elements, kind: str, holding: str = "", longer_than: int = 0,
          onscreen: bool = False, without: str = "", skip=None):
    """The element a person would have pointed at.

    `holding` is a loose match on purpose. YouTube labels the same search box
    "Search" or "search_query" depending on how far it has rendered, and a
    test that pins the exact word fails on a slow load rather than on a bug.
    """
    for e in elements or []:
        label = str(e.get("label") or "")
        if e.get("kind") != kind:
            continue
        if holding and holding.lower() not in label.lower():
            continue
        if longer_than and len(label) <= longer_than:
            continue
        if onscreen and not e.get("onscreen"):
            continue
        if without and without in label:
            continue
        if skip is not None and skip(e):
            continue
        return e
    return None


def _settled(host: str, wants, seconds: float = 10.0) -> dict:
    """The panel's own read, once it is actually about the page asked for.

    The read is a cache the appliance pushes, so straight after a navigation
    it still holds the page before. Sleeping a fixed number of seconds and
    hoping is how a test ends up measuring the speed of youtube.com.
    """
    deadline = time.time() + seconds
    page = {}
    while time.time() < deadline:
        page = _call(host, "/stage/panel-text")
        url = page.get("url") or ""
        if wants(url) if callable(wants) else (wants in url):
            return page
        time.sleep(0.5)
    return page


def run(host: str, quiet: bool) -> list[dict]:
    out: list[dict] = []

    def step(name: str, ok: bool, saw: str = "") -> bool:
        out.append({"name": name, "ok": bool(ok), "saw": saw})
        if not quiet:
            print(f"{'PASS' if ok else 'FAIL'}  {name:34} {saw}"[:118])
        return ok

    d = _call(host, "/tv/show", {"kind": "panel", "size": "half",
                                 "at": "bottom-right",
                                 "url": "https://www.youtube.com"})
    step("a page lands on the stage", d.get("kind") == "panel",
         (d.get("payload") or {}).get("src", ""))

    # Not just "youtube.com": the results page contains that too, so a
    # loose match returned the page before the navigation every time.
    page = _settled(host, lambda u: "youtube.com" in u
                    and "search_query" not in u and "/watch" not in u)
    box = _pick(page.get("elements"), "text field", holding="search")
    if not step("the page comes back readable", bool(box),
                f"{len(page.get('elements') or [])} elements"):
        return out

    d = _call(host, "/stage/type", {"ref": box["ref"], "expect": box["label"],
                                    "text": VIDEO_WORDS, "enter": True})
    page = _settled(host, "search_query")
    # The url is the evidence. A route saying "typed" is the request, not
    # the outcome, and this one used to say "the screen did not answer"
    # while working perfectly.
    step("typing reaches the page", "search_query" in (page.get("url") or ""),
         page.get("url", "")[:60])

    # Scroll first, the way a person does. YouTube puts its results below the
    # search chrome, so in a half sized panel the only links above the fold
    # are channel names. Requiring onscreen made this pass or fail on where
    # the layout happened to land rather than on anything real.
    _call(host, "/stage/scroll", {"to": "down"})
    time.sleep(1.5)
    page = _call(host, "/stage/panel-text")
    # What Burse is offered first has to BE a result. "Choose the first
    # video" landed on YouTube's hamburger menu, because the list came back
    # in document order and the first element on any page is its furniture.
    top = (page.get("elements") or [{}])[0]
    step("the first thing offered is a result",
         top.get("where") == "content" and top.get("onscreen")
         and bool(top.get("label")) and top.get("kind") == "link",
         f"{top.get('ref')} {top.get('kind')} {top.get('label','')[:34]!r}")

    video = _pick(page.get("elements"), "link", longer_than=28,
                  without="- Topic")
    # A channel card is a big link near the top of a results page and it is
    # not a video: clicking it lands on /@name and the next four steps have
    # nothing to play. Its tell is the subscriber count.
    bad = ("go to channel", "subscribers")
    if video and any(w in str(video.get("label", "")).lower() for w in bad):
        video = _pick(page.get("elements"), "link", longer_than=28,
                      without="- Topic", skip=lambda e: any(
                          w in str(e.get("label", "")).lower() for w in bad))
    if not step("there are videos to choose from", bool(video),
                video["label"][:50] if video else ""):
        return out

    _call(host, "/stage/click", {"ref": video["ref"], "expect": video["label"]})
    page = _settled(host, "/watch")
    watching = page.get("url") or ""
    step("clicking one opens it", "/watch" in watching, watching[:60])

    d = _call(host, "/stage/media", {"verb": "play"})
    step("it plays", d.get("ok") and not d.get("paused"), d.get("say", d.get("why", "")))

    d = _call(host, "/stage/media", {"verb": "forward", "seconds": 60})
    step("it skips ahead", d.get("ok") and (d.get("at") or 0) >= 55,
         d.get("say", d.get("why", "")))

    d = _call(host, "/stage/media", {"verb": "pause"})
    step("it pauses", d.get("ok") and d.get("paused") is True,
         d.get("say", d.get("why", "")))

    # Earlier, not zero. A live stream has a rolling buffer and no zero to go
    # back to: "start over" on a fourteen hour radio stream lands at the start
    # of what is still available, which is the right answer and is not 0:00.
    was = d.get("at") or 0
    d = _call(host, "/stage/media", {"verb": "restart"})
    now = d.get("at") if d.get("at") is not None else 10**6
    step("it starts over", d.get("ok") and now < was,
         d.get("say", d.get("why", "")))

    # Some sites keep their history inside one page, so one back can be a
    # no-op. What must be true is that the room says which of those happened.
    d = _call(host, "/stage/nav", {"how": "back"})
    time.sleep(3)
    page = _call(host, "/stage/panel-text")
    step("he can get back out",
         d.get("ok") and (d.get("moved") is (page.get("url") != watching)),
         d.get("say", d.get("why", "")))

    # By ordinal, the way Chris actually says it. "Click the first one" hit
    # YouTube's side panel twice: the walker had marked all sixty controls on
    # the page as furniture, so the read came back in document order and the
    # first entry was the hamburger. The count is the room's job now.
    d = _call(host, "/stage/pick", {"nth": 1})
    named = str(d.get("clicked") or "").lower()
    step("the first one is a result, not the menu",
         bool(d.get("ok")) and not any(w in named for w in
                                       ("guide", "skip navigation", "search")),
         f"{d.get('clicked', d.get('why', ''))!r} of {d.get('offered', 0)}")

    d = _call(host, "/stage/pick", {"nth": 999})
    step("and it says so when there are not that many",
         d.get("ok") is False and "only" in str(d.get("why", "")),
         d.get("why", ""))

    # Searching the site he named. "Search YouTube for otters" built a Google
    # image search and put that on the screen, and nothing downstream could
    # catch it: an address written by a model looks like any other address.
    d = _call(host, "/stage/search", {"site": "youtube", "what": VIDEO_WORDS})
    page = _settled(host, "youtube.com/results")
    step("a search goes to the site he named",
         "youtube.com/results" in (page.get("url") or ""),
         page.get("url", "")[:60])

    d = _call(host, "/stage/search", {"site": "bandcamp", "what": "anything"})
    step("a site he made up is refused by name",
         d.get("ok") is False and "bandcamp" in str(d.get("why", "")),
         d.get("why", ""))

    # One cheap line instead of four thousand characters of page text.
    d = _call(host, "/stage/where")
    step("it knows what sort of page is up",
         d.get("kind") == "results" and (d.get("countable") or 0) > 0,
         f"{d.get('kind')}, {d.get('countable')} countable")

    # The read and the pick have to be counting the same list. They were not:
    # the read ranked sixty handles by prominence, the pick counted a dozen
    # by position, so "the third one" meant two different things.
    page = _call(host, "/stage/panel-text")
    numbered = page.get("numbered") or []
    step("the read numbers what the pick counts",
         bool(numbered) and numbered[0]["n"] == 1,
         f"{len(numbered)} numbered")

    # By description, which is how Chris actually talks. Take a real word off
    # a real result so this is the page's own vocabulary, not the harness's.
    # The longest label, and its longest word. Taking the first word of the
    # first row asked for "playing" off a "Now playing" badge, which every
    # other row could have matched too: the step passed without testing
    # anything. A distinctive word is the only thing that proves a match.
    want = ""
    for row in sorted(numbered, key=lambda r: -len(str(r["label"]))):
        words = sorted((w for w in str(row["label"]).split()
                        if len(w) > 5 and w.isalpha()), key=len, reverse=True)
        if words:
            want = words[0]
            break
    if want:
        d = _call(host, "/stage/pick", {"like": want})
        step("he can ask for the one he described",
             d.get("ok") and want.lower() in str(d.get("matched", "")).lower(),
             f"{want!r} -> {str(d.get('matched', d.get('why', '')))[:40]!r}")
        # And the click says where it went, rather than what it was asked to
        # do. "First one, coming right up" was said about a channel page.
        step("and the click says where it landed",
             "/watch" in str(d.get("landed", "")),
             str(d.get("landed", d.get("landed_note", "")))[:60])
    else:
        step("he can ask for the one he described", False,
             "no result had a word long enough to ask for")

    d = _call(host, "/stage/pick", {"like": "zqxjkvbwphg"})
    step("and it says so when nothing matches",
         d.get("ok") is False and "matches" in str(d.get("why", "")),
         d.get("why", ""))

    d = _call(host, "/stage/media", {"verb": "moonwalk"})
    step("a verb he made up is refused clearly",
         not d.get("ok") and "pause" in (d.get("why") or ""), d.get("why", ""))
    return out


RESEARCH = ["https://news.ycombinator.com",
            "https://en.wikipedia.org/wiki/Market_research",
            "https://www.reuters.com",
            "https://finance.yahoo.com",
            "https://www.bls.gov"]


def soak(host: str, laps: int, quiet: bool) -> list[dict]:
    """A long research session, the shape Chris would actually run.

    The journey above proves each move works once. This proves they keep
    working: five real sites, read, scrolled, clicked into and backed out of,
    over and over. What it is really watching for is the panel quietly going
    deaf partway through, which is what used to happen and which no single
    step could ever have caught.
    """
    out: list[dict] = []

    def step(name: str, ok: bool, saw: str = "") -> None:
        out.append({"name": name, "ok": bool(ok), "saw": saw})
        if not ok and not quiet:
            print(f"FAIL  {name}: {saw}"[:118])

    for lap in range(laps):
        for site in RESEARCH:
            tag = f"lap {lap + 1} {site.split('/')[2]}"
            d = _call(host, "/tv/show", {"kind": "panel", "size": "half",
                                         "at": "bottom-right", "url": site})
            step(f"{tag}: opens", d.get("kind") == "panel", str(d)[:80])
            time.sleep(3.5)
            for how in ("down", "down", "bottom", "top"):
                r = _call(host, "/stage/scroll", {"to": how})
                step(f"{tag}: scroll {how}", r.get("ok"), r.get("why", ""))
                time.sleep(0.6)
            page = _call(host, "/stage/panel-text")
            step(f"{tag}: still readable",
                 page.get("ok") and len(page.get("text") or "") > 120,
                 f"{len(page.get('text') or '')} chars")
            link = _pick(page.get("elements"), "link", longer_than=25, onscreen=True)
            if not link:
                continue
            r = _call(host, "/stage/click",
                      {"ref": link["ref"], "expect": link["label"]})
            # needs_confirm is the gate doing its job, not a failure. The
            # first long link on a Wikipedia article is "create an account
            # and log in", which is exactly what it is there to stop.
            step(f"{tag}: click through", r.get("ok") or r.get("needs_confirm"),
                 r.get("why", ""))
            time.sleep(3)
            r = _call(host, "/stage/nav", {"how": "back"})
            step(f"{tag}: back out", r.get("ok"), r.get("why", ""))
            time.sleep(2)
        if not quiet:
            bad = len([r for r in out if not r["ok"]])
            print(f"lap {lap + 1}: {len(out)} actions, {bad} failures")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--soak", type=int, default=0,
                    help="instead of the journey, run this many laps of a "
                         "long research session")
    args = ap.parse_args()

    results = (soak(args.host, args.soak, quiet=args.json) if args.soak
               else run(args.host, quiet=args.json))
    bad = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"passed": len(results) - len(bad),
                          "of": len(results), "results": results}, indent=1))
    else:
        print(f"\n{len(results) - len(bad)}/{len(results)} passed")
        for r in bad:
            print(f"  FAIL {r['name']}: {r['saw']}")
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
