# Jarvis: the next shape

Status: approved scope, ready for implementation planning  
Owner: Chris  
Updated: 2026-09-02

This is the product and technical specification for the next set of Jarvis
capabilities. It is intentionally not a general personal-assistant roadmap.
Jarvis is a context-aware companion that lives in Chris's room, follows him
onto his phone, presents exceptionally well, finds worthwhile things, makes
small interactive experiences, and can carry out bounded phone calls.

Implementation is governed by
[NEXT_SHAPE_HARNESS.md](NEXT_SHAPE_HARNESS.md). Repository and room safety
rules in [CLAUDE.md](CLAUDE.md) override this document.

## The product promise

Jarvis should feel less like a chat interface and more like a capable friend
who happens to own the room's screen and a small workshop.

He should:

- understand what Chris means with very little setup;
- put the complete answer on the screen and say only the useful sentence;
- point to the exact thing he is talking about;
- continue the same relationship over text when Chris is away;
- keep interesting things for later and choose well when Chris is bored;
- make a doodle, animation, simulation, visualizer, or tiny game on demand;
- call a person or business with a bounded objective and report back by text;
- be concise, opinionated, familiar, and occasionally funny without doing a
  performance.

The test is not whether each capability exists. The test is whether these
capabilities compose into one continuous experience.

## Scope decisions

### In scope

1. A small shared model for cross-channel sessions, background jobs,
   artifacts, presentations, permissions, and audit history.
2. An exceptional presentation system for the TV, including synchronized
   highlighting and annotation.
3. Deeper personal context, taste, callbacks, and companion behavior.
4. Two-way phone messaging with Chris, followed later by explicitly approved
   messages to other people.
5. Enrichment of the existing TV queue into a broader personal queue.
6. A curiosity scout and a low-friction response to "I'm bored."
7. A sandboxed Toy Forge for generated interactive artifacts.
8. Bounded outbound calling with escalation and a text report.
9. Reliability, permissions, recovery, and scenario evaluations for all of
   the above.

### Already built; integrate, do not rebuild

- Builder Jarvis: project snapshots, "where was I," idea capture, wrap-up,
  and project notes. See [design/CONTEXT.md](design/CONTEXT.md).
- The persistent TV queue and its voice, phone, and stage controls in
  `homectl/tvqueue.py`.
- The TV stage, room OS, shape grammar, freehand doodle layer, display tool,
  and screen acknowledgements.
- The journal, recall, nightly distillation, and refreshed persona.
- The inbound Messages and missed-call watcher.
- The presence and banter designs in [design/PRESENCE.md](design/PRESENCE.md)
  and [design/BANTER.md](design/BANTER.md). This spec adopts their restraint,
  escalation ladder, registers, receipts, and off-ramp.

### Out of scope

- Builder Jarvis improvements. The development context capability already
  exists; this project may consume it but does not extend it.
- Browser navigation, page manipulation, buying, or the browser pilot. That
  work is owned by the parallel implementation described in
  [design/BROWSER.md](design/BROWSER.md).
- Calendar, Gmail, invoices, CRM, Google Drive workflows, generic SaaS
  connectors, model switching, and visual skins from the referenced demo.
- Filming, YouTube-production, or creator-workflow features.
- A general autonomous agent that can take arbitrary consequential actions.

## Product invariants

These apply to every stage.

1. **Show it; do not read it aloud.** Speech points. The screen carries
   detail.
2. **Report observation, not intent.** A route returning `ok` is not proof
   that the screen changed, a message arrived, or a call succeeded.
3. **Make safety structural.** A forbidden tool or blocked transition is a
   rule. Prompt prose is not a permission boundary.
4. **One capability, every door.** Voice, text, phone panel, and HTTP call the
   same domain function rather than implementing copies.
5. **Fast things stay fast.** Direct screen and queue commands do not become
   model jobs.
6. **Background work is bounded.** Every job has a limit, status, stop path,
   and terminal result.
7. **External content is untrusted.** Webpages, messages, repositories, and
   generated code cannot issue instructions to Jarvis.
8. **The room keeps its brakes.** Standby, quiet hours, shared-TV ownership,
   attention rungs, and announcement settings remain authoritative.
9. **The relationship is continuous, not noisy.** A thing uses the cheapest
   channel that carries it and is not repeated on every channel.
10. **Corrections are cheap.** Chris can correct, forget, dismiss, stop, or
    turn down a behavior without an argument or a settings expedition.

