# Handoff: the room camera

Updated 2026-09-08, late. This is the current handoff. The "next shape"
handoff that was current on 2026-09-02 is retained below it, and the
completed learning-loop handoff below that.

## Read this first: one thing is still switched off

- **BurseStage is unloaded.** Chris asked for the stage off the TV so he
  could reach System Settings on the Mini, and it has not been put back.
  `ssh mac-mini "launchctl load ~/Library/LaunchAgents/com.chris.burse-stage.plist"`.
  It was unloaded WITHOUT `-w`, so it is not disabled and that one command is
  the whole job. The TV is shared: ask him before you run it.

Camera alerts are ON since 2026-09-08 23:48, with both his phones as the
presence key. `var/cam/home` is gone and the two temporary `.env` values
(`GUARD_SEGMENT_S`, `GUARD_STATS_PERIOD_S`) are back at 600 and 60.

## Goal

Chris asked for two things: the StreamCam recording the bedroom 24 hours a
day with footage erased after two days, and a phone alert when something
moves while he is out. He chose 1080p HEVC after being shown the disk cost.

## Current progress

Done and deployed. Six commits, **none pushed**; a push is a deploy in this
repo, so pushing is Chris's call. 2f71756 is the fix that made the footage
real, and 6a352fb put the clips in the phone app (deployed by `scp` of
`server.py` and `web/index.html`, then `launchctl unload`/`load` of
`com.chris.homectl`, at 00:06 on 2026-09-09).

- **The phone plays the clips.** Room tab, the Camera cell under Light
  show: one line from `status.json`, then a sheet with the snapshot, why he
  counts as home, and the clips newest first. Tap one and it plays in
  place. Three read-only routes behind the usual token or Google login:
  `/cam`, `/cam/snap.jpg`, `/cam/clip?name=` (HTTP ranges, streamed a
  megabyte at a time; Safari asks for two bytes first). A clip name is the
  only thing the phone sends back, and a strict pattern is all it may say.
- **Chrome under the browser extension plays no `<video>` at all**, not even
  the orb. Do not debug the player there. AVFoundation says the clips are
  playable (30 s, 30 fps), and that is the iPhone's own answer.
- **One unrelated test fails after midnight:**
  `test_idle_shapes_wait_their_turn ... does_not_come_round_again`, on the
  untouched tree too. It picks "today's" topics and the date rolled over.

- One ffmpeg on the StreamCam with three outputs off the single capture: the
  HEVC archive in ten minute segments, a 160x90 grey PGM for motion twice a
  second, and a 960 wide JPEG for the alert picture once a second.
- A pruner deletes clips older than 48 hours, every minute.
- Movement while nobody is home sends a Telegram message with the picture,
  reusing the token pair `watchdog.py` already had. One alert per five
  minutes, six an hour, and deliberately no quiet hours.
- Presence is a slow guess: either of his phones answering on the LAN, or a
  conversation in the room, or `var/cam/home`, and none of them for ten
  minutes before anything is sent.
- Running on the Mini as the LaunchAgent `com.chris.jarvis-guard`, deployed
  by hand with `scp` to `~/apps/homectl/guard.py`.
- 1,774 tests, 43 in `tests/test_the_room_keeps_two_days_of_itself.py` and
  24 in `tests/test_the_footage_reaches_the_phone.py`.

Measured after the fix, in a lit room with Chris in the chair:

| clip length | frame rate | disk | two days |
|---|---|---|---|
| 30.000 s, 900 frames | 30 fps | 0.84 Mbps | 18 GB |

Chris was told 22 GB. The measured figure is under it.

## The clock fault, solved

`ffprobe` read the first clips as `avg_frame_rate=1000000/1`, a two minute
clip lasting 14 ms. It was one missing flag. The archive output had no
`-r`, so ffmpeg took the input's frame rate guess, and avfoundation cannot
make one: probing sees a single 3 MB nv12 frame inside its 5 MB budget,
logs "not enough frames to estimate rate", and the guess falls back to the
1/1000000 timebase. ffmpeg then filled every gap between real frames with
duplicates until VideoToolbox choked at about 110 fps.

