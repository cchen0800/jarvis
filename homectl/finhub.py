"""Jarvis's hands on FinHub, the finance app on 127.0.0.1:8770.

Reads come straight from finance.db, opened read-only: the numbers Jarvis
speaks are the numbers the dashboard shows. Writes go through FinHub's own
HTTP endpoints so its bookkeeping (balance history, snapshot totals,
auto-settling) always runs; this module never INSERTs into the database.

The one sharp edge, learned from reading main.py: /dashboard/save treats the
accounts and bills lists as the complete truth and deactivates anything
missing. Every save this module makes therefore posts the FULL current state
with exactly one change applied. Never post a partial list.

Also: /bills/{id}/toggle flips ACTIVE (archives the bill), not paid. Paid
status lives per-month in bill_status and is written through /dashboard/save.
"""
from __future__ import annotations

import json
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

DB = Path.home() / "apps" / "finhub" / "finance.db"
BASE = "http://127.0.0.1:8770"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """FinHub answers writes with a 303 back to the page. That 303 IS the
    success signal; following it would just fetch HTML nobody reads."""
    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _post(path: str, form: dict | None = None, body: dict | None = None) -> None:
    if body is not None:
        data = json.dumps(body).encode()
        ctype = "application/json"
    else:
        data = urllib.parse.urlencode(form or {}).encode()
        ctype = "application/x-www-form-urlencoded"
    req = urllib.request.Request(BASE + path, data=data, method="POST",
                                 headers={"Content-Type": ctype})
    try:
        with _OPENER.open(req, timeout=15) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    if code not in (200, 303):
        raise RuntimeError(f"FinHub said {code} to {path}")


def _ro() -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _latest(conn) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM snapshots ORDER BY month DESC LIMIT 1").fetchone()
    if row is None:
        raise RuntimeError("FinHub has no snapshots yet")
    return row


def _accounts(conn, sid: int) -> list[dict]:
    rows = conn.execute(
        """SELECT a.id, a.name, a.type, COALESCE(b.amount, 0) AS amount
           FROM accounts a
           LEFT JOIN balances b ON b.account_id = a.id AND b.snapshot_id = ?
           WHERE a.active = 1 ORDER BY a.sort""", (sid,)).fetchall()
    return [dict(r) for r in rows]


def _bills(conn, sid: int) -> list[dict]:
    rows = conn.execute(
        """SELECT b.id, b.name, b.category, b.amount,
                  COALESCE(s.status, 'unpaid') AS status
           FROM bills b
           LEFT JOIN bill_status s ON s.bill_id = b.id AND s.snapshot_id = ?
           WHERE b.active = 1 ORDER BY b.sort""", (sid,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "category": r["category"],
             "amount": r["amount"], "paid": r["status"] == "paid"}
            for r in rows]


