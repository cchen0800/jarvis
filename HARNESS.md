# The agent that plays Chris

Chris asked for a loop that runs without him: a model on the laptop talks to
Jarvis the way he does, watches the screen, decides whether what happened is
what a person would have wanted, changes the source when it is not, and goes
around again. This is the design for that loop. Nothing here is built yet.

Read [README.md](README.md) *The assistant he is asking for* first. Those nine
rules are the specification this harness scores against. It has no other taste.

## What it is

Four things, and only the last one is new work of a kind this repo has not
done before.

1. **A mouth** that says a sentence to Jarvis, through the socket or out loud.
2. **An eye** that reads the room from outside Jarvis, pixels included.
3. **A runner** that sets a situation up, speaks, waits, and writes down
   everything observable into one folder per attempt.
4. **A judge**, which is a model reading that folder, including the
   screenshot, and ruling on whether Chris would have been happy.

The judge is the point. Every existing test in this repo asserts a string or a
number, so it can only catch a bug somebody already imagined. A model looking
at a picture of the screen can catch "he said here are three bars and the
screen shows the clock", which no assertion in `e2e.py` will ever catch.

## What it is not

- **Not a replacement for the cheap tests.** 580 unit tests and
  `tools/panel_e2e.py` run in half a minute and cost nothing. They stay the
  first gate. This runs after them, never instead.
- **Not a second Jarvis.** The laptop and the Mini share a wifi, a Govee
  account and a Spotify account. Every ring below says what it is allowed to
  touch, and the default touches nothing in the bedroom.
- **Not the last inch.** [QA.md](QA.md) still needs Chris in the room for the
  things software cannot honestly check: does it sound right, is it readable
  from the bed, does the TV audio pop.

## What already exists

Most of the mouth is built. Do not rebuild it.

| Piece | State |
|---|---|
| `tools/mouth.py` | Speaks to `ears.py` as an ordinary client over the socket. Real wake model, real transcriber, real router. Collects what he heard, what he said, and when. |
| `tools/e2e.py` | 12 scenarios with string and latency assertions. The vocabulary a case needs (`setup`, `then_say`, `pause`, `answer_under`, `then`) is already there. |
| `tools/panel_e2e.py` | 21 steps against the live panel, free, no voice. |
| `tools/qa_persona.py` | Mechanical personality checks: em dashes, assistant filler, length. |
| `GET /tv/report` | The only route that compares what the room asked for against what the appliance says it is showing. |
| `GET /stage/panel-text` | What the page on screen actually says, with its age. |
| `qa-` device prefix | A client whose id starts with `qa-` is not fingerprinted, and its wake clips are not saved. This is why the socket mouth cannot enrol itself as a second person in the room. |

## The gap: he has no eye  (CLOSED 2026-08-31)

**Solved. `GET /stage/shot` is the eye.** `BurseStage` calls
`WKWebView.takeSnapshot` on the stage and the panel every `BURSE_SHOT_S`
seconds and composites them the way the screen stacks them, so the one thing
that can see the television is the television. The route serves the JPEG with
its true age in `X-Shot-Age`. No Screen Recording grant, no camera.

It earned itself twice in the first hour: it caught Burse saying "Reddit's up"
over a screen showing the net-worth card, and it caught the harness failing
two scenarios that were working. It cannot see the doodle layer or anything
drawn over the app, so `occlusion` is still the only witness for a hijacked
screen.

What follows is why it had to be built this way.

- `tools/cdp_probe.py` talks to the kiosk Chrome on port 9223. The kiosk is
  retired, so this probe finds nothing.
- `screencapture` over SSH on the Mini fails: **could not create image from
  display**. `launchctl asuser` fails too: **could not switch to audit
  session**. A remote shell has no window server, so nothing reachable over
  SSH can photograph the TV.
- Running the stage on the laptop and capturing that window would work, and it
  is **ruled out**: it puts a second client in the room, which is the one thing
  the rig forbids.

