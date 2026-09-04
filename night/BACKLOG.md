# Night backlog

Ranked, best first. A BUILD session takes the first `[ ]`. Marks: `[ ]` open,
`[~] n` in progress by session n, `[x] <sha>` done, `[!] reason` blocked,
`[?] question` needs Chris.

Chris's ask tonight, in his words: "Make Jarvis the best possible operator.
QA the hell out of it. Test his ability to browse the internet. Every
clickable element on a page gets a highlighted key, I say the key out loud,
and he clicks it. Full screen, minimize, go home must work and be thoroughly
tested. Study my commands, find what goes wrong, fix it, test the fix by
simulating my behavior, repeat."

`night/FINDINGS.md` has the failures from tonight's logs with his exact
strings. Every OP item's proof replays those strings.

## What the scout found (02:05)

- The walker `browse.SNAPSHOT_JS` (`homectl/browse.py:71`) has no try/catch
  and never enters a shadow root. One throwing element kills the whole read,
  which is finding 2. Nothing else tonight works until it survives, so the
  harness and the walker come first.
- There is no `tests/fixtures/pages/` and no `tools/headless.py`.
  `tools/cdp_probe.py` already speaks the DevTools protocol with
  `websockets`, so the harness is an extension of it, not an invention.
- `server._clickable_like` (`server.py:2610`) already picks by words and
  never asks. Tonight's "which one?" answers came from the model, which
  answered before calling the tool. Numbered keys make the model
  unnecessary for a click, which is the structural fix.
- The live session speaks with the model's own audio
  (`response_modalities=["AUDIO"]`, `homectl/live.py:3161`). A payload the
  model reads aloud cannot be stripped from text before speech. It can be
  cut: the output transcript arrives while he talks, and the stop path in
  `test_he_stops_talking.py` already ends playback.