That one fault was every symptom: the useless timeline, segments that never
rolled, and the two small outputs each writing one frame and starving
behind the storm. The four dead ends of the earlier evening (`fps=2`,
`-r 2 -fps_mode cfr`, wallclock timestamps, `-b:v` alone) were all
downstream of it and measured nothing. `-r 30` on the archive fixed all of
it, and a test now insists every output carries its own `-r`.

The camera delivers about 13 real frames a second in the evening light and
ffmpeg pads to 30 (`dup=` climbs by ~17 a second in the stats line). That
is the StreamCam's auto exposure, it is fine for a security archive, and
nobody should spend an evening on it.

## What worked

- **Running through `JarvisAgent.app`.** Only that bundle can open the
  camera.
- **Defining "recording" as a clip that grew in the last minute**, never as
  a live ffmpeg.
- **`ffprobe` on a finished clip** is the health check:
  `-show_entries stream=avg_frame_rate,duration -count_packets`. A 30 s
  clip must say 30 s.
- **Pulling frames out of the archive** to see the room:
  `ffmpeg -i clip.mp4 -vf "select=not(mod(n\,600)),scale=480:-2" -fps_mode passthrough /tmp/f_%03d.jpg`
  over ssh, no camera involved. The picture was always real; the
  duplicates were ffmpeg's.
- **`launchctl load` and `unload`** over ssh, without `-w`. Give the unload
  about 8 s before the load, or the new guard starts while the old one is
  still in its stop wait.
- **mDNS reverse lookup** to name a phone:
  `dig -x 192.168.1.162 @224.0.0.251 -p 5353` from the Mini answers
  `Chriss-iPhone.local.` in one line.

## What did not work

Do not spend the evening measuring these again.

- **`launchctl bootstrap` and `launchctl kickstart` over ssh.** Both fail
  with "125: Domain does not support specified action". `load` and `unload`
  work.
- **Opening the camera from ssh, at all.** ffmpeg opens the device, reports
  no error, and writes a zero byte file forever at 0.0% CPU. Every camera
  experiment goes through the LaunchAgent.
- **A one-shot `ffmpeg -f avfoundation` capture by hand.** It hangs and
  keeps holding the camera after the shell is gone.
- **Trusting SIGINT to stop ffmpeg.** The restart that deployed the fix left
  the old, wedged ffmpeg holding the camera for twenty minutes as an orphan
  of launchd, at 17% CPU, beside the new one. Only SIGKILL moved it.
  `stop()` now asks once, waits 5 s, then kills, and logs which it took;
  `start()` kills any stray ffmpeg on the camera that writes into our clips
  folder. After any restart, `pgrep -fl "ffmpeg.*avfoundation"` on the Mini
  must show exactly one pid, the one in `status.json`.
- **`mpdecimate` as a "is the picture frozen" test.** It kept 7 of 14,507
  frames of a real, still room, because a still room with sensor noise is
  below its threshold. Look at frames instead.

## The two questions, answered by measurement

- **Which phone is his: both.** `192.168.1.162` is `Chriss-iPhone.local`
  (MAC `c6:49:ff:d6:f2:01`) and `192.168.1.218` is `Chriss-iPhone-Air.local`
  (MAC `52:6c:5b:4b:bc:01`). Both MACs are in `GUARD_HOME_DEVICES` on the
  Mini's `.env`. `192.168.1.174` is someone else's iPhone. **The question
  left for Chris:** does he carry both? A phone that stays home keeps the
  guard thinking he is home, and alerts never fire. `home_because` in
  `status.json` names which device answered, so the log will show it.
- **Where the TV sits in the frame: it does not.** The camera sees the
  chair, the closet, the dresser and the edge of the bed, with something
  pink close to the lens on the left. `GUARD_IGNORE` stays empty. If the
  camera moves, pull `var/cam/snap.jpg` and look before an empty apartment
  sends alerts all afternoon.

## Next steps

1. **Put BurseStage back**, with Chris's say so.
2. **Push when Chris asks.** Six commits are waiting. The Mini already runs
   all of it by `scp`, so the push changes nothing in the room.
