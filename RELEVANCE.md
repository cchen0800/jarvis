# Relevance: Jarvis knows what day it is

Written the night of 2026-09-01, while Chris slept. Plain question behind
it: what would make him more useful tomorrow morning than he was tonight?

## What the research found

He is already a good room agent. He has a persona, a journal, an inbox, an
initiative ladder, a morning brief, a deck on the TV, and forty tools. What
he does not have is a picture of Chris's day. Concretely:

- **He knows the room, not the person.** Every turn carries the lights, the
  screen, the clock and who is talking. Nothing carries what Chris is
  supposed to do today. The deep brain is told to "read INDEX.md" per
  question, which is slow and skips the files that change daily.
- **Health is not wired at all.** Basis (the health coach, same Mini,
  `~/apps/basis`) holds sleep, drinks, knee scores, lifts and the A/B/C
  rotation. The training plan for the week is a markdown table in
  `~/health/training/`. Chris asked for a `health_log` tool on 2026-08-31 and
  asked Jarvis about his rehab plan the same night. The answer came from
  nowhere.
- **The morning brief is composed blind.** It asks the brain to go and read
  the life OS. It never gets last night's sleep, today's gym day, the
  weather or who owes him as facts it can simply say.
- **`remember` files the same fact over and over.** The inbox holds the
  location of the skateboard bearings nine times in two days. There is also
  no fast way to get a fact back out: "where are my bearings" is a brain
  round trip that reads files.
- **The deck shows the world and not his day.** News, a fact, a photo, net
  worth, Kalshi. Not "Wednesday: Day B, extra left-leg sets" or "you slept
  five hours".

## What tonight builds, in order

Each step is one commit with its test. The suite gates every commit.

1. **`homectl/health.py`** — hands on Basis. Reads come from `basis.db`
   read-only (sleep last night against the week, drinks left, last knee
   score and whether the morning score is pending, which lift day is due,
   weight trend) plus today's row from the newest `week-*.md` plan. Writes
   go through Basis's own HTTP endpoints so its safety checks run: sleep
   hours, a drink, a knee score, a set, finish session. Dev profile points
   at a sandbox and never at real data.
2. **The `health` tool** on both doors (`live.Tools` and `HTTPTools`), the
   `/health` routes in `server.py`, and `health` on the MCP door for the
   deep brain. Reads are instant. Writes are direct (a drink is not money)
   and every write returns a fresh read, so he reports what landed.
3. **`homectl/today.py`** — the shape of the day in six lines: the date,
   sleep, the training plan, the weather, who owes him, open tasks. Injected
   into the live persona context ("TODAY"), the router's per-question
   context, and the morning brief prompt, so all three speak from the same
   facts.
4. **Two deck cards** — "today" (the plan) and "sleep". Nothing about drinks
   or the knee goes on a screen a guest can see; those stay spoken.
5. **`remember` dedupes** (same fact within seven days is acknowledged, not
   re-filed) and a **`recall` tool** searches the inbox and journals
   locally, no model, so "where did I put the bearings" answers in one hop.
6. Docs: README, this file's status, `~/context/jarvis.md`.

## What tonight does not touch

The lights, the TV, the speakers, the Mini, `git push`. Everything runs in
`JARVIS_PROFILE=dev` on the laptop. A push is a deploy, and the deploy hook
restarts daemons in the room he is asleep in.

## Status, morning of 2026-09-02

All six steps landed, one commit each with its test. Suite: 1052 green
(from 1004). Nothing pushed, nothing touched in the room. The lights, the
TV, the speakers and the Mini were not used tonight.

Smoke-tested on a scratch server (port 18139, simulator, sandbox database
and a copy of this week's plan): `GET /body?what=today` returned the real
row for Tuesday ("Off. Wall-sit style holds only..."), sleep, drinks left
and the owed knee score; the TODAY block carried those plus the weather and
the rent-day line; the deck carried "today, tuesday" and "sleep" cards
among the news. `recall` searched only the sandbox inbox, as it must.

Review first, in this order:

1. `git log --oneline main..claude/burris-intelligence-relevance-19608c`,
   six story commits.
2. The persona paragraphs "His body" and the recall line in
   `homectl/live.py` PERSONA: they change how he answers.
3. `homectl/today.py` `_calendar()`: payday on the 15th and last day, rent
   day on the 1st, Megan at the weekend. These are the facts as
   `~/context` had them; correct them there if they are wrong.

After a deploy, check on the Mini:

- homectl can open `~/apps/basis/data/basis.db` read-only, and `GET
  /body?what=today` answers with the plan row. If Basis's database lives
  elsewhere, set `BASIS_DB` in the Mini's `.env`.
- Ask him "what am I doing at the gym today" and "how did I sleep". Then
  "had a beer" and read `/body?what=today` to see it landed.
- Ask "where did I put my skateboard bearings". That is `recall`, and the
  real inbox has the answer.

Not built tonight, on purpose: a calendar (none exists to read), a
presence-triggered brief (the camera is still unplaced), any change to the
stage UI (the deck already renders generic cards), and any `ui/` rebuild.