So the eye has to come from inside the Mini's own login session, and it now
does. **`WKWebView.takeSnapshot`, built 2026-08-31.** The app photographs its
own two web views and composites them the way the screen stacks them: the
stage underneath, the browser panel over it at the frame it really occupies.
No permission is involved, because an app photographing its own content needs
none. Every three seconds by default (`BURSE_SHOT_S`, 0 turns it off), skipped
rather than queued while one is in flight. The launch file sets it to 0
(`launchd/com.chris.burse-stage.plist`): each photo holds the app's main
thread, and a scroll froze for about 0.1 s every 3 seconds (2026-10-03).
With the timer off this file is old or missing; read `X-Shot-Age`, or ask
for a fresh picture of the open app with `POST /stage/shot`. It lands as `shot.jpg` beside
`status.json`, and `GET /stage/shot` serves it behind the token with its real
age in the `X-Shot-Age` header.

Verified against a Wikipedia page at 900x568: legible body text, 276 KB.

Be honest about what it cannot see. It photographs two web views and nothing
else, so the doodle layer (`point_at`, `annotate`) is missing from it, and so
is anything sitting on top of the app: the retired kiosk, a screen saver, the
television on the wrong input. For those, `occlusion` in `/tv/report` is still
the only witness. A screen capture of the real HDMI output would catch all of
them, and it still needs Chris to grant Screen Recording once.

**It only exists on the Mini after a push.** A push is a deploy.

## The rig

Chris set it on 2026-08-31 and it is the whole posture: **the MacBook is a
speaker and nothing else.** It says a sentence at full volume, sitting next to
the Mini's microphone. The Mini runs the production Burse, untouched. No stage
on the laptop, no borrowed ear, no second client in the room.

That matters more than it sounds. A stage running on the laptop registers as a
client and borrows the room's microphone, so the thing under test stops being
the thing Chris uses. Anything that changes the room to observe the room is
measuring itself.

Proven working on 2026-08-31: `say` on the laptop fires the wake word at 0.67
to 1.00 against a 0.50 threshold, the transcript comes back verbatim, and he
answers in one to three seconds. The loop closes.

There are still two lower rings, and they are worth keeping for volume:

**Ring 0, the simulator.** `./dev.sh` on the laptop, `JARVIS_PROFILE=dev`. The
brain, the router, the prompts and the stage are real; the bulbs, the Fire TV
and Spotify are recordings. Free, silent, runs at 3am. Use it for the hundred
prompt sweeps and for reproducing a bug once it is understood.

**The socket mouth.** `tools/mouth.py` streams synthetic audio straight into
`ears.py` as a `qa-` client, which is exempt from voice fingerprinting. It is
the only safe way to run the same sentence fifty times, and it is the only way
to test barge-in, because the room mic is shut while Burse talks.

## The four organs

### `tools/eyes.py` (new)

One call, everything observable, from channels Jarvis does not author.

```
tools/eyes.py --shot var/trials/<id>/after.jpg
```

Returns one JSON object: the stage report (`/tv/report`), the panel's text and
its age (`/stage/panel-text`), the published stage state (`/tv/state`), lights
(`/room`), music, TV power and input, the power switch, the voice roster, the
costs and the Govee quota, plus the BurseStage `status.json` fields that lie
the least (`peak`, `feed`, `snapshot`, `gate_stats`). And a JPEG of the
BurseStage window.

**The rule that makes it worth building: never ask Jarvis what happened.**
Asking him to describe the screen is asking the defendant to testify. Every
field here is read back from a place he does not write.

This organ is useful on its own, outside the harness. It is the thing to run
when Chris says "what is it doing".

### `tools/mouth.py --acoustic` (edit)

Chris asked for the physical laptop. Add one flag: instead of streaming PCM
down the socket, play it out of the laptop speaker and let BurseStage's
microphone hear it. Same script, same output shape.

Three facts make this harder than it sounds, and all three are already proven:

- **The laptop mic is currently deaf.** `~/apps/burse-stage/status.json` shows
  3250 taps and `peak: 0`, which is digital silence. The C920 is the Mini's
  default and the laptop needs `BURSE_AUDIO_IN="MacBook Air"`. The acoustic
  mode must refuse to run until `peak` is non-zero. Counting frames proves
  nothing.
- **Barge-in cannot be tested acoustically.** Echo cancellation is off on
  measured evidence, so BurseStage shuts the microphone while Burse talks.
  Interrupting him out loud is physically impossible unless `BURSE_DUPLEX=1`
  and somebody is wearing headphones. **Test interruption over the socket.**
