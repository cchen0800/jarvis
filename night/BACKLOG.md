# Night backlog

Ranked, best first. A BUILD session takes the first `[ ]`. Marks: `[ ]` open,
`[~] n` in progress by session n, `[x] <sha>` done, `[!] reason` blocked,
`[?] question` needs Chris. The SCOUT session rewrites this file first.

Read-only tonight (dirty in main from the browser agent): `server.py`,
`homectl/stage.py`, `homectl/live.py`, `homectl/browse.py`,
`homectl/permissions.py`, `homectl/voices.py`, `homectl/pilot/*`, `ears.py`,
`ui/src/bridge.js`, `web/shop.html`, the three `BurseStage` panel files,
`README.md`, `HANDOFF.md`, `design/BROWSER.md`, `tools/qa_actions.py`, and
five tests. `web/os.html` is generated and may be rebuilt. Anything that
needs those files waits for the morning merge.

## Seed (written 2026-09-04 01:30 by the session that built the night shift)

- [ ] **ANIM-01: the orb reads from the bed.** Promise: listening, thinking
  and speaking are three motions Chris can tell apart at couch distance, and
  the change between them is a movement, not a cut. Seam: `ui/src/Circle.jsx`
  (the orb is a gradient video clipped to a disc; its speed follows the
  speech envelope). Proof: the vite build passes; `night/shot.sh` of `/os`
  from the dev server in each state, nonblank and visibly different; a unit
  test on the envelope model if one is in JS-free code. Size M.
- [ ] **ANIM-02: the deck moves, never cuts.** Promise: every card change on
  the resting screen is a motion (position, scale, opacity), text is
  readable at TV distance (minimum sizes), and the full-bleed photo drifts
  slowly instead of sitting still. Seam: `ui/src/stage.jsx`, `ui/src/os.css`
  (Framer Motion is already in). Proof: build passes, two shots 6 s apart
  differ, no layout jump between cards of different heights. Size M.
- [ ] **DRAW-01: forms that never repeat.** Promise: the daytime drawings
  include strange attractors (Lorenz, Aizawa, Thomas) and a superformula
  family, each a crisp line drawing on black (no bloom on structured kinds,
  Chris's rule), seeded so the same recipe draws the same thing. Seam:
  `homectl/shape.py` (recipes as data) and `ui/src/shape.js` (renderer).
  Proof: tests in the style of `tests/test_a_shape_is_data_not_a_renderer.py`
  for the new recipes; a shot of `ui/lab.html` or `/os` with the new kind,
  nonblank. Size M. Read `design/VISUALS.md` first.
- [ ] **VIS-01a: a presentation is a thing, not a string.** Promise: the
  first slice of spec.md VIS-01. A pure module `homectl/present.py` that
  turns an answer into one of the trusted layouts (statement, comparison,
  steps, timeline, gallery, queue, evidence), keeps a history so "go back"
  can work, and exposes stable target ids for later highlighting. No
  rendering, no route (the stage and the server are read-only tonight).
  Proof: unit tests for layout choice, history, and target ids. Size M.
  Wire it into `homectl/stage.py` on a later night.
- [ ] **CTX-01: a correction sticks and the old preference is auditable.**
  Promise: Chris says "I don't like X anymore"; the next suggestion respects
  it, and the old preference is kept as retired with a date, not deleted.
  Seam: `homectl/journal.py`, `homectl/lessons.py` (observe/retire already
  exist). Proof: unit tests with a fixed clock. Size M.
- [ ] **QUE-02: "give me something short" knows how long things are.**
  Promise: the TV queue can answer a duration filter and admits when it does
  not know a length. Seam: `homectl/tvqueue.py` (extend compatibly: optional
  fields, old files still load). Proof: old-format fixture loads unchanged;
  filter tests. Size S.
- [ ] **QUIET-01: silent failures get a line.** Promise: any place in the
  non-read-only `homectl/` modules that swallows an exception without a log
  line naming the observation gets one (the README rule "recover without
  him"). Seam: `grep -n "except Exception: *pass"` and friends. Proof: a
  test per changed site where practical; the suite green. Size S.
- [ ] **TOY-00: the toy sandbox page.** Promise: `web/toy.html` loads a
  generated artifact in a sandboxed iframe with a strict CSP (no network, no
  top navigation, no storage, no forms, no popups) and a narrow postMessage
  bridge for declared controls; two seed toys (particles, generative art)
  render a nonblank first frame. No server route tonight (server.py is
  read-only); the page is static. Proof: shots of both seeds; a test that
  parses the CSP and the bridge allowlist. Size L, split: TOY-00a page and
  CSP, TOY-00b seeds. Spec: `spec.md` Stage 5.
- [ ] **DOC-01: ARCHITECTURE.md is empty.** Promise: CLAUDE.md calls it the
  target shape; it is a zero-byte file. Write it from the code: processes,
  ports, the two doors to every tool, the stage, the pilot, the fences.
  Plain words, one page. Proof: none but a reread. Size S. Take this only
  when nothing above is open.
- [!] waiting on browser merge: Stage 0 routes (`/jobs`, `/outbox`,
  `/approvals/pending`) and the "stop" fast lane in `server.py`; VIS-01
  wiring in `homectl/stage.py`; pilot skills; anything in `homectl/live.py`.
