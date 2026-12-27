#!/usr/bin/env python3
"""Jarvis's ears.

A phone page (web/jarvis.html) streams raw microphone audio here as 16 kHz
mono Int16 frames over a WebSocket. This daemon listens for the wake word
("hey jarvis"), records until the speaker goes quiet, transcribes locally
with Parakeet, and hands the text to homectl's /ask, which thinks and then
answers out loud on the HomePod.

States sent to the phone as JSON: idle, wake, capturing, thinking, answer.
The phone never does any speech processing; it is a dumb microphone with a UI.
"""
from __future__ import annotations

import asyncio
import base64
import itertools
import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from homectl import (config, microle, net, settings, snapguard, snaps,
                     standby, vad, voices)

# Before anything opens a socket. This house's WiFi advertises IPv6 and has
# no IPv6 route, so every connection stalled twenty seconds on a v6 address
# that never answers, and every live session died in the handshake.
net.prefer_ipv4()
from homectl.voice_intents import (heard_the_name, is_go_home_command,
                                   is_only_the_name, strip_wake_prefix)

import websockets

PORT = int(config.ENV.get("EARS_PORT", "18132"))
HOMECTL = f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}"
TOKEN = config.ENV.get("HOMECTL_TOKEN", "")


def admit_remote(sent) -> bool:
    """May a client that arrived over the network join the room's ear?

    Loopback clients never come here: the machine's own pages are trusted on
    sight. A remote client must present the room token in its hello, and with
    no token configured every remote client is refused, because a microphone
    port that anyone on the wifi can claim must fail shut, never open.
    """
    return bool(TOKEN) and str(sent or "") == TOKEN

RATE = 16000
CHUNK = 1280                  # 80 ms, openwakeword's preferred frame
PRE_ROLL_S = 0.4              # audio kept from just before the trigger
SILENCE_END_S = 0.75           # this much quiet ends the utterance
MIN_UTTER_S = 0.3
MAX_UTTER_S = 14.0
MAX_CLIP_S = 30.0             # a held button, not a room: a longer leash, and
                              # a hard one, because the whole clip arrives at
                              # once and Parakeet is asked for it in one go
PROMPT_WINDOW_S = 6.0         # after a bare "hey jarvis" + "Yes?", listen this long
FOLLOWUP_GRACE_S = 45.0       # a second thing Jarvis says this soon after an
                              # answer re-opens the window: he is still talking
NOISE_ALPHA = 0.05            # rolling noise-floor update speed
ROOM_LOG_S = 10.0             # how often a loud room reports itself
ROOM_LOUD = 0.01              # above this the room is playing something
DEAD_MIC_S = 20.0             # zeros for this long is a dead input, not quiet
LIVE_FALLBACK_S = 12.0        # a live session dead this young never really
                              # opened; the local pipeline takes the turn

# The appliance's own LaunchAgent, on whichever machine this is running on.
STAGE_AGENT = "com.chris.burse-stage"
REVIVE_COOLDOWN_S = 300.0     # one restart per five minutes, no faster
MAX_REVIVES = 2               # then stop; two failures mean it is not the app
_LAST_REVIVE = 0.0
_REVIVES_SINCE_SOUND = 0
VOICE_OVER_ROOM = 0.008       # quietest frame that still counts as a voice
# When the room is playing something rather than sitting quiet.
#
# A television is not a quiet room with people in it. Its floor sits high for
# minutes on end, where a conversation is peaks over a low one. Measured on
# the rolling floor, not on any single frame, so a door slamming is not a
# television. Chris's own numbers: a quiet bedroom floors at about -50 dBFS,
# a room with something on floors at about -37.
#
# In the env because it is the one number here that depends on the hardware.
# The laptop runs its webcam microphone at eight times gain, which lifts the
# floor with it, so the same room reads louder there than on the Mini. Erring
# high is the safe direction: it means unplaceable voices are not counted, so
# Jarvis answers the person in front of him instead of refusing a room he
# cannot see. Every bug this rule has ever caused was him going quiet.
PLAYING_FLOOR = float(config.ENV.get("EARS_PLAYING_FLOOR", "0.006"))
PLAYING_FOR_S = float(config.ENV.get("EARS_PLAYING_FOR_S", "8"))

# Read at the moment of use, never cached in a module constant: Chris changes
# these from the phone panel and they must apply without a daemon restart.
def wake_threshold() -> float:
    return 1.0 - float(settings.get("wake_sensitivity"))


def followup_s() -> float:
    return float(settings.get("followup_s"))


def snap_wake_enabled() -> bool:
    """Two snaps wake him (homectl/snaps.py). A phone-panel toggle."""
    return bool(settings.get("snap_wake"))


def room_mic_enabled() -> bool:
    """Whether the camera's microphone listens at all.

    Off, and this daemon closes the capture stream and stops claiming the
    room: nothing is scored, nothing is transcribed, and `microle` hands the
    ear to a phone or to nobody. It is not a mute inside a hot microphone,
    which is the only version of this switch worth having in a bedroom.

    Hold-to-talk on the phone is unaffected: that audio arrives over HTTP as
    a finished clip and never passes through this stream.
    """
    return bool(settings.get("room_mic"))


# Live conversation. Off by default: flipping this changes where Jarvis's voice
# comes from, which is a decision, not a default.
# One conversation at a time, across every connected page. The phone
# reconnecting mid-session used to make a second Session object with its own
# live conversation: two sessions billing tokens, two ducks on Spotify, and
# whichever finished last undid the other's cleanup.
_LIVE_LOCK = threading.Lock()
_LIVE_OWNER: object | None = None


def claim_live(owner) -> bool:
    global _LIVE_OWNER
    with _LIVE_LOCK:
        if _LIVE_OWNER is not None:
            return False
        _LIVE_OWNER = owner
        return True


def release_live(owner) -> None:
    global _LIVE_OWNER
    with _LIVE_LOCK:
        if _LIVE_OWNER is owner:
            _LIVE_OWNER = None


def lights_only() -> bool:
    """Chris, 2026-12-18: "No stage please. Just voice commands for light."
    On, the ear listens even with the room's switch off, runs only the
    lights lanes, says nothing back, and never touches the TV: no wake
    screen, no paused video, no live session, no model."""
    try:
        from homectl import settings
        return bool(settings.get("voice_lights_only"))
    except Exception:
        return False


def live_enabled() -> bool:
    return config.ENV.get("LIVE_ENABLED", "0") not in ("0", "false", "no")


# Where the live voice comes out (the standing decision: the TV).
LIVE_TV = config.ENV.get("LIVE_VOICE_ROUTE", "tv").strip().lower() != "phone"

# Below the threshold but above this, the wake word is worth a second opinion
# from the transcriber rather than a silent drop.
NEAR_MISS = 0.15
# ...and how far it slides when the room is loud. A television at -5 dBFS does
# not lower Chris's voice, it buries it. Measured on the Mini on 2026-09-01,
# over a YouTube video his best score in eight minutes was 0.27 and most
# attempts scored 0.00 to 0.05, against a fixed floor of 0.15. The second
# opinion almost never ran, and he was dropped without a line in the log.
#
# A fixed number is a guess about a room that changes. `voiced()` already
# solved the same problem for the same reason and says so: the floor moves, so
# the answer has to move with it. Two readings decide this one, the room's and
# his: how loud the room has become, and whether this frame stands above it.
#
# Sliding the floor does not lower the bar for WAKING. The transcript is still
# the gate and it still only accepts the literal name, so the cost is a 0.06 s
# transcription now and then.
NEAR_MISS_LOUD = float(config.ENV.get("EARS_NEAR_MISS_LOUD", "0.03"))
# The two ends of the slide, both measured on this microphone. The noise floor
# cannot exceed QUIET_NOISE's counterpart because the rolling update clamps
# each sample at 0.02, so these anchors span its whole real range.
QUIET_NOISE = float(config.ENV.get("EARS_QUIET_NOISE", "0.003"))   # ~-50 dBFS
LOUD_NOISE = float(config.ENV.get("EARS_LOUD_NOISE", "0.02"))      # ~-34 dBFS
NEAR_MISS_COOLDOWN_S = 1.2
# ...but a better score does not wait for it. Chunks arrive every 80 ms and
# the cooldown is 1.2 s, so only one chunk in fifteen was ever transcribed.
# That is fine in a quiet room, where near misses are rare and the one that
# gets through is Chris. With music on, the music itself fires a near miss
# continuously, spends the check, and Chris's "Jarvis" lands in the fourteen
# that are skipped. Observed on the Mini 2026-09-01: he said the name over
# music and there is no line for it at all, between two near misses that
# transcribed the music ("okay, i don't know", "i really don't know").
#
# So the pace is for the ROOM, and a chunk that scores higher than the one
# which spent the last check preempts it. A better score is better evidence
# and it is the one worth the 0.06 s.
NEAR_MISS_BETTER_BY = 0.02
# Never faster than this, whatever the score, or a rising score transcribes
# every frame of a crescendo.
NEAR_MISS_MIN_GAP_S = 0.3

# Saying his name while he is talking must stop him, and it needs an easier
# bar than a cold wake, not the same one. The two mistakes are not the same
# size. A missed barge-in is Chris raising his voice at a machine that will
# not shut up, which is the complaint. A false one is Jarvis going quiet for a
# moment, which is what he wanted anyway.
#
# His own voice is also in the microphone while he speaks, so a barge-in is
# scored against exactly the burial the television causes. See
# `near_miss_slide`: the bar has to fit the room it is asked in.
BARGE_THRESHOLD = float(config.ENV.get("EARS_BARGE_THRESHOLD", "0.25"))
RECENT_S = 1.6                # rolling window the second opinion transcribes
# Kept for reference and for anything that wants the literal spellings.
# The live check is heard_the_name(), which also knows the dozen ways
# Parakeet actually renders the name in this room.
WAKE_WORDS = ("jarvis", "jarvus", "jervis", "javis")

# The speaker verifier, when one has been trained. See tools/train_verifier.py.
VERIFIER = config.APP_DIR / "var" / "wake_verifier.pkl"
# This is the WORD model's own bar, not a "when to bother checking" knob.
# openwakeword does not add the verifier as a second gate: once the word model
# scores at least this much, it throws that score away and puts the verifier's
# "is this Chris" probability in its place, and THAT is what wake_threshold()
# is compared against. At 0.15 the real bar for the word had quietly dropped
# from 0.5 to 0.15, and the verifier, which has only ever heard the word said
# by Chris and by Mac voices, cannot say no to Chris talking or to the TV.
# Measured on the Mini 2026-09-02: 6 of 38 wakes that day, and 6 of 54 the day
# before, opened a session in which nobody spoke, firing at room-noise level
# (-53 dBFS over a -42 dBFS room) with "scores" of 0.52 to 0.74. Keep this
# equal to the default wake bar so the word must clear its own bar first and
# the verifier only confirms who said it.
VERIFIER_THRESHOLD = float(config.ENV.get("WAKE_VERIFIER_THRESHOLD", "0.5"))

# Said alone in an open follow-up window, these end the conversation quietly.
END_WORDS = {"stop", "never mind", "nevermind", "that's all", "thats all",
             "thanks", "thank you", "thanks jarvis", "all good", "we're good",
             "good night", "goodnight", "exit", "exit out", "you can exit",
             "dismissed", "go away", "leave", "you can leave", "forget it",
             "that's it", "thats it", "we're done", "were done", "done"}

# These mean "go away" and nothing else, so they end the conversation whether
# they follow the wake word or land in an open follow-up window. The wider
# END_WORDS set above stays follow-up-only, because "stop" said straight after
# the wake word means stop the music far more often than it means dismiss.
DISMISS_WORDS = {"exit", "exit out", "you can exit", "never mind", "nevermind",
                 "that's all", "thats all", "that is all", "dismissed",
                 "go away", "leave", "you can leave", "forget it",
                 "we're done", "were done", "we are done", "that's it",
                 "thats it", "all good", "we're good", "shut up",
                 "be quiet", "quiet", "stop talking", "nothing"}

# After an end phrase, this long before anything but a clean, confident wake
# can start him again. "Exit" has to mean it: the transcript second opinion is
# generous by design, and the sentence right after "exit" is usually the
# conversation Chris turned back to, which is exactly what used to re-wake him.
EXIT_QUIET_S = 6.0

# --- knowing how many people are in the room --------------------------------
# Every stretch of speech the room produces gets a local fingerprint, whether
# or not it was aimed at Jarvis. Nothing leaves the Mini and nothing is billed:
# it is a few milliseconds of numpy per utterance. It buys the one fact the
# addressing rules need, which is whether Chris is alone.
ROOM_UTTER_MIN_S = 0.7        # shorter than this says nothing about a voice
ROOM_UTTER_MAX_S = 4.0        # long enough to fingerprint, no more
ROOM_GAP_S = 0.5              # this much quiet ends a room utterance

# Single words that are real replies, not stray room noise.
SHORT_REPLIES = {"yes", "yeah", "yep", "no", "nope", "sure", "why", "how",
                 "what", "when", "continue", "more"}


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def dbfs(level: float) -> str:
    """A level as decibels, which is the only scale loudness reads on."""
    return f"{20 * np.log10(max(level, 1e-6)):.0f} dBFS"