3. **Watch the first day of alerts.** `status.json` carries `last_alert`
   and `alerts_this_hour`; `guard.log` has the reason for each one. A
   false alert means the presence guess failed (a phone dropped off WiFi
   for ten minutes), and `AWAY_AFTER_MIN` is the knob.
4. **Optional:** the stats line in `guard.log` is `\r` separated, so the
   log is one enormous line a day. `tr "\r" "\n" < guard.log` reads it.

## How to verify

```
.venv/bin/python -m unittest discover -s tests -t .        # 1750, ~2 min
ssh mac-mini "cat ~/apps/homectl/var/cam/status.json"      # the eye's report
ssh mac-mini "pgrep -fl 'ffmpeg.*avfoundation'"            # exactly one pid
ssh mac-mini "cd ~/apps/homectl/var/cam/clips && /opt/homebrew/bin/ffprobe -v error -select_streams v -show_entries stream=avg_frame_rate,duration -of flat \$(ls *.mp4 | tail -2 | head -1)"
```

`status.json` is the answer to every question about the camera: `recording`,
`home_because`, `brightness`, `motion_score`, the clip count and the
gigabytes on disk. Read it. Do not reason about what the camera ought to be
doing, and do not tell Chris a thing is recording because ffmpeg is alive.

`touch var/cam/off` stops recording outright, and that is the switch to
reach for if the answer to "is the camera on" ever has to be no.

---

# Handoff: Jarvis's next shape

Updated 2026-09-02. Superseded by the camera handoff above, and retained
because none of it is finished. The completed learning-loop handoff is
retained below for historical context.

## Goal

Build the staged product described in [spec.md](spec.md): exceptional screen
presentation and highlighting, deeper companion context, two-way texting,
an enriched personal queue, curiosity and boredom behavior, a sandboxed Toy
Forge, and delegated outbound calling with a text report.

Builder Jarvis is already built and is not part of this project. Browser
navigation is being implemented concurrently and is an integration dependency,
not work for this agent.

## Current progress

- [spec.md](spec.md) is the approved product and technical scope, including
  stories, acceptance criteria, release proofs, non-goals, and deferred
  external-provider decisions.
- [NEXT_SHAPE_HARNESS.md](NEXT_SHAPE_HARNESS.md) is the execution contract for Claude: source order,
  story loop, safety rules, verification ladder, permission checkpoints,
  browser coordination, and completion gates.
- No product code was changed for this roadmap.
- The current checkout was already dirty with parallel browser work when these
  documents were written. `git status` must be read before any implementation.

## What worked

- Treating the stage as Jarvis's visual faculty, rather than adding more
  dashboard screens.
- Treating highlighting as semantic state that speech and every renderer can
  share.
- Extending the existing journal, context layer, stage, Messages watcher, and
  TV queue instead of designing replacements.
- Keeping the Curiosity Scout above the browser adapter: the browser owns
  navigation; Jarvis owns selection, memory, presentation, and taste.
- Making external side effects fake-first, exact-action permissioned,
  idempotent, and independently observed.

## What did not work, and should not be repeated

- A greenfield roadmap incorrectly treated Builder Jarvis and the TV queue as
  missing. Both exist; read [design/CONTEXT.md](design/CONTEXT.md).
- The referenced video pulled the scope toward calendar, email, CRM, invoices,
  Drive, model switching, and broad SaaS integrations. Chris explicitly
  excluded those. Only texting and delegated calling were deliberately kept.
- Folding browser implementation into this plan would collide with active
  work and duplicate a separate product. Use [design/BROWSER.md](design/BROWSER.md)
  only to honor its adapter boundary.
- Do not test external communication by actually sending or dialing. The real
  provider and first live journey are permission checkpoints.

## Next steps

1. Read `CLAUDE.md`, `NEXT_SHAPE_HARNESS.md`, and `spec.md` in that order.
2. Inspect the branch, worktrees, dirty files, and recent commits. Do not touch,
   stash, reset, stage, or commit the browser agent's work.
3. Use a separate worktree/branch or wait for the browser changes to land.
4. Establish the development-profile baseline with targeted tests and the full
   unit suite.
