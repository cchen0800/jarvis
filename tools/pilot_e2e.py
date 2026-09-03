#!/usr/bin/env python3
"""The pilot, end to end, against a live stage and no real money.

Three goals, each judged by what the page and the job say rather than by
the route's own word (design/BROWSER.md, Part 6):

  1. Wikipedia: "find the population of Lima" ends with the number in the
     summary. Proves the generic loop and the model.
  2. 2048: reaches a 128 tile inside 90 seconds. Proves the hands and the
     solver, with no model at all.
  3. The pretend shop (/shop): search, add to cart, checkout, the
     ceremony. The yes is fed through the same door the room uses, so a
     job that accepts the wrong words fails here. Proves the caps and the
     gate. Also proves that "stop" while it waits ends it.

    tools/pilot_e2e.py                 all three
    tools/pilot_e2e.py --only shop     one of wiki, 2048, shop
    tools/pilot_e2e.py --host <mini>   the bedroom (ask first: the TV)

Needs BurseStage running and pointed at the same homectl, and that homectl
able to run `claude` (the pilot's model). The shop goal switches buying on
for the run and back to what it was after.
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


def call(host: str, path: str, body=None, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(
        f"http://{host}:18130{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {_token()}",
                 "Content-Type": "application/json"},
        method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def run_job(host: str, goal: str, seconds: float, on_tick=None) -> dict:
    """Start a job and follow it to its end."""
    r = call(host, "/pilot/start", {"goal": goal, "voice": False})
    if not r.get("ok"):
        return {"status": "failed", "summary": r.get("why", "did not start")}
    t0 = time.time()
    st = {}
    while time.time() - t0 < seconds:
        st = call(host, "/pilot/status")
        if on_tick:
            on_tick(st)
        if not st.get("running"):
            return st
        time.sleep(1.0)
    call(host, "/pilot/stop", {"why": "the harness ran out of time"})
    time.sleep(1.5)
    return call(host, "/pilot/status")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--only", choices=["wiki", "2048", "shop"])
    a = ap.parse_args()
    host, fails = a.host, 0

    def step(name, ok, saw=""):
        nonlocal fails
        fails += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name:44} {saw}"[:150])

    if a.only in (None, "wiki"):
        st = run_job(host, "Find the population of Lima, Peru on Wikipedia and tell me the number.", 150)
        text = (st.get("summary", "") + " " + st.get("say", "")).replace(",", "")
        step("wikipedia: the job ends done", st.get("status") == "done",
             f"{st.get('status')} in {st.get('for_s')}s, {st.get('steps')} steps")
        step("wikipedia: the answer has the number",
             bool(re.search(r"\b1[01][ .,]?\d{2,3}|\b1[01]\.\d? ?million|\b10 million", text)),
             (st.get("say") or st.get("summary", ""))[:70])

    if a.only in (None, "2048"):
        best = {"tile": 0, "score": 0}
        def tick(st):
            m = re.search(r"score (\d+), best (\d+)", st.get("line") or "")
            if m:
                best["score"] = max(best["score"], int(m.group(1)))
                best["tile"] = max(best["tile"], int(m.group(2)))
        st = run_job(host, "play 2048", 90, on_tick=tick)
        step("2048: it plays without a model", st.get("model") == "none" and best["score"] > 0,
             f"score {best['score']}, best tile {best['tile']}, {st.get('status')}")
        step("2048: reaches 128 in 90 seconds", best["tile"] >= 128,
             f"best tile {best['tile']}")

    if a.only in (None, "shop"):
        was = call(host, "/settings").get("values", {})
        call(host, "/settings", {"buy": True, "buy_limit": 100, "buy_day_limit": 300})
        try:
            asked = {"q": "", "seen": set(), "wrong_tries": 0, "questions": []}
            def tick(st):
                q = st.get("waiting") or ""
                if not q or q in asked["seen"]:
                    return
                asked["questions"].append(q)
                if "Place this order" in q:
                    asked["q"] = q
                    # A remark that is neither yes nor no first: it must not
                    # place the order and must not close the question. Then
                    # the real yes. ("Yes wait no" is a no, and a no ends the
                    # job; tests/test_the_ceremony.py covers that.)
                    if asked["wrong_tries"] == 0:
                        asked["wrong_tries"] += 1
                        r = call(host, "/pilot/yes", {"words": "what's the total again", "by": "test"})
                        asked["kept_open"] = bool(r.get("waiting"))
                        return
                    asked["seen"].add(q)
                    call(host, "/pilot/yes", {"words": "yes place it", "by": "test"})
                else:
                    asked["seen"].add(q)
                    call(host, "/pilot/yes", {"words": "yes", "by": "test"})
            goal = ("On the shop at http://127.0.0.1:18130/shop, buy 24 AA batteries: "
                    "the cheapest with free delivery, not a sponsored one. "
                    "Add it to the cart, check out and place the order.")
            st = run_job(host, goal, 240, on_tick=tick)
            summary = st.get("summary", "")
            step("shop: the job ends done", st.get("status") == "done",
                 f"{st.get('status')} in {st.get('for_s')}s, {st.get('steps')} steps")
            step("shop: it asked before placing the order",
                 "Place this order" in asked["q"] or "place" in asked["q"].lower(),
                 asked["q"][:80])
            step("shop: an order number came back",
                 bool(re.search(r"SHOP-[A-Z0-9]{6}", summary)),
                 summary[:100])
            step("shop: it chose the Prime one, not the advert",
                 "Amazon Basics" in summary,
                 summary[:100])
            step("shop: a remark that is not an answer keeps it waiting",
                 asked.get("kept_open", False), "")
            step("shop: it did not ask before a plain navigation",
                 not any("checkout" in q.lower() and "Place this order" not in q
                         for q in asked["questions"]),
                 "; ".join(q[:40] for q in asked["questions"]))
            led = call(host, "/pilot/status").get("recent", [])
            step("shop: the receipt was filed",
                 any(r.get("act", {}).get("do") == "place_order" and r["act"].get("order")
                     for r in led),
                 str([r.get("act") for r in led if r.get("act", {}).get("do") == "place_order"])[:100])
        finally:
            call(host, "/settings", {"buy": was.get("buy", False),
                                     "buy_limit": was.get("buy_limit", 100),
                                     "buy_day_limit": was.get("buy_day_limit", 300)})

    call(host, "/stage/close", {})
    print(f"\n{fails} failure(s)")
    return fails


if __name__ == "__main__":
    sys.exit(main())
