"""Dependency-free recognition helpers shared by Jarvis's voice paths."""
from __future__ import annotations

import re


_GO_HOME_RE = re.compile(
    r"\b(?:(?:go|come)(?: back)? home|(?:take|bring) me(?: back)? home|"
    r"(?:show|open|load) (?:the )?(?:jarvis )?(?:home|home screen|ui))\b")


def is_go_home_command(text: str) -> bool:
    """Recognize a complete Home command even when STT mangles 'Jarvis'."""
    return bool(_GO_HOME_RE.search(" ".join(text.lower().split())))


def is_music_change_request(text: str) -> bool:
    """A change of selection or mood, rather than an explicit single-track skip."""
    norm = re.sub(r"[^a-z0-9 ]", " ", strip_wake_prefix(text).lower())
    norm = " ".join(norm.split())
    return bool(re.fullmatch(
        _LANE_FILLER + r"(?:(?:change|switch) (?:the |this |that )?music"
        r"|(?:play|put on) (?:some )?(?:different music|something else|something peaceful|something calmer|peaceful music)"
        r"|i (?:don t|do not) like (?:this|that|the) music"
        r"|why are you playing (?:like )?heavy metal(?: i (?:don t|do not) like (?:that|those|these) songs?)?)"
        r"(?: please)?", norm))


# --- good night and good morning -------------------------------------------
# The two phrases that bracket his day. Both are whole-utterance matches, so
# "good night, turn the tv off" and "good morning, what's the weather" are
# sentences for the model, not lanes. They live here because every door has
# to agree: the /ask fast lane (server.py) and the live session (live.py),
# which on 2026-09-01 heard "good night" as a goodbye and hung up on it.
_LANE_FILLER = (r"(?:hey |ok |okay |please |jarvis |so |now |can you |could you "
                r"|can we |would you |lets |let s |alright |well |um |uh |yeah )*")
_NIGHT_RE = re.compile(
    _LANE_FILLER + r"(?:good ?night|night night|nighty night"
    r"|(?:(?:i|we) ?(?:m|am|are|re)? ?(?:going |off )?(?:to )?(?:bed|sleep))"
    r"|(?:going|off) to (?:bed|sleep))"
    r"(?: now)?(?: jarvis)?(?: please)?")
_MORNING_RE = re.compile(
    _LANE_FILLER + r"(?:good ?morning|morning|(?:i ?m|i am) (?:up|awake))"
    r"(?: jarvis)?(?: now)?(?: please)?")


def bedtime_lane(text: str) -> str | None:
    """"night" for the whole utterance "good night", "morning" for "good
    morning", None for anything else, including either with more words."""
    norm = re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("'", " "))
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return None
    if _NIGHT_RE.fullmatch(norm):
        return "night"
    if _MORNING_RE.fullmatch(norm):
        return "morning"
    return None


# --- stop ------------------------------------------------------------------
# "Stop" for a background job: a scout run, a call, a search. Whole-utterance,
# like the bedtime lanes, and deliberately narrow. "Stop the music", "stop
# following the screen", "stop the light show" and "stop scrolling" are lanes
# that already exist and mean something else; a bare "stop" with a job live
# is the one this catches. Both doors agree here so jobs.stop() is reached
# from the fast lane, never from a plan.
_STOP_RE = re.compile(
    _LANE_FILLER + r"(?:stop|cancel|never ?mind|forget it)"
    r"(?: (?:that|it|this|everything))?"
    r"(?: (?:the |that |this )?(?:job|search|searching|scout|scouting|call|calls"
    r"|calling|task|work|looking|hunt))?"
    r"(?: now)?(?: please)?(?: jarvis)?")


def is_stop_command(text: str) -> bool:
    """True for the whole utterance "stop" aimed at a running job."""
    norm = re.sub(r"[^a-z0-9 ]", " ", (text or "").lower().replace("'", " "))
    norm = re.sub(r"\s+", " ", norm).strip()
    return bool(norm) and _STOP_RE.fullmatch(norm) is not None


