# Wake up and go to sleep, in the bedroom

Chris and Claude designed this together on 2026-10-28, and it was built the
same night. Each line says who chose it. "How it is built" is at the end.

## The alarms and the master switch (2026-12-25, this replaces what is below it)

Chris: "The lights keep turning on when I don't want them to, especially in
the morning, even I hit like lights off. ... make it so that the lights off
in the morning is like master. Also allow me to set like a schedule too ...
similar to how Apple does it in the app."

**What went wrong that morning,** from the Mini's logs:

- 8:11:12: the clock's 8:00 look (Deep Work, 85% white) took the bedroom,
  because a light was on. It ran every day a light was left on, weekends
  too (Saturday 12 December, 8:06). It fades in over a minute, in the
  watcher program.
- 8:12:05: he pressed All off. That went through the server, and the watcher
  did not know. Its fade went on until 8:12:12 and lit the room again.
- 8:15: the sunrise started, because the room was dark.
- 8:16:59: he put the lights off. The sunrise did not look, and its next
  step lit the room at 8:25. At 8:35 it rang.

**Lights off is the master now.**

- Off in the hour before a sunrise, or during it, skips that alarm: no
  light, no TV, no music. The hour is Claude's pick (`alarms.HOLD_S`). Off
  at bedtime skips nothing. Undo on the Alarms screen takes a skip back.
- Off while it rings stops the music. The meetings stay on the TV.
- It counts from anywhere: the phone, a look, Night, a voice, leaving home.
  Each program writes what a light was last told (`lights.claim`), and the
  sunrise reads that once a second. An off in Govee's own app is not seen.
- A light he sets to something else during the sunrise keeps it, and the
  alarm still rings.
- A fade of 10 seconds or more stops when another program sets the light
  (`fade._overruled`).
- The clock has no morning look (`ambient.MOOD_SLOTS`). Evening at 18:00 and
  Wind Down at 22:00 stay.

**The alarms** are a list (`homectl/alarms.py`, `var/alarms.json`). Each has
a time, its own days (none means once), a sunrise of 0, 10, 20 or 30
minutes, the morning on the TV, music, and a name. The phone's Alarms screen
opens from Lights and from Settings, for Chris only. Skip leaves out the
next ring. A skip with a date leaves out that day (a holiday) and is kept in
`off_days`, so a Skip or lights off on an earlier day does not write over it.
The phone has no button for a date yet. The old alarm, 8:35 on weekdays, is the first row.

- `GET /wake` answers `on`, `alarms`, `next`, `next_id`, `sunrise` (minutes),
  `skipped`, `state`, `alarm` and `ring_at` (while a sunrise runs), `music`.
- `POST /wake` takes `{"action": "add", "alarm"}`, `{"action": "edit", "id",
  "alarm"}`, `{"action": "set", "id", "on"}`, or `delete`, `skip`, `undo`
  with an `id`. `skip` also takes a `date` (YYYY-MM-DD, from tomorrow).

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

## How the pieces talk (the build contract, 2026-10-28)

Three parts are built at once, so they share these names exactly.

### The server (`homectl/wake.py`, routes in `server.py`, owner-only)

- `GET /wake` answers the alarm and where it is:
  `{"ok": true, "on": true, "time": "08:35", "days": "weekdays",
  "next": "2026-10-29T08:35:00-07:00" or null, "state": "idle"}`.
  `state` is one of `idle`, `sunrise` (lights rising before the alarm),
  `ringing` (music on, not stopped yet) and `showing` (stopped, the morning
  screen still up).
- `POST /wake {"on": false}` or `{"time": "07:45"}` changes it and answers
  the same shape. The time is 24-hour `HH:MM`.
- `POST /wake/start` is the phone's Morning press: the morning starts now,
  with a one-minute sunrise. Answers `{"ok": true, "message": "Good morning"}`.
- `POST /wake/stop` stops the music and the sunrise. Answers
  `{"ok": true, "message": "Alarm off"}`.
- `POST /night` is the whole Night: lights off, the TV's app closed, the
  black frame at the dimmest, all music stopped. Answers
  `{"ok": true, "message": "Good night", "alarm": "8:35"}`, with `alarm`
  null when no alarm comes in the next 24 hours.

### The morning screen (stage kind `morning`)

The server shows it with `stage.show("morning", payload)`. The TV page gets
it in `window.tvos.stage(s)` as `s.kind === "morning"` and `s.payload`. The
page draws the clock itself. Every other line is in the payload, already
written, and any field can be null:

