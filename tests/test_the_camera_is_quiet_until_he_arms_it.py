"""The camera sends nothing until he arms it.

On 2026-10-12 the away guess had called Chris out for two days while he sat
in the room, because neither phone on the device list answered, and every
movement reached his Telegram. He asked for the alerts off unless he arms
them. So the guess sends nothing now, and one file decides:

- no `var/cam/armed`, no alert, whatever the guess says
- the file is made by POST /cam/arm, and only an owner reaches that route
- /cam reads the file itself, so the switch on the phone reads back at once
"""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import guard
import server


class TheSwitch(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for patch in (mock.patch.object(guard, "ARMED_FILE", self.root / "armed"),
                      mock.patch.object(server, "CAM_ROOT", self.root)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_it_starts_quiet(self):
        self.assertFalse(guard.armed())
        self.assertFalse(server.cam_report()["armed"])

    def test_arming_is_what_guard_reads(self):
        out = server.cam_arm({"on": True, "delay_s": 0})
        self.assertTrue(out["ok"] and out["armed"])
        self.assertTrue(guard.armed())
        self.assertTrue(server.cam_report()["armed"])

    def test_lockdown_gives_him_a_minute_to_leave(self):
        """2026-12-19: alerts start a minute after the press, so walking out
        of the room does not send the first one."""
        now = time.time()
        out = server.cam_arm({"on": True})
        self.assertAlmostEqual(out["from"], now + server.CAM_EXIT_DELAY_S, delta=2)
        self.assertFalse(guard.armed(now))
        self.assertTrue(guard.armed(now + server.CAM_EXIT_DELAY_S + 1))
        self.assertAlmostEqual(server.cam_report()["armed_from"], out["from"])

    def test_the_phases_follow_the_switch(self):
        self.assertEqual(guard.lockdown_phase(), "off")
        server.cam_arm({"on": True})
        now = time.time()
        self.assertEqual(guard.lockdown_phase(now), "waiting")
        self.assertEqual(guard.lockdown_phase(now + server.CAM_EXIT_DELAY_S + 1), "on")
        server.cam_arm({"on": False})
        self.assertEqual(guard.lockdown_phase(), "off")

    def test_a_file_made_by_hand_arms_at_once(self):
        (self.root / "armed").touch()
        self.assertTrue(guard.armed())

    def test_lockdown_turns_recording_back_on(self):
        (self.root / "off").touch()
        server.cam_arm({"on": True})
        self.assertFalse((self.root / "off").exists())

    def test_disarming_is_quiet_again(self):
        server.cam_arm({"on": True})
        self.assertEqual(server.cam_arm({"on": False}), {"ok": True, "armed": False})
        self.assertFalse(guard.armed())
        self.assertFalse(server.cam_report()["armed"])

    def test_disarming_twice_is_not_an_error(self):
        self.assertTrue(server.cam_arm({"on": False})["ok"])
        self.assertTrue(server.cam_arm({})["ok"])
        self.assertFalse(guard.armed())

    def test_the_phone_reads_the_file_not_a_stale_status(self):
        """status.json is up to five seconds behind the press."""
        (self.root / "status.json").write_text('{"armed": false, "recording": true}')
        server.cam_arm({"on": True})
        self.assertTrue(server.cam_report()["armed"])


class TheLoop(unittest.TestCase):
    """The away guess used to be the trigger. It must not be one now."""

    def test_the_alert_asks_armed_and_not_the_guess(self):
        source = Path(guard.__file__).read_text()
        self.assertIn("if armed(now) and may_alert(", source)
        self.assertNotIn("if away and may_alert(", source)


class WhoMayArm(unittest.TestCase):

    def test_the_route_exists(self):
        self.assertIn("/cam/arm", server.ROUTES["POST"])

    def test_a_guest_remote_cannot_arm_the_bedroom(self):
        for role in server.GUEST_ROLES:
            self.assertNotIn("/cam/arm", server.allowed_paths(role))


if __name__ == "__main__":
    unittest.main()


class TheMessages(unittest.TestCase):

    def test_the_clip_is_a_link_he_can_open(self):
        """A bare "...-0800.mp4" was read by Telegram as a web address."""
        text = guard.alert_text("1:08 PM", [Path("2026-12-19_13-01-27-0800.mp4")])
        self.assertIn("/cam/clip?name=2026-12-19_13-01-27-0800.mp4", text)
        self.assertTrue(text.split("Clip: ")[1].startswith("https://"))

    def test_lockdown_says_when_it_starts_and_ends(self):
        self.assertIn("is on", guard.lockdown_change("waiting", "on"))
        self.assertIn("is off", guard.lockdown_change("on", "off"))
        self.assertIn("is off", guard.lockdown_change("waiting", "off"))

    def test_pressing_it_again_is_not_off(self):
        """A second press starts a new minute to leave. It must not say
        "Lockdown is off" while the bedroom is still watched."""
        self.assertEqual(guard.lockdown_change("on", "waiting"), "")
        self.assertEqual(guard.lockdown_change("off", "waiting"), "")
