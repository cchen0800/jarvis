# Bringing voice back

A proposal, 2026-10-29. Chris asked how to add voice Jarvis back to the TV OS.
Voice was dropped on 2026-10-01.

**Where it stands (2026-10-29, evening):** Chris picked step 1 and said "im
not getting a mic", so step 2 is off the table for now. Step 1 is built: the
Ask key on the phone remote. Answers show on the phone and, for a model's
answer, on that room's TV. Nothing is spoken out loud yet: the old off switch
still silences every voice. The answer card on the living room TV needs the
P3's files copied (Chris's step).

## What is still there

Checked on the Mini on 2026-10-29 at 18:25.

- **The ear runs.** `ears.py` (the wake word "hey jarvis", plus Parakeet, the
  speech-to-text that runs on the Mini) is loaded, and its transcriber is
  ready. It hears nothing because the switch is off.
- **The switch is off, since 2026-09-30 at 22:18.** `var/power.json` says
  `on: false`, set from the phone. Off silences every voice, every
  announcement and the old alarm (`homectl/standby.py`, `speech.hush`).
- **Hold-to-talk works on the server.** `POST /listen` takes a raw clip.
  `homectl/listen.py` asks the ear for the words. `ask()` in `server.py` runs
  them: the quick regex commands first, then Jev's guess, then the brain.
- **The phone already records your voice.** The intercom in Settings records
  16 kHz audio while you hold its button (`web/remote.js`, "The microphone").
  `/listen` takes that same format.
- **The brain is down.** Its Claude login on the Mini expired on 2026-10-29.
  `brain.log` says "OAuth session expired" every 20 minutes. Every question
  past the quick commands fails until Chris runs `claude`, then `/login`, on
  the Mini's own screen.
- **The TV app shows no answers.** The old stage page drew answer cards. The
  TV app (`tvos/os.js`) knows three screens only: dark, morning, and an open
  app. The brain's `display` and `present` tools draw on nothing now.
- **The living room has no ear and no voice.** The P3 can play a clip: the
  intercom does that. A spoken answer can reach it the same way.
- **`LIVE_ENABLED=1` is still set on the Mini.** With the switch on, the wake
  word opens a Gemini Live session. That is the mode that butted in, hung up
  mid-sentence and cost money while it listened (the voice era notes).

## The plan: three steps, each one useful alone

### Step 1: a Talk button on the phone

Hold, talk, let go. Both rooms, no new hardware, no TV sound problem, because
the phone is in your hand. No money.

1. Add a Talk button to the phone remote. Reuse the intercom's recorder, and
   post to `/listen?room=bedroom` or `?room=living` instead of `/intercom`.
2. Make `/listen` and the quick commands take the room. "Lights off" from the
   living room remote turns off the living room lights, not the bedroom's.
3. Show the answer on the phone at once, as text.
4. Add an answer card to the TV app, in both rooms, for an answer worth
   seeing (a list, a forecast, a score). Built as a small card at the bottom
   of the screen, over whatever is on, with no sound. It goes away once it
   has been read. A quick command ("lights off") gets no card: the room
   changing is the answer.
5. Speak the answer on that room's TV, if Chris wants it out loud. The
   bedroom speaks over HDMI from the Mini. The living room plays the spoken
   answer as a clip, the way the intercom plays a message.

Before step 1 can answer a real question, Chris runs `/login` on the Mini.

### Step 2: a microphone in each room, with the wake word

"Hey Jarvis" from the bed or the couch, no phone. One ReSpeaker Lite USB per
room, about $29 each (the mic note in memory has why).

1. Set `LIVE_ENABLED=0` on the Mini first. The wake word then takes the
   simple path: record until you stop, Parakeet, `ask()`, answer.
2. Bedroom: plug the ReSpeaker into the Mini and point `EARS_MIC_NAME` at it.
   Send the Mini's sound to the ReSpeaker too (a Multi-Output Device), so it
   can take the TV's own sound out of what it hears.
3. Living room: plug the second one into the P3. A small program on the P3
   sends its audio to the Mini's ear over the home Wi-Fi, with the room
   token. The ear already admits a client that has the token
   (`admit_remote` in `ears.py`).
4. Turn the ear on with its own switch. The old switch also brings back the
   spoken announcements and the old alarm.
5. Test it with the TV loud. In the voice era the TV's own sound woke him and
   counted as a second person in the room.

### Step 3: talk back and forth

Gemini Live, a real conversation. Leave it off unless Chris asks. Step 2
gives one question and one answer, which is what the fast commands need.

## What Chris decides

- **Out loud, or on the screen only?** Out loud means a held-button answer
  speaks even with the old switch off. Things nobody asked for stay silent.
- **Which room speaks?** The room of the remote that asked, I suggest.
- **Buy the mics now, or after step 1?** After, I suggest. Step 1 shows
  whether he uses voice at all, for free.
