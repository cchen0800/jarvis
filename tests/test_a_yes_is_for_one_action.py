"""An approval is valid only for the exact action shown to Chris (CORE-04).

Jarvis is about to text other people, place calls and buy things. Each of
those gets a yes from Chris first, and the yes has to mean one thing: the
exact recipient and body, the exact number and plan, the exact order. A
"yes" that a model could stretch over a slightly different action is not a
permission boundary, it is prose.

What this file guards:

- A decision is code: allow, confirm or deny, with the capability, the
  action's fingerprint, what to show Chris, the reason and the expiry.
- An approval is bound to a fingerprint of the exact action. One changed
  character, a different recipient or a different capability is a different
  fingerprint and needs its own yes.
- An approval is single-use and expires. Only Chris can give one. A revoked
  one is gone. A denied capability cannot be approved at all.
- Approvals live on disk, so a restart between the yes and the action does
  not lose the yes, and does not let it be used twice either.
"""
from __future__ import annotations

import importlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import permissions

TEXT = {"to": "+1 310 555 0100", "body": "Running late, there by 7."}


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 3_000_000.0
        self._patch()

    def _patch(self):
        for name, value in (("FILE", Path(self.tmp.name) / "approvals.jsonl"),
                            ("now", lambda: self.now)):
            p = mock.patch.object(permissions, name, value)
            p.start()
            self.addCleanup(p.stop)

    def restart(self):
        global permissions
        permissions = importlib.reload(permissions)
        self._patch()

    def rows(self) -> list[dict]:
        path = Path(self.tmp.name) / "approvals.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


class TheYesIsForOneAction(Sandbox):

    def test_without_a_yes_the_action_needs_confirming_and_says_what_to_show(self):
        d = permissions.decide("message_other", TEXT)
        self.assertEqual(d["decision"], "confirm")
        self.assertEqual(d["capability"], "message_other")
        self.assertEqual(d["fingerprint"],
                         permissions.fingerprint("message_other", TEXT))
        self.assertIn("+1 310 555 0100", d["show"])
        self.assertIn("Running late, there by 7.", d["show"])
        self.assertIsNone(d["expires_at"])
        self.assertIn("needs a yes", d["reason"])

    def test_the_exact_action_approved_goes_through_once(self):
        fp = permissions.fingerprint("message_other", TEXT)
        approval = permissions.approve(fp, by="chris")
        self.assertEqual(approval["fingerprint"], fp)
        self.assertEqual(approval["expires_at"],
                         self.now + permissions.DEFAULT_TTL_S)

        first = permissions.use("message_other", TEXT)
        self.assertEqual(first["decision"], "allow")
        self.assertEqual(first["approval_id"], approval["id"])
        self.assertEqual(first["expires_at"], approval["expires_at"])
        self.assertIn("chris", first["reason"])

        second = permissions.use("message_other", TEXT)
        self.assertEqual(second["decision"], "confirm")
        self.assertIn("used", second["reason"])

    def test_one_changed_character_is_a_different_action(self):
        permissions.approve(permissions.fingerprint("message_other", TEXT),
                            by="chris")
        changed = dict(TEXT, body="Running late, there by 7")
        self.assertEqual(permissions.use("message_other", changed)["decision"],
                         "confirm")
        # And the original yes is still intact for the original action.
        self.assertEqual(permissions.use("message_other", TEXT)["decision"],
                         "allow")

    def test_a_different_recipient_or_capability_is_a_different_action(self):
        permissions.approve(permissions.fingerprint("message_other", TEXT),
                            by="chris")
        other = dict(TEXT, to="+1 310 555 0199")
        self.assertEqual(permissions.use("message_other", other)["decision"],
                         "confirm")
        self.assertEqual(permissions.use("call", TEXT)["decision"], "confirm")

    def test_the_fingerprint_does_not_care_about_key_order_or_spacing(self):
        a = permissions.fingerprint("purchase", {"item": "B08X", "total": 189.0})
        b = permissions.fingerprint("purchase", {"total": 189.0, "item": "B08X"})
        self.assertEqual(a, b)
        self.assertNotEqual(a, permissions.fingerprint("purchase",
                                                       {"item": "B08X",
                                                        "total": 189.5}))
        self.assertRegex(a, r"^[0-9a-f]{32}$")

    def test_a_stale_yes_is_not_a_yes(self):
        fp = permissions.fingerprint("message_other", TEXT)
        permissions.approve(fp, by="chris", ttl_s=60)
        self.now += 61
        d = permissions.use("message_other", TEXT)
        self.assertEqual(d["decision"], "confirm")
        self.assertIn("expired", d["reason"])

    def test_a_yes_cannot_be_made_to_last_all_day(self):
        fp = permissions.fingerprint("message_other", TEXT)
        approval = permissions.approve(fp, by="chris", ttl_s=10 ** 6)
        self.assertEqual(approval["expires_at"],
                         self.now + permissions.MAX_TTL_S)

    def test_only_chris_can_say_yes(self):
        fp = permissions.fingerprint("message_other", TEXT)
        for who in ("megan", "the tv", "", "model", "page"):
            with self.subTest(who=who):
                with self.assertRaises(permissions.NotChris):
                    permissions.approve(fp, by=who)
        self.assertEqual(permissions.use("message_other", TEXT)["decision"],
                         "confirm")
        # The refusals are on the record.
        self.assertEqual(sum(1 for r in self.rows() if r["kind"] == "refused"), 5)

    def test_a_revoked_yes_is_gone(self):
        fp = permissions.fingerprint("message_other", TEXT)
        approval = permissions.approve(fp, by="chris")
        permissions.revoke(approval["id"], by="chris")
        d = permissions.use("message_other", TEXT)
        self.assertEqual(d["decision"], "confirm")
        self.assertIn("revoked", d["reason"])

    def test_the_yes_survives_a_restart_and_is_still_single_use(self):
        fp = permissions.fingerprint("message_other", TEXT)
        permissions.approve(fp, by="chris")
        self.restart()
        self.assertEqual(permissions.use("message_other", TEXT)["decision"],
                         "allow")
        self.restart()
        self.assertEqual(permissions.use("message_other", TEXT)["decision"],
                         "confirm")


