# Jarvis QA — user side

A black-box pass. Everything here is something Chris says or touches, and an
outcome he can see or hear from the bed. No endpoints, no logs, no code. If a
check needs a terminal to judge, it does not belong in this file.

**Run it on the Mini, on the real hardware.** Dev mode fakes the last inch,
which is the inch this file tests. Budget 30 minutes. Do the sections in
order: night mode and the alarm leave the room in a state the later sections
assume is undone.

Mark each line `P` (pass), `F` (fail) or `-` (skipped). Write what actually
happened next to every `F`. A vague "didn't work" costs a whole debug session
later.

Run `./qa.py` before this checklist. It is forced into the simulated profile
even on the Mini and cannot touch the real room. It exhaustively checks the
0-100 light contract, fast voice intents, TV power/input simulation, stage
delivery and latency. This file verifies the last physical inch that a
simulator cannot.

### Pass limits

"Instant" has to be a number or it cannot regress. Time from the end of the
spoken phrase unless a check says otherwise:

| Moment | Pass | Hard fail |
|--------|------|-----------|
| Wake indication on phone/TV | <= 1.0 s | > 1.5 s |
| Fast command acknowledgement begins | <= 0.5 s | > 1.0 s |
| Fast light visibly begins changing | <= 1.0 s LAN / 2.0 s cloud | > 3.0 s |
| `Jarvis, go home` while TV is awake | UI visible <= 1.0 s | > 2.0 s |
| General warm-brain answer begins | <= 2.5 s | > 4.0 s |
| Cold TV wake begins / Home usable | <= 1.0 s / 15 s | no wake / wrong input |

Use a phone stopwatch for this pass; use the daemon timing logs when a result
is close to a boundary. Run latency checks five times and record all five. One
failure is a failure—"usually fast" is not the contract.

---

## 1. Hearing him

- [ ] Say "hey jarvis" at normal speaking volume from the bed. The orb reacts
      within a second.
- [ ] Say "hey jarvis" from the doorway. He still wakes.
- [ ] Say "hey jarvis" while music is playing. The music ducks, he hears the
      command, the music comes back up.
- [ ] Say "hey jarvis" and then nothing. He gives up quietly and does not
      hang open.
- [ ] Talk to someone else in the room for a minute without the wake word. He
      never wakes on his own.
- [ ] While he is mid-sentence, say "hey jarvis" again. He does not hear his
      own voice as a command.
- [ ] Say a full command in one breath: "hey jarvis, turn the lights off."
      No pause needed between the wake word and the command.

## 2. Lights

- [ ] "Turn on the lights." All bedroom lights come on.
- [ ] "Turn off the lights." All of them go off.
- [ ] Set all lights to 0%, 1%, 10%, 25%, 50%, 75%, 99% and 100% in that
      order. Zero is fully off; every other value is on and matches the phone
      panel. No step sticks at the previous value and 100% is actually full.
- [ ] Repeat 0%, 1% and 100% on each individual bedroom light. Only the named
      light moves.
- [ ] "Dim the lights." Brightness drops, colour holds.
- [ ] "Set the lamp to twenty percent." Only the lamp moves.
- [ ] "Make the lights red." The room goes red.
- [ ] "Make it warmer." White temperature drops, the room does not turn amber
      through the colour channel.
- [ ] "Turn off the bar lights." Only the bars either side of the TV go off.
- [ ] Name a light in another room out loud. He says it is not in the bedroom.
      He does not list the lights he does control, and he does not turn
      anything on.
- [ ] "What lights are on?" The answer matches the room. Nothing from another
      room is named.

## 3. Saved looks

- [ ] "Deep work." The saved look applies. The TV does not wake.
- [ ] Open the phone panel, change a light, save it over an existing look.
- [ ] Say the name of the look you just saved. It applies with the change.
- [ ] Save a brand new look on the phone with a name you have never said
      before. Say it out loud immediately. It applies without a restart.
- [ ] "What scene am I in?" He names the current look.

## 4. Goodnight

- [ ] "Goodnight Jarvis." Every light goes out, the TV goes black but stays
      on, and he says goodnight once.
- [ ] Repeat with "night night", "off to bed", "I'm going to sleep". Same
      result each time.
- [ ] Look at the TV in the dark. The panel is black, not a glowing dark
      grey, and the standby light on the TV is not lit.
- [ ] From the dark, "Jarvis, what time is it." He answers out loud. The TV
      is the speaker, so a TV that went to sleep here means silence.
- [ ] Leave it an hour. The TV has not slept itself and no Fire TV
      screensaver has lit the room.
- [ ] During night hours, ask him something. He answers with light only, or
      holds it for morning. He does not speak into the dark room.
