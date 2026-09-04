# Night backlog

Ranked, best first. A BUILD session takes the first `[ ]`. Marks: `[ ]` open,
`[~] n` in progress by session n, `[x] <sha>` done, `[!] reason` blocked,
`[?] question` needs Chris. The SCOUT session may rerank and add, but the
OP items stay on top: they are what Chris asked for tonight, in his words:
"Make Jarvis the best possible operator. QA the hell out of it. Test his
ability to browse the internet. Every clickable element on a page gets a
highlighted key, I say the key out loud, and he clicks it. Full screen,
minimize, go home must work and be thoroughly tested. Study my commands,
find what goes wrong, fix it, test the fix by simulating my behavior, repeat."

`night/FINDINGS.md` has the failures from tonight's logs with his exact
strings. Every OP item's proof replays those strings.

## Operator (Chris's ask tonight)

- [ ] **OP-01: the audit timeline.** Promise: one command shows what Chris
  said, what Jarvis said, which tool ran with what arguments, what the panel
  did (element label, box, landed URL and title, walker errors), all on one
  clock. Seam: `var/conversation.jsonl` (turn rows from `homectl/convo.py`),
  `BurseStage/stage.log` (no timestamps today, and "panel read failed: A
  JavaScript exception occurred" hides the exception), the act results on
  `/stage/act-result`, `pilot.log`. Build: (a) `tools/audit.py [--since 3h]
  [--host mac-mini]` that merges those sources into a timeline like
  `night/FINDINGS.md` and flags claim-vs-landed mismatches, spoken payloads,
  interrupted long answers, walker errors; (b) timestamps on every stage.log
  line and the real JS exception text; (c) a `browse` row in the turn log
  carrying ref, label, box, landed. Proof: unit tests on fixture logs; run it
  on the copied logs in `night/logs/mini/` (the runner copies them there) and
  check it finds every item in FINDINGS.md sections 1 to 5. Size M.
- [ ] **OP-02: the walker survives YouTube.** Promise: on
  `youtube.com/results?search_query=skateboarding` the page reader returns
  the result rows with their titles, never "A JavaScript exception occurred".
  Seam: `browse.SNAPSHOT_JS` in `homectl/browse.py`, the Swift read in
  `BrowserPanel+Acts.swift`. Fix: per-element try/catch, walk open shadow
  roots, cap work, and return partial results with an `errors` list rather
  than throwing. Proof: `tools/headless.py` (build it: headless Chrome +
  DevTools protocol over `websockets`) runs SNAPSHOT_JS on a saved YouTube
  results fixture under `tests/fixtures/pages/` and on a synthetic page with
  shadow DOM and a throwing getter; unit tests assert the rows come back.
  Size M.
- [ ] **OP-03: keys on everything clickable (the Vimium idea).** Promise:
  when a page is on the panel, every clickable element wears a small
  numbered badge (1, 2, 3...) that is readable from the bed; Chris says
  "twelve", "click twelve", "number twelve", "press 12" and that element is
  clicked with no model in the loop; the badges follow the page (redraw on
  scroll and page change, stale numbers refused with one short sentence).
  Design: numbers, not letters (the transcriber confuses B, D, E, P). The
  walker already gives every element a ref and a box in screen fractions:
  the hint set is the walker snapshot plus a number per ref, kept in
  `homectl/stage.py` per snapshot epoch. Drawing: an in-page overlay
  injected by the same JS (positioned by the boxes, high contrast, 28px at
  1080p) or the stage's doodle layer; pick the one that survives page
  scripts. Spoken side: a fast lane in `server._fast_intent` (and the ear's
  fast path if it is the door) for the number grammar, wired to
  `/stage/click` for that ref, answer from `landed`. Voice: `browse` gains
  `action="hints"` on and off, and hints come on by themselves when a click
  command fails to resolve ("which one?" becomes "say the number"). Proof:
  headless Chrome through `tools/headless.py`: overlay draws N badges = N
  clickable elements on three fixtures (YouTube results, an age gate with
  an overlay, a Google sign-in chooser), badge for "I am 18 or older" is
  found and clicking its number lands on the next page; unit tests for the
  grammar ("twelve", "one two", "click number 12", "12 please"), for the
  stale-epoch refusal, and for the fast lane not calling the model. Size L:
  split OP-03a (walker + numbering + overlay JS, headless proof), OP-03b
  (fast lane + grammar + landed answer), OP-03c (auto-on when a click fails,
  and the Swift side if any, marked not run on WKWebView). Read
  `design/BROWSER.md` Part 1 and 3 first.
- [ ] **OP-04: "the first one" is the first result, not the first link.**
  Promise: on a search results page, "click the first one / first video /
  first link" opens the first result in the main content, never a header or
  sidebar link (tonight: `ref_3 "YouTube Premium Home"`). Seam: `pick` and
  `stage_click` targeting in `homectl/browse.py` / `homectl/stage.py`, the
  walker's headings and landmarks. Fix: rank by landmark (main, results
  list) over nav/header/footer, and return the label of what was chosen so
  the spoken line names it ("opening Skateboarding Tricks 101"). Proof:
  fixture tests with a YouTube-like page; the spoken line names the result.
  Size S.