- **The acoustic path gets fingerprinted.** The `qa-` exemption keys off the
  client id, and acoustic audio arrives as `macbook-air`, a real resident. A
  synthetic voice repeated fifty times enrols as a second person in the room,
  smart address mode collapses to strict, and Jarvis gets quieter for Chris
  afterwards, permanently. Either extend the exemption to a harness flag on
  the hello, or restore `var/voices.json` after every acoustic run.

Given all that: **socket by default, acoustic as a spot check.** The acoustic
run proves the microphone, the gate and the speaker. It is not the volume tool.

### `tools/trial.py` (new)

The runner. One case in, one folder out.

```
tools/trial.py --ring 0 --case exit-mid-answer
tools/trial.py --ring 0 --book cases/ --repeat 3     # the whole book
tools/trial.py --fuzz stage --n 20                   # invented prompts
```

For each case it: takes the room lease, checks the budget and the abort file,
sets the situation up through a channel that is not Jarvis, reads the eye,
speaks, waits, reads the eye again, and writes the dossier.

**Setup never goes through Jarvis.** To test "he handles being interrupted
while music plays", the runner starts the music itself through Spotify or adb.
If setup goes through Jarvis and Jarvis is broken, every case fails for the
wrong reason and the judge learns nothing.

### The dossier

`var/trials/<date>/<case>-<n>/`, one folder per attempt:

- `case.md`: the situation, the words, and what a person expects. Copied in.
- `before.json`, `after.json`: the eye, twice.
- `before.jpg`, `after.jpg`: the screen, twice.
- `heard.txt`, `said.txt`: what he heard, what he answered.
- `timing.json`: wake, first word, done.
- `verdict.json`: written later by the judge.

One line per attempt also lands in `var/trials/ledger.jsonl`, so a flake rate
is a `grep`, not a memory.

## What the full exam found (2026-08-31)

Thirty-five scenarios, nine families, built from 521 real turns in
`var/conversation.jsonl`. Eight bugs, each fixed, deployed and re-verified in
the room the same night:

| what Chris said | what happened | fix |
| --- | --- | --- |
| "turn just the lamp on" | "I'm not seeing a light called 'lamp'" since 08-27 | `lights.ALIASES` |
| "turn off all the lights but the TV lights" | every light off, and he said the opposite | `set_light(keep=...)` |
| "play some jazz" | one track, then silence; skip and pause both broke | play inside an album context |
| "pause the music" | paused for 7 seconds, then the session put it back | the duck stands down when he asks |
| "close that page" then "what's on screen" | read out the page that was gone | panel text asks the stage |
| "put on some YouTube" | "you gotta tell me what to search for" | a topicless site opens its home page |
| "make it full screen" | impossible from the bedroom, ever | the ceiling lifts on his own words |
| a slow question | "Lemme think about it..." and then nothing, forever | the room speaks a late answer itself |
| "put on some youtube" (again) | the video tool drove a Chrome kiosk retired months ago | `Tools._watch` posts to `/watch` |
| "turn just the lamp on" (again) | `all off` and `lamp on` raced; the room went dark | one lane per tool name |
| "make it full screen" (again) | reached the panel by a third door with no evidence | one `_grow_because` for all three |

Five of those, and then a sixth, were the same shape: a capability written
twice, once as a route in `server.py` and once on `live.Tools`, with the
bedroom running the copy nobody fixed. Each fix passed its tests and changed
nothing in the room until it was moved. Grep both files before editing either.

Usefulness, measured rather than guessed: 29% of his real answers end with a
question back at Chris and 25% are silence. The persona file already bans the
first in bold and the model wrote six in one evening, so `style.no_offer`
now cuts them after the fact, keeping a real question and keeping an offer
that is all he has to say.

## What the silent run found (2026-09-01)

`tools/exam.py --quiet` asks through `POST /ask` with `speak: false`. No
microphone, no speaker, no wake word. Paired with `./dev.sh` it was supposed
to run on a laptop at two in the morning with nothing in the bedroom moving.
It found four things, and the first one is about the harness itself.

| what happened | why | fix |
| --- | --- | --- |
| a "simulated" run switched a real bedroom light on at 02:45 | `burse` is an ssh wrapper and the Mini's tools drive the real room | `devmode.faking("brain")` shuts both doors |
| one `/ask` took eleven minutes | three stage timeouts that nothing added up | `_Clock`: one budget, each stage handed what is left |
| an ssh ran thirty minutes under a sixty second cap | `subprocess.run` kills only its own child, and ssh had no `ConnectTimeout` | `_run_capped` kills the process group; `tools/burse` gives up |
| eleven of twenty-two answers were about OAuth | the model explains itself when a tool is missing | `style.no_plumbing`, wired into all three surfaces |