def _post(path: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        HOMECTL + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {TOKEN}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _get(path: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(
        HOMECTL + path, headers={"Authorization": f"Bearer {TOKEN}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _earcon(kind: str = "heard") -> None:
    """The wake chime, straight into the output stream that is already open."""
    try:
        from homectl import speech
        speech.earcon(kind)
    except Exception as e:
        log(f"earcon failed: {e}")


def _go_home(why: str) -> None:
    """Put the screen back to the room's own deck when a conversation ends.

    Chris, 2026-09-02: "when I say exit, the circle is still there. When I
    say exit, it should go home." The wake word calls /tv/pop, which shows
    kind "os", and the OS screen is not a takeover, so the circle owns the
    frame and the deck is gone. Nothing put the deck back: the ear published
    `idle`, which is honest about the microphone and says nothing at all
    about the screen. Ending a conversation is a navigation event too.

    He reported it again the same evening, and the log said why. Only the
    "exit" phrase called this, and the phrase is rare: of the last twenty
    sessions on the Mini, two ended on a phrase and eighteen ran out of
    silence. Both ends leave the same circle on the television, so both ends
    come here now. The wake screen's own lease would have collected it, but
    two minutes of an orb is exactly the two minutes he is complaining about.

    Only from the wake screen. A page or a card Chris asked to see is his to
    keep, and clearing it because he stopped talking would throw away the
    answer he is still reading.

    /tv/home rather than /home, and with no flags. /home means a person
    asking, so it wakes the panel, walks the input picker and overrides quiet
    hours. A goodbye is the opposite of all three: he wants to be left alone,
    the panel is already on whatever he was using, and at three in the
    morning home is the clock precisely so a deck cannot light the room.
    """
    if lights_only():
        return                       # the TV is not the voice's to touch
    try:
        kind = str((_get("/tv/state?wait=0") or {}).get("kind") or "")
    except Exception as e:
        log(f"reading the stage after {why} failed: {e}")
        return
    if kind not in ("os", "idle", "face"):
        log(f"leaving {kind} up after {why}; he asked for it")
        return
    try:
        _post("/tv/home", {}, 5)
    except Exception as e:
        log(f"going home after {why} failed: {e}")


def _fast_dispatch(heard: str) -> None:
    """The one-breath command: dispatch it, then write the turn row the live
    session would have written. This lane used to be invisible to learning
    (LEARNING.md capture hole): the action ran with no convo row, so the
    quickest wins and failures never reached the nightly evidence."""
    started = time.time()
    try:
        out = _post("/home", {}, 5)
        log(f"fast command go_home dispatched: {out}")
    except Exception as e:
        out = {"error": str(e)[:200]}
        log(f"fast command go_home failed: {e}")
    try:
        from homectl import convo
        turn = convo.Turn("fast-lane")
        turn.hear(heard)
        turn.tool("go_home", {}, out, time.time() - started)
        turn.write()
    except Exception:
        pass                     # the ear must never die of a log line


class Brain:
    """Lazily loaded speech models, shared across connections.

    MLX binds its compute stream to the thread that created the model, so ALL
    Parakeet work (loading and transcribing) must happen on one dedicated
    thread. Everything funnels through self.exec.
    """

    def __init__(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        self.exec = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
        self.wake = None
        self.stt = None

    def load(self) -> None:
        """Get the ears open as fast as possible.

        The wake model loads in under a second; Parakeet takes several and
        checks HuggingFace over the network on the way. Waiting for both meant
        Jarvis was deaf for that whole window on every restart, and a slow or
        unreachable HF made it worse. Only the wake model gates listening now.
        Parakeet loads behind it and is needed for the near-miss second
        opinion and for transcription, both of which degrade gracefully until
        it arrives.
        """
        from openwakeword.model import Model
        # "Learn my voice". openwakeword can run a second gate trained on
        # clips of one person saying the wake word, which is the only real
        # cure for a room that wakes on the television. tools/train_verifier.py
        # builds it from var/wake_clips/; until it exists this is the plain
        # speaker-independent model, exactly as before.
        extra: dict = {}
        if VERIFIER.exists():
            extra = {"custom_verifier_models": {"hey_jarvis": str(VERIFIER)},
                     "custom_verifier_threshold": VERIFIER_THRESHOLD}
        try:
            self.wake = Model(wakeword_models=["hey_jarvis"],
                              inference_framework="onnx", **extra)
            if extra:
                log(f"wake model ready with Chris's verifier "
                    f"(threshold {VERIFIER_THRESHOLD})")
        except Exception as e:
            # A bad verifier pickle must never leave the room deaf.
            log(f"verifier refused to load ({e}); plain wake model")
            self.wake = Model(wakeword_models=["hey_jarvis"],
                              inference_framework="onnx")
        log("wake model ready; listening")
        self.exec.submit(self._load_stt)

    def _load_stt(self) -> None:
        from parakeet_mlx import from_pretrained
        try:
            self.stt = from_pretrained("mlx-community/parakeet-tdt-0.6b-v2")
            log("models loaded")
        except Exception as e:
            # Never take the ears down with it: the wake word is the thing
            # that must always work, and it does not need this model.
            log(f"speech-to-text failed to load ({e}); wake word still live")

    def ready(self) -> bool:
        """True once transcription is usable. The near-miss second opinion and
        the utterance path check this rather than blocking on a model that may
        still be loading, or may have failed to load at all."""
        return self.stt is not None

    def _transcribe_sync(self, pcm: np.ndarray) -> str:
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel
        audio = mx.array(pcm.astype(np.float32) / 32768.0)
        mel = get_logmel(audio, self.stt.preprocessor_config)
        return self.stt.generate(mel)[0].text.strip()

    async def transcribe(self, pcm: np.ndarray) -> str:
        return await asyncio.get_running_loop().run_in_executor(
            self.exec, self._transcribe_sync, pcm)


BRAIN = Brain()

DUCK_FLOOR = 10
DUCK_STATE = config.APP_DIR / "var" / "duck_prev"


class Duck:
    """Turn the room down while Jarvis listens and thinks, then back up.

    Spotify ducks to ~25% of the pre-wake volume. Restore is skipped if the
    volume moved in between (the command itself was a volume change).

    A video on the stage is muted outright rather than ducked, and it happens
    on every trigger whatever else is going on. Chris's rule, and the reason
    is the whole of "he cannot hear me": the wake word already had to fight
    through the soundtrack to get here, and the sentence after it has to fight
    through the same thing with no second opinion behind it. A film at a
    quarter volume is still a room full of speech. Muted, it is not.

    Not the television's own volume: `firetv.volume` sends a remote key, which
    turns down the socket Jarvis may be speaking through, and it cannot be
    read back to restore. The video element can, and only the video moves.
    """

    def __init__(self) -> None:
        self.prev = None
        self.low = None
        self.muted_panel = False

    def duck(self) -> None:
        self.mute_the_panel()
        if self.prev is not None:
            return
        try:
            from homectl import spotify
            if not spotify.TOKENS.exists():
                return
            st = spotify.player_state()
            vol = st.get("volume")
            if not st.get("playing") or vol is None:
                return
            low = max(DUCK_FLOOR, round(vol * 0.25))
            if vol <= low:
                return
            spotify.set_volume(low)
            self.prev, self.low = vol, low
            try:
                DUCK_STATE.write_text(f"{vol} {low}")
            except Exception:
                pass
            log(f"ducked spotify {vol} -> {low}")
        except Exception as e:
            log(f"duck failed: {e}")

    def mute_the_panel(self) -> None:
        """Silence whatever video is on the screen. Safe to call twice."""
        if self.muted_panel:
            return
        try:
            out = _post("/watch", {"action": "mute"}, timeout=4.0)
        except Exception as e:
            log(f"could not mute the screen: {type(e).__name__}: {e}")
            return
        # "nothing is playing on this page" is the ordinary answer and is not
        # a failure. Only remember a mute that happened, or the unmute puts
        # sound on a page Chris muted himself.
        if out.get("ok"):
            self.muted_panel = True
            log("muted the video on the screen")

    def unmute_the_panel(self) -> None:
        if not self.muted_panel:
            return
        self.muted_panel = False
        try:
            _post("/watch", {"action": "unmute"}, timeout=4.0)
            log("gave the video its sound back")
        except Exception as e:
            log(f"could not unmute the screen: {type(e).__name__}: {e}")

    def restore(self) -> None:
        self.unmute_the_panel()
        prev, low = self.prev, self.low
        self.prev = self.low = None
        DUCK_STATE.unlink(missing_ok=True)
        if prev is None:
            return
        try:
            from homectl import spotify
            vol = spotify.player_state().get("volume")
            if vol is not None and abs(vol - low) > 3:
                log(f"skip volume restore, it moved to {vol}")
                return
            spotify.set_volume(prev)
            log(f"restored spotify volume to {prev}")
        except Exception as e:
            log(f"restore failed: {e}")


DUCK = Duck()

CLIENTS_FILE = config.APP_DIR / "var" / "ears_clients.json"
_SESSIONS: list = []


def sound_came_back() -> None:
    """A frame above zero clears the give-up.

    Both counters, not just the strikes. A restart that worked has earned the
    right to happen again: a microphone that dies a minute after coming back
    would otherwise sit dead for the rest of the cooldown.
    """
    global _LAST_REVIVE, _REVIVES_SINCE_SOUND
    _LAST_REVIVE, _REVIVES_SINCE_SOUND = 0.0, 0


def revive_the_appliance(why: str) -> bool:
    """Restart the stage app, because its microphone has stopped delivering.

    The warning below has named this failure correctly for weeks and nobody
    was there to read it. Chris shut the lid, the monitor came and went, and
    the audio engine kept handing over buffers of perfect zeros while every
    other signal read healthy: device chosen, permission granted, frames
    flowing, gate connected. Ten minutes later he said the name twice into a
    room that could not hear him, and the fix was to restart the app.

    So the room does that itself. It is the same binary with the same
    signature, so the microphone grant survives, which a rebuild would not.

    Twice, then it stops. Two restarts with no sound in between mean the
    input device is gone, not stuck, and a house that reboots an app every
    five minutes forever is worse than a house that says what is wrong.
    """
    global _LAST_REVIVE, _REVIVES_SINCE_SOUND
    now = time.time()
    if _REVIVES_SINCE_SOUND >= MAX_REVIVES:
        return False
    if now - _LAST_REVIVE < REVIVE_COOLDOWN_S:
        return False
    # Counted before the work, and counted whatever happens. An attempt that
    # fails is still an attempt: a machine with no stage agent on it would
    # otherwise say the same sentence every five minutes for as long as the
    # room stayed quiet.
    _LAST_REVIVE = now
    _REVIVES_SINCE_SOUND += 1
    left = MAX_REVIVES - _REVIVES_SINCE_SOUND
    after = (f"{left} more try if that does not help." if left
             else "That was the last try; the input device is the problem now, "
                  "not the app.")
    target = f"gui/{os.getuid()}/{STAGE_AGENT}"
    try:
        if subprocess.run(["launchctl", "print", target],
                          capture_output=True, timeout=8).returncode:
            log(f"{why}, and there is no {STAGE_AGENT} loaded here to "
                "restart. Check the input device by hand.")
            return False
        out = subprocess.run(["launchctl", "kickstart", "-k", target],
                             capture_output=True, text=True, timeout=20)
    except Exception as e:
        log(f"{why}, and restarting the appliance failed ({type(e).__name__})")
        return False
    if out.returncode:
        log(f"{why}, and restarting the appliance failed "
            f"({(out.stderr or '').strip()[:100]})")
        return False
    log(f"{why}, so I restarted the appliance. It picks its microphone again "
        f"on start. {after}")
    return True


def _claim_id(sess) -> str:
    """A session's name in the arbitration. A page that has not said hello yet
    still needs one, or it could not be told apart from the next page."""
    return sess.device["id"] if sess.device else f"anon-{sess.sid}"


# The devices that ARE the room. Everything else is a personal device someone
# is holding, and an answer belongs where the question was asked.
ROOM_MICS = {"local-mic", "burse-stage"}

LIVE_S = 6.0      # audio this recently means the client can still hear
GRACE_S = 12.0    # a fresh connection has this long to send its first frame
ARBITRATION_S = 5.0   # how often the microphone is reconsidered on its own


def _live(sess, now: float | None = None) -> bool:
    """Whether this client is actually delivering audio right now.

    A brand new page has sent nothing yet and must not be excluded before it
    has had the chance, so the grace window counts as live.
    """
    now = now or time.time()
    if now - sess.heard_at < LIVE_S:
        return True
    return sess.heard_at == 0.0 and now - sess.joined_at < GRACE_S


def _claims() -> list[dict]:
    return [{"id": _claim_id(s), "borrowing": s.borrowing, "ready": s.ready,
             "live": _live(s)}
            for s in _SESSIONS if s.listens]


async def _reassign(force=None) -> None:
    """Work out who holds the microphone, and tell anyone whose role changed.

    Every path that can change the answer ends here: a phone says hello, a
    phone borrows or gives back, a phone disconnects, the Mini's own mic
    proves itself. One function decides, so two of them cannot disagree and
    leave the room with two open microphones or none.
    """
    winner = microle.holder(_claims(), str(settings.get("mic_device") or ""))
    by_id = {}
    for sess in _SESSIONS:
        by_id[_claim_id(sess)] = sess     # a repeated id means the newest wins
    ears = by_id.get(winner) if winner else None
    mic_name = ears.device["name"] if ears and ears.device else None

    # Nobody holds the room, and somebody could have. Almost always a stale
    # pin: `mic_device` naming a client that no longer connects under that id
    # means holder() deliberately gives the microphone to no one, and the
    # house is then deaf with a working microphone sitting in it. That is a
    # decision, so it gets a line; it used to be a silence indistinguishable
    # from every other silence.
    listening = [s for s in _SESSIONS if s.listens]
    if ears is None and listening:
        pin = str(settings.get("mic_device") or "")
        if pin and not any(_claim_id(s) == pin for s in listening):
            log(f"nobody holds the microphone: the pin names {pin!r} and it "
                "is not here. Clear mic_device to let the room hear again.")

    for sess in list(_SESSIONS):
        if sess is ears:
            want = "ears"
        elif not sess.ready:
            # A microphone that cannot hear has not earned a role. Calling it
            # a viewer would say it is watching, and it is not: it is waiting
            # to prove itself.
            want = "pending"
        else:
            want = "viewer"
        changed = sess.role != want
        sess.role = want
        # A page that has not said hello yet gets the audio gate but no
        # message. Telling it would make a designated phone stop its
        # microphone before its own hello is answered.
        if sess.device is None:
            continue
        if changed or sess is force:
            await sess.send_self(role=want, mic_name=mic_name,
                                 device_id=_claim_id(sess))
    _publish_clients()


def _publish_clients() -> None:
    """Write who is connected so the settings panel can list the devices."""
    try:
        CLIENTS_FILE.write_text(json.dumps({"voice_gate": vad.status(), "transcriber_ready": BRAIN.ready(),
            "voice_path": "local-first" if config.ENV.get("EARS_LOCAL_FIRST", "0") == "1" else "streaming",
            "at": time.time(), "devices": [
            # frames is the only positive signal that audio is arriving. A
            # quiet room logs nothing, so "connected" and "connected but
            # sending silence" used to look identical from outside.
            {"id": s.device["id"], "name": s.device["name"], "role": s.role,
             "seen": round(time.time()), "frames": s.frames,
             "bytes_in": s.bytes_in, "live": _live(s),
             "loudest": round(s.loudest, 5), "state": s.state,
             "speech_windows": s.vad.windows, "speech_gate_failed": s.vad.broken}
            for s in _SESSIONS if s.device and s.listens]}))
    except Exception:
        pass


async def broadcast(**payload) -> None:
    """Send room state to every connected phone, not just the microphone, so a
    second phone can watch the conversation without joining it."""
    for sess in list(_SESSIONS):
        await sess.send_self(**payload)


SPEAK_FLAG = config.APP_DIR / "var" / "speaking_until"
LISTEN_FLAG = config.APP_DIR / "var" / "listening_until"


# When the conversation paused the music for itself. Anything a person asks
# for after this moment outranks the resume that would otherwise follow.
_MUSIC_DUCKED_AT = 0.0


def _pause_music() -> bool:
    """Pause Spotify if it is playing. Returns whether to resume afterwards."""
    global _MUSIC_DUCKED_AT
    try:
        from homectl import spotify
        if not spotify.TOKENS.exists():
            return False
        if not spotify.current().get("playing"):
            return False
        _MUSIC_DUCKED_AT = time.time()
        spotify.pause(claim_it=False)
        # The wake already ducked the volume. With the track stopped that
        # serves nothing, and leaving it would resume the music quiet.
        try:
            DUCK.restore()
        except Exception:
            pass
        log("paused music for the conversation")
        return True
    except Exception as e:
        log(f"could not pause music: {e}")
        return False


def _pause_video() -> bool:
    """Pause whatever the TV browser is playing, for the same reason music
    pauses: with a session open the microphone hears the video's speech as
    Chris's. Proven the funny way: an Acquired episode talked over an open
    session and Jarvis muted it as asked. Returns whether to resume after."""
    try:
        now = _post("/watch", {"action": "status"}, 8)
        if not now.get("playing"):
            return False
        out = _post("/watch", {"action": "pause"}, 10)
        return bool(out.get("ok"))
    except Exception:
        return False


# --- media holds the room -------------------------------------------------
# The bug this fixes, measured 2026-08-27: _pause_video() runs once, when the
# session opens. A video started *during* the session (Chris asks for the news
# mid-conversation) keeps playing, the StreamCam hears it, and Gemini reads it
# as Chris never stopping. One session ran 215 s, answered the newsreader, and
# re-fired `watch youtube` on its own. Nothing was deaf; the session simply
# could not reach its 45 s idle close.
#
# So while the TV is playing, the microphone feeds Gemini nothing. The session
# then goes quiet, closes on time, and the wake word works again. Polled
# rather than flagged so a video that ends by itself, or one Chris starts with
# the remote, self-heals inside MEDIA_POLL_S.
MEDIA_POLL_S = 5.0
_MEDIA = {"playing": False, "at": 0.0, "checking": False}


def _media_playing() -> bool:
    """Last known answer, never a blocking call: the audio path cannot wait on
    an HTTP round trip. Staleness is refreshed off-thread by _media_refresh."""
    return bool(_MEDIA["playing"])


def _media_refresh(loop) -> None:
    """Kick a background poll when the cached answer has gone stale."""
    if _MEDIA["checking"] or time.time() - _MEDIA["at"] < MEDIA_POLL_S:
        return
    _MEDIA["checking"] = True

    def go():
        try:
            now = _post("/watch", {"action": "status"}, 8)
            _MEDIA["playing"] = bool(now.get("playing"))
        except Exception:
            _MEDIA["playing"] = False
        finally:
            _MEDIA["at"] = time.time()
            _MEDIA["checking"] = False

    loop.run_in_executor(None, go)


def _media_release() -> None:
    """Chris talked over the video: pause it and stop gating him. Clearing the
    cache here means his next words go through on this very chunk, instead of
    waiting out a poll."""
    _MEDIA.update({"playing": False, "at": time.time()})
    try:
        _post("/watch", {"action": "pause"}, 10)
    except Exception:
        pass


def _pop_os() -> None:
    """Saying the wake word puts the OS on the TV, when the room allows. The
    taste rules (mid-video, other input, blackout, quiet hours) live in the
    server's /tv/pop; this fires and forgets because the TV wake takes
    seconds and the conversation must not wait on it."""
    if lights_only():
        return
    try:
        # Generous: waking a dark panel and walking the input picker costs
        # ~25 s, and the old 15 s timeout expired on every cold TV, so the log
        # never said whether the screen actually came back.
        out = _post("/tv/pop", {}, 60)
        if out.get("popped"):
            log("popped the OS onto the TV"
                + (" (woke it)" if out.get("woke") else ""))
        else:
            log(f"left the TV alone: {out.get('why')}")
    except Exception as e:
        log(f"tv pop failed: {e}")


def _resume_video() -> None:
    try:
        _post("/watch", {"action": "play"}, 10)
    except Exception:
        pass


def _resume_music() -> None:
    """Put the music back, unless Chris used the conversation to stop it.

    Measured 2026-08-31: "hey jarvis, pause the music" paused it at seven
    seconds and the session put it back on at fourteen. He said "Paused." and
    was telling the truth for as long as the sentence took to say. The duck
    and the resume are a matched pair belonging to the machinery, and they
    have no business overruling the thing the man actually asked for.
    """
    try:
        from homectl import spotify, config as _cfg
        if spotify.asked_at() > _MUSIC_DUCKED_AT:
            log("left the music alone: Chris asked for it during the session")
            return
        spotify.play(device=spotify.music_device(),
                     claim_it=False)
        log("resumed music")
    except Exception as e:
        log(f"could not resume music: {e}")


def mark_listening(seconds: float) -> None:
    """Tell the TV he is in a conversation. Re-stamped as the session runs, so
    a crashed daemon expires the badge instead of stranding it on screen."""
    try:
        LISTEN_FLAG.parent.mkdir(parents=True, exist_ok=True)
        LISTEN_FLAG.write_text(str(time.time() + seconds))
    except Exception:
        pass
_flag_cache = [0.0, 0.0]      # [value, when it was last read]


def speaking_until() -> float:
    """Epoch until which Jarvis's own voice may still be in the room.
    speech.py writes it; cached here so we do not stat the file 12x/second."""
    now = time.time()
    if now - _flag_cache[1] > 0.2:
        try:
            _flag_cache[0] = float(SPEAK_FLAG.read_text())
        except Exception:
            _flag_cache[0] = 0.0
        _flag_cache[1] = now
    return _flag_cache[0]


_SEQ = itertools.count(1)


class Session:
    # A device id that belongs to a test, not to a person. tools/mouth.py
    # speaks with a synthesised voice and connects as `qa-e2e`, and every run
    # of the harness taught the roster that a fourth resident lives here. One
    # of the three phantoms cleared on 2026-08-30 was that synthetic voice,
    # with three hundred turns to its name.
    TEST_DEVICE = "qa-"

    def __init__(self, ws) -> None:
        self.ws = ws
        self.sid = next(_SEQ)
        # Two snaps wake him, judged on the same chunks the word model gets.
        self.snaps = snaps.SnapDetector()
        # And the other question about those same chunks: was that a voice at
        # all. Deliberately not asked of the snaps, which are a sound with no
        # voice in them by definition. homectl/vad.py holds the reasoning.
        self.vad = vad.Gate()
        self.health_published = 0.0
        self.vad_note = 0.0      # last time a refusal said so in the log
        # Whether the conversation now opening was started by a snap. The
        # guard grades a snap by what the session it opened came back with,
        # so the verdict is written where the session ends, not here.
        self.woke_by_snap = False
        self.local_first = False
        self.handoff_is_request = False
        self.wake_started = 0.0
        # Loopback means this client is the appliance on this machine, and
        # the appliance is the one thing here that can be restarted. A phone
        # arrives over the LAN, and restarting the stage would not fix its
        # microphone anyway.
        self.local = getattr(ws, "remote_address", ("?",))[0] in (
            "127.0.0.1", "::1", "localhost")
        # The machine's own clients are trusted on sight. Anything that came
        # over the network must present the room token in its hello before a
        # byte of its audio is scored or a role is assigned: an open port on
        # the wifi must not be a microphone anyone can claim.
        self.authed = self.local
        self.device: dict | None = None
        self.role = "pending"
        # Whether this client is offering a microphone at all. Everything that
        # ever connected here was one, so True is the only safe default; the
        # hold-to-talk relay says False, because it opens a socket to use the
        # transcriber and would otherwise sit in the arbitration as a phone
        # that never sends a frame. Left in, it can win the room during its
        # grace window and the house goes deaf for twelve seconds.
        self.listens = True
        self.borrowing = False    # holds the microphone only while its page is open
        # None until the client says. A client that declares this is believed;
        # one that does not falls back to the name list, which is how every
        # phone page still works without being changed.
        self.declared_room: bool | None = None
        self.ready = True         # False until a microphone proves it can hear
        self.buf = np.zeros(0, dtype=np.int16)
        self.pre_roll = np.zeros(0, dtype=np.int16)
        self.state = "idle"
        self.utter: list[np.ndarray] = []
        self.silence_s = 0.0
        self.utter_s = 0.0
        self.noise = 0.003          # rolling RMS noise floor (normalized)
        self.floor_high_since = 0.0  # when the floor last rose and stayed up
        self.said_playing = False    # what the log last said about that
        self.prompt_until = 0.0     # >now means capture without wake word
        self.last_answer_at = 0.0   # when Jarvis last finished answering
        self.prompted = False       # this capture started without a wake word
        self.last_check = 0.0       # last near-miss transcript check
        self.last_check_score = 0.0  # and what scored it, so better preempts
        self.best_score = 0.0       # best wake score since the last room line
        self.loudest = 0.0          # loudest frame since the last room line
        self.dead_since = 0.0       # when the input first went to pure zeros
        self.said_dead = False      # the warning is said once, not every 10s
        self.last_room = 0.0        # when the room last reported itself
        self.frames = 0             # audio chunks SCORED, ever, for this client
        self.bytes_in = 0           # audio bytes RECEIVED, before any gate
        self.heard_at = 0.0         # when audio last arrived from this client
        self.joined_at = time.time()  # grace before it has to prove itself
        self.recent = np.zeros(0, dtype=np.int16)   # ~1.5 s, for that check
        self.live = None            # a running Gemini Live conversation
        self.live_out: asyncio.Queue | None = None
        # Where this session's live voice comes out. Decided once when the
        # session opens, because two branches reading it separately is how the
        # answer ends up in one room and the person in another.
        self.live_to_room = False
        self.sleep_until = 0.0      # "exit": stay out until a clean wake
        self.room = np.zeros(0, dtype=np.int16)     # a room utterance forming
        self.room_quiet = 0.0       # quiet since it last had speech in it
        self.room_voiced = 0.0      # seconds of actual voice inside it
        self.live_recent = np.zeros(0, dtype=np.int16)   # what went to the model
        self.gate_note = 0.0        # last time the shut gate reported itself
        # What the room said while a live session held the floor, kept so a
        # session that dies before it ever answered can hand the words to the
        # local pipeline instead of losing them. Head-capped: the command
        # comes first, the tail is the part worth dropping.
        self.live_mirror = np.zeros(0, dtype=np.int16)
        # The words that woke him, and everything said while the session was
        # still opening. Handed to the session the moment it exists. See the
        # "waking" branch in on_chunk for why this is not simply `recent`.
        self.handoff = np.zeros(0, dtype=np.int16)

    async def send_self(self, **payload) -> None:
        try:
            await self.ws.send(json.dumps(payload))
        except Exception:
            pass

    async def send(self, **payload) -> None:
        """State goes to every phone; only handshakes use send_self."""
        await broadcast(**payload)

    @property
    def in_room(self) -> bool:
        """Whether this client is the room itself or a device in someone's hand.

        Answering out loud in the bedroom because Chris asked from his laptop
        is the room talking to someone who is not there, and on the laptop it
        reads as a dead microphone.
        """
        if self.declared_room is not None:
            return self.declared_room
        return _claim_id(self) in ROOM_MICS

    def rms(self, chunk: np.ndarray) -> float:
        return float(np.sqrt(np.mean((chunk.astype(np.float32) / 32768.0) ** 2)))

    def voiced(self, level: float) -> bool:
        """Is someone making a sound, over this room's own floor?

        A fixed threshold calls a quiet room silent and a loud one occupied.
        The floor moves, so the answer has to move with it.
        """
        return level > max(3.0 * self.noise, VOICE_OVER_ROOM)

    def voice_backs(self, score: float) -> bool:
        """A wake needs a word and a throat. This asks about the throat.

        The word model cannot tell a knuckle on the headboard from his name
        said quietly, and no threshold can, because both of them land at 0.6.
        So this is a second axis, not a higher bar: homectl/vad.py asks
        whether a human vocal tract has made a sound in this room lately, and
        it answers yes whenever it does not know.
        """
        if score >= vad.TRUST or self.vad.voiced_recently():
            return True
        age = self.vad.silence_age()
        since = ("no voice since it started listening" if age < 0
                 else f"{age:.1f}s since the last voice")
        now = time.time()
        if now - self.vad_note > 2.0:
            self.vad_note = now
            log(f"wake refused at {score:.2f}: nothing in the room is a "
                f"voice ({since})")
        return False

    def near_miss_floor(self, level: float) -> float:
        """How unsure the wake model may be before the transcriber gets a look.

        Two readings, the room's and his. **The room's:** as the floor rises
        the wake model's scores collapse, so the bar for "worth a second
        opinion" collapses with them, sliding from NEAR_MISS in a quiet
        bedroom to NEAR_MISS_LOUD with the television on. **His:** in a loud
        room only a frame that actually stands above the room is worth
        transcribing, or the film talks to Parakeet all evening.

        A quiet room is left exactly as it was. Everything that works today
        keeps working; only the loud case changes.
        """
        if self.noise <= QUIET_NOISE:
            return NEAR_MISS
        if not self.voiced(level):
            return 1.1              # above any score: the room, not a person
        return self.near_miss_slide()

    def stop_talking(self, why: str) -> None:
        """Cut him off mid-word, and make the room agree that he stopped.

        Three things, because two of them alone leave him talking. Dropping
        the audio buffer silences the speaker inside one block. Expiring the
        speaking-gate cache reopens this ear on the very next frame, which is
        the frame Chris interrupted him to use; without it the branch above
        swallows the rest of his sentence. The ducked music comes back up
        because the answer it was ducked for is over.

        `speech.stop_playback` cannot cut the afplay fallback path. That is
        accepted upstream and it is accepted here.
        """
        log(f"stopped talking: {why}")
        loop = asyncio.get_running_loop()
        # Open this ear now, without touching the flag file. speech owns that
        # file and stop_playback will set it correctly a moment from now; the
        # problem this solves is only that the executor may not have run yet,
        # and until it does this branch swallows the very sentence Chris
        # interrupted him to say. Expiring the local cache is enough, and it
        # keeps one writer for the file the whole house reads.
        _flag_cache[0], _flag_cache[1] = 0.0, time.time()
        try:
            from homectl import speech
            loop.run_in_executor(None, speech.stop_playback)
        except Exception as e:
            log(f"could not stop the speaker ({type(e).__name__}: {e})")
        loop.run_in_executor(None, DUCK.restore)

    def near_miss_slide(self) -> float:
        """The room's half of the floor, with nobody speaking yet.

        Split out because it is the number worth logging. The full floor
        answers "was THIS frame worth transcribing", which for a frame of
        soundtrack is 1.1, and printing 1.1 in the room line told Chris
        nothing he could act on. This answers the question he is actually
        asking: if I speak up now, how low is the bar?
        """
        quiet_db = 20.0 * math.log10(QUIET_NOISE)
        loud_db = 20.0 * math.log10(LOUD_NOISE)
        now_db = 20.0 * math.log10(max(self.noise, 1e-6))
        # In decibels, because that is the scale loudness reads on, and a
        # linear slide on the raw RMS spends almost all of its travel in the
        # last few dB.
        t = (now_db - quiet_db) / (loud_db - quiet_db)
        t = min(1.0, max(0.0, t))
        return NEAR_MISS + t * (NEAR_MISS_LOUD - NEAR_MISS)

    async def feed(self, data: bytes) -> None:
        # Counted before the gate, deliberately. bytes_in and frames together
        # separate "the client is sending nothing" from "the client is sending
        # and we are dropping it", which look identical from the outside and
        # have completely different causes.
        self.bytes_in += len(data)
        # Stamped BEFORE the viewer gate on purpose. A viewer that is still
        # sending is exactly the client that should be able to win the
        # microphone back, and it cannot if we only count audio we listened to.
        self.heard_at = time.time()
        if self.role == "viewer":
            return                    # a viewer's audio is never listened to
        self.buf = np.concatenate([self.buf, np.frombuffer(data, dtype=np.int16)])
        while len(self.buf) >= CHUNK:
            chunk, self.buf = self.buf[:CHUNK], self.buf[CHUNK:]
            await self.on_chunk(chunk)

    async def hello(self, device: dict) -> None:
        """Claim a role. homectl/microle.py holds the rule; this only reads
        the page's URL and hands the answer back."""
        self.device = {"id": str(device.get("id", ""))[:64] or "unknown",
                       "name": str(device.get("name", ""))[:40] or "phone"}
        # A page opened at /jarvis?borrow=1 wants the microphone for as long
        # as it stays open. It never touches the pin, so the arrangement it
        # interrupts is still there when it lets go.
        self.borrowing = bool(device.get("borrow"))
        if "listens" in device:
            self.listens = bool(device.get("listens"))
        # Whether this client IS the room. The name list below guesses from an
        # id, which is fine for pages nobody configures and wrong for an app
        # that runs on two machines under two names. Let it just say.
        if "room" in device:
            self.declared_room = bool(device.get("room"))
        # The dock URL is the real identity. A browser id lives in localStorage
        # and dies with a cache wipe or a reinstall, which is how the docked
        # phone silently lost the microphone to whatever connected next. A page
        # opened at /jarvis?mic=1 is the dock, so it claims the microphone and
        # re-pins itself. Everything else, the panel's iframe included, views.
        if bool(device.get("mic")) and self.device["id"] != str(
                settings.get("mic_device") or ""):
            settings.update({"mic_device": self.device["id"]})
            log(f"{self.device['name']} pinned as the microphone (dock URL)")
        await _reassign(force=self)
        log(f"{self.device['name']} joined as {self.role}"
            + (", borrowing" if self.borrowing else ""))

    async def transcribe_clip(self, b64: str) -> None:
        """Turn a finished recording into words, for a caller with no model.

        Hold-to-talk on the phone: the app records while the button is held
        and posts the clip to server.py, which keeps no speech model. This
        process keeps Parakeet warm all day, so the words come from the one
        model in the house instead of a second copy of it in another daemon.

        The clip is not room audio. It is not scored for the wake word, it is
        not fingerprinted into the voice roster, and it does not touch the
        microphone arbitration: somebody held a button and said a sentence.
        """
        try:
            raw = base64.b64decode(b64, validate=True)
            pcm = np.frombuffer(raw, dtype=np.int16)
        except Exception as e:
            await self.send_self(stt_error=f"not 16 kHz mono audio: {e}")
            return
        if not len(pcm):
            await self.send_self(stt_error="the clip was empty")
            return
        if len(pcm) > int(MAX_CLIP_S * RATE):
            pcm = pcm[:int(MAX_CLIP_S * RATE)]
        if not BRAIN.ready():
            # Said, not swallowed. A restart leaves Parakeet loading for
            # several seconds, and "nothing happened" is the one answer that
            # sends Chris looking at the microphone instead of the clock.
            await self.send_self(stt_error="the transcriber is still loading; "
                                           "try that again in a moment")
            return
        try:
            text = await BRAIN.transcribe(pcm)
        except Exception as e:
            log(f"hold-to-talk: transcription failed ({e})")
            await self.send_self(stt_error=f"transcription failed: {e}")
            return
        log(f"hold-to-talk: {len(pcm) / RATE:.1f}s -> {text!r}")
        await self.send_self(stt_text=text)

    async def set_borrowing(self, want: bool) -> None:
        """Take the microphone, or give it back. The page calls this when it
        is hidden or shown, so walking away from the app returns the room to
        its own microphone without anyone remembering to."""
        if self.borrowing == want:
            return
        self.borrowing = want
        name = self.device["name"] if self.device else "a phone"
        log(f"{name} {'borrowed' if want else 'gave back'} the microphone")
        await _reassign(force=self)

    def something_is_playing(self) -> bool:
        """Is the room playing something, rather than sitting quiet?

        The one question the voice roster could not answer for itself, and the
        reason a television turned into a permanent second person in the room.
        Only this side knows: the floor is measured here, from this room, on
        this microphone.
        """
        return (bool(self.floor_high_since)
                and time.time() - self.floor_high_since > PLAYING_FOR_S)

    def overhear(self, chunk: np.ndarray, level: float) -> None:
        """Fingerprint speech the room produced without addressing Jarvis.

        This is how he knows Chris is not alone. It runs on audio he is
        deliberately not listening to, stays entirely on the Mini, and its only
        output is "how many different voices lately", which the addressing
        rules read to decide whether his name is mandatory.
        """
        if (self.device or {}).get("id", "").startswith(self.TEST_DEVICE):
            return          # a synthesised voice is not somebody in the room
        # Every overheard frame is also the room saying how loud it is. Said
        # out loud on the way in and out, because this quietly changes who
        # counts as being in the room, and a rule nobody can see is a rule
        # nobody can debug.
        if self.noise >= PLAYING_FLOOR:
            self.floor_high_since = self.floor_high_since or time.time()
        else:
            self.floor_high_since = 0.0
        # Against what was last SAID, not against what was true when this
        # frame arrived. The change happens on the clock, not on a call: by
        # the time the eight seconds are up, entering and leaving this
        # function both read the same, and the line never printed.
        playing = self.something_is_playing()
        if playing != self.said_playing:
            self.said_playing = playing
            log(f"the room {'has something playing' if playing else 'is quiet again'}"
                f" (floor {dbfs(self.noise)})")
        if time.time() < speaking_until():
            # Never fingerprint Jarvis. On the phone voice route his own audio
            # comes back through this microphone, and one enrolment of it
            # would put a permanent second person in the room, which gags him
            # for good. The idle path already returns before here; the live
            # path only does so on the TV route, so the guard belongs here.
            self.room = np.zeros(0, dtype=np.int16)
            self.room_quiet = self.room_voiced = 0.0
            return
        # Loud enough, AND a voice. Loudness alone cannot tell a throat
        # from a laugh track, and overheard audio is judged as somebody in
        # the room: it may not mint or teach a speaker (voices.observe), but
        # a fragment nobody can place still reads as "there is someone new
        # here", which is what makes his name mandatory and collapses his
        # reply window.
        #
        # Measured 2026-09-08, gate off then on, through this function:
        # 3.5 s of loud broadband hiss came back as one whole utterance, and
        # now comes back as nothing. What was already handled and is not the
        # gate's doing: four loud thuds, which never clear the 0.7 s minimum,
        # and the quarter-second cough, which the voiced-frame count fixed.
        # So this is about SUSTAINED noise that is not a voice: a fan, a
        # laugh track, a shower, music with no words in it.
        #
        # Asked per frame, not per utterance, so a cough in the middle of
        # Chris's sentence falls out of it rather than joining it. What this
        # cannot do is help with a television that is genuinely talking:
        # dialogue is speech, and this says so. Telling the TV from Chris
        # stays homectl/voices.py's problem and the trained verifier's.
        speaking = (level > max(3.0 * self.noise, 0.008)
                    and self.vad.voice_now())
        dur = CHUNK / RATE
        if speaking:
            self.room_quiet = 0.0
            if self.room_voiced < ROOM_UTTER_MAX_S:
                self.room = np.concatenate([self.room, chunk])
                self.room_voiced += dur
            return
        if self.room_voiced == 0.0:
            return
        self.room_quiet += dur
        if self.room_quiet < ROOM_GAP_S:
            self.room = np.concatenate([self.room, chunk])
            return
        pcm, voiced = self.room, self.room_voiced
        self.room = np.zeros(0, dtype=np.int16)
        self.room_quiet = self.room_voiced = 0.0
        # Measured in VOICE, not in samples. Counting the trailing silence let
        # a quarter-second cough clear a 0.7 s bar and enrol as a person, and
        # a phantom person in the room is exactly what gags Jarvis for no
        # reason: the crowded rule would have made his name mandatory.
        if voiced < ROOM_UTTER_MIN_S:
            return
        # Off the event loop: the fingerprint is milliseconds but it writes a
        # file, and nothing about knowing the room may ever delay hearing it.
        playing = self.something_is_playing()
        asyncio.get_running_loop().run_in_executor(
            None, self._overheard, pcm, playing)

    @staticmethod
    def _overheard(pcm: np.ndarray, playing: bool = False) -> None:
        try:
            # No enrolling and no teaching from room audio. It may recognise a
            # voice; it may not invent one or reshape one. See voices.observe.
            voices.observe(pcm, enrol=False, background=playing)
        except Exception:
            pass

    async def _lights_only(self, text: str) -> None:
        """One utterance in lights-only mode: a light command runs, anything
        else is let go. Nothing is said and nothing reaches the TV. Only the
        name ("Jarvis") opens the reply window, silently."""
        loop = asyncio.get_running_loop()
        norm = (text or "").lower().strip(" .,!?")
        result = None
        if len(norm) >= 2 and norm not in DISMISS_WORDS:
            try:
                result = await loop.run_in_executor(None, lambda: _post(
                    "/ask/fast", {"text": text, "speak": False, "lights_only": True}, 30))
            except Exception as e:
                log(f"lights only: ask failed: {e}")
        if result and result.get("matched"):
            log(f"lights only: {text!r} -> {result.get('answer', '')!r}")
            self.prompt_until = time.time() + followup_s()
        elif len(norm) < 2:
            self.prompt_until = time.time() + PROMPT_WINDOW_S
        else:
            log(f"lights only: not a light command, ignored: {text!r}")
            self.prompt_until = 0.0
        loop.run_in_executor(None, DUCK.restore)
        BRAIN.wake.reset()
        self.state = "idle"
        await self.send(state="answer", heard=text,
                        text=(result or {}).get("answer", "") if result else "")
        await self.send(state="idle",
                        listening="followup" if self.prompt_until > time.time() else None)

    async def on_chunk(self, chunk: np.ndarray) -> None:
        if standby.is_off() and not lights_only():
            # The switch is off. Nothing is scored, nothing is transcribed,
            # nothing is billed. A session still open when it flipped is shut
            # here rather than left to time out talking.
            if self.live is not None:
                try:
                    self.live.close()
                except Exception:
                    pass
            if self.state != "idle":
                self.state = "idle"
                self.utter = []
                self.prompt_until = 0.0
                await self.send(state="off")
            return

        # Every frame, in order, before any branch takes it. The gate is
        # asked in five places below and each of them sits in a different
        # state; only the top of this function sees them all. 0.15 ms.
        self.vad.feed(chunk)
        if time.time() - self.health_published >= 15:
            self.health_published = time.time()
            _publish_clients()

        if self.live is not None:
            if self.live_to_room and time.time() < speaking_until():
                # Half-duplex: the TV is talking and the mic would only hear
                # Jarvis. Feed nothing, but keep scanning for the wake word,
                # which is the barge-in: "jarvis" mid-sentence cuts him off.
                score = BRAIN.wake.predict(chunk)["hey_jarvis"]
                if (score >= min(BARGE_THRESHOLD, wake_threshold())
                        and self.voice_backs(score)):
                    log(f"barge-in wake ({score:.2f})")
                    BRAIN.wake.reset()
                    self.live.interrupt()
                    self.stop_talking("he said the name over the session")
                return

            if not self.live.engaged():
                # The session is open but Jarvis is not being addressed. This
                # is the fix for the room conversation he kept answering: the
                # audio is not sent, so there is nothing for the model to
                # reply to. Only his name reopens the floor.
                level = self.rms(chunk)
                self.noise = ((1 - NOISE_ALPHA) * self.noise
                              + NOISE_ALPHA * min(level, 0.02))
                self.overhear(chunk, level)
                self.pre_roll = np.concatenate(
                    [self.pre_roll, chunk])[-int(PRE_ROLL_S * RATE):]
                score = BRAIN.wake.predict(chunk)["hey_jarvis"]
                if score >= wake_threshold() and self.voice_backs(score):
                    log(f"named mid-session ({score:.2f}); listening again")
                    BRAIN.wake.reset()
                    if _media_playing():
                        # His name over a video means both: pause the thing
                        # drowning him, then give him the floor.
                        await asyncio.get_running_loop().run_in_executor(
                            None, _media_release)
                    self.live.reopen("his name")
                    # The name is already spoken and gone; hand the model the
                    # pre-roll so a one-breath "Jarvis, lights off" survives.
                    self.live.feed(self.pre_roll.tobytes(), speech=True)
                    self.pre_roll = np.empty(0, dtype=np.int16)
                    await self.send(state="live")
                elif time.time() - self.gate_note > 20.0:
                    self.gate_note = time.time()
                    await self.send(state="live", listening="named")
                return

            _media_refresh(asyncio.get_running_loop())
            if _media_playing():
                # A video owns the room and he is mid-conversation. Feed
                # nothing, but keep listening for the wake word: "hey jarvis"
                # over a video pauses it and hands the turn back to Chris.
                score = BRAIN.wake.predict(chunk)["hey_jarvis"]
                if score >= wake_threshold() and self.voice_backs(score):
                    log(f"wake over media ({score:.2f}); pausing it")
                    BRAIN.wake.reset()
                    await asyncio.get_running_loop().run_in_executor(
                        None, _media_release)
                return

            # Straight through: the model does its own turn-taking. On the
            # phone route it also plays the voice, and cancels its own echo.
            # The mirror rides along until the session has lived past its
            # opening; head-capped, because the command comes first.
            if len(self.live_mirror) < int(MAX_UTTER_S * RATE):
                self.live_mirror = np.concatenate([self.live_mirror, chunk])
            self.live_recent = np.concatenate(
                [self.live_recent, chunk])[-int(4.0 * RATE):]
            # The session closes on silence, and only this knows what silence
            # is. Without it the session counted from the model's transcripts,
            # which arrive when a sentence ENDS, so a long command read as an
            # empty room and got hung up on halfway through.
            self.live.feed(chunk.tobytes(), speech=self.voiced(self.rms(chunk)))
            return

        if self.state in ("thinking",):
            return                    # deaf while answering; stops echo loops

        if self.state == "waking":
            # The wake fired and the live session is still opening: pausing
            # the music, pausing the video, popping the TV, connecting to the
            # cloud. On the Mini that is 1.2 s on average and 16 s at worst,
            # and the whole time Chris is still talking. These frames used to
            # fall into the idle branch, where they slid the 1.6 s `recent`
            # window past the words that woke him, so the session was handed
            # whatever the room said LAST and the command was gone. Measured
            # 2026-09-01: every one-breath command spoken into a local ear
            # returned "0 turns; the model returned nothing", and the Mini's
            # log has eleven of the same, one of them Chris's bare "jarvis"
            # at 18:14. Keep the words instead. Head-capped, because the
            # command comes first and the tail is the part worth dropping.
            if len(self.handoff) < int(MAX_UTTER_S * RATE):
                self.handoff = np.concatenate([self.handoff, chunk])
            return

        if self.state != "capturing" and time.time() < speaking_until():
            # The HomePod is still playing Jarvis's own voice (AirPlay lags
            # ~2 s behind afplay). Hearing it triggers false wakes/captures.
            #
            # But not deaf. This branch used to return without scoring
            # anything, so his name only cut him off INSIDE a live session:
            # an announcement, the morning brief or a fallback answer talked
            # over Chris to the end however loudly he said it. That is the
            # whole of "he doesn't stop".
            barge = BRAIN.wake.predict(chunk)["hey_jarvis"]
            if (barge >= min(BARGE_THRESHOLD, wake_threshold())
                    and self.voice_backs(barge)):
                BRAIN.wake.reset()
                self.stop_talking("he said the name")
                # His name alone is a turn opener, so hold the floor for him
                # rather than making him say it twice.
                self.prompt_until = time.time() + max(followup_s(), 4.0)
                return
            window = followup_s()
            if window > 0 and time.time() - self.last_answer_at < FOLLOWUP_GRACE_S:
                # A second thing he says this soon after an answer (the wake
                # opener landing after "I'm up.") is still his turn, so the
                # follow-up window starts again when this voice stops.
                self.prompt_until = speaking_until() + window
            self.pre_roll = np.concatenate(
                [self.pre_roll, chunk])[-int(PRE_ROLL_S * RATE):]
            return

        if self.state == "capturing":
            await self.capture(chunk)
            return

        # idle: keep a pre-roll, update the noise floor, scan for the wake word
        self.pre_roll = np.concatenate([self.pre_roll, chunk])[-int(PRE_ROLL_S * RATE):]
        # "hey jarvis" runs about 0.8 s, longer than the pre-roll, so the
        # second-opinion transcript gets its own window.
        self.recent = np.concatenate([self.recent, chunk])[-int(RECENT_S * RATE):]
        level = self.rms(chunk)
        self.noise = (1 - NOISE_ALPHA) * self.noise + NOISE_ALPHA * min(level, 0.02)
        # Every idle frame is also a chance to learn who is in the room.
        self.overhear(chunk, level)

        if self.prompt_until and time.time() >= self.prompt_until:
            self.prompt_until = 0.0
            asyncio.get_running_loop().run_in_executor(None, DUCK.restore)

        if time.time() < self.prompt_until:
            if self.voiced(level):
                await self.begin_capture(prompted=True)
                await self.capture(chunk)
            return

        score = BRAIN.wake.predict(chunk)["hey_jarvis"]

        # Two snaps are his name too. Chris asked for this on 2026-09-02; the
        # rule is measured on his own snaps in homectl/snaps.py.
        #
        # Not gated on something_is_playing(). It was, for one evening: a snap
        # in a film is as good as one from the bed. But Spotify at volume 12
        # made the room "playing" 280 times that day, and he snapped over it
        # for two minutes with no line in this log before the music paused
        # and the very next pair woke him. The rule already scales with the
        # room (a snap must stand 8x above the last second's own peaks), so
        # quiet music costs him nothing and a loud film refuses on its own.
        # And whatever refuses a pair says so: a silent no is the one failure
        # this room has never forgiven.
        snapped = False
        if self.snaps.feed(chunk):
            held = snapguard.GUARD.muted_for()
            if not snap_wake_enabled():
                log(f"two snaps at {dbfs(level)}, ignored: the snap wake is "
                    "off in settings")
            elif held:
                # Not the sound. The last few snap wakes opened a session and
                # got no words out of it, so something in the room is
                # clicking. Say when they come back; a silent no reads as a
                # broken ear. homectl/snapguard.py holds the reasoning.
                log(f"two snaps at {dbfs(level)}, ignored: nothing was said "
                    f"after the last few; snaps are back in {held / 60:.0f} "
                    "min. Say his name.")
            else:
                log(f"wake by two snaps at {dbfs(level)} over a "
                    f"{dbfs(self.noise)} room")
                snapped, score = True, 1.0
                snapguard.GUARD.woke()

        # A loud room says so, with the best score it produced. Without this a
        # miss under NEAR_MISS leaves no trace at all, so "he cannot hear me
        # over the TV" and "he never heard me speak" look identical in the
        # log. The level and the floor together are the signal-to-noise.
        self.frames += 1
        self.best_score = max(self.best_score, score)
        self.loudest = max(self.loudest, level)

        # Was that a voice? Asked here, after the room line has already
        # recorded what the word model really thought, and after the snap
        # rule has had its say, because a snap is a sound with no voice in it
        # by design and this may never touch it.
        #
        # **Demoted, not deleted.** A refused wake is set just under the bar
        # instead of to zero, which drops it into the near-miss branch below,
        # where Parakeet transcribes the last 1.6 s and the literal word
        # wakes him anyway. So the worst this gate can cost Chris is 0.06 s
        # of local speech-to-text, and it can never cost him his name. What
        # it removes is the instant wake on a sound no throat made: the
        # session that opens, mutes the room for thirty seconds and comes
        # back with nought turns.
        if (not snapped and score >= wake_threshold()
                and not self.voice_backs(score)):
            score = min(score, wake_threshold() - 0.01)

        now = time.time()
        if self.last_room == 0.0:
            self.last_room = now
        elif now - self.last_room > ROOM_LOG_S:
            # Digital silence is not a quiet room, and it is the one thing
            # this log never said. A room reports itself only when it is
            # LOUD, so a microphone delivering nothing but zeros produced no
            # line at all, which reads exactly like a house asleep. It has
            # cost hours twice: once when voice processing zeroed the input,
            # and once when Chris shut the laptop lid, because an Apple
            # Silicon Mac disconnects its built-in microphone in clamshell
            # and hands every app perfect zeros.
            #
            # Exactly zero, not "quiet". A real room always has a floor.
            if self.loudest == 0.0:
                self.dead_since = self.dead_since or now
                if now - self.dead_since > DEAD_MIC_S and not self.said_dead:
                    self.said_dead = True
                    log(f"the microphone is sending pure silence "
                        f"({self.frames} frames, not one sample above zero). "
                        "Nothing can wake him. Check the input device: a "
                        "closed lid disconnects the built-in one.")
                    # And do something about it. Saying it was never enough:
                    # nobody reads this file while the room is quiet, which
                    # is exactly when it matters.
                    # Only the client that IS the room's microphone, and
                    # only if it is the app on this machine. A viewer or a
                    # test harness feeding zeros is not a broken room, and
                    # restarting the stage would take the screen away from
                    # Chris to fix something that was never wrong.
                    if self.local and self.role == "ears":
                        asyncio.get_running_loop().run_in_executor(
                            None, revive_the_appliance,
                            "the microphone was sending pure silence")
            else:
                if self.said_dead:
                    log("the microphone is back")
                # Real sound clears the strike count, so the next episode
                # gets a restart straight away instead of inheriting the
                # give-up from an old one.
                sound_came_back()
                self.dead_since, self.said_dead = 0.0, False
            if self.loudest > ROOM_LOUD:
                # The near-miss floor is in here because it MOVES now. Without
                # it the line says a score of 0.05 missed and never says what
                # it missed against, which is the whole question when Chris
                # says he cannot be heard over the television.
                log(f"room: loudest {dbfs(self.loudest)}, floor "
                    f"{dbfs(self.noise)}, best wake {self.best_score:.2f} "
                    f"(fires at {wake_threshold():.2f}, "
                    f"asks at {self.near_miss_slide():.2f})")
            # Republish here too. The file used to be written only when a
            # client joined or left, so the frame count it carried was always
            # the value at join time, which is zero. A frozen counter is worse
            # than no counter: it reads as "connected and sending nothing".
            _publish_clients()
            # Liveness decays with no event to hang off, so the arbitration has
            # to be reconsidered on a clock. Without this a client that went
            # silent keeps the microphone until it disconnects, which is the
            # exact failure this was written for.
            asyncio.create_task(_reassign())
            self.last_room, self.best_score, self.loudest = now, 0.0, 0.0

        dismissed = time.time() < self.sleep_until
        fast_home = False
        heard = ""
        if dismissed and score < wake_threshold():
            # He said "exit". The transcript second opinion is deliberately
            # generous, and the sentence right after a dismissal is almost
            # always the conversation he turned back to. Only a clean wake.
            return
        floor = self.near_miss_floor(level)
        if score < wake_threshold() and score >= floor:
            # The model was unsure. Rather than drop it silently (which felt
            # like "he ignored me"), ask Parakeet what the room actually said:
            # warm STT costs ~0.06 s and only the literal word wakes him, so
            # this catches misses without inviting false ones.
            now = time.time()
            since = now - self.last_check
            due = since > NEAR_MISS_COOLDOWN_S
            better = score > self.last_check_score + NEAR_MISS_BETTER_BY
            if (since > NEAR_MISS_MIN_GAP_S and (due or better)
                    and BRAIN.ready()):
                self.last_check = now
                # Recorded either way, so the next louder thing still
                # preempts, and a lapsed cooldown resets the bar on its own.
                self.last_check_score = score
                heard = ""
                try:
                    heard = (await BRAIN.transcribe(self.recent)).lower()
                except Exception:
                    pass
                if is_go_home_command(heard):
                    # A wake-model near miss plus an explicit command is
                    # enough evidence to act. This preserves one-breath
                    # commands even when STT mangles "Jarvis" itself.
                    log(f"wake command by transcript ({score:.2f}): {heard!r}")
                    fast_home = True
                    score = 1.0
                elif heard_the_name(heard):
                    log(f"wake by transcript ({score:.2f}): {heard!r}")
                    # If he said the name AND a command in one breath, the
                    # command is already in this window; hand it straight on
                    # rather than making him repeat it.
                    score = 1.0
                elif heard.strip():
                    log(f"near miss ({score:.2f}) at {dbfs(level)} over a "
                        f"{dbfs(self.noise)} room: {heard!r}")
                else:
                    # Say this too. An empty transcript left no line at all,
                    # so a room too loud to transcribe and a room with nobody
                    # in it read identically, which is the same blindness the
                    # near-miss log was added to fix one branch above.
                    log(f"near miss ({score:.2f}) at {dbfs(level)} over a "
                        f"{dbfs(self.noise)} room: nothing transcribable")
        if score >= wake_threshold():
            self.wake_started = time.monotonic()
            log(f"wake ({score:.2f}) at {dbfs(level)} over a "
                f"{dbfs(self.noise)} room")
            BRAIN.wake.reset()
            self.sleep_until = 0.0
            # Keep the audio that fired it. This is the training set for the
            # custom verifier, which is the only real cure for a room that
            # wakes on the television. Free: 1.5 s is 48 KB and it is capped.
            #
            # Not from the harness. Every e2e run woke him with a synthesised
            # voice, and each one landed in the pile of clips labelled "this
            # is Chris". A training set is only worth what its labels are.
            # Nor from a snap: the pile is "Chris saying the name", and two
            # snaps are neither Chris's voice nor the name.
            if (not snapped and not (self.device or {}).get("id", "")
                    .startswith(self.TEST_DEVICE)):
                asyncio.get_running_loop().run_in_executor(
                    None, voices.save_clip, self.recent.copy(), "wake")
            await self.send(state="wake")
            # The chime, on the frame that woke him. It used to come from the
            # live session's first transcript, which needs the socket open
            # AND Gemini to transcribe: Chris timed it at three to four
            # seconds behind the circle, which is long enough to read as "he
            # did not hear me". Locally it is a millisecond of sine into a
            # stream that is already open, and it costs no network at all.
            if self.in_room:
                asyncio.get_running_loop().run_in_executor(None, _earcon)
            else:
                await self.send_self(jarvis="earcon", tone="heard")
            if fast_home and lights_only():
                log(f"lights only: not going home for {heard!r}")
                fast_home = False
            if fast_home:
                await asyncio.get_running_loop().run_in_executor(
                    None, _fast_dispatch, heard)
                self.pre_roll = np.empty(0, dtype=np.int16)
                self.recent = np.empty(0, dtype=np.int16)
                await self.send(state="idle")
                return
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, DUCK.duck)
            # Not awaited, and not inside run_live: the screen has to come
            # back whether or not this wake becomes a live conversation. The
            # ADB wake takes seconds; the conversation must not wait on it.
            # Lights only: the TV is left as it is.
            if not lights_only():
                loop.run_in_executor(None, _pop_os)
            # Lights only: always the local path, never a live session.
            if lights_only() or (live_enabled() and BRAIN.ready()
                    and config.ENV.get("EARS_LOCAL_FIRST", "0") == "1"):
                self.local_first = True
                self.woke_by_snap = snapped
                seed = self.recent.copy()
                await self.begin_capture(prompted=False)
                self.utter = [seed]
                self.utter_s = len(seed) / RATE
                return
            if live_enabled():
                # Take the words NOW, on the frame that fired. run_live is a
                # task and it awaits the music and the video before the
                # session exists; whatever the room says in that gap lands
                # in the "waking" branch above and joins this buffer.
                self.handoff = self.recent.copy()
                self.handoff_is_request = bool(heard and not is_only_the_name(heard))
                self.recent = np.empty(0, dtype=np.int16)
                self.pre_roll = np.empty(0, dtype=np.int16)
                self.state = "waking"
                self.woke_by_snap = snapped
                loop.create_task(self.run_live())
                return
            await self.begin_capture(prompted=False)

    # ------------------------------------------------ live conversation mode

    async def _pump_to_phone(self) -> None:
        """Jarvis's voice, sent back down the microphone's own socket.

        Ordering matters and ws.send is a coroutine, so audio goes through a
        queue drained here rather than a task per chunk, which would interleave.
        """
        sent = 0
        while True:
            pcm = await self.live_out.get()
            try:
                await self.ws.send(pcm)
            except Exception:
                if sent:
                    log(f"his voice stopped reaching {self.device['name']} "
                        f"after {sent} chunks")
                return
            sent += 1
            if sent == 1:
                # Said once per session. Silence on this path looks exactly
                # like a broken microphone from the room: he hears, he
                # answers, and nothing comes out.
                log(f"his voice is going to {self.device['name']}")

    def _live_event(self, kind: str, text: str):
        mark_listening(20)
        loop = asyncio.get_running_loop()
        if kind == "open" and self.wake_started:
            log(f"voice timing: wake_to_live_ms={int((time.monotonic() - self.wake_started) * 1000)}")
        if kind == "heard":
            loop.create_task(self.send(state="live", heard=text))
            # Whoever just spoke to him, learn them. This is the same store
            # the room listener writes, so a voice enrolled while Chris and a
            # friend talked is recognised the moment it addresses Jarvis.
            pcm, self.live_recent = self.live_recent, np.zeros(0, np.int16)
            if len(pcm):
                # Hand the classifier future to the live session. A purchase
                # yes must be bound to this utterance's PCM, not to ambient
                # presence left over from a prior speaker.
                return loop.run_in_executor(None, self._heard_voice, pcm, text)
        elif kind == "earcon":
            # Not audio on the wire: a word, so the appliance makes the tone
            # itself. Streaming 200 ms of PCM ahead of the answer would race
            # the answer's own audio down the same queue.
            loop.create_task(self.send_self(jarvis="earcon", tone=text))
        elif kind == "said":
            loop.create_task(self.send(state="live", text=text))
        elif kind == "tool":
            log(f"live tool: {text}")

    async def _handoff_carries_a_request(self, pcm: np.ndarray) -> bool:
        """True when the wake breath holds a request and not just his name.

        Chris, 2026-09-02: "after the confirmation sound, he starts talking
        immediately. I would rather him not talk. I would rather the
        confirmation sound play and then I get to say whatever I want."

        Both halves have to keep working. A one-breath "hey Jarvis, lights
        off" must not make him repeat himself, so the breath is handed to the
        model; a bare "hey Jarvis" handed over the same way made the model
        answer the name, which is how saying hello started a monologue. The
        wake model cannot tell those apart. Parakeet can, in about 0.1 s,
        and the chime has already gone out by the time this runs.

        Anything unreadable counts as a request, because that is the old
        behaviour and the safe end of the decision: a model given the breath
        answers the room, and a model given nothing waits, which is only
        right when it really was just the name.
        """
        if not BRAIN.ready():
            return True
        try:
            heard = await BRAIN.transcribe(pcm)
        except Exception as e:
            log(f"could not read the wake breath ({e}); handing it over")
            return True
        if not heard.strip():
            return True
        if is_only_the_name(heard):
            log(f"his name and nothing else ({heard!r}); the floor is his")
            return False
        log(f"one breath ({heard!r}); handing it to the session")
        return True

    async def run_live(self) -> None:
        """One spoken conversation, start to finish."""
        from homectl import live as live_mod

        if not claim_live(self):
            log("a conversation is already open; ignoring this wake")
            self.handoff = np.zeros(0, dtype=np.int16)
            self.handoff_is_request = False
            if self.state == "waking":
                self.state = "idle"
            return

        loop = asyncio.get_running_loop()
        resume_music = False
        resume_video = False
        context_future = loop.run_in_executor(
            None, lambda: live_mod.persona_context(fresh_today=False))
        startup = time.monotonic()
        if live_mod.PAUSE_MUSIC:
            # Ducked music still reaches the microphone as continuous audio,
            # and the model reads that as Chris never stopping talking. The
            # TV video gets the same treatment for the same reason.
            paused = await asyncio.gather(
                loop.run_in_executor(None, _pause_music),
                loop.run_in_executor(None, _pause_video), return_exceptions=True)
            resume_music, resume_video = (r is True for r in paused)
        media_done = time.monotonic()
        # Whatever the pause did, the room starts this session unguarded: a
        # stale True from a previous conversation would make Jarvis look deaf.
        _MEDIA.update({"playing": False, "at": time.time()})
        # not awaited: the conversation opens now, the screen catches up
        loop.run_in_executor(None, _pop_os)
        pump = None
        try:
            context = await context_future
        except Exception:
            context = ""
        context_done = time.monotonic()

        # LIVE_VOICE_ROUTE says where the ROOM's voice goes. It is not a
        # global answer, and treating it as one is why a question asked at the
        # laptop was answered out loud in an empty bedroom. A device in
        # someone's hand gets its answer back on its own socket, which is the
        # same rule the transcribe-and-ask path already follows.
        self.live_to_room = LIVE_TV and self.in_room
        if self.live_to_room:
            # The voice rides the ElevenLabs pipeline to the TV inside the
            # session itself; nothing streams back to the phone.
            session = live_mod.LiveSession(on_event=self._live_event,
                                           extra_context=context, route="tv",
                                           acked=True)
        else:
            self.live_out = asyncio.Queue(maxsize=512)

            def on_audio(pcm: bytes) -> None:
                try:
                    self.live_out.put_nowait(pcm)
                except asyncio.QueueFull:
                    pass      # the phone is behind; stale audio is worthless

            def on_flush() -> None:
                # Barge-in: drop what we have not sent, and tell the phone to
                # drop what it has buffered but not yet played.
                while True:
                    try:
                        self.live_out.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                loop.create_task(self.send_self(jarvis="flush"))

            sink = live_mod.CallbackSink(on_audio, on_flush)
            session = live_mod.LiveSession(sink=sink,
                                           on_event=self._live_event,
                                           extra_context=context, acked=True)
            pump = loop.create_task(self._pump_to_phone())
        self.live = session
        # Hand over what he has ALREADY said.
        #
        # The wake word is spoken and gone by the time the model scores it,
        # and a fresh session starts empty, so "hey jarvis" and nothing else
        # reached the model as pure silence: nought turns, no answer, a dead
        # room. It only ever seemed to work when Chris happened to still be
        # talking as the socket came up. The mid-session path has handed the
        # audio over for months; opening a session never did.
        #
        # `handoff` is the 1.6 s window that fired the wake (the same one the
        # second-opinion transcript reads, so it is proven to hold the name)
        # plus every frame that arrived while this task was awaiting the
        # music and the video. It was `recent` here once, read at this line,
        # and by this line `recent` had slid on by however long those awaits
        # took: the model was handed the room AFTER the command.
        handoff, self.handoff = self.handoff, np.zeros(0, dtype=np.int16)
        known_request, self.handoff_is_request = self.handoff_is_request, False
        if len(handoff) and (known_request or await self._handoff_carries_a_request(handoff)):
            session.feed(handoff.tobytes(), speech=True)
        log(f"voice startup: media_ms={int((media_done-startup)*1000)} "
            f"context_wait_ms={int((context_done-media_done)*1000)} "
            f"handoff_ms={int((time.monotonic()-context_done)*1000)}")
        # Keep a copy of everything handed to the session until it proves it
        # opened. A session that dies at the door swallows the wake breath
        # and the command inside it; the mirror is how the local pipeline
        # answers with the words he already said instead of a dead room.
        self.live_mirror = handoff.copy()
        self.recent = np.empty(0, dtype=np.int16)
        self.pre_roll = np.empty(0, dtype=np.int16)
        self.state = "live"
        mark_listening(20)
        await self.send(state="live")
        if not resume_music:
            loop.run_in_executor(None, DUCK.duck)
        opened_at = time.monotonic()
        failed_early = False
        try:
            await session.run()
        except Exception as e:
            log(f"live session failed: {e}")
            # A session this young never really opened: the cloud or the
            # wifi refused it. The wake word, Parakeet and the fast lanes
            # need nothing remote, so "lights off" must not die with the
            # internet. The fallback below takes the turn; apologising here
            # would talk over its answer.
            failed_early = time.monotonic() - opened_at < LIVE_FALLBACK_S
            if not failed_early:
                try:
                    await loop.run_in_executor(
                        None, lambda: _post("/say", {"text": "My voice just "
                                                     "dropped out.",
                                                     "asked": True}, 30))
                except Exception:
                    pass
        finally:
            self.live = None
            self.live_out = None
            self.live_to_room = False
            mark_listening(0)
            release_live(self)
            if resume_music:
                loop.run_in_executor(None, _resume_music)
            if resume_video:
                loop.run_in_executor(None, _resume_video)
            if pump is not None:
                pump.cancel()
            loop.run_in_executor(None, DUCK.restore)
            BRAIN.wake.reset()
            # Grade the snap that opened this. A snap Chris meant is followed
            # by Chris talking; a snap the room made is followed by nothing,
            # and a run of those is a controller, not a hand.
            if self.woke_by_snap:
                self.woke_by_snap = False
                muted = snapguard.GUARD.settled(
                    bool(getattr(session, "transcript", None)))
                if muted:
                    log(f"{snapguard.DUDS} snap wakes in a row said nothing; "
                        f"ignoring snaps for {muted / 60:.0f} min. His name "
                        "still works.")
            if getattr(session, "ended_by_phrase", False):
                # He said "exit". Nothing but a clean, confident wake word
                # gets him back, and not for a few seconds even then.
                self.sleep_until = time.time() + EXIT_QUIET_S
                self.prompt_until = 0.0
                log("dismissed; staying out until he says the name")
            # The screen goes home however the conversation ended: the phrase,
            # the silence clock, the ceiling, or a dropped socket. All four
            # leave the same circle on the television. _go_home refuses to
            # touch a page Chris asked to see.
            loop.run_in_executor(None, _go_home,
                                 "exit" if getattr(session, "ended_by_phrase",
                                                   False) else "silence")
            self.state = "idle"
            await self.send(state="idle")
        if failed_early and not standby.is_off():
            await self._answer_locally()

    async def _answer_locally(self) -> None:
        """The turn a dead live session dropped, taken by the local pipeline.

        Everything here runs in the room: Parakeet transcribes the mirror,
        /ask routes it (the fast lanes need no internet at all), and the
        answer comes out the usual way. If the mirror holds nothing but the
        wake breath, the mic opens instead, so the worst case is "Yes?" and a
        hot microphone rather than silence.
        """
        buf = self.live_mirror
        self.live_mirror = np.zeros(0, dtype=np.int16)
        log("live failed at the door; taking the turn locally")
        if len(buf):
            self.state = "capturing"
            self.prompted = True
            self.utter = [buf]
            self.utter_s = len(buf) / RATE
            self.silence_s = 0.0
            await self.send(state="capturing")
            await self.finish_utterance()
        else:
            await self.begin_capture(prompted=True)

    def _heard_voice(self, pcm: np.ndarray, text: str) -> dict:
        if (self.device or {}).get("id", "").startswith(self.TEST_DEVICE):
            return {"speaker": "", "test": True}
        try:
            who = voices.observe(pcm, text)
            if who.get("new"):
                log(f"a voice I have not heard before ({who['speaker']})")
            return who
        except Exception as e:
            log(f"voice fingerprint failed: {e}")
            return {"speaker": "", "error": type(e).__name__}

    async def begin_capture(self, prompted: bool) -> None:
        self.state = "capturing"
        self.prompted = prompted
        self.utter = [self.pre_roll.copy()] if prompted else []
        self.silence_s = 0.0
        self.utter_s = 0.0
        self.prompt_until = 0.0
        await self.send(state="capturing")

    async def capture(self, chunk: np.ndarray) -> None:
        self.utter.append(chunk)
        dur = CHUNK / RATE
        self.utter_s += dur
        quiet = self.rms(chunk) < max(2.5 * self.noise, 0.006)
        self.silence_s = self.silence_s + dur if quiet else 0.0

        if self.utter_s >= MAX_UTTER_S or (
                self.silence_s >= SILENCE_END_S and self.utter_s > self.silence_s):
            await self.finish_utterance()

    async def finish_utterance(self) -> None:
        pcm = np.concatenate(self.utter)
        self.utter = []
        voiced_s = self.utter_s - self.silence_s
        self.state = "thinking"

        if voiced_s < MIN_UTTER_S:
            # A bare "hey jarvis": answer, then listen again without the wake word.
            # Lights only: no "Yes?", the window opens in silence.
            await self.send(state="answer", text="" if lights_only() else "Yes?")
            if lights_only():
                pass
            elif self.in_room:
                await asyncio.get_running_loop().run_in_executor(
                    None, lambda: _post("/say", {"text": "Yes?", "asked": True}, 30))
            else:
                await self.send_self(say="Yes?")
            self.last_answer_at = time.time()
            self.prompt_until = max(time.time(),
                                    speaking_until()) + PROMPT_WINDOW_S
            self.state = "idle"
            await self.send(state="idle", listening="prompted")
            return

        loop = asyncio.get_running_loop()
        await self.send(state="thinking")
        if not BRAIN.ready():
            # Woken in the first seconds after a restart, before Parakeet
            # finished loading. Say so out loud rather than dying on a model
            # that is not there yet: he heard his name, which is the promise.
            log("woken before speech-to-text was ready; asking for a repeat")
            line = "Still warming up, give me a second."
            loop.run_in_executor(None, DUCK.restore)
            if self.in_room:
                loop.run_in_executor(None, lambda: _post("/say", {"text": line, "asked": True}, 10))
            else:
                await self.send_self(say=line)
            self.state = "idle"
            await self.send(state="idle", heard="", text=line)
            return
        stt_started = time.perf_counter()
        try:
            text = await BRAIN.transcribe(pcm)
        except Exception as exc:
            log(f"transcription failed: {type(exc).__name__}")
            if self.local_first and live_enabled() and not lights_only():
                self.local_first = False
                self.handoff = pcm.copy()
                self.state = "waking"
                loop.create_task(self.run_live())
                return
            self.state = "idle"
            self.prompt_until = time.time() + PROMPT_WINDOW_S
            await self.send(state="idle", listening="prompted")
            return
        stt_s = time.perf_counter() - stt_started
        log(f"heard in {stt_s:.3f}s: {text!r}")
        # The live-fallback mirror still opens with "hey jarvis", and the
        # fast lanes fullmatch the bare command, so the name comes off here.
        text = strip_wake_prefix(text)
        await self.send(state="thinking", heard=text)
        if lights_only():
            await self._lights_only(text)
            return
        if not text or len(text) < 2:
            loop.run_in_executor(None, DUCK.restore)
            self.state = "idle"
            if self.local_first:
                self.prompt_until = time.time() + PROMPT_WINDOW_S
                await self.send(state="answer", text="Yes?")
                if self.in_room:
                    await loop.run_in_executor(None, lambda: _post("/say", {"text": "Yes?", "asked": True}, 30))
                else:
                    await self.send_self(say="Yes?")
                self.prompt_until = max(time.time(), speaking_until()) + PROMPT_WINDOW_S
            await self.send(state="idle", listening="prompted" if self.local_first else None)
            return

        norm = text.lower().strip(" .,!?")
        # Learn the voice that just spoke to him, and note it against the
        # transcript. The fingerprint is local and costs a few milliseconds.
        loop.run_in_executor(None, self._heard_voice, pcm, text)
        if norm in DISMISS_WORDS or (self.prompted and norm in END_WORDS):
            # Conversation over; end it like a person would: quietly. And
            # stay out: the follow-up window closes and the generous
            # transcript wake is off until he says the name properly.
            log(f"dismissed by {text!r}")
            self.prompt_until = 0.0
            self.sleep_until = time.time() + EXIT_QUIET_S
            loop.run_in_executor(None, _go_home, f"{text!r}")
            try:
                from homectl import speech
                loop.run_in_executor(None, speech.stop_playback)
            except Exception:
                pass
            loop.run_in_executor(None, DUCK.restore)
            self.state = "idle"
            await self.send(state="idle", listening=None)
            return
        if (self.prompted and len(norm.split()) == 1
                and norm not in SHORT_REPLIES):
            # One stray word in an open mic window is almost always room noise.
            log(f"ignoring stray follow-up {text!r}")
            self.prompt_until = time.time() + 3.0
            self.state = "idle"
            await self.send(state="idle", listening="followup")
            return

        try:
            ask_started = time.perf_counter()
            room = self.in_room
            result = None
            if self.local_first and live_enabled() and not lights_only():
                if self.utter_s < MAX_UTTER_S:
                    result = await loop.run_in_executor(
                        None, lambda: _post("/ask/fast", {"text": text, "speak": room}, 30))
                if not result or not result.get("matched"):
                    self.local_first = False
                    self.handoff = pcm.copy()
                    self.handoff_is_request = True
                    self.state = "waking"
                    loop.create_task(self.run_live())
                    return
            if result is None:
                result = await loop.run_in_executor(
                    None, lambda: _post("/ask", {"text": text, "speak": room}, 120))
            log(f"answer returned in {time.perf_counter() - ask_started:.3f}s "
                f"via {result.get('source', 'unknown')}"
                + (f" ({result['spent']})" if result.get("spent") else ""))
            answer = result.get("answer", "")
        except Exception as e:
            log(f"ask failed: {e}")
            answer = "Something went wrong reaching my brain."
            if self.in_room:
                try:
                    await loop.run_in_executor(
                        None, lambda: _post("/say", {"text": answer, "asked": True}, 30))
                except Exception:
                    pass
        await self.send(state="answer", heard=text, text=answer)
        if not self.in_room and answer:
            # Only to the device that asked. The others get the text on screen
            # and stay quiet, or one question answers itself in three rooms.
            await self.send_self(say=answer)
        # Conversation mode: keep the mic hot so Chris can reply without the
        # wake word. The duck holds until the window expires (the expiry branch
        # in on_chunk restores it), and the speaking flag keeps us deaf until
        # Jarvis's own voice has left the room.
        BRAIN.wake.reset()
        self.last_answer_at = time.time()
        window = followup_s()
        if window > 0:
            self.prompt_until = max(time.time(), speaking_until()) + window
        self.state = "idle"
        await self.send(state="idle",
                        listening="followup" if window > 0 else None)


async def handle(ws) -> None:
    peer = getattr(ws, "remote_address", ("?",))[0]
    session = Session(ws)
    log(f"client connected: {peer}"
        + ("" if session.authed else " (remote; a token is needed)"))
    if session.authed:
        _SESSIONS.append(session)
        # A local page that never says hello (an old cached build) is trusted
        # with the microphone only while nothing else claims it. _reassign
        # gives it the server-side audio gate and deliberately sends it no
        # role, because telling a designated phone it is a viewer would stop
        # its microphone before its own hello is answered.
        await _reassign()
    await session.send_self(state="idle", hello="jarvis-ears")
    try:
        async for msg in ws:
            if isinstance(msg, bytes):
                if not session.authed:
                    continue      # a stranger's audio is dropped on the floor
                await session.feed(msg)
                continue
            try:
                payload = json.loads(msg)
            except Exception:
                continue
            if isinstance(payload, dict) and isinstance(
                    payload.get("hello"), dict):
                if not session.authed:
                    if admit_remote(payload["hello"].get("token")):
                        session.authed = True
                        _SESSIONS.append(session)
                        log(f"{peer} presented the room token; admitted")
                    else:
                        # Say why on the socket, so a phone with a stale
                        # cached page shows a reason instead of going quiet.
                        log(f"refused {peer}: wrong or missing token")
                        await session.send_self(
                            state="off", error="token required; reload the "
                            "page from the server")
                        await ws.close(code=4401, reason="token required")
                        break
                await session.hello(payload["hello"])
            elif isinstance(payload, dict) and payload.get("mic") in (
                    "take", "release"):
                if session.authed:
                    await session.set_borrowing(payload["mic"] == "take")
            elif isinstance(payload, dict) and isinstance(
                    payload.get("stt"), str):
                if session.authed:
                    await session.transcribe_clip(payload["stt"])
    except websockets.ConnectionClosed:
        pass
    finally:
        was_ears = session.role == "ears"
        if session in _SESSIONS:
            _SESSIONS.remove(session)
        # A conversation belongs to the socket that opened it. Without this the
        # session outlived the client by up to half a minute, holding the live
        # lock, and every wake word in that window was answered with "a
        # conversation is already open; ignoring this wake" and nothing else.
        # Chris closing the stage mid-sentence and saying his name again is
        # exactly that: ignored, with no way to tell why.
        if session.live is not None:
            log("client left mid-conversation; closing its session")
            try:
                session.live.close()
            except Exception as e:
                log(f"closing the orphaned session failed: {e}")
            session.live = None
            session.live_to_room = False
            release_live(session)
            mark_listening(0)
        # The microphone goes home here. A borrower that closed the app, went
        # to another one, or locked the phone reaches this line, which is what
        # makes the loan temporary without anyone handing it back.
        await _reassign()
        if was_ears:
            asyncio.get_running_loop().run_in_executor(None, DUCK.restore)
        log(f"client gone: {peer}")


def _restore_leftover_duck() -> None:
    """A restart mid-interaction used to strand Spotify at duck volume while
    the HomePod showed max (that bug shipped once). Undo any leftover duck."""
    if not DUCK_STATE.exists():
        return
    try:
        prev, low = (int(x) for x in DUCK_STATE.read_text().split())
        DUCK.prev, DUCK.low = prev, low
        DUCK.restore()
    except Exception as e:
        log(f"leftover duck cleanup failed: {e}")
        DUCK_STATE.unlink(missing_ok=True)


# --- the local microphone: the ear on the Mini itself ------------------------
# EARS_MIC=local captures from a USB mic (the Logitech StreamCam) instead of
# the phone, which deletes the whole fragile layer: no browser page to keep
# open, no wake lock, no WebSocket hop. The phone pages keep working as
# viewers, and they inherit the microphone back automatically if the local
# ear goes silent, so a yanked USB cable degrades to yesterday's setup rather
# than to a deaf room.

EARS_MIC = config.ENV.get("EARS_MIC", "").strip().lower()
EARS_MIC_NAME = config.ENV.get("EARS_MIC_NAME", "streamcam").strip().lower()
MICS_FILE = config.APP_DIR / "var" / "mics.json"


def _wanted_mic() -> str:
    """The chosen input, by loose name. The page writes `mic_name` into the
    shared state through POST /mic; the .env name is only the default for a
    machine where nothing was ever chosen."""
    try:
        chosen = str(config.read_state().get("mic_name") or "").strip().lower()
    except Exception:
        chosen = ""
    return chosen or EARS_MIC_NAME


def _publish_mics(sd, active: str | None) -> None:
    """Write the inputs this process can see, for the server to serve.

    PortAudio's device list is a snapshot from when it loaded. Re-scanning
    means re-initialising PortAudio, which deafens this shared process, so a
    microphone plugged in later needs an ears restart to appear here."""
    try:
        rows = [d["name"] for d in sd.query_devices()
                if d["max_input_channels"] > 0]
        MICS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = MICS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": time.time(), "devices": rows,
                                   "active": active,
                                   "wanted": _wanted_mic()}))
        tmp.replace(MICS_FILE)
    except Exception as e:
        log(f"local mic: could not publish the device list: {e}")


class LocalSession(Session):
    """A Session whose audio comes from CoreAudio rather than a phone.

    ws is None: send_self() already swallows every send failure, and
    broadcast() still reaches the real phones, so state keeps flowing to
    anything watching."""

    def __init__(self) -> None:
        super().__init__(ws=None)
        self.device = {"id": "local-mic", "name": f"Mini mic ({EARS_MIC_NAME})"}
        self.role = "pending"     # earned on first sound, not assumed
        self.ready = False        # macOS answers a denied mic with silence
        self.authed = True        # it IS the machine; there is no peer to vet


def _pick_input(want: str):
    import sounddevice as sd
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and want in d["name"].lower():
            return i, d["name"]
    return None, None


MIC_POLL_S = 5.0              # how often the drain loop looks up from the queue
MIC_STALL_S = 20.0            # no frames for this long means the ear is gone


async def _hand_back(session) -> None:
    """Lend the microphone to a phone, because the local ear went silent.

    capture_thread reopens forever now, so this only covers the case it
    cannot fix: the StreamCam unplugged, or macOS refusing it. The camera
    stays the dedicated microphone and the first frame it produces takes the
    role straight back.

    A phone already connected is sitting there as a viewer, and hello() only
    runs on connect, so nothing else in this daemon can promote it. Without
    this the room simply stayed deaf with a working phone in it.

    Dropping `ready` is the whole move. microle then reads the room with the
    local ear out of the running, and the microphone falls to whoever should
    have it next, which is the same rule every other path here uses."""
    session.ready = False
    await _reassign()
    ears = next((s for s in _SESSIONS if s.role == "ears"), None)
    if ears is None or not ears.device:
        log("local mic: silent, and no phone is connected to take over")
    else:
        log(f"local mic: silent; {ears.device['name']} has the microphone")


def _capture_pass(sd, on_frame) -> None:
    """One open-capture-close of the room's own microphone.

    Returns when the stream should be reopened: the device was swapped, the
    room microphone was switched off, or PortAudio stopped it. Raising is a
    reopen too; the caller catches everything.
    """
    stream = None
    try:
        if not room_mic_enabled():
            # The switch is off, so nothing is opened. The microphone is
            # genuinely shut rather than open-and-ignored, which is the only
            # version of this switch worth having in a bedroom. The drain
            # loop has already given the room away.
            _publish_mics(sd, None)
            time.sleep(2)
            return
        want = _wanted_mic()
        idx, name = _pick_input(want)
        _publish_mics(sd, name)
        if idx is None:
            log(f"local mic: no input matching {want!r}; "
                "phone keeps the microphone. Retrying in 30s.")
            time.sleep(30)
            return
        # 16 kHz straight from CoreAudio: its converter is anti-aliased,
        # which the phone page's JS resampler was not.
        stream = sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16",
            blocksize=CHUNK, device=idx,
            callback=lambda indata, *a: on_frame(bytes(indata)))
        stream.start()
        log(f"local mic: capturing from {name}")
        while stream.active:
            time.sleep(2)
            if not room_mic_enabled():
                log("local mic: the room microphone was switched off; "
                    "closing it")
                break
            if _wanted_mic() != want:
                log("local mic: a different microphone was chosen; reopening")
                break
        else:
            log("local mic: stream stopped; reopening")
        time.sleep(1)              # never spin on a device that will not hold
    finally:
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass


