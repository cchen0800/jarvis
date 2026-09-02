"""The bearings were filed nine times, and finding them took a brain.

Between 2026-08-31 21:31 and 2026-09-01 the inbox gained "spare skateboard
bearings are on the top shelf of the closet" nine times under four word
orders. The voice model files by reflex, which Chris asked for; the cost was
the same fact over and over. And getting a fact back out was ask_brain: a
model reading files. Two fixes: remember dedupes on word overlap within a
week, and recall searches the inbox and journals locally, no model.
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import tests.support  # noqa: F401
from homectl import journal, live


class _Inbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patch = mock.patch.object(journal, "_root", lambda: self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def inbox(self) -> list[str]:
        try:
            return [l for l in (self.root / "inbox.md").read_text().splitlines()
                    if l.startswith("- [")]
        except FileNotFoundError:
            return []


class DedupeTests(_Inbox):

    def test_the_same_fact_in_other_words_is_filed_once(self):
        first = journal.remember("Spare skateboard bearings are in the closet on the top shelf.")
        self.assertTrue(first["ok"])
        self.assertFalse(first.get("already"))
        again = journal.remember("Spare skateboard bearings are located on the top shelf in the closet.")
        self.assertTrue(again["already"])
        self.assertIn("not filed twice", again["note"])
        self.assertEqual(len(self.inbox()), 1)

    def test_a_changed_number_is_new_news(self):
        journal.remember("Aaron owes Chris $60 for the August internet bill.")
        out = journal.remember("Aaron owes Chris $1125.63 for the move-in split.")
        self.assertFalse(out.get("already"))
        self.assertEqual(len(self.inbox()), 2)

    def test_a_week_later_it_may_be_said_again(self):
        old = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 9 * 86400))
        (self.root).mkdir(exist_ok=True)
        (self.root / "inbox.md").write_text(
            journal.INBOX_HEADER + f"- [{old}] The lease ends on March 31, 2027.\n")
        out = journal.remember("The lease ends on March 31, 2027.")
        self.assertFalse(out.get("already"))
        self.assertEqual(len(self.inbox()), 2)

    def test_short_facts_only_match_exactly(self):
        journal.remember("Knee felt good.")
        self.assertFalse(journal.remember("Knee felt bad.").get("already"))
        self.assertTrue(journal.remember("knee felt good").get("already"))


class RecallTests(_Inbox):

    def setUp(self):
        super().setUp()
        journal.remember("Spare skateboard bearings are in the closet on the top shelf.")
        journal.remember("The lease at the West LA apartment ends 2027-03-31.")
        journal.remember("Aaron owes Chris $60 for the August internet bill.")
        (self.root / "journal").mkdir()
        (self.root / "journal" / "2026-08-30.md").write_text(
            "# Journal\n\n## Facts to file\n- Chris skated at Stoner park and the "
            "left knee hit 4 out of 10.\n\n## Open threads\n- The Venmo request to Aaron failed.\n")

    def test_where_did_i_put_it_is_one_local_hop(self):
        out = journal.recall("where did I put my skateboard bearings")
        self.assertEqual(out["hits"][0]["from"], "inbox")
        self.assertIn("top shelf", out["hits"][0]["text"])

    def test_the_journals_are_searched_too(self):
        out = journal.recall("knee skate")
        self.assertTrue(any("4 out of 10" in h["text"] for h in out["hits"]))
        self.assertEqual(out["hits"][0]["from"], "journal")

    def test_nothing_filed_says_so_and_points_at_the_brain(self):
        out = journal.recall("passport")
        self.assertEqual(out["hits"], [])
        self.assertIn("ask_brain", out["note"])

    def test_the_best_match_comes_first(self):
        out = journal.recall("Aaron internet bill")
        self.assertIn("$60", out["hits"][0]["text"])


class DoorsTests(unittest.TestCase):

    def test_the_live_model_is_offered_recall(self):
        names = {f["name"] for g in live.TOOLS
                 for f in g.get("function_declarations", [])}
        self.assertIn("recall", names)
        self.assertIn("recall", live.PERSONA)

    def test_both_doors_reach_the_same_place(self):
        with mock.patch.object(journal, "recall", return_value={"hits": []}) as fn:
            live.Tools()._recall({"query": "bearings"})
        fn.assert_called_once_with("bearings")
        got = []
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: got.append((m, p)) or {}
        h._recall({"query": "lease end"})
        self.assertEqual(got[0], ("GET", "/recall?q=lease%20end"))
        import server
        with mock.patch.object(journal, "recall", return_value={"hits": []}) as fn:
            server.ROUTES["GET"]["/recall"]({"q": "bearings"}, {})
        fn.assert_called_once_with("bearings", 6)


if __name__ == "__main__":
    unittest.main()