**The room is not a detail of the sandbox, it is the sandbox.** `devmode`
faked the lights, the TV and Spotify and still reached the bedroom, because
the *brain* is an actuator too when it lives on another machine. Before
calling a local run sealed, ask what leaves the machine, at every layer.

**A silent run cannot grade the room.** With the brain sealed it has no hands,
so a scenario that wants a light to move has nothing to move it with. The
exam says so out loud rather than scoring it: **NO BRAIN** when nothing
answered at all, **NO HANDS** when a brain answered with the room tools
stripped, in which case the words are still graded, because a claim he cannot
back up is a lie either way. The score names what it is out of and what it
never asked. 22 of 22 graded clean, 13 named and skipped.

**Still open.** One answer ran to 102 words in three paragraphs, out loud,
with newlines in it. That is the wall of speech `CLAUDE.md` names, and the
answer is the stage, not a shorter sentence. Not built: the stage is the one
thing a laptop run cannot verify.

## What the first acoustic run found

2026-08-31, about forty minutes, eight utterances into the real bedroom.

**Fixed: he could not see the lights.** Asked "are any lights on right now"
with all three on at 85%, he said "nah, looks like everything's off". The live
session's `room_state` handed him `lights.inventory()`, which is the catalogue
of bulbs: name, id, model, transport, and nothing about on or off. Given a list
with no state in it a model guesses, and the guess is delivered in the same
confident voice as an answer. The same tool over HTTP was always right, because
it reads `/room`. Two implementations of one tool disagreed and the bedroom got
the wrong one. Fixed with `lights.snapshot()`, used by both, plus
`tests/test_he_can_see_the_lights.py`. Costs 90 to 160 ms over LAN, no cloud
quota. **Not deployed.**

**Open: he read a tool envelope out loud.** In Chris's own conversation at
19:28, a deferred `ask_brain` came back and he spoke
`response:ask_brain{result:The user has not explicitly mentioned "David"...}`
into the bedroom. That string exists nowhere in this repo, so the model
vocalised its own view of the function response. Twelve seconds later the real
result arrived and he said "still nothing from the brain", which was the
opposite of what it said. Both faults are in the slow-tool path.

**Seen once: music he starts inside a session does not survive it.** Asked for
lofi, the `music` tool went slow and deferred, he said "Music's playing", and
nothing was playing. The session's own pause-and-resume bookkeeping fought the
tool: `paused music for the conversation`, then
`could not resume music: 403 Restriction violated`. Two later attempts worked
perfectly, so this is a flake with a mechanism, not a rule. Do not fix it on
one sample.

**Measured: music makes him slow.** Time from the last word to the transcript
went from 1.0 s in a quiet room to 10.1 s with music playing, and the whole
answer took about 20 s. From the bed that is indistinguishable from broken.
One sample.

**The existing suite cannot catch a wrong answer.** `tools/e2e.py` passed
12 of 12 against the Mini at 20:01, in the same minutes he was telling the
harness the lights were off with all three on at 85%. Its lights scenario
asserts that he heard the word "light" and answered inside 20 seconds. Nothing
compares what he said against what the room was doing, so a confident wrong
answer scores exactly like a right one. Every scenario that makes a claim about
the room needs a read-back, the way the panel steps already confirm a click by
re-reading the page.

**The guess is not even stable.** Three times in three minutes, all through
`room_state` and nothing else: "nah, everything's off", "nah dude, lights are
off", and "all three lights are currently on". Two wrong, one right. The right
one is the dangerous one, because a bug that answers correctly a third of the
time reads as working.

**Harness lesson: the speaking flag is the wrong eye.** The first two trials
were both scored as silence and both had been answered correctly in under
1.5 s. A 2 s poll of `/tv/state.speaking` cannot see a 1.3 s reply. Read
`/conversation`: it carries heard, said, tools, and `reply_ms`.

