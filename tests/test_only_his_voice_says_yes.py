"""A yes to the pilot comes from Chris, and the server decides the door.

The 2026-10-21 audit traced a hole. The ear posts what the room heard to
/ask, and the fast lane passed every yes to the pilot as "text", the door
that counts as Chris signed in. So any voice in the room, or the TV, could
say yes to a purchase or a mail send. POST /pilot/yes also took `by` and
`speaker` from the body, so any caller could name itself the text door.

What these hold:
- a yes the ear heard has no fingerprint, so it is refused;
- Chris's own signed-in page is the text door, whatever its body says;
- a voice yes counts only from this machine, where the live session posts
  the fingerprint of the exact words;
- a test yes counts only in the dev profile;
- a client cannot name its own door.
"""
from __future__ import annotations

import io
import json
import unittest
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import devmode, voices
from homectl.pilot import act, ceremony, job

CHRIS = "chris@example.com"


class Sink(io.BytesIO):
    def close(self) -> None:
        pass


def request(method: str, path: str, body: dict | None = None,
            headers: dict | None = None, peer: str = "127.0.0.1") -> tuple[int, dict]:
    raw = json.dumps(body).encode() if body is not None else b""
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(raw)
    h.request_version = "HTTP/1.1"
    h.requestline = f"{method} {path} HTTP/1.1"
    h.command = method
    h.path = path
    # The ear and the live session carry the token, as every caller here does.
    sent = {"Authorization": f"Bearer {server.TOKEN}"} if server.TOKEN else {}
    h.headers = dict({"Content-Length": str(len(raw))} if raw else {},
                     **sent, **(headers or {}))
    h.client_address = (peer, 5555)
    h.close_connection = False
    h.server = None
    h._handle(method)
    head, _, out = h.wfile.getvalue().partition(b"\r\n\r\n")
    status = int(head.decode("latin-1").split("\r\n")[0].split(" ", 2)[1])
    return status, json.loads(out)


class Waiting(unittest.TestCase):
    """A pilot job holding a question open, with nothing real behind it."""

    def setUp(self) -> None:
        self.job = job._new("buy batteries", "amazon")
        self.job["waiting"] = {"question": "Place it?", "total": 12.99,
                               "needs_amount": False, "since": 0.0,
                               "answer": None, "why": "", "page_silent": True}
        job._CUR = self.job
        for p in (patch.object(job, "_bar", lambda t: None),
                  patch.object(act, "say", lambda *a, **k: {"ok": True}),
                  patch.object(voices, "chris_voice", return_value="voice-chris"),
                  patch.object(voices, "name_of", return_value="")):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, job, "_CUR", None)

    @property
    def answer(self) -> dict:
        return self.job["waiting"]


class TheEarIsNotTheTextDoorTests(Waiting):

    def test_a_yes_the_room_heard_is_refused(self) -> None:
        """What the ear posts to /ask, word for word."""
        out = server._fast_intent("yes place it")
        self.assertEqual(out, "")
        self.assertIs(self.answer["answer"], False)
        self.assertEqual(self.answer["verified_by"], "")
        self.assertIn("fingerprint", self.answer["why"])

    def test_the_ask_route_hears_it_as_a_voice(self) -> None:
        with patch.object(server, "_schedule_room_snapshot_refresh"):
            status, out = request("POST", "/ask",
                                  {"text": "yes", "speak": False})
        self.assertEqual(status, 200)
        self.assertEqual(out["source"], "fast-path")
        self.assertIs(self.answer["answer"], False)

    def test_his_signed_in_page_is_the_text_door(self) -> None:
        server._fast_intent("yes place it", by="text")
        self.assertIs(self.answer["answer"], True)
        self.assertEqual(self.answer["verified_by"], "chris")

    def test_only_an_owner_door_makes_typed_words_text(self) -> None:
        self.assertEqual(server._ask_door({"door": "owner"}), "text")
        for door in ("local", "", "text", None):
            self.assertEqual(server._ask_door({"door": door}), "voice", door)

    def test_a_no_from_anyone_still_closes_it(self) -> None:
        """Refusing is safe from any voice; only the yes needs Chris."""
        server._fast_intent("no")
        self.assertIs(self.answer["answer"], False)