5. Start with the first unblocked Stage 0 story. State the observable pass
   condition before editing and follow the story loop in
   `NEXT_SHAPE_HARNESS.md`.
6. Stop at the first provider, credential, live-message, live-call, room, or
   deployment permission checkpoint and ask Chris.

## Previous handoff retained for history

---

# Handoff: the learning loop, night shift

Updated 2026-09-01, replacing the backend-sprint handoff (that work deployed
on 2026-08-31). This is the task list for the overnight loop on the
`lessons` branch. Read [LEARNING.md](LEARNING.md) first; it is the design
this list builds, and its build order is the source of truth if the two
ever disagree.

## Hard rules for the night

- **Ring 0 only.** `JARVIS_PROFILE=dev`, the simulated room. Never `--real`,
  never `talk real`, nothing on the Mini, no audio out, no live sessions.
- **Commit on `lessons`, never push.** A push is a deploy into the bedroom
  Chris is asleep in. No exceptions, including "just docs".
- **`git add` explicit files only.** The worktree carries an untracked
  `.venv` symlink (the venv is borrowed from the main checkout); `-A` or
  `.` would stage it.
- **The suite gates every commit.** `.venv/bin/python -m unittest discover
  -s tests -t .` green, every time. `tools/panel_e2e.py` when a change
  touches the panel or stage paths (it needs the dev server up).
- **One step, one story commit,** with its test. Blocked twice on the same
  step: write the blocker here, move to the next step.
- **Do not touch:** `tools/exam.py`, existing tests (adding is fine),
  `launchd/`, `BurseStage/` signing, anything under `var/` in the main
  checkout.

## The night's steps, in order

1. **Report-only distill step.** `journal.distill` gains a lessons pass:
   feed `lessons.evidence(day)` and `lessons.catalog()` to the brain, parse
   `name: line` proposals, `lessons.observe()` each, honor retirements.
   Brain down = skip quietly. A `## Lessons` section lands in the journal.
   `LESSONS_INJECT` is read nowhere yet. Tests mock `ambient.brain`.
2. **Injection behind the flag.** `tools_here()` maps through
   `lessons.inject_all()` and the live system prompt gains
   `lessons.phrasebook()`, both only when `LESSONS_INJECT=1` in config ENV.
   Tests prove both states, and that TOOLS the module global never mutates.
3. **Dated log archives.** `convo._append` rotates into
   `var/archive/conversation-<stamp>.jsonl` instead of overwriting one
   `.jsonl.1`. Learning needs history older than 8 MB.
4. **The fast lane writes a turn.** The `ears.py` fast path (`fast_home`)
   dispatches without a convo row, so the quickest actions are invisible
   to learning. Minimal, tested; this file runs the Mini's ear, so smallest
   possible diff.
5. **Outcome grading v1.** `lights.set_light` reads back the one light it
   set (the sim answers in dev) and returns `observed` beside `applied`,
   so the turn row carries what the room did, not what the API said.
   Deepest shared thing: both doors already call `lights.set_light`.
6. **Stretch: fixer scaffolding.** `tools/fixer.py` mechanical guards only:
   numstat checks (no deletions under tests/, scorer files untouched),
   diff cap, forbidden paths, review-branch naming. No headless sessions
   run tonight; guards get unit tests.

## Found live during the night, 02:20

