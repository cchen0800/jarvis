"""Jev, the guess. One HTTP call to TypeSafe AI's decision model.

Jev does not write text. It reads a piece of text and answers typed
questions about it: yes or no as a probability, one pick from a list, or a
point on a scale. It answers in about a tenth of a second and costs almost
nothing, which is the only reason it is allowed anywhere near a spoken
sentence. Everything that uses it lives in lanepick.py; this file only knows
the wire.

Rules this file enforces so the callers do not have to:

- No key, no call. `key()` empty means Jev is off and the room works exactly
  as it did before 2026-09-20.
- A short timeout, always. A guess that takes longer than the brain would is
  not a guess. `JEV_TIMEOUT_S` defaults to 1.5 s.
- Every failure is one exception type, `JevError`, so a caller can catch one
  thing and fall through.
- Stdlib only, like the rest of homectl's network code.

Wire format, from docs.typesafe.ai/api (read 2026-09-20):

    POST https://api.typesafe.ai/v1/systemone
    Authorization: Bearer <key>
    {"model": "jev-latest", "state": <text|object|array>,
     "questions": {"id": {"type": "choice", "instructions": "...",
                          "criteria": {"option": "what it means", ...}}}}

    -> {"model": "jev-1.13.0",
        "answers": {"id": {"type": "choice", "choice": "option",
                           "probabilities": {...}, "confidence": 0.81}},
        "usage": {"input_tokens": 210, "output_tokens": 31}}

A "noul" answer is {"type": "noul", "noul": 0.95}; a "score" answer carries
"score", "legend", "probabilities" and "confidence".
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from . import config

API_URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-latest"
DEFAULT_TIMEOUT_S = 1.5

# Patched in tests; the one seam between this file and the network.
_open = urllib.request.urlopen


class JevError(RuntimeError):
    """Anything that stops Jev answering: no key, no network, a bad reply."""


def key() -> str:
    return (config.ENV.get("TYPESAFE_API_KEY")
            or os.environ.get("TYPESAFE_API_KEY", "")).strip()


def model() -> str:
    """`jev-latest` until the log shows which version answers; pin it then,
    because the docs warn that answers drift between versions."""
    return (config.ENV.get("JEV_MODEL") or DEFAULT_MODEL).strip()


def timeout_s() -> float:
    try:
        return float(config.ENV.get("JEV_TIMEOUT_S") or DEFAULT_TIMEOUT_S)
    except ValueError:
        return DEFAULT_TIMEOUT_S


# --- the three question shapes -------------------------------------------

def choice(instructions: str, criteria: dict) -> dict:
    """Pick one option. `criteria` maps each option to what it means, or to
    None when the name says it all. Up to 255 options."""
    return {"type": "choice", "instructions": instructions,
            "criteria": dict(criteria)}


def noul(instructions: str, criteria: dict | None = None) -> dict:
    """Yes or no, as a probability. `criteria` may spell out what true and
    false mean: {"true": "...", "false": "..."}."""
    q: dict = {"type": "noul", "instructions": instructions}
    if criteria:
        q["criteria"] = dict(criteria)
    return q


def score(instructions: str, levels: list[str]) -> dict:
    """A point on an ordered scale of 2 to 10 named levels."""
    return {"type": "score", "instructions": instructions,
            "criteria": list(levels)}


# --- the call --------------------------------------------------------------

def ask(state, questions: dict, timeout: float | None = None) -> dict:
    """One round trip. Returns {"answers", "model", "usage", "ms"}.

    Raises JevError for every way it can fail, and nothing else, so the
    caller's try/except is one line.
    """
    k = key()
    if not k:
        raise JevError("TYPESAFE_API_KEY missing")
    body = json.dumps({"model": model(), "state": state,
                       "questions": questions}).encode("utf-8")
    req = urllib.request.Request(
        API_URL, data=body, method="POST",
        headers={"Authorization": "Bearer " + k,
                 "Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": "jarvis-homectl/1"})
    started = time.perf_counter()
    try:
        with _open(req, timeout=timeout or timeout_s()) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        try:
            detail = e.read()[:200].decode("utf-8", "replace")
        except Exception:
            detail = ""
        raise JevError(f"HTTP {e.code} {detail}".strip()) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        # URLError covers DNS and refused; OSError covers the socket timeout.
        raise JevError(f"unreachable: {e}") from None
    ms = int((time.perf_counter() - started) * 1000)
    try:
        data = json.loads(raw)
    except ValueError:
        raise JevError("reply was not JSON") from None
    answers = data.get("answers") if isinstance(data, dict) else None
    if not isinstance(answers, dict):
        raise JevError("reply carried no answers")
    return {"answers": answers, "model": str(data.get("model") or ""),
            "usage": data.get("usage") or {}, "ms": ms}