async def local_mic() -> None:
    """Drain frames the capture thread produces and feed the session.

    Everything that can block lives on the thread, never here. This function
    once did `import sounddevice` inline, and that import stalled inside the
    macOS permission machinery with the event loop held: the websocket server
    never bound, so a hung PERMISSION PROMPT took the phones down with it.
    The ear must degrade to yesterday's setup, not to a deaf room."""
    loop = asyncio.get_running_loop()
    q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
    session = LocalSession()
    _SESSIONS.append(session)
    _publish_clients()

    def capture_thread() -> None:
        log("local mic: thread up; loading CoreAudio")
        try:
            import sounddevice as sd    # may block on the TCC prompt: fine here
        except Exception as e:
            log(f"local mic: sounddevice unavailable ({e}); thread exiting")
            return
        # Nothing below may end this loop. The StreamCam is the room's ears,
        # and a thread that exits leaves it deaf until the daemon is
        # restarted. That is exactly what happened: PortAudio raised
        # `Invalid stream pointer` out of `stream.active` when something else
        # in this process re-initialised it, the exception escaped, and the
        # mic stayed dead. Every step is inside _capture_pass now, and the
        # only way out of it is a reopen.
        def offer(data: bytes) -> None:
            loop.call_soon_threadsafe(_offer, data)

        while True:
            try:
                _capture_pass(sd, offer)
            except Exception as e:
                log(f"local mic: capture failed ({type(e).__name__}: {e}); "
                    "reopening in 3s")
                time.sleep(3)

    def _offer(data: bytes) -> None:
        try:
            q.put_nowait(data)
        except asyncio.QueueFull:
            pass

    threading.Thread(target=capture_thread, daemon=True,
                     name="local-mic").start()

    await _drain(q, session)


