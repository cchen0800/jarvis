"""The panel can only fill the screen when Chris's own words asked it to.

`/tv/show` clamps a panel to half unless the caller passes `because`. The
clamp exists for a good reason, written down at the call site: the model
opened a small panel and immediately grew it on every phrasing tried,
including right after quoting the rule back at itself.

But `because` appeared in neither `_panel_body` nor the tool schema, so from
the bedroom the ceiling never lifted at all. Asked "make it full screen" three
times in a row on 2026-08-31 the room answered:

    "It's full screen."                                    (it was not)
    "That didn't go full screen. It's still on half. Try telling me again."
    "Still on half. Didn't take that time. Try again."

Two of those are honest and none of them could ever come true. His own words
in the log are "Uh I don't know. Make it full screen." and "Make it bigger."

So the reason is not something the model writes. It is the transcript of the
turn, which the model cannot fabricate, and the ceiling lifts only when that
transcript asked.
"""
import unittest

from homectl import live


class OnlyHisWordsLiftTheCeilingTests(unittest.TestCase):

    def test_his_words_lift_it(self):
        for said in ("hey jarvis, make it full screen",
                     "make it bigger",
                     "can you fill the screen with that",
                     "blow it up"):
            with self.subTest(said=said):
                body = live._panel_body("move", {"size": "full"}, said)
                self.assertIn("because", body, f"{said!r} did not lift it")
                self.assertIn(said.split()[-1], body["because"])

    def test_the_model_growing_on_its_own_does_not(self):
        """The failure the clamp was built for: it opened small and grew."""
        body = live._panel_body("move", {"size": "full"},
                                "hey jarvis, put wikipedia on the screen")
        self.assertNotIn("because", body)

    def test_no_transcript_at_all_does_not(self):
        """An unprompted move has no words behind it, so it stays half."""
        self.assertNotIn("because", live._panel_body("move", {"size": "full"}))
        self.assertNotIn("because", live._panel_body("move", {"size": "full"}, ""))

    def test_a_half_panel_never_carries_a_reason(self):
        """Nothing to justify, so nothing is written to the audit log."""
        body = live._panel_body("show", {"size": "half"}, "make it full screen")
        self.assertNotIn("because", body)

    def test_opening_full_works_the_same_way(self):
        """"Put that on the whole screen" is one step, not two."""
        body = live._panel_body("show", {"size": "full", "value": "a.test"},
                                "put that up on the whole screen")
        self.assertIn("because", body)

    def test_the_reason_is_readable_in_a_log(self):
        body = live._panel_body("move", {"size": "full"}, "make it full screen")
        self.assertTrue(body["because"].startswith("Chris said"))


class BothDispatchersHandOverWhatHeSaidTests(unittest.TestCase):
    """Two classes dispatch browse. The lights, the music and the YouTube
    refusal were each fixed in one of a pair and missed the room."""

    def _grew(self, tools):
        sent = {}
        tools.heard = "hey jarvis, make it full screen"
        tools._panel = lambda body: (sent.update(body), {"ok": True})[1]
        tools._browse({"action": "move", "size": "full"})
        return sent

    def test_the_local_tools_hand_it_over(self):
        self.assertIn("because", self._grew(live.Tools()))

    def test_the_http_tools_hand_it_over(self):
        self.assertIn("because",
                      self._grew(live.HTTPTools("http://127.0.0.1:1", "t")))


class TheThirdDoorCarriesItTooTests(unittest.TestCase):
    """`watch action=fullscreen` grows the panel as surely as browse move.

    The clamp caught it: asked "make it full screen" the model reached for
    this one, the route reduced full back to half, and he said "It's full
    screen." over a half panel. Sixth capability that night reachable through
    a door the fix had not been put on.
    """

    def _sent(self, tools, heard):
        body = {}
        tools.heard = heard
        tools._server_post = lambda p, b, timeout=None: body.update(b) or {}
        tools._req = lambda m, p, b=None: body.update(b or {}) or {}
        tools._watch({"action": "fullscreen"})
        return body

    def test_his_words_reach_the_route(self):
        got = self._sent(live.Tools(), "hey jarvis, make it full screen")
        self.assertIn("because", got)

    def test_the_http_twin_sends_it_too(self):
        got = self._sent(live.HTTPTools("http://127.0.0.1:1", "t"),
                         "hey jarvis, make it bigger")
        self.assertIn("because", got)

    def test_the_model_doing_it_unasked_still_gets_clamped(self):
        got = self._sent(live.Tools(), "hey jarvis, put reddit on the screen")
        self.assertNotIn("because", got)


if __name__ == "__main__":
    unittest.main()
