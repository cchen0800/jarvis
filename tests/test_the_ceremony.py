"""Buying, behind a ceremony. design/BROWSER.md, Part 4.

The gate is a function, and these are its cases: which tier a click falls
in, what the caps say about a total, what counts as a yes, what the
review page read back says, and that a yes from the wrong voice is not a
yes. No page and no model here; the click itself is the loop's, and the
fake shop (tools/pilot_e2e.py) proves the click.
"""
import threading
import time
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl.pilot import ceremony, job, policy


def _settings(**vals):
    """Patch the settings the policy reads."""
    from homectl import settings
    real = settings.get
    def fake(name):
        return vals[name] if name in vals else real(name)
    return patch.object(settings, "get", fake)


class TierTests(unittest.TestCase):
    def test_placing_an_order_is_the_ceremony(self):
        for label in ("Place your order", "Buy now", "Pay now", "Submit order",
                      "Complete purchase", "Confirm and pay", "Close account"):
            self.assertEqual(policy.tier(label, "https://shop.test"), "ceremony", label)

    def test_a_risky_word_or_his_money_needs_a_yes(self):
        self.assertEqual(policy.tier("Add to Cart", "https://shop.test"), "confirm")
        self.assertEqual(policy.tier("Next", "https://mail.google.com/x"), "confirm")

    def test_reading_is_free(self):
        self.assertEqual(policy.tier("Next page", "https://shop.test"), "free")

    def test_moving_along_is_free_even_when_the_word_is_risky(self):
        self.assertEqual(policy.tier("Proceed to checkout", "https://shop.test"), "free")
        self.assertEqual(policy.tier("Cart (2 items)", "https://shop.test"), "free")
        self.assertNotEqual(policy.tier("Checkout and pay $40", "https://shop.test"), "free")
        self.assertEqual(policy.tier("Proceed to checkout", "https://mail.google.com/x"), "confirm")


class CapTests(unittest.TestCase):
    def setUp(self):
        self.ledger = patch.object(policy, "_LEDGER", policy._LEDGER.with_name("test-purchases.jsonl"))
        self.ledger.start()
        try:
            policy._LEDGER.unlink()
        except FileNotFoundError:
            pass

    def tearDown(self):
        try:
            policy._LEDGER.unlink()
        except FileNotFoundError:
            pass
        self.ledger.stop()

    def test_off_means_off(self):
        with _settings(buy=False):
            out = policy.may_buy(5.0)
        self.assertFalse(out["ok"])
        self.assertIn("switched off", out["why"])

    def test_under_the_limit_is_a_plain_yes(self):
        with _settings(buy=True, buy_limit=100.0, buy_day_limit=300.0):
            out = policy.may_buy(43.12)
        self.assertTrue(out["ok"])
        self.assertFalse(out["needs_amount"])

    def test_over_the_order_limit_wants_the_amount(self):
        with _settings(buy=True, buy_limit=100.0, buy_day_limit=300.0):
            out = policy.may_buy(140.0)
        self.assertTrue(out["ok"])
        self.assertTrue(out["needs_amount"])

    def test_a_pretend_order_is_not_filed_in_his_finances(self):
        with _settings(buy=True):
            row = policy.record(20.21, "batteries", "SHOP-1", "yes", site="127.0.0.1:18130")
        self.assertIn("pretend", row["filed"])
        self.assertEqual(policy.day_total(), 20.21)

    def test_the_day_limit_refuses(self):
        with _settings(buy=True, buy_limit=100.0, buy_day_limit=300.0):
            policy.record(250.0, "a lamp", "A1", "yes")
            self.assertEqual(policy.day_total(), 250.0)
            out = policy.may_buy(60.0)
        self.assertFalse(out["ok"])
        self.assertIn("a day limit", out["why"])


class YesTests(unittest.TestCase):
    def test_a_plain_yes(self):
        self.assertEqual(policy.is_yes("yes", 20.0, False), (True, ""))
        self.assertEqual(policy.is_yes("yeah go ahead", 20.0, False), (True, ""))

    def test_a_no_is_a_no_even_with_a_yes_in_it(self):
        ok, why = policy.is_yes("yes wait no", 20.0, False)
        self.assertFalse(ok)

    def test_the_amount_has_to_match(self):
        self.assertTrue(policy.is_yes("yes buy it for 140", 140.0, True)[0])
        self.assertTrue(policy.is_yes("yes, $139.50", 139.5, True)[0])
        self.assertFalse(policy.is_yes("yes", 140.0, True)[0])
        self.assertFalse(policy.is_yes("yes buy it for 40", 140.0, True)[0])


