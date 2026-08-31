# Handoff: backend fix sprint complete, kernel next

Updated 2026-08-31. Codex finished the backend work Claude left in progress;
Claude reviewed and committed the batch the same day. Read this before
touching the worktree, then continue at **Next steps**.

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

## Next steps

1. **Choose the production Live ceiling with Chris.** The code is active but
   unlimited while `LIVE_MONTHLY_CEILING_USD` is unset. Add the agreed dollar
   value to the Mini's `.env` during deployment; do not guess it.

2. **Only after Chris explicitly approves a push/deploy:**
   - push the seven prior commits plus this backend batch;
   - on the Mini, install the hook with `tools/install-hook.sh`;
   - run `BurseStage/build.sh`;
   - copy and load the watchdog plist;
   - add `WATCHDOG_TG_TOKEN` and `WATCHDOG_TG_CHAT` to `.env`;
   - rotate `HOMECTL_TOKEN` because the previous token was LAN-readable;
   - regenerate the Siri shortcut with `mkshortcut.py`;
   - add the new `?token=` value to phone bookmarks;
   - perform the physical cold-start checks in `QA.md` only with permission.

3. **After the deployed backend is stable, begin the kernel phase without UI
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