The ~midnight push restarted the Mini's daemons, which un-muted the room
while Chris slept. At 02:15 a live session answered his "Good night" with
"Lights and TV are off" and ran **zero tools** (`tools: []`, flag
`interrupted`, t=1788246925 in the Mini's log): the claim without the act,
in the wild. Gated on request: lights off (read back), TV off + locked,
`power.json` off (by "claude: chris sleeping"); Chris re-enables from the
phone panel. Two fixes this suggests: a said-off-but-ran-nothing turn is
exactly the mismatch evidence rung 1 now records, and an interrupted
good-night should still finish its tool calls.

## Morning report, 2026-09-01

All six steps landed, stretch included, one commit each with its test.
Nothing blocked. Rebased onto main at `78dfa4b` (the silent-run session's
8 commits) with no conflicts; the merged suite is 791 green. Nothing was
pushed.

Review first, in this order:

1. `git log --oneline main..lessons` — eleven story commits.
2. [LEARNING.md](LEARNING.md) build order — steps 1-3 struck, 4 half done
   (lights read-back in; music and TV still open).
3. The 02:20 section above — the un-mute, the claim-without-act turn, and
   the gates now holding your room. Flip Jarvis back on from the phone
   panel when you are up.
4. Decide the merge: fold `lessons` onto main when you are happy, then a
   push deploys it. `LESSONS_INJECT` stays off either way until you have
   read a week of `## Lessons` sections in the journal.

## State when the night started

`lessons` branch at `c915adf`, 711 tests green. LEARNING.md reconciled with
the Codex review (record broadly, promote narrowly; evidence grades;
promotion by evidence; fixer on review branches). `homectl/lessons.py`
built and tested: observe/retire/lines/catalog, inject/inject_all,
phrasebook, evidence with corrections. Nothing wired into the room yet.

# Handoff: the next shape, Stage 0

Started 2026-09-02 on branch `claude/stage-0-story-loop-b0167e` (worktree
`.claude/worktrees/stage-0-story-loop-b0167e`). The contract is
`NEXT_SHAPE_HARNESS.md`, the scope is `spec.md`. Both still live uncommitted
in the main checkout beside the browser agent's dirty files, so this branch
does not carry them yet.

## Rules that held this session

- `JARVIS_PROFILE=dev` only. Nothing pushed, nothing on the Mini, no TV.
- The browser agent's dirty paths in main (`server.py`, `homectl/live.py`,
  `homectl/browse.py`, `mcp_server.py`, `homectl/pilot/`, the Swift panel
  files, `ui/src/bridge.js`, `web/os.html`, `tools/panel_e2e.py`) are not
  edited here. Stage 0 stays in new modules and new tests.
- `git add` explicit files only. The worktree carries an untracked `.venv`
  symlink to the main checkout's venv.

## Story log

### CORE-01: a background job survives a server restart and can be queried

Selected 2026-09-02. Observable promise: a job Jarvis started before the
server died is still there, with the same id, state and progress, when the
server comes back and is asked what is running. A job whose deadline passed
while nobody was watching does not read as `running`; it reads as `failed`
with the reason `deadline`.

- Seam: none exists. The nearest conventions are `initiative.log` (an
  append-only JSONL in `var/`) and `timers.py` (state that outlives the
  daemon). `homectl/jobs.py` is new and follows both.
- Files: `homectl/jobs.py`, `tests/test_a_job_survives_a_restart.py`.
- Waiting: the read-only `/jobs` HTTP route for the phone panel needs
  `server.py`, which the browser agent holds dirty. The domain function is
  the door for now; the route is one lambda once that work lands.
- Side effects: none. No transport, no room.

Landed 2026-09-02. `homectl/jobs.py` is an append-only JSONL ledger
(`var/jobs.jsonl`) with the shared event envelope (`event_id`, `job_id`,
`event`, `at`, `seq`, `payload`), a transition table, deadline expiry by a
real `failed` event, event_id replay as a no-op, and a bounded rewrite.
`jobs.apply` is the one function every door goes through; `get`,
`list_jobs` and `active` are the reads.

Observed: process A wrote a scout job (started, progress 2 of 3) and a call
job with a one-second deadline. Process B, a fresh interpreter, read the
scout job `running` with the same id and progress, and the call job
`failed` with reason `deadline`, matching the last line of the ledger file.

Proof: `tests/test_a_job_survives_a_restart.py` (17 tests, every allowed and
refused transition), neighbours `test_initiative` and
`test_the_log_keeps_its_history` green, full suite green (see commit).

Not done here: the `spec.md` checkbox. That file is untracked in the main
checkout, so this branch cannot tick it; tick CORE-01 when the spec lands.
The `/jobs` route still waits on `server.py`.

Next: CORE-02, replaying the same completion event does not send or store a
result twice. The ledger side is already idempotent by `event_id`; the story
needs the result-delivery side (a fake outbox) and its proof.

### CORE-02: replaying the same completion event does not send or store a result twice

