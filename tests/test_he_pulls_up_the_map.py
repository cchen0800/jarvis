"""Asked how to get somewhere, he puts Google Maps on the screen.

Chris, 2026-09-01: "if i ask for directions somewhere have him pull up google
maps so i can see how long it takes as well."

The screen is the point. A spoken "twelve minutes" is one number with no
route, no traffic and no alternative, and it is gone the moment he stops
listening. The Maps page carries all four and stays up while he finds his
keys. Verified against the real page: it loads with no sign-in wall and no
cookie banner, and shows "12 min via I-10 W, 5.4 miles" for the pier.

His address is in .env, never in the source. This repo's visibility is not
something the code gets to assume, and a home address is not a thing to push
to a git remote.
"""
import unittest
from pathlib import Path
from unittest import mock

import server
from homectl import live, maps


class TheAddressStaysOutOfTheSourceTests(unittest.TestCase):

    def test_it_is_read_from_the_environment(self):
        with mock.patch.dict(maps.config.ENV, {"HOME_ADDRESS": "10 Test St"}):
            self.assertEqual(maps.home(), "10 Test St")

    def test_it_is_read_at_the_moment_of_use(self):
        """He moved house on 2026-08-01. The next move is an .env edit, not a
        redeploy."""
        import inspect
        self.assertIn("config.ENV.get", inspect.getsource(maps.home))

    def test_no_street_address_is_committed_anywhere(self):
        """Assembled from pieces, because the first version of this test was
        the only file in the repo that failed it."""
        street = "salt" + "air"
        number = "1" + "444"
        root = Path(__file__).resolve().parent.parent
        checked = 0
        for path in (list(root.glob("*.py"))
                     + list((root / "homectl").glob("*.py"))
                     + list((root / "tests").glob("*.py"))
                     + list((root / "web").glob("*"))):
            if not path.is_file():
                continue
            checked += 1
            body = path.read_text(errors="ignore").lower()
            self.assertNotIn(street, body, f"{path.name} carries the address")
            self.assertNotIn(number + " s", body, f"{path.name} carries it")
        self.assertGreater(checked, 50, "the sweep found almost no files")

    def test_env_is_gitignored(self):
        root = Path(__file__).resolve().parent.parent
        self.assertIn(".env", (root / ".gitignore").read_text().split())


