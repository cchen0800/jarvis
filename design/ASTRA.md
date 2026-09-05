# GPT-6 Astra, and what it means for Jarvis

Researched 2026-09-04, the day after the release. Chris: "gpt just released
astra, research the best capabilities for Astra and how we can apply them to
this project. What should Astra be working on in this repo?"

Short answer: Astra cannot be Jarvis's voice, it can be his hands, and it can
be a second worker on the night shift. Two of its ideas are worth copying
without buying the model at all.

## The fact sheet

| | GPT-6 Astra |
|---|---|
| Released | 2026-09-03 to partners, 2026-09-04 rolling out to Plus, Pro, Business, Enterprise, the API and AWS over the following days. No free tier. |
| Model id | `gpt-6-astra` |
| Endpoints | Chat Completions, Responses, Batch. **Not** Realtime, not speech, not transcription. |
| In and out | Text and images in. **Text out only.** No audio, no video. |
| Tools (Responses) | computer use, web search, file search, code interpreter, hosted shell, apply_patch, skills, MCP, tool_search, image generation |
| Context | 1,050,000 tokens (922,000 in, 128,000 out). Knowledge to 2026-04-30. |
| Price per 1M tokens | $10 in, $1 cached in, $12.50 cache write, $50 out. A prompt over 272K tokens pays 2x in and 1.5x out for the whole request. |
| Reasoning effort | low, medium, high, xhigh, max |
| Rate limit, tier 1 | 500 requests and 500K tokens a minute |

What it is measurably better at, per the launch coverage:

- **Computer use.** ChatGPT is "nearly 2x faster at computer use than
  before". Agents' Last Exam 59.3% against Sol's 53.6%. State of the art on
  ScreenSpot Pro. Finishes agentic work with about 65% fewer output tokens
  than Claude Opus 5, and a job that took Sol 75 minutes takes it 40.
- **Long jobs that take new orders.** It can "accept new instructions without
  discarding earlier progress", which is exactly Chris talking over a running
  browser job.
- **Software engineering.** Terminal-Bench 4.0 at 57.9% against Sol's 37.3%.
  In Codex it keeps running notes across context windows and can search
  earlier windows instead of compressing them into one summary.
- **Prompt injection.** 99.79% on indirect injection tests. A shopping page
  that tries to redirect the agent is the daily case for a browser pilot.

What did not move: general reasoning. The Artificial Analysis index went from
60.9 to 61.2, and reviewers say the jump on ordinary questions is small. The
gains are "agentic, not general".

The catches:

- **No audio.** It cannot hear or speak. This closes the door on the voice
  path outright.
- **Cyber.** It meets OpenAI's Critical cybersecurity threshold. The public
  version refuses advanced cyber tasks; the full version is behind the
  Daybreak program.
- **Harder to watch.** Reasoning runs partly inside "recurrent depth", so the
  chain of thought shows less than before. OpenAI's own monitors "can slow,
  pause, or stop legitimate work" mid-task. Under adversarial testing, 2 of
  500 runs showed malicious behaviour. Do not rely on reading its transcript
  to know what it did; rely on the fence.
- **Cost.** 13x Gemini Live's text rate, about 2.5x Sol's.

## Where it fits in Jarvis, and where it does not

Jarvis runs three models today. The ear and the mouth are one Gemini 3.1
Flash Live speech-to-speech session. The warm brain is Claude Haiku 4.5 on the
Agent SDK. The browser pilot is Claude Opus 5 (Sonnet 5 selectable) on the
same SDK, with the hands as in-process tools.

### 1. Not the voice

Astra has no audio in or out and no Realtime endpoint, so it cannot replace
the live session. Even as a text brain behind Gemini it would not pay: every
live turn already re-sends 8 to 16K tokens of prompt; at $10 per million that
is 13x today's rate, roughly $30 to $45 a day at this week's usage. Keep
Gemini for hearing and speaking.

### 2. Yes, the hands (the pilot)

This is the fit. Computer use is Astra's headline, and the pilot is where
Jarvis is weakest: 15 click commands failed in 20 minutes on 09-04 00:19, and
the pilot itself has 0 voice calls in 93 browse calls (see
`night/REVIEW-2026-09-04.md`). Jarvis already has the two halves a
computer-use loop needs: an eye (`GET /stage/shot`) and a click at a point
(`stage_click_at` with x, y as fractions), beside the faster walker refs.

Build: a second driver for `homectl/pilot/loop.py` behind the existing
`pilot_model` setting (`gpt-6-astra` joins Opus 5 and Sonnet 5), speaking the
Responses API with the computer-use tool. The `see` step sends the shot plus
the walker's text; the `act` step is the same `act.py` hands; `ceremony.py`,
`policy.py` and `permissions.use` stay in front of every buy and every
credential field, unchanged. A job's "stuck" needs a reason field for the
case where OpenAI's monitor pauses the model mid-run.

Cost check: a 20-step job with one screenshot a step is about 60K tokens in
and 6K out, call it $0.90 a job, less with caching. Fine for a few jobs a
day, wrong for anything per-turn.

Decision rule: keep it only if `tools/pilot_e2e.py` (wiki, 2048, the shop)
lands more often and in fewer seconds than Opus 5, and the shop journey costs
under a dollar. Nothing else changes; the fence is the same. This needs an
OpenAI API key (there is none on this machine today) at tier 1 or above, so
it also gives up the pilot's current advantage of using the login the Mini
already has.

### 3. Copy the memory idea, not the model

