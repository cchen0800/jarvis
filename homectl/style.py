"""The house style rules that are worth enforcing rather than asking for.

Chris has one piece of style he has asked for more than any other: no em
dashes. It lives in his global instructions, in Burse's SOUL.md, and as of
today in the first line of that file. Burse broke it twice anyway, once after
the hoist.

That is not a Burse problem, it is a category problem. A rule written in a
prompt is read, weighed against every other rule in the file, and sometimes
lost. This module is the small set of rules that do not need to be weighed.

**Coverage is partial and it is worth being precise about which half.**
Everything homectl emits goes through here: what the stage renders, what the
speaker says, and the text a notice hands back for his phone. What does NOT go
through here is an ordinary reply on Telegram, because OpenClaw owns that
socket and exposes no outbound transform. So this catches the room and the
initiative path, and the chat channel still rests on the prompt.
"""
from __future__ import annotations

import re

# An em dash between words becomes a comma, which is what Chris substitutes.
# Standing alone as a separator it becomes a comma too. A double hyphen is the
# same thing typed by someone avoiding the character.
_SPACED = re.compile(r"\s*[—–]\s*|\s+--\s+")
# Unspaced, as in "word—word", which is the form that reads worst.
_TIGHT = re.compile(r"(?<=\w)[—–](?=\w)")


