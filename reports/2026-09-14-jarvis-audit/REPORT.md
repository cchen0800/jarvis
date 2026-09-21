# Making Jarvis better

**Assessment: September 14, 2026 · current checkout and deployed Mini at `c0682ca`.**

## Recommendation

Yes—there is substantial room to improve him. Start with hearing reliably, then give ordinary commands a shorter path, make the stage carry useful answers, and connect a small set of meaningful watches to reliable phone delivery.

The highest-value discovery is concrete: **the Mini is missing the Silero speech-detection model, so an already-written voice filter is disabled in production.** Another concrete discovery explains the lack of initiative: **Burse's watchlist is empty**, and Jarvis's general message outbox has no real delivery adapter.

The current system has useful foundations: local wake detection and transcription, a trained wake verifier, microphone recovery, direct command routing, a warm reasoning session, a browser worker, stage acknowledgements, quiet hours, a notification ceiling, durable jobs and a message outbox. Much of the work is connecting and validating these foundations.

## Evidence and limits

I inspected current source, the older architecture graph, the deployed configuration and logs over read-only SSH, the stage's status and existing screenshot, the actual heartbeat checklist and watchlist, and upstream speech documentation. I ran the local simulator test suite and two small isolated reproductions. No application code or production settings were changed; no services were restarted and no room actions or messages were sent.

| Observation | Result | Interpretation |
|---|---|---|
| Speech filter on Mini | `var/models/silero_vad.onnx` missing; startup explicitly reports no speech gate | Confirmed deployment gap |
| Current audio source | Local StreamCam owns the ear; native stage also streams as a viewer | Two capture paths; raw local capture is authoritative |
| Echo cancellation | Native report says `aec: false`; local path uses a raw input stream | No working echo-cancelled room path observed |
| Last seven days of conversation log | 50 opens, 50 closes; 34 closes have zero transcript entries | 68% empty sessions; **not** a measured false-wake or missed-command rate |
| Logged completed turns | 42; median duration 2.60 s, approximate 90th percentile 11.80 s, maximum 18.50 s | Long delays exist, but whole-turn duration includes more than response latency |
| Reply timing subset | 18 turns with `reply_ms`; median 1.25 s, approximate 90th percentile 2.42 s, maximum 11.47 s | Measures first incoming transcript to first outgoing transcript, **not** end-of-speech to audible response |
| Initiative log, seven days | 238 entries, all idle drawings at screen level | This log contains no substantive notices in that window; separate alert channels are outside it |
| Proactive configuration | Ceiling 3; spoken announcements off; heartbeat every four hours, 08:00–22:00 Pacific; watchlist empty | Phone-level initiative is permitted, but there is nothing substantive configured to watch |
| Stage during inspection | Visible, current render acknowledged; one sample reported 29 fps | Stage was functioning; one sample does not establish sustained frame rate or physical TV input |
| Tests | 1,788 run in 126 s; 1,787 passed, one failed | Repeat-drawing failure also reproduced in isolation |

The seven-day log window ended around 20:22 Pacific on September 14. This is a small observational sample. Empty sessions can be false wakes, snap wakes with no follow-up, missed speech, or an intentional wake followed by silence. The logs do not yet label those outcomes. I did not run a spoken bedroom experiment or measure microphone placement, word accuracy, or audible latency.

## 1. Voice detection: the first priority

### A. Activate and ship the filter already implemented

`homectl/vad.py` loads Silero from an untracked model file. If loading fails, `_BROKEN` disables the gate for the process lifetime. Production logs explicitly confirm this condition. Copying the file alone would therefore not activate it in the running process.

**Proposed change:** make model installation a versioned deploy step with a checksum, startup inference check and visible capability status. Activate it during a planned ear restart, then compare a fixed audio set before and after. Preserve the existing fallback that lets a clearly addressed request reach transcription if the filter is uncertain. Keep intentional two-snap activation on its separate path.

