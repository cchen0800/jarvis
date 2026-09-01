# How Jarvis learns

Chris asked two questions on 2026-08-31: how does Jarvis get smarter from
experience, and can he safely work on his own code. This is the design for
both. Nothing below is built yet; everything it leans on already is.

Read [HARNESS.md](HARNESS.md) first. The harness is the loop that *finds*
what is wrong. This document is about where a finding goes so it stays
found. The two are one machine: the harness is the teacher, this is the
memory.

## The frame

The model wakes up identical every session. No experience changes a weight.
So "smarter" can only mean one thing in this repo: an experience becomes a
durable artifact outside the model, and the next session starts with it.
There are exactly four homes an experience can move into:

| home | holds | example |
|---|---|---|
| the journal | facts about the world | "Aaron owes Chris sixty" |
| lessons | rules of thumb for using a tool | "play tracks inside an album context" |
| code | rules that must always hold | `lights.ALIASES["lamp"]` |
| the case book | proof a fix stays fixed | `tests/test_the_lights_answer_to_his_words.py` |

The journal exists (`homectl/journal.py`, the 03:30 distill). The case book
exists (`tests/`, `tools/exam.py`). Code changes happen, but only through
Chris and Claude by hand. **Lessons do not exist at all**, and they are the
missing rung: today a tool failure either becomes hand-written code days
later or evaporates at session end. Every one of the eight exam bugs began
life as a sentence a lessons file could have held that same night.

## The rungs, by blast radius

Who may write where. What keeps the cellular idea safe is not trust, it is
matching each writer to the damage its worst output can do.

| rung | writes | writer | worst case |
|---|---|---|---|
| 1 | lessons (prompt text) | the nightly distill, unattended | a misleading sentence in a tool description |
| 2 | code | the fixer: offline Claude behind the full rig, commit only | a bad commit that never left the laptop |
| 3 | deploy | Chris, always | the actual bedroom |

The bedroom model himself writes on no rung. He is the wrong organ: he
answers in two seconds, he has no test rig, and he is the defendant the
exam cross-examines. "Jarvis iterates on himself" means the nightly organs
iterate on him: same repo, a different process, fresh context, all night.
His one durable pen stays `remember`, which is append-only into an inbox.
That is the pattern for every self-write in this file: **append-only or
capped, one writer, a human fold-in downstream.**

## Rung 1: lessons

### What a lesson is

One line, one tool, learned from the room. "A one-song queue dies after
the song; play inside the album." "YouTube with no topic means the home
page, not a question back." Not a fact about Chris's life (that is the
journal), and not a rule that must always hold (that is code, because a
rule a model can only read is a suggestion; the browse story at
`live.py:824` proves it).

### The phrasebook: what his words mean

