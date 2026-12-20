"""Leave home and the master switch (homectl/leavehome.py)."""
import tempfile
import unittest
from pathlib import Path

from homectl import leavehome


def verdict(would_off: bool, because: str | None = "nobody is home") -> dict:
    return {"would_off": would_off, "because": because if would_off else None, "why": "the screensaver is up"}


class Room:
    """A pretend house: who is home, the watch's verdicts, what was turned off."""

    def __init__(self):
        self.home = True
        self.judged = {"bedroom": verdict(False), "living": verdict(False)}
        self.now = 1000.0
        self.tvs, self.lights = [], []
        self.tv_answer = {"ok": True}
        tmp = Path(tempfile.mkdtemp())
        self.flag = tmp / "leave-home-off"
        self.rule = leavehome.Rule(
            home=lambda: self.home, judged=lambda: self.judged,
            tv_off=lambda r: (self.tvs.append(r), self.tv_answer)[1],
            lights_off=lambda r: (self.lights.append(r), {"ok": True})[1],
            clock=lambda: self.now, log=tmp / "log.jsonl", off_flag=self.flag)

    def minutes(self, n: int) -> None:
        for _ in range(n):
            self.rule.tick()
            self.now += 60


class LeavingHome(unittest.TestCase):
    def test_home_does_nothing(self):
        h = Room()
        h.judged = {"bedroom": verdict(True), "living": verdict(True)}
        h.minutes(30)
        self.assertEqual((h.tvs, h.lights), ([], []))

    def test_not_known_does_nothing(self):
        h = Room()
        h.home = None
        h.minutes(30)
        self.assertEqual((h.tvs, h.lights), ([], []))

    def test_waits_before_acting(self):
        h = Room()
        h.home = False
        h.minutes(leavehome.AWAY_WAIT_S // 60)
        self.assertEqual(h.lights, [])
        h.minutes(1)
        self.assertEqual(h.lights, ["bedroom"])

    def test_a_quick_away_and_back_does_nothing(self):
        h = Room()
        h.home = False
        h.minutes(3)
        h.home = True
        h.minutes(1)
        h.home = False
        h.minutes(3)
        self.assertEqual(h.lights, [])

    def test_bedroom_lights_go_once_per_leave(self):
        h = Room()
        h.home = False
        h.minutes(20)
        self.assertEqual(h.lights, ["bedroom"])
        h.home = True
        h.minutes(1)
        h.home = False
        h.minutes(10)
        self.assertEqual(h.lights, ["bedroom", "bedroom"])

    def test_a_tv_in_use_stays_on(self):
        h = Room()
        h.home = False
        h.judged = {"bedroom": verdict(False), "living": verdict(False)}
        h.minutes(20)
        self.assertEqual(h.tvs, [])

    def test_unused_tvs_go_off_and_the_living_room_lights_with_its_tv(self):
        h = Room()
        h.home = False
        h.judged = {"bedroom": verdict(True), "living": verdict(True)}
        h.minutes(leavehome.AWAY_WAIT_S // 60 + 1)
        self.assertEqual(sorted(h.tvs), ["bedroom", "living"])
        self.assertEqual(sorted(h.lights), ["bedroom", "living room"])

    def test_living_lights_stay_when_its_tv_did_not_go_off(self):
        h = Room()
        h.home = False
        h.judged = {"bedroom": verdict(False), "living": verdict(True)}
        h.tv_answer = {"ok": False, "error": "The TV did not turn off."}
        h.minutes(leavehome.AWAY_WAIT_S // 60 + 1)
        self.assertEqual(h.tvs, ["living"])
        self.assertEqual(h.lights, ["bedroom"])

    def test_night_alone_is_not_a_reason(self):
        h = Room()
        h.home = False
        h.judged = {"bedroom": verdict(False), "living": verdict(True, "night")}
        h.minutes(20)
        self.assertEqual(h.tvs, [])

    def test_the_off_switch(self):
        h = Room()
        h.flag.touch()
        h.home = False
        h.judged = {"bedroom": verdict(True), "living": verdict(True)}
        h.minutes(30)
        self.assertEqual((h.tvs, h.lights), ([], []))


class Everything(unittest.TestCase):
    def test_both_tvs_and_both_rooms_lights(self):
        tvs, lights = [], []
        out = leavehome.everything_off(tv_off=lambda r: (tvs.append(r), {"ok": True})[1],
                                       lights_off=lambda r: (lights.append(r), {"ok": True})[1])
        self.assertTrue(out["ok"])
        self.assertEqual(sorted(tvs), ["bedroom", "living"])
        self.assertEqual(sorted(lights), ["bedroom", "living room"])
        self.assertEqual(out["said"], "Everything is off.")

    def test_says_what_missed(self):
        def tv(r):
            if r == "living":
                raise RuntimeError("no answer")
            return {"ok": True}
        out = leavehome.everything_off(tv_off=tv, lights_off=lambda r: {"ok": True})
        self.assertFalse(out["ok"])
        self.assertEqual(out["missed"], ["living tv"])
        self.assertEqual(out["said"], "Off, except the living room TV.")

    def test_just_one_room(self):
        tvs, lights = [], []
        out = leavehome.everything_off(tv_off=lambda r: (tvs.append(r), {"ok": True})[1],
                                       lights_off=lambda r: (lights.append(r), {"ok": True})[1],
                                       rooms=("living",))
        self.assertTrue(out["ok"])
        self.assertEqual((tvs, lights), (["living"], ["living room"]))

    def test_the_route_reads_the_room(self):
        import server
        from unittest import mock
        with mock.patch.object(leavehome, "everything_off", return_value={"ok": True}) as off:
            server._all_off({"room": "bedroom"})
            self.assertEqual(off.call_args.kwargs["rooms"], ("bedroom",))
            server._all_off({})
            self.assertEqual(off.call_args.kwargs["rooms"], leavehome.ROOMS)
            server._all_off({"room": "kitchen"})
            self.assertEqual(off.call_args.kwargs["rooms"], leavehome.ROOMS)

    def test_the_phone_has_both_rows(self):
        from pathlib import Path
        html = (Path(__file__).resolve().parent.parent / "web/remote.html").read_text()
        self.assertIn('id="room-off"', html)
        self.assertIn('id="all-off"', html)


if __name__ == "__main__":
    unittest.main()


class LeavingLocksTheBedroom(unittest.TestCase):
    """Chris, 2026-12-20: Leave home also turns on Lockdown."""

    def house(self, by=None):
        h = Room()
        h.by = by                       # None: Lockdown off; "": a person's
        h.presses = []

        def lock(on):
            h.presses.append(on)
            h.by = leavehome.BY if on else None
            return {"ok": True, "armed": on}
        h.rule.lock, h.rule.lockdown = lock, lambda: h.by
        return h

    def test_away_turns_it_on_once(self):
        h = self.house()
        h.home = False
        h.minutes(leavehome.AWAY_WAIT_S // 60)
        self.assertEqual(h.presses, [])
        h.minutes(30)
        self.assertEqual(h.presses, [True])

    def test_home_turns_off_only_its_own(self):
        h = self.house()
        h.home = False
        h.minutes(10)
        h.home = True
        h.minutes(2)
        self.assertEqual(h.presses, [True, False])
        self.assertIsNone(h.by)

    def test_his_own_lockdown_is_left_alone(self):
        h = self.house(by="")
        h.home = False
        h.minutes(10)
        h.home = True
        h.minutes(2)
        self.assertEqual(h.presses, [])
        self.assertEqual(h.by, "")

    def test_not_known_keeps_it_on(self):
        h = self.house()
        h.home = False
        h.minutes(10)
        h.home = None
        h.minutes(5)
        self.assertEqual(h.presses, [True])

    def test_a_restart_still_knows_it_was_ours(self):
        h = self.house(by=leavehome.BY)  # a fresh rule, the file says ours
        h.minutes(1)
        self.assertEqual(h.presses, [False])

    def test_switched_off_rule_does_nothing(self):
        h = self.house()
        h.flag.touch()
        h.home = False
        h.minutes(20)
        self.assertEqual(h.presses, [])


class TheServerSaysWhoLocked(unittest.TestCase):
    def test_cam_arm_writes_by_and_reads_it_back(self):
        import json
        import server
        from unittest import mock
        root = Path(tempfile.mkdtemp())
        with mock.patch.object(server, "CAM_ROOT", root):
            self.assertIsNone(server._lockdown_by())
            server.cam_arm({"on": True, "delay_s": 0, "by": leavehome.BY})
            self.assertEqual(server._lockdown_by(), leavehome.BY)
            self.assertIn("from", json.loads((root / "armed").read_text()))
            server.cam_arm({"on": True})
            self.assertEqual(server._lockdown_by(), "")
            (root / "armed").write_text("")
            self.assertEqual(server._lockdown_by(), "")
            server.cam_arm({"on": False})
            self.assertIsNone(server._lockdown_by())
