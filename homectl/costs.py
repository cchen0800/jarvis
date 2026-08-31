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


def live_budget(now: float | None = None,
                usage: dict | None = None) -> dict:
    """Whether another metered Live session may open this month.

    Unset preserves today's behavior. Setting the knob to zero deliberately
    disables Live while keeping the local wake/transcribe/ask path available.
    Invalid values fail closed: a misspelled safety limit must not become no
    limit at all.
    """
    raw = str(config.ENV.get("LIVE_MONTHLY_CEILING_USD", "")).strip()
    if not raw:
        return {"enabled": False, "blocked": False, "ceiling_usd": None}
    try:
        ceiling = float(raw)
        if ceiling < 0:
            raise ValueError
    except ValueError:
        return {"enabled": True, "blocked": True, "ceiling_usd": None,
                "error": "LIVE_MONTHLY_CEILING_USD must be zero or more"}
    usage = usage or gemini(now)
    spent = float(usage.get("spent", 0))
    blocked = spent >= ceiling
    return {"enabled": True, "blocked": blocked,
            "ceiling_usd": round(ceiling, 2), "spent_usd": round(spent, 2),
            "remaining_usd": round(max(0.0, ceiling - spent), 2)}


def require_live_budget(now: float | None = None) -> dict:
    """Refuse a new cloud session once the configured monthly limit is spent."""
    status = live_budget(now)
    if status.get("error"):
        raise RuntimeError(str(status["error"]))
    if status.get("blocked"):
        raise RuntimeError(
            "Gemini Live monthly ceiling reached "
            f"(${status['spent_usd']:.2f}/${status['ceiling_usd']:.2f}); "
            "using the local voice path")
    return status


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
        period = 30.44                      # a monthly plan period
        elapsed = period - left_days
        out["resets_in_days"] = round(left_days, 1)
        _snapshot(now, used)
        rate = _burn_per_day(now)
        if rate is None and elapsed >= 1.0:
            rate = used / elapsed          # fall back to the period average
        if rate is None:
            # A period that reset hours ago tells you nothing: dividing 1800
            # characters by a quarter of a day projected 540% of the plan.
            out["projected_period"] = None
            out["note"] = ("too early in this billing period to project; "
                           "measuring daily use now")
        else:
            projected = used + rate * left_days
            out.update(projected_period=round(projected),
                       per_day=round(rate))
            if limit:
                out["projected_percent"] = round(projected / limit * 100)
                out["will_exceed"] = projected > limit
    return out


SNAPS = config.APP_DIR / "var" / "eleven_usage.jsonl"


def _snapshot(now: float, used: int) -> None:
    """Remember today's character count, at most once an hour, so the burn
    rate can be measured from observed use instead of inferred from where we
    happen to sit inside a billing period."""
    try:
        rows = _snaps()
        if rows and now - rows[-1]["t"] < 3600 and used >= rows[-1]["used"]:
            return
        SNAPS.parent.mkdir(parents=True, exist_ok=True)
        with SNAPS.open("a") as f:
            f.write(json.dumps({"t": now, "used": used}) + "\n")
    except Exception:
        pass


def _snaps() -> list[dict]:
    try:
        rows = []
        for raw in SNAPS.read_text().splitlines()[-400:]:
            try:
                rows.append(json.loads(raw))
            except Exception:
                continue
        return rows
    except Exception:
        return []


def _burn_per_day(now: float) -> float | None:
    """Characters per day, from the oldest snapshot that is still in this
    billing period. None until there is a day of history to measure."""
    rows = [r for r in _snaps() if now - r["t"] < 30 * 86400]
    if len(rows) < 2:
        return None
    # A reset makes the count fall; only measure since the last one.
    start = rows[0]
    for a, b in zip(rows, rows[1:]):
        if b["used"] < a["used"]:
            start = b
    days = (now - start["t"]) / 86400
    if days < 1.0:
        return None
    latest = rows[-1]["used"]
    if latest < start["used"]:
        return None
    return (latest - start["used"]) / days


def summary(now: float | None = None) -> dict:
    now = now or time.time()
    out: dict = {"at": now, "gemini": gemini(now)}
    out["live_budget"] = live_budget(now, out["gemini"])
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
    budget = d.get("live_budget") or {}
    if budget.get("enabled"):
        if budget.get("error"):
            lines.append(f"  live ceiling BLOCKED: {budget['error']}")
        else:
            mark = "  BLOCKED" if budget.get("blocked") else ""
            lines.append(
                f"  live ceiling ${budget['ceiling_usd']:.2f}, "
                f"${budget['remaining_usd']:.2f} left{mark}")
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
            lines.append(f"  {e.get('per_day', 0):,}/day, projected "
                         f"{e['projected_period']:,} by reset in "
                         f"{e['resets_in_days']} days"
                         f" ({e.get('projected_percent')}%){flag}")
        elif e.get("note"):
            lines.append(f"  resets in {e.get('resets_in_days')} days; "
                         f"{e['note']}")
    return "\n".join(lines)