- [ ] Wake the TV by remote during night mode. It does not blast the room
      back to full brightness.

- [ ] "Good morning Jarvis." The lights come up in the wake look, the TV
      comes on to the Mini, and he says "Morning." within a second. The same
      for "morning" and "I'm up".
- [ ] "Good morning, what's the weather?" He answers the weather. The lights
      do not jump to the wake look on their own.

## 5. The alarm

- [ ] On the phone panel, set the alarm for two minutes from now, today's day
      checked, alarm on.
- [ ] Wait. At the minute, the TV comes on, lands on the Mini's input, the
      wake look applies, and the tiles are up.
- [ ] Turn the alarm off on the panel. Set it for two minutes out again. It
      does not fire.
- [ ] Set the alarm for a day that is not today. It does not fire today.
- [ ] After the alarm has fired once, put the room back into night mode. The
      alarm does not fire a second time the same day.

## 6. The TV

- [ ] "Turn on the TV" with the TV asleep. The panel lights and lands on the
      Mini's input, not on whatever app was last open.
- [ ] "Turn off the TV." It goes into standby and stays there.
- [ ] "Turn on the TV" again immediately. It comes back. It does not light and
      then re-sleep itself.
- [ ] Repeat off -> on -> off five times. Every cycle ends in the requested
      state; no command acts as an accidental toggle.
- [ ] Wake the TV with the remote. Within a few seconds he claims the screen:
      the Mini's input, his face up.
- [ ] Ask him to open something on the TV, then leave it alone for a minute.
      He does not overwrite what he just opened.
- [ ] Switch the TV to another input by remote. Ask him a question. He answers
      through the HomePod instead of the TV.
- [ ] With the TV off, ask "what's on the TV?" He says it is off. He does not
      describe the stage as if you could see it.
- [ ] With the TV on the Mini, ask again. He names what is actually up there.
- [ ] On another input, ask again. He says the TV is on that input and that
      you cannot see his screen.

## 7. The screen

- [ ] With nothing going on, look at the TV. His face owns the frame, the
      clock sits small in the corner.
- [ ] Start a song. The tiles come forward, then the screen relaxes back to
      his face after about half a minute.
- [ ] "What's on the screen?" The answer matches what is actually up.
- [ ] "Put the dashboard up." The tiles pin and stay pinned.
- [ ] "Clear the screen." His face comes back.
- [ ] Ask him to show you something written down. It lands on the TV, readable
      from the bed, nothing cut off at the edges.
- [ ] While he speaks, watch the screen. The deck clears and the orb is alone.
      His mouth moves with the words, not on a loop.
- [ ] Ask for a screen by name: home, rooms, media, money, voice, systems. Each
      one lands.
- [ ] From any non-home screen say exactly "Jarvis, go home." The Home UI is
      visibly up within 1.0 s and stays there. Repeat five times; it never
      routes to a conversational answer.
- [ ] Say "Jarvis, go home" quickly in one breath five times. Every attempt
      dispatches `go_home` directly; the ears log says either `tool go_home`
      or `fast command go_home dispatched`, never an empty live session.
- [ ] From the Insignia/Fire TV launcher say "Jarvis, go home." The panel
      switches to HDMI 2 and loads Jarvis Home; it does not press the Fire TV
      HOME key and remain on the Insignia launcher.
- [ ] Say "Open the Fire TV home screen." The Insignia launcher opens. This
      explicit wording is the only voice path where Fire OS home is correct.
- [ ] Put the TV in standby and say "Jarvis, go home." The acknowledgement
      begins within 0.5 s, the panel begins waking within 1.0 s, and Home is
      usable within 15 s on the Mini's input. Cold panel boot time does not
      count as voice latency, but a wrong input or blank kiosk fails.
- [ ] Ask for a screen that does not exist. He falls back to home rather than
      blanking the TV.

### The TV stays on what he is watching

The rule: the input moves for his words or for the app, and for nothing else.

- [ ] Open Netflix or YouTube on the TV itself (the native app, not a socket).
      Say "hey jarvis" and ask him something with an answer he would show.
      He answers out loud, the programme keeps playing, and the input never
      moves. He does not say it is on the television.
- [ ] Still in the app, turn the TV off with the remote and back on. Wait a
      full minute. The TV stays on the app; his face does not appear.
- [ ] Still in the app, say "Jarvis, go home." The input switches to HDMI 2
      and Home comes up. His own words are the whole permission.
- [ ] Still in the app, press Mini in the app's TV controls. The input
      switches. This is the second door and it must always work.
- [ ] Turn the TV off, then on, with HDMI 2 as the last input. His face comes
      up within ~15 s. The wake protocol is not gone, only the stealing.

