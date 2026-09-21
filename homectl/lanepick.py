"""The guess between the regex lanes and the brain.

A sentence the fast lanes in server.py do not recognise used to go straight
to a language model, and the ear log priced that: "make the lights brighter"
9.1 s, "turn everything off" 24.0 s, "pause" 8.2 s, each one a lane that
already existed and missed by a word. The lanes catch what they catch; this
is for the near misses.

Jev (homectl/jev.py) reads the sentence and, in about a tenth of a second,
picks which lane Chris meant and what should happen in it. A SURE guess about
the lights, the music or the TV is run by server.py the same way the regex
lane would run it. Anything else, an unsure guess, a question, a website, or
any failure at all, falls through to the brain exactly as before.

Two rules, both structural:

- **It never silences him.** Jev also answers "was that even for Jarvis",
  and the answer is written to the log and nothing more. Being quiet is the
  one failure this room has never forgiven (README, "Answer him"), so a
  sentence Jev thinks was overheard still reaches the brain.
- **It never raises.** `decide()` returns None on any failure, so the route
  above it has one line to write and the room works with the key missing.

Every guess, acted on or not, is one row in var/jev.jsonl. That log is the
pilot: tools/jev_report.py reads it and says how often the guess was sure,
what it acted on, and how long it took. Judge it after a week.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, devmode, jev, lights, settings

LOG = config.APP_DIR / "var" / "jev.jsonl"
_LOCK = threading.Lock()

# What a sentence can be. The description is what Jev reads, so it is written
# for the model, not for us: plain, concrete, no room jargon.
LANES = {
    "lights": "About the lights: on, off, brighter, dimmer, or a colour.",
    "music": "About the music: pause, resume, skip, go back a song, volume.",
    "tv": "About the television: on, off, louder, quieter, mute.",
    "browse": "Open a website, search the web, or do something on a web page.",
    "question": "A question, or a request that needs thinking or looking "
                "something up: the weather, a fact, a plan, a reminder, a "
                "note, a message, a timer.",
    "not_for_me": "Not said to Jarvis at all: people talking to each other, "
                  "a phone call, or the television.",
    "other": "Anything else.",
}

LIGHT_ACTIONS = {
    "on": "Turn the lights on.",
    "off": "Turn the lights off.",
    "brighter": "More light: brighter, turn them up.",
    "dimmer": "Less light: dimmer, darker, turn them down, mood lighting.",
    "colour": "A colour is named for the lights.",
    "other": "Something else about the lights, or unclear.",
}
MUSIC_ACTIONS = {
    "pause": "Pause or stop the music.",
    "resume": "Resume or unpause the music that was playing.",
    "next": "Skip to the next song.",
    "previous": "Go back to the previous song.",
    "other": "Something else about the music (a song or playlist by name, "
             "volume), or unclear.",
}
TV_ACTIONS = {
    "on": "Turn the television on.",
    "off": "Turn the television off.",
    "louder": "Turn the television volume up.",
    "quieter": "Turn the television volume down.",
    "mute": "Mute or unmute the television.",
    "other": "Something else about the television (an app, an input, a "
             "video by name), or unclear.",
}
ACTIONS = {"lights": LIGHT_ACTIONS, "music": MUSIC_ACTIONS, "tv": TV_ACTIONS}
SUB_QUESTION = {"lights": "light_action", "music": "music_action",
                "tv": "tv_action"}


def colours() -> dict:
    """The colours the regex lane already speaks, plus "none". Kept to the
    named set on purpose: Jev's accuracy falls as the option list grows, and
    "turquoise" still has the regex lane."""
    out = {name: None for name in lights.NAMED_COLOURS}
    out["none"] = "No colour is named."
    return out


def questions() -> dict:
    """Every question in one call. Jev prices a call by its input, so asking
    six questions costs the same as asking one, and the sub-questions are
    only read when the lane says they matter."""
    return {
        "lane": jev.choice(
            "This sentence was said out loud in a bedroom to a voice "
            "assistant named Jarvis, who runs the lights, the music and the "
            "television. What is it about?", LANES),
        "light_action": jev.choice(
            "If it is about the lights, what should happen?", LIGHT_ACTIONS),
        "light_colour": jev.choice(
            "If a colour is named for the lights, which of these is closest?",
            colours()),
        "music_action": jev.choice(
            "If it is about the music, what should happen?", MUSIC_ACTIONS),
        "tv_action": jev.choice(
            "If it is about the television, what should happen?", TV_ACTIONS),
        # Log only, never acted on. Phrased as "a command or a question"
        # rather than "addressed to Jarvis" because the wake word is stripped
        # before Jev reads the sentence: asked the first way on 2026-09-20 it
        # sat at a coin flip (0.49 to 0.53) for real commands; asked this way
        # it reads 0.58 to 0.76 for commands and 0.01 to 0.02 for overheard talk.
        "for_jarvis": jev.noul(
            "Is this sentence a command or a question for a voice assistant "
            "that runs a room (lights, music, TV, questions), rather than "
            "talk between people?",
            {"true": "A request, command or question someone would say to "
                     "an assistant.",
             "false": "Part of a conversation between people, a phone call, "
                      "or the television."}),
    }


def enabled() -> bool:
    """A key in .env AND the panel toggle on. Either one off means off.

    Off in the simulator too, unless asked for with JARVIS_DEV_REAL=jev: the
    dev profile exists so a test run never leaves the machine, and the day
    the real key landed in the laptop's .env (2026-09-20) a timing test
    started paying a quarter of a second for a network call it never wanted.
    """
    if devmode.faking("jev"):
        return False
    return bool(jev.key()) and bool(settings.get("jev"))


def threshold() -> float:
    return float(settings.get("jev_confidence"))


def _pick(answer) -> tuple[str | None, float]:
    """The chosen option and how sure Jev is of it. The API's own
    `confidence` when it is there, else the option's probability."""
    if not isinstance(answer, dict):
        return None, 0.0
    chosen = answer.get("choice")
    probs = answer.get("probabilities") or {}
    conf = answer.get("confidence")
    if conf is None:
        conf = probs.get(chosen, 0.0) if isinstance(probs, dict) else 0.0
    try:
        conf = float(conf or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    return (str(chosen) if chosen is not None else None), conf


def _colour(answer) -> tuple[str | None, float]:
    """The colour Jev picked and how sure it is that a colour was named.

    Not the pick's own confidence. Colours come in near-twins, and on
    2026-09-20 "give the room a purple vibe" split purple 0.78 / violet 0.19,
    which read as 0.76 sure and lost to the bar. Either purple is what he
    meant. The question that matters is whether a colour was named at all,
    and that is one minus the weight on "none": 0.98 for that sentence.
    """
    if not isinstance(answer, dict):
        return None, 0.0
    chosen, conf = _pick(answer)
    if chosen not in lights.NAMED_COLOURS:
        return None, 0.0
    probs = answer.get("probabilities")
    if isinstance(probs, dict) and probs:
        try:
            conf = 1.0 - float(probs.get("none", 0.0) or 0.0)
        except (TypeError, ValueError):
            pass
    return chosen, conf


def _noul(answer) -> float | None:
    if not isinstance(answer, dict):
        return None
    try:
        return float(answer.get("noul"))
    except (TypeError, ValueError):
        return None


def decide(heard: str, ask=None) -> dict | None:
    """What Jev makes of one sentence, or None.

    None means "nothing to see": Jev is off, has no key, or failed. The
    caller falls through to the brain either way. A dict always carries
    `sure`, which is the only field server.py acts on: True means the lane is
    one we can run and both the lane and the action clear the threshold.
    """
    heard = (heard or "").strip()
    if not heard or not enabled():
        return None
    ask = ask or jev.ask
    try:
        out = ask({"heard": heard}, questions())
    except Exception as e:
        log({"heard": heard, "error": str(e)[:200]})
        return None

    a = out.get("answers") or {}
    lane, lane_conf = _pick(a.get("lane"))
    if lane not in LANES:
        lane = "other"
    d = {"heard": heard, "lane": lane, "confidence": round(lane_conf, 3),
         "action": None, "action_confidence": 0.0, "colour": None,
         "for_jarvis": _noul(a.get("for_jarvis")),
         "model": out.get("model") or "", "ms": out.get("ms"),
         "tokens": (out.get("usage") or {}).get("input_tokens"),
         "sure": False}

    sub = SUB_QUESTION.get(lane)
    if not sub:
        return d
    action, action_conf = _pick(a.get(sub))
    if action not in ACTIONS[lane]:
        action, action_conf = None, 0.0
    d["action"], d["action_confidence"] = action, round(action_conf, 3)

    bar = threshold()
    if lane == "lights" and action == "colour":
        colour, colour_conf = _colour(a.get("light_colour"))
        if colour and colour_conf >= bar:
            d["colour"] = colour
        else:
            # A colour lane with no colour is not a command we can run.
            action = None

    d["sure"] = bool(action and action != "other"
                     and lane_conf >= bar and action_conf >= bar)
    return d


def log(row: dict, **extra) -> None:
    """One line per guess, whatever happened to it. Never raises."""
    out = {"t": time.time(), **row, **extra}
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, LOG.open("a") as f:
            f.write(json.dumps(out, default=str) + "\n")
    except Exception:
        pass