def plain(text: str | None) -> str:
    """Strip the punctuation Chris does not want to read.

    A comma is the substitution because it is the one he uses. Replacing with
    a full stop would change the sentence rhythm, and deleting outright would
    run two clauses together.
    """
    if not text:
        return ""
    out = _TIGHT.sub(", ", str(text))
    out = _SPACED.sub(", ", out)
    # A comma inserted next to punctuation that already ends the clause reads
    # worse than the dash did, so collapse those back.
    out = re.sub(r",\s*([,.;:!?])", r"\1", out)
    out = re.sub(r"([,.;:!?])\s*,", r"\1", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def has_dash(text: str | None) -> bool:
    """Whether the house rule was broken. Used by the style regression run."""
    return bool(text) and bool(re.search(r"[—–]|\s--\s", str(text)))


# The offers Chris has never once wanted. Every one of these is a sentence
# that adds no fact, and on the voice route it costs him the room as well as
# the time: a question holds the microphone open for another turn.
_OFFER = re.compile(
    r"^\W*(?:and|so|but|or)?\s*"
    r"(?:"
    r"(?:do|did|would|will)?\s*(?:you|u)?\s*(?:want|wanna|need|fancy)\b"
    r"|(?:should|shall|can|want)\s+(?:i|me)\b"
    r"|(?:anything|something)\s+(?:else|specific|particular|in\s+mind)\b"
    r"|let\s+me\s+know\b"
    r"|need\s+anything\b"
    r"|hope\s+(?:that|this)\s+helps\b"
    r")",
    re.I)
# The same offer tacked onto the end of a good sentence: "Pick one, or want me
# to scroll?" The first half is the answer and the second half is the habit.
_TRAILING_OFFER = re.compile(
    r"\s*,?\s*\bor\s+(?:do\s+)?(?:you\s+)?(?:want|wanna|should|shall)\b[^.!?]*\?$",
    re.I)
_SENTENCE = re.compile(r"[^.!?]+[.!?]*")


def is_offer(sentence: str | None) -> bool:
    """Whether this one sentence is an offer to do more, and nothing else.

    Split out from `no_offer` because a streamed answer arrives a sentence at
    a time and cannot see the whole utterance. `no_offer` keeps a lone offer
    (a question beats silence); a streaming caller has to decide that for
    itself, by remembering whether it has already said anything real.
    """
    bare = (sentence or "").strip()
    return bool(bare) and bare.endswith("?") and bool(_OFFER.match(bare))


def no_offer(text: str | None) -> str:
    """Drop the "anything else?" sentences, whatever the prompt is weighed against.

    The persona file already forbids these, in its own words: "Never end by
    offering more. 'Anything else?', 'Anything else going on?', 'Hope that
    helps', 'Let me know if you need anything' are one sentence wearing
    different clothes, and none of them is ever right." Across 521 real turns
    he ended 29% of his answers with a question back at Chris anyway, and the
    exam on 2026-08-31 caught six more in one evening:

        "Anything specific you wanted to do with them?"
        "Something specific you were trying to find?"
        "Want to know how they used to build them?"
        "Want me to find an open place nearby or put up a menu or something?"

    This module exists for exactly that gap, and says so at the top: a rule
    written in a prompt is weighed against every other rule and sometimes
    lost. This one is not weighed.

    Only an OFFER goes. A real question survives, because "I'm not seeing a
    light called 'lamp', which one?" is him doing his job. And if the offer is
    all there is, it stays: a question is a poor answer and silence is a worse
    one.
    """
    if not text:
        return ""
    parts = [m.group(0) for m in _SENTENCE.finditer(str(text))]
    kept = []
    for part in parts:
        bare = part.strip()
        if is_offer(bare):
            continue
        kept.append(_TRAILING_OFFER.sub(".", part) if bare.endswith("?") else part)
    out = "".join(kept).strip()
    # Everything he said was an offer. Better a question than nothing at all.
    return out or str(text).strip()


# ------------------------------------------------------------- the plumbing

# What a person in bed must never hear. These are all real answers the exam
# got on 2026-09-01, eleven of them in twenty-two questions:
#
#   "I need permission to control the lights in this session. You'll need to
#    authorize the home tools either in an interactive Claude Code session or
#    through your settings."
#   "I don't have access to the timer function in this session."
#   "I can't order food in this session."
#
# Chris asked for a light. The answer is about OAuth. Every one of these is
# also true in the bedroom: whenever the cold CLI answers without a tool, this
# is what comes out of the HomePod.
_PLUMBING = re.compile(
    r"\b("
    r"claude\s*code|"
    r"mcp|"
    r"home\s+tools?|"
    r"authoriz\w+|"
    r"in\s+(this|an?\s+interactive)\s+session|"
    r"your\s+settings|"
    r"api\s+key|"
    r"permissions?|"
    r"tool\s+(call|use|access)s?|"
    r"function\s+(call|access)"
    r")\b", re.I)

# What to say instead. He still has to answer, and "no" is an answer.
_CANT = "I cannot do that from here."


def leaks_plumbing(sentence: str | None) -> bool:
    """True when a sentence explains the machine instead of answering."""
    return bool(sentence and _PLUMBING.search(str(sentence)))


def no_plumbing(text: str | None, instead: str = _CANT) -> str:
    """Drop the sentences that are about the machine, keep the ones that answer.

    A prompt asking him not to do this is a request weighed against every
    other rule in the prompt. This is not weighed, which is the same reason
    `no_offer` exists next to it.

    The replacement is deliberately short and deliberately vague about why.
    Chris in bed at 2am does not need to know which credential expired; he
    needs to know the light is not coming on so he can get up. If part of the
    answer was real ("Dad texted you. I don't have access to your calendar"),
    that part survives and only the plumbing goes.
    """
    if not text:
        return ""
    parts = [m.group(0) for m in _SENTENCE.finditer(str(text))]
    kept = [p for p in parts if not leaks_plumbing(p)]
    out = "".join(kept).strip()
    return out or instead


# Text that is a payload, not a sentence: `response:queue{...}`, a brace run
# of key:value pairs, or the open brace and the first two pairs of one, which
# is all a transcript piece holds before the rest arrives. 2026-09-04
# 00:24:01 one was read out loud, word for word. The live session cuts a
# turn on it, and tools/audit.py flags one that got through.
PAYLOAD = re.compile(
    r"\b\w+:\w*\{|\{\s*\w+\s*:[^}]{3,}\}|\{\s*\w+\s*:[^{}]{0,80},\s*\w+\s*:")
