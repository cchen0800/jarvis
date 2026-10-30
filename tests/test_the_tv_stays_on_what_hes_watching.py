"""Chris, 2026-09-19: "jarvis keeps switching the tv away from the native
youtube netflix apps to hdmi 2."

Powering on a television is not a request for Jarvis, and neither is a card he
decided to paint. The input moves for two things only: Chris saying so, and
Chris pressing it in the app. Everything else updates the stage and lets him
carry on watching.

The rule lived in exactly one place before this (the wake word), so every other
door into the room still took the screen. These tests hold each door shut.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports
from homectl import devmode, firetv


class WhoseScreenIsIt(unittest.TestCase):
    """firetv.his_screen() is the one definition. Everything else asks it."""

    def setUp(self) -> None:
        devmode.reset()

    def _tv(self, *, lit, on_input):
        return (patch.object(firetv, "awake", return_value=lit),
                patch.object(firetv, "current_input", return_value=on_input))

    def test_a_native_app_is_his(self) -> None:
        """Netflix and YouTube run on the Fire TV itself, so there is no HDMI
        session at all and current_input() answers None. That is the case the
        room kept getting wrong: no input read as no one watching."""
        with patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "current_input", return_value=None):
            self.assertTrue(firetv.his_screen())

    def test_another_socket_is_his(self) -> None:
        with patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "current_input", return_value=firetv.HDMI["hdmi1"]):
            self.assertTrue(firetv.his_screen())

    def test_the_mini_is_not_his(self) -> None:
        with patch.object(firetv, "awake", return_value=True), \
             patch.object(firetv, "current_input", return_value=firetv.MINI_HW):
            self.assertFalse(firetv.his_screen())

    def test_a_dark_panel_is_not_his(self) -> None:
        """Behind a black screen the input is stale state, not something he is
        looking at. Claiming it is how the room comes back at all."""
        with patch.object(firetv, "awake", return_value=False), \
             patch.object(firetv, "current_input", return_value=None):
            self.assertFalse(firetv.his_screen())

    def test_an_unreachable_tv_is_unknown_not_busy(self) -> None:
        """Guessing "busy" from an adb hiccup would lock Jarvis out of his own
        screen with no way back, and the failure would be silent."""
        with patch.object(firetv, "awake", return_value=None):
            self.assertFalse(firetv.his_screen())


class TheInputStaysPut(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        firetv.power(True)
        devmode.tv(app="netflix", input=None)     # he is watching Netflix

    def test_an_unasked_switch_is_refused(self) -> None:
        out = firetv.switch_input("mini")
        self.assertTrue(out["held"])
        self.assertFalse(out["ok"])
        self.assertIsNone(devmode.snapshot()["tv"]["input"])

    def test_asking_moves_it(self) -> None:
        """The app's buttons and his own words come through here. If this
        stopped working he could not get his screen back at all."""
        out = firetv.switch_input("mini", asked=True)
        self.assertTrue(out["ok"])
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.MINI_HW)

    def test_the_refusal_says_how_to_move_it(self) -> None:
        """A bare failure reads as a broken television. This one names the two
        doors that still work."""
        out = firetv.switch_input("mini")
        self.assertIn("app", out["move_it"])
        self.assertFalse(out["retry"])

    def test_opening_a_page_does_not_take_the_tv_either(self) -> None:
        # With the kiosk live. Retired, the page is refused before the input
        # is touched at all (tests/test_a_retired_page_does_not_take_the_tv.py).
        from homectl import kiosk
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(kiosk, "ENABLED", True), \
             patch.object(firetv, "his_screen", return_value=True), \
             patch.object(firetv, "_launch_kiosk") as launch:
            out = firetv.show_page("http://127.0.0.1/x")
        self.assertTrue(out["held"])
        launch.assert_not_called()

    def test_turn_the_tv_on_still_lands_on_the_mini(self) -> None:
        """"TV on" means wake AND land on the Mini. It is always a person
        asking, so it is never held: a TV stuck on a dead input would be a
        worse bug than the one this fixes."""
        self.assertEqual(firetv.on()["input"], "hdmi 2 (the Mac Mini)")
        self.assertEqual(devmode.snapshot()["tv"]["input"], firetv.MINI_HW)


class TheRoomLeavesItAlone(unittest.TestCase):
    """The doors in server.py, each of which used to flip the input."""

    def setUp(self) -> None:
        devmode.reset()

    def test_ensure_stage_reports_that_it_did_not_take_the_tv(self) -> None:
        """The caller has to be able to tell Burse. A spoken "it's on the TV"
        over a screen still playing Netflix is worse than saying nothing."""
        import server
        with patch.object(server.firetv, "his_screen", return_value=True), \
             patch.object(server.firetv.devmode, "faking", return_value=False), \
             patch.object(server, "_tv_acted") as acted:
            got = server._ensure_stage()
        self.assertFalse(got["took_tv"])
        acted.assert_not_called()   # nothing was touched, so nothing is stamped

    def test_ensure_stage_takes_the_tv_when_chris_asked(self) -> None:
        import server
        with patch.object(server.firetv, "switch_input",
                          return_value={"ok": True}) as switch, \
             patch.object(server.kiosk, "alive", return_value=True), \
             patch.object(server, "_tv_acted"):
            got = server._ensure_stage(asked=True)
        self.assertTrue(got["took_tv"])
        self.assertTrue(switch.call_args.kwargs["asked"])

    def test_a_card_burse_paints_does_not_move_the_input(self) -> None:
        """This is the second half of the complaint. The wake word already
        refused to take a screen he was using, and then the very next thing
        Burse displayed took it anyway."""
        import server
        with patch.object(server, "_ensure_stage",
                          return_value={"took_tv": False,
                                        "why": "he is watching"}) as ensure:
            out = server._stage_show({"kind": "face"})
        self.assertTrue(out["tv_held"])
        self.assertIn("Do not say it is on the television", out["say"])
        self.assertFalse(ensure.call_args.kwargs.get("asked", False))

    def test_going_home_from_the_app_still_moves_the_input(self) -> None:
        import server
        with patch.object(server, "_ensure_stage",
                          return_value={"took_tv": True, "why": ""}) as ensure:
            server._stage_home(wake=True, asked=True)
        self.assertTrue(ensure.call_args.kwargs["asked"])

    def test_watching_something_from_the_queue_still_takes_the_tv(self) -> None:
        """The queue exists to put video on the television. Holding it there
        would not be politeness, it would be the feature not working."""
        import server
        with patch.object(server, "_ensure_stage",
                          return_value={"took_tv": True, "why": ""}) as ensure, \
             patch.object(server.tvqueue, "play_url",
                          return_value="https://youtu.be/x"), \
             patch.object(server, "_queue_landed", return_value={"ok": False}), \
             patch.object(server.tvqueue, "now", return_value=None), \
             patch.object(server.tvqueue, "label", return_value="a video"), \
             patch.object(server.tvqueue, "items", return_value=[]):
            server._queue_play({"url": "https://youtu.be/x"})
        self.assertTrue(ensure.call_args.kwargs["asked"])

    def test_the_app_input_buttons_count_as_asking(self) -> None:
        import server
        with patch.object(server.firetv, "switch_input",
                          return_value={"ok": True}) as switch:
            server._tv_action({"action": "input", "value": "hdmi1"})
        self.assertTrue(switch.call_args.kwargs["asked"])


class TurningTheTvOnIsNotARequest(unittest.TestCase):
    """The watcher that caused this. It polled every 5 s and, the moment the
    TV came on by any means, flipped it to HDMI 2 and put his face up."""

    def _one_wake(self, watching: bool, kind: str = "idle"):
        """Drive the watcher through exactly one off -> on edge, then stop it.

        The sleeps in order: the poll before the "off" reading, the poll before
        the "on" reading, the settle after the edge, and the poll that never
        finishes. StopIteration on the last one is how the loop ends.
        """
        import server
        seen = {"stage": 0}
        with patch.object(server.firetv, "his_screen", return_value=watching), \
             patch.object(server, "_ensure_stage") as ensure, \
             patch.object(server, "_TV_ACT_AT", 0.0), \
             patch.object(server.stage, "state", return_value={"kind": kind}), \
             patch.object(server.stage, "show",
                          side_effect=lambda *a, **k: seen.update(
                              stage=seen["stage"] + 1)), \
             patch.object(server, "_tv_observe", side_effect=[None, False, True]), \
             patch.object(server.time, "sleep",
                          side_effect=[None, None, None, StopIteration()]):
            with self.assertRaises(StopIteration):
                server._tv_wake_worker()
        return ensure, seen

    def test_the_wake_watcher_leaves_a_programme_alone(self) -> None:
        ensure, seen = self._one_wake(watching=True)
        ensure.assert_not_called()
        self.assertEqual(seen["stage"], 0, "his face should not replace Netflix")

    def test_the_wake_watcher_still_claims_a_tv_that_came_up_on_the_mini(self) -> None:
        """The protocol is not gone. A TV that wakes onto Jarvis's own input
        still gets his face; only the stealing is gone."""
        ensure, seen = self._one_wake(watching=False)
        ensure.assert_called_once()
        self.assertEqual(seen["stage"], 1)

    def test_night_stays_black_when_the_tv_seems_to_come_on(self) -> None:
        """2026-10-30, 01:31: one bad read of a TV short of memory looked
        like the TV coming on, and Home went up over Night. The screensaver
        lit the bedroom until he woke at 5."""
        ensure, seen = self._one_wake(watching=False, kind="black")
        ensure.assert_not_called()
        self.assertEqual(seen["stage"], 0, "Night's black frame stays")

    def test_the_morning_screen_stays_too(self) -> None:
        ensure, seen = self._one_wake(watching=False, kind="morning")
        ensure.assert_not_called()
        self.assertEqual(seen["stage"], 0)


class ANoisyReadIsNotAnOffTv(unittest.TestCase):
    """A TV short of memory can answer without its screen line. That is
    not a dark panel: it is a read to make again."""

    def _read(self, out: str, again):
        with patch.object(firetv.devmode, "faking", return_value=False), \
             patch.object(firetv, "_adb", return_value=out), \
             patch.object(firetv._FAST, "warm"), \
             patch.dict(firetv._MAC, {"learned": True}), \
             patch.object(firetv, "awake", return_value=again) as asked:
            return firetv.read(), asked

    def test_a_missing_screen_line_is_asked_again(self) -> None:
        got, asked = self._read("  mResumedActivity: x\ninputId: HW5\n", again=True)
        asked.assert_called_once()
        self.assertTrue(got["awake"])

    def test_no_answer_the_second_time_is_unknown_not_off(self) -> None:
        got, _ = self._read("", again=None)
        self.assertIsNone(got["awake"])
        self.assertFalse(got["reachable"])

    def test_a_real_off_is_still_off(self) -> None:
        got, asked = self._read("mScreenState=OFF\n", again=True)
        asked.assert_not_called()
        self.assertFalse(got["awake"])


if __name__ == "__main__":
    unittest.main()
