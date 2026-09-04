# The night shift

Chris sleeps. A loop on this laptop builds Jarvis until morning. Nothing it
does can reach the bedroom, the TV, the Mini, or a git remote.

## What runs

`night/run.sh` starts one headless Claude session at a time, each with one
role, in its own worktree (`~/dev/by-domain/personal/jarvis-night`, branch
`night/<date>`). After every session a shell script, not a model, checks the
work and keeps or throws it away.

The roles, in the order the night uses them:

1. **Scout** (first session): reads the code against the nine rules in
   `README.md` and Chris's ask, and rewrites `night/BACKLOG.md`: ranked items,
   each with a "done when" line.
2. **Build** (most sessions): takes the top unblocked backlog item, follows
   the story loop in `NEXT_SHAPE_HARNESS.md`, lands one commit with its test.
3. **Critic** (every fourth session): rereads the night's commits, hunts for
   fake proofs, silent failures and rule breaks, fixes or reverts.
4. **Wrap** (last session): writes the morning report in plain words.

## The fence (code, not prose)

- **No hands.** `--strict-mcp-config` with an empty MCP file, so the `home`
  tools do not exist in the session. No `.env` in the worktree, so no token.
- **No push.** Inside the worktree, git rewrites every GitHub and Mini URL to
  a path that does not exist, so push and fetch both die. `git push` is a
  denied command as well. The main checkout's remotes are untouched.
- **No room.** `ssh`, `scp`, `launchctl`, `osascript`, `say`, `afplay`,
  `open`, `kill` are denied. Tests run in `JARVIS_PROFILE=dev`.
- **Other agents' files.** Main's uncommitted work is snapshotted onto the
  night branch at start and may be edited there; the morning rebase replays
  the night onto main. `NIGHT_LOCK_DIRTY=1` makes those paths read-only
  instead, for a night when another agent is known to be mid-edit.
- **Every commit passes the suite.** The gate runs all 1500 tests after each
  session. Red means the commits are saved as patches and the branch resets.
- **No rewriting history.** `amend`, `rebase`, `reset --hard`, `stash`,
  `clean` are denied. The gate resets, the model never does.

## Controls

- Stop after the current session: `touch night/STOP`
- Stop now: `zsh night/stop.sh`
- Watch: `tail -f night/logs/<date>/runner.log`
- Report: `~/context/overnight/reports/<date>.md` (also on the branch at
  `night/reports/<date>.md`)

## Morning

Read the report. Then, once the browser work in main is committed:

```
git rebase --onto main <snapshot-sha> night/<date>
```

The first commit on the night branch is a snapshot of main's uncommitted work
taken at start, so the night's code compiles against the real current tree.
The rebase drops it and replays only the night's own commits. Then
`cd ui && npm run build` if `web/os.html` conflicted, run the suite, merge,
and push when happy. A push is a deploy.
