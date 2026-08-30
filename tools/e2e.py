#!/usr/bin/env python3
"""Talk to Burse the way Chris does, and check what actually happened.

The middle that was missing. `qa.py` proves components against a simulator and
never speaks; `QA.md` proves the real room and needs Chris in the bedroom with
a stopwatch. Between them sat everything that only breaks when the pieces are
connected, and every one of those was found this month by Chris noticing.

Each scenario is spoken through `tools/mouth.py`, which joins the room as an
ordinary client, so nothing below the microphone is faked: the wake model, the
transcriber, the router, the agent and the voice coming back are all the real
ones. What a scenario asserts is what Chris could have observed himself.

    tools/e2e.py                       every scenario, against 127.0.0.1
    tools/e2e.py --host mac-chen-de-marco-mini
    tools/e2e.py --only lights         scenarios whose name contains "lights"
    tools/e2e.py --only wake,clock     both, in file order, to reproduce a pair
    tools/e2e.py --json                machine readable, for a fixing loop

Exit code is the number of failures, so a loop can branch on it.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mouth import Mouth, room_tone, silence, synthesize   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _token() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("HOMECTL_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"')
    return os.environ.get("HOMECTL_TOKEN", "")


def _post(host: str, path: str, body: dict) -> dict:
    req = urllib.request.Request(
        f"http://{host}:18130{path}", data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {_token()}",
                 "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _get(host: str, path: str) -> dict:
    req = urllib.request.Request(f"http://{host}:18130{path}",
                                 headers={"Authorization": f"Bearer {_token()}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


# Each scenario is one thing Chris says and what he should be able to observe.
#
# Written as what he would notice, not as internals. "he answered in under
# fifteen seconds" is a promise to a person; "the router chose the fast path"
# is a promise to a developer, and the second one can hold while the first one
# fails.
SCENARIOS: list[dict] = [
    {
        "name": "wake: he hears his name",
        "say": "hey jarvis",
        "woke": True,
        "wake_under": 3.0,
    },
    {
        "name": "clock: the fast path stays fast",
        "say": "hey jarvis, what time is it",
        "woke": True,
        "heard_has": ["time"],
        "answer_under": 12.0,
    },
    {
        "name": "lights: he says what the room is doing",
        "say": "hey jarvis, are any lights on",
        "woke": True,
        "heard_has": ["light"],
        "answer_under": 20.0,
    },
    {
        "name": "style: no em dashes out loud",
        "say": "hey jarvis, tell me about my day in two sentences",
        "woke": True,
        # The house rule, enforced at every boundary homectl owns. A spoken
        # answer is the one place a stray dash is inaudible and still wrong,
        # because the same string reaches Telegram.
        "answer_lacks": ["—", "–"],
        "answer_under": 30.0,
    },
    {
        "name": "stage: a page lands where he can see it",
        "say": "hey jarvis, put wikipedia on the stage",
        "woke": True,
        "answer_under": 30.0,
        "then": {"path": "/stage/panel-text", "has": "wikipedia"},
    },
    {
        # Asked to close it, Burse called `page_close`, an action that does
        # not exist, and the page stayed on the screen.
        "name": "close: he can put the page away",
        "say": "hey jarvis, close that page",
        "woke": True,
        "answer_under": 25.0,
        "setup": {"kind": "panel", "size": "half", "at": "center",
                  "url": "https://en.wikipedia.org/wiki/Mango"},
        # Home is the room's own ambient screen, whichever one it picks: a
        # deck, the dashboard, the clock in quiet hours. What matters is that
        # the page is not there any more.
        "then": {"path": "/tv/state", "lacks": "wikipedia"},
    },
    {
        # He put a page up, Chris said the name to ask about it, and the wake
        # word replaced the screen with Home. "I chose it to pick a video out
        # of a YouTube screen and the whole thing just exited."
        "name": "keeps: saying his name does not destroy the page",
        "say": "hey jarvis, what is on the screen",
        "woke": True,
        "answer_under": 25.0,
        "then": {"path": "/stage/panel-text", "has": "wikipedia"},
        "setup": {"kind": "panel", "size": "half", "at": "center",
                  "url": "https://en.wikipedia.org/wiki/Mango"},
    },
    {
        # Directions and places are the two he asked for by name. What is
        # being checked is that the results are ON THE SCREEN, not read out:
        # google_search would answer this perfectly and show him nothing.
        "name": "look up: he shows the results while he thinks",
        "say": "hey jarvis, where can I get a happy hour around here",
        "woke": True,
        "answer_under": 35.0,
        "then": {"path": "/stage/panel-text", "has": "happy hour"},
    },
    {
        # The panel journey is covered free and in full by tools/panel_e2e.py.
        # This one only proves the sentence reaches it: that Burse picks the
        # visible panel rather than the headless browser, which is a choice
        # he has got wrong before and which is invisible from the room.
        "name": "youtube: a video lands where he can see it",
        "say": "hey jarvis, put a lofi hip hop video on the stage",
        "woke": True,
        "answer_under": 30.0,
        "then": {"path": "/stage/panel-text", "has": "youtube"},
    },
    {
        # The complaint, verbatim: "I've been yelling his name giving him
        # commands and he is not detecting me." He was. He hung up between
        # the greeting and the command, because the idle clock counted the
        # model's transcripts and those land when a sentence ENDS.
        "name": "pause: he waits while Chris gets to the point",
        "say": "hey jarvis",
        # Long on purpose, and with nothing in the room to change. The model
        # reports what it heard when the sentence ends, so the length is the
        # test: the old clock had already hung up by the full stop.
        "then_say": "tell me what time it is and then tell me what the "
                    "bedroom lights are doing right now",
        # Three seconds. He answers the greeting now, which resets the
        # clock, so the pause only has to outlast a real person's beat. A
        # longer one starts testing the synthetic voice instead: the wake
        # word opens the gate for twelve seconds and this journey has to
        # finish inside it.
        "pause": 3.0,
        "woke": True,
        "heard_has": ["time"],
        "answer_under": 45.0,
    },
    {
        # "Search YouTube for otters" put a Google image search on the screen.
        # The model had written the address itself, and an address written by
        # a model is indistinguishable from any other, so nothing downstream
        # could catch it. It cannot write one any more; what this proves is
        # that it reaches for the tool that names the site.
        #
        # Choosing WHICH result is covered free and deterministically by
        # tools/panel_e2e.py, against the live page. Asking for it out loud
        # here would test whether YouTube happens to be showing a jazz video.
        "name": "search: he searches the site Chris named",
        "say": "hey jarvis, search youtube for lofi hip hop radio",
        "woke": True,
        "answer_under": 30.0,
        "then": {"path": "/stage/panel-text", "has": "youtube.com/results"},
    },
    {
        "name": "silence: room noise is not a question",
        "say": "so anyway I told him it was fine",
        "woke": False,          # his name was never said
    },
]


def _listen_for(sc: dict, ceiling: float) -> float:
    """How long to hold the line open for this scenario.

    A scenario that says nothing about an answer does not need to wait for
    one, and waiting anyway turns a two second check into a thirty five second
    one. Its own limit is the honest budget; without a limit, wait long enough
    to notice a wake that should not have happened and no longer.
    """
    if sc.get("answer_under"):
        return min(ceiling, sc["answer_under"] + 6.0)
    if sc.get("answer_has") or sc.get("answer_lacks") or sc.get("then"):
        return ceiling
    return min(ceiling, 8.0)


async def run_one(host: str, sc: dict, wait: float) -> dict:
    # Some scenarios are about what happens to something already on screen,
    # so the screen has to be in that state before he is spoken to.
    if sc.get("setup"):
        _post(host, "/tv/show", sc["setup"])
        await asyncio.sleep(4)
    pcm = silence(0.3) + synthesize(sc["say"]) + silence(1.4)
    # A second thing, after a pause, without saying the name again. This is
    # how a person actually talks: a greeting, a beat while they think, then
    # the request. The session has to still be there when they get to it.
    if sc.get("then_say"):
        # The pause is room tone, not zeros. Chris thinking is not an empty
        # room, and telling those two apart is the thing under test.
        pcm += room_tone(sc.get("pause", 4.0)) + synthesize(sc["then_say"]) \
             + silence(1.4)
    started = time.perf_counter()
    out = await Mouth(host, device="qa-e2e").say(pcm,
                                                 listen_for=_listen_for(sc, wait))
    fails: list[str] = []

    if "woke" in sc and out["woke"] != sc["woke"]:
        fails.append(f"woke={out['woke']}, wanted {sc['woke']}")
    if sc.get("wake_under") and out["wake_s"] and out["wake_s"] > sc["wake_under"]:
        fails.append(f"woke after {out['wake_s']}s, limit {sc['wake_under']}s")

    heard = (out["heard"] or "").lower()
    for want in sc.get("heard_has", []):
        if want.lower() not in heard:
            fails.append(f"heard {out['heard']!r}, missing {want!r}")

    answer = out["answer"] or ""
    for want in sc.get("answer_has", []):
        if want.lower() not in answer.lower():
            fails.append(f"answer missing {want!r}")
    for bad in sc.get("answer_lacks", []):
        if bad in answer:
            fails.append(f"answer contains {bad!r}")
    if sc.get("answer_under"):
        if out["answer_s"] is None:
            fails.append("no answer at all")
        elif out["answer_s"] > sc["answer_under"]:
            fails.append(f"answered after {out['answer_s']}s, "
                         f"limit {sc['answer_under']}s")

    # What the room looks like afterwards, read back rather than assumed. A
    # spoken confirmation is not evidence the thing moved; this house has been
    # told "done" about work that never happened.
    if sc.get("then"):
        # Given a few seconds. The panel's text is a cache the appliance
        # pushes after it has read the page, so sampling it once the instant
        # the answer lands reads whatever was there before the navigation.
        want = (sc["then"].get("has") or "").lower()
        unwanted = (sc["then"].get("lacks") or "").lower()
        blob, err = "", None
        for _ in range(16):
            try:
                blob = json.dumps(_get(host, sc["then"]["path"])).lower()
                err = None
                if (not want or want in blob) and (not unwanted
                                                   or unwanted not in blob):
                    break
            except Exception as e:
                err = e
            time.sleep(0.5)
        if err is not None:
            fails.append(f"{sc['then']['path']} unreadable: {err}")
        elif want and want not in blob:
            fails.append(f"{sc['then']['path']} does not mention "
                         f"{sc['then']['has']!r}")
        elif unwanted and unwanted in blob:
            fails.append(f"{sc['then']['path']} still mentions "
                         f"{sc['then']['lacks']!r}")

    return {"name": sc["name"], "said": sc["say"], "ok": not fails,
            "fails": fails, "took_s": round(time.perf_counter() - started, 1),
            "heard": out["heard"], "answer": answer,
            "wake_s": out["wake_s"], "answer_s": out["answer_s"]}


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--only", default="",
                    help="scenario names to run, comma separated substrings. "
                         "Order follows the file, so a pair reproduces the "
                         "sequence it fails in.")
    ap.add_argument("--wait", type=float, default=35.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    # Several scenarios only fail in company: the bug is what the previous
    # conversation left behind, not the sentence itself. Selecting a pair has
    # to stay possible, or every such bug has to be chased through a full run.
    wanted = [w.strip().lower() for w in args.only.split(",") if w.strip()]
    picked = [s for s in SCENARIOS
              if not wanted or any(w in s["name"].lower() for w in wanted)]
    if not picked:
        print(f"no scenario matches {args.only!r}", file=sys.stderr)
        return 1

    results = []
    for sc in picked:
        if not args.json:
            print(f"\n• {sc['name']}\n  saying: {sc['say']}")
        row = await run_one(args.host, sc, args.wait)
        results.append(row)
        if not args.json:
            print(f"  heard : {row['heard']!r}")
            print(f"  answer: {row['answer'][:90]!r}")
            print("  " + ("PASS" if row["ok"] else "FAIL: " + "; ".join(row["fails"]))
                  + f"  ({row['took_s']}s)")

    bad = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"host": args.host, "failed": len(bad),
                          "results": results}, indent=2))
    else:
        print(f"\n{len(results) - len(bad)}/{len(results)} passed")
        for r in bad:
            print(f"  FAIL {r['name']}: {'; '.join(r['fails'])}")
    return len(bad)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
