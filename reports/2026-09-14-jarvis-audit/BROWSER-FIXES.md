# Jarvis browser follow-up — September 14, 2026

## Fixed

- **Clicks survive page updates.** The page reader used to number controls from scratch on every pass. On YouTube, a video returned as `ref_21` became a “Physics” filter before the click arrived. Each DOM element now keeps its own handle for the life of the document. Insertions, hiding and reordering preserve identity; replacement elements get new handles. Existing label and page checks still run before clicking.
- **Pointer clicks aim inside links.** A wrapped Wikipedia link had one bounding rectangle spanning two lines. Its center hit the surrounding paragraph. The reader now uses the largest visible fragment, clipped to the viewport. Horizontal offscreen elements are also correctly marked offscreen.
- **Completion means ready for the next job.** The pilot previously published a finished status while its model session was still disconnecting. The next request was rejected. Pollers now wait through cleanup, and spoken completion waits until the worker has released the browser.

## Verification

- Final full unittest run, including the concurrent camera updates: **1,825 passed** in 131.0 seconds. The earlier run also passed all 1,815 tests then present.
- New browser regressions exercise wrapped links, partial visibility, resizing, inserting controls, replacing elements and hiding/showing them in real headless Chrome. Job regressions exercise cleanup admission and spoken completion.
- Real native `WKWebView` journey: **32/32 passed**, including YouTube navigation, seeking, pause/restart, result selection, Wikipedia coordinate clicks, page reads, scrolling, screenshots and zoom. The screenshot request returned 203 KB in 46 ms in this run.
- The live-site harness now waits through advertisements before testing a sixty-second seek, checks result counts while on the results page, records click refusals, and avoids navigating back after a failed click.
- Autonomous pilot journey: **11/11 passed**. Wikipedia research completed in **19.3 seconds**. The following 2048 job started cleanly, reached a 128 tile at **21.2 seconds**, and finished the 90-second test with a 512 tile. The pretend shop completed in **95.6 seconds**, passing all seven checks, including confirmation, a non-answer keeping the question open, and receipt filing. The harness restored buying to off afterward.

The native tests ran locally with microphone and room audio disabled, using `JARVIS_PROFILE=dev` with no real actuators enabled.

## Voice tuning still needs room evidence

This follow-up changes browser reliability. It does not claim improved recognition over television dialogue. The prior release's speech gate remains installed and healthy on the Mini. A useful next voice pass needs representative room recordings or supervised trials covering distance, TV speech, soft speech and interruptions; synthetic utterances alone cannot establish those error rates.

## Release status

Deployed commit **`2ce2ad6`** to GitHub and the Mini at about **10:20 p.m. Pacific**. The existing camera changes through `13c3786` were incorporated before the final test run.

The deploy hook verified the speech model's checksum and inference, restarted the server, ears and watcher, and requested a warm-brain session rebuild. All five relevant daemons (including the native stage) have running processes. Production `/health` and fresh `/voice/health` both report healthy; the speech gate is loaded, transcription is ready, and the active microphone is processing frames. `/stage/panel-js` serves both browser fixes. The native stage reports hosting, matching state and confirmed rendering. Announcements remain off, and the observed scene remains the ambient cards. No real-TV browser journey or additional phone notification was sent for this release.
