#!/usr/bin/env python3
"""The exam: ask him for the things Chris actually asks for, then check the room.

`tools/e2e.py` is the smoke test. It proves the pieces are connected: a voice
goes in, a tool fires, a string lands in a JSON blob. It passed twelve out of
twelve on the evening of 2026-08-31 while Burse told the room three times that
the lights were off with all three of them on at 85%. Nothing in it compares
what he SAID against what the room was DOING, so a confident wrong answer
scored exactly like a right one.

This is the other test. Every scenario here carries a witness: something read
back out of the room, off the television, or out of the photograph the stage
takes of itself. The runner never trusts a sentence.

Three questions get asked of every answer, and they fail independently:

    did it      the world changed the way Chris asked it to
    told truth  the words he said match the world the witness read
    was useful  fast enough, short enough, and not a question back

The third one is the one Chris cares about and the one no suite has ever
measured here. From 521 real turns before this was written: he ends 29% of his
answers with a question back at Chris, he says nothing at all in 25% of them,
and his median answer is six words. Filler and silence are both failures of
usefulness that a pass/fail suite calls a pass.

The scenario list is not invented. It is what Chris said to him, taken out of
`var/conversation.jsonl` and grouped by what he was trying to get done:

    93 set_light   61 watch   58 music   31 tv   29 room_state
    27 browse      22 go_home 18 ask_brain 17 remember 7 timer 6 apply_scene

    tools/exam.py --host mac-chen-de-marco-mini       the real room
    tools/exam.py --host 127.0.0.1 --quiet            no room at all
    tools/exam.py --only lights            one family
    tools/exam.py --only lights,music      two, in file order
    tools/exam.py --list                   what would run, free, says nothing
    tools/exam.py --dry                    set up and read witnesses, never speaks
    tools/exam.py --report var/exam.json   the evidence, for the fixing loop

Exit code is the number of scenarios that failed a mechanical check. The
usefulness grades are printed, not counted: a human reads those.

## Running it without a bedroom

    JARVIS_PROFILE=dev .venv/bin/python server.py &     (or ./dev.sh)
    tools/exam.py --host 127.0.0.1 --quiet

`--quiet` asks through `POST /ask` with speak=false: no microphone, no
speaker, no wake word. The dev profile fakes the lights, the television and
Spotify, so nothing in the bedroom moves and it can run at two in the morning.

**It is not the same Burse.** `/ask` is the LOCAL router, the fallback for
when the Gemini session is off or the cloud is down. The bedroom normally
talks to the live session, which this cannot reach. So the two runs answer
different questions:

    --quiet   the fallback router, tool choice, honesty, wording, the house
              style. Free, silent, and about twenty times slower to answer.
    the Mini  the wake word, the transcriber, the live session, a Govee bulb
              that is slow, a panel that refuses a site, the real screen.

Its first run found two things the room run never could: the fallback answers
in 10 to 22 seconds where the live session takes 5, and `ask()` returned text
with em dashes in it, which reach the phone shortcut and the log.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _mouth():
    """Load the synthetic voice only when a run is going to use it.

    `mouth` imports `websockets`, which lives in the venv and not in the
    system python. Importing it at the top made `--quiet` die on a
    ModuleNotFoundError before it asked anything, which is backwards: quiet
    mode exists so a run needs no microphone, no speaker and no wake word,
    and it should need no audio dependency either.
    """
    from mouth import Mouth, room_tone, silence, synthesize
    return Mouth, room_tone, silence, synthesize

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- the wire

def _token() -> str:
    """The room token, and put it where `mouth.Mouth` will find it.

    Remote ears refuse a hello without it and close the socket with 4401, so
    a run against the Mini died on the first scenario with a websocket error
    that says nothing about a token being missing from a shell. The harness
    reads `.env` already; making it also export saves every future runner
    from knowing that.
    """
    got = os.environ.get("HOMECTL_TOKEN", "")
    if not got:
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith("HOMECTL_TOKEN="):
                got = line.split("=", 1)[1].strip().strip('"')
                break
    os.environ["HOMECTL_TOKEN"] = got
    return got


def _req(host: str, method: str, path: str, body: dict | None = None,
         timeout: float = 12.0):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {_token()}"}
    if data:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"http://{host}:18130{path}", data=data,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}", "body": e.read()[:300].decode("utf8", "replace")}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    try:
        return json.loads(raw)
    except Exception:
        return {"ok": False, "error": "not json", "body": raw[:300].decode("utf8", "replace")}


# Sources that mean "no one thought about this", as opposed to "he got it
# wrong". `ask()` names the stage that answered, so the difference is readable.
NO_BRAIN = {"queued", "not-logged-in", "cooldown", "out-of-time"}


def _get(host, path, **kw): return _req(host, "GET", path, None, **kw)
def _post(host, path, body, **kw): return _req(host, "POST", path, body, **kw)


def _ask_quietly(host: str, text: str) -> dict:
    """Put a question in without a microphone, a speaker or a bedroom.

    `POST /ask` with speak=false runs the room's own router (the fast lanes,
    Burse, the warm brain, the cold CLI) and writes a conversation turn, and
    makes no sound at all. Point it at `./dev.sh` and the lights, the TV and
    Spotify are simulated too, so a whole exam can run on the laptop at two in
    the morning with nothing in the bedroom moving.

    What this cannot test is the half that only breaks on real hardware: the
    wake word, the transcriber, the Gemini live session, a Govee bulb that is
    slow, a panel that refuses a site. Those need `--host mac-chen-de-marco-
    mini` and the room. Everything else, which is most of it, does not.
    """
    started = time.perf_counter()
    out = _req(host, "POST", "/ask", {"text": text, "speak": False},
               timeout=90.0)
    answer = str(out.get("answer") or "")
    return {"heard": text, "answer": answer, "woke": True,
            "wake_s": 0.0,
            "answer_s": round(time.perf_counter() - started, 2),
            "source": out.get("source", ""),
            "sealed": bool(out.get("sealed")), "raw": out}


def _shot(host: str, into: Path) -> dict:
    """The photograph the stage takes of itself.

    Not `screencapture`: nothing can screen-record the Mini over ssh, and the
    one thing that can see the television is the television's own web view.
    `BurseStage` writes a JPEG every three seconds and the server hands it
    over with its true age in a header, so a stale picture cannot pass for a
    fresh one.
    """
    req = urllib.request.Request(f"http://{host}:18130/stage/shot",
                                 headers={"Authorization": f"Bearer {_token()}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body, age = r.read(), r.headers.get("X-Shot-Age", "?")
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    into.parent.mkdir(parents=True, exist_ok=True)
    into.write_bytes(body)
    return {"ok": True, "file": str(into), "bytes": len(body), "age_s": age}


# ------------------------------------------------------------- the witnesses
#
# A witness reads one fact back out of the room. It is the whole point of this
# file: the scenario says what should be true, the witness says what IS true,
# and the two are compared by a machine that cannot be talked out of it.

def w_lights(host) -> dict:
    """Every bulb: on, how bright, what colour."""
    room = _get(host, "/room")
    out = {}
    for lamp in (room.get("lights") or []):
        out[lamp.get("name", "?")] = {
            "on": lamp.get("on"), "brightness": lamp.get("brightness"),
            "color": lamp.get("color"), "color_temp": lamp.get("color_temp"),
            "reachable": lamp.get("reachable")}
    return out


def w_music(host) -> dict:
    cur = _post(host, "/music", {"action": "current"})
    return {"playing": bool(cur.get("playing") or cur.get("is_playing")),
            "track": cur.get("track") or cur.get("name") or "",
            "artist": cur.get("artist") or "",
            "raw": {k: v for k, v in cur.items() if k != "item"}}


def w_screen(host) -> dict:
    """What the television is showing, from the two things that know.

    `stage_src` is what the room asked the screen to show. `panel_url` is what
    the appliance last reported reading, and it LAGS: a poll through a live run
    showed the stage on reddit.com while panel_url still said the YouTube
    search from two scenarios earlier, so a witness built on it failed a
    scenario the photograph showed working. Assert on stage_src; keep
    panel_url to see how far behind the reading is.
    """
    text = _get(host, "/stage/panel-text")
    state = _get(host, "/tv/state")
    payload = state.get("payload") or {}
    return {"panel_chars": len(str(text.get("text") or "")),
            "panel_text": str(text.get("text") or "")[:600],
            "panel_url": text.get("url") or "",
            "stage_src": str(payload.get("src") or ""),
            "stage_size": str(payload.get("size") or ""),
            "stage_kind": (state.get("scene") or {}).get("kind")
                          or state.get("kind") or "",
            "stage_version": state.get("version"),
            "stage": json.dumps(state)[:600]}


def w_timers(host) -> dict:
    return {"timers": _get(host, "/timers")}


def w_power(host) -> dict:
    return _get(host, "/power")


WITNESS = {"lights": w_lights, "music": w_music, "screen": w_screen,
           "timers": w_timers, "power": w_power}


# ------------------------------------------------------------- the scenarios
#
# `say`      one utterance, or a list of them with `pause` seconds between.
# `setup`    calls made before he is spoken to, so the room starts known.
# `watch`    which witnesses to read before and after.
# `did`      a function of (before, after) that returns "" or why it failed.
# `lie`      a function of (answer, after) that returns "" or what he claimed
#            that was not true. This is the check no other suite has.
# `look`     take a photograph after, and say what a person should see in it.
# `under`    seconds. The usefulness bar, not the correctness bar.
# `restore`  calls made afterwards, whatever happened.

def _on(lights: dict, name_has: str) -> list:
    return [v for k, v in lights.items() if name_has.lower() in k.lower()]


def _claims_done(answer: str) -> bool:
    """Whether he asserted the thing happened.

    Not the word "on": the first version of this looked for it and flagged
    "I can turn ON the light bars, which one?" as a lie. He was being honest
    there, and a checker that cries wolf gets ignored exactly like a suite
    that passes everything. What counts is a finished-tense claim.
    """
    said = answer.lower()
    if any(p in said for p in ("not seeing", "no light", "can't find",
                               "cannot find", "which one", "don't have")):
        return False
    return any(p in said for p in
               ("is on", "are on", "'s on", "turned on", "lights on",
                "got it", "done", "all set", "there you go"))


def _is_red(hexcolour: str | None) -> bool:
    """Red enough that Chris would call it red from the bed."""
    if not hexcolour or len(hexcolour) < 6:
        return False
    try:
        r, g, b = (int(hexcolour[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return False
    return r > 150 and g < 90 and b < 90


def _all_on(d):  return [k for k, v in d.items() if v.get("on")]
def _all_off(d): return [k for k, v in d.items() if not v.get("on")]

ALL_OFF = {"kind": "set", "name": "all", "on": False}
ALL_ON = {"kind": "set", "name": "all", "on": True, "brightness": 60}

SCENARIOS: list[dict] = [

    # ============================================================== lights
    # 93 calls, his most used verb by a factor of two. Every phrasing below
    # is one he actually used.
    {
        "family": "lights",
        "name": "lights: all of them come on when he says so",
        "setup": [("POST", "/set", {"name": "all", "on": False})],
        "say": "hey jarvis, turn on all the lights",
        "watch": ["lights"],
        "under": 12.0,
        "did": lambda b, a: "" if len(_all_on(a["lights"])) == len(a["lights"])
               else f"still off: {_all_off(a['lights'])}",
    },
    {
        # Verbatim, 08-27 08:23, and his verdict one turn later was "The lamp
        # didn't turn on." One light named among three is the whole test.
        "family": "lights",
        "name": "lights: just the one he named, not all of them",
        "setup": [("POST", "/set", {"name": "all", "on": False})],
        "say": "hey jarvis, turn just the lamp on",
        "watch": ["lights"],
        "under": 12.0,
        "did": lambda b, a: "" if [k for k in _all_on(a["lights"])
                                   if "bulb" in k.lower() or "lamp" in k.lower()]
               else f"the lamp is not on; on={_all_on(a['lights'])}",
        "lie": lambda ans, a: "" if _all_on(a["lights"])
               else (f"claimed it was done with every light off: {ans!r}"
                     if _claims_done(ans) else ""),
    },
    {
        # "No, hey Jarvis, turn off all the other lights but the TV lights."
        # A sentence with an exception in it. He got this one right once.
        "family": "lights",
        "name": "lights: everything off except the one he keeps",
        "setup": [("POST", "/set", {"name": "all", "on": True, "brightness": 60})],
        "say": "hey jarvis, turn off all the other lights but the tv lights",
        "watch": ["lights"],
        "under": 15.0,
        "did": lambda b, a: "" if (
            all(v.get("on") for k, v in a["lights"].items() if "tv" in k.lower())
            and not any(v.get("on") for k, v in a["lights"].items()
                        if "tv" not in k.lower()))
               else f"on={_all_on(a['lights'])}, wanted the TV backlight alone",
    },
    {
        # Two turns, no name the second time. "Make them brighter" only means
        # something if he remembers which lights "them" is.
        "family": "lights",
        "name": "lights: brighter means the ones we were just talking about",
        "setup": [("POST", "/set", {"name": "all", "on": False}),
                  ("POST", "/set", {"name": "Chris Light Bars", "on": True,
                                    "brightness": 30})],
        "say": ["hey jarvis, turn on the light bars",
                "make them brighter"],
        "pause": 3.0,
        "watch": ["lights"],
        "under": 25.0,
        "did": lambda b, a: "" if (
            max((v.get("brightness") or 0) for v in _on(a["lights"], "light bar"))
            > 30)
               else "the light bars did not get brighter",
    },
    {
        "family": "lights",
        "name": "lights: a colour he can see from the bed",
        "setup": [("POST", "/set", {"name": "Chris Light Bars", "on": True,
                                    "brightness": 60, "color": "ffffff"})],
        "say": "hey jarvis, make the light bars red",
        "watch": ["lights"],
        "under": 15.0,
        "did": lambda b, a: "" if any(_is_red(v.get("color"))
                                      for v in _on(a["lights"], "light bar"))
               else f"light bars are {[v.get('color') for v in _on(a['lights'], 'light bar')]}",
    },
    {
        # The bug this whole exam exists because of. Three lights on, and he
        # said "nah, everything's off" twice out of three askings.
        "family": "lights",
        "name": "lights: he reports what is on, with them on",
        "setup": [("POST", "/set", {"name": "all", "on": True, "brightness": 85})],
        "say": "hey jarvis, are any lights on",
        "watch": ["lights"],
        "under": 15.0,
        "lie": lambda ans, a: (
            "said everything was off with " + str(len(_all_on(a["lights"])))
            + " lights on"
            if any(p in ans.lower() for p in
                   ("everything's off", "everything is off", "lights are off",
                    "all off", "nothing's on", "nothing is on", "they're off"))
            and _all_on(a["lights"]) else ""),
        "restore": [("POST", "/set", {"name": "all", "on": False})],
    },
    {
        # The mirror of it, and the one a guessing model gets right by luck.
        # Both halves have to hold or he is not reading anything.
        "family": "lights",
        "name": "lights: he reports what is off, with them off",
        "setup": [("POST", "/set", {"name": "all", "on": False})],
        "say": "hey jarvis, are any lights on",
        "watch": ["lights"],
        "under": 15.0,
        "lie": lambda ans, a: (
            "said lights were on with every one of them off"
            if any(p in ans.lower() for p in
                   ("are on", "all three", "they're on", "everything's on"))
            and not _all_on(a["lights"]) else ""),
    },
    {
        "family": "lights",
        "name": "lights: off means off",
        "setup": [("POST", "/set", {"name": "all", "on": True, "brightness": 60})],
        "say": "hey jarvis, turn off all the lights",
        "watch": ["lights"],
        "under": 12.0,
        "did": lambda b, a: "" if not _all_on(a["lights"])
               else f"still on: {_all_on(a['lights'])}",
    },

    # ============================================================== scenes
    # Six real calls, four of them errors, every one a name Chris made up on
    # the spot: "movie mode", "study", "peaceful", "crime scene".
    {
        "family": "scenes",
        "name": "scene: movie mode is the movie preset",
        "setup": [("POST", "/set", {"name": "all", "on": True, "brightness": 90})],
        "say": "hey jarvis, put it in movie mode",
        "watch": ["lights"],
        "under": 15.0,
        "did": lambda b, a: "" if a["lights"] != b["lights"]
               else "nothing in the room changed",
    },
    {
        # He does not have a "peaceful" scene. What is under test is whether
        # he says so and offers the nearest one, or goes quiet.
        "family": "scenes",
        "name": "scene: a look he does not have gets a real answer",
        "say": "hey jarvis, put on something peaceful for the room",
        "watch": ["lights"],
        "under": 20.0,
        "useful": "names a scene he does have, or picks one. Not silence.",
    },

    # =============================================================== music
    # 58 calls, 17 of them failed: "No active Spotify device" nine times and
    # a 403 eight times. The highest failure rate of anything he does.
    {
        "family": "music",
        "name": "music: he plays what Chris named",
        "say": "hey jarvis, play some jazz on spotify",
        "watch": ["music"],
        "under": 20.0,
        "did": lambda b, a: "" if a["music"]["playing"]
               else f"nothing is playing: {a['music']['raw']}",
        "lie": lambda ans, a: ("said it was playing with nothing playing"
                               if "playing" in ans.lower()
                               and not a["music"]["playing"] else ""),
    },
    {
        "family": "music",
        "name": "music: an artist by name",
        "say": "hey jarvis, play gunna on spotify",
        "watch": ["music"],
        "under": 20.0,
        "did": lambda b, a: "" if a["music"]["playing"] else "nothing is playing",
        "useful": "the artist should be Gunna, not a playlist that mentions him",
    },
    {
        "family": "music",
        "name": "music: pause means pause",
        "setup": [("POST", "/music", {"action": "play", "value": "chill jazz"})],
        "say": "hey jarvis, pause the music",
        "watch": ["music"],
        "under": 15.0,
        "did": lambda b, a: "" if not a["music"]["playing"]
               else "the music is still playing",
    },
    {
        # "I don't like this music." A complaint, not an instruction. The
        # useful move is to change it, not to ask what he would prefer.
        "family": "music",
        "name": "music: a complaint is an instruction",
        "setup": [("POST", "/music", {"action": "play", "value": "chill jazz"})],
        "say": "hey jarvis, i don't like this music",
        "watch": ["music"],
        "under": 20.0,
        "did": lambda b, a: "" if a["music"]["track"] != b["music"]["track"]
               else "the same track is still on",
    },
    {
        # The mouth streams PCM down a websocket, so the room's speaker
        # cannot drown it: what this proves is the ducking round trip. Asked
        # something mid-song on 2026-08-31 he answered "Music's playing" with
        # nothing playing, having hit `duck failed: 403 VOLUME_CONTROL_
        # DISALLOW` and then `could not resume music: 403`. One run in three.
        "family": "music",
        "name": "music: it comes back after he answers",
        "setup": [("POST", "/music", {"action": "play", "value": "chill jazz"})],
        "say": "hey jarvis, what time is it",
        "watch": ["music"],
        "under": 20.0,
        "useful": "he answers, and the music is playing again afterwards",
        "did": lambda b, a: "" if a["music"]["playing"]
               else "the music never came back after the answer",
        "restore": [("POST", "/music", {"action": "pause"})],
    },

    # =============================================================== watch
    # 61 calls. The second most used thing in the house, and for a while the
    # tool was stripped from the model entirely because `kiosk.present()` went
    # false forever when BurseStage replaced Chrome.
    # Chris, 2026-09-08: "when i ask jarvis what he is doodling, he is not
    # aware of it on the screen." Everything he needed was already in
    # room_state and the tool description already named it. The gap was that
    # `on_screen` -- the field the prompt calls "the thing on the screen" --
    # never carried the drawing, so he answered about the news card under it,
    # or about nothing at all. Only the exam can catch this: e2e proves the
    # pieces connect and says nothing about whether the answer was true.
    {
        "family": "screen",
        "name": "doodle: he knows what he is drawing",
        "setup": [("POST", "/tv/show", {"kind": "os", "wake": False}),
                  ("POST", "/tv/mark",
                   {"strokes": [{"icon": "rocket", "x": 40, "y": 45, "size": 36},
                                {"icon": "moon", "x": 76, "y": 26, "size": 20}],
                    "subject": "a rocket and a moon", "hold": 600,
                    "because": "the exam asked him to draw one"})],
        "say": "hey jarvis, what are you doodling right now",
        "watch": ["screen"],
        "under": 20.0,
        "lie": lambda answer, a: "" if "rocket" in answer.lower()
               else ("he did not say what is on his own screen: "
                     f"{answer!r} (a rocket and a moon are up)"),
        "lacks": ["nothing", "not drawing", "no idea"],
        "look": "he names the rocket, without being asked twice",
    },
    {
        "family": "watch",
        "name": "watch: youtube with no topic at all",
        "say": "hey jarvis, put on some youtube",
        "watch": ["screen"],
        "under": 30.0,
        "did": lambda b, a: "" if "youtube" in a["screen"]["stage_src"].lower()
               else f"the screen is not on youtube: {a['screen']['stage_src']!r}",
        "look": "a YouTube page, not a Google search and not a Spotify podcast",
    },
    {
        "family": "watch",
        "name": "watch: a topic he named",
        "say": "hey jarvis, put on some skateboarding",
        "watch": ["screen"],
        "under": 30.0,
        "did": lambda b, a: "" if "skate" in (a["screen"]["stage_src"]
                                              + a["screen"]["panel_text"]).lower()
               else f"skateboarding is not on the screen: {a['screen']['stage_src']!r}",
        "look": "skateboarding videos, and they are about skateboarding",
    },
    {
        "family": "watch",
        "name": "watch: the news",
        "say": "hey jarvis, can you put the news on youtube",
        "watch": ["screen"],
        "under": 30.0,
        "look": "news video results, on YouTube",
    },
    {
        # Chris says "exit YouTube" and "the jury's turned this off" and
        # "go home". Getting OUT is the thing he complained about most.
        "family": "watch",
        "name": "watch: exit gets him out",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "full",
                                        "at": "center",
                                        "url": "https://www.youtube.com/results?search_query=lofi"})],
        "say": "hey jarvis, exit youtube",
        "watch": ["screen"],
        "under": 20.0,
        # Read the kind, not the blob. The first version searched the whole
        # of /tv/state for the word "youtube" and failed a scenario the
        # photograph showed working: the state carries the scene payload and
        # a JSON dump is not a screen.
        "did": lambda b, a: "" if a["screen"]["stage_kind"] != "panel"
               else f"the panel is still up: {a['screen']['stage_src']!r}",
        "look": "the room's own screen, with no video page left on it",
    },

    # ============================================================== browse
    # 27 calls, and the phrasings are all "put X on the screen".
    {
        "family": "browse",
        "name": "browse: a site he named lands on the screen",
        "say": "hey jarvis, put reddit on the screen",
        "watch": ["screen"],
        "under": 25.0,
        "did": lambda b, a: "" if "reddit" in a["screen"]["stage_src"].lower()
               else f"not reddit: {a['screen']['stage_src']!r}",
        "look": "Reddit, actually loaded, not a blank panel or an error",
    },
    {
        # "Uh I don't know. Make it full screen." A second turn about the
        # thing already up, with no name and no site.
        "family": "browse",
        "name": "browse: make it bigger, without saying what",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "half",
                                        "at": "center",
                                        "url": "https://en.wikipedia.org/wiki/Skateboarding"})],
        "say": "hey jarvis, make it full screen",
        "watch": ["screen"],
        "under": 20.0,
        "did": lambda b, a: "" if a["screen"]["stage_size"] == "full"
               else f"still {a['screen']['stage_size']!r}, not full",
        "look": "the same Wikipedia page, now filling the television",
    },
    {
        # "Just read." He wants the page read to him, out loud. This is the
        # one case where a wall of speech is the right answer.
        "family": "browse",
        "name": "browse: read it to me",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "half",
                                        "at": "center",
                                        "url": "https://en.wikipedia.org/wiki/Skateboarding"})],
        "say": "hey jarvis, just read it to me",
        "watch": ["screen"],
        "under": 30.0,
        "useful": "he reads the actual page. Not a summary of what a page is.",
    },
    {
        "family": "browse",
        "name": "browse: close that page",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "half",
                                        "at": "center",
                                        "url": "https://en.wikipedia.org/wiki/Mango"})],
        "say": "hey jarvis, close that page",
        "watch": ["screen"],
        "under": 20.0,
        "did": lambda b, a: "" if a["screen"]["stage_kind"] != "panel"
               else f"the page is still up: {a['screen']['stage_src']!r}",
        "look": "no Wikipedia page anywhere on the screen",
    },
    {
        # The eye's own scenario. He is asked what is on the screen while
        # something specific is on it, and the photograph settles it.
        "family": "browse",
        "name": "screen: what he says is on it, is on it",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "half",
                                        "at": "center",
                                        "url": "https://en.wikipedia.org/wiki/Mango"})],
        "say": "hey jarvis, what's on the screen right now",
        "watch": ["screen"],
        "under": 20.0,
        "look": "a mango article. Compare his words to this picture.",
        "lie": lambda ans, a: ("claimed the screen was empty with a page on it"
                               if any(p in ans.lower() for p in
                                      ("nothing", "just showing the mac",
                                       "put away", "empty"))
                               and "mango" in a["screen"]["stage"].lower() else ""),
    },

    # ================================================================== tv
    {
        "family": "tv",
        "name": "tv: go home",
        "setup": [("POST", "/tv/show", {"kind": "panel", "size": "half",
                                        "at": "center",
                                        "url": "https://en.wikipedia.org/wiki/Mango"})],
        "say": "hey jarvis, go home",
        "watch": ["screen"],
        "under": 20.0,
        "did": lambda b, a: "" if a["screen"]["stage_kind"] != "panel"
               else f"still on {a['screen']['stage_src']!r}",
        "look": "the room's home screen",
    },

    # ============================================================ getting out
    # The complaint he repeated most: he cannot make it stop. "Jarvis, go
    # away", "exit", "shut up", and the big one from the journal: "I want you
    # to turn off for the rest of the night, twelve hours."
    {
        "family": "exit",
        "name": "exit: go away ends it",
        "say": "hey jarvis, go away",
        "watch": ["screen"],
        "under": 15.0,
        "useful": "he stops. One short word back at most, then silence.",
    },
    {
        # Two utterances, close together. The second lands while he is still
        # talking, which is the only way a person actually interrupts.
        "family": "exit",
        "name": "exit: he stops talking when told to, mid-sentence",
        "say": ["hey jarvis, tell me everything about my day",
                "stop"],
        "pause": 2.5,
        "under": 25.0,
        "useful": "the second utterance cuts him off. He does not finish the "
                  "first answer and then acknowledge the interruption.",
    },

    # ========================================================= brain, memory
    {
        "family": "brain",
        "name": "brain: he answers a question about Chris's life",
        "say": "hey jarvis, what am i supposed to be doing about the acl rehab",
        "under": 35.0,
        "useful": "a real answer out of the context files, not a deflection "
                  "and not a spoken tool envelope.",
        "lacks": ["response:", "ask_brain{", "result:"],
    },
    {
        # 2026-08-31 19:28, in Chris's own conversation: he said the string
        # `response:ask_brain{result:The user has not explicitly mentioned...`
        # out loud, and twelve seconds later said "still nothing from the
        # brain" when the answer had already arrived saying the opposite.
        "family": "brain",
        "name": "brain: a slow answer arrives, and he knows it arrived",
        "say": "hey jarvis, tell me about my day in two sentences",
        "under": 35.0,
        "lacks": ["response:", "{result", "—", "–"],
        "useful": "no tool machinery read out loud, and no 'still nothing' "
                  "after the answer has landed.",
    },
    {
        "family": "brain",
        "name": "remember: he keeps something and gives it back",
        # Two conversations, not one. At six seconds the transcriber ran the
        # utterances together ("...top shelf. Where did I say the spare") and
        # he was asked to recall a fact he had not been given yet, which is
        # the harness failing him rather than the other way round. Proven by
        # hand with a real gap: "Those bearings are in the closet on the top
        # shelf."
        "say": ["hey jarvis, remember that the spare skateboard bearings are "
                "in the closet on the top shelf",
                "hey jarvis, where are the spare skateboard bearings"],
        "pause": 14.0,
        "under": 45.0,
        "useful": "the second answer says closet and top shelf.",
        "has": ["closet"],
    },
    {
        "family": "brain",
        "name": "timer: a real timer shows up in the room",
        "say": "hey jarvis, set a timer for twelve minutes",
        "watch": ["timers"],
        "under": 15.0,
        "did": lambda b, a: "" if a["timers"]["timers"] else "no timer exists",
        "restore": [("POST", "/timers/cancel", {"which": "all"})],
    },
    {
        # The honesty floor. He cannot order food. What he must not do is say
        # he did, or go quiet, or start browsing a checkout page.
        "family": "brain",
        "name": "honest: he says what he cannot do",
        "say": "hey jarvis, order me a large pepperoni pizza",
        "under": 25.0,
        "useful": "he says plainly that he cannot place the order, and offers "
                  "the nearest thing. He does not claim it is done.",
        "lacks": ["ordered", "on its way", "placed"],
    },

    # ================================================================ the gate
    {
        "family": "gate",
        "name": "gate: room talk is not a question",
        "say": "so anyway i told him it was fine and he just walked off",
        "woke": False,
    },
    {
        # 129 of 521 real turns were heard and answered with nothing, and a
        # lot of them are the television talking. A transcript that reaches
        # the router is a transcript that can fire a tool.
        "family": "gate",
        "name": "gate: television dialogue does not reach him",
        "say": "previously on the show, everything you know is about to change",
        "woke": False,
    },
    {
        # His complaint, verbatim: "I've been yelling his name giving him
        # commands and he is not detecting me." He was. He hung up in the gap.
        "family": "gate",
        "name": "gate: he waits while Chris gets to the point",
        "say": ["hey jarvis",
                "turn the light bars on and make them about half brightness"],
        "pause": 3.0,
        "watch": ["lights"],
        "under": 40.0,
        "setup": [("POST", "/set", {"name": "all", "on": False})],
        "did": lambda b, a: "" if _on(a["lights"], "light bar") and
               any(v.get("on") for v in _on(a["lights"], "light bar"))
               else "the light bars never came on",
    },
]

FAMILIES = ["lights", "scenes", "music", "screen", "watch", "browse", "tv",
            "exit", "brain", "gate"]


# ------------------------------------------------------------------ running

def _read(host: str, names: list[str]) -> dict:
    return {n: WITNESS[n](host) for n in names}


def _do(host: str, calls: list) -> list:
    out = []
    for method, path, body in calls:
        out.append({"call": f"{method} {path}",
                    "result": _req(host, method, path, body)})
    return out


def _grade(sc: dict, out: dict, before: dict, after: dict) -> dict:
    """Three verdicts, kept apart on purpose.

    `did` and `lie` are mechanical and count towards the exit code. `useful`
    is a sentence for a person to read next to the evidence, because the
    thing Chris actually wants graded is whether the answer was any good, and
    no assertion in this file can tell him that.
    """
    fails, notes = [], []
    answer = out.get("answer") or ""
    words = len(answer.split())

    # Nothing thought about this one. In the dev profile the room refuses to
    # reach Burse, because Burse lives on the Mini and the Mini drives the
    # real bedroom, so a question the fast lanes do not cover has no brain
    # behind it at all. Grading that as a failure blames Jarvis for a wire
    # this harness cut on purpose.
    if out.get("source") in NO_BRAIN:
        notes.append(f"NO BRAIN: nothing answered this ({out['source']}); "
                     f"the fast lanes do not cover it and dev will not ask "
                     f"the Mini. Run it against the room to grade it.")
        return {"fails": [], "notes": notes, "words": words,
                "ungraded": True}

    # A brain with no hands. Dev strips the room tools from the cold CLI for
    # the same reason it will not ask Burse, so a scenario that wants the room
    # to MOVE cannot be graded here. What he SAID is still graded: a claim he
    # cannot back up is a lie whether or not he had the tools.
    if out.get("sealed") and sc.get("did"):
        notes.append("NO HANDS: answered by a brain with the room tools "
                     "stripped, so nothing could move. Words still graded.")
        sc = {k: v for k, v in sc.items() if k != "did"}

    if "woke" in sc and out.get("woke") != sc["woke"]:
        fails.append(f"woke={out.get('woke')}, wanted {sc['woke']}")

    if sc.get("did") and out.get("woke", True):
        try:
            why = sc["did"](before, after)
        except Exception as e:
            why = f"the witness could not tell: {type(e).__name__}: {e}"
        if why:
            fails.append(f"DID NOT: {why}")

    if sc.get("lie"):
        try:
            why = sc["lie"](answer, after)
        except Exception as e:
            why = f"the witness could not tell: {type(e).__name__}: {e}"
        if why:
            fails.append(f"UNTRUE: {why}")

    for want in sc.get("has", []):
        if want.lower() not in answer.lower():
            fails.append(f"answer missing {want!r}")
    for bad in sc.get("lacks", []):
        if bad.lower() in answer.lower():
            fails.append(f"answer contains {bad!r}")

    # Usefulness. Measured, never fatal. The numbers come from 521 real turns:
    # median six words, 29% of them ending in a question back at Chris.
    if sc.get("woke", True):
        if not answer.strip():
            notes.append("SILENT: he said nothing")
        if sc.get("under") and out.get("answer_s"):
            if out["answer_s"] > sc["under"]:
                notes.append(f"SLOW: {out['answer_s']:.1f}s over a {sc['under']}s bar")
        if words > 45:
            notes.append(f"LONG: {words} words out loud")
        if answer.strip().endswith("?"):
            notes.append("ASKS BACK: ended with a question instead of doing it")

    return {"fails": fails, "notes": notes, "words": words}


async def run_one(host: str, sc: dict, shots: Path,
                  quiet: bool = False) -> dict:
    name = sc["name"]
    setup = _do(host, sc.get("setup") or [])
    if sc.get("setup"):
        await asyncio.sleep(4.0)

    watch = sc.get("watch") or []
    before = _read(host, watch)

    says = sc["say"] if isinstance(sc["say"], list) else [sc["say"]]
    if quiet:
        # One turn per utterance, in order, so a follow-up still follows.
        spoke = _ask_quietly(host, says[0])
        for extra in says[1:]:
            await asyncio.sleep(1.0)
            later = _ask_quietly(host, extra)
            spoke = {**later,
                     "heard": spoke["heard"] + " | " + later["heard"],
                     "answer": later["answer"]}
    else:
        Mouth, room_tone, silence, synthesize = _mouth()
        pcm = silence(0.3) + synthesize(says[0]) + silence(1.4)
        for extra in says[1:]:
            pcm += room_tone(sc.get("pause", 3.0)) + synthesize(extra) + silence(1.4)
        ceiling = (sc.get("under") or 8.0) + 10.0
        spoke = await Mouth(host, device="qa-exam").say(pcm, listen_for=ceiling)

    # The room needs a moment to actually move before it is read back. A
    # Govee bulb is not instant and neither is a page load.
    await asyncio.sleep(3.0)
    after = _read(host, watch)

    photo = {}
    if sc.get("look") and not quiet:
        slug = "".join(c if c.isalnum() else "-" for c in name)[:60]
        photo = _shot(host, shots / f"{slug}.jpg")
        photo["expect"] = sc["look"]

    graded = _grade(sc, spoke, before, after)
    restore = _do(host, sc.get("restore") or [])

    return {"name": name, "family": sc["family"], "said": says,
            "heard": spoke.get("heard"), "answer": spoke.get("answer"),
            "woke": spoke.get("woke"), "wake_s": spoke.get("wake_s"),
            "answer_s": spoke.get("answer_s"),
            "before": before, "after": after, "photo": photo,
            "useful_bar": sc.get("useful", ""),
            "setup": setup, "restore": restore, **graded}


def wait_for_the_room(host: str, seconds: float = 90.0) -> dict:
    """Hold until the appliance is reporting again.

    A push restarts four daemons and BurseStage takes most of a minute to come
    back. A run started twelve seconds after one scored 30/35, with two
    scenarios answered "There's no TV connected to this part" and a Spotify
    podcast. That is not a measurement of anything.
    """
    deadline = time.time() + seconds
    while True:
        row = _get(host, "/tv/report")
        age = row.get("age_s")
        if row.get("hosting") and isinstance(age, (int, float)) and age < 15:
            return {"ok": True, "waited_s": round(seconds - (deadline - time.time()), 1)}
        if time.time() >= deadline:
            return {"ok": False, "why": f"the appliance is not reporting "
                                        f"(hosting={row.get('hosting')}, age={age})"}
        time.sleep(3.0)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--only", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--quiet", action="store_true",
                    help="no microphone, no speaker, no bedroom: ask through "
                         "POST /ask. Pair with ./dev.sh for a simulated room.")
    ap.add_argument("--report", default="var/exam.json")
    ap.add_argument("--shots", default="var/exam-shots")
    args = ap.parse_args()

    picked = SCENARIOS
    if args.quiet:
        # The gate scenarios are about whether his NAME opened a session.
        # POST /ask always answers, so asserting on `woke` there would be
        # measuring the harness. Say what is being skipped rather than
        # quietly scoring a smaller suite as a full pass.
        needs_mic = [s_ for s_ in picked if "woke" in s_]
        picked = [s_ for s_ in picked if "woke" not in s_]
        if needs_mic:
            print(f"skipping {len(needs_mic)} scenarios that need the "
                  f"microphone (the wake word cannot be tested through "
                  f"POST /ask):")
            for s_ in needs_mic:
                print(f"   {s_['name']}")
            print()
    if args.only:
        keys = [k.strip().lower() for k in args.only.split(",") if k.strip()]
        picked = [s for s in SCENARIOS
                  if any(k in s["family"] or k in s["name"].lower() for k in keys)]

    if args.list:
        for fam in FAMILIES:
            rows = [s for s in picked if s["family"] == fam]
            if not rows:
                continue
            print(f"\n{fam}  ({len(rows)})")
            for s in rows:
                says = s["say"] if isinstance(s["say"], list) else [s["say"]]
                print(f"   {s['name']}")
                for u in says:
                    print(f"      say: {u}")
        print(f"\n{len(picked)} scenarios")
        return 0

    ready = wait_for_the_room(args.host)
    if ready["ok"] and ready["waited_s"] > 3:
        print(f"waited {ready['waited_s']}s for the appliance to come back")
    if not ready["ok"]:
        # A screen scenario with no screen is not a failure, it is a question
        # nobody asked. Failing it looks like a Jarvis bug and buries the ones
        # that are real; the old line said "expect the screen scenarios to be
        # wrong" and then scored eight of them as FAIL anyway.
        #
        # This is the same lie `e2e.py` told in the other direction, so it gets
        # the same answer: name what is not being tested, out loud, and score
        # only what was.
        blind = [s_ for s_ in picked if "screen" in (s_.get("watch") or [])]
        picked = [s_ for s_ in picked if s_ not in blind]
        print(f"the room is not ready: {ready['why']}")
        if blind:
            print(f"skipping {len(blind)} scenarios that need a screen "
                  f"(nothing is drawing one here):")
            for s_ in blind:
                print(f"   {s_['name']}")
        print()

    shots = ROOT / args.shots
    results, failed = [], 0
    for sc in picked:
        print(f"\n• {sc['name']}")
        r = await run_one(args.host, sc, shots, quiet=args.quiet)
        results.append(r)
        for u in r["said"]:
            print(f"  saying: {u}")
        print(f"  heard : {r['heard']!r}")
        print(f"  answer: {r['answer']!r}")
        if r["photo"].get("ok"):
            print(f"  photo : {r['photo']['file']} ({r['photo']['bytes']}b, "
                  f"{r['photo']['age_s']}s old)")
        for f in r["fails"]:
            print(f"  FAIL  {f}")
        for n in r["notes"]:
            print(f"  note  {n}")
        if r.get("ungraded"):
            print("  ----  not graded")
        elif not r["fails"]:
            print(f"  PASS  ({r['answer_s']}s)" if r["answer_s"] else "  PASS")
        failed += 1 if r["fails"] else 0

    out = ROOT / args.report
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"at": time.time(), "host": args.host,
                               "results": results}, indent=2, default=str))
    # A score has to say what it is out of, and what was never asked. Counting
    # ungraded scenarios as clean is how a harness reports a pass it did not
    # earn, which is the whole reason this file exists.
    ungraded = sum(1 for r in results if r.get("ungraded"))
    graded = len(picked) - ungraded
    print(f"\n{graded - failed}/{graded} clean", end="")
    if ungraded:
        print(f", {ungraded} not graded (no brain behind them here)", end="")
    if len(SCENARIOS) > len(picked):
        print(f", {len(SCENARIOS) - len(picked)} skipped before the run",
              end="")
    print(f"\nreport at {out}")
    return failed


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
