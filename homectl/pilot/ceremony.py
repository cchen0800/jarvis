"""The yes. How the pilot asks Chris for something it may not do alone.

Two shapes of question, one mechanism:

- **confirm**: "Add 24 batteries to the cart, twelve ninety-nine?" A risky
  label, or any click on his mail or money. He says yes, it clicks.
- **ceremony**: the order. The pilot reads the order back FROM THE PAGE
  (item, total, address, card, delivery), says it, shows what it is waiting
  for on the bar, and waits for a yes under the caps in settings. Then it
  clicks, waits for the confirmation, reads the order number, and files
  the receipt.

The yes has to come from Chris. The voice roster (homectl/voices.py) says
who has been talking; a room where somebody else is the only voice is not
a yes, and the television is somebody else. Where the roster knows nothing
(a laptop with no roster, a typed yes on the phone) the words alone decide,
because there is no evidence against them.

Nothing here clicks. The loop clicks, after this says yes.
"""
from __future__ import annotations

import re
import time

from . import act, job as jobs, policy

WAIT_S = 45.0


def _spoken_by_chris() -> tuple[bool, str]:
    """Whether the voices heard in the last few seconds are his and only his."""
    try:
        from .. import voices
        heard = voices.present(6.0)
        if not heard:
            return True, ""
        chris = voices.primary()
        others = [s for s in heard if s != chris]
        if others:
            names = [voices.name_of(s) or "a voice I do not know" for s in others]
            return False, f"that was {', '.join(names)}, not Chris"
        return True, ""
    except Exception:
        return True, ""


def ask(job: dict, question: str, total: float = 0.0,
        needs_amount: bool = False, wait_s: float = WAIT_S) -> dict:
    """Ask out loud and wait for the answer. Returns {"ok": yes/no, "why"}.

    The job carries the question while it waits (`job["waiting"]`), so the
    room can route his next words here. His "stop" ends the job as it ends
    everything else."""
    job["waiting"] = {"question": question, "total": float(total or 0),
                      "needs_amount": bool(needs_amount), "since": time.time(),
                      "answer": None, "why": ""}
    jobs.note(job, f"waiting for your yes" + (f": ${total:.2f}" if total else ""))
    act.say(question)
    deadline = time.time() + wait_s
    try:
        while time.time() < deadline:
            if job.get("stop_asked") or job["status"] != "running":
                return {"ok": False, "why": "stopped"}
            w = job.get("waiting") or {}
            if w.get("answer") is not None:
                return {"ok": bool(w["answer"]), "why": w.get("why", "")}
            time.sleep(0.2)
        return {"ok": False, "why": f"no answer in {int(wait_s)} seconds"}
    finally:
        job["waiting"] = None


def answer(job: dict, words: str, by: str = "") -> dict:
    """His words, arriving while a question is open. From the live session,
    the fast lane, or a test. Decides, and wakes `ask`."""
    w = job.get("waiting") if job else None
    if not w:
        return {"ok": False, "why": "nothing is waiting for an answer"}
    if w.get("answer") is not None:
        return {"ok": True, "yes": bool(w["answer"]), "why": "already answered"}
    ok, why = policy.is_yes(words, w["total"], w["needs_amount"])
    if ok:
        his, who = _spoken_by_chris()
        if not his:
            ok, why = False, who
    elif not policy.NO.search(words or ""):
        # Neither a yes nor a no: "what's the total again?", a cough, the
        # television. The question stays open; only his yes or his no
        # closes it, and the clock does the rest.
        jobs.note(job, f"still waiting: {why}")
        return {"ok": True, "yes": False, "why": why, "waiting": True}
    w["answer"] = ok
    w["why"] = why
    w["words"] = (words or "")[:120]
    jobs.note(job, "he said yes" if ok else f"not a yes: {why}")
    return {"ok": True, "yes": ok, "why": why}


# ---- reading an order back --------------------------------------------------

_MONEY = r"\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{2})?)"
_TOTAL = re.compile(r"(?:order total|grand total|total charged|total)\s*:?\s*" + _MONEY, re.I)
_CARD = re.compile(r"(?:ending in|ending|\*{2,}|last four|card)\s*:?\s*(\d{4})\b", re.I)
_DELIVERY = re.compile(r"((?:arriv\w*|deliver\w*|get it)\s+[^\n]{3,40})", re.I)
_ADDRESS = re.compile(r"(?:ship(?:ping)?(?: to| address)?|deliver(?:ing)? to)\s*:?\s*\n?([^\n]{5,80}(?:\n[^\n]{5,80})?)", re.I)
# A number has a digit in it. "Order placed" is not order number "placed".
_ORDER_NO = re.compile(r"(?:order(?: number| #| no\.?|#)?\s*:?\s*)"
                       r"((?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{5,24})", re.I)


def read_order(visible: str) -> dict:
    """The order as the review page states it. Missing pieces stay missing:
    a read-back with a guessed total is worse than a refusal."""
    text = visible or ""
    out: dict = {}
    m = _TOTAL.search(text)
    if m:
        out["total"] = float(m.group(1).replace(",", ""))
    m = _CARD.search(text)
    if m:
        out["card"] = m.group(1)
    m = _DELIVERY.search(text)
    if m:
        out["delivery"] = " ".join(m.group(1).split())[:60]
    m = _ADDRESS.search(text)
    if m:
        out["address"] = " ".join(m.group(1).split())[:90]
    return out


def read_back(order: dict, items: str) -> str:
    """The sentence he hears before the click. Every fact in it came off
    the page; nothing is rounded to sound nicer."""
    bits = []
    if items:
        bits.append(items[:120])
    if order.get("total") is not None:
        bits.append(f"total ${order['total']:.2f}")
    if order.get("delivery"):
        bits.append(order["delivery"])
    if order.get("address"):
        bits.append("to " + order["address"])
    if order.get("card"):
        bits.append(f"on the card ending {order['card']}")
    return "Place this order? " + ", ".join(bits) + ". Say yes to place it."


def order_number(visible: str) -> str:
    m = _ORDER_NO.search(visible or "")
    return m.group(1) if m else ""
