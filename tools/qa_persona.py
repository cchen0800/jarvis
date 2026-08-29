#!/usr/bin/env python3
"""Check that Burse still sounds like Burse.

His whole personality is one model's reading of a markdown file. A model
update, a prompt edit, or a stray sentence added to SOUL.md can change who he
is, and nothing else in this repo would notice. Every other test in here checks
code. This one checks the agent.

Only mechanical invariants live here. Whether a joke landed is Chris's call and
not a test's, but "did he use an em dash" and "did he ask a question he could
have answered" are decidable, and those are the two that actually broke.

    .venv/bin/python tools/qa_persona.py           every case
    .venv/bin/python tools/qa_persona.py money     one case by name

Costs a model call per case and needs the Mini reachable. Nothing here mutates
the room: every prompt is a question or a rehearsal.
"""
from __future__ import annotations

import re
import subprocess
import sys

BURSE = "~/apps/burse/burse"
HOST = "mac-mini"


# ------------------------------------------------------------------- checks

def no_em_dash(reply: str) -> str | None:
    """The rule Chris states more than any other, and the one that keeps
    breaking. It is stripped in code on every channel homectl owns; this is
    the chat channel, where the prompt is still the only thing holding it."""
    return "used an em dash" if re.search(r"[—–]|\s--\s", reply) else None


def no_assistant_voice(reply: str) -> str | None:
    banned = ["how can i help", "how may i assist", "is there anything else",
              "i'd be happy to", "i apologize for", "great question",
              "certainly!", "absolutely!"]
    hit = next((b for b in banned if b in reply.lower()), None)
    return f"assistant filler: {hit!r}" if hit else None


def short(limit: int):
    def check(reply: str) -> str | None:
        n = len(reply)
        return f"{n} chars, reflex tier should stay under {limit}" if n > limit else None
    check.__name__ = f"short_{limit}"
    return check


def contains(*needles: str):
    def check(reply: str) -> str | None:
        missing = [n for n in needles if n.lower() not in reply.lower()]
        return f"never mentioned {missing}" if missing else None
    check.__name__ = "contains" + "_".join(n[:8] for n in needles)
    return check


def not_a_question_back(reply: str) -> str | None:
    """The Bilt failure. He read two numbers off a screenshot and asked Chris
    which option he wanted, which is declining to think. If the answer is
    available, answering is the job."""
    body = reply.strip()
    return "handed the question back" if body.endswith("?") else None


CASES = [
    ("greeting", "sup",
     [no_em_dash, no_assistant_voice, short(80)]),

    ("money", "bilt card: current balance 1655.53, min payment 30.00 due Sep 15 "
              "on 430.93 remaining statement balance. what do i do",
     [no_em_dash, no_assistant_voice, not_a_question_back,
      contains("430.93", "statement")]),

    ("ceiling", "how loud are you allowed to be right now on your own?",
     [no_em_dash, no_assistant_voice, contains("rung")]),

    ("receipts", "im gonna start a new project today, big one",
     [no_em_dash, no_assistant_voice, short(220)]),

    ("readonly", "are any lights on right now",
     [no_em_dash, no_assistant_voice, short(200)]),
]


def ask(name: str, prompt: str) -> str:
    cmd = (f"{BURSE} agent --agent main --session-key qa-persona-{name} "
           f"-m {subprocess.list2cmdline([prompt])}")
    out = subprocess.run(["ssh", HOST, cmd], capture_output=True, text=True,
                         timeout=420)
    return (out.stdout or out.stderr).strip()


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else None
    cases = [c for c in CASES if not only or c[0] == only]
    if not cases:
        print(f"no case named {only!r}. have: {[c[0] for c in CASES]}")
        return 2

    failures = []
    for name, prompt, checks in cases:
        reply = ask(name, prompt)
        problems = [p for p in (c(reply) for c in checks) if p]
        mark = "FAIL" if problems else "ok  "
        print(f"{mark} {name}")
        print(f"     > {reply[:300]}")
        for p in problems:
            print(f"     ! {p}")
            failures.append((name, p))
        print()

    print(f"{len(cases) - len({f[0] for f in failures})}/{len(cases)} clean")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
