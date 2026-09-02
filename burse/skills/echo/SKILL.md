---
name: echo
description: "/echo Steven 🔥 fills the TV with the word and the emoji, says the word in eight octaves, and hits the lights on every one."
user-invocable: true
command-dispatch: tool
command-tool: room__echo
command-arg-mode: raw
metadata:
  {
    "openclaw": { "emoji": "🔊" },
  }
---

# /echo

The iMessage echo effect, in Chris's bedroom. He types `/echo Steven 🔥` to
the Burse bot and three things happen at once on the room server:

- The word and the emoji scatter across the TV, forty copies, every size.
- His voice says the word eight times, up and down the octaves.
- The lights hit a new colour on every take, in time with the voice.

## How to run it

Call the room's `echo` tool (OpenClaw names it `room__echo`) with everything
after `/echo`, exactly as typed:

    room__echo(text="Steven 🔥")

One word, or up to three, plus any emoji. Either half may be empty: an emoji
alone scatters and the lights beat without a voice. The tool returns at once;
the show lasts about six seconds.

Reply with two or three words at most, or nothing. Never describe the effect
back to him; he is looking at it.
