"""The hands: keys, a click at a point, a photo, a wait, a find, a running
scroll, zoom. See design/BROWSER.md.

Nothing here reaches a screen. What is tested is the room's side of each
act: the body it sends, the gate it applies before sending, and the shape it
hands back from the appliance's answer. The screen's side is proved by
`tools/hands_spike.py` and `tools/panel_e2e.py`, which need a stage.
"""
import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, permissions, stage
from homectl.pilot import ceremony, policy

# The real act, held before any test patches the name: a fake that calls
# `stage.act` after patching it is calling itself.
_REAL_ACT = stage.act


def _panel_up(url="https://example.com/page"):
    stage.show("panel", {"src": url})
    server._PANEL_TEXT.update({"url": url, "at": 1.0, "elements": [
        {"ref": "ref_1", "kind": "link", "label": "Read more", "where": "content",
         "area": 100, "top": 10, "left": 10, "href": "", "onscreen": True}]})


def _answer(act_id_offset=0, **fields):
    """Pretend the appliance answered the act the room is about to send."""
    def fake_act(payload):
        snap = _REAL_ACT(payload)
        got = dict(fields, id=snap["act"]["id"])
        # `_act` clears the slot after calling stage.act, so answer on a
        # thread that lands a moment later, the way the screen does.
        def land():
            with server._CLICK_LOCK:
                server._CLICK["result"] = got
        threading.Timer(0.05, land).start()
        return snap
    return fake_act


class KeyTests(unittest.TestCase):
    def setUp(self):
        _panel_up()

    def test_nothing_to_press_is_refused_before_the_screen_is_asked(self):
        out = server._panel_key({})
        self.assertFalse(out["ok"])
        self.assertIn("keys", out["why"])

    def test_a_quick_press_does_not_wait_for_a_read(self):
        with patch.object(stage, "act", _answer(ok=True, pressed=1)):
            out = server._panel_key({"keys": "ArrowLeft", "quick": True})
        self.assertTrue(out["ok"])
        self.assertEqual(out["pressed"], 1)
        self.assertNotIn("landed", out)

    def test_enter_on_his_mail_needs_a_yes(self):
        _panel_up("https://mail.google.com/mail/u/0/")
        out = server._panel_key({"keys": "Enter"})
        self.assertTrue(out.get("needs_confirm"))

    def test_an_arrow_on_his_mail_is_free(self):
        _panel_up("https://mail.google.com/mail/u/0/")
        with patch.object(stage, "act", _answer(ok=True, pressed=1)):
            out = server._panel_key({"keys": "ArrowDown", "quick": True})
        self.assertTrue(out["ok"])

    def test_the_pilot_cannot_press_enter_even_on_an_ordinary_page(self):
        out = server._panel_key({"keys": "Enter", "source": "pilot"})
        self.assertFalse(out["ok"])
        self.assertTrue(out.get("refused"))

    def test_the_pilot_cannot_type_or_edit_through_focused_keys(self):
        for body in ({"text": "secret", "source": "pilot"},
                     {"keys": "Backspace", "source": "pilot"},
                     {"keys": "a", "source": "pilot"}):
            out = server._panel_key(body)
            self.assertFalse(out["ok"])
            self.assertTrue(out.get("refused"))

    def test_checkout_keyboard_activation_requires_the_ceremony(self):
        _panel_up("https://www.amazon.com/checkout/review")
        out = server._panel_key({"keys": "Enter"})
        self.assertFalse(out["ok"])
        self.assertTrue(out.get("needs_ceremony"))

    def test_the_screens_refusal_comes_back_as_its_own_words(self):
        with patch.object(stage, "act", _answer(ok=False, why="that is a password field")):
            out = server._panel_key({"text": "hunter2", "quick": True})
        self.assertFalse(out["ok"])
        self.assertIn("password", out["why"])

    def test_no_panel_is_the_same_refusal_everywhere(self):
        stage.show("idle", {})
        self.assertEqual(server._panel_key({"keys": "a"})["why"],
                         server._panel_shot({})["why"])


