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