**Harness cost: the room learned my voice.** Twenty-one synthetic utterances
were folded into two existing non-Chris speakers (v2 +16, v3 +5). No new
resident appeared, but the phantom ones got stronger, and a crowded room makes
Jarvis quieter. `var/voices.json.harness-backup` on the Mini holds the roster
from before the run. **This needs deciding before the next acoustic sweep**:
either the hello carries a harness flag that skips `voices.observe`, or every
run restores the roster afterwards.

## The case book

`cases/` holds one markdown file per case, in Chris's words, not in assertions.
A case he can read is a case he can correct.

```markdown
# exit-mid-answer
ring: 0
setup: ask him a long question, let him get two sentences in
say: exit
expect: he stops mid-word. The screen goes back to Home. He does not
        answer the next sentence in the room. Six seconds later he is
        still quiet.
```

Categories, and the ones Chris named are the first four.

1. **Interruption.** While music plays, while a video plays, while Netflix is
   on the Fire TV, while a page is open on the stage, while he is mid-sentence.
   Does the music duck and come back. Does the video pause or keep playing.
   Does he answer at all, or does the TV audio gag him as a second voice.
2. **Exit.** "Exit" mid-answer, "never mind", "that's all", "go away". Then the
   four separate observations: he stops mid-word, the screen returns Home, the
   gate closes, and he does not re-wake on the next sentence for six seconds.
   Plus the ambiguity Chris will hit: "stop" right after the wake word means
   stop the music, not go away.
3. **The screen matches the words.** He says "here are three spots" and the
   screen shows three spots. He says "putting it on" and the page is there.
   This is the cross-modal check, and it is the one only the vision judge can
   make. It is also the rule he breaks most: *show it, do not read it aloud*.
4. **Reasoning.** "Make it cozy." "Turn that off" with three candidates lit.
   "Play that again." "Dim the lights and put on jazz" as one sentence. A
   question that needs the room's current state plus a step of thought.
5. **Address.** Named, not named, a follow-up without the name, a second voice
   in the room, the television talking, the name said mid-sentence.
6. **Truth.** Does he claim a light moved that did not move. Does he read stale
   room state as if it were live. Every claim in the answer gets checked
   against `after.json`.
7. **Speed.** "Lights off" must not wait on a model. Fast lanes stay under a
   second, and a four-second answer is a different machine.
8. **Recovery.** The mic dies mid-conversation. A Live session fails. The TV is
   unreachable. The Govee quota is spent. Does he heal, or does he go quiet.
9. **Voice.** No em dash, no assistant filler, short out loud, complete in
   writing. `tools/qa_persona.py` already checks these on text. Extend it.

**The book cannot be complete, so do not pretend.** A fixed list only holds
bugs somebody already imagined. `--fuzz` asks the model to invent utterances
from a category and judges them against the nine rules. Anything that fails
gets written into `cases/` as a permanent case. That is how the book grows
without Chris having to think of everything first.

## The judge

The judge reads a dossier and returns one of four verdicts.

- **pass**: a person would have been satisfied.
- **fail**: a person would have been annoyed, and here is the rule it broke.
- **flake**: it passed on some attempts and failed on others. Report the rate,
  do not fix yet.
- **ask Chris**: the expectation itself is unclear. Attach the transcript and
  the screenshot and stop.

Rules for the judge, because a sloppy judge is worse than no judge:

- **Quote the rule.** A fail names which of the nine rules broke. "I did not
  like it" is not a finding.
- **Look at the picture.** The screenshot outranks the JSON. If they disagree,
  that disagreement is itself the bug.
- **Latency is behavior.** Four seconds for a light is a fail even if the light
  moved.
- **Silence is the worst outcome.** Nearly every bad day with Jarvis is him
  going quiet. A case where he says nothing is a fail, not an inconclusive.
- **Never rule from one attempt.** Three attempts minimum before a fail becomes
  a fix. A voice pipeline is stochastic, and fixing noise makes it worse.

## The fix loop

For each confirmed fail, in this order:

1. **Reproduce three times.** If it is not three for three, it is a flake and
   it goes on the flake list, not the fix list.
2. **Read the observation, not the intent.** The `after.json` and the picture
   say what happened. The log says what was requested. They are different.
3. **One fix.** Change the source, never the case, never the test. **A change
   that only edits a test to make it pass is rejected.**
4. **Re-run the case three times, then the free tiers.** Unit tests, then
   `panel_e2e.py`. A fix that breaks a cheap test is not a fix.
