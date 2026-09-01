# How Jarvis learns

Chris asked two questions on 2026-08-31: how does Jarvis get smarter from
experience, and can he safely work on his own code. This is the design for
both, reconciled with a second review (Codex, 2026-08-31) that read the
same tree. Its organizing sentence survives whole: **record broadly,
promote narrowly.** Every experience is worth writing down; almost none of
them should be allowed to change him.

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

### What counts as an outcome

`ok` in the log means the adapter did not throw. It does not mean the
world changed: Govee can answer 200 while the bulb stays dark, and he can
say "done" over a room that did not move. The repo already paid for this
lesson twice (the `/ask` claim that never acted, the exam splitting action
from truth), so learning must grade its evidence:

1. **A return value.** The weakest. Never enough on its own to promote.
2. **A read-back of the thing acted on.** The exam's way, and cheap when
   it is narrow: read the one bulb you set, not the world. The Govee quota
   forbids photographing the whole room every turn, so full before/after
   snapshots belong to the harness dossiers, not to every exchange.
3. **Chris himself.** A correction, an undo, a re-ask. The strongest
   signal there is, and the only one that can teach the phrasebook.

The evidence lines say which grade they carry ("returned an error" is not
"failed in the room"), and the distiller is told a lesson born only of
return values stays a hunch.

### Capture: mostly built, two named holes

`var/conversation.jsonl` rows carry `tools` with per-call `ok`, plus
`errors` and the turn flags `tool-failed` and `no-reply` (`convo.py`).
Nothing new runs in the room. One change: `journal._day_turns` flattens
tools to bare names, so today's distiller cannot see a failure. The
lessons pass reads the raw rows instead.

The holes, found 2026-08-31, both closed 2026-09-01: the fast lane in
`ears.py` dispatched commands without writing a turn, so the quickest
actions were invisible to learning (`ears._fast_dispatch` writes the row
now, win or lose); and the log rotated at 8 MB keeping one backup, so
history died young (rotation lands stamped files in `var/archive/`,
append-only). Small fixes, landed before any grand episode store.

### Distill: a second step in the 03:30 pass