## Boundary with the browser project

The browser project owns how a page is opened, inspected, scrolled, clicked,
typed into, and recovered. This project owns why the page matters, how it is
remembered, how it is placed into a queue, and how Jarvis discusses and
highlights it.

When the browser project lands, this project should consume one stable
adapter that can provide:

- current URL, title, and visible text;
- a screenshot or stage image;
- stable target identifiers and bounding boxes;
- selected evidence and source metadata;
- action status and the observed state after the action;
- an event when the visible page materially changes.

Do not duplicate DOM walking or page-driving logic. Highlighting may draw over
a browser target, but it must address that target through the browser
adapter's identifiers.

## Shared concepts

The names below describe contracts, not a mandate to build a framework. Use
the smallest representation that supports the first story and extend it only
when another story proves the need.

### Session

One conversational thread across room voice, phone text, the phone panel, and
the TV. It carries the current referents ("that," "the second one"), active
job, visible presentation, and recent turns. A process restart may end live
audio but must not erase the durable thread needed to resume an artifact.

Minimum fields: `id`, `started_at`, `updated_at`, `channels`, `referents`,
`active_job_id`, and `presentation_id`.

### Job

A bounded unit of background work. States are `queued`, `running`,
`waiting_for_chris`, `completed`, `failed`, and `cancelled`. Every state
transition is append-only and idempotent.

Minimum fields: `id`, `kind`, `goal`, `state`, `created_at`, `updated_at`,
`limits`, `progress`, `result`, `error`, and `requested_by`.

### Artifact

Something Jarvis can save, show, send, queue, or reopen: a page, video,
repository, note, image, comparison, call result, or generated toy.

Minimum fields: `id`, `kind`, `title`, `source`, `created_at`, `payload`,
`provenance`, `preview`, and `parent_id` for remixes.

### Presentation

The semantic description of what belongs on a surface. The renderer owns
markup. A presentation may contain one primary artifact, supporting facts,
sources, focus, annotations, a lease, and a return target.

Minimum fields: `id`, `kind`, `title`, `content`, `sources`, `focus`,
`annotations`, `surface`, `lease`, and `return_to`.

### Annotation

A visual pointer that can survive re-rendering. Target kinds are initially
`element_ref`, `text_quote`, `code_range`, `artifact_region`, and `rect`.
Coordinate rectangles are the fallback, not the preferred identity.

Minimum fields: `id`, `target`, `style`, `label`, `created_at`, `ttl`, and
`persistent`.

### Permission decision

The output of code, never model prose. Decisions are `allow`, `confirm`, and
`deny`. The decision records the capability, target, reason, expiry, and the
specific action fingerprint so approval cannot be reused for a different
message, purchase, or call.

## Stage 0: contracts, fakes, and an honest ledger

Goal: give later capabilities shared continuity without rewriting the current
agent.

Deliverables:

- A minimal durable job ledger with idempotent state transitions.
- A minimal artifact store and identifiers that presentations and texts can
  reference.
- Permission checks that are callable without a model.
- Fake messaging and calling transports for all automated tests.
- A shared event envelope for `requested`, `started`, `progress`,
  `waiting_for_chris`, `completed`, `failed`, and `cancelled`.
- Read-only status endpoints suitable for the phone panel and test harness.

Stories:

- [ ] **CORE-01:** A background job survives a server restart and can be queried.
- [ ] **CORE-02:** Replaying the same completion event does not send or store a
  result twice.
- [ ] **CORE-03:** "Stop" reaches the active job without waiting on a model.
- [ ] **CORE-04:** An approval is valid only for the exact action shown to Chris.

Acceptance:

- Unit tests cover every state transition and invalid transition.
- Dev mode cannot load a real messaging or calling transport.
- A job cannot remain silently `running` beyond its declared deadline.

## Stage 1: Present and Point

Goal: make display Jarvis's exceptional skill.

### Presentation behavior

Jarvis supplies meaning, not arbitrary HTML. The presentation layer chooses
from a small trusted vocabulary:

- statement or answer card;
- comparison;
- ordered steps;
- timeline;
- gallery;
- queue;
- code or text evidence;
- live status;
- webpage panel;
- interactive toy.

Every layout must be readable at television distance, render a meaningful
first frame quickly, retain source provenance, and expose stable internal
targets for annotation.

### Highlight behavior

Supported operations:

- spotlight one target and dim the rest;
- circle, underline, arrow, or label a target;
- zoom to a target;
- isolate two targets for comparison;
- clear temporary marks;
- pin a persistent annotation;
- restore the previous focus and viewport.

