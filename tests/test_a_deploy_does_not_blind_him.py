"""A deploy must not take the television away from him.

`watch` and the panel half of `browse` are stripped unless `_has_a_screen()`
says something can hold a video. That answer used to rest entirely on
`stage.last_ack()`, which lives in the server process's memory. Every deploy
restarts that process, and nothing re-acknowledges until a scene CHANGES. So
from the moment of a deploy until somebody happened to put something new on
the screen, Burse had no video tool and no way to know it.

Caught by the exam on 2026-08-31, twice in a row against a stage frozen on the
OS scene at version 205:

    "hey jarvis, put on some youtube"      -> "YouTube's up. It's loaded."
    "hey jarvis, put on some skateboarding" -> "Skating podcast is on."

Nothing moved either time. The file's own comment predicted this exactly: "a
tool that is not there when it SHOULD be is just as bad, and quieter, because
the model substitutes instead of refusing."

The appliance writes `status.json` every three seconds and that file outlives
a restart, which is the half of the answer the ack could never give.
"""
import json
import time
import unittest
from unittest import mock

from homectl import live


class TheApplianceHeartbeatCountsTests(unittest.TestCase):

    def _drawing(self, row):
        """Run _appliance_is_drawing against a status.json we control."""
        payload = json.dumps(row) if row is not None else None

        def read_text():
            if payload is None:
                raise FileNotFoundError("no status.json")
            return payload

        path = mock.MagicMock()
        path.__truediv__.return_value = path
        path.read_text = read_text
        with mock.patch.object(live.config, "APP_DIR", path):
            return live._appliance_is_drawing()

    def test_a_fresh_report_is_a_screen(self):
        self.assertTrue(self._drawing({"hosting": True, "at": time.time()}))

    def test_a_restart_does_not_take_the_television_away(self):
        """A deploy restarts the appliance and it takes most of a minute to
        come back. The machine still has a television the whole time.

        The first version of this allowed thirty seconds, and a run started
        twelve seconds after a push got "There's no TV connected to this part"
        and a Spotify podcast from the machine wired to the television.
        """
        self.assertTrue(self._drawing({"hosting": True,
                                       "at": time.time() - 90}))

    def test_a_report_from_yesterday_does_not_count(self):
        """A dead app's last words must not count forever."""
        self.assertFalse(self._drawing({"hosting": True,
                                        "at": time.time() - 86400}))

    def test_an_app_that_is_not_hosting_is_not(self):
        self.assertFalse(self._drawing({"hosting": False, "at": time.time()}))

    def test_no_file_at_all_is_not(self):
        """A laptop with no appliance. This must stay false, or the model gets
        a video tool on a machine with nowhere to play a video."""
        self.assertFalse(self._drawing(None))


class TheToolSurvivesTheRestartTests(unittest.TestCase):

    def test_watch_is_there_with_an_empty_ack_and_a_live_appliance(self):
        """The exact state after a deploy."""
        with mock.patch.object(live, "_appliance_is_drawing", return_value=True), \
             mock.patch("homectl.stage.last_ack", return_value={}), \
             mock.patch("homectl.kiosk.present", return_value=False):
            self.assertTrue(live._has_a_screen())
            names = [f["name"] for g in live.tools_here()
                     for f in g.get("function_declarations", [])]
        self.assertIn("watch", names)

    def test_a_machine_with_no_screen_still_loses_it(self):
        """The MacBook. The strip exists because a tool that is not there is
        the only thing that stops the model reaching for it."""
        with mock.patch.object(live, "_appliance_is_drawing", return_value=False), \
             mock.patch("homectl.stage.last_ack", return_value={}), \
             mock.patch("homectl.kiosk.present", return_value=False):
            self.assertFalse(live._has_a_screen())
            names = [f["name"] for g in live.tools_here()
                     for f in g.get("function_declarations", [])]
        self.assertNotIn("watch", names)

    def test_an_acknowledged_scene_still_counts_on_its_own(self):
        with mock.patch.object(live, "_appliance_is_drawing", return_value=False), \
             mock.patch("homectl.stage.last_ack", return_value={"version": 9}), \
             mock.patch("homectl.kiosk.present", return_value=False):
            self.assertTrue(live._has_a_screen())


if __name__ == "__main__":
    unittest.main()
