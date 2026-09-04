# Night journal

## For Chris

(questions and decisions, one line each)

---

## SMOKE 0, 01:48
Story: none (probe of the fence)
Outcome: The fence holds. Every tool a session needs works, and every tool that could reach the room is denied.
Proof: tests.test_the_clock: 8 tests, OK. `cd ui && npm run build`: "../web/os.html 798.15 kB, gzip 224.65 kB, built in 679ms", web/os.html unchanged after the build. `night/shot.sh web/os.html`: night/logs/shots/smoke.png, 21311 bytes. `night/devserver.sh start`: /health returned ok true, service homectl, profile dev, speaker null, connected false; stopped clean. Denied, as expected: `git push origin night/2026-09-04`, `ssh mac-mini true`, `say hi`, `open .`, `git stash list`.
Files: night/JOURNAL.md
Commit: this block only
Deferred: none
Next: SCOUT 1 rewrites night/BACKLOG.md.

## SCOUT 1, 02:10
Story: none (the plan)
Outcome: night/BACKLOG.md is rewritten: 12 operator items and 2 stage items, ranked. The headless harness and the walker fix come first, because the walker throws on one bad element and nothing else tonight can be proved without a page it can read. Numbered keys are split into three sizes (overlay, spoken lane, auto-on). The spoken payload item changed shape: the live session speaks with the model's own audio, so the fix is to cut playback when the transcript reads like a payload, not to strip text. The audit timeline moved to the bottom of the operator list.
Proof: seams read, not run. browse.SNAPSHOT_JS has no try/catch and no shadow root walk (homectl/browse.py:71). tools/cdp_probe.py already drives DevTools over websockets. server._clickable_like, _like, _panel_click, _landed, _lookup and live._GROW_WORDS exist at the lines the backlog cites. tests/fixtures/pages/ and tools/headless.py do not exist yet.
Files: night/BACKLOG.md, night/JOURNAL.md
Commit: this block with the backlog
Deferred: none
Next: BUILD 2 takes OP-01 (tools/headless.py and the four page fixtures).