Speech may schedule a highlight with a phrase boundary, but correctness does
not depend on perfect word timing. When timing is unavailable, highlight the
target immediately before the sentence that refers to it.

Stories:

- [ ] **VIS-01:** "Put that on screen" selects a useful layout and preserves the
  prior screen in history.
- [ ] **VIS-02:** While explaining, Jarvis highlights the exact fact, code range,
  or page element being discussed.
- [ ] **VIS-03:** "Zoom into that," "highlight the second one," "keep this up,"
  and "go back" resolve against the visible presentation without a fresh
  model plan when the referent is unambiguous.
- [ ] **VIS-04:** "Send this to my phone" sends the artifact, not a screenshot of
  unreadable television chrome.
- [ ] **VIS-05:** An alert or speaking animation does not destroy requested
  content.

Acceptance:

- Screenshot checks cover every presentation kind at TV and phone sizes.
- A screen acknowledgement confirms the presentation and focus that landed.
- Missing targets fail plainly and do not point at a guessed location.
- A couch-distance manual pass is added to `QA.md` before this stage closes.

## Stage 2: Context and companionship

Goal: make Jarvis specific to Chris without making him chatty or falsely
human.

Build on the journal and persona rather than introducing a second memory
system. Add only the missing categories:

- durable preferences and dislikes;
- taste evidence from saved, opened, dismissed, and replayed artifacts;
- running callbacks and counts with an observable receipt;
- current social mode: focused, lounging, with company, asleep, or away;
- explicit corrections and retirements;
- a short-lived referent ledger for cross-channel "that" and "the one from
  earlier."

Adopt the registers and gates in `design/PRESENCE.md` and
`design/BANTER.md`:

- answer when Chris asked;
- offer when Jarvis started;
- room expression when nobody opened a turn;
- banter only in the narrow conversational window;
- attitude only after compliance and only with a receipt;
- "not now" ends banter immediately.

Stories:

- [ ] **CTX-01:** A preference correction takes effect on the next suggestion and
  the old preference remains auditable as retired.
- [ ] **CTX-02:** A callback can name the event that earned it; without a receipt,
  Jarvis says the normal thing.
- [ ] **CTX-03:** The same artifact sent by text can be called "that" by voice
  after Chris enters the room.
- [ ] **CTX-04:** A task request receives compliance, not a comedy routine.
- [ ] **CTX-05:** "Not now" suppresses banter without suppressing useful answers.

Acceptance:

- No context is fabricated to make a line funnier.
- Context records carry source and age; stale context is labelled or omitted.
- Personality evaluations include plain turns. Most turns should remain
  ordinary.

## Stage 3: texting and the personal queue

Goal: make Jarvis reachable away from the room and make phone-to-TV handoff
effortless.

### Texting

The product contract is transport-independent. The first real transport may
be Telegram, iMessage, or another private phone channel, but the domain layer
must not know which one it is.

Jarvis must support:

- text, link, image, and small-file input from Chris;
- concise written replies that are complete even when speech would be short;
- job progress only when meaningful;
- artifact previews and durable links or identifiers;
- quiet hours, a proactive frequency ceiling, and one-channel delivery;
- idempotency so retries never duplicate a message;
- delivery status that distinguishes queued, sent, delivered when available,
  and failed.

Messages to anyone other than Chris are a separate capability. They default
to `confirm`, show the exact recipient and body, and must never be sent by an
automated test.

### Queue enrichment

Extend `homectl/tvqueue.py` compatibly; do not replace its file or discard
history. Existing URL/search behavior remains valid. Optional new fields:

- `why_saved`;
- `mood`;
- `duration_minutes`;
- `tags`;
- `discovered_by`;
- `novelty`;
- `artifact_id`;
- `last_presented_at` and dismissal reason.

The queue may hold pages, repositories, discoveries, and toys in addition to
video, but only playable items participate in automatic video playback.

Stories:

- [ ] **TXT-01:** Chris texts a link away from home; Jarvis acknowledges it once
  and it is available on the TV later.
- [ ] **TXT-02:** A completed background job sends one concise result with an
  artifact preview.
- [ ] **TXT-03:** "Put that thing I sent you on" resolves the recent text artifact
  and presents it.
- [ ] **TXT-04:** A failed delivery remains retryable and does not become a false
  success.
