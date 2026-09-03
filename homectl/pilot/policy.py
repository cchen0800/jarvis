"""What the pilot may do on its own, what needs a yes, and what needs the
ceremony. design/BROWSER.md, Part 4.

Three tiers, decided in code from the label under the click and the site
it is on, never from what the model says it intends:

- free      read, scroll, search, open, pick a size. Anything "back" undoes.
- confirm   add to cart, a risky word on any site, any click on his mail
            or money. The old `needs_confirm`: Chris says yes out loud.
- ceremony  place the order, send money, close an account. The order is
            read back from the page, shown, and a yes in Chris's own voice
            is waited for, under a cap. See ceremony.py.

The caps live in settings, the day's total in a file, and both are read
here at the moment of the click, not at the start of the job.
"""
from __future__ import annotations

import json
import re
import time

from .. import browse, config

# Words on a control that end in money leaving or something being gone.
CEREMONY = re.compile(
    r"\b(place (?:your |the )?order|buy now|pay now|pay \$|complete (?:your |the )?"
    r"(?:purchase|order|payment)|confirm (?:and )?pay|submit (?:your |the )?order|"
    r"place order|purchase now|order now|confirm (?:your |the )?(?:order|purchase)|"
    r"send (?:money|payment)|transfer now|confirm transfer|"
    r"close (?:my |the )?account|delete (?:my |the )?account|deactivate)\b", re.I)

# "Yes" the way Chris says it. The amount, when the cap wants it, is a
# number in the same breath: "yes, buy it for 140".
YES = re.compile(r"^(?:(?:ok|okay|yeah|yep|yes|sure|go|alright|jarvis|please)[\s,]*)*"
                 r"(?:yes|yeah|yep|buy it|place it|do it|go ahead|order it|"
                 r"confirm|approved|send it)\b", re.I)
NO = re.compile(r"\b(no|nope|don't|do not|stop|cancel|wait|hold on|never mind)\b", re.I)
AMOUNT = re.compile(r"\$?\s*(\d{1,5}(?:\.\d{1,2})?)")

_LEDGER = config.APP_DIR / "var" / "purchases.jsonl"


# Controls that only move him along: nothing is bought, sent or lost by
# clicking one, so asking "may I go to the cart?" is noise. Matched whole,
# so "Proceed to checkout" is free and "Checkout and pay $40" is not.
NAVIGATION = re.compile(
    r"^\s*(proceed to checkout|checkout|go to checkout|continue to checkout|"
    r"view cart|go to cart|cart|continue|next|continue shopping|"
    r"see all|show more|view details|proceed|review order|review your order)"
    r"\s*(?:\(\d+ items?\))?\s*$", re.I)


def tier(label: str, url: str) -> str:
    """Which tier a click on this label, on this page, falls in."""
    if CEREMONY.search(label or ""):
        return "ceremony"
    if NAVIGATION.match(label or "") and not browse.SENSITIVE.search(url or ""):
        return "free"
    if browse.SENSITIVE.search(url or "") or browse.RISKY.search(label or ""):
        return "confirm"
    return "free"


def _setting(name: str, default):
    try:
        from .. import settings
        v = settings.get(name)
        return default if v is None else v
    except Exception:
        return default


def buying_on() -> bool:
    return bool(_setting("buy", False))


def limits() -> tuple[float, float]:
    """(per order, per day) in dollars."""
    return float(_setting("buy_limit", 100.0)), float(_setting("buy_day_limit", 300.0))


def day_total(now: float | None = None) -> float:
    """What has been spent today through the ceremony, from the ledger.
    A deploy does not reset it; a new day does."""
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    total = 0.0
    try:
        for line in _LEDGER.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if str(row.get("day")) == day:
                total += float(row.get("total") or 0)
    except FileNotFoundError:
        pass
    return round(total, 2)


def may_buy(total: float) -> dict:
    """Whether an order of this total may go through, and what the yes
    must contain. Never a click on its own: the answer is for the ceremony."""
    if not buying_on():
        return {"ok": False, "why": "buying is switched off in settings",
                "needs_amount": False}
    per, day = limits()
    spent = day_total()
    if spent + total > day:
        return {"ok": False, "needs_amount": False,
                "why": f"that would put today at ${spent + total:.2f}, over the "
                       f"${day:.0f} a day limit"}
    return {"ok": True, "needs_amount": total > per,
            "why": (f"over the ${per:.0f} an order limit, so the yes has to "
                    f"say the amount" if total > per else "")}


def is_yes(words: str, total: float, needs_amount: bool) -> tuple[bool, str]:
    """Whether these words are the yes the ceremony wants."""
    w = " ".join((words or "").lower().split())
    if NO.search(w):
        return False, "that was a no"
    if not YES.search(w):
        return False, "that was not a yes"
    if needs_amount:
        m = AMOUNT.search(w)
        if not m:
            return False, "the yes has to say the amount"
        said = float(m.group(1))
        if abs(said - total) > max(1.0, total * 0.02):
            return False, f"he said {said:g}, the order is {total:.2f}"
    return True, ""


def record(total: float, item: str, order: str, words: str, site: str = "") -> dict:
    """The receipt: one line in the ledger, and one file where the finance
    hub can see it."""
    now = time.time()
    row = {"at": now, "day": time.strftime("%Y-%m-%d", time.localtime(now)),
           "total": round(float(total), 2), "item": (item or "")[:200],
           "order": (order or "")[:60], "words": (words or "")[:120],
           "site": site}
    try:
        _LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with _LEDGER.open("a") as f:
            f.write(json.dumps(row) + "\n")
    except Exception:
        pass
    pretend = bool(re.match(r"^(127\.0\.0\.1|localhost|\[::1\])(:|$)", site or ""))
    try:
        from .. import devmode
        pretend = pretend or bool(devmode.ACTIVE)
    except Exception:
        pass
    if pretend:
        # The pretend shop, or the simulated room. It counts against the
        # day (the caps are being tested) and it must not land in his real
        # finances.
        row["filed"] = "not filed: a pretend order"
        return row
    try:
        # His life OS: ~/context on the laptop and on the Mini alike
        # (Syncthing carries it), unless .env says otherwise.
        from pathlib import Path
        home = config.ENV.get("CONTEXT_DIR") or str(Path.home() / "context")
        folder = Path(home).expanduser() / "finances" / "purchases"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d-%H%M%S", time.localtime(now))
        (folder / f"{stamp}-{(order or 'order')[:20]}.json").write_text(
            json.dumps(row, indent=1))
        row["filed"] = str(folder)
    except Exception as e:
        row["filed"] = f"not filed: {e}"
    return row