class ClickAtTests(unittest.TestCase):
    def setUp(self):
        _panel_up()

    def test_percent_and_fraction_both_land(self):
        self.assertEqual(server._fraction({"x": 50}, "x"), 0.5)
        self.assertEqual(server._fraction({"x": 0.5}, "x"), 0.5)
        self.assertIsNone(server._fraction({}, "x"))
        self.assertEqual(server._fraction({"x": 140}, "x"), 1.0)

    def test_the_gate_reads_the_label_under_the_point_before_clicking(self):
        calls = []
        def fake_act(payload):
            calls.append(payload["do"])
            snap = _REAL_ACT(payload)
            got = {"id": snap["act"]["id"], "ok": True, "label": "Delete forever"}
            threading.Timer(0.05, lambda: server._CLICK.__setitem__("result", got)).start()
            return snap
        with patch.object(stage, "act", fake_act):
            out = server._panel_click_at({"x": 0.5, "y": 0.5})
        self.assertTrue(out.get("needs_confirm"))
        self.assertEqual(out["label"], "Delete forever")
        self.assertEqual(calls, ["peek"], "it must peek and not click")

    def test_a_plain_label_is_clicked_and_reported(self):
        step = {"n": 0}
        sent = []
        def fake_act(payload):
            step["n"] += 1
            sent.append(dict(payload))
            snap = _REAL_ACT(payload)
            got = ({"id": snap["act"]["id"], "ok": True, "label": "Next page"}
                   if payload["do"] == "peek" else
                   {"id": snap["act"]["id"], "ok": True, "clicked": "Next page"})
            threading.Timer(0.05, lambda: server._CLICK.__setitem__("result", got)).start()
            return snap
        with patch.object(stage, "act", fake_act):
            out = server._panel_click_at({"x": 0.5, "y": 0.5, "quick": True})
        self.assertTrue(out["ok"])
        self.assertEqual(out["clicked"], "Next page")
        self.assertEqual(sent[1]["expect"], "Next page")
        self.assertEqual(sent[1]["expect_url"], "https://example.com/page")

    def test_his_money_needs_a_yes_whatever_the_label(self):
        _panel_up("https://www.chase.com/accounts")
        with patch.object(stage, "act", _answer(ok=True, label="Details")):
            out = server._panel_click_at({"x": 0.5, "y": 0.5})
        self.assertTrue(out.get("needs_confirm"))

    def test_a_point_on_checkout_never_accepts_a_boolean_confirm(self):
        _panel_up("https://www.amazon.com/checkout/review")
        with patch.object(stage, "act", _answer(ok=True, label="Continue")):
            out = server._panel_click_at({"x": 0.5, "y": 0.5, "confirm": True})
        self.assertTrue(out.get("needs_ceremony"))


