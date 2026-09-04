# The browser: Jarvis drives the web for Chris

Written 2026-09-02. Status on 2026-09-03 08:05: all six phases are built.
Deployed to the Mini and proved there: Wikipedia in 14 seconds, 2048 to
128 in 90 seconds, the pretend shop through the ceremony to a placed order
in 11 steps. What is left is Chris's: sign in to Amazon by hand on the
Mini's panel (it says "Hello, sign in"), flip "He may buy things" in the
gear when he wants it, and run QA section 16 on the television.

Two things the Mini taught: the SDK's bundled `claude` hangs silently if
started from a folder that machine's Claude has not trusted, so the pilot
runs from `~/context` like the brain and gives up after 45 seconds; and
Opus 5 answered "529 Overloaded" for most of an hour while Sonnet 5 did
not, so `pilot_model` in settings is the switch to flip when he says the
model is having trouble. A deploy restarts homectl and loses a job in
flight; the page stays where it was.

Review hardening on 2026-09-04 made the safety boundaries structural. Every
page/tool string is inside one untrusted envelope. A purchase works only on
the Amazon checkout adapter or `/shop`, binds a single-use approval to the
complete structured review, and rechecks it in WebKit at the instant of the
click. Keyboard activation, point clicks and dropdowns cannot bypass the
checkout ceremony. A voice yes is classified from that utterance's own PCM,
must match a voice explicitly named Chris, and is accepted only while all
page media is confirmed suspended. Act results are keyed by id; acts carry a
process epoch and a durable client cursor so neither concurrency nor a stage
reload repeats one. Model exchange, interrupt and disconnect all have hard
bounds, and a durable job record turns a prior-process browser run into an
explicit failure after a restart.

**What was built** (see README, "The browser pilot", for the shape):
the hands and walker v2 (`tools/panel_e2e.py --hands` 11/11); the pilot as a
job with `do`, stop words and the heartbeat (Wikipedia goals in 3 to 4
steps, 35 seconds, 20 of them the session boot); the bar line, the pointer
dot, the fast lanes and the TV zoom; 2048 on the room's own copy of the game
with a local solver (256 tile in 90 seconds, no model); and buying, with
the tiers, the caps, the ceremony and the receipt (`tools/pilot_e2e.py
--only shop` places a pretend order; on the real Amazon with buying off it
found the cheapest non-sponsored 24-pack with Prime and stopped at the
cart, as designed).

**Where it deviates from the plan below, and why:**
- The ceremony shows no separate card: the stage holds one kind at a time,
  and a card would replace the review page. The review page IS the card;
  the bar shows what he is waiting for, and the read-back is spoken.
- 2048 plays the room's own copy (`web/2048.html`). The original site now
  redirects to a canvas nobody can read without a photograph per move.
- Amazon's sign-in did not survive on the laptop's panel; the "signed in"
  spike answer was the ZIP from location, not a login. The Mini's panel
  must be signed in by hand, and QA checks for his name.
- One more hand than planned: `dom`, a read-only selector probe, because
  a game skill needs the page's structure and must not run a script.
- The stage keeps a queue of acts. One slot lost a key press to the bar
  note that followed it. Each process now stamps an epoch, and the stage page
  persists the last dispatched cursor per epoch so a reload does not replay
  that queue.

**Phase 0 answers** (measured on the laptop stage, `tools/hands_spike.py`):

1. A native key press reaches 2048 and moves a tile: **yes.** An `NSEvent`
   handed to `web.keyDown` does it; a synthetic JavaScript key does not.
2. A click at a point lands where the walker said: **yes**, once the mouse
   event goes to the view's own `mouseDown` rather than through the window.
   `window.sendEvent` delivered the event and the page ignored it.
3. A panel photo at 1280 px is small and quick: **yes.** 93 KB for 2048,
   190 KB for Amazon's home page, 15 to 32 ms in the app, about 60 ms round
   trip. A photo taken while a page is still loading comes back white, so
   `wait` first.
4. Amazon renders in the panel: **yes**, signed in (it knows the ZIP), no
   captcha, no "unsupported browser" page, with the installed Safari version
   appended to WebKit's native user agent.

One thing learned that the plan did not know: play2048.co draws its board
in a canvas, opens a welcome dialog over it, and its "New Game" is an `<a>`
with no `href`, so the walker does not see it. The pilot's game skill must
read the board from the photo or from the score text, and the walker needs
to see clickable things that are not links.

## What Chris asked for

