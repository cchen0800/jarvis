"""A FinHub write waits for Chris's yes on the MCP door too.

The live session has asked first since it got money tools: without
confirm=true it writes nothing and hands back a sentence to read to him
(live.Tools._finances). The MCP tools (set_balance, set_bill_paid, owes)
wrote at once, so the brain, Burse or any Claude session holding them
could change a balance he never heard (2026-10-21 audit).

Now both doors ask the same way, with the same sentence (finhub.preview).
"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import mcp_server
from homectl import finhub
from homectl.live import Tools


class NothingIsWrittenWithoutAYesTests(unittest.TestCase):

    def setUp(self) -> None:
        p = mock.patch.object(mcp_server, "_homectl_post", return_value='{"ok": true}')
        self.post = p.start()
        self.addCleanup(p.stop)

    def _ask(self, out: str) -> dict:
        self.post.assert_not_called()
        got = json.loads(out)
        self.assertTrue(got["needs_confirm"])
        return got

    def test_a_balance(self) -> None:
        got = self._ask(mcp_server.set_balance("bilt", 1234.5))
        self.assertEqual(got["read_this_back"], "Set bilt to $1,234.50 for this month.")

    def test_a_bill(self) -> None:
        got = self._ask(mcp_server.set_bill_paid("rent"))
        self.assertIn("rent bill paid", got["read_this_back"])
        got = self._ask(mcp_server.set_bill_paid("rent", paid=False))
        self.assertIn("unpaid", got["read_this_back"])

    def test_a_debt(self) -> None:
        got = self._ask(mcp_server.owes("Aaron", 40, description="internet"))
        self.assertEqual(got["read_this_back"], "Log that Aaron owes Chris $40.00 (internet).")
        got = self._ask(mcp_server.owes("Aaron", 40, paid=True))
        self.assertEqual(got["read_this_back"], "Log a $40.00 payment from Aaron.")


class AYesWritesItTests(unittest.TestCase):

    def setUp(self) -> None:
        p = mock.patch.object(mcp_server, "_homectl_post", return_value='{"ok": true}')
        self.post = p.start()
        self.addCleanup(p.stop)

    def test_a_balance(self) -> None:
        mcp_server.set_balance("bilt", 1234.5, confirm=True)
        self.post.assert_called_once_with("/finances/balance",
                                          {"account": "bilt", "amount": 1234.5})

    def test_a_bill(self) -> None:
        mcp_server.set_bill_paid("rent", paid=False, confirm=True)
        self.post.assert_called_once_with("/finances/bill",
                                          {"bill": "rent", "paid": False})

    def test_a_payment(self) -> None:
        mcp_server.owes("Aaron", 40, description="cash", paid=True, confirm=True)
        self.post.assert_called_once_with("/finances/owes", {
            "action": "paid", "person": "Aaron", "amount": 40.0, "note": "cash"})


class OneSentenceForBothDoorsTests(unittest.TestCase):

    def test_the_live_session_reads_the_same_preview(self) -> None:
        a = {"action": "owes_add", "person": "Aaron", "amount": 12,
             "direction": "out", "description": "pizza"}
        self.assertEqual(Tools._finance_preview(a), finhub.preview(a))
        self.assertEqual(finhub.preview(a), "Log that Chris owes Aaron $12.00 (pizza).")


if __name__ == "__main__":
    unittest.main()
