# Jarvis: changes deployed

Deployed to the Mini on September 14, 2026, at about 9:05 p.m. Pacific.
Commit: `48b8808`. The two newer camera commits were preserved.

## What changed

- **Voice:** the missing Silero speech model is installed. Every deployment verifies its pinned checksum and runs actual inference before restarting the ear. The authenticated `/voice/health` endpoint exposes speech-gate status, transcription readiness and the active microphone. Explicit wake and snap fallbacks remain intact.
- **Responsiveness:** completed utterances try the existing exact-command router before opening a conversational session. Clock questions also have a local route. A miss retains the original audio for the live model; an uncertain action is not blindly repeated. Context loading runs outside the audio event loop. After the initial utterance, the live queue keeps at most one second of recent audio, preserving activity boundaries and discarding old frames when the network falls behind.
- **Stage:** six structured answer layouts, sources, and a persistent history of twenty answers. “Previous answer,” “keep this up,” and “send this to my phone” are supported. Screen claims require a recent acknowledgment for the answer and version. New answers clear idle drawings; repeated idle drawing recipes rotate. Deployments reload the native stage when its built UI changes.
- **Proactive follow-through:** Telegram now uses the existing alert chat through the durable outbox. Deadline reminders and explicit HTTPS page-text conditions persist across restarts, with list, snooze and dismiss operations. A morning prompt uses an existing task or recorded plan when available. The watcher drains deferred messages; paused or rate-limited notices cannot block requested results. Unknown delivery outcomes are not automatically resent.

Enabled on the Mini: `EARS_LOCAL_FIRST=1`, `MESSAGING_TRANSPORT=telegram`,
`MESSAGING_POLICY=1`, `PROACTIVE_ENABLED=1`. The previous configuration was
backed up. Announcements remain **off**. Proactive phone notices respect quiet
hours, power and the initiative ceiling, with at most two per day. A reminder
that cannot be delivered within its window expires instead of arriving much
later without context.

## Verification

- Full unittest suite: **1,806 passed** in 123.7 seconds. A subsequent targeted run of **86 tests passed**, including the final queued-delivery regression.
- Built the React UI and native stage. All six answer layouts confirmed rendering through the native app; previous, keep and simulated send succeeded. Visually inspected the comparison layout and corrected spacing around the clock.
- Synthetic voice integration: wake, clock and light-status questions passed. The local clock run transcribed in 365 ms and returned from the local command route in 2 ms. These measure transcription and routing, not first audible sound.
- Pinned model checksum and inference passed locally and on deployment. In a small synthetic check, speech peaked at 1.000 and noise at 0.047; this is not a measured bedroom false-wake rate.
- Production `/voice/health`: healthy, model loaded, transcription ready, active StreamCam processing speech windows, no speech-gate failure.
- Production stage: hosting, matching the requested scene, fresh render acknowledgment, about 29 fps in the observed sample.
- The production watcher completed both delivery and watch checks at 9:08 p.m., with no delivery error; the persistent watch store was created.
- Telegram accepted the release notice on the first attempt (`telegram:83`), recorded durably as sent. This confirms API acceptance, not that the phone notification was read.

## What remains

Echo cancellation, identifying your voice against TV dialogue, and natural
interruptions still need acoustic trials in the room. This release does not
claim to solve those. The existing trained wake verifier was preserved.

Browser automation is also not fully green: the live website journey passed
25 of 32 checks, with failures in YouTube navigation, pointer targeting and
subsequent Wikipedia checks. The standalone Wikipedia research job and all
seven pretend-shop checks passed. The 2048 run played successfully but reached
a 64 tile rather than the test's 128 target within 90 seconds. Those browser
issues remain separate from the verified structured-answer renderer.

No specific watched page or personal deadline was invented. Ask Jarvis to
watch or remind you about a concrete thing to add it; existing task/plan data
and completed jobs can already drive the configured follow-through.

![Native comparison answer](stage-after.jpg)
