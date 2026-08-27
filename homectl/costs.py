"""What Jarvis costs to run, and what he is on track to cost by month end.

Two meters, read differently. Gemini bills per token, and the Live API reports
its own usage on every turn, so those are counted here as they happen and
priced locally. ElevenLabs bills characters against a monthly plan, and their
API reports the authoritative running total, so that one is asked rather than
counted: a local tally would drift from the number that actually bills.

Rates are the published ones for the model actually in use. They are separated
by modality because the gap is large (audio output costs sixteen times text
input), which is why Jarvis being brief is a cost decision and not only a
matter of taste.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

from . import config

USAGE = config.APP_DIR / "var" / "usage.jsonl"
_LOCK = threading.Lock()

# US dollars per million tokens. Source: ai.google.dev/gemini-api/docs/pricing,
# read 2026-08-27. Override per-rate in .env if Google moves them.
RATES: dict[str, dict[str, float]] = {
    "gemini-3.1-flash-live-preview": {
        "text_in": 0.75, "text_out": 4.50,
        "audio_in": 3.00, "audio_out": 12.00,
    },
}
DEFAULT_MODEL = "gemini-3.1-flash-live-preview"


def _rates(model: str) -> dict[str, float]:
    table = dict(RATES.get(model) or RATES[DEFAULT_MODEL])
    for key in list(table):
        override = config.ENV.get(f"RATE_{key.upper()}")
        if override:
            try:
                table[key] = float(override)
            except ValueError:
                pass
    return table


def _modalities(details) -> dict[str, int]:
    """Turn the SDK's per-modality counts into {audio: n, text: n}."""
    out: dict[str, int] = {}
    for row in details or []:
        name = getattr(row, "modality", None)
        name = getattr(name, "name", name) or "TEXT"
        out[str(name).lower()] = out.get(str(name).lower(), 0) + int(
            getattr(row, "token_count", 0) or 0)
    return out


def record(usage, model: str = DEFAULT_MODEL, session: str = "") -> dict:
    """Log one turn's token usage, as reported by the API itself."""
    if usage is None:
        return {}
    prompt = _modalities(getattr(usage, "prompt_tokens_details", None))
    response = _modalities(getattr(usage, "response_tokens_details", None))
    total = int(getattr(usage, "total_token_count", 0) or 0)
    if not (prompt or response or total):
        return {}
    row = {"t": time.time(), "model": model, "session": session,
           "in": prompt, "out": response, "total": total,
           "cached": int(getattr(usage, "cached_content_token_count", 0) or 0)}
    try:
        USAGE.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, USAGE.open("a") as f:
            f.write(json.dumps(row) + "\n")
    except Exception:
        pass
    return row


def _month_start(now: float) -> float:
    d = datetime.fromtimestamp(now)
    return d.replace(day=1, hour=0, minute=0, second=0,
                     microsecond=0).timestamp()


def _days_in_month(now: float) -> int:
    d = datetime.fromtimestamp(now)
    if d.month == 12:
        nxt = d.replace(year=d.year + 1, month=1, day=1)
    else:
        nxt = d.replace(month=d.month + 1, day=1)
    return (nxt.date() - d.replace(day=1).date()).days


def gemini(now: float | None = None) -> dict:
    """Month-to-date Gemini tokens and dollars, and where that is heading."""
    now = now or time.time()
    since = _month_start(now)
    tokens = {"audio_in": 0, "audio_out": 0, "text_in": 0, "text_out": 0}
    turns = 0
    model = DEFAULT_MODEL
    try:
        lines = USAGE.read_text().splitlines()
    except Exception:
        lines = []
    for raw in lines:
        try:
            row = json.loads(raw)
        except Exception:
            continue
        if row.get("t", 0) < since:
            continue
        turns += 1
        model = row.get("model") or model
        for side, key in (("in", "_in"), ("out", "_out")):
            for modality, n in (row.get(side) or {}).items():
                bucket = ("audio" if "audio" in modality else "text") + key
                tokens[bucket] = tokens.get(bucket, 0) + int(n)

    rates = _rates(model)
    cost = {k: tokens[k] / 1_000_000 * rates[k] for k in tokens}
    spent = sum(cost.values())

    elapsed_days = max((now - since) / 86400, 0.25)
    total_days = _days_in_month(now)
    projected = spent / elapsed_days * total_days
    return {"model": model, "turns": turns, "tokens": tokens,
            "rates_per_million": rates,
            "cost": {k: round(v, 4) for k, v in cost.items()},
            "spent": round(spent, 2), "projected_month": round(projected, 2),
            "days_elapsed": round(elapsed_days, 1), "days_in_month": total_days}


def elevenlabs(now: float | None = None) -> dict:
    """Characters used against the plan, asked of ElevenLabs rather than
    counted here, so the number matches the one that bills."""
    now = now or time.time()
    from . import speech
    data = json.loads(speech._eleven_request("/user/subscription"))
    used = int(data.get("character_count", 0))
    limit = int(data.get("character_limit", 0)) or None
    resets = data.get("next_character_count_reset_unix")
    out = {"tier": data.get("tier"), "used": used, "limit": limit,
           "percent": round(used / limit * 100, 1) if limit else None}
    if resets:
        left_days = max((resets - now) / 86400, 0.01)
        period = 30.0
        elapsed = max(period - left_days, 0.25)
        projected = used / elapsed * period
        out.update(resets_in_days=round(left_days, 1),
                   projected_period=round(projected))
        if limit:
            out["projected_percent"] = round(projected / limit * 100)
            out["will_exceed"] = projected > limit
    return out


def summary(now: float | None = None) -> dict:
    now = now or time.time()
    out: dict = {"at": now, "gemini": gemini(now)}
    try:
        out["elevenlabs"] = elevenlabs(now)
    except Exception as e:
        out["elevenlabs"] = {"error": str(e)[:160]}
    out["projected_month_usd"] = out["gemini"]["projected_month"]
    return out


def render(data: dict | None = None) -> str:
    d = data or summary()
    g = d["gemini"]
    t = g["tokens"]
    lines = [
        f"Gemini ({g['model']})",
        f"  {g['turns']} turns this month, {g['days_elapsed']} of "
        f"{g['days_in_month']} days in",
        f"  audio  in {t['audio_in']:>9,}  out {t['audio_out']:>9,}",
        f"  text   in {t['text_in']:>9,}  out {t['text_out']:>9,}",
        f"  spent ${g['spent']:.2f}   projected ${g['projected_month']:.2f} "
        f"by month end",
    ]
    e = d.get("elevenlabs") or {}
    if e.get("error"):
        lines += ["", f"ElevenLabs: unavailable ({e['error']})"]
    else:
        limit = f"{e['limit']:,}" if e.get("limit") else "?"
        lines += ["", f"ElevenLabs ({e.get('tier')})",
                  f"  {e['used']:,} of {limit} characters"
                  + (f" ({e['percent']}%)" if e.get("percent") else "")]
        if e.get("projected_period") is not None:
            flag = "  OVER PLAN" if e.get("will_exceed") else ""
            lines.append(f"  projected {e['projected_period']:,} by reset in "
                         f"{e['resets_in_days']} days"
                         f" ({e.get('projected_percent')}%){flag}")
    return "\n".join(lines)