async def _drain(q, session) -> None:
    """Feed the session whatever the capture thread produces."""
    heard_sound = False
    silent_since = time.time()
    last_frame = time.time()
    while True:
        try:
            while True:
                if not room_mic_enabled():
                    # Give the room away the moment the switch moves, rather
                    # than waiting for the stall clock: `ready` False is how
                    # every other path here takes the local ear out of the
                    # running, and microle then hands the microphone to a
                    # phone, or to nobody, which is what off means.
                    if session.ready:
                        session.ready = False
                        heard_sound = False
                        await _reassign()
                        log("local mic: the room microphone is off; nothing "
                            "in this room is being listened to")
                    # Throw away whatever the capture thread queued on its way
                    # out. Five seconds of the room survives in here, and
                    # feeding it when the switch comes back would score a wake
                    # word that was spoken while he was switched off.
                    while not q.empty():
                        q.get_nowait()
                    last_frame = silent_since = time.time()
                    await asyncio.sleep(1.0)
                    continue
                try:
                    data = await asyncio.wait_for(q.get(), timeout=MIC_POLL_S)
                except asyncio.TimeoutError:
                    # No frames at all. capture_thread is already reopening;
                    # this only decides when to stop claiming the Mini can
                    # still hear, so a phone in the room takes over instead
                    # of everyone waiting on an ear that is not coming back.
                    if (session.role == "ears"
                            and time.time() - last_frame > MIC_STALL_S):
                        await _hand_back(session)
                        heard_sound = False
                    continue
                last_frame = time.time()
                if not heard_sound:
                    # macOS answers a denied microphone with perfect silence,
                    # not an error. Do not take the ears role until real sound
                    # proves the permission is granted; until then the phone
                    # keeps working exactly as before.
                    if np.abs(np.frombuffer(data, dtype=np.int16)).max() > 0:
                        heard_sound = True
                        session.ready = True
                        await _reassign()
                        log(f"local mic: hearing sound; it is ready, and the "
                            f"room is on {session.role}")
                        silent_since = time.time()
                    elif time.time() - silent_since > 20:
                        silent_since = time.time()
                        log("local mic: SILENT. If this persists, macOS is "
                            "denying the microphone: System Settings > "
                            "Privacy & Security > Microphone > Jarvis Agent.")
                if session.role == "ears":
                    await session.feed(data)
        except Exception as e:
            # The loop must outlive any single failure: the first version
            # died here on a NameError with the mic already capturing and the
            # phone already demoted, which left the room with no ears at all.
            log(f"local mic: feed loop died ({e}); recovering in 2s")
            heard_sound = False
            session.ready = False
            await _reassign()
            await asyncio.sleep(2)


