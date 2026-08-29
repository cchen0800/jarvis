# Voice: how Burse holds a conversation

Status: proposal, 2026-08-29. Depends on `design/PRESENCE.md`.

## What "casual" means, technically

A command interface and a conversation differ in exactly three ways:

1. Chris does not repeat the wake word for every turn.
2. He can interrupt while Burse is speaking.
3. It ends by itself, with no goodbye.

Each of the three has already broken this codebase once, and the fixes are on
record. This design carries them forward rather than rediscovering them.

| Scar | What happened | What it forces here |
|---|---|---|
| The addressing gate | The live session had no wake word inside it, so Burse answered the room | Gate the microphone, not the model |
| PortAudio | `ears.py` and `speech.py` share a process, and re-initialising the audio deafened Jarvis | One audio owner, never torn down mid-life |
| `/ask` | Streams from a brain on port 18134 that no longer runs | Point the fast lane at `burse agent` |

## Two speeds

A room mostly gets told what to do. It rarely gets talked to. Paying
conversation prices for "lights off" is waste, and waiting on a conversation
engine to turn a light off is worse.

**Fast lane. Free, about two seconds.**

```
wake word -> Parakeet transcribes -> burse agent -> speech.py
```

For imperatives. "Lights off." "Play something." "What time is it." Most of
what a room is asked. Nearly all of this already exists.

**Conversation lane. Metered, roughly $0.06 to $0.11 a minute.**

```
wake word -> realtime speech session -> openclaw_agent_consult -> Burse -> room tools
```

For anything that is not a one-shot command.

## How the gate chooses

It does not classify meaning. Guessing intent from a transcript fails in a way
the user feels as rudeness.

> **The first utterance always takes the fast lane. If Chris speaks again
> within a few seconds of Burse finishing, the conversation lane opens and
> takes over.**

Conversation is entered by continuing, not by prediction. The meter starts only
when there is an actual back and forth. A person who says one thing and walks
away never costs anything.

## How it closes

Three ways, and the third is the one that matters:

- Twenty seconds of silence.
- Chris says a closer. "That's it." "Thanks."
- **A hard cap of five minutes.** A stuck session cannot run the meter
  overnight. This is the brake that makes the rest safe to enable.

## Turn-taking

**Barge-in.** `AudioEngine.swift` already enables voice processing, which gives
hardware echo cancellation. That is the prerequisite. When Chris starts
speaking, Burse stops mid-word.

**Addressing inside an open session.** This is the hard one, and it is the scar
above. Inside a session the microphone is hot, so a television, a phone call,
or another person in the room all reach it.

The fix that worked before is the fix here:

> Inside a session the microphone stays gated by the same voice verifier. The
> wake word requirement drops. The voice requirement does not. Chris's voice
> continues the turn. Another voice does not.

The verifier is trained on Chris specifically. That is an asset here, because it
is the only thing that makes an open microphone acceptable in a shared bedroom.
It is also a liability: he may not be recognised with a cold.

## Voice and the presence framework

Speech is rung 4, the most expensive rung there is. So:

- **Burse never opens a voice session on his own.** He may speak one line at
  rung 4. A line is not a session. Sessions open on the wake word only.
  Otherwise a proactive remark becomes an accidental open microphone.
- Spoken answers keep answer register. Spoken proactive uses offer register and
  goes shorter still, because Chris cannot scroll back.
- **The screen carries the detail.** If an answer holds more than one fact,
  Burse says the headline and puts the rest on the stage.

That last rule is the point of doing both. Voice is a narrow channel and the
stage is a wide one, and they are in the same room. Together they say more than
either does alone.

## Milestones

Each is independently useful and independently abandonable.

1. **Capture.** The app streams frames to the wake gate. The wake word fires and
   the screen shows a listening state. Nothing reaches the cloud.
2. **Fast lane.** Wake to Parakeet to `burse agent` to speech. Replaces the dead
   `/ask` path. Free, and complete on its own.
3. **Conversation lane.** The realtime session opens on continuation, closes on
   silence, and stops at the hard cap.
4. **Voice with the stage.** Headline spoken, detail displayed, one thing at a
   time.

Milestone 2 is a working voice assistant. Milestone 3 is the conversation Chris
asked for. Milestone 4 is the part that is his and not a product's.

## Risks

- **The meter is real.** The wake gate is the only thing between an idle room
  and a running session. Verify the gate before enabling the relay.
- **The node protocol in Swift is the largest unknown.** The wire format needs
  reading before milestone 3 is estimable. Milestones 1 and 2 do not need it.
- **Relay, not client WebRTC.** Lower latency needs a WebRTC stack in Swift,
  which is the single biggest piece of work available here. Revisit only if the
  latency disappoints.
