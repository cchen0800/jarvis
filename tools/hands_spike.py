#!/usr/bin/env python3
"""Phase 0 of design/BROWSER.md: do the hands work at all?

Four yes/no questions, each one answered by the screen rather than assumed:

  1. a native key press reaches 2048 and moves a tile
  2. a click at a point lands where the walker said the element was
  3. a photograph of the panel is small and quick
  4. Amazon renders in the panel (no "unsupported browser", no captcha)

    tools/hands_spike.py                  against this machine's stage
    tools/hands_spike.py --host <mini>    against the bedroom (ask first)

Needs BurseStage running and pointed at the same homectl.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _token() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("HOMECTL_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def call(host: str, path: str, body=None, timeout: float = 30.0):
    req = urllib.request.Request(
        f"http://{host}:18130{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {_token()}",
                 "Content-Type": "application/json"},
        method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            if r.headers.get("Content-Type", "").startswith("image/"):
                return {"ok": True, "bytes": len(raw),
                        "age": r.headers.get("X-Shot-Age")}
            return json.loads(raw)
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def settled(host: str, wants, seconds: float = 12.0) -> dict:
    deadline = time.time() + seconds
    page = {}
    while time.time() < deadline:
        page = call(host, "/stage/panel-text")
        if wants(page.get("url") or "", page):
            return page
        time.sleep(0.5)
    return page


def score_of(text: str) -> int | None:
    m = re.search(r"score\s*\n?\s*(\d+)", text, re.I)
    return int(m.group(1)) if m else None


def tiles_of(text: str) -> list[int]:
    """The tile numbers the page text carries. 2048 renders each tile's
    number as text, so the visible text is a rough picture of the board."""
    return [int(n) for n in re.findall(r"\b(2|4|8|16|32|64|128|256|512|1024|2048)\b", text)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--skip-amazon", action="store_true")
    a = ap.parse_args()
    host = a.host
    fails = 0

    def step(name, ok, saw=""):
        nonlocal fails
        fails += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name:40} {saw}"[:140])

    # --- 1. keys reach 2048 -------------------------------------------------
    d = call(host, "/tv/show", {"kind": "panel", "size": "half",
                                "at": "center", "url": "https://play2048.co"})
    step("2048 opens on the stage", d.get("kind") == "panel",
         (d.get("payload") or {}).get("src", ""))
    page = settled(host, lambda u, p: "2048" in u and p.get("text", ""), 15)
    text0 = page.get("text", "")
    before = tiles_of(text0)
    step("the board has tiles in its text", len(before) >= 2, f"tiles {before}")

    moved = False
    for i, k in enumerate(["ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp"] * 3):
        r = call(host, "/stage/key", {"keys": k, "quick": True})
        if not r.get("ok"):
            step(f"key {k}", False, r.get("why", ""))
            break
        time.sleep(0.25)
        page = call(host, "/stage/panel-text") if i % 4 == 3 else page
        # a fresh read, because quick keys do not wait for one
        call(host, "/stage/find", {"text": "new game"})
        page = call(host, "/stage/panel-text")
        after = tiles_of(page.get("text", ""))
        if after != before:
            moved = True
            step("a native key press moved a tile", True,
                 f"{before} -> {after} after {i + 1} press(es)")
            break
    if not moved:
        step("a native key press moved a tile", False, "tiles never changed")

    # --- 2. click at a point lands ---------------------------------------
    # A Wikipedia link, aimed at by its own box from the walker. Landing on
    # the link's target is the proof; a click that only reports its label
    # would be reporting the request.
    call(host, "/tv/show", {"kind": "panel", "size": "half", "at": "center",
                            "url": "https://en.wikipedia.org/wiki/Lima"})
    page = settled(host, lambda u, p: "wiki/Lima" in u and len(p.get("text", "")) > 500, 15)
    time.sleep(1.0)
    full = call(host, "/stage/panel-text?full=1")
    link = next((e for e in full.get("elements", [])
                 if e.get("kind") == "link" and e.get("onscreen") and e.get("box")
                 and e["box"]["y"] > 0.15 and e.get("href", "").startswith("https://en.wikipedia.org/wiki/")),
                None)
    if link:
        b = link["box"]
        fx, fy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        peek = call(host, "/stage/peek", {"x": fx, "y": fy})
        step("peek at the walker's box sees the link",
             (peek.get("label") or "")[:20] == link["label"][:20],
             f"({fx:.2f},{fy:.2f}) -> {peek.get('label')!r}")
        r = call(host, "/stage/click-at", {"x": fx, "y": fy})
        step("click at the point followed the link",
             r.get("ok") and (r.get("landed") or "").rstrip("/") not in
             ("", "https://en.wikipedia.org/wiki/Lima"),
             f"landed {r.get('landed')!r}")
    else:
        step("click at a point", False, "no onscreen article link with a box")
    call(host, "/tv/show", {"kind": "panel", "size": "half", "at": "center",
                            "url": "https://play2048.co"})
    settled(host, lambda u, p: "2048" in u and p.get("text", ""), 15)

    # --- 3. a photograph ---------------------------------------------------
    t0 = time.time()
    r = call(host, "/stage/shot", {"width": 1280})
    took = int((time.time() - t0) * 1000)
    step("a photo comes back", bool(r.get("ok")),
         f"{r.get('w')}x{r.get('h')} {r.get('kb')}KB, app {r.get('ms')}ms, "
         f"round trip {took}ms" if r.get("ok") else r.get("why", ""))
    step("under 150KB and 400ms", r.get("ok") and r.get("kb", 999) < 150
         and took < 400, "")
    g = call(host, "/stage/panel-shot")
    step("GET /stage/panel-shot serves it", g.get("ok") and g.get("bytes", 0) > 1000,
         f"{g.get('bytes')} bytes")

    # --- 4. Amazon ---------------------------------------------------------
    if not a.skip_amazon:
        d = call(host, "/tv/show", {"kind": "panel", "size": "half", "at": "center",
                                    "url": "https://www.amazon.com"})
        page = settled(host, lambda u, p: "amazon" in u and len(p.get("text", "")) > 200, 20)
        text = page.get("text", "").lower()
        # Whole phrases. "robot" alone flagged a Roborock vacuum on sale.
        bad = [w for w in ("unsupported browser", "browser is not supported",
                           "captcha", "enter the characters", "not a robot",
                           "automated access") if w in text]
        step("Amazon renders in the panel", bool(page.get("text")) and not bad,
             f"title {page.get('title')!r}; flags {bad}")
        signed = "hello, sign in" not in text and "sign in" not in text[:600]
        step("Amazon shows a signed-in account", signed,
             "signed in" if signed else "shows Sign in: log in by hand once")
        r = call(host, "/stage/shot", {"width": 1280})
        step("Amazon photo", bool(r.get("ok")), f"{r.get('kb')}KB")

    call(host, "/stage/close", {})
    print(f"\n{fails} failure(s)")
    return fails


if __name__ == "__main__":
    sys.exit(main())