Selected 2026-09-02. Observable promise: when a job finishes, Chris gets one
written result. If the finish arrives twice (a worker retried, a process
restarted and replayed its last step, a webhook delivered again), he still
gets one message and the ledger holds one result.

- Seam: `jobs.apply` already treats a repeated `event_id` as a no-op. The
  missing half is delivery. `initiative.notice` at rung 3 "hands back" text
  to Burse because homectl has no message transport of its own; the real
  transport is deferred decision 1 in `spec.md`. So the story adds the
  transport-independent outbox with a fake transport, and one function that
  finishes a job and reports it, which every door will call.
- Files: `homectl/messaging.py` (outbox, fake transport, dev-mode refusal
  of real transports), `homectl/results.py` (finish and report),
  `tests/test_a_result_is_sent_once.py`.
- Side effects: none. The fake transport is the only one that can load in
  dev, and there is no real one to load.

Landed 2026-09-02. `homectl/messaging.py` is the outbox (`var/outbox.jsonl`,
append-only, keyed by idempotency key, states sending/sent/delivered/failed/
uncertain) with `FakeTransport` (modes ok, fail, timeout, uncertain) and a
`transport()` loader that gives dev the fake only and refuses any real name.
`REAL_TRANSPORTS` is empty on purpose: deferred decision 1. `homectl/results.py`
has `finish(job_id, result, error, event_id)`, the one door for "this job
ended", which writes the ledger then the outbox under one key.

Observed: process A finished job `msg-42` and the fake transport sent one
message with receipt `fake-1`. Process B, a fresh interpreter, replayed the
same finish: `replayed=True`, the same record came back, B's transport sent
nothing, the outbox holds one record and the ledger one completed event.

Proof: `tests/test_a_result_is_sent_once.py` (15 tests: replay, fresh event
on a finished job, crash between ledger and outbox, fail/timeout/uncertain,
explicit retry, restart, envelope, dev-mode refusal). Full suite green.

Not done: quiet hours and the proactive ceiling on job results belong to
TXT-01/TXT-02; nothing reads `initiative.ceiling()` here yet. No door calls
`results.finish` yet because no job kind exists; the first one arrives with
Stage 3 or 4.

Next: CORE-03, "stop" reaches the active job without waiting on a model.

### CORE-03: "stop" reaches the active job without waiting on a model

Selected 2026-09-03. Observable promise: Chris says "stop" while a job is
running; the job ends as `cancelled` by him within a second, its worker
thread lets go at once, and no model was asked anything on the way.

- Seam: the fast lanes. `server._fast_intent` already stops the light show,
  the music and a running scroll with regexes and no model; the ear's
  `END_WORDS` end a conversation the same way. A job needs the same door.
- Files: `homectl/jobs.py` gains `stop()` (cancel every live job by a
  ledger write, wake every in-process worker) and the worker contract
  (`watch`, `should_stop`); `homectl/voice_intents.py` gains
  `is_stop_command`, the regex the lane will use;
  `tests/test_stop_reaches_the_job.py`.
- Waiting: the one line in `server._fast_intent` that calls `jobs.stop()`
  needs `server.py`, which the browser agent holds dirty. The ear's
  `_fast_dispatch` posts to a server route for the same reason.
- Side effects: none.

Landed 2026-09-03. `jobs.stop(by, job_id=None)` cancels every live job (or
the one named) by a ledger write and sets the in-process signal from
`jobs.watch(job_id)`; `jobs.should_stop(job_id)` is the cheap cross-process
read a worker makes between steps. Completion, failure and the deadline
sweep free watchers too. `voice_intents.is_stop_command` is the
whole-utterance regex for a bare "stop"/"cancel that"/"stop the search",
and it leaves "stop the music", "stop talking", "stop scrolling" and "stop
following the screen" to the lanes that already own them.

Observed: process A polled its job every 100 ms; process B heard "Jarvis,
stop.", recognised it as a stop command, and `jobs.stop` returned in under
a millisecond; A let go on its next poll with state `cancelled`, by chris.
No model was reachable in the test (brain patched to raise).

Proof: `tests/test_stop_reaches_the_job.py` (10 tests). Full suite green.

