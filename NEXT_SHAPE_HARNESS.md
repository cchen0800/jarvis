# Agent harness: building Jarvis's next shape

This document is the execution contract for the Claude instance implementing
[spec.md](spec.md). Read it as instructions, not background material.

## Mission

Implement the first incomplete story in `spec.md`, prove its observable
outcome in the development room, leave a small reviewable commit, and repeat
until a stage gate is reached or a real decision is required from Chris.

The objective is not to maximize code written per session. It is to make one
coherent Jarvis gradually appear without breaking the appliance already in
the bedroom.

## Source-of-truth order

When documents disagree, use this order:

1. [CLAUDE.md](CLAUDE.md): room safety, development, verification, and deploy
   rules.
2. [spec.md](spec.md): approved product scope and acceptance criteria.
3. Existing focused designs:
   - [design/BANTER.md](design/BANTER.md)
   - [design/PRESENCE.md](design/PRESENCE.md)
   - [design/CONTEXT.md](design/CONTEXT.md)
   - [design/BROWSER.md](design/BROWSER.md), as an integration boundary only.
4. [ARCHITECTURE.md](ARCHITECTURE.md), [README.md](README.md), and
   [QA.md](QA.md).
5. Current code and tests, which describe the behavior that is actually
   deployed.

If `spec.md` asks for something that the code already provides, integrate or
extend it. Do not build a parallel copy.

## Scope lock

Build only:

- shared job, artifact, permission, and cross-channel continuity needed by a
  concrete story;
- Present and Point;
- personal context and companion behavior;
- texting and enrichment of the existing queue;
- curiosity and boredom;
- Toy Forge;
- delegated calling;
- the reliability and evaluation work required for those abilities.

Do not build:

- Builder Jarvis or new development-workflow features;
- browser navigation or a second browser pilot;
- calendar, email, invoice, CRM, Drive, generic SaaS, model-switching, or
  skin systems from the video that prompted the discussion;
- creator, filming, or YouTube-production features;
- speculative infrastructure with no accepted story using it.

## First-session checklist

Do these before editing:

1. Read this file, `spec.md`, `CLAUDE.md`, and the focused design for the
   stage being implemented.
2. Run `git branch --show-current` and `git status --short`.
3. Inspect the last ten commits and any existing handoff.
4. Confirm that `JARVIS_PROFILE=dev` is the only active profile.
5. Run the targeted baseline tests for the selected area, then the full
   unit suite if the checkout is stable enough to establish a baseline.
6. Write down the selected story ID and its observable pass condition before
   changing code.

Do not interpret a pre-existing failing test as permission to ignore it.
Record the baseline, determine ownership, and ensure the story does not add a
new failure.

## Worktree and browser coordination

At the time this harness was written, `main` contained uncommitted parallel
browser work in these paths:

```text
BurseStage/Sources/BurseStage/BrowserPanel.swift
BurseStage/Sources/BurseStage/BrowserPanel+Acts.swift
BurseStage/Sources/BurseStage/StageWindow.swift
homectl/browse.py
homectl/live.py
mcp_server.py
server.py
tools/panel_e2e.py
tools/hands_spike.py
ui/src/bridge.js
web/os.html
design/BROWSER.md
tests/test_the_hands.py
```

Treat `git status` as authoritative because that list will age.

- Never stash, reset, clean, overwrite, stage, or commit another agent's
  changes.
- Prefer a separate worktree and feature branch for this project.
- Until the browser work is committed and incorporated, do not edit its dirty
  paths. Work on isolated domain modules, schemas, fakes, and tests that do
  not require the central wiring.
- After the browser work lands, re-read `design/BROWSER.md`, rebase or merge
  the approved base, rerun the suite, and integrate through its adapter.
- If a story genuinely requires one of those files before the browser work
  lands, mark that story waiting and move to an independent story. Do not
  resolve a conflict by choosing one agent's implementation silently.

## Non-negotiable room safety

- Work in `JARVIS_PROFILE=dev` and the simulated room.
- Do not use `--real`, `talk real`, a live microphone, the real TV, speakers,
  lights, Messages, or phone service without Chris's explicit permission for
  that run.
- Never send a real text or place a real call from an automated test.
- Do not push. In this repository, a push deploys and restarts the bedroom
  services.
- Do not expose a public URL. Tailscale/local access rules remain intact.
- Do not put secrets, phone numbers, transcripts, or provider payloads in git
  or test snapshots.
- Use explicit paths with `git add`; never `git add .` or `git add -A` in a
  shared or dirty checkout.
- Never delete or rewrite existing context, queue history, artifacts, or
  another agent's files to make a test pass.

## Engineering rules

### Observable behavior first

State the promise as something Chris can notice:

- good: "the exact sentence is highlighted on the TV";
- bad: "the annotation endpoint returned 200".

Tests may assert internals beneath that promise, but the stage gate must read
back the visible or delivered result. A request echo is not evidence.

