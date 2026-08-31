# Handoff: backend fix sprint deployed, kernel next

Updated 2026-08-31. Codex finished the backend work Claude left in progress;
Claude reviewed, committed, and (with Chris's approval) **pushed and deployed
it to the Mini the same day**. Read this before touching the worktree, then
continue at **Next steps**.

## Goal

Make Burse robust enough to live on the TV full time. The full audit is at
https://claude.ai/code/artifact/6ca5ad82-b4e3-4530-8f95-b6d97bfe85ff and in
memory (`jarvis-audit-2026-08-30`). The agreed order was Tier 0 (safety), Tier
1 (one screen), backend reliability, then the kernel.

Chris redirected on 2026-08-31 to **backend functionality first**. The UI must
work, but visual polish is not the current task. This is saved in memory as
`backend-first-simple-ui`.

## Current progress

### Committed by Claude, not pushed

Eight commits from `801325d`. A push is a deploy.

- **Tier 0:** page/API/ears token gate; empty token is loopback-only; failed
  Live sessions fall back to the local pipeline; standalone watchdog and
  launchd plist; hardened post-receive deployment; Swift lifecycle recovery.
- **Tier 1:** `/stage`, `/tv`, and `/os` all serve the one built React OS.
  Stage state persists, every drawn version is acknowledged, and the native
  report carries observed draw state.

### The backend hardening batch (written by Codex, reviewed and committed)

1. **Every local ask reaches the conversation log.** `server.ask()` wraps the
   old router in `convo.Turn`, records heard and answered text, warnings,
   errors, and the final source such as `ask/fast-path`. Local playback is
   marked `timed=False`: the synchronous router returns after playback, so
   pretending that moment was the first spoken word would poison latency
   data. A contract test pins `session="ask/fast-path"` without writing into
   the real ignored conversation log.

2. **The speaking gate recovers after a killed utterance.**
   `speech._mark_speaking()` now returns success and reports a write failure
   once per process. `server.main()` clears an obviously provisional
   `speaking_until` more than ten seconds in the future, preventing the old
   two-minute deaf period after a mid-playback restart.

3. **Shared state mutations are cross-process transactions.**
   `homectl/config.py` combines a process-local `RLock` with `fcntl.flock` and
   exposes `mutate_state()`. Every current direct read/modify/write caller was
   migrated, including nested speaker IP state, attention, expression state,
   presets, TV brightness restoration, and Claude cooldown state.
   `write_state()` remains for intentional full replacement; do not pass it a
   previously read/stale dictionary.

4. **The Govee quota cannot be overspent by a race.** The limit check and
   increment happen inside the same state transaction. A concurrency test
   sends 20 attempts at a seven-call budget and proves exactly seven succeed.

5. **Stale room truth says it is stale.** `_room_snapshot()` labels cached
   data `STALE`, includes its age, schedules a refresh, and both brain prompts
   say to use live home tools rather than trust stale data.

6. **Gemini Live has a monthly hard ceiling.** Set
   `LIVE_MONTHLY_CEILING_USD` in `.env`; unset preserves current behavior and
   zero disables new Live sessions. Invalid values fail closed. The check runs
   before importing the SDK, starting audio, or opening the network, so the
   Tier 0 early-failure path hands the wake to the local pipeline. `/costs`
   reports the ceiling, remaining dollars, and blocked state.

7. **The old QA socket leak is closed.** `tools/qa_actions.py` now calls both
   `shutdown()` and `server_close()`.

8. **Long-uptime contract coverage was added.**
   `tests/test_backend_hardening.py` covers four-process state contention,
   simultaneous Govee spending, stale snapshots, speaking-gate recovery,
   one-time write warnings, and the Live ceiling ordering.

### Verification

- `.venv/bin/python -m unittest discover -s tests -t .`
  - **580 tests passed** in about 28 seconds.
- `PYTHONWARNINGS=error::ResourceWarning .venv/bin/python -m unittest tests.test_action_surface -v`
  - **2 tests passed**, with the prior socket warnings gone.
- Changed Python files compile with `py_compile`.
- `git diff --check` is clean.
- No live E2E was run, no hardware was touched, and nothing was pushed or
  deployed.

### Worktree state

Clean. The backend batch is one commit on `main`, including
`tests/test_backend_hardening.py` and this file.

## What worked

- The existing story-named unittest contracts made safe backend refactoring
  practical without touching the room.
- Graphify plus a direct call-site search found every stale
  `read_state()`/`write_state()` cycle; migrating all of them avoided leaving
  quieter versions of the same lost-update bug behind.
- A process `flock` plus a thread `RLock` covers both daemons and the threaded
  HTTP server. Tests exercise both kinds of contention.
- Placing the Live cost check at the first line of `LiveSession.run()` reuses
  the already-tested local fallback rather than inventing another voice path.
- The dev profile and simulator kept Govee, TV, audio, and Stage hardware out
  of the test run.

## What did not work / traps

- Do not use a stale `config.read_state()` result with `write_state()`. Use
  `update_state()` for key merges or `mutate_state()` for deletes/nested edits.
- `flock` alone is not the thread contract; keep `_STATE_THREAD_LOCK` around
  the file lock.
- The local ask wrapper cannot honestly measure first-word latency because
  speech playback is synchronous below it. Keep `timed=False` unless the
  speech layer publishes a real start timestamp.
- A stale dev server may already own `:18130`. Before browser/dev testing, run
  `lsof -ti :18130 -sTCP:LISTEN` and kill only a local dev `server.py`.
- The TV is shared and the Mini was muted intentionally. Unit tests and the
  dev profile are safe; `tools/e2e.py` opens a paid Live session and room tests
  can seize the display.
- React hooks must remain above the `powerOn === false` early return in
  `ui/src/main.jsx`. The shared page token remains in `ui/src/token.js` to
  avoid the old `api.js`/`bridge.js` import cycle.

## Deployed 2026-08-31 (Chris approved the push)

All 8 commits are live on the Mini. Done that day:

- The hardened `tools/post-receive` hook is installed.
- `HOMECTL_TOKEN` was rotated on the Mini and in the laptop `.env`
  (the old token was LAN-readable since 08-26). Verified: no token = 401,
  new token = 200.
- `LIVE_MONTHLY_CEILING_USD=25` is set; `/costs` shows the ceiling active
  ($4.57 spent that day, $20.43 remaining).
- `WATCHDOG_TG_TOKEN`/`WATCHDOG_TG_CHAT` are set (reusing the telegram-claude
  bot and Chris's user id). `com.chris.jarvis-watchdog` is loaded and running.
- `BurseStage/build.sh` ran on the Mini; the binary is fresh. The re-sign is
  a new ad-hoc identity, so the mic grant may re-prompt when it next runs.
- A new "Ask Claude" `.shortcut` was generated with the rotated token and
  handed to Chris; he must import it on the phone and update any bookmarks
  to the new `?token=`.

**The room was left quiet on purpose.** Only `com.chris.homectl` (and the new
watchdog) run; `jarvis-ears`, `jarvis-brain`, `homectl-watcher`, and
`burse-stage` were already unloaded before the deploy (the 2026-08-30 mute)
and were NOT started. `var/watchdog.snooze` was touched so the watchdog holds
its notices; ~12 h after the touch it will start telling Chris the ears,
brain, and stage are down. When Chris unmutes the room, load those agents and
the watchdog goes green on its own.

## Next steps

1. **When Chris says to wake the room:** load `jarvis-ears`, `jarvis-brain`
   (currently disabled in launchd — investigate why before enabling),
   `homectl-watcher`, and `burse-stage`; expect one mic permission prompt for
   the rebuilt BurseStage; then the physical cold-start checks in `QA.md`.

2. **After the deployed backend is stable, begin the kernel phase without UI
   polish.** Use `ARCHITECTURE.md` as the target:
   - introduce one typed `World` snapshot and append-only event log;
   - give room, presence, session, and policy facts one owner and version;
   - migrate one fact family at a time while preserving current HTTP behavior;
   - build the capability registry that projects HTTP, MCP, Live, fast-path,
     and tests from one declaration;
   - then replace the stringly turn gates with one explicit turn machine.

## Rules for continuing

- Do not wake the TV or Mini without asking Chris.
- Do not push unless Chris explicitly approves deployment.
- Backend functionality before visual polish.
- Use the venv unittest command, never bare pytest.
- `tools/e2e.py` costs a Live session and touches room behavior.