```json
{
  "greeting": "Good morning, Chris",
  "date": "Thursday, October 29",
  "ringing": true,
  "sleep": "Slept 7 h 12 m",
  "weather": {"now": 64, "text": "Sunny", "high": 74, "low": 58},
  "music": "Bossa Nova Coffee",
  "meetings": {"label": "Today",
               "rows": [{"time": "10:00", "end": "10:30", "title": "Weekly team call",
                         "video": "teams", "all_day": false, "past": false}],
               "empty": "No meetings today", "stale": false},
  "money": {"rows": [{"name": "Schwab", "amount": "$41,230"},
                     {"name": "Robinhood", "amount": "$20,118"},
                     {"name": "Wells Fargo", "amount": "$15,364"}],
            "total": "$76,712", "change": "+$412", "pct": "+0.5%", "up": true}
}
```

`money` is null on a weekend. A negative change uses a real minus sign
("−$412"). The payload is sent again every few minutes with fresh numbers;
the page must update in place, with no new entrance.

### The phone (`web/remote.*`)

- **The bedroom's first chip in the Lights row on Home** is Night: filled
  deep blue, a moon and a few stars, and the alarm time ("8:35") when
  `GET /wake` has a `next` within 24 hours. A tap sends `POST /night`.
- **While Night is on** (the bedroom stage is black), the same chip is
  Morning: warm amber with a sun. A tap sends `POST /wake/start`.
- **Holding the room key** in the bedroom sends `POST /night` too. The
  living room's hold is unchanged.
- **Settings** has a Wake up row: a switch (`on`) and a time, both through
  `POST /wake`, with "Weekdays" beside it.

## How it is built (2026-10-28)

- **The alarm** runs in the server (`homectl/wake.py`, one thread, a look
  every 15 s). It uses the old alarm's settings (`alarm`, `alarm_time`,
  `alarm_days`). The voice era's `ambient.wake_tick` no longer runs, and the
  voice switch (`var/power.json`) no longer stops the alarm.
- **It rings only into a dark bedroom.** A lit room with no Night on means
  Chris is up. A server back more than 15 minutes after the alarm lets the
  day go; the day is stamped (`wake_rang_on`) so a restart never rings twice.
- **The sunrise** sends every bedroom light (all three are Govee LAN lights,
  so they glide) to deep red at 1%, then glides to amber at 35% and to warm
  white at 100% at the alarm. It stamps `last_manual_at`, so the clock's
  8:00 Deep Work look stays out of it.
- **The TV** is taken only when it is not his (`firetv.his_screen`). With a
  Fire TV app on a lit panel the morning paints behind it, silent, and a
  press is his. The TV lock (Megan) leaves the TV and the music out; the
  lights still rise.
- **The music** plays on the Mini's own Spotify ("mac chen de marco mini",
  `WAKE_MUSIC_DEVICE` or `SPOTIFY_DEVICE`), whose sound reaches the TV over
  HDMI. The TV's volume starts at a quarter of its level and rises over three
  minutes. It stops itself after an hour.
- **The playlist** is picked during the sunrise. The room's model (the
  `personal` profile, the same Claude that runs OpenClaw, with no room in
  reach) writes a search; a list of searches is the floor; a playlist heard
  in the last 14 days is skipped (`var/wake_music.json`). OpenClaw, or
  anyone, can set the day's pick with `POST /wake/music {"uri", "name"}`.
- **A press stops it.** The phone's presses reach `wake.press` through
  `tvos.Remote.run_all` (`Hands.alarm_off`). The Fire TV's own remote is read
  from the TV's `mLastUserActivityTime` every 4 s while it rings. A volume
  press only stops the rise. The next press lifts the morning screen
  (`_tvos_lift_black`) and acts as normal.
- **The morning screen** goes home by itself three hours after it went up
  (its stage lease), and its numbers are sent again every 3 minutes.
- **The balances** come from `finhub.brokerages`: the shares from his last
  broker export at Yahoo's price now, a coin as its dollar pair (BTC-USD), a
  T-bill on FinHub's straight line, and an unpriced account at its last saved
  balance. Checked on 2026-10-28 against FinHub's own saved numbers: Schwab
  and Wells Fargo 0.00% apart, Robinhood 0.02% (its coins moved).
- **Night** (`wake.night`) is the Night look (lights off, black frame at the
  dimmest, the TV moved off a Fire TV app) plus `spotify.pause`. The voice's
  "good night" and ctrl+option+X still apply the Night look only, with its
  15-minute glide.
- **Nothing but a person lifts Night** (fixed 2026-10-30). That night the
  screensaver came on at 01:31 with no press, and he woke to it at 5. The
  cause: the bedroom TV was nearly out of memory, one read of it came back
  without its screen line, and `firetv.read` took that as "the TV is off".
  The next read said "on", so the server's TV-on rule (`_tv_wake_worker`)
  put Home over Night's black frame, and the screensaver followed. The TV
  had not slept in four days. Now a read with no screen line is asked
  again, and the TV-on rule leaves the black frame and the morning screen
  alone. It writes a line with the time to `homectl.log` either way.