- The audit timeline (last night's OP-01) needs the Swift log to gain
  timestamps and the Mini's files. It is a tool for Chris, not a change he
  can hear, so it moves to the bottom of the operator list.

## Operator (Chris's ask tonight)

- [x] 6d26ea5 (tools/headless.py, re-landed by CRITIC 4 from BUILD 2's rejected 77e02cf) **OP-01: the headless eye and hands.** Promise: a BUILD session can
  load a page with no window and no sound, run the walker on it, click by
  ref, and photograph it. Seam: `tools/cdp_probe.py` (DevTools over
  `websockets`), `browse.SNAPSHOT_JS`. Build: `tools/headless.py` with
  `open(path_or_url)`, `snapshot()` (runs SNAPSHOT_JS with the real MAX
  values), `click(ref)`, `shot(out.png)`, `eval(js)`, a `--keep` flag, and
  Chrome started with `--headless=new --remote-debugging-port=9333
  --user-data-dir=<tmp>`. Fixtures under `tests/fixtures/pages/`: (a)
  `youtube_results.html`, the rendered DOM of a real YouTube search for
  skateboarding with scripts stripped, saved once tonight; (b)
  `age_gate.html`, a page with a modal overlay ("I am 18 or older", "Accept
  all cookies") over a page of links; (c) `sign_in_chooser.html`, "Continue
  with Google" and "Continue with Apple" side by side; (d)
  `shadow_and_throw.html`, a custom element with an open shadow root that
  holds a button, and an element whose `className` getter throws. Proof:
  `tests/test_the_headless_eye.py` opens each fixture, asserts the walker
  returns rows, and a shot is nonblank. Skips clean when Chrome is missing.
  Size M.
- [x] 6d26ea5 (proved on a hostile fixture, not on youtube.com; a saved real results page is still worth adding) **OP-02: the walker survives YouTube.** Promise: on the YouTube
  results fixture the page reader returns the result rows with their
  titles, never "A JavaScript exception occurred". Seam: `browse.SNAPSHOT_JS`
  (`homectl/browse.py:71`), the Swift read at `BrowserPanel.swift:567`.
  Fix: per-element try/catch, collect elements from open shadow roots too,
  cap work, return partial rows plus an `errors` list with the exception
  text instead of throwing, and make the Swift log line carry the JS
  exception text (mark it "not run on a WKWebView tonight"). Proof: a test
  on `shadow_and_throw.html` fails before the change (the read throws or the
  shadow button is missing) and passes after; the YouTube fixture returns
  at least ten rows whose labels are video titles. Size M.
- [x] 2cb1a82 (HINTS_JS and HINTS_OFF_JS in homectl/browse.py; the badge hides the first letters, move it outside the box when there is room) **OP-03a: every clickable thing wears a number.** Promise: when a page
  is on the panel, each clickable element carries a numbered badge (1, 2,
  3...) that is readable from the bed: high contrast, about 28 px at 1080p,
  drawn on the element's top-left corner, redrawn on scroll and after a page
  change, and gone on `off`. Numbers, never letters: the transcriber
  confuses B, D, E and P, and "twelve" is unambiguous. Design: the badge
  number is the walker's ref number, so no second numbering exists. The
  overlay is one more JS string next to SNAPSHOT_JS (`browse.HINTS_JS`,
  on and off) that positions from the same boxes, in a container with
  `pointer-events: none` and a top z-index so page scripts cannot hide it.
  Overlay elements are excluded from the walker. Proof: headless on all
  four fixtures: the number of badges equals the number of walker rows;
  the badge for "I am 18 or older" sits inside that element's box; a shot
  of the age gate with badges looked at by the session. Read
  `design/BROWSER.md` Part 1 and 3 first. Size M.
- [x] b619fbb (text door and the ear's /ask path; the grammar is voice_intents.click_number, but the live session does not call it yet: wire it as a lane next to bedtime_lane in live.py, and OP-09 should replay "click twelve" against the dev server) **OP-03b: he says the number, the click lands, no model.** Promise:
  "twelve", "click twelve", "number twelve", "press 12", "12 please", "one
  two" click ref 12 in under a second from any door, and the answer is the
  landed observation ("Opened Skateboarding Tricks 101"). A number from a
  stale read is refused with one short sentence ("the page changed, say the
  number again"). Seam: `server._fast_intent` (`server.py:1116`) for the
  grammar, `server._panel_click` (`server.py:2936`) for the click and the
  label check, `_landed` for the answer, `homectl/stage.py` `_ACTS` epoch
  for staleness. Also `live.py`'s fast words (`_GROW_WORDS`, line 1563)
  so a number heard inside the live session takes the same lane. Proof:
  unit tests for the grammar (each phrase and three non-matches like "at
  twelve" and "twelve dollars"), the fast lane never calling the model, and
  the stale refusal; a dev-server test that speaks "click twelve" and reads
  the stage act row. Size M.
- [x] 4ad90df (server, live tool `stage_hints`, bridge.js, Swift `panelHints` compiled and not run on a WKWebView tonight; a tie is two on-screen controls with the same words) **OP-03c: numbers come on by themselves.** Promise: when a click by
  words finds nothing or several ("press continue" with two Continues), the
  badges come on and he hears "say the number". The `browse` tool gains
  `action="hints"` with `value` on or off so he can ask for them too. Seam:
  `_panel_click`'s "nothing on the screen says" and `others` paths, the
  tool schema in `live.py`. Proof: fixture test where "continue" matches
  two elements: hints are on after the call and the spoken line is one
  sentence. Size S.
- [x] a1fcafa (a saved real results page is at tests/fixtures/pages/youtube_results.html; the thumbnail and the title fold into one video named by its title) **OP-04: "the first one" is the first result, not the first link.**
  Promise: on the YouTube fixture, "click the first one / first video /
  first link" opens the first result in the main content, never
  `ref_3 "YouTube Premium Home"`, and the spoken line names it. Seam:
  `_like` and the furniture ranking in `server.py`, `browse.SNAPSHOT_JS`
  `isFurniture`. Proof: a test on the YouTube fixture asserting the label of
  the chosen element is a video title and the spoken line contains it.
  Size S. Take it right after OP-02; it may already pass.
- [x] bcaa077 (cap after ranking, on-screen first, then content below the fold; MAX_ELEMENTS 150; dropped rows lose their stamp) **OP-04b: the read runs out before the third video.** Promise: on the
  YouTube results fixture "the third one" and "the fifth one" click the
  third and fifth videos. Found by BUILD 7: the walker stops at 90 elements
  in document order, YouTube's sidebar and header are the first 63, so a
  read holds two videos and a Shorts shelf, and `_panel_pick({"nth": 3})`
  answers "there are only 2 to choose from". Seam: `browse.SNAPSHOT_JS`
  (`MAX`, the collect loop), `browse.MAX_ELEMENTS`. Fix: cap after the
  ranking, content first, so furniture is what gets cut; the refs stay
  document order and the badges (HINTS_JS) must draw only the refs the read
  kept. Proof: on `tests/fixtures/pages/youtube_results.html`,
  `server._results` returns at least ten videos and the badge count equals
  the row count. Size S.
- [x] fecf1d3 (the click result carries `say` from `_click_sentence`; `_landed(before=)` compares address, title and first words) **OP-05: click, then look, then speak.** Promise: every click answer is
  built from the fresh read after the click. If the page did not change he
  says so once, in the same breath ("Clicked Continue, but the page did not
  change"), never "Clicked it" followed by a correction. At most two short
  sentences. Seam: `_landed` in `server.py`, the `browse` tool result in
  `live.py`, `homectl/style.py`. Proof: fixture where the click is inert:
  the `say` carries the observation; a fixture where it navigates: the
  `say` carries the new title. Size S.
- [ ] **OP-06: the panel words are fast lanes, and tested.** Promise: "full
  screen", "make it bigger", "half", "smaller", "minimize", "close it",
  "go home", "back to your screen", "go back" each land in under a second
  with no model, from any door, including inside a compound sentence ("Okay,
  go to arrowme.com. Jarvis, go home." took 9.2 s). Seam: `_fast_intent`,
  `live.py` `_GROW_WORDS` and the `go home` force (line 3606), `ears.py`
  fast path (Mini file: smallest diff). Proof: tests that speak each phrase
  to the dev server and read the stage state after (panel frame, home),
  and the compound sentence. Size M.
- [x] 144db37 (the TV route speaks the output transcript, so the cut is a mute of the rest of the turn; on the phone route only the buffered audio is flushed) **OP-07: a spoken payload is cut off.** Promise: when the output
  transcript of the live session starts to read like a payload
  (`response:queue{`, a brace with `key:value` runs), playback stops within
  a second and he hears the model's real sentence after it, or nothing.
  Tonight 00:24:01 he heard the whole thing. Seam: the output transcription
  handler in `homectl/live.py` (around line 3171), the stop path proven in
  `tests/test_he_stops_talking.py`. Proof: unit test feeding the exact
  string from FINDINGS.md section 4 as transcript chunks: the stop fires
  and the log names the observation ("cut a payload"). Size S.
- [ ] **OP-08: look_up comes back readable.** Promise: a look_up result is
  plain text the model can quote in one line, with the detail on the
  screen. Tonight 00:29:26 and 00:29:43: "I can't read what came back".
  Seam: `server._lookup` (`/stage/lookup`, `server.py:4657`),
  `live._lookup_body`. Find the real return shape first (size, encoding,
  HTML, a screenshot the model cannot read?). Proof: a unit test on a
  captured result asserting the tool result has a `text` field under 600
  characters of plain words. Size S.
- [ ] **OP-09: the replay harness.** Promise: `tools/replay_e2e.py` replays
  Chris's own strings from FINDINGS.md sections 1 and 3 against the dev
  server and the fixtures through `tools/headless.py`, grades the landed
  state (URL, title, element label) and the spoken line (matches the
  observation, at most two short sentences), exits nonzero on any miss, and
  prints a table. This is the night's definition of "works"; the CRITIC
  runs it. Seam: `tools/pilot_e2e.py`, `tools/qa_actions.py`, the grading
  style of `tools/exam.py` (read-only, copy the idea). Size M. Extend it
  with each OP item that lands after it.
- [ ] **OP-10: a diagnosis goes on the screen.** Promise: "diagnose it", "why
  does X", "what can you do" get one spoken sentence and a card with the
  rest, never a paragraph he interrupts (five `interrupted` flags tonight).
  Seam: `homectl/style.py`, the display tool, `web/weather.html` as the
  pattern, `tests/test_he_shows_it_instead_of_reading_it.py`. Proof: a
  length test on the spoken part plus a display call for those phrasings.
  Size S.
- [ ] **OP-11: the first seconds after a snap wake.** Promise: a snap wake
  that connects also hears the first sentence; three "0 turns, model
  returned nothing" in eight minutes (01:12 to 01:20) get a log line naming
  the observation. Seam: `ears.py` wake hand-off (the 2026-09-01 "snapshot
  at the wake" fix), the `recent` audio fed to the session. Proof: unit test
  with a synthetic snap wake and audio before and after it. Size M. Careful:
  `ears.py` runs the Mini's ear; smallest diff.
- [x] b9aa563 and 8da5843 (tools/audit.py; the Swift clock and exception text compiled, not run on a WKWebView tonight) **OP-12: the audit timeline.** Promise: `tools/audit.py [--since 3h]`
  merges `var/conversation.jsonl`, `stage.log`, the act results and
  `pilot.log` into one timeline like FINDINGS.md and flags claim-vs-landed
  mismatches, spoken payloads, interrupted long answers and walker errors.
  Seam: `homectl/convo.py` turn rows, `homectl/stage.py` act rows,
  `BurseStage/Sources/BurseStage/Log.swift` (add timestamps, "not run on a
  WKWebView tonight"). Proof: unit tests on the copies in `night/logs/mini/`
  finding every item in FINDINGS.md sections 1 to 5. Size M. Last of the
  operator items: it helps Chris read the next bad night, it does not
  change one.

## Stage (only when every operator item is done or blocked)

- [ ] **ANIM-01: the orb reads from the bed.** Listening, thinking and
  speaking are three motions Chris can tell apart at couch distance, and the
  change between them is a movement, not a cut. Seam: `ui/src/Circle.jsx`,
  `ui/src/os.css`. Proof: `cd ui && npm run build` passes, `web/os.html`
  committed with it; shots of `/os` in each state differ and are looked at.
  Read `design/VISUALS.md` and one motion SKILL.md under `~/design-skills/`
  first. Size M.
- [ ] **DRAW-01: forms that never repeat.** Strange attractors (Lorenz,
  Aizawa, Thomas) and a superformula family, crisp lines on black, seeded.
  Seam: `homectl/shape.py`, `ui/src/shape.js`. Proof: recipe tests in the
  style of `tests/test_a_shape_is_data_not_a_renderer.py`; a nonblank shot.
  Size M.

Parked from last night's list, not ranked tonight: the deck motion
(ANIM-02), a presentation object (VIS-01a), a line for every swallowed
exception (QUIET-01), ARCHITECTURE.md (DOC-01). Take them only if the two
stage items are done.