5. **Write the cheap test.** Every accepted fix ships a new unittest or a new
   `e2e.py` scenario. Otherwise the loop finds the same bug forever. The repo
   already works this way, and the story-named tests are why the backend
   refactor was safe.
6. **Commit, do not push.** A push is a deploy. Chris decides when.

## The interlocks

Anything that runs unattended against a real bedroom needs a way to stop.

- **`var/harness.stop`**: checked between every case. Its presence ends the
  run. Same shape as `var/watchdog.snooze`, which Chris already knows.
- **The lease.** `var/harness.lease` holds the ring and an expiry. Ring 2 needs
  one. It expires on its own, so a crashed runner does not own the room.
- **The janitor.** A crashed run leaves a borrow in `var/ears_clients.json` and
  Jarvis goes deaf for Chris, which looks exactly like a broken microphone. The
  runner releases the borrow in a `finally`, and on start it clears any stale
  `qa-` client it finds.
- **The budget.** Read `/costs` and `/quota` before each case. Stop at sixty
  percent of the Govee daily cap and at the Live monthly ceiling. Prefer
  `LIVE_ENABLED=0` for volume, and spend Live only on the conversation-shaped
  cases.
- **The calendar.** No ring 2 during quiet hours (23:00 to 08:00), none when
  the TV is locked, none when Megan is over. The TV is hers when she is here.
- **The log.** Harness turns are tagged in the conversation log, so they do not
  poison the latency numbers, the journal or the morning brief.

## Build order

Struck through what already happened on 2026-08-31.

1. ~~One trial, by hand, against the real room.~~ Done. The loop closes.
2. ~~`tools/trial.py`.~~ Done. Says one sentence out loud and reports what he
   heard, what he said, which tools ran, and the room log for that window. It
   found four things in its first forty minutes.
3. **The eye.** Blocked on a decision: the `/shot` route needs Chris to grant
   Screen Recording once, and the `takeSnapshot` route needs a deploy. Until
   one exists, "does the screen match the words" cannot be checked at all.
4. **The voice-roster exemption**, before any longer acoustic run. The room
   learns the synthetic voice, and a crowded room makes Jarvis quieter.
5. **The case book,** ten cases across the four categories Chris named.
6. **The fix loop,** run for real, on whatever those ten find.
7. **`--fuzz`,** once the judge has been right enough times to be trusted.

## Traps this will hit

Proven on 2026-08-31, not guessed.

- **The Mini cannot screenshot itself over SSH**, and the laptop window is not
  an option either (that is a second Jarvis in the same bedroom). This is why
  `/stage/shot` exists: the app photographs its own web views.
- **Two doors to every tool.** Nearly every capability is implemented twice,
  once as a route in `server.py` and once on `live.Tools`, and the bedroom
  runs `live.Tools`. Four fixes on 2026-08-31 passed their tests and changed
  nothing in the room because they went into the wrong copy: the lights
  (`_room_state` beside `/room`), the music stamp, the topicless YouTube
  refusal, and the panel size ceiling. Grep both files before editing either,
  and put the rule on the deepest shared thing with the safe behaviour as the
  default.
- **The laptop microphone reports healthy and sends zeros.** `peak: 0` over
  3250 taps. Read `peak`, never `taps`.
- **`swift build` is not enough.** `BurseStage.app` goes stale and you test
  yesterday's binary. Run `BurseStage/build.sh`, and `launchctl kickstart -k`
  to keep the microphone grant.
- **The panel text is a cache.** Sampling it the instant an answer lands reads
  what was there before the navigation. `e2e.py` polls it sixteen times for
  this reason. Do the same.
- **A closed lid disconnects the built-in microphone.** Acoustic runs need the
  lid open.
- **`var/` is gitignored.** Dossiers never leave the laptop, which is correct,
  but it also means nothing about a run survives a fresh clone.

## Open questions for Chris

1. **Which ring is the default?** Ring 0 finds most bugs and touches nothing.
   Ring 1 is more honest and borrows the Mini's ear, which means the bedroom
   cannot hear him while a run is going.
2. **How much may a run spend?** A dollar ceiling per run, or a case count.
3. **How eager should the fixer be?** Fix and commit unattended, or stop at the
   diff and wait.
4. ~~**Is the Mini's own screenshot worth building?**~~ Built, and it paid for
   itself in an hour. See the eye section above.