class ResultTests(unittest.TestCase):
    """What the appliance says has to survive the trip, and only that."""

    def test_the_hands_fields_are_carried(self):
        server._act_result({"id": 9, "ok": True, "clicked": "Go", "w": 1280,
                            "h": 850, "ms": 15, "zoom": 1.25, "running": True,
                            "found": [{"ref": "ref_3", "label": "Buy", "kind": "button",
                                       "onscreen": True, "top": 40, "where": "content"}],
                            "options": ["Small", "Large"]})
        got = server._CLICK["result"]
        self.assertEqual(got["clicked"], "Go")
        self.assertEqual((got["w"], got["h"], got["ms"]), (1280, 850, 15))
        self.assertEqual(got["zoom"], 1.25)
        self.assertIs(got["running"], True)
        self.assertEqual(got["found"][0]["ref"], "ref_3")
        self.assertEqual(got["options"], ["Small", "Large"])

    def test_a_photograph_arrives_as_bytes(self):
        import base64
        server._act_result({"id": 10, "ok": True,
                            "jpeg": base64.b64encode(b"\xff\xd8jpeg").decode()})
        self.assertEqual(server._CLICK["result"]["jpeg"], b"\xff\xd8jpeg")

    def test_a_broken_photograph_is_a_failure_not_a_blank(self):
        server._act_result({"id": 11, "ok": True, "jpeg": "%%%not base64%%%"})
        got = server._CLICK["result"]
        self.assertFalse(got["ok"])

    def test_a_nonsense_number_does_not_land(self):
        server._act_result({"id": 12, "ok": True, "w": "wide", "zoom": "big"})
        got = server._CLICK["result"]
        self.assertNotIn("w", got)
        self.assertNotIn("zoom", got)

    def test_each_act_id_gets_its_own_answer(self):
        server._act_result({"id": 901, "ok": True, "clicked": "first"})
        server._act_result({"id": 902, "ok": True, "clicked": "second"})
        self.assertEqual(server._await_act(901, timeout=0.01)["clicked"], "first")
        self.assertEqual(server._await_act(902, timeout=0.01)["clicked"], "second")

    def test_act_ids_carry_a_process_epoch(self):
        first = _REAL_ACT({"do": "note"})["act"]
        second = _REAL_ACT({"do": "note"})["act"]
        self.assertTrue(first["epoch"])
        self.assertEqual(first["epoch"], second["epoch"])
        self.assertGreater(second["id"], first["id"])

    def test_the_stage_remembers_its_act_cursor_across_a_page_reload(self):
        bridge = (Path(__file__).resolve().parent.parent / "ui" / "src"
                  / "bridge.js").read_text()
        self.assertIn("localStorage.getItem(ACT_CURSOR_KEY)", bridge)
        self.assertIn("localStorage.setItem(ACT_CURSOR_KEY", bridge)
        self.assertLess(bridge.index("rememberAct(epoch, a.id)"),
                        bridge.index("act(a)", bridge.index("rememberAct(epoch, a.id)")),
                        "the cursor must be durable before an irreversible act is dispatched")


class PurchasePermissionTests(unittest.TestCase):
    REVIEW_FACTS = ["Review your order", "AA batteries", "Shipping address",
                    "Chris Chen West Los Angeles CA 90025", "Payment method",
                    "Visa ending in 4242", "Delivery", "Arriving Friday",
                    "Order total:", "$20.21", "Place your order"]
    REVIEW = "\n".join(REVIEW_FACTS)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = patch.object(permissions, "FILE", Path(self.tmp.name) / "approvals.jsonl")
        self.file.start()
        _panel_up("http://127.0.0.1:18130/shop")
        server._PANEL_TEXT.update(visible=self.REVIEW, text=self.REVIEW,
                                  elements=[{"ref": "ref_buy", "kind": "button",
                                             "label": "Place your order",
                                             "onscreen": True}])

    def tearDown(self):
        self.file.stop()
        self.tmp.cleanup()

    def test_a_purchase_permission_is_exact_and_single_use(self):
        order = ceremony.read_order(self.REVIEW)
        action = policy.purchase_action("ref_buy", "Place your order",
                                        "http://127.0.0.1:18130/shop", order,
                                        "AA batteries", self.REVIEW_FACTS)
        permissions.approve(permissions.fingerprint("purchase", action),
                            by="chris", capability="purchase", shown="review")
        body = {"ref": "ref_buy", "source": "pilot",
                "permission": {"capability": "purchase", "action": action}}
        def fake_act(payload):
            snap = _REAL_ACT(payload)
            got = ({"id": snap["act"]["id"], "ok": True,
                    "dom": [{"tag": "div", "text": text,
                             "cls": "order-item" if text == "AA batteries" else ""}
                            for text in self.REVIEW_FACTS],
                    "of": len(self.REVIEW_FACTS)}
                   if payload["do"] == "dom" else
                   {"id": snap["act"]["id"], "ok": True,
                    "clicked": "Place your order"})
            threading.Timer(0.05, lambda: server._act_result(got)).start()
            return snap
        with patch.object(stage, "act", fake_act), \
                patch.object(server, "_landed", lambda *a, **k: {}):
            first = server._panel_click(body)
            second = server._panel_click(body)
        self.assertTrue(first["ok"])
        self.assertTrue(second.get("needs_ceremony"))

    def test_purchase_permission_cannot_authorise_another_ceremony_action(self):
        server._PANEL_TEXT["elements"] = [{"ref": "ref_buy", "kind": "button",
                                           "label": "Delete my account",
                                           "onscreen": True}]
        order = ceremony.read_order(self.REVIEW)
        action = policy.purchase_action("ref_buy", "Delete my account",
                                        "http://127.0.0.1:18130/shop", order,
                                        "AA batteries", self.REVIEW_FACTS)
        permissions.approve(permissions.fingerprint("purchase", action),
                            by="chris", capability="purchase", shown="review")
        body = {"ref": "ref_buy", "source": "pilot",
                "permission": {"capability": "purchase", "action": action}}
        with patch.object(server, "_act", return_value={"ok": True,
                           "dom": [{"tag": "div", "text": text,
                                    "cls": "order-item" if text == "AA batteries" else ""}
                                   for text in self.REVIEW_FACTS]}):
            out = server._panel_click(body)
        self.assertFalse(out["ok"])
        self.assertTrue(out.get("needs_ceremony"))


