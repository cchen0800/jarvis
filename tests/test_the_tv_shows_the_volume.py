"""The volume bar (Chris, 2026-10-27): "when I adjust the volume, I want to
see that reflected on a TV as well as a confirmation". After a change from
the phone, each TV draws the level it read back (tvos/fx.js, kind volume)."""
import threading
import time
import unittest
from unittest import mock

import server
from homectl import firetv, fx


class TheTvShowsTheVolume(unittest.TestCase):
    def test_the_spec_is_quiet_and_clamped(self):
        spec = fx.volume(142.6, muted=1)
        self.assertEqual({k: spec[k] for k in ("kind", "level", "muted", "quiet")},
                         {"kind": "volume", "level": 100, "muted": True, "quiet": True})
        self.assertRegex(spec["id"], r"^[0-9a-f]{12}$")

    def test_a_dragged_slider_is_one_bar_that_moves(self):
        sent, gate = [], threading.Event()

        def act(payload, timeout=None):
            sent.append(payload["fx"]["level"])
            gate.wait(2)
            return {"ok": True}
        with mock.patch.object(server, "_act", act):
            for level in (10, 20, 30, 40):
                server._volume_bar("bedroom", level)
            gate.set()
            end = time.time() + 3
            while server._VOLUME_BAR["bedroom"] is not None and time.time() < end:
                time.sleep(0.01)
        self.assertEqual(sent, [10, 40], "the first, then only the newest")

    def test_the_bedroom_tv_says_where_the_level_landed(self):
        self.assertIsNotNone(firetv.on_level, "server.py listens for the level")
        got = []
        with mock.patch.object(firetv, "on_level", got.append):
            firetv._landed(26, 100)
            firetv._landed(7, 15)
        self.assertEqual(got, [26, 47])

    def test_a_bar_that_fails_never_breaks_the_volume(self):
        with mock.patch.object(firetv, "on_level", mock.Mock(side_effect=OSError("down"))):
            firetv._landed(5, 100)      # no raise

    def test_the_living_room_draws_the_level_the_tv_said(self):
        shown = []
        with mock.patch.object(server.livingtv, "has_volume", return_value=True), \
                mock.patch.object(server.livingtv, "volume_set",
                                  return_value={"ok": True, "volume": {"level": 12, "max": 15, "muted": False}}), \
                mock.patch.object(server, "_volume_bar", lambda room, level, muted=False: shown.append((room, round(level), muted))):
            code, _ = server._living_volume("/api/actions", "POST", b'{"actions":[{"type":"volume","level":80}]}')
        self.assertEqual(code, 200)
        self.assertEqual(shown, [("living", 80, False)])


if __name__ == "__main__":
    unittest.main()