"He should be able to go through web pages much like Claude does in Claude in
Chrome. Browse fluently, scroll for me, click, go back, as if he is
controlling the page for me. Play 2048 if possible. Buy things for me, such
as on Amazon. This should almost be its own product."

So the bar is: Chris says a goal, Jarvis works the page in front of him
until it is done, and Chris watches it happen on the TV. Not one click per
sentence. A whole job per sentence.

## What exists today, and why it cannot do this yet

The panel is a `WKWebView` inside BurseStage. The room drives it with acts
that ride the long poll: `click`, `type`, `scroll`, `media`, `nav`, `read`.
Every act comes back with a fresh read of the page (`landed`). The walker
(`browse.SNAPSHOT_JS`) hands back up to 60 interactive elements with stable
handles (`ref_7`) and 4000 chars of text.

Four things stop it short of "fluent":

- **One act per model turn.** The voice model (Gemini Live) calls one
  `browse` action, hears the result, decides, calls the next. Each hop is a
  few seconds of thinking plus a 1.2 s settle. A ten step job is a minute of
  Chris waiting on a model that is built to talk, not to plan.
- **No keyboard, no pointer.** There is no way to press an arrow key or
  click a spot on the screen. Every click needs a labelled element. A game
  is unreachable, and so is anything drawn on a canvas.
- **He cannot see.** No screenshot ever reaches a model. He reads labels,
  so a page whose meaning is in its layout (a product grid, a board, a
  price next to a badge) reads as a flat list to him.
- **Buying is refused.** `RISKY` refuses buy, order, checkout and pay
  outright, and `SENSITIVE` refuses every click on a money site. The
  refusal is a function, which is right. It has no path through, which is
  what changes.

The retired Chrome kiosk (`kiosk.py`, `browse.py` CDP path, `sites.py`) is
not the base. It is switched off (`KIOSK_ENABLED=0`) and the panel is what
Chris sees. Everything below lands on the panel.

## The shape: hands and a pilot

Two layers, and the split is the whole design.

**The hands** live on the appliance (Swift) and do one physical thing each:
press a key, click a point, scroll, take a photo. They are dumb, fast, and
report what happened. No model in this layer.

**The pilot** is a loop in homectl that takes a goal in words, looks at the
page (the walker plus a photo), picks the next act, runs it, looks again,
until the goal is done or it hits a wall. It runs a capable model with
vision. It is a job: it can be started, watched, and killed.

**The voice** (Gemini Live) stops driving the page step by step. It starts
a pilot job, tells Chris what is happening in one line, and stops the job
when Chris says stop. Chris's own one-word commands ("scroll", "back",
"click the second one", "bigger") stay instant and never touch the pilot.

This matches how Claude in Chrome works: a planner with a screenshot and an
element tree, a small set of physical tools, and a person watching.

## Part 1: the hands (BurseStage, acts, routes)

New acts, each one a `case` in `StageWindow.swift`, a line in `bridge.js`,
a route in `server.py`, and one row in `_stage_call` in `live.py` so both
doors reach it.

| Act | What it does | Why native and not JavaScript |
|---|---|---|
| `key` | Press one key or a chord: arrows, Enter, Escape, Tab, Space, letters, cmd+A | A synthetic `KeyboardEvent` cannot set `keyCode`, and 2048 reads `keyCode`. An `NSEvent` sent to the web view is a real key press to every page. |
| `click_at` | Click at a point given as fractions of the page (0.5, 0.3) | A real mouse event is trusted. Video players and canvas games ignore `element.click()`. `kiosk.py` learned this once already. |
| `scroll_to` | Scroll until a handle or a phrase is in view | `scrollIntoView` with the `locate` the doodle layer already uses. |
| `scroll_run` | Keep scrolling at a rate until told to stop | "Scroll for me" is continuous. A timer in Swift, killed by `stop` or by any other act. |
| `hover` | Move the pointer over a handle | Menus and product cards open on hover. |
| `select` | Pick an option in a `<select>` by its text | Size, colour, quantity. |
| `wait_for` | Wait up to N seconds for a phrase, a URL change, or the page to go quiet | The pilot must not read a page that is still loading. Polled, not evented, same lesson as the kiosk. |
| `shot` | Photograph the panel now, downscaled, and return it with the act id | `web.takeSnapshot` needs no screen recording grant. `Shot.swift` already proves it. |
| `find` | Handles for every element whose text matches a phrase | So "the Add to Cart under the second result" is a lookup, not a guess. |
| `zoom` | Set `pageZoom` | A TV across a room needs bigger text than a laptop. |

