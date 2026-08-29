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
          onscreen: bool = False, without: str = ""):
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
        return e
    return None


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
    time.sleep(4)

    page = _call(host, "/stage/panel-text")
    box = _pick(page.get("elements"), "text field", holding="search")
    if not step("the page comes back readable", bool(box),
                f"{len(page.get('elements') or [])} elements"):
        return out

    d = _call(host, "/stage/type", {"ref": box["ref"], "expect": box["label"],
                                    "text": VIDEO_WORDS, "enter": True})
    time.sleep(4)
    page = _call(host, "/stage/panel-text")
    # The url is the evidence. A route saying "typed" is the request, not
    # the outcome, and this one used to say "the screen did not answer"
    # while working perfectly.
    step("typing reaches the page", "search_query" in (page.get("url") or ""),
         page.get("url", "")[:60])

    video = _pick(page.get("elements"), "link", longer_than=28,
                  onscreen=True, without="Go to channel")
    if not step("there are videos to choose from", bool(video),
                video["label"][:50] if video else ""):
        return out

    _call(host, "/stage/click", {"ref": video["ref"], "expect": video["label"]})
    time.sleep(5)
    page = _call(host, "/stage/panel-text")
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

    d = _call(host, "/stage/media", {"verb": "restart"})
    step("it starts over", d.get("ok") and (d.get("at") if d.get("at") is not None else 99) < 5,
         d.get("say", d.get("why", "")))

    # Some sites keep their history inside one page, so one back can be a
    # no-op. What must be true is that the room says which of those happened.
    d = _call(host, "/stage/nav", {"how": "back"})
    time.sleep(3)
    page = _call(host, "/stage/panel-text")
    step("he can get back out",
         d.get("ok") and (d.get("moved") is (page.get("url") != watching)),
         d.get("say", d.get("why", "")))

    d = _call(host, "/stage/media", {"verb": "moonwalk"})
    step("a verb he made up is refused clearly",
         not d.get("ok") and "pause" in (d.get("why") or ""), d.get("why", ""))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    results = run(args.host, quiet=args.json)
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
