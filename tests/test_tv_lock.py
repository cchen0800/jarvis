"""The television is shared, and that rule kept living in a conversation.

"Don't use the TV, we're watching it" was said three separate times in one day.
Each time it survived exactly as long as the context window holding it, and
each time something took the screen anyway. A switch is a fact that outlives
the sentence.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # must precede actuator imports
from homectl import firetv, tvlock


class TvLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        f = patch.object(tvlock, "FILE", Path(self.dir.name) / "tv-lock.json")
        f.start()
        self.addCleanup(f.stop)
        tvlock._cache, tvlock._mtime = None, -1.0

    # ------------------------------------------------------------ the switch

    def test_unlocked_by_default(self) -> None:
        self.assertFalse(tvlock.locked())

    def test_a_corrupt_file_gives_the_television_back(self) -> None:
        """A stuck lock is a television Chris cannot recover without a
        terminal, and from the couch it looks like a broken TV. Failing open
        is the right direction here, unlike the initiative ceiling."""
        tvlock.FILE.write_text("{ this is not json")
        tvlock._cache, tvlock._mtime = None, -1.0
        self.assertFalse(tvlock.locked())

    def test_an_expiry_lifts_itself(self) -> None:
        tvlock.lock(hours=1)
        self.assertTrue(tvlock.locked())
        with patch("homectl.tvlock.time.time",
                   return_value=tvlock.state()["until"] + 1):
            self.assertFalse(tvlock.locked())

    def test_open_ended_is_the_default(self) -> None:
        """A film has no fixed length. A lock that lifts itself mid-way is a
        surprise; one he has to release is a question he can answer."""
        self.assertIsNone(tvlock.lock(why="watching something")["until"])

    def test_the_reason_survives_so_the_refusal_can_explain_itself(self) -> None:
        tvlock.lock(why="gf is watching")
        self.assertEqual(tvlock.refuse("on")["reason"], "gf is watching")

    # ----------------------------------------------------- the hardware gate

    def test_every_action_that_changes_the_television_is_refused(self) -> None:
        tvlock.lock()
        for name, call in (("on", lambda: firetv.on()),
                           ("jarvis_home", lambda: firetv.jarvis_home()),
                           ("fire_home", lambda: firetv.home()),
                           ("switch_input", lambda: firetv.switch_input("mini")),
                           ("power", lambda: firetv.power(False)),
                           ("volume", lambda: firetv.volume("up")),
                           ("launch", lambda: firetv.launch("youtube"))):
            with self.subTest(action=name):
                out = call()
                self.assertTrue(out.get("locked"), name)
                self.assertFalse(out.get("ok"), name)

    def test_reading_the_television_still_works(self) -> None:
        """He should still be able to ask what is on. Refusing a read would
        make a locked TV indistinguishable from an unreachable one."""
        tvlock.lock()
        self.assertIsInstance(firetv.status(), dict)

    def test_the_refusal_says_how_to_lift_it(self) -> None:
        """A bare failure reads as a broken television rather than a
        deliberate one, and Burse would go looking for a fault."""
        tvlock.lock()
        out = firetv.on()
        self.assertIn("watching", out["why"])
        self.assertIn("tv_lock", out["unlock"])

    def test_unlocking_gives_every_action_back(self) -> None:
        tvlock.lock()
        tvlock.unlock()
        self.assertFalse(firetv.on().get("locked"))

    def test_the_stage_is_not_the_television(self) -> None:
        """The lock is on the hardware, not the screen. The Mini keeps
        rendering, so the room is where he left it when he switches back.
        Blocking stage writes would make a locked TV a frozen one."""
        from homectl import stage
        tvlock.lock()
        out = stage.show("cards", {"cards": [{"headline": "still fine"}]})
        self.assertTrue(out.get("ok", True))
        self.assertEqual(stage.state()["kind"], "cards")

class LockedRouteTests(unittest.TestCase):
    """The hardware guard is not enough on its own: the "on" route answers
    optimistically and hands the work to a thread, so it returned ok:true while
    firetv correctly refused in the background. The hardware was safe and the
    caller was lied to, which is how Burse ends up reporting a screen he never
    touched."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        f = patch.object(tvlock, "FILE", Path(self.dir.name) / "tv-lock.json")
        f.start()
        self.addCleanup(f.stop)
        tvlock._cache, tvlock._mtime = None, -1.0

    def test_no_tv_action_answers_optimistically_while_locked(self) -> None:
        import server
        tvlock.lock(why="watching")
        for act in ("on", "off", "input", "app", "page", "fire_home",
                    "volume_up", "mute"):
            with self.subTest(action=act):
                out = server._tv_action({"action": act, "value": "mini"})
                self.assertTrue(out.get("locked"), act)
                self.assertFalse(out.get("ok"), act)

    def test_status_is_still_answerable_while_locked(self) -> None:
        import server
        tvlock.lock()
        self.assertFalse(server._tv_action({"action": "status"}).get("locked"))


if __name__ == "__main__":
    unittest.main()