This filters clicks, hiss and other non-speech. It cannot distinguish your voice from dialogue on the TV. Silero supplies speech/non-speech detection; openWakeWord documents separate voice verification for reducing unwanted activations. [Silero](https://github.com/snakers4/silero-vad), [openWakeWord](https://github.com/dscripka/openWakeWord).

Evidence: [model loader](/Users/cchen/dev/by-domain/personal/jarvis/homectl/vad.py:118), [wake and audio gates](/Users/cchen/dev/by-domain/personal/jarvis/ears.py:1318), [deploy hook](/Users/cchen/dev/by-domain/personal/jarvis/tools/post-receive:44).

### B. Treat speaker identity as uncertain evidence

The general voice fingerprint is a hand-built average and spread of 13 acoustic coefficients. It is separate from the trained wake-word verifier. Production currently has five unnamed voice profiles; the largest has 1,174 observed turns but only 1,037 words. This is reason to audit the roster, not proof that five people were present or that any particular profile is yours.

There is another limitation: during an engaged Live session, the audio is forwarded before the transcript-triggered speaker observation comes back. The design proposal's continuous verified-speaker gate is not what this path implements.

**Proposed change:** retain known-good profiles, collect explicitly labelled enrollment examples, and evaluate a pretrained speaker-embedding model against the existing fingerprint in shadow mode. Shadow mode means recording its decisions without letting it silence you. Include normal speech, quiet speech, speech from the bed and across the room, guests, TV dialogue and Jarvis's own output. A short “yes” should remain uncertain rather than become a confident identity claim.

SpeechBrain's ECAPA model is a concrete candidate for this comparison, not a promised drop-in improvement; its own model card cautions that performance on other datasets is not guaranteed. [Model card](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb).

Avoid blindly retraining from everything that woke him. The existing clip sorter assumes the dominant cluster is yours, which can recycle mistaken labels. Add a labelled holdout set that training never sees, with real TV negatives as well as synthetic voices.

Evidence: [fingerprint](/Users/cchen/dev/by-domain/personal/jarvis/homectl/voices.py:123), [profile learning](/Users/cchen/dev/by-domain/personal/jarvis/homectl/voices.py:216), [training tool](/Users/cchen/dev/by-domain/personal/jarvis/tools/train_verifier.py:110), [live forwarding](/Users/cchen/dev/by-domain/personal/jarvis/ears.py:1398).

### C. Fix the acoustic path before promising natural interruption

The room route suppresses incoming audio while Jarvis speaks, but continues scanning for his name. This is why “Jarvis” can interrupt him while ordinary speech cannot reliably behave like a human interruption. The native app's echo cancellation is off because earlier experiments produced digital silence; the active local StreamCam capture does not supply an echo reference either.

**Proposed change:** choose one primary audio owner, with a monitored fallback. Evaluate echo cancellation with the exact outgoing speaker audio as its reference, a signal that tells it what to remove from the microphone. Start by measuring the current StreamCam from likely speaking positions. Then test software cancellation; consider different microphone hardware only if the measured acoustic results justify it.

A TV playing through another input or an independent HomePod will not automatically share that reference. Those paths need their own measurement and may continue to require ducking or an explicit name. Do not simply flip the old AEC switch and assume success.

Evidence: [raw capture](/Users/cchen/dev/by-domain/personal/jarvis/ears.py:2317), [AEC history and default](/Users/cchen/dev/by-domain/personal/jarvis/BurseStage/Sources/BurseStage/AudioEngine.swift:57).

### D. Make turn-taking measurable and understandable

The local command path uses a 750 ms silence endpoint and 14 s maximum utterance. Live uses its own speech activity settings; the ear also maintains a loudness-based speech decision. These overlapping rules deserve a single documented state model and per-turn evidence.

Show a restrained state cue: heard your name, listening, working, or microphone unavailable. Record the reason when a gate closes. Preserve the user's sentence across startup and interruption. Tune endpoint timing against real pauses, not only fast commands.

## 2. Performance: shorten the path and measure the right clock

### A. Ordinary spoken commands bypass the existing fast router

The Mini has `LIVE_ENABLED=1`. A normal wake starts Gemini Live directly. Most commands therefore reach model-selected tools, even though equivalent typed/local requests can use `server._fast_intent`. Special spoken overrides exist, but they do not cover the general command set.

**Proposed change:** recognize complete, unambiguous local commands before opening a conversational session: lights, saved looks, volume, pause, stop and basic stage controls. Use the same intent parser for every entry point. Send questions, ambiguous requests and continued conversation to Live. Preserve one-breath requests and avoid acting on unfinished prefixes such as “turn everything off except…”.

This should reduce model dependence and delay for frequent actions. Measure the command endpoint plus actuation time; local transcription is not free and can offset part of the gain.

Evidence: [wake dispatch](/Users/cchen/dev/by-domain/personal/jarvis/ears.py:1680), [direct router](/Users/cchen/dev/by-domain/personal/jarvis/server.py:1289).

### B. The TV voice takes two generation steps

Live requests Gemini audio output. On the TV route, the returned audio is not played; the output transcript instead feeds `SentenceSpeaker`, which synthesizes speech using ElevenLabs. Sentence/clause streaming already exists, but there is still an additional service and audio-generation step.

**Proposed experiment:** compare the present custom voice with direct native Live audio, and with a separate text-generation-plus-streaming-TTS design if retaining the custom voice is essential. Keep the custom voice as the default until an actual quality/latency comparison supports changing it. Do not assume the deployed native-audio model can become text-only by changing one flag. [Google's Live capabilities](https://ai.google.dev/gemini-api/docs/live-api/capabilities) distinguish generated audio and its transcription.

Evidence: [Live configuration](/Users/cchen/dev/by-domain/personal/jarvis/homectl/live.py:3350), [route-specific playback](/Users/cchen/dev/by-domain/personal/jarvis/homectl/live.py:3934), [sentence synthesis](/Users/cchen/dev/by-domain/personal/jarvis/homectl/speech.py:771).

### C. Two specific delays worth correcting

1. **Audio overflow preserves stale speech.** `_push` says the oldest frame should be discarded, but catches `QueueFull` and discards the new frame. I reproduced this: after submitting oldest, old, fresh to a two-slot queue, oldest and old remain. The production queue holds 256 entries—about 20.5 seconds if they are the ear's usual 80 ms chunks. That is capacity, not observed delay. Bound the queue by audio age and discard stale audio while preserving activity markers. Record overflow counts.
2. **Context preparation can block the audio event loop.** `run_live` calls `persona_context()` synchronously; on a cold cache it gathers today's health, weather, finances and tasks sequentially. Move collection off the audio loop, refresh it in the background and give each source a deadline. Use a timestamped cached snapshot while refreshing.

Evidence: [queue and overflow](/Users/cchen/dev/by-domain/personal/jarvis/homectl/live.py:3338), [context assembly](/Users/cchen/dev/by-domain/personal/jarvis/homectl/live.py:2687), [daily source reads](/Users/cchen/dev/by-domain/personal/jarvis/homectl/today.py:90).

### D. Add actual user-experience timings

Use one turn identifier from microphone to device confirmation. Measure wake-to-chime, end-of-user-speech to action, end-of-user-speech to first audible sample, stage publish-to-render, tool duration, queue age and interruption-to-silence. Separate local commands, conversation and background research.

The current reply timer stops at an outgoing transcript; the TV still has synthesis and playback ahead of it. Optimizing that timer alone could make the dashboard look better without making Jarvis faster.

The Mini has 12 logical CPUs. The resource snapshot showed camera encoding, WebKit, WindowServer and macOS media analysis doing work; it did not establish CPU saturation. Profile those workloads over time before buying more hardware or replacing the reasoning model. The warm brain and separate background session already exist and should be retained.

## 3. The stage: make it an answer surface

### What I observed

The current deck contained weather, four general news stories, a fact and a photo. The existing snapshot showed a centered drawing over a dimmed, lengthy news headline. This follows an earlier design preference, so the dimming is intentional; the issue is deciding which content deserves that treatment.

The health endpoint reported no matching plan for today and no sleep entry for today. Those two personal deck cards therefore had no data to show; this alone does not prove the health integration is broken. Project-resumption cards were previously removed from the ambient stage at your request, so the proposal below keeps project details on demand.

### Proposed stage behavior

| Request or event | What he says | What the stage does |
|---|---|---|
| Simple room command | Brief confirmation after execution | Small confirmation; preserve current content |
| Compare two choices | One-sentence conclusion | Side-by-side comparison with sources |
| Explain a process | Headline explanation | Diagram or steps, highlighting the current step |
| Research/browser task | A short acknowledgement | Persistent progress, then result and next action |
| “What should I do today?” | The most relevant next action | On-demand plan using available, dated facts |
| A meaningful watched change | Usually silent | A durable notice card; phone escalation when warranted |
| Idle room | Usually silent | The existing ambient deck and restrained artwork |

Build a small set of native data layouts: comparison, checklist, timeline, chart and task progress. The model supplies content and a layout name; the renderer owns typography, spacing and motion. Keep existing browser panels for actual websites.

Introduce an answer object with spoken summary, visual content, sources, freshness and completion status. This makes showing the answer a routine part of answering, rather than a tool the model must remember to call. Keep a short answer history and explicit “keep this up”, “previous answer” and “send this result to my phone” actions. Existing browser back and lease extension solve narrower problems and can remain.

Evidence: [single stage state](/Users/cchen/dev/by-domain/personal/jarvis/homectl/stage.py:268), [current card rendering](/Users/cchen/dev/by-domain/personal/jarvis/ui/src/stage.jsx:147), [content and orb ownership](/Users/cchen/dev/by-domain/personal/jarvis/ui/src/main.jsx:73), [ambient card selection](/Users/cchen/dev/by-domain/personal/jarvis/homectl/ambient.py:371).

### Specific reliability fixes

- **Stale render acknowledgements can still look successful.** I reproduced `_page_drawn` reporting `drawn: true` for a ten-minute-old acknowledgement matching the current version. Age is calculated but not used to reject it. Require a fresh acknowledgement for health claims. This was not evidence that the stage was frozen during inspection; its live acknowledgement was fresh.
- **Repeated news drawings bypass the avoidance list.** The fallback drawing path receives `_recent_drawings()`, but the news-driven path does not. The existing test reproduced consecutive `today: cloud-rain` drawings. Apply repeat suppression to every source.
- **Semantic delivery needs evidence too.** A healthy renderer does not prove the requested answer was displayed. Track answer ID and result ID alongside stage version and confirm the corresponding content before saying it is on screen. A logged `claimed-screen` flag is a lead, not proof: the tool-name allowlist itself omits some Live names such as `show_on_tv`.

Evidence: [render verdict](/Users/cchen/dev/by-domain/personal/jarvis/server.py:4273), [drawing selection](/Users/cchen/dev/by-domain/personal/jarvis/homectl/ambient.py:878), [failing test](/Users/cchen/dev/by-domain/personal/jarvis/tests/test_idle_shapes_wait_their_turn.py:188), [claim classifier](/Users/cchen/dev/by-domain/personal/jarvis/homectl/convo.py:45).

## 4. Proactive outreach: give him something useful to watch

### Why it is quiet today

The deployed heartbeat is a real checklist, not the empty template described in an older design document. However, `~/.openclaw/workspace/memory/watch.md` explicitly has no active watches. The heartbeat normally returns quietly when that list is empty.

The initiative ceiling is already 3, which allows phone-level notices. At that level, `notice()` returns text for Burse to send on its channel; Jarvis itself does not deliver it. The durable message system has an empty `REAL_TRANSPORTS` registry and production has no configured transport. Camera and watchdog Telegram sends work through separate implementations. Connecting the outbox is therefore a concrete missing piece, not a proposal to build all messaging from scratch.

Evidence: [initiative delivery](/Users/cchen/dev/by-domain/personal/jarvis/homectl/initiative.py:205), [transport registry and loader](/Users/cchen/dev/by-domain/personal/jarvis/homectl/messaging.py:40), [browser completion integration](/Users/cchen/dev/by-domain/personal/jarvis/homectl/pilot/job.py:115), [existing watchdog Telegram transport](/Users/cchen/dev/by-domain/personal/jarvis/watchdog.py:248).

### Start with four proposed watches

1. **Work you asked him to do:** finished, failed, or waiting for your decision. Send the result once, with a useful link and next action.
2. **A commitment approaching its deadline:** an explicitly recorded task or follow-up is due soon and still open. No invented deadlines or automatic messages to the other person.
3. **An opportunity you explicitly chose to track:** a saved role, lead or page changes materially. Explain what changed and why it meets your criterion.
4. **One daily planning prompt:** at a useful time, surface the next step from your existing plan, with an easy “later” or “stop reminding me”. Health-related prompts should refer to the recorded plan and missing logs, not generate medical conclusions.

These are proposed product behaviors, not monitors enabled by this audit. Generic news, every financial fluctuation and repeated “still working” updates should not become phone alerts by default.

### Delivery design

Use a structured watch record: source, condition, stable event key, priority, destination, quiet-hours policy, last check, last delivered event and expiry. Detect changes before asking a model to phrase them. Put substantive jobs and notices through the durable outbox, preserving failed and uncertain delivery states. Keep the standalone watchdog operational even if the main app is broken.

Four-hour polling is suitable for a loose digest; it is too slow for many job completions or approaching deadlines. Use immediate job events and a cheap local clock for deadlines, with slower polling for external sources. A model need only run when there is a candidate worth evaluating or explaining.

Keep the existing quiet hours and spoken-announcement preference. A proposed starting budget is at most two nonurgent unsolicited phone interruptions per day, plus results of work you requested and existing urgent fault alerts. Let “useful”, “later”, “already done” and “stop watching this” change the watch record. Use stable event IDs for deduplication; rewritten text should not create a new alert.

In the room, show the full result on the stage; away from it, put it on the phone. Use explicit room state and user settings before uncertain presence inference. Completing a requested job and interrupting you unsolicited should be distinct categories, even when they share delivery code.

## 5. Implementation order and acceptance checks

Effort estimates below are engineering estimates, not delivery promises. Acoustic tuning needs real-room evaluation.

| Order | Work | Approximate effort | Proof required |
|---|---|---|---|
| 1 | Ship/validate the missing VAD model; expose capability health; fix queue overflow and stale stage acknowledgements | 1–2 days | Model active after restart; replay suite preserves genuine wakes; stale audio and stale render states reproduced then fixed |
| 2 | Instrument audible timings and route unambiguous spoken commands locally; remove blocking context reads | 2–4 days | Same utterances across voice/text paths; faster action delivery; no partial-command execution |
| 3 | Label acoustic evaluation set; compare speaker models; test one audio owner and echo cancellation | 3–7 days plus room tuning | Measured gains across distance, TV, guests and quiet speech; no zero-signal regression |
| 4 | Connect outbox to the established phone channel; implement job-result delivery and a small watch list | 2–4 days | Correct receipt, restart recovery, deduplication, quiet-hour behavior and working dismissal |
| 5 | Add structured visual answers, history, progress and restrained ambient selection; fix repeated drawings | 3–5 days | Answers readable from the bed; correct content acknowledged; existing screen ownership respected |

### Proposed targets

- Local acknowledgement within 250 ms of the detector accepting the wake.
- Common command actuation within 1 s after the user finishes speaking where the device supports it; report cloud/device delay separately.
- Typical conversational first audio within 2 s after end-of-speech, with long-delay outliers visible.
- Interruption stops output within 500 ms after a verified interrupt; natural speech interruption only graduates after echo testing.
- At least 95% completion on a fixed held-out set of normal bedroom commands, then a separate harder set with TV and distance.
- A substantially lower empty-session rate, with each session labelled by wake source and end reason; measure false wakes per unattended hour separately.
- No duplicate delivery when a completion event is replayed; ambiguous transport outcomes remain explicit.
- Stage health goes degraded within its chosen freshness window when page acknowledgements stop.

These are proposed acceptance targets, not results already achieved. Use the existing acoustic harness as a starting point, with real labelled recordings added. Unit tests establish code behavior; the final physical test establishes whether you can speak naturally from the bed, get the requested result, and interrupt him without thinking about the machine.

## Final judgment

**The first release should make him hear you reliably and make that reliability visible.** The second should make common actions fast and useful work persistent. Proactive outreach then becomes valuable because he can notice a specific change, finish a real job, and deliver a result you can trust. The stage should make those results easier to understand and act on, while preserving the ambient character you already asked for.

The test failure, model packaging gap and two isolated bugs are ready-to-implement findings. Speaker recognition, echo cancellation and voice-engine choices remain measured experiments. The confirmed integration fixes should precede broader model changes.

## Audit artifacts

- [Sanitized observations and metrics](/Users/cchen/dev/by-domain/personal/jarvis/reports/2026-09-14-jarvis-audit/evidence.json)
- [Existing stage snapshot inspected during the audit](/Users/cchen/dev/by-domain/personal/jarvis/reports/2026-09-14-jarvis-audit/stage-observed.jpg)
- [Isolated drawing-test failure](/Users/cchen/dev/by-domain/personal/jarvis/reports/2026-09-14-jarvis-audit/drawing-test.txt)