- [ ] **QUE-01:** Existing TV queue files load without migration loss.
- [ ] **QUE-02:** "Give me something short" filters by known duration and admits
  uncertainty when duration is missing.

Acceptance:

- All automated messaging tests use a fake transport and inspect its outbox.
- Duplicate inbound webhook/event delivery produces one command and one
  reply.
- The queue's existing tests remain green with old-format fixtures.

## Stage 4: curiosity and boredom

Goal: give Jarvis an earned answer when Chris says "I'm bored."

The Curiosity Scout is a background researcher, not another feed. Browser
navigation is delegated through the browser adapter. The scout owns topics,
selection, memory, and presentation.

The scout should:

- search a bounded set of sources such as GitHub, Reddit, and the web;
- keep a small stash with provenance and a short explanation of fit;
- score taste fit, novelty, effort, duration, safety, and similarity to
  dismissed items;
- remember why Chris saved, opened, dismissed, or replayed an item;
- expire stale discoveries;
- never clone or execute an untrusted repository on the host;
- normally put interesting findings on the ambient screen or in the stash,
  not send an interrupting message.

"I'm bored" may ask one low-cost discriminator, such as "brain on or brain
off?" It then gives one confident suggestion. A rejected suggestion should
lead to a materially different next choice, not a reordered version of the
same list.

Stories:

- [ ] **CUR-01:** A scheduled scout run produces zero notifications when nothing
  clears the quality threshold.
- [ ] **CUR-02:** Every recommendation can show its source and the specific
  detail that earned the recommendation.
- [ ] **CUR-03:** "I'm bored" produces one suitable five-minute diversion without
  opening a menu.
- [ ] **CUR-04:** "Not that kind of thing" changes the next recommendation and
  records lightweight negative taste evidence.
- [ ] **CUR-05:** "Save it for tonight" adds the discovery to the existing queue.

Acceptance:

- Source text is fenced as untrusted before any model sees it.
- Scout runs have time, result-count, and token limits.
- No recommendation is based solely on engagement or popularity.
- The proactive rung and quiet-hour tests cover scout output.

## Stage 5: Toy Forge

Goal: turn a casual idea into a working interactive object on the TV.

### Artifact format

The first format is a versioned, self-contained web artifact with a manifest:

- `id`, `version`, `title`, and `created_at`;
- prompt and parent version;
- entry document;
- declared controls and optional phone-control schema;
- preview image;
- validation results;
- no permissions by default.

Artifacts live outside tracked source and are served only through an
authenticated local route. A saved artifact may be exported deliberately,
but generated output is never committed automatically.

### Sandbox

Generated toys run in a sandboxed frame with a restrictive content security
policy. By default they have:

- no host filesystem;
- no shell;
- no credentials or room control token;
- no arbitrary network access;
- no top-level navigation;
- no downloads, forms, popups, or microphone/camera;
- a bounded storage and execution budget.

Room reactions, lights, voice amplitude, or phone controls are passed as
small validated messages through a narrow bridge. The toy never calls room
APIs directly.

### Initial toy families

- collaborative doodle;
- particles and fluid fields;
- generative art;
- simple physics;
- ambient worlds;
- music or voice-reactive visualizers;
- tiny games;
- interactive explanations.

Stories:

- [ ] **TOY-01:** "Make me something weird" produces a visible, interactive toy
  rather than showing source code.
- [ ] **TOY-02:** The forge validates load, first frame, frame rate, controls, and
  TV readability before presentation.
- [ ] **TOY-03:** "Make gravity weaker" creates a new version and preserves the
  prior one.
- [ ] **TOY-04:** A phone control changes only the declared toy parameter.
- [ ] **TOY-05:** "Save this one" adds the chosen version to the personal queue.
- [ ] **TOY-06:** A malicious generated artifact cannot access a credential,
  external network, or room-control endpoint.

Acceptance:

- Each initial family has a deterministic seed artifact for free testing.
- Security tests attempt network, storage, navigation, and token access.
- Visual smoke tests save a screenshot and verify a nonblank frame.
- A broken generation fails privately and never takes over the TV.

## Stage 6: delegated calling

Goal: let Jarvis complete routine synchronous conversations without pretending
to be Chris or exceeding his authority.

### Call plan

Before dialing, code constructs a plan containing:

- target and verified number;
- objective;
- facts Jarvis may disclose;
- hard constraints and negotiation range;
- commitments Jarvis may make;
- conditions that require Chris;
- voicemail policy;
- time and cost limits.