# --- a number on a badge ---------------------------------------------------
# Every clickable thing on the panel wears its ref number (browse.HINTS_JS).
# The number is the whole command: "twelve", "click twelve", "press 12",
# "one two". Whole-utterance, like the lanes above, so "twelve dollars" and
# "wake me at 12" stay sentences for the model. Numbers, never letters: the
# transcriber confuses B, D, E and P, and "twelve" is unambiguous.
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9}
_TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
          "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
          "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_NUM_WORD = "|".join(list(_UNITS) + ["zero"] + list(_TEENS) + list(_TENS))
_CLICK_NUMBER_RE = re.compile(
    _LANE_FILLER +
    r"(?:(?:click|press|hit|tap|open|choose|pick|select|go to)(?: on)?(?: the)? )?"
    r"(?:number |the number |badge |key )?"
    r"(?P<n>\d{1,3}|(?:" + _NUM_WORD + r")(?: (?:" + _NUM_WORD + r")){0,2})"
    r"(?: please| i think| now| jarvis| thanks)*")


def _badge_number(words: str) -> int | None:
    """"12", "twelve", "twenty three" or "one two" (digits said one at a
    time, which is how he reads a badge aloud) as one number, or None."""
    if words.isdigit():
        return int(words)
    parts = words.split()
    if parts[0] in _TENS:
        if len(parts) == 1:
            return _TENS[parts[0]]
        if len(parts) == 2 and parts[1] in _UNITS:
            return _TENS[parts[0]] + _UNITS[parts[1]]
        return None
    if len(parts) == 1 and parts[0] in _TEENS:
        return _TEENS[parts[0]]
    digits = {**_UNITS, "zero": 0}
    if all(p in digits for p in parts):
        return int("".join(str(digits[p]) for p in parts))
    return None


def click_number(text: str) -> int | None:
    """The badge number Chris said, or None when the utterance is not a
    bare number to click. Zero is not a badge, so it is None too."""
    norm = re.sub(r"[^a-z0-9 ]", " ", (text or "").lower().replace("'", " "))
    norm = re.sub(r"\s+", " ", norm).strip()
    m = _CLICK_NUMBER_RE.fullmatch(norm) if norm else None
    if not m:
        return None
    n = _badge_number(m.group("n"))
    return n if n else None


# --- hearing the name through a bad transcript -----------------------------
# Parakeet almost never spells "jarvis". Every string below is a real thing it
# wrote in this bedroom while Chris was saying the name, taken from the logs:
#   the drivers play / hey drivers / adjera slides on / charm is / charb is
#   the driver's can you / harvest / jarby / trevor burrus, go home / charges
# The literal spellings come first and are trusted on their own. The rest are
# ordinary English words too, so they need corroboration before they wake him.
_EXACT = ("jarvis", "jarvus", "jervis", "javis")
_CONFUSABLE = ("jarvi", "jarby", "jarv", "drivers", "driver's", "driver",
               "adjera", "charm is", "charb is", "charges", "harvest",
               "trevor burrus")

# Words that only turn up when he is asking for something, not describing.
_COMMAND_WORDS = (
    "play", "stop", "pause", "lights", "light", "slides", "on", "off", "go",
    "home", "turn", "set", "open", "show", "what", "how", "can you", "tell",
    "put", "make", "give", "volume", "music", "tv", "scene", "night")

# He is talking ABOUT the name, not calling it: "what if I say Jarvis?".
# Waking here bills a live session and seizes the TV mid-sentence, so a
# quotative frame vetoes a mangled match. A clean "jarvis" still wakes him,
# because that is him saying his own wake word and the cost of being wrong
# is one dismissed session.
_QUOTATIVE = re.compile(
    r"\b(?:i (?:just )?said|when i say|if i say|what if i say|"
    r"the word|called|say the name|saying)\b")

_FILLER = ("the", "hey", "ok", "okay", "a", "my")


def _looks_like_a_summons(text: str, hit: str) -> bool:
    """A mangled name only counts in the shape of an actual summons.

    Two things must hold. The name comes first, after at most one filler word
    ("the drivers play", "hey drivers"), because he calls Jarvis by opening
    with the name, not by burying it in a clause. And the utterance is either
    very short or carries a command, because "Jarvis" alone and "Jarvis, turn
    the lights on" are both summonses while "the driver said he was late" is
    conversation. Requiring both is what keeps ordinary speech quiet.
    """
    words = re.findall(r"[a-z']+", text)
    before = re.findall(r"[a-z']+", text[:text.find(hit)])
    if len(before) > 1 or any(w not in _FILLER for w in before):
        return False
    return len(words) <= 3 or any(
        re.search(r"\b" + re.escape(w) + r"\b", text) for w in _COMMAND_WORDS)