class ReadBackTests(unittest.TestCase):
    PAGE = ("Review your order\nItems\nAmazon Basics AA Batteries, 24 Count\n$12.99\n"
            "Shipping address\nChris Chen\nWest Los Angeles, CA 90025\n"
            "Payment method\nVisa ending in 4242\nDelivery\nArriving Thu Sep 3 2026\n"
            "Items: $12.99\nShipping: $5.99\nEstimated tax: $1.23\nOrder total: $20.21\n"
            "Place your order")

    def test_the_order_is_read_off_the_page(self):
        order = ceremony.read_order(self.PAGE)
        self.assertEqual(order["total"], 20.21)
        self.assertEqual(order["card"], "4242")
        self.assertIn("Arriving Thu Sep 3", order["delivery"])
        self.assertIn("Chris Chen", order["address"])

    def test_the_sentence_has_every_fact(self):
        said = ceremony.read_back(ceremony.read_order(self.PAGE), "24 AA batteries")
        for piece in ("24 AA batteries", "$20.21", "Arriving", "4242", "Say yes"):
            self.assertIn(piece, said)

    def test_no_total_means_no_total(self):
        self.assertNotIn("total", ceremony.read_order("a product page, $12.99, Add to Cart"))

    def test_the_order_number_is_found(self):
        self.assertEqual(ceremony.order_number("Order placed, thanks! Order number SHOP-7K2Q9Z"),
                         "SHOP-7K2Q9Z")
        self.assertEqual(ceremony.order_number("Order # 112-3456789-0123456"),
                         "112-3456789-0123456")


class AskTests(unittest.TestCase):
    def setUp(self):
        self.voice = patch("homectl.pilot.narrate.watch", lambda *a, **k: None)
        self.voice.start()
        self.say = patch("homectl.pilot.act.say", lambda t: {"ok": True})
        self.say.start()
        self.bar = patch("homectl.pilot.job._bar", lambda t: None)
        self.bar.start()

    def tearDown(self):
        self.voice.stop()
        self.say.stop()
        self.bar.stop()
        job._CUR = None

    def _job(self):
        j = job._new("buy batteries", "amazon")
        job._CUR = j
        return j

    def test_a_yes_wakes_the_question(self):
        j = self._job()
        out = {}
        def asker():
            out.update(ceremony.ask(j, "Place it?", 20.21, False, wait_s=3))
        t = threading.Thread(target=asker); t.start()
        time.sleep(0.2)
        self.assertEqual(job.status()["waiting"], "Place it?")
        with patch.object(ceremony, "_spoken_by_chris", lambda: (True, "")):
            r = ceremony.answer(j, "yeah do it", by="voice")
        t.join(2)
        self.assertTrue(r["yes"])
        self.assertTrue(out["ok"])
        self.assertIsNone(j["waiting"])

    def test_a_no_is_answered_at_once(self):
        j = self._job()
        out = {}
        t = threading.Thread(target=lambda: out.update(ceremony.ask(j, "Place it?", wait_s=3)))
        t.start(); time.sleep(0.2)
        ceremony.answer(j, "no", by="voice")
        t.join(2)
        self.assertFalse(out["ok"])
        self.assertIn("no", out["why"])

    def test_the_wrong_voice_is_not_a_yes(self):
        j = self._job()
        out = {}
        t = threading.Thread(target=lambda: out.update(ceremony.ask(j, "Place it?", wait_s=3)))
        t.start(); time.sleep(0.2)
        with patch.object(ceremony, "_spoken_by_chris", lambda: (False, "that was Megan, not Chris")):
            r = ceremony.answer(j, "yes", by="voice")
        t.join(2)
        self.assertFalse(r["yes"])
        self.assertIn("Megan", out["why"])

    def test_a_remark_that_is_neither_keeps_the_question_open(self):
        j = self._job()
        out = {}
        t = threading.Thread(target=lambda: out.update(ceremony.ask(j, "Place it?", wait_s=3)))
        t.start(); time.sleep(0.2)
        r = ceremony.answer(j, "what's the total again", by="voice")
        self.assertTrue(r.get("waiting"))
        self.assertIsNotNone(j["waiting"], "the question must still be open")
        with patch.object(ceremony, "_spoken_by_chris", lambda: (True, "")):
            ceremony.answer(j, "yes", by="voice")
        t.join(2)
        self.assertTrue(out["ok"])

    def test_silence_times_out_honestly(self):
        j = self._job()
        out = ceremony.ask(j, "Place it?", wait_s=0.4)
        self.assertFalse(out["ok"])
        self.assertIn("no answer", out["why"])

    def test_stop_ends_the_wait(self):
        j = self._job()
        out = {}
        t = threading.Thread(target=lambda: out.update(ceremony.ask(j, "Place it?", wait_s=5)))
        t.start(); time.sleep(0.2)
        j["stop_asked"] = "Chris said stop"
        t.join(2)
        self.assertEqual(out["why"], "stopped")

    def test_nothing_waiting_says_so(self):
        j = self._job()
        self.assertFalse(ceremony.answer(j, "yes")["ok"])


if __name__ == "__main__":
    unittest.main()
