---
name: echo
description: "/echo Steven 🔥 fills the TV with the word and the emoji, says the word in eight octaves, and hits the lights on every one."
user-invocable: true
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

## What to do

Call the room's `echo` tool (it appears to you as `room__echo`) with
everything after `/echo`, exactly as he typed it, before you write a single
word:

    room__echo(text="Steven 🔥")

One word, or up to three, plus any emoji. Either half may be empty: an emoji
alone scatters and the lights beat without a voice. The tool returns at once;
the show lasts about six seconds.

Do not ask what he means, do not confirm first, do not describe the effect
back to him: he is looking at it. Reply with nothing, or with two words.

(`command-dispatch: tool` would skip you entirely, but OpenClaw's dispatcher
cannot see MCP tools, so this goes through you. Be fast.)
