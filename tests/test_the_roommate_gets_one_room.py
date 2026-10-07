"""Aaron has the living room, and nothing else in the apartment.

Chris put him through the same public door on 2026-09-19, which until then
answered a single question: is this address allowed in? Yes meant the whole
app. The bedroom lights, the television, the microphone, /finances, and /cam,
which is two days of his bedroom on tape.

So the gate now answers who, and these tests are the fence. Most of them are
written as "Aaron cannot", because the failure that matters is silent: a new
route, a helpful fallback, a forgotten argument, and he is in the bedroom with
nothing in the code looking wrong.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401
from homectl import config, devmode, lights
import server

AARON = "aaronmhung@gmail.com"
MEGAN = "megannkangg@gmail.com"
CHRIS = "chris@example.com"
# A guest with the television. Nobody holds that role today: Megan did for an
# afternoon and Chris made her an owner instead. The role is still here, so a
# stand-in keeps it honest rather than letting it rot untested.
TV_GUEST = "tvguest@example.com"


# Aaron held the lights-only role until 2026-10-06, when Chris gave him the
# living room remote (tests/test_aaron_has_the_living_room_remote.py). The
# lights-only role is what he falls back to if the remote is taken away, and
# what the next guest gets, so these tests take the remote away first.
_no_remote = patch.object(server, "REMOTE_GUEST_EMAILS", frozenset())


def setUpModule() -> None:
    _no_remote.start()


def tearDownModule() -> None:
    _no_remote.stop()


def _allowed(path: str, who: str) -> bool:
    """The rule as a request through the public door sees it."""
    return server.api_allowed(path, "127.0.0.1", "", proxied=True, sso=who)


class WhoIsAtTheDoor(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._owner = patch.object(server, "sso_emails",
                                   return_value=frozenset({CHRIS, AARON, MEGAN}))
        self._owner.start()

    def tearDown(self) -> None:
        self._owner.stop()

    def test_the_gate_says_who_not_just_whether(self) -> None:
        self.assertEqual(server.sso_role(CHRIS), server.OWNER)
        self.assertEqual(server.sso_role(AARON), server.LIVING_ROOM_GUEST)
        self.assertIsNone(server.sso_role("stranger@example.com"))

    def test_being_on_the_gate_list_does_not_make_him_the_owner(self) -> None:
        """Aaron has to be on the gate's own list to get past Caddy at all.
        An owner-first test would read that as the run of the house."""
        self.assertIn(AARON, server.sso_emails())
        self.assertNotEqual(server.sso_role(AARON), server.OWNER)

    def test_he_is_confined_to_the_living_room(self) -> None:
        self.assertEqual(server.guest_room(server.sso_role(AARON)),
                         config.LIVING_ROOM)
        self.assertIsNone(server.guest_room(server.sso_role(CHRIS)))

    def test_megan_is_an_owner_on_purpose(self) -> None:
        """She had the run of the app before 2026-09-19 because the gate knew
        only yes and no. She has it again now because Chris chose it, which
        is a different thing from never having been asked."""
        self.assertEqual(server.sso_role(MEGAN), server.OWNER)

    def test_a_tv_guest_may_work_the_screen(self) -> None:
        with patch.object(server, "TV_GUEST_EMAILS", frozenset({TV_GUEST})):
            self.assertEqual(server.sso_role(TV_GUEST), server.LIVING_ROOM_AND_TV)
            for path in ("/tv", "/tv/state"):
                self.assertTrue(_allowed(path, TV_GUEST), path)

    def test_a_tv_guest_cannot_watch_the_room_through_it(self) -> None:
        """A photograph of the panel, and the appliance's report of what it
        believes it is showing, are ways of looking into the bedroom rather
        than ways of using a television. Locking the TV is done TO somebody."""
        with patch.object(server, "TV_GUEST_EMAILS", frozenset({TV_GUEST})):
            for path in ("/stage/shot", "/tv/report", "/tv/lock",
                         "/stage/summary", "/queue", "/tv/pop", "/cam"):
                self.assertFalse(_allowed(path, TV_GUEST), path)

    def test_a_tv_guest_is_still_confined_for_lights(self) -> None:
        with patch.object(server, "TV_GUEST_EMAILS", frozenset({TV_GUEST})):
            self.assertEqual(
                server.guest_room(server.sso_role(TV_GUEST)),
                config.LIVING_ROOM,
                "the television is hers to work, not a room to reach into")

    def test_the_roommate_gets_no_television(self) -> None:
        for path in ("/tv", "/tv/state"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_the_page_asks_the_server_what_to_draw(self) -> None:
        """One page, three kinds of viewer. It asks rather than guessing."""
        self.assertEqual(server.whoami(server.sso_role(AARON))["can"], ["lights"])
        with patch.object(server, "TV_GUEST_EMAILS", frozenset({TV_GUEST})):
            self.assertEqual(server.whoami(server.sso_role(TV_GUEST))["can"],
                             ["lights", "tv"])
        self.assertIn("everything", server.whoami(server.OWNER)["can"])
        self.assertTrue(_allowed("/whoami", AARON))

    def test_chris_is_still_the_owner_with_guests_beside_him(self) -> None:
        """The check that matters most when a name is added: adding people
        must never cost Chris his own house."""
        self.assertEqual(server.sso_role(CHRIS), server.OWNER)
        self.assertTrue(server.api_allowed("/cam", "127.0.0.1", "",
                                           proxied=True, sso=CHRIS))


class WhatAaronCannotReach(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self._owner = patch.object(server, "sso_emails",
                                   return_value=frozenset({CHRIS, AARON, MEGAN}))
        self._owner.start()

    def tearDown(self) -> None:
        self._owner.stop()

    def test_not_the_camera(self) -> None:
        """The one that would matter most. Two days of Chris's bedroom."""
        for path in ("/cam", "/cam/snap.jpg", "/cam/clip", "/cam/live.mjpg",
                     "/cam/webrtc", "/cam/report"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_not_the_money(self) -> None:
        for path in ("/finances", "/owes", "/set_balance"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_not_the_television_or_the_stage(self) -> None:
        for path in ("/tv", "/tv/state", "/stage", "/stage/shot", "/queue",
                     "/go_home", "/keys/press"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_not_the_microphone_or_the_brain(self) -> None:
        for path in ("/ask", "/say", "/voices", "/settings", "/settings/set",
                     "/health_log", "/where"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_not_anybody_elses_presets(self) -> None:
        """He shares the looks, which was Chris's call. Sharing them is not
        the same as being able to delete one."""
        for path in ("/presets/delete", "/presets/save", "/presets/reorder",
                     "/presets/capture"):
            self.assertFalse(_allowed(path, AARON), path)

    def test_not_the_app_page_itself(self) -> None:
        """The app's page carries the control token baked in. Handing him the
        page would hand him every route this gate just refused."""
        self.assertFalse(server.page_allowed("127.0.0.1", "", proxied=True,
                                             sso=AARON))
        self.assertTrue(server.page_allowed("127.0.0.1", "", proxied=True,
                                            sso=CHRIS))

    def test_the_bare_address_sends_him_to_his_own_room(self) -> None:
        """He shares the door, so he shares the address. A 403 as his first
        experience of it would just read as broken."""
        import server as s
        self.assertIn("/livingroom", s.GUEST_PATHS)

    def test_a_new_route_is_shut_to_him_until_somebody_opens_it(self) -> None:
        """The list is what he MAY reach, never what he may not. A route
        invented next month is closed without anyone remembering to close it."""
        self.assertFalse(_allowed("/some/route/invented/later", AARON))

    def test_a_stranger_gets_nothing_at_all(self) -> None:
        for path in ("/room", "/set", "/health"):
            allowed = _allowed(path, "stranger@example.com")
            self.assertEqual(allowed, path == "/health", path)


class WhatAaronCanDo(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        lights.clear_claims()
        self._owner = patch.object(server, "sso_emails",
                                   return_value=frozenset({CHRIS, AARON, MEGAN}))
        self._owner.start()

    def tearDown(self) -> None:
        self._owner.stop()

    def test_he_can_work_the_living_room(self) -> None:
        for path in ("/room", "/lights", "/scenes", "/set", "/scene",
                     "/presets/apply", "/livingroom"):
            self.assertTrue(_allowed(path, AARON), path)

    def test_he_gets_the_looks_by_name_and_not_their_insides(self) -> None:
        """/scenes is a name, a label and a sentence. /presets is the same
        looks with the bedroom's light names and TV settings attached, which
        is a description of a room he cannot see."""
        self.assertTrue(_allowed("/scenes", AARON))
        self.assertFalse(_allowed("/presets", AARON))

    def test_his_all_is_the_living_room_and_stops_there(self) -> None:
        lights.set_light("all", on=True)                       # Chris, bedroom
        lights.set_light("all", on=False, room=config.LIVING_ROOM, strict=True)
        for light in lights.inventory(room="bedroom"):
            self.assertTrue(lights.get_state(light["name"])["on"],
                            f"{light['name']} went out when Aaron used his page")

    def test_naming_a_bedroom_light_is_refused_not_granted(self) -> None:
        """Without strict, resolve() helpfully looks in the next room. That
        helpfulness is the hole, so his requests never get it."""
        with self.assertRaises(ValueError):
            lights.resolve("Bedroom bulb", room=config.LIVING_ROOM, strict=True)
        with self.assertRaises(ValueError):
            lights.resolve("light bars", room=config.LIVING_ROOM, strict=True)

    def test_he_cannot_ask_for_every_room(self) -> None:
        with self.assertRaises(ValueError):
            lights.targets("all", room=config.EVERYWHERE, strict=True)

    def test_he_can_switch_the_lamp(self) -> None:
        out = lights.set_light("ikea lamp", on=True,
                               room=config.LIVING_ROOM, strict=True)
        self.assertTrue(out["ok"], out)

    def test_his_readout_is_only_his_room(self) -> None:
        rows = server._room(room=config.LIVING_ROOM)
        self.assertTrue(rows["lights"])
        for row in rows["lights"]:
            self.assertEqual(row["room"], config.LIVING_ROOM, row["name"])

    def test_his_readout_does_not_say_what_is_on_the_bedroom_screen(self) -> None:
        self.assertNotIn("screen", server._room(room=config.LIVING_ROOM,
                                                screen=False))
        self.assertIn("screen", server._room())

    def test_each_room_wears_its_own_look(self) -> None:
        """The page showed the living room as "Night" because the bedroom
        was. One look for the whole flat was a lie once there were two."""
        from homectl import presets, scenes
        presets.apply("night")                                  # the bedroom
        presets.apply("hangout", room=config.LIVING_ROOM)
        self.assertEqual(scenes.current(), "night")
        self.assertEqual(scenes.current("bedroom"), "night")
        self.assertEqual(scenes.current(config.LIVING_ROOM), "living_room_hangout")


if __name__ == "__main__":
    unittest.main()
