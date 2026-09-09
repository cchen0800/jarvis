# Libraries worth adding

Researched 2026-09-08. The question was open ("anything that makes him better
as an agent"), so the ranking is by which logged bug it closes, not by stars.

Everything here was checked against this venv. Two constraints shaped the
whole list:

- **There is no `torch` in the venv**, and there should not be. `onnxruntime`
  1.29 and `mlx` are already installed, so an ONNX library costs a download
  and a torch library costs a gigabyte and a warm laptop.
- **The venv's Python cannot load SQLite extensions.** `enable_load_extension`
  is compiled out. See the dead end at the bottom.

## 1. sherpa-onnx — the one that matters

`k2-fsa/sherpa-onnx`, Apache-2.0, 14.7k stars, pushed today, `pip install
sherpa-onnx`. Pure ONNX, no torch, macOS arm64 wheels.

It carries three things Jarvis hand-rolled or does without:

**Real speaker verification.** `homectl/voices.py` says it in its own
docstring: "a cepstral fingerprint, not a speaker-verification network". That
fingerprint is why a television enrolled itself as three residents, and why
the crowd rule then gagged him. sherpa-onnx runs WeSpeaker and 3D-Speaker
embedding models with an enrol-then-match API, so "is this Chris" stops being
a guess about cepstra and becomes a cosine distance in a space trained on
thousands of throats. Example to copy: `python-api-examples/speaker-identification.py`.

**Voice activity detection.** Built 2026-09-08, and not from here: see
`homectl/vad.py`. The 2 MB Silero ONNX runs on the onnxruntime openwakeword
already loaded, so it needed no new dependency at all, and sherpa-onnx would
have brought a second bundled onnxruntime into a process that must never
re-initialise its audio stack.

Correcting what this file said first: a VAD does **not** kill the snap wakes.
Two snaps are his name by Chris's own ask, and a snap is precisely a sound
with no voice in it, so a VAD in front of that rule would delete the feature.
The 60+ empty sessions a day in `night/REVIEW-2026-09-04.md` are a GameCube
controller, and `homectl/snapguard.py` already answers that by grading what
the session came back with. What the VAD closes is the other kind of empty
session: the word model firing at room-noise level on a knuckle or a fan,
scoring 0.52 to 0.74, where no threshold could separate it from a real wake.

**Streaming noise suppression.** `online-speech-enhancement-gtcrn.py`. GTCRN
is tiny and runs frame by frame. Worth measuring against "the TV buries his
voice", but be honest about what it is: it removes room noise, it is not
echo cancellation. Cancelling the TV needs the TV's own audio as a reference
signal, and nothing here does that. Apple's voice processing does, and it
delivered pure silence (`burse-stage-aec-silence`). The python AEC repos are
all NLMS toys, 400 stars at best, last touched 2021. Do not go there.

One library, three fixes, no new runtime. Start with the VAD: it is the
cheapest and it closes the loudest bug.

## 2. model2vec — recall over what he already wrote

`MinishLab/model2vec`, MIT, 2.2k stars. Static distilled embeddings: a lookup
table, no transformer at inference, no torch, milliseconds on CPU.
`qdrant/fastembed` (Apache-2.0, 3.2k) is the alternative if a real
transformer is wanted; it runs on onnxruntime.

`journal.py` and `lessons.py` are files Jarvis writes and never searches. An
embedding per entry plus a numpy dot product gives "what did I say about the
knee in July" over a few thousand entries in under a millisecond. At this
size a vector database is pure overhead: brute force wins until roughly
100k entries.

## 3. Playwright — a second browsing lane, not a replacement

`microsoft/playwright-python`, Apache-2.0, 15k stars. Real accessibility
tree, auto-waiting, no cached DOM walker to go stale
(`burse-stage-caches-the-walker`).

**It cannot drive the stage.** Playwright speaks CDP to Chromium; the stage is
a `WKWebView`, and that is deliberate, because the pilot has to be visible on
the TV. So this is a headless lane for work nobody needs to watch: a form to
fill overnight, a price to check, a login to hold. The stage keeps its own
hands. Adding it to the stage would be a rewrite of `browse.py` for nothing.

`browser-use/browser-use` (114k stars) is the fashionable answer and the wrong
one here: an LLM call per action, 1 to 5 seconds and a cent or ten each, which
is exactly the slow-brain complaint from the 09-04 review.

## 4. crawl4ai — reading a page without driving one

`unclecode/crawl4ai`, Apache-2.0, 82k stars. Page to clean markdown. For a
read-only question the pilot is the expensive way to get text: it boots a
browser, walks a DOM and takes a screenshot to answer something a fetch would
have answered. Cheap read path first, hands only when he has to click.

## 5. Home Assistant — one tool instead of one module per vendor

`home-assistant/core`, Apache-2.0, 90k stars, local-first. `homectl/` has
`lights.py`, `firetv.py`, `spotify.py`, `airplay.py`, `pyatv`, and the next
device adds a sixth module. Home Assistant already speaks Govee, Matter,
HomeKit, Fire TV and AirPlay, and exposes all of it over one REST and
WebSocket API that Jarvis could call as a single tool.

This is a real "later, on purpose" item, not a weekend. It is a daemon, a
config and a second thing that can break in the bedroom, and it earns its
place only when device number six arrives.

## Checked and rejected

- **mem0 (65k), letta (25k), Zep.** Server-shaped memory platforms aimed at
  multi-tenant SaaS. One resident, one bedroom, one journal file. The
  abstraction costs more than it returns.
- **sqlite-vec.** The right shape and it cannot run here: this venv's
  `sqlite3` has `enable_load_extension` compiled out, so loading the extension
  raises `AttributeError`. It would need `pysqlite3-binary` or `apsw`
  underneath everything. Not worth it when numpy already wins at this size.
- **A new TTS.** kokoro-onnx is installed and kokoro is still the top CPU
  voice; chatterbox and Orpheus are bigger, slower and aimed at cloning.
- **whisper.cpp / faster-whisper.** parakeet-mlx runs on the Metal cores.
  Swapping to a CPU transcriber is a downgrade wearing a bigger star count.
- **pyannote.audio, SpeechBrain, WeSpeaker as themselves.** Same models
  sherpa-onnx serves, with torch attached.
