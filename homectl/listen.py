"""Words from a held button, using the one speech model in the house.

Hold-to-talk on the phone records while the button is down and posts the clip
to server.py. That daemon has no speech model. ears.py keeps Parakeet warm all
day for the wake word's second opinion, so the clip goes there over the ear's
own websocket and comes back as a sentence. A second copy of the model here
would cost hundreds of megabytes and a cold start to answer a question the ear
already answers in a tenth of a second.

This is the path that makes the camera's microphone optional. With the room
microphone off, nothing in the bedroom is listening, and a sentence still gets
to Jarvis because Chris pressed a button and said it.

The audio format is the same everywhere in this repo: 16 kHz, mono, signed
16-bit, little-endian, raw. No container, no codec, nothing to decode.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time

from . import config

RATE = 16000
PORT = int(config.ENV.get("EARS_PORT", "18132"))
URL = f"ws://127.0.0.1:{PORT}"

MAX_S = 30.0          # the ear caps at the same number; this is the polite one
MIN_S = 0.25          # shorter than this is a tapped button, not a sentence
TIMEOUT_S = 30.0      # Parakeet is warm; this covers a cold one still loading


class NotHeard(Exception):
    """The clip did not become words, and the reason is worth saying out loud.

    Every failure here reads as "he ignored me" on the phone, so none of them
    may be silent. The message is written for Chris, not for a log.
    """


def _seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / RATE


async def _ask_the_ear(pcm: bytes, timeout: float) -> str:
    import websockets

    payload = json.dumps({"stt": base64.b64encode(pcm).decode()})
    async with websockets.connect(URL, max_size=2 ** 22,
                                  open_timeout=5) as ws:
        # `listens: false` matters. Without it this socket sits in the
        # microphone arbitration as a phone that has just connected and not
        # yet sent a frame, which is exactly the shape that wins the room
        # during its grace window. The house would go deaf for twelve seconds
        # every time Chris pressed the button.
        await ws.send(json.dumps({"hello": {
            "id": "hold-to-talk", "name": "hold to talk",
            "listens": False, "token": config.ENV.get("HOMECTL_TOKEN", "")}}))
        await ws.send(payload)
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise NotHeard("the transcriber did not answer in time")
            msg = await asyncio.wait_for(ws.recv(), timeout=left)
            if isinstance(msg, bytes):
                continue          # Jarvis's own voice, on its way to a phone
            try:
                data = json.loads(msg)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if data.get("stt_error"):
                raise NotHeard(str(data["stt_error"]))
            if "stt_text" in data:
                return str(data["stt_text"]).strip()


def transcribe(pcm: bytes, timeout: float = TIMEOUT_S) -> str:
    """Turn one recording into a sentence. Raises NotHeard with a reason.

    Synchronous on purpose: it is called from a request thread in server.py,
    which has no event loop of its own.
    """
    if len(pcm) % 2:
        pcm = pcm[:-1]            # a half sample is a truncated upload
    secs = _seconds(pcm)
    if secs < MIN_S:
        raise NotHeard("that was too short to hear; hold the button while "
                       "you talk")
    if secs > MAX_S:
        pcm = pcm[:int(MAX_S * RATE) * 2]
    try:
        return asyncio.run(_ask_the_ear(pcm, timeout))
    except NotHeard:
        raise
    except asyncio.TimeoutError:
        raise NotHeard("the transcriber did not answer in time")
    except OSError as e:
        # The one failure with a fix attached, so say the fix. Everything
        # else here is a model problem; this is a daemon that is not running.
        raise NotHeard(f"the ear is not answering on {PORT}: {e}")
    except Exception as e:
        raise NotHeard(f"transcription failed: {type(e).__name__}: {e}")