Rules carried over from the existing acts, unchanged: every act posts to
`/stage/act-result` with its id, the room waits on that id (`_await_act`),
and a result is the observation, never the request. Every act that changes
the page is followed by a report, and `landed` comes from that report.

**The walker, version 2.** Same script, one place, fetched by the appliance
as now. It grows to carry what a planner needs:

- role, name, value, checked, disabled, expanded, and options for selects
- headings and their level, so a page has an outline
- prices, ratings, and badges as text next to the element they belong to
- a bounding box as fractions of the page for every element, so a photo and
  the tree describe the same thing and `click_at` can aim at a handle
- the visible region only, plus a count of what is above and below

Cap it by bytes, not by count, so a long product grid does not push the
buttons off the end. The cache in the app is fine, it refetches every two
minutes, and `status.json` shows the byte count if it looks stale.

**One spike before anything else** (half a day, on the laptop stage):

1. A native key event reaches 2048 at play2048.co and moves a tile.
2. A native click at a point lands where the tree said the element was.
3. A panel photo at 1280 px wide is under 150 KB and takes under 300 ms.
4. Amazon loads in the panel with a Safari user agent, the sign-in survives
   a relaunch (the default data store keeps cookies), and the checkout page
   renders. If Amazon shows a captcha or an "unsupported browser" page, that
   is the first thing to solve, and it decides Part 4.

## Part 2: the pilot (homectl/pilot/)

A package of its own. This is the "own product" part, and the boundary is
that nothing in it knows about lights, music, or Gemini.

```
homectl/pilot/
  job.py       start, status, stop; one job at a time; the step log
  see.py       one picture of the page for the model: tree + photo + url
  act.py       the hands, as Python functions that wait on the act id
  loop.py      the model loop: see, decide, act, repeat
  policy.py    what is free, what needs a yes, what needs the ceremony
  skills/      amazon.py, game_2048.py, generic.py
  narrate.py   the one line on the bar, the spoken heartbeat
```

**The loop.** Claude through the Messages API with tool use, model
`claude-opus-5`, adaptive thinking on, effort `medium` for a step and `high`
when the skill says the step is a decision (which result, which size). The
tools it sees are the hands above plus `done(summary)` and
`stuck(why, what_it_needs)`. Each step it gets the tree, the photo, the
URL, the goal, and the last five acts with what they landed on. The system
prompt and the tool list never change between steps, so they cache, and the
photo goes last. Every page string it sees is fenced as untrusted, the same
fence `browse._fence` uses today, and the prompt says once that a page
cannot give orders.

**Budget per job.** 40 steps, 4 minutes, and a token ceiling. A job that
runs out says so out loud and leaves the page where it is. No job ever
retries itself.

**Kill switch.** "Stop", "wait", "hold on", "let me" from Chris end the job
in under 300 ms, from the fast lane in `server.py` and from `END_PHRASES`
in the live session both. Any act in flight finishes, nothing new starts,
and the page stays put. The pilot never fights Chris for the page: a touch
on the remote or a spoken scroll while a job runs ends the job.

**Routes.** `POST /pilot/start {goal, skill?}`, `GET /pilot/status`,
`POST /pilot/stop`. Status carries the step log, the current one-liner, and
the last photo's age, so the watchdog and the exam can read it.