- [ ] **OP-05: the panel words are fast lanes, and tested.** Promise: "full
  screen", "make it bigger", "half", "smaller", "minimize", "close it",
  "go home", "back to your screen", "go back", each lands in under a second
  with no model, from any door, including inside a compound sentence ("Okay,
  go to arrowme.com. Jarvis, go home." at 00:20:22 took 9.2 s). Seam:
  `server._fast_intent`, `live.py` `_GROW_WORDS` and the `go home` force,
  `ears.py` fast path (Mini file: smallest diff). Proof: tests that speak
  each phrase to the dev server and read the stage state after (panel
  frame, home), timing under one second, the compound sentence. Size M.
- [ ] **OP-06: a payload is never spoken.** Promise: text that looks like a
  tool payload (`response:queue{...}`, braces with `key:value` runs) is
  never sent to speech; the model's real sentence after it is. Tonight
  00:24:01. Seam: the speech path in `homectl/live.py` / `homectl/speech.py`
  / `homectl/style.py`. Proof: unit test with the exact string from
  FINDINGS.md section 4. Size S.
- [ ] **OP-07: look_up comes back readable.** Promise: a look_up result is
  plain text the model can quote in one line, with the detail on the screen.
  Tonight 00:29:26 and 00:29:43: "I can't read what came back". Seam: the
  `look_up` tool in `homectl/live.py` and whatever it calls. Find the actual
  return shape first (size, encoding, HTML?). Proof: unit test on a captured
  result. Size S.
- [ ] **OP-08: the replay harness.** Promise: `tools/replay_e2e.py` replays
  Chris's own command strings from FINDINGS.md against the dev server and
  headless Chrome fixtures, grades the landed state (URL, title, element
  label) and the spoken line (matches the observation, at most two short
  sentences), exits nonzero on any miss, and prints a table. This is the
  definition of "works" for the night; the CRITIC runs it. Seam:
  `tools/pilot_e2e.py`, `tools/qa_actions.py`, `tools/exam.py` (read-only,
  copy its grading style). Size M. Take it right after OP-02 so later items
  have a judge; extend it with each OP item.
- [ ] **OP-09: click, then look, then speak.** Promise: every click answer
  is built from the fresh read after the click. If the page did not change,
  he says so once, in the same breath ("Clicked Continue, but the page did
  not change") and never "Clicked it" followed by a correction. Seam: the
  `landed` result in `browse.py` and the `browse` tool's spoken line in
  `live.py`. Proof: fixture where the click is inert; the spoken line
  carries the observation. Size S.
- [ ] **OP-10: a diagnosis goes on the screen.** Promise: "diagnose it",
  "why does X", "what can you do" get one spoken sentence and a card with
  the rest, never a paragraph he has to interrupt (FINDINGS section 6).
  Seam: `homectl/style.py`, the display tool, `web/weather.html` as the
  pattern. Proof: length test on the spoken part plus a display call. Size S.
- [ ] **OP-11: the first seconds after a snap wake.** Promise: a snap wake
  that connects also hears the first sentence; three "0 turns, model
  returned nothing" in eight minutes (01:12 to 01:20) get an explanation in
  the log naming the observation. Seam: `ears.py` wake hand-off (see the
  2026-09-01 fix "snapshot at the wake"), the `recent` audio fed to the
  session. Proof: unit test with a synthetic snap wake and audio before and
  after it. Size M. Careful: `ears.py` runs the Mini's ear; smallest diff.

## Stage and companion (after the operator items)

- [ ] **ANIM-01: the orb reads from the bed.** Listening, thinking and
  speaking are three motions Chris can tell apart at couch distance, and the
  change between them is a movement, not a cut. Seam: `ui/src/Circle.jsx`.
  Proof: build passes; shots of `/os` in each state differ. Size M.
- [ ] **ANIM-02: the deck moves, never cuts.** Every card change is a
  motion, text readable at TV distance, the full-bleed photo drifts. Seam:
  `ui/src/stage.jsx`, `ui/src/os.css`. Proof: shots 6 s apart differ, no
  layout jump. Size M.
- [ ] **DRAW-01: forms that never repeat.** Strange attractors (Lorenz,
  Aizawa, Thomas) and a superformula family, crisp lines on black, seeded.
  Seam: `homectl/shape.py`, `ui/src/shape.js`. Proof: recipe tests in the
  style of `tests/test_a_shape_is_data_not_a_renderer.py`; a nonblank shot.
  Read `design/VISUALS.md` first. Size M.
- [ ] **VIS-01a: a presentation is a thing, not a string.** First slice of
  spec.md VIS-01: `homectl/present.py` turns an answer into one of the
  trusted layouts, keeps history for "go back", exposes target ids. Wire
  into `homectl/stage.py` and the display tool. Proof: unit tests. Size M.
- [ ] **QUIET-01: silent failures get a line.** Every swallowed exception in
  `homectl/` gets a log line naming the observation. Size S.
- [ ] **DOC-01: ARCHITECTURE.md is empty.** Write it from the code, one
  page, plain words. Take this only when nothing above is open. Size S.
