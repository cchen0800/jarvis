"""The yes. How the pilot asks Chris for something it may not do alone.

Two shapes of question, one mechanism:

- **confirm**: "Add 24 batteries to the cart, twelve ninety-nine?" A risky
  label, or any click on his mail or money. He says yes, it clicks.
- **ceremony**: the order. The pilot reads the order back FROM THE PAGE
  (item, total, address, card, delivery), says it, shows what it is waiting
  for on the bar, and waits for a yes under the caps in settings. Then it
  clicks, waits for the confirmation, reads the order number, and files
  the receipt.

The yes has to come from Chris. A voice yes carries the fingerprint made
from that exact utterance; no enrolled voice, no fingerprint or a classifier
failure is a refusal. A text-door yes is already an authenticated action by
Chris and is marked separately. The server names the door, never the
caller (server.py, `_pilot_yes` and the ear's `/ask`). Until the 2026-10-21
audit the ear's transcript reached here as "text", so any voice in the room
could say yes to a purchase.

Nothing here clicks. The loop clicks, after this says yes.
"""
from __future__ import annotations

import re
import time

from . import act, job as jobs, policy

WAIT_S = 45.0


def _silence_page(on: bool) -> dict:
    """Best effort transport, fail-closed for voice authorization."""
    try:
        return act.silence(on)
    except Exception as e:
        return {"ok": False, "why": f"page audio control failed: {type(e).__name__}"}


def _spoken_by_chris(speaker: str = "") -> tuple[bool, str]:
    """Whether the exact utterance was fingerprinted as Chris.

    The live ear supplies the speaker id returned for the same PCM that made
    the transcript. Ambient presence is not proof: it can describe the prior
    speaker, and absence or a classifier failure must never authorise money.
    """
    try:
        from .. import voices
        chris = voices.chris_voice()
        if not chris:
            return False, "Chris's voice is not enrolled"
        if not speaker:
            return False, "that utterance had no reliable voice fingerprint"
        if speaker != chris:
            return False, f"that was {voices.name_of(speaker) or 'a voice I do not know'}, not Chris"
        return True, ""
    except Exception as e:
        return False, f"voice fingerprint unavailable: {type(e).__name__}"


def ask(job: dict, question: str, total: float = 0.0,
        needs_amount: bool = False, wait_s: float = WAIT_S) -> dict:
    """Ask out loud and wait for the answer. Returns {"ok": yes/no, "why"}.

    The job carries the question while it waits (`job["waiting"]`), so the
    room can route his next words here. His "stop" ends the job as it ends
    everything else."""
    # A web page has speakers. Suspend all of them before opening the answer
    # window so a recording or synthetic voice from the page cannot become
    # the utterance that authorises its own click.
    quiet = _silence_page(True)
    job["waiting"] = {"question": question, "total": float(total or 0),
                      "needs_amount": bool(needs_amount), "since": time.time(),
                      "answer": None, "why": "",
                      "page_silent": bool(quiet.get("ok"))}
    jobs.note(job, f"waiting for your yes" + (f": ${total:.2f}" if total else ""))
    jobs.durable_wait(job, question)
    act.say(question, asked=True)
    deadline = time.time() + wait_s
    try:
        while time.time() < deadline:
            if job.get("stop_asked") or job["status"] != "running":
                return {"ok": False, "why": "stopped"}
            w = job.get("waiting") or {}
            if w.get("answer") is not None:
                return {"ok": bool(w["answer"]), "why": w.get("why", ""),
                        "words": w.get("words", ""),
                        "verified_by": w.get("verified_by", "")}
            time.sleep(0.2)
        return {"ok": False, "why": f"no answer in {int(wait_s)} seconds"}
    finally:
        jobs.durable_resume(job)
        job["waiting"] = None
        _silence_page(False)


def answer(job: dict, words: str, by: str = "", speaker: str = "") -> dict:
    """His words, arriving while a question is open. From the live session,
    the fast lane, or a test. Decides, and wakes `ask`."""
    w = job.get("waiting") if job else None
    if not w:
        return {"ok": False, "why": "nothing is waiting for an answer"}
    if w.get("answer") is not None:
        return {"ok": True, "yes": bool(w["answer"]), "why": "already answered"}
    ok, why = policy.is_yes(words, w["total"], w["needs_amount"])
    if ok:
        source = (by or "").strip().lower()
        if source == "voice":
            if not w.get("page_silent"):
                ok, why = False, "browser audio could not be silenced; answer from the text control"
            else:
                his, who = _spoken_by_chris(speaker)
                if not his:
                    ok, why = False, who
        elif source == "test":
            from .. import devmode
            if not devmode.ACTIVE:
                ok, why = False, "a test yes counts only in the dev profile"
        elif source != "text":
            ok, why = False, "the yes did not come through a trusted door"
    elif not policy.NO.search(words or ""):
        # Neither a yes nor a no: "what's the total again?", a cough, the
        # television. The question stays open; only his yes or his no
        # closes it, and the clock does the rest.
        jobs.note(job, f"still waiting: {why}")
        return {"ok": True, "yes": False, "why": why, "waiting": True}
    w["answer"] = ok
    w["why"] = why
    w["words"] = (words or "")[:120]
    w["verified_by"] = "chris" if ok else ""
    jobs.note(job, "he said yes" if ok else f"not a yes: {why}")
    return {"ok": True, "yes": ok, "why": why}


# ---- reading an order back --------------------------------------------------

_MONEY = r"\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{2})?)"
_TOTAL = re.compile(r"(?:order total|grand total|total charged)\s*:?\s*" + _MONEY, re.I)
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
    totals = {float(m.group(1).replace(",", "")) for m in _TOTAL.finditer(text)}
    if len(totals) == 1:
        out["total"] = totals.pop()
    elif len(totals) > 1:
        out["why"] = "the page shows conflicting order totals"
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


def valid_order(order: dict) -> tuple[bool, str]:
    """All facts promised in the ceremony must be present and unambiguous."""
    if order.get("why"):
        return False, str(order["why"])
    missing = [name for name in ("total", "card", "address", "delivery")
               if not order.get(name)]
    if missing:
        return False, "the review is missing " + ", ".join(missing)
    return True, ""


def read_back(order: dict, items: str) -> str:
    """The sentence he hears before the click. Every fact in it came off
    the page; nothing is rounded to sound nicer."""
    bits = ["Place this order?"]
    if order.get("total") is not None:
        bits.append(f"The checkout total is ${order['total']:.2f}.")
    if items:
        bits.append("The checkout line items read: " + items[:400] + ".")
    if order.get("delivery"):
        bits.append(order["delivery"] + ".")
    if order.get("address"):
        bits.append("Ship to " + order["address"] + ".")
    if order.get("card"):
        bits.append(f"Use the card ending {order['card']}.")
    bits.append("Say yes to place it.")
    return " ".join(bits)


def order_number(visible: str) -> str:
    m = _ORDER_NO.search(visible or "")
    return m.group(1) if m else ""