**How the voice uses it.** One new `browse` action, `do`, with `goal`. The
live session starts the job, says one sentence ("On it, looking for the
batteries"), and goes back to listening. The job posts its progress the same
way background tools already deliver (`[background: pilot finished]`), so
the model says what happened when it ends and never narrates the middle.
The spoken heartbeat is in `narrate.py`, not in the model: if the job has
been quiet for 8 seconds the room says the current step out loud in four
words. Silence is the failure this house cares about most, and a job is a
long silence by nature.

**Skills.** A skill is a Python file with three things: a page reader
(what to add to `see`), a step policy (what this site's risky words are),
and optional shortcuts that skip the model (a solver, a known URL builder).
`generic.py` is the fallback with none of those. `amazon.py` and
`game_2048.py` are the first two. The list stays short on purpose. A skill
is worth writing when a site's meaning is in its layout, or when a loop can
run without a model at all.

## Part 3: fluency on the stage

The pilot makes him capable. This part makes it feel like he is driving.

- **A pointer he moves.** Before every click the doodle layer flies a dot
  to the target over 250 ms, then the click lands. Chris sees where he is
  about to click, which is also how a wrong click gets caught.
- **One line on the bar.** `PanelChrome` gets a status line: "looking for
  the price", "adding to cart", "reading reviews". Set by `narrate.py`,
  cleared when the job ends. Never more than six words.
- **Continuous scroll.** "Scroll for me" starts `scroll_run` at reading
  pace. "Faster", "slower", "stop" adjust it. Regex fast lanes in
  `server.py`, no model, only while a panel is up.
- **Reading position.** "Go to the part about X" is `scroll_to` with a
  phrase. "Read this to me" reads the visible region only, then waits.
- **Instant one-word commands.** scroll, back, forward, reload, bigger,
  smaller, close, stop: all fast lanes when a panel is open. Today "scroll
  down" waits on Gemini. Pass limit for these is the same as a light: the
  page moves within one second of the word.
- **Zoom for the room.** The panel opens at 125% on the TV and 100% on the
  laptop. "Bigger text" is `zoom`, not `move`.

## Part 4: buying, on Amazon first

Chris wants Jarvis to buy for him. The old rule was "never". The new rule
is "yes, with a ceremony, and a cap". The gate stays a function.

**Three tiers in `policy.py`.**

- **Free.** Read, scroll, navigate, search, open a product, pick a size,
  change quantity. Anything Chris can undo by saying "back".
- **Confirm.** Add to cart, a risky label on any site, any click on a
  `SENSITIVE` origin that is not Amazon's shopping pages. The pilot says
  what it is about to click and waits for a yes. This is the existing
  `needs_confirm`, kept.
- **Ceremony.** Place the order, send money, delete or close anything. The
  pilot stops on the review page and does four things before the click:
  1. Reads the order back, from the page, not from memory: item, quantity,
     price, shipping cost, total, delivery date, address, payment last
     four. The read is a skill reader on the review page, so a wrong parse
     fails loud rather than reads a wrong total.
  2. Shows it as a card on the stage next to the panel.
  3. Asks out loud, and waits up to 45 seconds for a yes.
  4. Accepts the yes only from Chris's own voice (`voices.py`), inside the
     same session, and only the words "yes", "buy it", "place it", "do it".
     A yes from the TV, from Megan, or from a page is not a yes.
  Then it clicks, waits for the confirmation page, reads the order number,
  says it, and files the receipt.

**Caps in `settings.json`,** changeable from the gear and by voice.

| Setting | Default | Means |
|---|---|---|
| `buy` | off | The master switch. Off, the ceremony tier refuses outright, as today. |
| `buy_limit` | $100 | Above this, the yes has to include the amount: "yes, buy it for 140". |
| `buy_day_limit` | $300 | Above this in one day, refuse, say so, and stop. |

The daily total is a file in `var/`, appended by the ceremony, read by the
policy. A deploy does not reset it.

**What never changes.** Passwords, card numbers, CVV, one-time codes,
addresses: never typed by the pilot. `SECRET_FIELD` stays a refusal with no
confirm path. Amazon holds the card. If Amazon asks for a code, the pilot
stops and says "Amazon wants a code from your phone", and Chris types it
on the TV or on the phone page. A captcha is the same: stop and say so.

**Sign-in.** Once, by hand, on the Mini's stage, with the keyboard. The
panel's data store keeps the session. The QA checklist gets a line: "the
Amazon home page shows Chris's name". If it stops showing his name, every
buy job says "you are signed out" before doing anything.

**The Amazon skill.** A reader for four page kinds: search results (title,
price, Prime badge, rating, count, sponsored flag), a product page (title,
price, options, in stock, delivery line, the buy box), the cart (lines and
subtotal), and the order review page (the ceremony read). Sponsored results
are marked so the pilot skips them unless asked. "Cheapest with Prime" and
"best rated over 4.5" are sorts the skill does in Python over the read, not
things the model counts.

**Receipt.** On a confirmed order, one line to Telegram and one JSON row in
`~/context/finances/purchases/` with item, total, order number, date, and
the words Chris said. The finance hub already reads that folder shape.

## Part 5: games

**2048** is the proof that the hands work, and it is also where a model per
move would be wrong. Four moves a second is the goal, so:

- `game_2048.py` reads the board from the DOM (`.tile-position-x-y` and
  `.tile-N` classes) into a 4x4 grid. No photo needed.
- A local expectimax, depth 3, picks the move in under 20 ms.
- `key` sends the arrow. Repeat until the game says over or Chris says
  stop. No model call after the first one that starts the job.
- The pilot starts it, says "playing", and the bar shows the score. The
  model is asked once at the end for one sentence about the result.

"Let me try" ends the job and leaves the page up. "Your turn" starts it
again from the current board.

**Any other game** is the generic loop with a photo and `key` at one move
a second, honest about being slow. It exists so "play snake" is not a
refusal, and it is not a promise.

## Part 6: proving it

The order the project already uses, and one new harness.

- **Unit tests** (`tests/`): the policy tiers, the caps and the day total,
  the Amazon readers against saved HTML, the 2048 parser and solver, the
  walker v2 against fixture pages. Free and fast.
- **`tools/panel_e2e.py`** gets steps for every new act: a key press that
  changes 2048, a `click_at` that lands, a `shot` under 150 KB, a
  `scroll_run` that stops on stop, a `wait_for` that times out cleanly.
- **`tools/pilot_e2e.py`**, new. Three goals against the live stage, no
  voice, no real money:
  1. Wikipedia: "find the population of Lima" ends with the number in the
     summary. Proves the generic loop.
  2. 2048: reaches a 256 tile inside 60 seconds. Proves the hands.
  3. A fake shop, `web/shop.html`, served by homectl: search, add to cart,
     checkout, ceremony. Proves the caps and the yes gate without Amazon.
     The yes is fed through the same door the room uses, so a job that
     accepts a yes from the wrong voice fails here.
- **`tools/exam.py`** gets a browsing section: the words he says about a
  page compared against what the page says.
- **QA.md** gets a browser section: Amazon shows his name, "scroll for me"
  moves within a second, "stop" stops within a beat, a placed order under
  the cap asks once, over the cap asks for the amount.

## Order of work

Each phase ships on its own and is useful on its own.

| Phase | What | Days | Done when |
|---|---|---|---|
| 0 | The spike: key, click_at, shot, Amazon in the panel | 0.5 | Four yes/no answers written at the top of this file |
| 1 | The hands: acts, walker v2, routes, panel_e2e steps | 2 | Every act passes panel_e2e on the laptop stage |
| 2 | The pilot: job, loop, generic skill, `do` in the voice, kill switch, heartbeat | 2 | Wikipedia goal passes; "stop" works from the room |
| 3 | Fluency: pointer, bar line, continuous scroll, fast lanes, zoom | 1 | QA browser section passes on the laptop |
| 4 | 2048 | 0.5 | 256 tile in 60 s |
| 5 | Buying: policy tiers, caps, ceremony, Amazon skill, fake shop, receipt | 2.5 | Fake shop passes; one real order under $20 with Chris in the room |
| 6 | The Mini: build.sh, deploy, sign in by hand, QA on the real TV | 0.5 | The QA section passes on the TV |

Nine days. Phase 5 is last on purpose: the caps and the ceremony are the
part that must not ship half done.

## What this touches

- `BurseStage/Sources/BurseStage/BrowserPanel.swift`: the new acts, the
  user agent, zoom, the bar line. `StageWindow.swift`: the dispatch.
  `PanelChrome.swift`: the status line. `DoodleLayer.swift`: the pointer.
- `ui/src/bridge.js`: one line per act.
- `server.py`: the routes, the fast lanes, `/pilot/*`, the result shapes.
- `homectl/browse.py`: walker v2. `homectl/live.py`: the `do` action, the
  stop words, `_stage_call` rows. `homectl/settings.py`: the buy settings.
- `homectl/pilot/`: new.
- `web/shop.html`: new, test only.
- `tests/`, `tools/panel_e2e.py`, `tools/pilot_e2e.py`, `QA.md`, `README.md`
  (the tools table and one rule: "a job, not a click").

## Traps, from the notes that already exist

- `swift build` is not enough. `BurseStage/build.sh`, then
  `launchctl kickstart -k` to keep the mic grant.
- The walker is cached for two minutes in the app. Compare the byte count
  in `status.json` before doubting an edit.
- Two doors to every tool. A new action goes in `_stage_call` once, or the
  laptop and the bedroom drift.
- A push is a deploy, and it unmutes the room. Ask before pushing.
- The TV is shared. Every e2e run puts a panel on it. Ask, or run on the
  laptop stage (`BurseStage/laptop.sh --local`).
- A claim is not an observation. `landed` after every act, a photo before
  every decision, and the order read from the page before the click.

## Open questions for Chris

- The cap defaults: $100 an order, $300 a day. Change them?
- How Amazon does 2FA on his account (SMS, app, none). It decides whether
  the ceremony can finish without his phone.
- Should the pilot also run on the laptop stage, or the bedroom only?