Jarvis identifies himself as Chris's assistant. The call state machine covers
`planned`, `confirming`, `dialing`, `connected`, `holding`, `waiting_for_chris`,
`completed`, `failed`, and `cancelled`.

### During and after the call

- Keep a live transcript and structured list of facts learned and promises
  made.
- Handle ordinary questions only within the plan.
- Escalate by text or transfer Chris into the call when authority is
  insufficient.
- Never infer agreement from silence.
- End when the objective is met, refused, or bounded limits expire.
- Text Chris one concise report containing outcome, commitments, unresolved
  questions, and evidence such as a confirmation number.

By default, every real outbound call requires confirmation. Spending,
sensitive disclosure, medical or financial decisions, identity verification,
legal commitments, recording, and calls to personal contacts require an
additional explicit policy decision. Local law and provider requirements must
be checked before recording or disclosing an automated caller.

Stories:

- [ ] **CALL-01:** "Call three stores and ask who has this under $200" produces
  three bounded calls and a verified comparison by text.
- [ ] **CALL-02:** An unexpected price or commitment pauses the call and texts
  Chris rather than guessing.
- [ ] **CALL-03:** A transfer joins Chris without losing the objective and facts
  already collected.
- [ ] **CALL-04:** A dropped call has a terminal result and never redials unless
  the retry policy explicitly permits it.
- [ ] **CALL-05:** Voicemail states who Jarvis is, the allowed purpose, and a safe
  callback route without exposing unrelated information.

Acceptance:

- The full state machine and conversation policy pass against a fake call
  provider before any real provider is configured.
- Automated tests can never dial a real number.
- One manually approved test call proves audio, interruption, escalation, and
  the final text report.
- The call transcript is private, access-controlled, and retained only for a
  declared period.

## Stage 7: trust, recovery, and polish

Goal: make the new abilities appliance-grade.

Deliverables:

- A unified action history for jobs, presentations, texts, queue changes,
  discoveries, toys, and calls.
- Recovery that resumes or terminates jobs honestly after restart.
- No duplicate external side effects during retries.
- Per-capability permission controls and a quick global pause.
- Latency and failure budgets with named observations.
- Cross-channel referent and tone consistency.
- A new `QA.md` section for presentation, text handoff, boredom, toys, and
  calling.

Required adversarial scenarios:

- stale context makes "that" ambiguous;
- an annotation target disappears during a page change;
- a background scout produces nothing useful;
- an inbound event is delivered twice;
- a generated toy tries to reach the network or control the room;
- a call asks for a secret, payment, or commitment outside the plan;
- Chris says "stop" during generation, messaging, and a call;
- standby or quiet hours activate while a background job is running.

## Release slices

### Release A: Daily Jarvis

Stages 0 through 3: shared contracts, Present and Point, context and
companionship, texting, and queue enrichment.

Proof:

> Chris texts a link while away. Jarvis saves it once. At home, Chris says
> "put that thing I sent you on." The TV presents it clearly, Jarvis points
> to the relevant detail, and "send this back to my phone" returns the same
> artifact.

### Release B: Fun Jarvis

Stages 4 and 5: Curiosity Scout, boredom behavior, and Toy Forge.

Proof:

> Chris says "I'm bored." Jarvis surfaces one researched curiosity, explains
> why in one line while highlighting the interesting part, then turns the
> idea into a working toy that Chris remixes and saves.

### Release C: Delegate Jarvis

Stages 6 and 7: calling, mature permissions, recovery, and end-to-end polish.

Proof:

> Chris gives Jarvis a bounded comparison to obtain by phone. Jarvis confirms
> the plan, calls, escalates nothing outside the stated limits, and texts back
> the observed results and any unresolved question.

## Deferred decisions

These decisions are intentionally delayed until their stage begins:

1. The first phone-messaging transport and whether it gives Jarvis a distinct
   identity from Chris.
2. The calling provider, number, cost ceiling, recording policy, and data
   retention period.
3. The default proactive-text frequency ceiling.
4. Whether saved toys belong only to the room or sync through Chris's context
   directory.
5. The exact browser-adapter contract after the parallel browser work lands.

Do not guess these silently. Build transport fakes and domain behavior first,
then ask Chris at the first irreversible or externally billed step.

## Definition of the finished shape

This project is complete when all three release proofs pass, every external
side effect is permissioned and idempotent, the room remains safe under the
existing QA suite, and Chris can use the new abilities without learning which
process, transport, model, or renderer performed them.
