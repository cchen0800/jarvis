# Voice speed and hearing over television

Release: `5e18780` (2026-09-14). Builds on camera release `1245ec0`.

## What caused the slowdown

The earlier improvement release enabled `EARS_LOCAL_FIRST=1`. General requests
then waited for local endpoint detection, local transcription and a fast-route
lookup before opening Live. Live also transcribed the handoff again. TV audio
could keep the local RMS endpoint open until the 14-second maximum.

Production's recent penguin-video request showed a transcript at 22:23:22,
handoff at 22:23:25, connection at 22:23:26 and the video tool at 22:23:28.
This supports the extra serial-work diagnosis; it is not an audible latency
measurement or a controlled before/after benchmark.

## Changes

- At about 22:28, changed only `EARS_LOCAL_FIRST` to `0` on the Mini and restarted
  the ears daemon. A timestamped, permission-preserving .env backup was saved.
  This restores streaming. It retains the installed wake verifier and VAD.
- Already transcribed request audio bypasses the second handoff transcription.
  Bare-name detection remains; original command audio is preserved.
- Music pause, video pause and context preparation start concurrently.
- Voice startup uses recent, explicitly dated daily context and refreshes it
  in the background. Cold source calls no longer block opening a conversation.
  Context over 30 minutes old or from a different day is omitted; current-fact
  tools remain available.
- Startup phase and wake-to-Live connection timings are logged; voice health
  reports whether the deployed path is streaming or local-first.
- Snoozing a page watch preserves its URL and condition. Completing a reminder
  marks it done and cancels queued delivery.

## Training design and tooling

See `design/VOICE-TRAINING.md` and `tools/voice_dataset.py`.

The offline tool imports reviewed PCM WAV clips with explicit person/TV/noise
labels, recording sessions, acoustic conditions and data splits. It can train
isolated candidate verifiers and compare them against the current verifier on
held-out clips. Checks reject duplicate files, sessions crossing splits,
modified recordings and training/evaluation overlap.

No new room recordings were captured, no new candidate was trained, and no
active verifier was replaced. The guided recording interface remains the next
implementation step. It must tap the existing Mini microphone stream and
collect missed attempts as well as successful wakes. Chris chooses and starts
TV-on/off trials. Wake verification does not remove TV dialogue from commands.

## Validation

- 1,853 unit tests passed in 143.160 seconds with the dev simulation profile.
  The run emitted unclosed-file ResourceWarnings after passing.
- Local synthetic voice integration: wake, clock and lights, **3/3 passed**.
  Real wake/transcription/Live components were used with simulated room devices;
  no room mic, TV switch, camera or real light was exercised.
- Clock and lights logged wake-to-Live at 533 ms and 504 ms; bare-name wake
  logged 1,460 ms. These are connection timings, not first audible response.
- Integration scenario elapsed times (8.1 / 10.3 / 10.0 seconds) include speech
  input and the harness's end-of-conversation waiting. They are not response
  latency. The existing harness accepts an outgoing transcript as an answer.
- Candidate training/evaluation tests mock model work. They prove data flow and
  counts, not acoustic quality. A held-out room evaluation is still required.
- CLI help/report and whitespace checks passed.

An initial full suite run had three source-inspection failures after a separate
camera release was fast-forwarded while Python had old code loaded. The complete
suite was rerun on the stable final source tree and passed as recorded above.

## Remaining measurement

Measure end-of-speech to first actual audible output in the room, plus command
accuracy and TV-only false wakes per hour. Compare candidate and installed
verifier on identical held-out sessions, then test the complete ear including
its transcript fallback. Do not infer room-quality improvement from unit tests.

## Production verification after deployment

Mini HEAD `5e18780`; `/health` healthy in production. `/voice/health` reports
`streaming`, the transcriber and VAD ready, no gate failure, and a live StreamCam
microphone sending nonzero audio. `/tv/report` reports hosting/agrees/drawn true.
All five main daemons have live PIDs. Proactive mode remains on and announce
remains off. `EARS_LOCAL_FIRST=0` survived deployment. These were read-only
checks; no room speech or display command was sent.
