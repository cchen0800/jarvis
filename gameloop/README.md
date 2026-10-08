# The loop that builds Smiski Island

A shell script runs one Claude session after another on this laptop. Each
session does one item from a list. After each session the script runs every
check, keeps the work that passes, and throws out the work that does not.
It goes on, run after run, until the game is ready to play.

Chris, 2026-10-07: "Create an agent harness loop that allows you to develop
everything here and fully test and quality assure it and iterate over and
over until we have a fully production level game that's ready to play."

The plan of the game is `design/GAME.md`. This loop is the night shift
(`night/`) with a list of its own and checks of its own.

## Use it

```
zsh ~/dev/by-domain/personal/jarvis-island/gameloop/run.sh                      # the main lane: up to 14 sessions or 8 hours
ISLAND_LANE=story zsh ~/dev/by-domain/personal/jarvis-island/gameloop/run.sh    # the story lane, beside it
zsh ~/dev/by-domain/personal/jarvis-island/gameloop/stop.sh                     # stop every lane now
zsh ~/dev/by-domain/personal/jarvis-island/gameloop/stop.sh --after             # stop after the sessions that run now
tail -f ~/dev/by-domain/personal/jarvis-island.loop/logs/*/runner.log
```

## Lanes: more than one session at a time

Each lane is a runner of its own, in a copy of the repo of its own, and
takes only its kind of item. While a lane runs, the main lane leaves those
items alone.

| Lane | Copy and branch | Takes |
|---|---|---|
| main | `jarvis-island`, `island/build` | everything else |
| story | `jarvis-island-story`, `island/story` | STORY items: the words of each week |
| tv | `jarvis-island-tv`, `island/tv` | the TV page: your Smiski in the town, names, the close camera, smooth motion (T021 to T024, T074 to T076) |
| look | `jarvis-island-look`, `island/look` | L items: how beautiful the island is drawn |

Before each session a lane merges the main lane's last good commit, and the
main lane merges each lane's. The list of work merges item by item
(`merge_list.py`), so two lanes that mark items near each other do not
clash. The TV page is built again after every merge, so a clash in the
built page is no clash. When two lanes change the same lines of a file a
person writes, a short session (20 minutes at most) settles the clash and
keeps both sides; it may change only the clashing files. Without it, each
lane would leave the other's work out from then on. A merge that the
session cannot settle, or that fails the island's quick checks (the map,
the walking, the island tests, the story check, the test player), is left
out and logged.

Each lane spends the Claude account's limit as fast as the main lane does.
When the limit runs out, every lane waits.

A closed lid stops the laptop, and every lane with it. The runners keep the
laptop awake while the lid is open. A session the laptop slept through is
not counted as a failed try of its item.

## Notes from Chris

A file put in `~/dev/by-domain/personal/jarvis-island.loop/inbox/` (any
name ending in `.md`) becomes the first open item of the main lane before
its next session, in Chris's own words. A PLAN session turns it into
changes and items. Where a note and `design/GAME.md` differ, the note wins.

A run picks up where the last one stopped. `ISLAND_HOURS=4` and
`ISLAND_MAX_SESSIONS=6` make a run shorter. The report of each run is in
`~/context/overnight/reports/<run>-island.md`, and on the branch in
`design/village/game/reports/`.

## What a session is

The first open item in `design/village/game/BACKLOG.md` says which kind:

- **PLAN** makes the plan fit the code. It writes no product code.
- **BUILD** builds one item, test first.
- **STORY** writes the words of one week of the story.
- **PLAY** plays the game as three kinds of people and writes down each
  fault as a new item.
- **REVIEW** comes after every fifth session. It rereads the work, tries to
  fool each check, and fixes or reverts.
- **AUDIT** comes when the list is empty. Two audits in a row that find
  nothing mean the game is ready.
- **WRAP** is the last session of a run. It writes the report.

Sessions have no memory of each other. What they share is the list, the
journal (`design/village/game/JOURNAL.md`), and `design/village/game/HOW.md`
(how the game is built so far).

## The gate

`gameloop/gate.sh` runs after every session. `gameloop/BAR.md` says what
each check must prove.

- No read-only path was changed (this folder, the plan, the room's files).
- No old test lost a line, and nothing that looks like a key is in the change.
- The unit tests: nothing fails that passed when the loop started. A change
  to the story and the game's notes only runs the island's own tests, not
  all 2,700, and skips the TV checks.
- The island's checks: every way and place is somewhere a Smiski can be,
  and ten minutes of the town's life go by with nothing wrong.
- The TV page in git is the page a fresh build gives, and one frame costs
  8 thousandths of a second at most.
- The story check, the test player (1,000 made-up players, 180 days), and
  the phone page tapped through a day. Each of these three joins the gate
  when a session has built it, and can never leave.

A session that fails loses its commits. They are saved as patches with the
reason, and the next session gets both. After three tries a session must
split the item or set it aside. After five the runner sets it aside itself.

## The fence

- **Its own copy.** The loop works in `~/dev/by-domain/personal/jarvis-island`
  on the branch `island/build`. No other checkout is touched.
- **No push.** In that copy git sends every remote address to a path that
  does not exist. `git push` is refused as well.
- **No room.** No `.env`, no key, no `home` tools, no ssh. The server it
  tests with is the pretend room on this laptop only.
- **No TV, no Mini, no P3.** Chris puts the game on a TV himself, on a yes.
- **A frozen fence.** A run copies this folder aside when it starts and uses
  that copy, so a session cannot change the rules that judge it.
- **Quiet.** No sound, no window, no notification.

## When Chris changes something by hand

Commit on `island/build` in the loop's copy. The next run checks those
commits before it starts. To change this folder, do the same: the next run
takes its frozen copy from the folder as it is then.

## Where things are

| What | Where |
|---|---|
| The list of work | `design/village/game/BACKLOG.md` |
| The journal, and "For Chris" | `design/village/game/JOURNAL.md` |
| How the game is built | `design/village/game/HOW.md` |
| Reports | `design/village/game/reports/`, `~/context/overnight/reports/` |
| Logs, thrown out work, marks | `~/dev/by-domain/personal/jarvis-island.loop/` |
