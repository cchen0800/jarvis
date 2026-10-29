# Wake up and go to sleep, in the bedroom

Chris and Claude are designing this together, starting 2026-10-28. Nothing
here is built yet. Each line says who chose it.

## Wake up

**What starts it** (Chris, 2026-10-28): 8:35 on weekdays only, the same
time as his phone alarm. He first said every day, then changed it to
weekdays the same evening. A Morning press on the phone starts it early, on
any day. He changes the time in the phone's Settings.

**Lights** (Chris): a slow sunrise. It starts 20 minutes before the alarm
(8:15): dim red, then warm, then bright white at 8:35.

**Music** (Chris): OpenClaw (the agent on the Mini) picks a calm playlist
each day. He likes Latin jazz. It plays on the TV.

**How it stops** (Chris): any press stops it, on the Fire TV remote or the
phone. The morning screen stays until he presses something.
Claude's proposal, not yet confirmed: the first press stops the music and
the sunrise and does nothing else, so the meetings stay up. The next press
acts as normal.

**What it shows and plays** (Chris): all four of these.

- **Today's meetings** from every calendar, on the TV.
- **The weather** now and for the rest of the day.
- **Last night's sleep** from Fitbit (through Basis).
- **Morning music on the TV,** not the HomePod.

**Meeting titles** (Chris): full titles, always, on the TV. He chose this
over hiding them for guests.

**Portfolio balances** (Chris, 2026-10-28): Schwab, Robinhood and Wells
Fargo Trading, each with its balance, and how much the three together
moved since the last market close. Weekdays only. This is the one place a
dollar amount reaches a TV: the repo's rule is no money on a TV, and he
made this exception for the bedroom's weekday morning only. A weekend
Morning press shows no money. He did not ask to hide them for guests.

- **Where the numbers come from:** FinHub on the Mini (`finance.db`). It
  holds each account's positions from his last broker export (Robinhood
  and Wells Fargo as of 10-16, Schwab 10-26 on 2026-10-28) and prices them
  live from Yahoo (`investments.value_holdings`). So a balance is today's
  price times the shares he held at his last import. A trade since then
  is missing until he imports again.
- **The move since the close** comes from each price's previous close, not
  from a stored balance. At 8:35 the market has been open two hours.

**Where the meetings come from:** `homectl/agenda.py` (2026-10-28) merges
all his calendars into one list at `GET /agenda`. It fetches each calendar
every 10 minutes, so a wake never waits on the network.

- **The calendars:** Sherwood Outlook (cchen@sherwoodpartners.com),
  EisnerAmper Outlook (christopher.chen@sherwoodea.com), and iCloud "Home".
  No Google calendar was found.
- **No app can read them for us.** Neither Graph app registration has
  calendar rights (the Sherwood one has none, the EisnerAmper one has
  Mail.Read and Sites.Selected only), and asking for more now goes through
  EisnerAmper IT. So each calendar is a secret ICS link that Chris publishes.
- **Chris's step:** in Outlook on the web, Settings > Calendar > Shared
  calendars > Publish a calendar, "Can view titles and locations", copy the
  ICS link. Do it once per mailbox. If EisnerAmper hides "Publish a
  calendar", that calendar needs their IT.
- **Where the links go:** the Mini's `~/apps/homectl/.env` as
  `AGENDA_ICS_SHERWOOD`, `AGENDA_ICS_EA` and `AGENDA_ICS_HOME`, plus
  `AGENDA_ME` (his two work addresses, so a meeting he declined is left
  out). Then restart the server. Check a link first with
  `.venv/bin/python -m homectl.agenda --check '<link>'`.
- **Meetings stay out of `today.facts()`** on purpose: those facts feed the
  TV's "For you" lines in both rooms' sight. The morning screen reads
  `/agenda` directly.

## Go to sleep

**What starts it** (Chris, 2026-10-28): a dedicated Night mode that he
presses when he goes to sleep. It is more than a light look now. Nothing
starts bedtime on its own.

**What Night does** (Chris), all at once:

- **Lights off** right away, no slow sunset.
- **Whatever plays on the TV stops** right away, no sleep timer.
- **The TV goes black** right away, at its dimmest, and stays on so the
  8:35 wake can reach it.
- **All sound stops,** Spotify on the HomePod too.

**The Night button** (Chris): the first chip in the phone's Lights row on
Home. It must stand out from the looks: filled deep blue, with a moon and
stars. Holding the room key keeps working.

**The press that stops the alarm** (Chris): stops the music and the sunrise
and does nothing else, so the meetings stay up. The next press acts as
normal.

## What is true today, before this work

- **Night now** is a black screen at the TV's dimmest (brightness 10), with
  the TV left on. A hold on the phone's room key, "good night" and
  ctrl+option+X all do it (`presets.NIGHT_TV`).
- **A TV left on all night** is why a morning wake can work: in deep standby
  the bedroom TV drops off the Wi-Fi, and Jarvis cannot reach it. Wake
  packets exist (`firetv.wake_packet`) but have never woken the real TV from
  deep sleep.