## 8. Music

- [ ] "Play something." Music starts on the HomePod.
- [ ] "Play <a specific album>." The right thing plays.
- [ ] "Skip." "Pause." "Turn it up." Each lands.
- [ ] "What's playing?" He names the actual track.
- [ ] With music going, ask him a question. The music ducks, he answers, it
      comes back.
- [ ] "Stop the music." It stops and stays stopped.

## 9. Talking to him

- [ ] Ask something with no room in it ("how tall is the Chrysler building").
      The answer comes back in about two seconds.
- [ ] Ask a follow-up with a pronoun ("when was it built"). He keeps the
      thread.
- [ ] Ask him to do two things in one sentence ("turn the lights down and play
      something quiet"). Both happen.
- [ ] Ask him something he cannot do. He says so plainly and does not invent a
      result.
- [ ] Leave him alone for an hour, then ask a question. The first answer is
      still quick.

## 10. Announcements

- [ ] Have someone text you three times in a row. You get one spoken
      announcement, not three, and it uses the sender's real name.
- [ ] Text yourself during night hours. Nothing is spoken.
- [ ] The next morning, the held message shows up in the brief.
- [ ] Take a call. He announces it without stepping on the ringtone.

## 11. Conversation mode

*Only if live conversation is switched on.*

- [ ] "Hey jarvis." His voice comes out of the phone, not the TV.
- [ ] Talk back without saying the wake word again. He hears you.
- [ ] Interrupt him mid-sentence. He stops immediately.
- [ ] Ask him to do a room thing mid-conversation. It happens.
- [ ] Stop talking. He closes the session on his own after a quiet stretch.
- [ ] After it closes, "hey jarvis" opens a fresh one.
- [ ] An announcement arriving during all this still comes out of the TV and
      the HomePod, not the phone.

## 12. The phone panel

- [ ] Open it cold. It paints the real room: the right lights, the right
      states, the right saved looks.
- [ ] Change a light on the panel. The room follows immediately.
- [ ] Change a light by voice. The panel catches up without a reload.
- [ ] Chat with him from the panel. The answer arrives there.
- [ ] Every tab loads. Nothing is blank, nothing overflows the phone screen.

### Hold to talk

Do this section from an https address. Over plain http the browser hides the
microphone entirely, and the button says so instead of failing quietly.

- [ ] Open Talk and hold the button. It turns coral, the bars move with your
      voice, and the header says LISTENING.
- [ ] Say a sentence, let go. What he heard appears above his answer. Getting
      the wrong sentence back is the failure worth seeing.
- [ ] Hold it again straight away. It says "Listening" at once this time; the
      microphone is still warm.
- [ ] Tap it instead of holding. It says to hold it down, and sends nothing.
- [ ] Hold it, then swipe your thumb off the button. It ends the sentence
      rather than staying open.
- [ ] Set Answer to "In the room" and ask again. He speaks it in the bedroom
      and the phone stays quiet. Set it back to "Here" and only the phone
      reads it. Never both.
- [ ] Reopen the app. Answer is still where you left it.
- [ ] Close Talk. The phone's microphone indicator goes out.

### The room microphone, off

- [ ] Setup > His ears > Room microphone, off. The microphone line at the top
      reads "Off" and the Borrow link is gone.
- [ ] Say "hey jarvis" out loud. Nothing happens, from anywhere in the room.
- [ ] Hold the button on Talk and ask for something. He answers.
- [ ] Turn it back on. Say "hey jarvis". He wakes again with no restart.

## 13. Butting in

This is the section that matters. It needs a second person in the room, and it
cannot be faked in the simulator: the whole point is two real voices.

- [ ] Wake him, ask one thing, let him answer. Then talk to the other person
      for a full minute without saying his name. **He says nothing.**
- [ ] Watch `ears.log` while you do it. After the reply window it says
      `listening again` only when you name him, and nothing streams in between.
- [ ] Say "Jarvis" mid-conversation. He takes the turn straight away, and a
      one-breath "Jarvis, lights off" works without repeating the command.
- [ ] Set **When he may answer** to "Say his name every time". Ask something,
      then immediately ask a follow-up without the name. He ignores it.
- [ ] Set it back to "Say his name, then talk". Ask something, then a
      follow-up inside 12 seconds with no name. He answers.
- [ ] `GET /voices` lists two voices after a minute of you both talking, and
      `crowded` is true.
- [ ] Name your own voice in the setup tab. It sticks across more turns.

## 14. Off, and exit

- [ ] Say "exit" mid-conversation. He stops **mid-word**, says nothing more,
      and stays out while you keep talking for thirty seconds.
- [ ] Say "hey Jarvis" after that. He comes straight back.
- [ ] Say "Jarvis, stop the music" with music playing. It stops the music. It
      does not read as a dismissal.
- [ ] Tap the power button in the phone panel. The panel dims, the bar says
      "off", and the OS on the TV says "off" within a second.
- [ ] While off: say "hey Jarvis" a few times. Nothing happens, and `ears.log`
      logs no wake at all.
- [ ] While off: send yourself a text. No announcement and **no light pulse**.
- [ ] Tap it back on. His face returns and the wake word works immediately.
- [ ] Turn announcements off in the setup tab, then send yourself a text.
      Silence, **and the lights do not move**. (This used to be a dead switch,
      and the room flashed on every text regardless.)
- [ ] Send yourself a text during quiet hours. The room stays dark, and the
      message turns up in the morning brief.
- [ ] Set a one-minute timer at night. It speaks and pulses: urgent is what
      Chris asked for himself.
- [ ] Press a signal button in the panel. It still pulses. A button Chris
      presses is not an announcement.

## 15. Cold start

- [ ] Restart the Mini. Without touching anything else: the wake word works,
      the TV screen paints, the panel loads, and music still plays.
- [ ] Unplug the TV and plug it back in. He recovers the screen on his own.

## 16. Background work

Stage 0 of `spec.md` gave him a ledger for work that outlives one answer.
These checks need the phone panel's jobs view and the spoken "stop" lane,
which land with the browser work; until then `./qa.py` and the unit suite
carry them. When they are in:

- [ ] Start something slow ("find me three cheap monitors") and restart the
      Mini while he is on it. When he is back, "what are you working on"
      names the same job, still going, with what he had so far.
- [ ] Leave a job alone past its time limit. He says it did not finish and
      why, instead of "still looking" forever.
- [ ] Say "stop" while a job runs. It ends within a second, before any
      answer forms. "Stop the music" while a job runs stops the music only.
- [ ] Let a job finish. One text arrives with the whole result. Kill and
      restart the daemon around the moment it finishes: still one text.
- [ ] He asks to text someone else. Say yes. Exactly that text goes, once.
      Ask him to send the same text again: he asks again. Have someone else
      say yes: nothing goes.

---

## 16. The browser

The panel is what he sees. Nothing here spends money: buying stays off
unless the last three lines say otherwise, and those use the pretend shop.

- [ ] "Jarvis, show me the Wikipedia page for Lima." A page comes up on
      the panel, readable from the bed.
- [ ] Leave it alone. The browser goes away and the deck comes back after
      about a minute, not fifteen (Chris, 2026-09-08).
- [ ] Bring a page up and keep scrolling it. It does NOT go away while you
      are driving it: the minute counts from the last scroll, not from when
      the page opened.
- [ ] "Jarvis, play <a song> on YouTube." Watch past two minutes without
      saying anything. The video is still playing. This is the one that a
      one-minute browser breaks, and no test can see it.
- [ ] "Scroll for me." The page moves at a reading pace within 1 s. "Stop."
      It stops within a beat and holds still.
- [ ] "Scroll down." / "Go back." Each moves the page within 1 s, no model
      pause.
- [ ] "Bigger text." The words grow; the panel does not.
- [ ] "Jarvis, find the population of Lima on Wikipedia." He says he is on
      it inside six words. A dot lands on each thing he clicks. The bar on
      the panel says what he is doing. Within a minute he says the number.
- [ ] "Jarvis, play 2048." The game comes up and plays itself, several
      moves a second, the score on the bar. "Stop." It stops.
- [ ] Say "stop" in the middle of any job. It stops inside a second and the
      page stays where it was.
- [ ] Settings gear: "He may buy things" is OFF. Ask him to buy anything on
      Amazon. He gets as far as the cart, asks before adding, and says buying
      is off when asked to place the order.
- [ ] Amazon's home page in the panel shows Chris's name (sign in by hand
      once on the Mini if it does not).
- [ ] Pretend shop: run `tools/pilot_e2e.py --only shop` on the Mini. It
      asks out loud before the cart, reads the order back with the total,
      refuses "yes wait no", places on "yes place it", says the order
      number. Buying is switched back off after.
- [ ] Over the limit: with `buy` on and the limit at $10, ask it to buy the
      $149 lamp on the pretend shop. It asks for the amount in the yes;
      "yes" alone is refused; "yes, buy it for 149" places it. Switch `buy`
      off again.

## Results

| Date | Run by | Passed | Failed | Wake p95 | Fast p95 | Warm p95 | Notes |
|------|--------|--------|--------|----------|----------|----------|-------|
|      |        |        |        |          |          |          |       |
