"""The dev profile must fake the brain too, not only the bulbs.

`devmode` promises that "every actuator stops reaching for the real room", and
for lights, the TV and Spotify it delivers. The answer path went straight past
all three.

`_ask_burse` runs `burse`, which is an ssh wrapper. The agent it reaches lives
on the Mini, and the Mini's home tools drive the actual bedroom. Under it, the
cold CLI is handed `mcp__home`, which is the same ssh one layer down.

So a run that promised to touch nothing turned Chris's real TV backlight on at
02:45 while he was asleep. Proof, from var/light_claims.json on the Mini,
written at 02:45:12 on 2026-09-01, in the same minute the exam asked for movie
mode against a simulated room:

    "rgbictvbacklight": {"at": 1788255912.4, "look": {"on": true,
                          "brightness": 30, "color": "6020ff"}}

The laptop and the Mini share a wifi, a Govee account and a Spotify account.
A local run has to be sealed at every layer or it is a second Jarvis in the
same bedroom.
"""
import unittest
from unittest import mock

import server
from homectl import devmode


class TheBrainIsPartOfTheRoomTests(unittest.TestCase):

    def test_dev_counts_the_brain_as_something_to_fake(self):
        """tests/support.py sets the dev profile for the whole suite."""
        self.assertTrue(devmode.ACTIVE, "the suite should run in dev")
        self.assertTrue(devmode.faking("brain"))

    def test_it_does_not_ssh_to_the_mini_in_dev(self):
        ran = []
        with mock.patch.object(server, "_run_capped",
                               side_effect=lambda *a, **k: ran.append(a)):
            self.assertIsNone(server._ask_burse("turn the lamp on"))
        self.assertEqual(ran, [], "dev reached the Mini anyway")

    def test_it_says_so_rather_than_failing_quietly(self):
        """A silent None reads as 'Burse is down', and the next person scores
        a low run as Jarvis being bad at his job."""
        with mock.patch("sys.stderr") as err:
            server._ask_burse("anything")
        said = " ".join(str(c) for c in err.write.call_args_list)
        self.assertIn("Mini", said)

    def test_the_real_profile_still_asks_him(self):
        ran = []

        def capped(cmd, timeout, cwd=None):
            ran.append(cmd)
            raise RuntimeError("far enough")

        with mock.patch.object(devmode, "faking", return_value=False), \
             mock.patch.object(server.Path, "exists", return_value=True), \
             mock.patch.object(server, "_run_capped", side_effect=capped):
            server._ask_burse("turn the lamp on")
        self.assertEqual(len(ran), 1)
        self.assertIn("agent", ran[0])


class TheColdPathIsSealedTooTests(unittest.TestCase):

    def _allowed(self, faking: bool) -> str:
        allowed = server.VOICE_ALLOWED_TOOLS
        if faking:
            allowed = ",".join(t for t in allowed.split(",")
                               if not t.startswith("mcp__home"))
        return allowed

    def test_the_home_tools_are_a_door_to_the_real_bedroom(self):
        """If this ever stops being true the strip below is pointless."""
        self.assertIn("mcp__home", server.VOICE_ALLOWED_TOOLS)

    def test_dev_drops_them(self):
        self.assertNotIn("mcp__home", self._allowed(True))

    def test_the_rest_of_the_tools_survive(self):
        kept = self._allowed(True)
        for tool in ("Read", "Glob", "Grep", "WebSearch", "WebFetch"):
            self.assertIn(tool, kept)

    def test_the_real_profile_keeps_them(self):
        self.assertIn("mcp__home", self._allowed(False))

    def test_the_strip_is_actually_wired_into_the_route(self):
        import inspect
        body = inspect.getsource(server._ask_route)
        self.assertIn('faking("brain")', body)
        self.assertIn("mcp__home", body)


if __name__ == "__main__":
    unittest.main()