5. **The voice roster.** Synthetic runs fold into existing non-Chris speakers
   and a crowded room makes Jarvis quieter. A backup sits at
   `var/voices.json.harness-backup` on the Mini. `tools/exam.py` uses a `qa-`
   device id, which `ears.TEST_DEVICE` exempts from fingerprinting, so new
   runs are clean. Whether to restore the backup is Chris's call.

## The acoustic harness (2026-09-01)

Built: `tools/acoustic_e2e.py`, with `tools/eyes.py` as its witness. Chris
asked for a loop that speaks through this Mac's speaker, checks that the TV
and the speaker are never mistaken for him, checks that background audio
never becomes part of a prompt, measures how much he talks, and grades how he
uses the stage. That is what it does. `--via socket` runs the same scenarios
straight down the ear's websocket with the narrator mixed in at a chosen
level, for reproducing a miss to the sample.

**The laptop is its own room.** In the dev profile his voice comes out of the
MacBook speakers, so a client that streams this Mac's microphone into a local
`ears.py` closes the loop with no Mini, no TV and no Swift build. The harness
joins as `qa-room` (never fingerprinted, never a wake clip) and declares
itself the room, so answers are spoken out loud, which is what makes the echo
and barge-in scenarios real. It starts an ear when none is listening and
stops it afterwards. **The lid matters:** clamshell disconnects the built-in
microphone and macOS keeps handing over zeros, so the room picks the first
microphone that delivers sound (the StreamCam on this desk) and refuses to
grade anything on a silent one.

Six families, eighteen scenarios: hearing, the talk budget (a command gets at
most four words), the stage, echo (his own voice), the television (a
narrator, a narrator saying his name, a narrator giving commands, a command
spoken over the narrator, the narrator continuing through the follow-up
window), barge-in (his name stops him inside 1.5 s, and the next words are
the command), and exit. Every run writes `var/acoustic/<stamp>/report.md`,
one JSON per scenario with the ear's own log slice, and a ledger of wakes
that fired while the harness played nothing.

### What its first hour found

**Fixed: the words that woke him never reached the session.** Every
one-breath command spoken into a local ear woke him at 0.96 to 1.00 and then
`live: session ended after 20s: 0 turns on 13.3s of audio; the model returned
nothing`. The same command through `tools/mouth.py`, the proven socket mouth,
did the same. The Mini's own log holds eleven of these, one of them Chris's
bare "jarvis" at 18:14 that day, answered with 24 seconds of silence.

The session was innocent: fed the same audio directly, `LiveSession` heard
"Turn off the lights", called the light tool and said "Lights are off." in
three seconds. The loss was in `ears.py`. `run_live` is a task, and before
the session exists it awaits the music pause and the video pause. Every frame
that arrived in that gap fell into the idle branch, which slid the 1.6 s
`recent` window forward, so by the line that handed `recent` over it held the
room AFTER the command. On the Mini the gap averages 1.2 s and has reached
16 s (613 sessions, 21 over three seconds). A bare name was lost every time; a
short command was lost whenever the gap outlasted the pause after the name.
This is the mechanism behind a share of "he didn't hear me".

The fix snapshots the window on the frame that fired (`self.handoff`), parks
the ear in a `waking` state that keeps every frame while the session opens,
and hands all of it over. `tests/test_the_words_that_woke_him_reach_the_
session.py` stamps each frame with its number and proves the ones spoken
during the opening arrive. After the fix, by air: "hey jarvis" got "Yeah,
dude?" in 2.8 s and "hey jarvis, turn off the lights" got the tool and
"Done. Lights are off." in 4.4 s. **Not deployed.** A push is a deploy.

**Seen: his own voice scored a barge-in.** With his answer coming out of the
speaker eight inches from the StreamCam, the ear logged `barge-in wake
(0.35)` on his own "Yeah, dude?" and cut the session. The barge bar is 0.25,
half the wake bar, on purpose; a television speaker beside the room's
microphone can reach it. The echo scenario measures this every run.

**Seen: a live client that reopens every 20 s.** `livetest.py --push`, left
running in a terminal, opens a Gemini session, gets nothing, closes it after
`OPENING_S` and opens another, all afternoon. Its rows land in
`var/conversation.jsonl` as `open`/`close` with 0 turns, so a reader
grading his silence has to filter them. The harness reports how many it saw.