async def _arbitration_clock() -> None:
    """Reconsider who holds the microphone, whatever the room is doing.

    The other place this happens rides on the audio tick, inside `on_chunk`,
    and that is a deadlock waiting to happen: a holder that sends nothing
    stops the tick that would notice it is sending nothing, so it keeps the
    room's ear forever.

    It happened. The Mini's stage is pinned as the dock and its microphone has
    never been granted. The laptop handed the loan back when its window went
    behind something, the pin took over, and the whole room went deaf with
    every client reading live and healthy. Nothing was going to re-evaluate
    that until somebody disconnected.

    Liveness has to decay on a clock that does not depend on the thing whose
    liveness is in question.
    """
    while True:
        await asyncio.sleep(ARBITRATION_S)
        try:
            await _reassign()
        except Exception as e:
            log(f"arbitration clock: {e}")


async def main() -> None:
    _restore_leftover_duck()
    BRAIN.load()
    asyncio.create_task(_arbitration_clock())
    if EARS_MIC == "local":
        asyncio.create_task(local_mic())
    # 4 MB, not 1: a hold-to-talk clip arrives as one base64 message, and
    # thirty seconds of 16 kHz mono is 1.3 MB of it. Audio frames are 2.5 KB
    # and never came near either number.
    async with websockets.serve(handle, "0.0.0.0", PORT, max_size=2 ** 22):
        log(f"ears listening on :{PORT}")
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