class SelectSafetyTests(unittest.TestCase):
    def test_select_is_disabled_on_checkout(self):
        _panel_up("https://www.amazon.com/checkout/review")
        out = server._panel_select({"ref": "ref_1", "option": "Place order"})
        self.assertFalse(out["ok"])
        self.assertTrue(out.get("refused"))


class CeremonySilenceTests(unittest.TestCase):
    def test_page_audio_is_suspended_by_an_answered_native_act(self):
        _panel_up()
        with patch.object(stage, "act", _answer(ok=True, silent=True)):
            out = server._panel_silence({"on": True, "source": "pilot"})
        self.assertEqual(out, {"ok": True, "silent": True})


class ShotTests(unittest.TestCase):
    def setUp(self):
        _panel_up()

    def test_the_photo_is_kept_for_the_get_route(self):
        with patch.object(stage, "act", _answer(ok=True, jpeg=b"\xff\xd8x" * 100, w=1280, h=850, ms=20)):
            out = server._panel_shot({"width": 1280})
        self.assertTrue(out["ok"])
        self.assertEqual(out["url"], "/stage/panel-shot")
        self.assertEqual(server._PANEL_SHOT["bytes"][:3], b"\xff\xd8x")

    def test_no_bytes_is_no_photo(self):
        with patch.object(stage, "act", _answer(ok=True)):
            out = server._panel_shot({})
        self.assertFalse(out["ok"])


class ScrollAndZoomTests(unittest.TestCase):
    def setUp(self):
        _panel_up()

    def test_a_named_pace_is_a_number_the_screen_can_use(self):
        sent = {}
        def fake_act(payload):
            sent.update(payload)
            return _answer(ok=True, running=True)(payload)
        with patch.object(stage, "act", fake_act):
            out = server._panel_scroll_run({"rate": "slow"})
        self.assertTrue(out["running"])
        self.assertEqual(sent["rate"], server.SCROLL_RATES["slow"])

    def test_stop_is_its_own_act(self):
        sent = {}
        def fake_act(payload):
            sent.update(payload)
            return _answer(ok=True, stopped=True)(payload)
        with patch.object(stage, "act", fake_act):
            out = server._panel_scroll_run({"action": "stop"})
        self.assertEqual(sent["do"], "scroll_stop")
        self.assertTrue(out["stopped"])

    def test_bigger_is_relative_to_where_the_zoom_is(self):
        server._PANEL_ZOOM["level"] = 1.0
        with patch.object(stage, "act", _answer(ok=True, zoom=1.2)):
            out = server._panel_zoom({"level": "bigger"})
        self.assertEqual(out["zoom"], 1.2)
        self.assertEqual(server._PANEL_ZOOM["level"], 1.2)

    def test_a_word_nobody_knows_is_refused(self):
        out = server._panel_zoom({"level": "enormous"})
        self.assertFalse(out["ok"])

    def test_a_missing_answer_says_how_long_it_waited(self):
        with patch.object(server, "CLICK_WAIT_S", 0.1):
            out = server._panel_wait({"text": "x", "seconds": 0.5})
        self.assertFalse(out["ok"])
        self.assertIn("did not answer", out["why"])


