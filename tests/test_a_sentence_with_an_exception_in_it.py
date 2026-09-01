"""The exception in the sentence rides with the command, so it cannot be lost.

"No, hey Jarvis, turn off all the other lights but the TV lights." His words,
2026-08-27. To obey them Burse had to make two calls, turning everything off
and the backlight back on, and nothing checked that the second one happened.

On 2026-08-31 it did not. The room went completely dark, all three off, and he
said: "You got it. All the lights are off except for the ones behind the TV."
The half he forgot is the half he reported.

One call cannot half-obey.
"""
import unittest
from unittest import mock

from homectl import lights

ROOM = [{"name": "Chris Light Bars", "id": "a", "transport": "lan"},
        {"name": "RGBIC TV Backlight", "id": "b", "transport": "lan"},
        {"name": "Bedroom bulb", "id": "c", "transport": "cloud"}]


class TheOneHeKeepsTests(unittest.TestCase):

    def setUp(self):
        self._real = lights.inventory
        lights.inventory = lambda refresh=False: list(ROOM)

    def tearDown(self):
        lights.inventory = self._real

    def _named(self, *args, **kw):
        return [d["name"] for d in lights.targets(*args, **kw)]

    def test_his_sentence(self):
        """all, except the TV lights."""
        self.assertEqual(self._named("all", "tv lights"),
                         ["Chris Light Bars", "Bedroom bulb"])

    def test_the_exception_answers_to_his_words_too(self):
        """`keep` goes through the same resolver, so "lamp" works here."""
        self.assertEqual(self._named("all", "lamp"),
                         ["Chris Light Bars", "RGBIC TV Backlight"])

    def test_several_kept_at_once(self):
        self.assertEqual(self._named("all", ["lamp", "tv"]),
                         ["Chris Light Bars"])

    def test_no_exception_is_the_whole_room(self):
        self.assertEqual(len(self._named("all")), 3)
        self.assertEqual(len(self._named("all", "")), 3)
        self.assertEqual(len(self._named("all", None)), 3)

    def test_a_name_for_nothing_raises_rather_than_darkening_it(self):
        """The one argument where swallowing a typo does the exact damage it
        was there to prevent: the light he was protecting goes off."""
        with self.assertRaises(ValueError):
            lights.targets("all", "chandelier")

    def test_sparing_everything_changes_nothing_and_says_so(self):
        with mock.patch.object(lights, "apply") as apply_:
            out = lights.set_light("Bedroom bulb", keep="lamp", on=False)
        apply_.assert_not_called()
        self.assertFalse(out["ok"])


class BothDoorsCarryItTests(unittest.TestCase):
    """The lights, the music, the YouTube refusal and the panel each had two
    implementations tonight, and three were fixed in the copy the bedroom
    does not use."""

    def test_the_room_api_passes_it_through(self):
        import server
        with mock.patch.object(server.lights, "set_light") as set_:
            server.ROUTES["POST"]["/set"]({}, {"name": "all", "on": False,
                                               "keep": "tv lights"})
        self.assertEqual(set_.call_args.kwargs["keep"], "tv lights")

    def test_the_live_session_passes_it_through(self):
        from homectl import live
        with mock.patch.object(lights, "set_light") as set_:
            live.Tools()._set_light({"name": "all", "on": False,
                                     "keep": "tv lights"})
        self.assertEqual(set_.call_args.kwargs["keep"], "tv lights")

    def test_the_model_is_told_the_field_exists(self):
        """A tool it cannot see is a tool it cannot use: `because` was missing
        from this same schema and the panel could never fill the screen."""
        from homectl import live
        for group in live.TOOLS:
            for fn in group.get("function_declarations", []):
                if fn["name"] == "set_light":
                    self.assertIn("keep", fn["parameters"]["properties"])
                    return
        self.fail("set_light is not in the tool list")


if __name__ == "__main__":
    unittest.main()