class TheUrlIsTheWholeAnswerTests(unittest.TestCase):

    def setUp(self):
        self.env = mock.patch.dict(maps.config.ENV,
                                   {"HOME_ADDRESS": "10 Test St, LA"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_home_is_the_starting_point_without_being_asked(self):
        url = maps.directions_url("Santa Monica Pier")
        self.assertIn("origin=10+Test+St%2C+LA", url)

    def test_the_destination_survives_punctuation(self):
        url = maps.directions_url("Joe's Pizza & Bar")
        self.assertIn("Joe%27s+Pizza+%26+Bar", url)

    def test_driving_is_the_default(self):
        self.assertIn("travelmode=driving", maps.directions_url("anywhere"))

    def test_the_words_he_uses_map_to_google_s_modes(self):
        for said, want in (("walk", "walking"), ("on foot", "walking"),
                           ("bike", "bicycling"), ("bus", "transit"),
                           ("subway", "transit"), ("drive", "driving"),
                           ("", "driving"), ("nonsense", "driving")):
            with self.subTest(said=said):
                self.assertEqual(maps.mode_for(said), want)

    def test_a_different_starting_point_wins(self):
        url = maps.directions_url("home", origin="LAX")
        self.assertIn("origin=LAX", url)

    def test_no_origin_at_all_still_makes_a_usable_link(self):
        with mock.patch.dict(maps.config.ENV, {"HOME_ADDRESS": ""}):
            url = maps.directions_url("Santa Monica Pier")
        self.assertNotIn("origin=", url)
        self.assertIn("destination=", url)


class HeDoesNotGuessTheTimeTests(unittest.TestCase):
    """A confident number with nothing behind it is worse than the map. The
    page knows how long it takes; Jarvis does not."""

    def test_the_sentence_carries_no_duration(self):
        said = maps.spoken("Santa Monica Pier")
        for digit in "0123456789":
            self.assertNotIn(digit, said)

    def test_it_says_which_way_he_is_going(self):
        self.assertTrue(maps.spoken("the gym", "walking").startswith("Walking"))
        self.assertTrue(maps.spoken("the gym", "transit").startswith("Transit"))

    def test_the_tool_forbids_guessing_out_loud(self):
        for group in live.tools_here():
            for f in group.get("function_declarations", []):
                if f["name"] == "directions":
                    self.assertIn("Do NOT guess a travel time", f["description"])
                    return
        self.fail("no directions tool")

    def test_the_tool_says_not_to_ask_where_he_is_starting_from(self):
        for group in live.tools_here():
            for f in group.get("function_declarations", []):
                if f["name"] == "directions":
                    self.assertIn("never ask", f["description"])
                    return
        self.fail("no directions tool")


class ItReachesTheScreenTests(unittest.TestCase):

    def _act(self, body):
        shown = {}
        with mock.patch.object(server, "_stage_show",
                               side_effect=lambda b: shown.update(b) or {"ok": True}):
            return server._directions_action(body), shown

    def test_the_map_goes_up_full_screen(self):
        out, shown = self._act({"destination": "Santa Monica Pier"})
        self.assertEqual(shown["kind"], "panel")
        self.assertIn("google.com/maps/dir", shown["src"])
        self.assertEqual(shown["size"], "full")

    def test_it_records_why_it_took_the_screen(self):
        _, shown = self._act({"destination": "the gym"})
        self.assertIn("the gym", shown["because"])

    def test_no_destination_asks_rather_than_showing_nothing(self):
        out, shown = self._act({})
        self.assertFalse(out["ok"])
        self.assertEqual(shown, {})
        self.assertTrue(out["said"])


class EveryWayHeAsksTests(unittest.TestCase):

    def _fast(self, said):
        with mock.patch.object(
                server, "_directions_action",
                return_value={"said": "Driving directions are up."}) as act:
            out = server._fast_intent(said, speak=False)
        return out, act

    def test_the_phrasings_all_land(self):
        for said in ("directions to santa monica pier",
                     "give me directions to the gym",
                     "how do i get to lax",
                     "how long does it take to get to lax",
                     "how long to the gym",
                     "how far is it to venice beach",
                     "take me to the grove",
                     "hey jarvis directions to whole foods"):
            with self.subTest(said=said):
                _, act = self._fast(said)
                self.assertTrue(act.called, f"{said!r} missed the fast lane")

    def test_the_destination_survives_the_trip(self):
        with mock.patch.object(
                server, "_directions_action",
                return_value={"said": "up"}) as act:
            server._fast_intent("directions to santa monica pier", speak=False)
        self.assertEqual(act.call_args[0][0]["destination"],
                         "santa monica pier")

    def test_a_mode_he_named_is_carried(self):
        with mock.patch.object(
                server, "_directions_action",
                return_value={"said": "up"}) as act:
            server._fast_intent("how long to walk to the gym", speak=False)
        self.assertEqual(act.call_args[0][0]["mode"], "walking")
        self.assertEqual(act.call_args[0][0]["destination"], "the gym")

    def test_it_does_not_eat_a_different_question(self):
        for said in ("turn on the lights", "what's the weather",
                     "play some jazz"):
            with self.subTest(said=said):
                _, act = self._fast(said)
                self.assertFalse(act.called, f"{said!r} was eaten")


class BothDoorsTests(unittest.TestCase):

    def test_the_bedroom_goes_through_the_room(self):
        sent = {}
        t = live.Tools()
        t._server_post = lambda p, b, timeout=None: sent.update(path=p, body=b) or {}
        t._directions({"destination": "the gym", "mode": "walking"})
        self.assertEqual(sent["path"], "/directions")
        self.assertEqual(sent["body"]["mode"], "walking")

    def test_the_third_copy_sends_the_same_thing(self):
        got = {}
        h = live.HTTPTools("http://127.0.0.1:1", "t")
        h._req = lambda m, p, b=None: got.update(path=p, body=b or {}) or {}
        h._directions({"destination": "the gym"})
        self.assertEqual(got["path"], "/directions")
        self.assertEqual(got["body"]["destination"], "the gym")


if __name__ == "__main__":
    unittest.main()