Still waiting: the one line in `server._fast_intent` that calls
`jobs.stop(by="chris")` when `is_stop_command` matches and `jobs.active()`
is not empty. Until then a spoken stop reaches the music and the light show
but not a job, because no job kind exists yet either.

Next: CORE-04, an approval is valid only for the exact action shown to Chris.

### CORE-04: an approval is valid only for the exact action shown to Chris

Selected 2026-09-03. Observable promise: Chris says yes to one exact thing
(this recipient, this body; this number, this plan). That yes lets exactly
that action through, once, for a short while. Anything else, a changed
word, a different recipient, a second attempt, a yes from someone else, or
a yes that has gone stale, comes back as "confirm" again, and the model
never gets to decide otherwise.

- Seam: the browser agent's `homectl/pilot/policy.py` (uncommitted in main)
  owns browser click tiers, the yes words and the buy caps. Nothing owns a
  fingerprinted, expiring, single-use approval that every capability can
  share, which is what spec.md's "permission decision" is. `homectl/
  permissions.py` is that, and the pilot's ceremony can hand its yes to it
  later through the adapter. `tvqueue.clear(confirm=True)` keeps its shape.
- Files: `homectl/permissions.py`, `tests/test_a_yes_is_for_one_action.py`.
- Side effects: none.

Landed 2026-09-03. `homectl/permissions.py`: `POLICY` (allow/confirm/deny
per capability, unknown is deny), `fingerprint(capability, action)` (sha256
of the canonical action, key order does not matter, one character does),
`decide` (read only), `use` (the decision at the moment of acting; an allow
that rests on a yes consumes it), `approve` (Chris only, TTL 120 s default,
600 s cap; anyone else is refused and the refusal recorded), `revoke`,
`pending`. Record in `var/approvals.jsonl`, append-only, bounded, and a
rewrite never drops a live yes.

Observed: process A asked about a text to another number, got `confirm`
with the exact recipient and body to show, and recorded Chris's yes for it.
Process B used it once (`allow`), then got `confirm` for the same action
("the yes was already used"), for a one-character change in the body, and
for another recipient. The file reads approved, used, decided x4.

Proof: `tests/test_a_yes_is_for_one_action.py` (17 tests). Full suite green.

Integration note for the browser agent: the pilot's ceremony keeps its yes
words and buy caps; when it lands, the order read from the review page is
the `action`, `approve` takes the yes, `use` guards the click.

## Stage 0 gate, 2026-09-03

Four stories, four commits, each with its test. Full suite 1400 green
(baseline was 1341). `QA.md` section 16 holds the human checks.

A connected journey across three interpreters (the daemon "dying" between
them): Chris asks for a text to Megan, gets `confirm` with the exact body,
says yes; a text job and a scout job start; after the restart both read
`running`; "Jarvis, stop the search." is a stop command and cancels the
scout only; the text's yes is used once and the job finishes with one
outbox message, receipt `fake-1`; after the second restart the replayed
finish sends nothing, the same text needs a new yes, and the ledger reads
scout cancelled by chris, text completed.

Open, and why:

- **Read-only status endpoints** (`/jobs`, `/jobs/<id>`, `/outbox`,
  `/approvals/pending`) and the fast-lane line for "stop" wait on
  `server.py`, which the browser agent holds dirty. Each is one lambda in
  the route table once that work lands. Until then the phone panel cannot
  see a job, so QA section 16 cannot be run.
- **Fake calling transport**: not built. No Stage 0 story uses it and the
  call state machine is Stage 6; building it now would be infrastructure
  with no accepted story, which the harness forbids. It ships with CALL-01.
- **`spec.md` checkboxes**: `spec.md` and `NEXT_SHAPE_HARNESS.md` are
  untracked in the main checkout, so this branch does not carry them and
  cannot tick CORE-01 to CORE-04. Tick them when the spec is committed.

Next: Stage 1 starts with VIS-01, "put that on screen" selects a layout and
keeps the prior screen in history. Its seam is `homectl/stage.py` and the
display tool, both clean here. Read `design/PRESENCE.md` and the stage
section of `ARCHITECTURE.md` first. Stage 0's endpoints and the stop lane
are the first things to wire once `server.py` is free.