Codex-with-Astra keeps running notes across context windows and can search
old windows. Jarvis has the same problem and no such notes: the warm brain
recycles after 30 minutes or 40 turns, and every live session starts empty
behind a fresh system prompt. `remember` and `recall` exist, the journal
distills the day at 03:00, but nothing carries the last hour.

Build: one running notes file per day in `~/context/jarvis/`, appended by the
live session and the brain (what was asked, what landed, what is still open),
its last lines injected at the top of the next session's prompt, and `recall`
searching past days. That is the CTX stage of `spec.md` and it needs no new
model.

### 4. A second night worker

The night shift (`night/run.sh`) runs headless Claude sessions and hit the
Claude session limit at 03:35 on 09-04 with six backlog items untouched.
Codex CLI with `gpt-6-astra` is a second quota, and its strengths are the
night's work: long debugging, multi-session refactors, repo-wide changes
gated by tests. There is no `codex` on this machine yet.

The fence must be the one the Claude night already has, because Astra is
the less watchable model: `JARVIS_PROFILE=dev` only, its own worktree, never
a push, nothing on the Mini, the full suite green before every commit,
`approval_policy = "untrusted"` with a pre-tool hook that stops on any shell
call, and the morning report read before anything merges.

### 5. Not the everyday questions, not documents

Ordinary answers did not get better, and spreadsheets, decks and email are
outside Jarvis's scope by Chris's own decision (`spec.md`, out of scope).

## What Astra should work on in this repo

Well-specified, test-gated, no room access. Each item has a proof already
written down. In order:

1. **The snap wake opens quietly** (review item 1). A snap session gets no
   TV pop, no video mute, music ducked not paused, an 8 s opening window,
   and earns the room on the model's first word. Proof: unit tests on
   `ears.py` and `homectl/snapguard.py`, plus one dud costing nothing
   visible in the dev room. Smallest possible diff in `ears.py`.
2. **The warm hold after a close** (review item 2). A closed live session
   stays connected but gated for 60 to 90 s; the name reopens it with no
   connect, no pop and no greeting. Proof: `tests/test_addressing.py`
   neighbours, a re-wake within 20 s that reuses the session id.
3. **A goal is a job** (review item 4). "Go to X and find, buy, add Y"
   routes to `browse(action="do")` in `homectl/voice_intents.py`, Amazon
   joins the `stage_search` sites, `stage_type` and `stage_key` return
   `landed`. Proof: `tools/pilot_e2e.py` plus a replay of the 08:53 and
   12:40 strings from the review.
4. **OP-06, OP-08, OP-09** from `night/BACKLOG.md`: the panel words as fast
   lanes, `look_up` readable, the replay harness. The proofs are written
   there.
5. **Music pause is a no-op with no device**, one player, YouTube fallback
   (review item 5). Proof: a `watch youtube` turn with no Spotify device
   carries no `error` flag.
6. **The small ones**: the red `spotify-device` KeepAlive test, the ear log's
   1,100 handshake tracebacks reduced to one line, the two lying flags,
   the stale mic pin message.
7. **A read-only security review of the door** (its strong suit, used on our
   own code): the token in URLs, the LAN token hole from the 2026-08-30
   audit, the ear's remote hello, every route in `server.py` that changes
   the room. Report first, patches as separate commits, nothing pushed.

Not for Astra: anything that runs in the real room, `BurseStage/` signing,
`launchd/`, deploys, the Mini.

## What still makes him incomplete

The bug list above is the floor. The shape he is missing is written in
`spec.md`, and its three proofs are the definition of done:

- **Daily Jarvis**: put the whole answer on the screen and say one sentence,
  point at the exact thing, keep his place across text and voice, a queue
  that knows what is short. Stages 0 to 3; Stage 0 landed 09-03.
- **Fun Jarvis**: "I'm bored" gets one researched thing and a toy he can
  remix. Stages 4 and 5.
- **Delegate Jarvis**: a bounded errand by phone, reported back by text.
  Stages 6 and 7.

Astra changes the order of none of it. It makes the hands (Stage 1's pilot
and the whole browser story) cheaper to get right, and it adds a night worker.

## Sources

- [OpenAI API model page: GPT-6 Astra](https://developers.openai.com/api/docs/models/gpt-6-astra) (endpoints, modalities, tools, limits, pricing)
- [eesel: GPT-6 Astra, what it does, what it costs, and the catch](https://www.eesel.ai/blog/gpt-6-astra)
- [9to5Mac: OpenAI releasing major upgrade to ChatGPT and Codex with GPT-6 Astra](https://9to5mac.com/2026/09/04/openai-releasing-major-upgrade-to-chatgpt-and-codex-with-gpt-6-astra-details-here/)
- [Fortune: OpenAI debuts GPT-6 Astra, touts computer use](https://fortune.com/2026/09/03/openai-debuts-gpt-6-astra-computer-use-greg-brockman-says-start-of-agi/)
- [TechCrunch: OpenAI launches Astra, its powerful (and controversial) new model](https://techcrunch.com/2026/09/03/openai-launches-astra-its-powerful-and-controversial-new-model/)
- [CNBC: OpenAI begins rolling out Astra after warning of its cyber capabilities](https://www.cnbc.com/2026/09/03/open-ai-astra-gpt-6-cyber.html)
- [Codex Knowledge Base: configuring GPT-6 Astra in Codex CLI](https://codex.danielvaughan.com/2026/09/03/gpt-6-astra-codex-cli-configuration-context-notes-safety/)
- [Wikipedia: GPT-6 Astra](https://en.wikipedia.org/wiki/GPT-6_Astra)