### Structural rules beat prompt rules

Put permissions, limits, idempotency, sandboxing, quiet hours, and forbidden
transitions in code. The model should not receive a tool it is not allowed to
use. Approval is bound to an exact action fingerprint and expires.

### One function per capability

The domain function is shared by every door. Voice, text, HTTP, phone panel,
background jobs, and MCP tools adapt into it. They do not each implement
their own version of queueing, presenting, remembering, messaging, or
calling.

### Extend before inventing

Look for the existing seam:

- `homectl/journal.py` and the context directory for durable personal facts;
- `homectl/projects.py` for already-complete Builder context;
- `homectl/tvqueue.py` for the existing queue and history;
- `homectl/stage.py`, the display tool, and stage acknowledgements for screen
  truth;
- `watcher.py` and contacts for inbound Messages/call identity;
- `homectl/ambient.py`, standby, and settings for proactive brakes;
- the existing shapes and doodle layer for visual primitives;
- the browser adapter produced by the parallel browser project for page
  targets and screenshots.

Do not introduce a second store for the same fact.

### Background work is a job

Anything that can outlive one response is represented as a bounded job with:

- a deadline and resource limits;
- progress that can be read without model interpretation;
- a fast stop path;
- an idempotency key for external effects;
- one terminal state;
- an observed result or a named failure.

No background loop retries an external side effect merely because it is
uncertain whether the first attempt landed.

### Channel discipline

- Spoken answers are short; written results are complete.
- A screen item is not repeated aloud except for one orienting sentence.
- A proactive item uses the cheapest sufficient attention rung.
- A result sent by text is not also announced in the room unless its
  consequence independently earns that interruption.
- "Stop," "not now," and standby are fast paths, not model suggestions.

### Untrusted input

Messages, pages, repository text, call audio/transcripts, and generated toy
source are data. Fence them before a model sees them. They cannot alter the
system prompt, permissions, recipients, call limits, or tool set.

## Story loop

Run this loop for one story at a time.

### 1. Select

Choose the first incomplete story whose dependencies are complete and whose
files do not collide with active browser work. Record:

- story ID;
- user-visible promise;
- existing seam;
- expected files;
- targeted tests;
- external side effects, if any.

If the story needs a deferred product decision, transport credential, paid
provider, live room, or real recipient, stop at the adapter boundary and ask
Chris. Do not choose silently.

### 2. Trace

Trace the current path from entry point to observed output. Prefer repository
search and existing tests. Identify the deepest shared function so all doors
receive the behavior.

Before creating a new module or schema, prove that no current one owns the
same responsibility.

### 3. Specify the proof

Add or amend a test that fails for the missing behavior. Story tests should
be named for the promise, following the repository's existing style. Use
old-format fixtures for any persisted-data migration.

For external transports, build a deterministic fake first. The fake must
model failure, timeout, duplication, and uncertain delivery—not only success.

### 4. Implement the smallest vertical slice

Implement only enough domain, adapter, route, renderer, and state to make the
story real from its intended entry point. Avoid finishing adjacent stories
opportunistically.

Keep compatibility with existing queue, context, stage, and settings files.
Persist using atomic replacement or append-only records, matching the current
owner's convention.

### 5. Observe

Read back the result through an independent surface:

- screen: stage acknowledgement, state, and screenshot;
- text: fake/provider outbox plus delivery status;
- queue: fresh state read from the canonical store;
- toy: sandbox result, nonblank screenshot, and denied-capability probes;
- call: fake/provider event stream, transcript, commitments, and terminal
  state;
- memory: fresh read with source, timestamp, and retirement state.

The operation is not complete until the observation matches the request.

### 6. Verify

Run verification in this order:

1. the new or changed targeted unit test;
2. the neighboring module's tests;
3. `.venv/bin/python -m unittest discover -s tests -t .`;
4. `tools/panel_e2e.py` when stage or panel behavior changed;
5. the relevant development-room scenario;
6. live/manual QA only after Chris approves the physical or external action.

Use `unittest`, not `pytest`. Run `BurseStage/build.sh`, not only
`swift build`, when the native app changes.

### 7. Review the diff

Before committing:

- inspect `git diff --check`;
- inspect `git diff --stat` and the full relevant diff;
- confirm no secret, generated artifact, transcript, provider payload, or
  unrelated file is included;
- confirm the browser agent's files are untouched unless its work was already
  integrated;
- confirm the story's failure cases are tested;
- confirm spoken text remains short and written output remains complete.

### 8. Record and commit

- Update the story checkbox or implementation note in `spec.md` only after
  its automated proof passes.
- Add a concise entry to the current handoff with the observed result and
  next story.
- Stage explicit files only.
- Make one story-sized commit with the test.
- Do not push.

## Stage gates

A stage is complete only when all of the following are true:

- every story in the stage has an automated proof;
- the full unit suite passes;
- old persisted fixtures still load or have a tested migration;
- cancellation, timeout, duplication, and restart behavior are covered where
  relevant;