class TheServerNamesTheDoorTests(Waiting):

    def test_a_body_cannot_claim_the_text_door(self) -> None:
        out = server._pilot_yes({"words": "yes", "by": "text"}, door="")
        self.assertFalse(out["yes"])
        self.assertIn("trusted door", out["why"])

    def test_a_process_here_cannot_claim_it_either(self) -> None:
        out = server._pilot_yes({"words": "yes", "by": "text"}, door="local")
        self.assertFalse(out["yes"])

    def test_his_page_is_text_whatever_it_says(self) -> None:
        """A page cannot vouch for a voice; its sign-in is what counts."""
        with patch.object(ceremony, "_spoken_by_chris") as heard:
            out = server._pilot_yes({"words": "yes", "by": "voice",
                                     "speaker": "voice-chris"}, door="owner")
        heard.assert_not_called()
        self.assertTrue(out["yes"])

    def test_the_live_session_brings_the_fingerprint(self) -> None:
        out = server._pilot_yes({"words": "yes", "by": "voice",
                                 "speaker": "voice-chris"}, door="local")
        self.assertTrue(out["yes"])
        self.assertEqual(self.answer["verified_by"], "chris")

    def test_another_voice_from_here_is_refused(self) -> None:
        out = server._pilot_yes({"words": "yes", "by": "voice",
                                 "speaker": "voice-megan"}, door="local")
        self.assertFalse(out["yes"])

    def test_a_voice_from_elsewhere_is_no_door(self) -> None:
        out = server._pilot_yes({"words": "yes", "by": "voice",
                                 "speaker": "voice-chris"}, door="")
        self.assertFalse(out["yes"])

    def test_a_test_yes_counts_only_in_the_dev_profile(self) -> None:
        with patch.object(devmode, "ACTIVE", False):
            out = server._pilot_yes({"words": "yes", "by": "test"}, door="local")
        self.assertFalse(out["yes"])

    def test_the_ceremony_refuses_a_test_yes_outside_dev_too(self) -> None:
        with patch.object(devmode, "ACTIVE", False):
            out = ceremony.answer(self.job, "yes", by="test")
        self.assertFalse(out["yes"])
        self.assertIn("dev profile", out["why"])

    def test_a_test_yes_still_works_for_the_harness(self) -> None:
        """tools/pilot_e2e.py, against a dev server on this machine."""
        out = server._pilot_yes({"words": "yes", "by": "test"}, door="local")
        self.assertTrue(out["yes"])

    def test_a_client_cannot_name_its_own_door(self) -> None:
        """The query is the server's: ?door=owner from here is still local."""
        status, out = request("POST", "/pilot/yes?door=owner",
                              {"words": "yes", "by": "text"})
        self.assertEqual(status, 200)
        self.assertFalse(out["yes"])


class TheDoorTests(unittest.TestCase):
    """Handler._door, from the headers and the peer the server saw."""

    def _door(self, headers: dict, peer: str = "127.0.0.1",
              query: dict | None = None) -> str:
        h = object.__new__(server.Handler)
        h.headers = headers
        h.client_address = (peer, 5555)
        return h._door(query or {})

    def setUp(self) -> None:
        p = patch.object(server, "sso_role",
                         side_effect=lambda e: server.OWNER if e == CHRIS
                         else ("guest" if e else None))
        p.start()
        self.addCleanup(p.stop)
        self.gate = {"X-Forwarded-For": "203.0.113.9", server.SSO_HEADER: CHRIS}

    def test_a_process_on_this_machine_is_local(self) -> None:
        self.assertEqual(self._door({}), "local")

    def test_his_app_on_the_wifi_is_the_owner(self) -> None:
        """It passed the token or a device key to get this far."""
        self.assertEqual(self._door({}, peer="192.168.1.162"), "owner")

    def test_the_remote_through_the_public_door_is_the_owner(self) -> None:
        self.assertEqual(self._door(dict(self.gate, **{"X-Jarvis-Remote": "1"})),
                         "owner")

    def test_his_panel_with_the_token_is_the_owner(self) -> None:
        with patch.object(server, "TOKEN", "t0k"):
            self.assertEqual(self._door(dict(self.gate, Authorization="Bearer t0k")),
                             "owner")

    def test_another_site_with_his_login_is_no_door(self) -> None:
        """The Google cookie rides on a post another site starts."""
        self.assertEqual(self._door(self.gate), "")

    def test_a_guest_is_no_door(self) -> None:
        guest = dict(self.gate, **{server.SSO_HEADER: "aaron@example.com",
                                   "X-Jarvis-Remote": "1"})
        self.assertEqual(self._door(guest), "")


if __name__ == "__main__":
    unittest.main()