Chris asked for this half by name: a working knowledge of what he wants,
and commands that get easier to understand over time. Tool lessons cannot
carry it, because "the lamp is the bedroom bulb" is not a fact about the
lights API, it is a fact about Chris. Those live in one reserved file,
`lessons/chris.md`, the phrasebook: his aliases ("the lamp"), his defaults
("music with no name means Deep Focus"), his readings ("cozy is warm, dim,
and never the bars"). It is injected into the system prompt, not a tool
description, because it changes how a sentence is read before any tool is
chosen.

It grows from two moments:

- **A correction.** "No, the other one." "That's not what I meant." The
  exchange is a mapping worth keeping, and the distiller keeps it.
- **A clarification, asked once.** When a command is genuinely ambiguous
  he asks one short question, acts on the answer, and the pair is filed.
  The contract: asking is fine, asking the same question twice is the
  failure. The exam can measure this as the re-ask rate falling over time.

Phrasebook lines get more room and a longer life than tool lines (12 lines,
120 days), because a preference that works stops generating corrections
and must not expire back into a mistake. The distiller refreshes a line
when the transcript shows the phrase used successfully, and retires a line
the day a new correction contradicts it. A line that holds for months gets
promoted like any lesson: into code (`lights.ALIASES`, `presets`) or into
`persona.core`, by the fixer, and then deleted here.

### Capture: already built

`var/conversation.jsonl` rows carry `tools` with per-call `ok`, plus
`errors` and the turn flags `tool-failed` and `no-reply` (`convo.py`).
Nothing new runs in the room. One change: `journal._day_turns` flattens
tools to bare names, so today's distiller cannot see a failure. The
lessons pass reads the raw rows instead.

### Distill: a second step in the 03:30 pass

`journal.distill` gains a lessons step. Input: the day's turns where a
tool failed, the correction shape (Chris re-asks nearly the same thing
within about 90 seconds, which means the first answer failed him even if
every tool reported ok), and the current lessons, so it can refresh what
today re-confirmed and retire what today contradicted. Output: proposed
lines per tool, plus phrasebook lines.

The model proposes; `homectl/lessons.py` enforces, mechanically:

- at most 4 lines per tool (12 for the phrasebook), 120 characters per line
- every line carries the date it was last observed
- new evidence for an existing line refreshes its date, never adds a twin
- a tool line not re-observed in 30 days falls off; the phrasebook gets 120
- files live at `<journal root>/lessons/<name>.md`, the same root the
  journal uses, so dev runs write the sandbox, Syncthing carries them
  between machines, and a deploy cannot erase them

### Inject

`live.tools_here()` already rebuilds the tool list per session. Map its
output through `lessons.inject_all()`: every declaration gains a `Learned
in this room:` block in its description. The phrasebook lands beside the
persona in the system prompt, through `lessons.phrasebook()`. The caps
bound the whole spend near a few hundred tokens. The bedroom door first;
`brain.py` gets the same blocks later. Both doors call one function,
because two doors is how four fixes missed the room on 2026-08-31.

### Why letting him write his own prompt is safe

A lesson can only mislead, never act. Everything with teeth is code and
outranks any sentence: `tv_lock`, quiet hours, `keep=`, the panel ceiling,
the addressing gate. The only writer is the distiller, the files are
capped, and the exam reads the room nightly, so a lesson that makes him
worse surfaces as a fail with a date on it. The real failure mode is a
stale lesson contradicting a later code fix, which is what promotion and
the 30-day expiry are for.

### Promotion: a lesson becomes code

A line that keeps being re-learned for 60 days is not a rule of thumb, it
is a rule, and prompt-space is the wrong home for a rule. It goes on the
fixer's queue: code plus a test, then the line is deleted. `lights.ALIASES`
is exactly this trajectory, done by hand.

## Rung 2: the fixer

`tools/fixer.py`, on the laptop, after the nightly exam. For each confirmed
fail and each promoted lesson: a fresh headless Claude in a git worktree,
ring 0 (`JARVIS_PROFILE=dev`), running the HARNESS.md fix loop verbatim.
Reproduce three times, one fix, the unit suite, `panel_e2e.py`, replay the
case three times, a story-named commit with the new test in it. Then stop.

The interlocks are checks in `fixer.py`, not promises in a prompt:

- **The scorer is off limits.** A diff that touches `tools/exam.py`,
  `tools/trial.py`, `tools/qa_persona.py`, this file, or HARNESS.md, or
  that deletes any line under `tests/`, is rejected whole. Adding tests is
  the only change allowed there. `git diff --numstat` makes this a number
  check, not a judgment.
- **It cannot push.** The headless session's allowed tools exclude push,
  and after every run `fixer.py` verifies `origin/main` did not move. A
  push is a deploy; the fixer has no rung-3 authority.
- **Diff cap: 150 changed lines.** Bigger means it is a design change, not
  a fix. Write the finding into HANDOFF.md and stop.
- **Budget.** At most 3 fixes a night and a dollar ceiling. Between cases
  it checks `var/harness.stop`, the same file the harness honors.
- **Untouchables.** `var/` (the voice roster lives there), `launchd/`,
  `dev.sh`, `.git/hooks`.
- **A worktree per fix.** A crashed run leaves main clean.

Commits land on main, unpushed, matching how this repo already works. The
morning brief carries one line: what the fixer committed and why. The
review surface is `git log --oneline origin/main..main`: push what reads
right, reset what does not. The loop can run all night; **the room only
ever changes at human speed.**

## What stays forbidden

Named here so nobody relaxes them casually:

- The fixer editing its own gates: the exam, existing tests, these
  interlocks.
- Any automated push, ever. The camera makes this permanent.
- The room model writing anything durable except `remember` and the
  channels the distiller owns.

## Build order

1. `homectl/lessons.py`: read the raw turn rows, the merge rules,
   `inject()`. Unit tests for caps, expiry, and dedup.
2. The 03:30 pass gains the lessons step; `tools_here()` injects. Deploy,
   let it run a week, read what it writes before trusting it.
3. `tools/fixer.py` run by hand on one real exam fail, gates on. One
   trial by hand first, the HARNESS.md way.
4. Promotion: exam fails and 60-day lessons feed the fixer queue.
5. Unattended nightly, only after the by-hand runs earn it.
