# Jarvis: target architecture

Status: proposal, 2026-08-28. No code has moved yet.

## The problem in one sentence

Jarvis has no kernel. Nothing owns state, nothing owns the action list, and
nothing owns turn-taking. So every feature re-implements all three, five
times, in five places.

## Evidence

The repo took 129 commits in two days. Each one added a branch to a ladder
instead of an entry in a registry. The result:

- **Four answer paths.** `ask()` in `server.py:737` tries a regex ladder,
  then `brain.py` on port 18134, then a `claude` subprocess, then a file
  queue. `homectl/live.py` runs a fifth path. Each holds its own persona,
  its own memory, and its own tool list.
- **Three action surfaces.** `_fast_intent` regexes (220 lines),
  `live.Tools`, and `mcp_server.py`. "Turn the lights blue" is written
  three times. `live.py` says it is written once. That comment is wrong.
- **A 64-entry flat route table** of lambdas in a hand-rolled
  `BaseHTTPRequestHandler`.
- **State lives in loose files.** Ten modules read and write
  `listening_until`, `speaking_until`, and `kiosk_tab` directly. No lock,
  no schema, no single writer.
- **The turn machine is stringly typed.** `"idle"` appears 75 times,
  `"speaking"` 30, `"thinking"` 27, `"listening"` 27. No file defines them.
  `ears.Session` carries 26 instance attributes that are mostly gate timers.

Every bug in the memory file is the same bug. The PortAudio kill, the Claude
hooks driving the lights, the addressing gate: those are races in a state
machine nobody wrote down.

## The good news

The kernel is already half-written, three times, each serving one consumer.

- `standby.py` is the correct state pattern. One fact, one place. Atomic
  temp-file write, mtime cache, safe default on a torn read.
- `stage.wait()` is the correct read pattern. A versioned snapshot behind a
  condition variable, long-polled by the page.
- `devmode.wait()` is the same twelve lines again.

`stage._snap()` shows the kernel trying to be born. It scrapes three other
modules' loose files to fill one snapshot, and its own comment says the power
switch "rides the same poll as speaking and listening, and for the same
reason". That reason is correct. It applies to every fact in the system.

Generalize those three patterns and the kernel exists.

## The design

Jarvis is three concerns. Today they tangle in every file. Give each one an
owner.

| Concern | Question it answers | Owner |
|---|---|---|
| Presence | What state is Jarvis in? Who holds the floor? May he speak? | Turn machine |
| Capability | What can Jarvis do to the room? | Capability registry |
| Cognition | What should Jarvis do or say next? | Router |

### 1. The World

One process owns the truth. Nothing outside the kernel writes state.

- One `World` object holds four sections: **room** (lights, TV, music),
  **presence** (who is here, who holds the microphone), **session** (turn
  state, conversation), **policy** (power, quiet hours, address mode).
- Every change goes through `world.apply(event)`. The event appends to a log.
- Readers subscribe to a version number and long-poll it. This is
  `stage.wait()`, promoted to the whole system.
- Delete `listening_until`, `speaking_until`, `kiosk_tab`,
  `room_snapshot.json`, and the scattered keys in `state.json`. One log,
  one snapshot, one version.

The event log is what makes Jarvis debuggable. "Why did the light change"
becomes a query, not a guess.

### 2. The capability registry

One declaration per capability. Everything else projects from it.

```python
@capability(
    name="set_light",
    speech=["turn the {lights} {on|off}",
            "make the lights {colour}"],
    schema={...},
    effect=Effect.ROOM,        # ROOM | SCREEN | AUDIO | MEMORY | EXTERNAL
    latency=Latency.INSTANT,   # INSTANT | FAST | SLOW
    confirm=False,
)
def set_light(name, on=None, brightness=None, colour=None): ...
```

From that one declaration, generate:

- the HTTP route, which replaces the 64-entry lambda table
- the MCP tool, which replaces `mcp_server.py`
- the Gemini Live function declaration, which replaces `live.Tools`
- the fast-path matcher, which replaces the 220-line regex ladder
- the phone and OS affordance list
- the test surface

The patterns become data, compiled once. Adding a feature becomes one
declaration, not five edits. This is the largest single win in the redesign.

### 3. The turn machine

One explicit state machine. Defined once. Every process reads it and no
process re-implements it.

```
OFF ─── DORMANT ─── ARMED ─── LISTENING ─── THINKING ─── SPEAKING
             ^                    │                          │
             └────────────────── ENGAGED (live session) ◄─────┘
```

Every "may I make noise", "may I take the microphone", "may I flash the
lights" question becomes one guard call against this machine. The addressing
gate, quiet hours, ducking, barge-in, and the standby switch are the same
question. They get one answer.

### 4. The router

One entry point: `handle(utterance, context) -> Plan`. Latency becomes a
routing policy, not four separate code paths.

- **Tier 0**: pattern match the registry, execute, under 100 ms.
- **Tier 1**: warm local model, tool-calling against the registry.
- **Tier 2**: live speech-to-speech, same registry.
- **Tier 3**: deep Claude session for real reasoning, same registry over MCP.

All four tiers share one conversation memory, one persona, and one tool list.
That is the fix for four brains.

## Process topology

Collapse four processes into two.

- **kernel** — World, registry, turn machine, HTTP and WebSocket. Owns
  state. Touches no audio hardware.
- **audio** — microphone, wake word, VAD, TTS, live session. Owns the sound
  card for the life of the process and never re-opens it. Talks to the
  kernel over a local socket.

The split follows the one hard constraint in the system: the audio device
cannot be shared or re-initialised. Everything else belongs in the kernel.

## Migration order

Strangle, do not rewrite. Each step ships on its own and stays testable. The
room never goes dark.

1. Build the World and the event log. Move `standby`, `settings`, and
   `state.json` into it. Nothing else changes.
2. Build the capability registry. Port the existing routes into
   declarations. Generate the route table. Delete the lambda table.
3. Generate the MCP tools and the live function declarations from the
   registry. Delete both hand-written copies.
4. Move the regex ladder into capability `speech` patterns. Delete
   `_fast_intent`.
5. Build the turn machine. Replace `Session`'s gate timers and every
   `speaking_until` read with guard calls.
6. Put the four answer paths behind the router.

Steps 1 and 2 carry the most value. After step 2, a new feature costs one
declaration.

## What this does not change

The wake word stays local. The cost model stays the same: no cloud session
opens on an idle room. The web pages keep long-polling, because that already
works. The Govee, Fire TV, and Spotify adapters keep their current shape.
They are drivers, and drivers were never the problem.