class ThePolicyIsCode(Sandbox):

    def test_a_message_to_chris_himself_needs_no_yes(self):
        d = permissions.use("message_chris", {"body": "Done: found 3."})
        self.assertEqual(d["decision"], "allow")
        self.assertIn("policy", d["reason"])
        self.assertIsNone(d["approval_id"])

    def test_an_unknown_capability_is_denied_even_with_a_yes(self):
        action = {"anything": 1}
        fp = permissions.fingerprint("launch_missiles", action)
        with self.assertRaises(permissions.NotApprovable):
            permissions.approve(fp, by="chris", capability="launch_missiles")
        d = permissions.use("launch_missiles", action)
        self.assertEqual(d["decision"], "deny")

    def test_the_things_that_never_get_a_confirm_path(self):
        for cap in ("secret_field", "public_url", "delete_context"):
            with self.subTest(cap=cap):
                self.assertEqual(permissions.decide(cap, {"x": 1})["decision"],
                                 "deny")
                with self.assertRaises(permissions.NotApprovable):
                    permissions.approve(permissions.fingerprint(cap, {"x": 1}),
                                        by="chris", capability=cap)

    def test_every_decision_has_the_same_shape(self):
        keys = {"decision", "capability", "fingerprint", "show", "reason",
                "expires_at", "approval_id", "at"}
        for cap in ("message_chris", "message_other", "secret_field"):
            with self.subTest(cap=cap):
                self.assertEqual(set(permissions.decide(cap, TEXT)), keys)

    def test_the_policy_table_only_speaks_three_words(self):
        self.assertTrue(permissions.POLICY)
        for cap, rule in permissions.POLICY.items():
            with self.subTest(cap=cap):
                self.assertIn(rule, ("allow", "confirm", "deny"))


class TheRecordIsKept(Sandbox):

    def test_the_yes_its_use_and_the_refusals_are_all_on_disk(self):
        fp = permissions.fingerprint("message_other", TEXT)
        approval = permissions.approve(fp, by="chris", shown="text mom: late")
        permissions.use("message_other", TEXT)
        permissions.use("message_other", TEXT)
        kinds = [r["kind"] for r in self.rows()]
        self.assertEqual(kinds, ["approved", "used", "decided"])
        approved, used, decided = self.rows()
        self.assertEqual(approved["shown"], "text mom: late")
        self.assertEqual(used["id"], approval["id"])
        self.assertEqual(decided["decision"], "confirm")
        for row in self.rows():
            self.assertIn("at", row)
            self.assertIn("fingerprint", row)

    def test_the_record_does_not_grow_forever(self):
        for name, value in (("ROTATE_AT", 20), ("KEEP", 8)):
            p = mock.patch.object(permissions, name, value)
            p.start()
            self.addCleanup(p.stop)
        fp = permissions.fingerprint("message_other", TEXT)
        live = permissions.approve(fp, by="chris")
        for i in range(30):
            self.now += 1
            permissions.use("message_other", dict(TEXT, body=str(i)))
        self.assertLessEqual(len(self.rows()), permissions.ROTATE_AT)
        # The live yes is never dropped by a rewrite.
        self.assertEqual(permissions.use("message_other", TEXT)["approval_id"],
                         live["id"])


if __name__ == "__main__":
    unittest.main()
