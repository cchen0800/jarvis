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
import hashlib
import re
import time
import urllib.parse

from .. import browse, config

# Words on a control that end in money leaving or something being gone.
CEREMONY = re.compile(
    r"\b(place (?:your |the )?order|buy now|buy with (?:one|1)[ -]?click|pay now|pay \$|complete (?:your |the )?"
    r"(?:purchase|order|payment)|confirm (?:and )?pay|submit (?:your |the )?order|"
    r"place order|purchase now|order now|confirm (?:your |the )?(?:order|purchase)|"
    r"(?:finish|complete) (?:your |the )?(?:checkout|purchase|order)|"
    r"send (?:money|payment)|transfer now|confirm transfer|"
    r"close (?:my |the )?account|delete (?:my |the )?account|deactivate)\b", re.I)

# The subset a purchase approval may activate. CEREMONY also contains account
# deletion and transfers; `place_order` must never interpret those as an order
# button merely because both need Chris in the loop.
ORDER_BUTTON = re.compile(
    r"\b(place (?:your |the )?order|buy now|buy with (?:one|1)[ -]?click|"
    r"pay now|pay \$|complete (?:your |the )?(?:purchase|order|payment)|"
    r"confirm (?:and )?pay|submit (?:your |the )?order|place order|"
    r"purchase now|order now|confirm (?:your |the )?(?:order|purchase)|"
    r"(?:finish|complete) (?:your |the )?(?:checkout|purchase|order))\b", re.I)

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

# A checkout is the one place where a page-authored label is never authority.
# Every activation there is the ceremony unless it carries the exact purchase
# permission minted after the read-back. This deliberately errs toward making
# Chris go back and change an option rather than letting a renamed button buy.
CHECKOUT_URL = re.compile(
    r"(?:^https?://checkout\.|/(?:checkout|buy|order(?:s)?|payment|pay|cart/review)"
    r"(?:[/?#]|$)|[?&](?:step|page|view)=(?:review|checkout|payment|order))", re.I)


def canonical_url(url: str) -> str:
    """A page identity including its client-side route.

    Fragments do not reach an HTTP server, but they do select pages in SPAs
    (including the test shop). An approval for one route must not cover
    another route at the same path.
    """
    try:
        p = urllib.parse.urlsplit(url or "")
        return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(),
                                        p.path or "/", p.query, p.fragment))
    except Exception:
        return str(url or "")


def is_checkout_url(url: str) -> bool:
    return CHECKOUT_URL.search(canonical_url(url)) is not None


def trusted_order_page(url: str) -> bool:
    """Only the site-specific ceremony and Jarvis's own fake shop may buy."""
    try:
        p = urllib.parse.urlsplit(url or "")
        host = (p.hostname or "").lower()
        if p.path == "/shop" and host in ("127.0.0.1", "localhost", "::1"):
            return True
        return (host == "amazon.com" or host.endswith(".amazon.com")) and is_checkout_url(url)
    except Exception:
        return False


def order_selector(url: str) -> str:
    """Checkout-owned containers whose text may participate in a ceremony.

    Product descriptions and arbitrary page prose are intentionally absent.
    A site change fails closed until its checkout adapter is updated.
    """
    try:
        p = urllib.parse.urlsplit(url or "")
        host = (p.hostname or "").lower()
        if p.path == "/shop" and host in ("127.0.0.1", "localhost", "::1"):
            return ("#main .box h3, #main .box td, #address, #payment, "
                    "#delivery, #total, #place")
        if host == "amazon.com" or host.endswith(".amazon.com"):
            return ("#subtotals-marketplace-table, #checkout-item-block, "
                    "[data-testid*='line-item'], [data-testid*='checkout-item'], "
                    "[data-testid*='order-total'], [data-testid*='grand-total'], "
                    "[data-testid*='shipping-address'], "
                    "[data-testid*='payment'], [data-testid*='delivery'], "
                    "#placeYourOrder, #submitOrderButtonId")
    except Exception:
        pass
    return ""


def _is_line_item(url: str, element: dict) -> bool:
    try:
        host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    except Exception:
        return False
    cls = str(element.get("cls") or "").lower()
    eid = str(element.get("id") or "").lower()
    testid = str(element.get("testid") or "").lower()
    if host in ("127.0.0.1", "localhost", "::1"):
        return "order-item" in cls
    return (eid == "checkout-item-block" or "line-item" in testid
            or "checkout-item" in testid or "checkout-item" in cls)


def reviewed_items(url: str, elements: list[dict]) -> str:
    """Line items from checkout-owned containers, never from model prose."""
    found: list[str] = []
    for e in elements or []:
        text = " ".join(str(e.get("text") or "").split())
        if _is_line_item(url, e) and text and text not in found:
            found.append(text)
    return "; ".join(found)[:400]


def order_fact_text(url: str, elements: list[dict]) -> str:
    """Order facts with line-item prose removed before total parsing.

    A seller controls its product title. If a title says "Order total: $0.01"
    it is still an item, never a source for the amount, address or card.
    """
    return "\n".join(str(e.get("text") or "") for e in (elements or [])
                     if not _is_line_item(url, e))


def click_action(ref: str, label: str, url: str) -> dict:
    return {"url": canonical_url(url), "ref": str(ref), "label": str(label)}


def purchase_action(ref: str, label: str, url: str, order: dict,
                    items: str, review: list[str] | None = None) -> dict:
    """The exact external effect a spoken yes authorises."""
    review = [" ".join(str(v or "").split()) for v in (review or [])]
    return dict(click_action(ref, label, url),
                total=round(float(order["total"]), 2),
                card=str(order.get("card") or ""),
                address=" ".join(str(order.get("address") or "").split()),
                delivery=" ".join(str(order.get("delivery") or "").split()),
                items=" ".join(str(items or "").lower().split()),
                review_hash=hashlib.sha256(
                    json.dumps(review, ensure_ascii=False,
                               separators=(",", ":")).encode()).hexdigest()[:32])


def items_match(items: str, page_text: str) -> bool:
    """The model may name the item, but every meaningful word must be visible."""
    words = re.findall(r"[a-z0-9]+", (items or "").lower())
    meaningful = [w for w in words if len(w) >= 2]
    hay = set(re.findall(r"[a-z0-9]+", (page_text or "").lower()))
    return bool(meaningful) and all(w in hay for w in meaningful)


def tier(label: str, url: str) -> str:
    """Which tier a click on this label, on this page, falls in."""
    if is_checkout_url(url):
        return "ceremony"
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