# One leading word that turns the sentence into a question ABOUT him, or a
# report of what someone said to him. "Is Jarvis on?" is not "on".
_NOT_A_WAKE_LEAD = (
    "is", "was", "are", "does", "did", "do", "can", "could", "will", "would",
    "should", "has", "had", "ask", "asked", "tell", "told", "call", "and",
    "but", "about", "he", "she", "they", "it", "that", "this", "if", "when",
    "why", "what", "who", "not")

# The opener is any ONE word, not the list of three it used to be. Parakeet
# writes something where "hey" was, and it is never the same something:
# "Haiti Jarvis, make the lights purple" cost 24.4s through the model on
# 2026-09-01, purely because the colour lane wanted the bare command and this
# expression would not take "Haiti" off. Two leading words is a clause, not a
# mangled "hey", so "I told Jarvis to wait" is left whole.
_NAME_PREFIX = re.compile(
    r"^[\s,]*(?:[a-z']+[\s,]+)?(?:" + "|".join(_EXACT) + r")\b[\s,.!?]*",
    re.IGNORECASE)


def strip_wake_prefix(text: str) -> str:
    """Take a leading wake phrase off a transcript.

    The live-fallback path transcribes audio that still opens with "hey
    jarvis", and the fast lanes fullmatch the bare command, so the name has
    to come off before routing. Harmless elsewhere: an utterance that opens
    with his name is addressed to him anyway. A transcript that is ONLY the
    name is returned unchanged, so "Jarvis?" still reads as a summons.

    A quotative frame keeps its words. He is talking ABOUT the name there,
    and cutting the name out of "I said Jarvis" leaves "I said", which reads
    as a command with the command missing.
    """
    if _QUOTATIVE.search(text.lower()):
        return text
    lead = re.match(r"[\s,]*([a-z']+)[\s,]+", text.lower())
    if lead and lead.group(1) in _NOT_A_WAKE_LEAD:
        return text
    out = _NAME_PREFIX.sub("", text, count=1).strip()
    return out if out else text


def is_only_the_name(text: str) -> bool:
    """True when a transcript is his name and nothing else.

    The wake breath is handed to the live model so a one-breath "hey Jarvis,
    lights off" works without Chris repeating himself. Handing over a bare
    "hey Jarvis" the same way makes the model answer the name, so saying
    hello started a monologue: Chris, 2026-09-02, "after the confirmation
    sound he starts talking immediately, I would rather him not talk."

    The two are the same sound to the wake model and different here. Filler
    ("hey", "ok", "the") does not count as a request; anything else does.
    """
    words = [w for w in re.findall(r"[a-z']+", text.lower())
             if w not in _FILLER]
    # Whatever Parakeet wrote where "hey" was is part of the summons and not
    # a request: "Haiti Jarvis", "Peter jarvis", "Maybe Jaris". One unknown
    # word in front of the name comes off, the way strip_wake_prefix takes it
    # off. Two is a clause, and a clause is something he wants doing.
    if len(words) > 1 and words[1] in _EXACT and words[0] not in _EXACT:
        words = words[1:]
    return all(w in _EXACT for w in words)


def heard_the_name(text: str) -> bool:
    """True when this transcript is Chris calling Jarvis by name.

    Only ever consulted about audio the wake model already scored as a near
    miss, so this is a second opinion, not a trigger on its own. Measured
    against every near miss logged in one day: it catches 8 of the 11 real
    ones and none of the 14 pieces of ordinary speech. The 3 it declines are
    all Chris discussing the wake word rather than using it.
    """
    t = " ".join(text.lower().split())
    if not t:
        return False
    if any(w in t for w in _EXACT):
        return True
    if _QUOTATIVE.search(t):
        return False
    hit = next((c for c in _CONFUSABLE if c in t), None)
    return bool(hit) and _looks_like_a_summons(t, hit)