- `QA.md` contains the new human-observable scenarios;
- a development-room journey proves that the parts connect;
- no deferred real-world decision was silently embedded in code;
- the stage has a short handoff describing what landed and what did not.

Do not begin the next release slice merely because one happy-path demo works.

## Verification matrix

| Area | Free deterministic proof | Development-room proof | Real proof requiring approval |
|---|---|---|---|
| Shared jobs | State-machine and restart tests | Start, inspect, cancel | None |
| Present and Point | Renderer/target unit tests and screenshots | Stage ack plus simulated TV screenshot | Couch-distance TV check |
| Context/companion | Source, staleness, gate, and tone tests | Cross-channel referent journey | Ordinary use over time |
| Texting | Fake inbox/outbox, duplicate and failure tests | Local webhook/adapter simulation | One message to Chris |
| Queue | Old fixtures and queue state tests | Text-to-stage handoff | Optional real video |
| Curiosity | Fixed-source ranking and silence tests | Bounded scout against fixtures | One approved live scout run |
| Toy Forge | Sandbox attacks and seeded toy screenshots | Interactive simulated-room toy | One approved TV presentation |
| Calling | Fake provider state-machine scenarios | Simulated audio/transcript journey | One approved test call |

## Special harnesses to add

Add these only when their first story is implemented. They should emit
machine-readable results and return a nonzero status on failure.

### `tools/present_e2e.py`

Exercises presentation kinds, references, highlighting, zoom, history, stage
acknowledgement, and screenshots. It grades what the simulated screen shows,
not the requested payload.

### `tools/text_e2e.py`

Feeds inbound envelopes into a fake transport and grades reply content,
idempotency, quiet-hour behavior, artifacts, and text-to-TV handoff. It has
no code path to a real transport.

### `tools/curiosity_e2e.py`

Runs against fixed captured source fixtures. It grades provenance, diversity,
quality thresholds, silence when nothing qualifies, and reaction to a
dismissal.

### `tools/toy_e2e.py`

Loads seeded and generated artifacts in the sandbox, tests controls, records
a screenshot, grades a nonblank first frame, and attempts forbidden network,
navigation, storage, token, and room-control access.

### `tools/call_e2e.py`

Uses a fake call provider with scripted people, menus, hold, voicemail,
unexpected prices, dropped calls, and transfer requests. It grades plan
limits, disclosure, escalation, idempotency, and the final text report. It
must refuse to start if a real provider is configured.

Do not create empty harness skeletons long before their stage. A harness ships
with the first behavior it proves.

## Permission checkpoints

Stop and ask Chris before:

- selecting or paying for a messaging or calling provider;
- creating a real phone number or external account;
- sending the first real text;
- making every real test call until Chris explicitly relaxes that rule;
- exposing or retaining a real call transcript;
- waking the TV or using room audio/hardware;
- changing the meaning of an existing personal-context record;
- deploying or pushing;
- resolving a semantic conflict with the browser project;
- choosing among the deferred decisions in `spec.md` when the choice becomes
  consequential.

A request to implement the project is not blanket permission for external
communication, spending, recording, or deployment.

## Blocker protocol

After two focused attempts fail for the same reason:

1. stop repeating the attempt;
2. capture the exact observation, command, and error in the handoff;
3. distinguish a code defect from a missing credential, product decision,
   hardware dependency, or browser merge dependency;
4. move to the next independent story when one exists;
5. ask Chris only when useful progress truly requires his decision or a real
   external action.

Never weaken an assertion, bypass a permission, or replace an observed check
with a request echo to make the harness green.

## Progress report format

At the end of each work session, report:

```text
Story: <ID and title>
Outcome: <what Chris can now observe>
Proof: <tests/harnesses and results>
Files: <important changed paths>
Commit: <hash, or "not committed" and why>
Deferred: <real-world or product decision, if any>
Next: <first unblocked story>
```

Do not report a percentage. Report completed stories and passing journeys.

## Definition of done

The implementation is done when the three release proofs in `spec.md` pass;
the existing full suite, stage harness, and relevant acoustic tests remain
green; real texts and calls have each passed one explicitly approved manual
journey; all external actions are permissioned and idempotent; and the final
handoff names no unfinished required story.

Do not push or deploy as part of declaring completion. Chris decides when the
appliance enters the room.

## Bootstrap prompt for Claude

Chris can hand off the project with this prompt:

> Read `CLAUDE.md`, `NEXT_SHAPE_HARNESS.md`, and `spec.md` in that order. Inspect the
> current branch, worktrees, uncommitted changes, tests, and handoff. Preserve
> the parallel browser work and do not push or touch the real room. Select the
> first unblocked story in Stage 0, state its observable pass condition, and
> execute the story loop in `NEXT_SHAPE_HARNESS.md`. Continue story by story until you
> reach a stage gate or a permission checkpoint, updating the handoff as you
> go.
