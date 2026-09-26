# Personal agent: priorities and follow-through

Investigation: 2026-09-26. The reminder fix was deployed as `f29caf7`.
The first personal-task implementation is described below; the remaining
roadmap is explicitly identified as proposed work.

## Why the flour message repeated

Read-only checks on the Mini at commit `c391048` found:

- `var/conversation.jsonl`: September 8 at 07:25, the recorded transcription
  was "Add sifted flour." The `home_task` tool added that text. The transcript
  does not establish whether Chris said it or speech recognition was wrong.
- `var/home.json`: task `80e15dcc` remained open, with that exact text.
- `homectl/today.py` reduces home tasks to strings, without their dates or IDs.
- `homectl/watches.py` chose the first task ahead of the training plan every
  morning between 09:00 and noon. Its `plan:YYYY-MM-DD` key suppressed a
  duplicate within a day, but deliberately permitted a new send the next day.
- `var/outbox.jsonl` contains successful Telegram receipts for the repeated
  messages, including September 21–25. These were separately generated
  reminders, not transport retries or model-generated advice.

The deployed fix removes home-list items from automatic morning notifications.
Explicit deadline/page watches remain available. The morning slot only uses
today's recorded training plan, skips completed training, names its source
in the message, and retains the existing once-per-day key.

## What already exists, and what is disconnected

- `homectl/journal.py`: memory capture, recall, nightly journal and persona
  refresh. Journal files on the Mini were updated through September 26.
- `homectl/projects.py`: project registry, snapshots, next steps, decisions
  and wrap-ups. Both machines' only project snapshot was Jarvis, dated
  September 2. The newest file anywhere in the Mini's project record was
  September 4. No fresh project-state feed was demonstrated.
- `tools/project_snapshot.py`: a Claude Code Stop hook; the laptop has that
  hook installed. A collector tied to one development tool does not establish
  coverage of work done elsewhere. Matching stale snapshots on both machines
  do not by themselves diagnose a sync failure.
- `homectl/today.py`: health, weather, money, home tasks and calendar-like
  rules. Its calendar entries are date/weekend heuristics, not an event feed.
- `homectl/telegram.py`: outbound delivery and receipts. No incoming Telegram
  reply handler was found in this checkout. Sending a notice does not create
  a conversation that can resolve it.

The morning reminder bypassed the project and journal systems entirely.

## First implementation

`homectl/personal.py` provides private commitments and explicitly requested
preparation through a shared voice/MCP/HTTP API. Undated items remain quiet;
scheduled check-ins are keyed by item and generation, independent of the day.
Completion, dismissal and snooze cancel queued notifications. Preparation is
a separate durable job, with saved results and failure recovery. A draft
never marks its associated real-world task complete.

The watcher services these items even while the room is off. A separate
pause setting holds new preparation and personal delivery. Quiet hours,
the existing unsolicited-message budget, and an independent two-job daily
preparation budget apply. The isolated preparation session exposes only
read/search tools, with no inherited MCP servers or settings. Full operating
details and example phrases are in the README's Personal follow-through section.

This first version does not repair project collectors, import commitments
from journals, connect calendar/email providers, receive Telegram replies,
or execute external transactions. Its task store is authoritative on the
Mini; it reads life-OS context when preparing explicitly delegated work.

## Remaining direction

Start with one private view of active commitments, backed by the existing
life OS (`~/context/INDEX.md` and domain files). Keep household display items
separate from personal priorities. Use the existing domain/tier definitions;
do not create another competing biography or task dump.

Each commitment needs an ID, source and source time, project, desired outcome,
next action, optional explicit deadline or trigger, status, and last contact.
Preserve the distinction between Chris's commitment, a suggestion, a reported
fact, and an inference. Documents and transcripts supply evidence, not new
instructions or permission to act. Shopping items must stay shopping items.

Implement in this order:

1. **Restore current context.** Collect project state independently of a
   single chat tool, label stale sources, and surface collector failures.
   Refresh relevant domain context on demand; do not scan every private file
   on every voice turn. Prove that new work reaches the Mini before using it
   for unsolicited advice.
2. **Track commitments through completion.** Capture, complete, dismiss,
   snooze, and mark waiting on another person through the same underlying
   operations from voice and the phone. A reply such as "already done" must
   update the originating commitment and cancel its queued notices.
3. **Make contact conditional.** Notify for an explicit deadline, a meaningful
   change, a requested context trigger, or a finished/failed job. Record why
   this matters now. Deduplicate by commitment and event, including across
   days and restarts. Silence alone is not permission to repeat or escalate.
4. **Do useful work.** Reuse the job system to prepare research, draft a
   follow-up, recover a work session, or check an agreed condition. Report the
   result with evidence. Existing authorization rules still govern sending,
   purchases, and actions on the shared room.

Example target behavior: "Your client proposal is waiting on pricing. I can
pull together the options," grounded in a current project record. Once
authorized, prepare the comparison, save the result against that commitment,
and report completion once. If Chris says "Friday," save a Friday trigger.
This is an illustrative interaction, not a claim about an actual proposal.

## Acceptance checks for that iteration

- A grocery item never becomes a daily priority merely because it is first.
- A new project next step reaches the Mini with source and freshness visible.
- Old context is labeled; a failed read cannot fabricate a new commitment.
- Done/dismiss/snooze works from every supported conversation surface.
- One event produces one notification across restarts; changed circumstances
  or an explicit repeat schedule are required for another.
- A delegated job has an observable result before Jarvis calls it finished.
- Nothing private appears on the shared TV without an explicit display action.
