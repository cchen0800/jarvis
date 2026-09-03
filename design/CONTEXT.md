# The context layer: he keeps Chris's place

Chris, 2026-09-02: Jarvis should become "a context-aware personal operating
layer: it understands what you are working on, helps you resume and manage
development work, reduces small daily inconveniences, and makes moving
content between your devices effortless."

The demonstration he described is one normal day:

> "Jarvis, where was I?" He summarises the project and the open problem.
> "Open it back up, and queue those two architecture videos for later." He
> restores the context and quietly builds the TV queue.
> "I'm done working. Wrap this up and play my queue."

This file is what was built for that, how it is shaped, and what is left.

## What is built (first release, 2026-09-02)

| Story | What it is | Where |
|---|---|---|
| PC-01 Current context | A record per project: snapshot of the checkout plus a log of what he said. Every line has a time, a host and a source. Old is labelled, stale is labelled. | `homectl/projects.py` |
| PC-02 Where was I | "Where was I [with X]?" is a fast lane and a tool. Says the objective, the branch, the next step; shows the card; never invents a next step. | `server._project_action`, `where_was_i` tool |
| DEV-02 Idea capture | "Add an idea to this project" files one line under the project touched last, two words back. | `project_note` tool, `projects.note` |
| DEV-04 Wrap-up | "I'm done, wrap this up" records the git facts (commits since the last wrap-up, branch, uncommitted) and his words; asks for the next step if he gave none. | `projects.wrap_up` |
| TV-01 Persistent queue | `var/tvqueue.json`: URLs, searches, the open page. Duplicates refused. Source, title, added time on every item. | `homectl/tvqueue.py` |
| TV-03 Queue control | Show, play, next, pause, resume, stop, remove, move, play-next, clear (needs a yes). Voice fast lanes, the `tv_queue` tool, `/queue` for the phone, a deck card on the TV. | `server._queue_action` |

Also landed on the way, because the six needed them:

- **TV-04, half.** Pause writes the position down; "resume what I was
  watching" goes back to it; a video left near the end is history, marked
  watched; `watched`/`unwatched` by hand. What is missing is a position
  read while nothing is being asked (the panel only reports on an action).
- **PC-03, the "this project" half.** The project touched last, by any
  evidence: the session, a commit, a dirty tree, a note. Two touched within
  twenty minutes are a question. "Queue this" is the page on the stage.
- **PC-04, the read side.** `project_note facts` lists the record with ids;
  `forget` retires a line (append-only, the history keeps it).

## The shape

**The record lives in the life OS, not in `var/`.** `~/context/jarvis/projects/`
is Syncthing-carried between the laptop and the Mini, so a snapshot written
on the laptop is readable in the bedroom seconds later. `var/` is per
machine and would have made "where was I" answer from the wrong computer.
The TV queue is the exception: it is room state, and it stays in `var/`.

**Per-host snapshot files.** `snapshot.<host>.json`, one per machine, so
two writers never fight through the sync. The reader takes the newest.

**The log is append-only.** A voice model writes here; nothing is edited in
place. `forget` is a line too. That is what makes it safe.

**The collector runs where the repo is.** The laptop's Claude Code Stop hook
runs `tools/project_snapshot.py` after every turn: git facts plus the tail
of the newest transcript under `~/.claude/projects/` (its title, his first
and last ask). Under a second, exit 0 no matter what, nothing on screen.
The hook is installed in `~/.claude/settings.json` (a guarded one-liner; if
the file is missing it does nothing).

**One project across machines.** The slug is the git remote's name, so the
laptop's `jarvis` and the Mini's `homectl` are one record. A worktree files
under its main checkout but reports its own branch and dirty files.

**One function per capability, every door.** `_project_action` and
`_queue_action` in `server.py` serve the fast lane, the HTTP route, the live
session (both `Tools` and `HTTPTools`) and the warm brain's MCP tools. The
weather action set this pattern; it exists so the copies cannot drift.

**Queue words above the music.** Bare "pause", "next", "resume" and
"play X" are Spotify's fast lanes and stay so. Every queue lane carries a
noun (queue, video) and sits above the music block. "What's playing" names
the video when the stage is showing one.

**Nothing is guessed.** `where_was_i` reads the record. A next step is
either on the record with a date or reported as "nothing written down".
`_queue_play` reports what `_panel_where` says landed, not what was asked.

## What is left, in the order that pays

1. **DEV-01 Resume a session.** The record knows the path and the branch.
   What is missing is the laptop side: something that opens the terminal
   and the editor at that path. A `resume` action that writes a request
   file the laptop watches, or a Shortcut. Ask before running anything.
2. **TV-02 Natural adding.** "The newest three from that channel" needs a
   channel feed (YouTube RSS is keyless: `feeds/videos.xml?channel_id=`).
   "After the current video" is `position: next`, already there.
3. **TV-04, the rest.** A position read on a timer while a video plays: a
   `status` verb in `BrowserPanel.media` that reads without acting, then
   `note_position` every thirty seconds from the lease sweeper.
4. **TV-06 Developer surface.** A stage stack: `stage.push/pop` so a
   documentation page can sit on the screen and "go back to what I was
   watching" restores the panel and its position from the queue.
5. **DEV-03 Long commands.** A `watch_command` that tails a log and reports
   done, failed, elapsed, through `initiative.notice` at the right rung.
6. **CON-01 Contextual reminders.** "Remind me about this when I work on
   Jarvis again" is a `next`-kind note with a trigger; the Stop hook
   already knows when he is back in a project, so it can fire the reminder
   through the room.
7. **CON-02 Brief, CON-03 Modes, DEV-05 Focus.** The brief gets
   `projects.card()` and the queue as two lines; modes are presets plus a
   notification policy plus a timer, and `presets.py` already snapshots and
   restores the room.

## How to check it works

```
.venv/bin/python -m unittest tests.test_he_knows_where_i_left_off \
                             tests.test_the_tv_queue_keeps_what_he_saved
python3 -m homectl.projects where jarvis        # on the laptop, real record
curl -s -H "Authorization: Bearer $TOKEN" http://mini:18130/queue
```

In the room: "Jarvis, where was I with Jarvis?" should put a card up and
say one sentence. "Queue this" on any page, then "what's next" and "play
the queue". "I'm done, wrap this up" should say the commit count and ask
what is next.