class BothDoorsTests(unittest.TestCase):
    """Every hand is reachable from the live session by name, with the same
    body the room's route reads."""

    HANDS = ("stage_key", "stage_click_at", "stage_find", "stage_scroll_to",
             "stage_scroll_run", "stage_wait", "stage_zoom", "stage_select")

    def test_every_hand_is_offered_and_routed(self):
        offered = next(spec["parameters"]["properties"]["action"]["enum"]
                       for group in live.TOOLS
                       for spec in group.get("function_declarations", [])
                       if spec.get("name") == "browse")
        for name in self.HANDS:
            self.assertIn(name, offered)
            route = live._stage_call({"action": name, "value": "x", "ref": "ref_1",
                                      "x": 0.5, "y": 0.5, "keys": "Enter"})
            self.assertIsNotNone(route, name)
            method, path, body = route
            self.assertIn(path, server.ROUTES["POST"], name)

    def test_scroll_for_me_and_stop_are_one_action(self):
        _, _, start = live._stage_call({"action": "stage_scroll_run", "value": "slow"})
        _, _, stop = live._stage_call({"action": "stage_scroll_run", "value": "stop"})
        self.assertEqual(start["action"], "start")
        self.assertEqual(stop["action"], "stop")

    def test_the_text_for_a_key_press_rides_in_value(self):
        _, _, body = live._stage_call({"action": "stage_key", "keys": "Enter",
                                       "value": "otters"})
        self.assertEqual(body["keys"], "Enter")
        self.assertEqual(body["text"], "otters")


class FastLaneTests(unittest.TestCase):
    """The one-word commands never wait on a model while a page is up."""

    def setUp(self):
        _panel_up()
        self.sent = []
        self.p = patch.object(stage, "act", self._fake)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def _fake(self, payload):
        self.sent.append(payload)
        snap = _REAL_ACT(payload)
        got = {"id": snap["act"]["id"], "ok": True, "zoom": 1.2, "running": True,
               "stopped": True}
        threading.Timer(0.05, lambda: server._CLICK.__setitem__("result", got)).start()
        return snap

    def test_bigger_text_is_a_zoom_not_a_model_call(self):
        out = server._fast_intent("make the text bigger", speak=False)
        self.assertEqual(out, "")
        self.assertEqual(self.sent[-1]["do"], "zoom")

    def test_scroll_for_me_starts_a_running_scroll(self):
        out = server._fast_intent("scroll for me", speak=False)
        self.assertEqual(out, "Scrolling.")
        self.assertEqual(self.sent[-1]["do"], "scroll_run")
        self.assertTrue(server._SCROLLING["on"])
        out = server._fast_intent("stop", speak=False)
        self.assertEqual(out, "Okay.")
        self.assertEqual(self.sent[-1]["do"], "scroll_stop")
        self.assertFalse(server._SCROLLING["on"])

    def test_scroll_down_and_back_are_instant(self):
        # A scroll is followed by a read of where it stopped, so the scroll
        # is in the list, not last.
        server._fast_intent("scroll down", speak=False)
        self.assertIn("scroll", [p["do"] for p in self.sent])
        server._fast_intent("go back", speak=False)
        self.assertEqual(self.sent[-1]["do"], "nav")

    def test_no_panel_means_no_lane(self):
        stage.show("idle", {})
        self.assertIsNone(server._fast_intent("scroll down", speak=False))


class NoteAndDomTests(unittest.TestCase):
    def setUp(self):
        _panel_up()

    def test_a_note_is_fire_and_forget(self):
        sent = []
        with patch.object(stage, "act", lambda p: (sent.append(p), _REAL_ACT(p))[1]):
            out = server._panel_note({"text": "reading the board"})
        self.assertTrue(out["ok"])
        self.assertEqual(sent[-1], {"do": "note", "text": "reading the board"})

    def test_dom_needs_a_selector_and_returns_the_shape(self):
        self.assertFalse(server._panel_dom({})["ok"])
        server._act_result({"id": 1, "ok": True, "dom": [
            {"tag": "div", "cls": "tile tile-2 tile-position-1-1", "text": "2",
             "box": {"x": 0.1, "y": 0.2, "w": 0.05, "h": 0.05}}], "of": 1})
        got = server._CLICK["result"]
        self.assertEqual(got["dom"][0]["cls"], "tile tile-2 tile-position-1-1")


if __name__ == "__main__":
    unittest.main()
