"""A slow tool's answer must reach the room even when the session has gone.

Measured 2026-08-31 21:36. Asked what he knew about the ACL:

    21:36:26  live: tool ask_brain(...)
    21:36:27  live: ask_brain is slow; answering now and reporting when it lands
    21:36:31  live: ask_brain finished in the background; delivering its result
    21:36:31  live: could not deliver ask_brain result:
                    sent 1000 (OK); then received 1000 (OK)

Chris heard "Lemme think about it..." and then nothing, ever. Every part of
that worked except the last hop: the question was understood, the brain
answered, and the model's own connection had closed four seconds in.

Going quiet is the failure this house cares about most. The room has a mouth
that does not need Gemini, so the rescue uses it, but only with words worth
hearing: reading a tool result out raw is the other bug in this file, the one
where Burse said "response:ask_brain{result:..." out loud in Chris's own
conversation at 19:28 the same evening.
"""
import unittest
from unittest import mock

from homectl import live


class WhenTheSocketDiesTests(unittest.TestCase):

    def _said(self, out):
        spoken = []

        class FakeThread:
            def __init__(self, target=None, args=(), **kw):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)

        session = live.LiveSession.__new__(live.LiveSession)
        with mock.patch.object(live, "threading") as th, \
             mock.patch("homectl.speech.say",
                        side_effect=lambda t, *a, **k: spoken.append(t)):
            th.Thread = FakeThread
            session._say_it_anyway("ask_brain", out)
        return spoken

    def test_prose_gets_spoken(self):
        said = self._said("Those bearings are in the closet on the top shelf.")
        self.assertEqual(said, ["Those bearings are in the closet on the top shelf."])

    def test_a_wrapped_result_gets_spoken(self):
        """Tools.run wraps everything as {"result": ...}."""
        said = self._said({"result": "Your ACL rehab is at week nine."})
        self.assertEqual(said, ["Your ACL rehab is at week nine."])

    def test_a_say_field_gets_spoken(self):
        said = self._said({"result": {"say": "The page is put away."}})
        self.assertEqual(said, ["The page is put away."])

    def test_machine_state_is_never_read_out(self):
        """The other bug in this file, and the reason for the guard.

        A dictionary of ids and flags spoken aloud is how Burse came to say
        "response:ask_brain{result:The user has not explicitly mentioned..."
        in the bedroom.
        """
        self.assertEqual(self._said({"result": {"ok": True, "version": 91,
                                                "id": "abc"}}), [])

    def test_nothing_at_all_stays_quiet(self):
        self.assertEqual(self._said({}), [])
        self.assertEqual(self._said(""), [])
        self.assertEqual(self._said(None), [])

    def test_an_essay_is_not_spoken_at_a_man_who_stopped_listening(self):
        """The turn is over and he has moved on. A paragraph arriving out of
        nowhere is worse than the silence it replaces."""
        self.assertEqual(self._said("word " * 300), [])

    def test_the_speech_layer_failing_does_not_take_the_session_with_it(self):
        """Run it on this thread so a raise would actually reach the test."""
        class Now:
            def __init__(self, target=None, args=(), **kw):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)

        session = live.LiveSession.__new__(live.LiveSession)
        with mock.patch.object(live, "threading") as th, \
             mock.patch("homectl.speech.say", side_effect=RuntimeError("no audio")):
            th.Thread = Now
            session._say_it_anyway("ask_brain", "the bearings are in the closet")


if __name__ == "__main__":
    unittest.main()
