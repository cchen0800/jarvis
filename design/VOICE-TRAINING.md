# Hearing Chris with the TV on

## Outcome

Jarvis should wake when Chris addresses him from the bed or doorway, preserve
the whole command, and leave TV dialogue alone. Training the wake verifier
addresses the first decision: who said the wake phrase. It does not remove TV
audio from the command or provide echo cancellation.

The current streaming route stays on (`EARS_LOCAL_FIRST=0`). A new detector must
earn deployment with recordings it never trained on. The installed verifier
remains the baseline. No automatic retraining from the largest voice cluster.

## Guided recording design

Use the **Mini's existing StreamCam audio stream**, with the same placement and
gain as ordinary use. Phone recordings are not acoustically equivalent. The
capture interface should tap that stream, not open a second microphone.

One trial has these states: choose condition → three-second countdown → record
five seconds → listen/review → label or discard. Show recording status and a
stop control throughout. Recording must stop at the requested duration, at a
hard twenty-second limit, or when cancelled. No always-on training recorder.
Raw clips stay local. Export only explicitly selected recordings.

This guided capture interface is the next implementation step; the offline
dataset, candidate training and comparison tools below are implemented now.

### First recording sessions

Collect several takes per condition, with natural variations in pace:

| Condition | Positive trials | Negative trials |
|---|---|---|
| Bed, TV off | Normal and quiet “Hey Jarvis”; wake plus a complete command | Ordinary speech not addressing Jarvis |
| Doorway, TV off | Same phrases from farther away | Movement, clicks and other room sounds |
| Bed, TV at usual volume | Wake and commands over dialogue | TV alone, including similar-sounding words |
| Doorway, TV on | Wake and commands over dialogue | TV and unrelated conversation |
| Jarvis speaking | Explicit wake interruption | Jarvis's own reply without Chris speaking |

Include “Hey Jarvis, what time is it?”, a light command, a request for a video,
and a question with a natural pause halfway through. Capture missed wakes too:
the current automatically saved wake clips contain only attempts that fired.

Do not change the TV/input automatically to collect these. Chris chooses the
room conditions and explicitly starts each recording session.

## Labels and splits

- `target_wake`: Chris deliberately addressing Jarvis, with the wake phrase.
- `tv`, `other`, `noise`: reviewed negative examples, including unrelated speech.
- `uncertain`: retain for review; excluded from training and scoring.
- Every clip also names its recording session and acoustic condition.
- Separate entire recording sessions into `train`, `validation`, and `test`.
  Record the final test set in a separate session, preferably on another day.
  Crops or noise-mixed copies belong to their original session's split.
- Use validation to choose thresholds. Keep the final test set untouched until
  the candidate and threshold are fixed. A failed test leads to new data and a
  new held-out set, not repeated tuning against the same answers.

## Implemented offline workflow

Use `.venv/bin/python tools/voice_dataset.py --help`. Input is uncompressed
16 kHz, mono, 16-bit PCM WAV. Import one **reviewed** clip:

```sh
.venv/bin/python tools/voice_dataset.py import /path/to/reviewed.wav \
  --label target_wake --session bed-session-1 --condition bed-tv-on --split train
.venv/bin/python tools/voice_dataset.py report
.venv/bin/python tools/voice_dataset.py train
```

Training requires at least twelve positive and twelve negative training clips;
that is an operational minimum, not a claim of sufficient room coverage. It
writes a uniquely named candidate under `var/voice_training/candidates/` with
its checksum and training provenance. It never replaces the active model.

Compare a candidate with the installed verifier:

```sh
.venv/bin/python tools/voice_dataset.py evaluate /path/to/candidate/verifier.pkl \
  --baseline var/wake_verifier.pkl --split validation
# After choosing the candidate and threshold, run the separate final set:
.venv/bin/python tools/voice_dataset.py evaluate /path/to/candidate/verifier.pkl \
  --baseline var/wake_verifier.pkl --split test
```

The tool rejects duplicate files, recording sessions crossing splits, changed
recordings, and training/test overlap. It reports detected/total target clips
and false activations/total negative clips per acoustic condition. These are
wake-model clip metrics, not whole-command accuracy or unattended false wakes
per hour. No model has been newly trained by this implementation work.

## Acceptance and rollout

1. Compare candidate and current verifier on the same held-out room clips.
   Require improvement on TV negatives without losing normal/quiet requests.
   Report counts and each failed clip; a small set is preliminary evidence.
2. Replay full commands through the complete ear in simulation. Check wake,
   preserved opening words, recognition, routing, and pauses independently.
   Include the transcript-based near-miss fallback: it can accept a spoken
   name after the voice gate rejects it, so raw verifier scores alone cannot
   establish the room's actual false-wake rate.
3. In a supervised room trial, measure wake-to-chime, end-of-speech to first
   audible output, command completion and interruption-to-silence. A connection
   log or outgoing transcript is not proof that sound has reached Chris.
4. Measure a separate period of TV-only audio for false wakes per hour. Run a
   candidate in shadow mode before allowing it to reject genuine requests.
5. Promote only after review, keep the old model/checksum, and rollback if
   misses increase. Do not enable the old native AEC switch without verifying
   nonzero input and measuring the exact speaker/microphone path.

## Why these choices

openWakeWord provides a speaker-specific second-stage verifier and an explicit
positive/negative WAV training interface. See its [implementation](https://github.com/dscripka/openWakeWord/blob/main/openwakeword/custom_verifier_model.py)
and [project documentation](https://github.com/dscripka/openWakeWord).
Speech activity detection alone is a different problem; see Silero's
[quality metrics](https://github.com/snakers4/silero-vad/wiki/Quality-Metrics).