def _receivables(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT r.id, r.person, r.description, r.amount, r.direction,
                  r.status, COALESCE(SUM(p.amount), 0) AS paid
           FROM receivables r
           LEFT JOIN receivable_payments p ON p.receivable_id = r.id
           GROUP BY r.id ORDER BY r.sort, r.id""").fetchall()
    return [{**dict(r), "outstanding": round((r["amount"] or 0) - (r["paid"] or 0), 2)}
            for r in rows]


def summary() -> dict:
    """The numbers as they stand, shaped for speaking."""
    conn = _ro()
    try:
        snap = _latest(conn)
        prev = conn.execute(
            "SELECT * FROM snapshots WHERE month < ? ORDER BY month DESC LIMIT 1",
            (snap["month"],)).fetchone()
        bills = _bills(conn, snap["id"])
        recs = [r for r in _receivables(conn) if r["status"] == "open"]
        liquid = snap["liquid_total"] or 0
        debt = snap["debt_total"] or 0
        invest = snap["investment_total"] or 0
        net = liquid - debt + invest
        out = {
            "month": snap["month"],
            "net_worth": round(net, 2),
            "liquid": round(liquid, 2),
            "debt": round(debt, 2),
            "investments": round(invest, 2),
            "unpaid_bills": [{"name": b["name"], "amount": b["amount"]}
                             for b in bills if not b["paid"]],
            "unpaid_total": round(sum(b["amount"] for b in bills
                                      if not b["paid"]), 2),
            "owed_to_chris": round(sum(r["outstanding"] for r in recs
                                       if r["direction"] == "in"), 2),
            "chris_owes": round(sum(r["outstanding"] for r in recs
                                    if r["direction"] == "out"), 2),
        }
        if prev is not None:
            pnet = ((prev["liquid_total"] or 0) - (prev["debt_total"] or 0)
                    + (prev["investment_total"] or 0))
            out["change_vs_last_month"] = round(net - pnet, 2)
        return out
    finally:
        conn.close()


def details() -> dict:
    """Every account, bill and open ledger row, for specific questions."""
    conn = _ro()
    try:
        snap = _latest(conn)
        return {"month": snap["month"],
                "accounts": _accounts(conn, snap["id"]),
                "bills": _bills(conn, snap["id"]),
                "receivables": [r for r in _receivables(conn)
                                if r["status"] == "open"]}
    finally:
        conn.close()


def _match_one(rows: list[dict], want: str, *fields: str, what: str) -> dict:
    want = want.strip().lower()
    if not want:
        raise ValueError(f"Say which {what}.")
    exact = [r for r in rows
             if any((r.get(f) or "").strip().lower() == want for f in fields)]
    if len(exact) == 1:
        return exact[0]
    loose = [r for r in rows
             if any(want in (r.get(f) or "").lower() for f in fields)]
    if len(loose) == 1:
        return loose[0]
    if not loose:
        names = ", ".join((r.get(fields[0]) or "?") for r in rows[:8])
        raise ValueError(f"No {what} matching {want!r}. Have: {names}")
    names = ", ".join((r.get(fields[0]) or "?") for r in loose[:5])
    raise ValueError(f"{want!r} is ambiguous; matches: {names}")


def _save_dashboard(accounts: list[dict], bills: list[dict]) -> None:
    """One full-state write. Both lists must be complete (see module note)."""
    _post("/dashboard/save", body={"accounts": accounts, "bills": bills})


def set_balance(account: str, amount: float) -> dict:
    conn = _ro()
    try:
        snap = _latest(conn)
        accounts = _accounts(conn, snap["id"])
        bills = _bills(conn, snap["id"])
    finally:
        conn.close()
    row = _match_one(accounts, account, "name", what="account")
    before = row["amount"]
    row["amount"] = float(amount)
    _save_dashboard(accounts, bills)
    return {"ok": True, "account": row["name"], "was": before,
            "now": row["amount"], "month": snap["month"]}


def set_bill_paid(bill: str, paid: bool = True) -> dict:
    conn = _ro()
    try:
        snap = _latest(conn)
        accounts = _accounts(conn, snap["id"])
        bills = _bills(conn, snap["id"])
    finally:
        conn.close()
    row = _match_one(bills, bill, "name", "category", what="bill")
    row["paid"] = bool(paid)
    _save_dashboard(accounts, bills)
    return {"ok": True, "bill": row["name"], "amount": row["amount"],
            "paid": row["paid"], "month": snap["month"]}


def owes_add(person: str, amount: float, direction: str = "in",
             description: str = "") -> dict:
    """A new ledger row. direction 'in' = they owe Chris; 'out' = Chris owes."""
    if direction not in ("in", "out"):
        raise ValueError("direction is 'in' (they owe Chris) or 'out'")
    _post("/receivables/add", form={"person": person.strip(),
                                    "description": description.strip(),
                                    "amount": str(amount),
                                    "direction": direction, "notes": ""})
    return {"ok": True, "person": person.strip(), "amount": float(amount),
            "direction": direction, "description": description.strip()}


def owes_paid(person: str, amount: float, note: str = "") -> dict:
    """Log a payment against a person's open ledger row. FinHub settles the
    row itself when the balance reaches zero."""
    conn = _ro()
    try:
        rows = [r for r in _receivables(conn) if r["status"] == "open"]
    finally:
        conn.close()
    row = _match_one(rows, person, "person", "description", what="open ledger row")
    _post(f"/receivables/{row['id']}/pay",
          form={"amount": str(amount), "note": note.strip()})
    left = round(row["outstanding"] - float(amount), 2)
    return {"ok": True, "person": row["person"], "paid": float(amount),
            "left": max(left, 0.0), "settled": left < 0.005}


def preview(a: dict) -> str:
    """One money write as a sentence to read to Chris before it happens.
    Both doors that write ask for his yes with it: the live session
    (live.Tools._finances) and the MCP tools (mcp_server.py)."""
    action = a.get("action", "")
    amt = float(a.get("amount") or 0)
    if action == "set_balance":
        return f"Set {a.get('account')} to ${amt:,.2f} for this month."
    if action == "pay_bill":
        return f"Mark the {a.get('bill')} bill paid this month."
    if action == "unpay_bill":
        return f"Mark the {a.get('bill')} bill unpaid this month."
    if action == "owes_add":
        who = a.get("person", "someone")
        what = a.get("description") or "no description"
        if a.get("direction", "in") == "in":
            return f"Log that {who} owes Chris ${amt:,.2f} ({what})."
        return f"Log that Chris owes {who} ${amt:,.2f} ({what})."
    if action == "owes_paid":
        return f"Log a ${amt:,.2f} payment from {a.get('person')}."
    return action
