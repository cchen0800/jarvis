"""homectl/basislog.py: the straight line from a parsed sentence to a POST.

Chris says "bench 3x8 at 135" or "weight 178" and by the time it reaches this
module it is already kind plus fields — the model did the parsing, this file
only proves the kind picks the right Basis endpoint, mirrors its fields, and
that a Basis which is down or refuses never raises, because the whole point
is a tool result the model can say out loud instead of a crash that drops
the turn.
"""
from __future__ import annotations

import io
import json
import unittest
import urllib.error
from unittest import mock

import tests.support  # noqa: F401
from homectl import basislog, config


def _sent_via(monkeypatch_target):
    """Capture (path, form) pairs without touching the network."""
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append((req.full_url, req.data))
        return io.BytesIO(json.dumps({"ok": True}).encode())

    return calls, fake_urlopen


class EachKindHitsItsOwnEndpointTests(unittest.TestCase):

    def setUp(self):
        self.calls, fake = _sent_via(None)
        self.patch = mock.patch("urllib.request.urlopen", fake)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def _form(self, i=0):
        import urllib.parse
        url, data = self.calls[i]
        return url, dict(urllib.parse.parse_qsl(data.decode()))

    def test_weight_posts_to_the_weight_endpoint(self):
        basislog.log_weight(178.4)
        url, form = self._form()
        self.assertTrue(url.endswith("/api/weight"))
        self.assertEqual(form["weight_lb"], "178.4")

    def test_a_set_carries_the_lift_fields(self):
        basislog.log_set("Leg Press", weight_lb=180, reps=9, rir=2, letter="b")
        url, form = self._form()
        self.assertTrue(url.endswith("/api/sets"))
        self.assertEqual(form["exercise"], "Leg Press")
        self.assertEqual(form["weight_lb"], "180")
        self.assertEqual(form["reps"], "9")
        self.assertEqual(form["letter"], "B")

    def test_a_bodyweight_set_has_no_weight_at_all(self):
        basislog.log_set("Pull-up", reps=8)
        _, form = self._form()
        self.assertNotIn("weight_lb", form)

    def test_a_meal_carries_note_and_type(self):
        basislog.log_meal("burrito", "lunch")
        url, form = self._form()
        self.assertTrue(url.endswith("/api/meals"))
        self.assertEqual(form["note"], "burrito")
        self.assertEqual(form["meal_type"], "lunch")

    def test_sleep_carries_hours(self):
        basislog.log_sleep(6.5)
        url, form = self._form()
        self.assertTrue(url.endswith("/api/sleep"))
        self.assertEqual(form["hours"], "6.5")

    def test_a_drink_defaults_to_one(self):
        basislog.log_drink()
        _, form = self._form()
        self.assertEqual(form["count"], "1")

    def test_knee_carries_both_scores(self):
        basislog.log_knee(during=4, next_am=2, note="felt weak")
        url, form = self._form()
        self.assertTrue(url.endswith("/api/knee"))
        self.assertEqual(form["during"], "4")
        self.assertEqual(form["next_am"], "2")
        self.assertEqual(form["note"], "felt weak")

    def test_run_dispatches_by_kind(self):
        basislog.run({"kind": "drink", "count": 2})
        _, form = self._form()
        self.assertEqual(form["count"], "2")

    def test_a_made_up_kind_names_the_real_ones(self):
        out = basislog.run({"kind": "mood"})
        self.assertIn("mood", out["error"])
        self.assertIn("weight", out["kinds"])
        self.assertEqual(len(self.calls), 0)

    def test_the_base_url_is_the_live_port_by_default(self):
        with mock.patch.dict(config.ENV):
            config.ENV.pop("BASIS_URL", None)
            basislog.log_drink(1)
        url, _ = self._form()
        self.assertTrue(url.startswith("http://127.0.0.1:8791/"))

    def test_the_base_url_is_configurable(self):
        with mock.patch.dict(config.ENV, {"BASIS_URL": "http://127.0.0.1:9999"}):
            basislog.log_drink(1)
        url, _ = self._form()
        self.assertTrue(url.startswith("http://127.0.0.1:9999/"))


class BasisRefusesOrIsDownTests(unittest.TestCase):

    def test_a_down_basis_never_raises(self):
        def refuse(req, timeout=0):
            raise ConnectionRefusedError("nobody home")
        with mock.patch("urllib.request.urlopen", refuse):
            out = basislog.log_weight(178)
        self.assertIn("basis is down", out["error"])

    def test_a_timeout_never_raises(self):
        import socket

        def timeout(req, timeout=0):
            raise socket.timeout("timed out")
        with mock.patch("urllib.request.urlopen", timeout):
            out = basislog.log_sleep(6)
        self.assertIn("basis is down", out["error"])

    def test_basis_saying_no_comes_back_as_words_not_a_crash(self):
        def refuse(req, timeout=0):
            raise urllib.error.HTTPError(
                req.full_url, 400, "bad", {},
                io.BytesIO(b'{"error": "220 reps is a typo"}'))
        with mock.patch("urllib.request.urlopen", refuse):
            out = basislog.log_set("Leg Press", reps=220)
        self.assertIn("typo", out["error"])

    def test_run_of_a_down_basis_still_names_the_kind_that_tried(self):
        def refuse(req, timeout=0):
            raise OSError("network unreachable")
        with mock.patch("urllib.request.urlopen", refuse):
            out = basislog.run({"kind": "knee", "next_am": 3})
        self.assertIn("basis is down", out["error"])


if __name__ == "__main__":
    unittest.main()