`journal.distill` gains a lessons step. Input: the day's evidence lines
(tool calls that returned errors, re-asks inside 90 seconds, explicit
corrections like "no, the other one", undo-shaped follow-ups like "turn it
back"), the exam's fails when it ran, and the current lessons, so the
distiller can refresh what today re-confirmed and retire what today
contradicted. Output: proposed lines per tool, plus phrasebook lines. A
weak signal alone (one re-ask, one odd correction) corroborates an
existing line; it does not create one by itself.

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

### Why letting him write his own prompt is safe enough

Not "a lesson can only mislead, never act": a poisoned tool description
steers the hand that acts, so say the guards precisely. A lesson cannot
call anything, and everything with teeth is code that outranks any
sentence: `tv_lock`, quiet hours, `keep=`, the panel ceiling, the
addressing gate. The injection surface is an allowlist by construction:
only declarations already in `TOOLS` gain lines, and the phrasebook is the
one free-text block. The only writer is the distiller, the files are
capped, injection ships behind `LESSONS_INJECT` (default off) until a week
of report-only output has been read, and the exam replays the room, so a
lesson that makes him worse surfaces as a fail with a date on it. The
remaining failure mode is a stale lesson contradicting a later code fix,
which is what retirement, promotion and expiry are for.

### Promotion: evidence, not age

A calendar is a proxy, so it only kills (expiry); it never promotes. A
line becomes a fixer candidate on evidence: re-observed on three separate
days, at least one of them verified by a read-back or an exam pass, and an
explicit correction from Chris counts double. Such a line is not a rule of
thumb any more, it is a rule, and prompt-space is the wrong home for a
rule. The fixer turns it into code plus a test, then deletes the line.
`lights.ALIASES` is exactly this trajectory, done by hand. This is also
where structure lives: a lesson that turns out to need conditions, a
validator or a fallback is not a lesson, it is code, and this is its path.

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
- **It cannot push, mechanically.** Excluding push from the allowed tools
  is a promise, not a boundary, so the worktree's push URL is set to an
  invalid remote before the session starts, and after every run `fixer.py`
  verifies `origin/main` did not move. A push is a deploy; the fixer has
  no rung-3 authority.
- **Diff cap: 150 changed lines.** Bigger means it is a design change, not
  a fix. Write the finding into HANDOFF.md and stop.
- **Budget.** At most 3 fixes a night and a dollar ceiling. Between cases
  it checks `var/harness.stop`, the same file the harness honors.
- **Untouchables.** `var/` (the voice roster lives there), `launchd/`,
  `dev.sh`, `.git/hooks`.
- **A worktree per fix.** A crashed run leaves main clean.

Commits land on a review branch, `fixer/<case>`, never on main: other
sessions work main during the day, and a branch is a bundle Chris can read
whole, fold onto main, or delete without an archaeology dig. The morning
brief carries one line per branch: what the fixer changed and why. Fold
what reads right, delete what does not. The loop can run all night; **the
room only ever changes at human speed.**

### After a deploy

Rollback is not new machinery, it is git: every deployed version is a
commit, so the fix for a bad one is revert and push. What makes that safe
to rely on is the exam re-run against the room after a push, the same
night. The canary is the leased acoustic run HARNESS.md already defines:
one consented rig, one bedroom, never during quiet hours or Megan. There
is no shadow fleet, because there is no fleet.

## What this deliberately is not yet

The review proposed more machinery. Each piece below is declined with the
trigger that would change the answer, so nobody re-litigates it from
scratch.

- **No episode database.** The jsonl log, the trial dossiers and the
  journal are the episode store: append-only, greppable, already written.
  SQLite earns its place the day a real question comes up that a grep
  cannot answer. Dated archives get the log to years first.
- **No structured skill cards.** A card with triggers, validators,
  fallbacks and versions is a second place for rules to rot, next to the
  code that already holds them under test. Lessons stay deliberately weak;
  anything that needs structure promotes to code. If the report-only week
  shows lines failing *because* they lack a condition field, revisit.
- **No tool ranking, no bandits, no fine-tuning.** A bedroom produces tens
  of turns a day, not thousands of labeled outcomes. Counting verified
  successes per tool is fine to *report*; letting counts steer behavior
  waits until outcomes are graded and plentiful, which may be never.
- **No capability-registry rewrite.** The disease is real (two doors, four
  fixes that missed the room) and the cure here is attrition: every fix
  moves the rule to the deepest shared thing, the convention since
  2026-08-31. A registry that generates Live, HTTP and MCP from one
  declaration is a rewrite, and the last big-bang rewrite in this repo
  never landed. Head that direction one door at a time.

## What stays forbidden

Named here so nobody relaxes them casually:

- The fixer editing its own gates: the exam, existing tests, these
  interlocks.
- Any automated push, ever. The camera makes this permanent.
- The room model writing anything durable except `remember` and the
  channels the distiller owns.

## Build order

1. ~~`homectl/lessons.py`: the merge rules, `inject()`, `evidence()`.~~
   Built 2026-08-31, with the tests.
2. ~~The 03:30 pass gains the lessons step, **report-only**: it writes the
   lessons files and a nightly line in the journal, and `LESSONS_INJECT`
   stays off.~~ Built 2026-09-01 (`journal._lessons_pass`, capped at 8
   directives a night). Read a week of its output; precision first,
   injection after.
3. ~~Capture fixes, small and separate: the `ears.py` fast lane writes a
   turn row, and the conversation log rotates into dated archives instead
   of one `.1` file.~~ Built 2026-09-01.
4. Outcome grading where a read-back is cheap: after `set_light`, read the
   bulb and record whether the room matched the request. Music and TV the
   same way. This is what "verified" means in promotion. *Lights half
   built 2026-09-01: one-bulb read-back returns `observed`, the turn row
   carries it, a disagreement flags `mismatch` and reaches the evidence.
   Music and TV still open.*
5. `tools/fixer.py` run by hand on one real exam fail, gates on, review
   branch out. One trial by hand first, the HARNESS.md way.
6. Promotion: exam fails and evidence-qualified lessons feed the fixer
   queue.
7. Unattended nightly, only after the by-hand runs earn it.
