"""The island's door: /island/state and /island/act in server.py (HOW.md "The door").

The server names the player from the login, never from the page. The owner
plays. A guest and a stranger are refused. In the dev profile, from this
machine only, ?as= names a test player and ?at= sets the clock.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
from homectl import island, island_store

STRANGER = "someone@example.org"
TOKEN = "t" * 32
MORNING = "2026-10-09T09:00:00-07:00"


def here(path: str, body: dict | None = None) -> tuple[int, dict]:
    """A request from this machine with the token, as the phone check sends it."""
    head = {"Authorization": f"Bearer {TOKEN}", "X-Forwarded-For": ""}
    status, _, out = ask(path, CHRIS, body, head)
    return status, json.loads(out)


def door(path: str, who: str = CHRIS, body: dict | None = None) -> tuple[int, dict]:
    """A request through the public door, as the gate hands it on."""
    status, _, out = ask(path, who, body)
    return status, json.loads(out)


class Door(unittest.TestCase):
    def setUp(self) -> None:
        self.files = tempfile.TemporaryDirectory()
        self.addCleanup(self.files.cleanup)
        self.file = Path(self.files.name) / "island.json"
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "TOKEN", TOKEN),
                  patch.object(server, "ISLAND_STORE", island_store.Store(self.file))):
            p.start()
            self.addCleanup(p.stop)

    def saved(self) -> dict | None:
        return json.loads(self.file.read_text()) if self.file.exists() else None


class WhoPlays(Door):
    def test_the_owner_sees_the_island(self):
        status, v = door("/island/state")
        self.assertEqual(status, 200)
        self.assertEqual((v["ok"], v["player"], v["smiski"], v["can"]), (True, "owner", None, ["start"]))
        self.assertIsNone(self.saved(), "a look writes nothing")

    def test_a_guest_is_refused(self):
        for path, body in (("/island/state", None), ("/island/act", {"action": "start", "name": "Bo", "house": 3})):
            status, v = door(path, AARON, body)
            self.assertEqual(status, 401, path)
            self.assertFalse(v["ok"])
        self.assertIsNone(self.saved())

    def test_a_stranger_is_refused(self):
        for path, body in (("/island/state", None), ("/island/act", {"action": "start", "name": "Bo", "house": 3})):
            status, v = door(path, STRANGER, body)
            self.assertEqual(status, 401, path)
        self.assertIsNone(self.saved())

    def test_a_role_past_the_gate_but_not_a_player_is_refused(self):
        with patch.object(server, "ISLAND_PLAYERS", {}):
            status, v = door("/island/state")
        self.assertEqual(status, 403)
        self.assertFalse(v["ok"])

    def test_the_page_cannot_name_the_player(self):
        status, v = door("/island/state?player=mochi&as=mochi&at=2026-12-01T09:00:00-08:00")
        self.assertEqual((status, v["player"]), (200, "owner"))
        status, v = door("/island/act?player=mochi&as=mochi", body={"action": "start", "name": "Pip", "house": 7})
        self.assertEqual((status, v["player"]), (200, "owner"))
        self.assertEqual(list(self.saved()["players"]), ["owner"])

    def test_through_the_door_only_the_page_may_act(self):
        """The Google cookie rides on a post another site starts. That site cannot add this header."""
        status, v = door("/island/act", body={"action": "start", "name": "Pip", "house": 7})
        self.assertEqual(status, 200)
        status, _, out = ask("/island/act", CHRIS, {"action": "read"}, {"X-Jarvis-Remote": ""})
        self.assertEqual(status, 403)
        self.assertEqual(self.saved()["players"]["owner"]["step"], "news")


class Acting(Door):
    def test_an_action_answers_the_new_view_and_is_saved(self):
        status, v = here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        self.assertEqual(status, 200)
        self.assertEqual((v["ok"], v["step"], v["smiski"]["name"], v["day"]), (True, "news", "Pip", 1))
        self.assertEqual(self.saved()["players"]["owner"]["name"], "Pip")
        status, v = here(f"/island/act?at={MORNING}", {"action": "read"})
        self.assertEqual((status, v["step"], v["card"]["kind"]), (200, "moment", "moment"))
        self.assertEqual(len(v["picks"]), 3)
        status, again = here(f"/island/state?at={MORNING}")
        self.assertEqual(again, v)

    def test_a_wrong_action_says_why_and_changes_nothing(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        before = self.file.read_text()
        for body in ({"action": "sleep"}, {"action": "fly"}, {"action": "pep", "tone": "angry"},
                     {"action": "start", "name": "Bo", "house": 3}):
            status, v = here(f"/island/act?at={MORNING}", body)
            self.assertEqual(status, 400, body)
            self.assertFalse(v["ok"])
            self.assertTrue(v["error"], body)
            self.assertNotIn("Traceback", v["error"])
            self.assertEqual(self.file.read_text(), before, body)

    def test_a_refusal_before_any_island_writes_nothing(self):
        status, v = here(f"/island/act?at={MORNING}", {"action": "read"})
        self.assertEqual((status, v["error"]), (400, "Name your Smiski first."))
        self.assertIsNone(self.saved())


class TheStory(Door):
    def test_the_story_has_the_played_days_and_writes_nothing(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        here(f"/island/act?at={MORNING}", {"action": "read"})
        _, v = here(f"/island/state?at={MORNING}")
        here(f"/island/act?at={MORNING}", {"action": "pep", "tone": v["picks"][0]["tone"]})
        before = self.file.read_text()
        status, v = here("/island/story?at=2026-10-10T09:00:00-07:00")
        self.assertEqual((status, v["ok"], v["player"], len(v["weeks"])), (200, True, "owner", 26))
        self.assertEqual([d["day"] for d in v["weeks"][0]["days"]], [1])
        self.assertEqual(self.file.read_text(), before, "a look writes nothing")

    def test_a_guest_gets_no_story(self):
        status, v = door("/island/story", AARON)
        self.assertEqual(status, 401)
        self.assertFalse(v["ok"])


class ThePlayback(Door):
    def test_before_the_feast_there_is_nothing_to_play(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        status, v = here(f"/island/playback?at={MORNING}")
        self.assertEqual((status, v["ok"], v["player"], v["ready"], v["scenes"]), (200, True, "owner", False, []))

    def test_after_the_feast_it_plays_the_180_days_and_writes_nothing(self):
        from tests.test_island_own_way import play
        self.file.write_text(json.dumps(play("silly", "laugh", 180)))
        before = self.file.read_text()
        status, v = here("/island/playback?at=2027-04-07T09:00:00-07:00")
        self.assertEqual((status, v["ready"]), (200, True))
        self.assertEqual([v["scenes"][0]["kind"], v["scenes"][-1]["day"]], ["first", 180])
        self.assertEqual(self.file.read_text(), before, "a look writes nothing")

    def test_a_guest_gets_no_playback(self):
        status, v = door("/island/playback", AARON)
        self.assertEqual(status, 401)
        self.assertFalse(v["ok"])


class TestPlayerAndClock(Door):
    def test_as_names_a_second_player_on_this_machine(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        status, v = here(f"/island/act?as=tester&at={MORNING}", {"action": "start", "name": "Bo", "house": 3})
        self.assertEqual((status, v["player"], v["smiski"]["name"]), (200, "tester", "Bo"))
        self.assertEqual(sorted(self.saved()["players"]), ["owner", "tester"])

    def test_at_moves_the_clock_to_the_evening_and_the_night(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        here(f"/island/act?at={MORNING}", {"action": "read"})
        _, v = here(f"/island/state?at={MORNING}")
        here(f"/island/act?at={MORNING}", {"action": "pep", "tone": v["picks"][0]["tone"]})
        _, v = here("/island/state?at=2026-10-09T18:00:00-07:00")
        self.assertEqual(v["step"], "evening")
        _, v = here("/island/state?at=2026-10-10T09:00:00-07:00")
        self.assertEqual((v["step"], v["day"]), ("news", 2))

    def test_a_clock_with_no_zone_is_refused(self):
        status, v = here("/island/state?at=2026-10-09T09:00:00")
        self.assertEqual(status, 400)
        self.assertFalse(v["ok"])

    def test_as_and_at_count_only_in_the_dev_profile(self):
        here(f"/island/act?at={MORNING}", {"action": "start", "name": "Pip", "house": 7})
        with patch.object(server.devmode, "ACTIVE", False):
            status, v = here("/island/state?as=tester&at=2030-01-01T09:00:00-08:00")
        self.assertEqual((status, v["player"]), (200, "owner"))
        self.assertNotEqual(v["day"], None)
        self.assertLess(v["day"], 100)

    def test_as_and_at_do_not_count_from_another_machine(self):
        head = {"Authorization": f"Bearer {TOKEN}", "X-Forwarded-For": ""}
        with patch.object(server, "_loopback", return_value=False):
            status, _, out = ask("/island/state?as=tester", CHRIS, None, head)
        self.assertEqual((status, json.loads(out)["player"]), (200, "owner"))


class BrokenFile(Door):
    def test_the_owner_is_told_a_broken_file_was_kept(self):
        self.file.write_text("{not json")
        status, v = here(f"/island/state?at={MORNING}")
        self.assertEqual(status, 200)
        self.assertIn("broken", v["broken"])
        self.assertTrue((self.file.parent / v["broken"]).exists())


class ThePage(Door):
    def test_the_owner_gets_the_page_with_the_token_in_it(self):
        status, fields, body = ask("/island", CHRIS)
        page = body.decode()
        self.assertEqual(status, 200)
        self.assertIn("<title>Smiski Island</title>", page)
        self.assertIn(f'data-token="{TOKEN}"', page)
        self.assertNotIn("__TOKEN__", page)
        self.assertEqual(fields["cache-control"], "no-store")

    def test_a_guest_and_a_stranger_get_no_page(self):
        for who in (AARON, STRANGER):
            status, _, body = ask("/island", who)
            self.assertNotEqual(status, 200, who)
            self.assertNotIn(TOKEN.encode(), body, who)

    def test_the_script_and_style_are_served_with_no_token(self):
        for path, kind in (("/island.js", "text/javascript"), ("/island.css", "text/css")):
            status, fields, body = ask(path, STRANGER)
            self.assertEqual(status, 200, path)
            self.assertIn(kind, fields["content-type"])
            self.assertNotIn(TOKEN.encode(), body)

    def test_the_figure_of_a_smiski_is_served_from_the_theme_files(self):
        for name in ("figure.js", "ink.js", "smiski.js"):
            status, fields, body = ask("/island-art/" + name, STRANGER)
            self.assertEqual(status, 200, name)
            self.assertIn("text/javascript", fields["content-type"])
            self.assertEqual(body, (server.config.APP_DIR / "design" / "village" / name).read_bytes())
        status, _, _ = ask("/island-art/plan.js", STRANGER)
        self.assertNotEqual(status, 200)

    def test_the_page_draws_its_smiski_with_figure_js(self):
        page = (server.config.APP_DIR / "web" / "island.html").read_text()
        self.assertIn("from '/island-art/figure.js'", page)
        self.assertIn('<canvas id="me"', page)

    def test_the_page_sends_the_header_the_door_asks_for(self):
        script = (server.config.APP_DIR / "web" / "island.js").read_text()
        self.assertIn("'X-Jarvis-Remote': '1'", script)


class TheConstant(unittest.TestCase):
    def test_the_owner_and_the_islands_friends_play(self):
        # Friends since 2026-10-09, each as a player of their own (tests/test_island_friends.py).
        self.assertEqual(set(server.ISLAND_PLAYERS), {server.OWNER, server.ISLAND_GUEST})
        for paths in (server.GUEST_PATHS, server.REMOTE_PATHS):
            self.assertFalse([p for p in paths if p.startswith("/island")])


if __name__ == "__main__":
    unittest.main()
