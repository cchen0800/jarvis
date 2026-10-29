# Wake up and go to sleep, in the bedroom

Chris and Claude are designing this together, starting 2026-10-28. Nothing
here is built yet. Each line says who chose it.

## Wake up

**What starts it** (Chris, 2026-10-28): 8:35 every day, the same time as
his phone alarm. A Morning press on the phone starts it early. He changes
the time in the phone's Settings.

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

**Where the meetings come from:** `homectl/agenda.py`, built on its own
branch on 2026-10-28. It merges all his calendars into one list.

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
