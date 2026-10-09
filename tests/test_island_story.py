"""The story check (part 2 of gameloop/BAR.md) finds each kind of fault.

A good week passes. Then each test breaks that week in one way and sees the
check name the fault. The story's files are copied to a temporary folder, so
no test reads or writes the real story.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile
from homectl import island_story

STORY = island_story.STORY
NODES = {"sr2", "qs", "pp", "c4", "h0", "pc", "k2", "y1", "j3", "fa", "wm2",
         "bb1", "m0", "h4", "o1", "o2", "x2", "t2"}
OPENERS = ("A box", "The wind", "TJ", "Two gulls", "Nori", "Smoke", "Rain")
WHO = ("nori", "neko", "neko", "nori", "nori", "mochi", "neko")
AT = ("beach", "beach", "beach", "home", "home", "beach", "home")
FITS = ("kind", "curious", "brave", "silly", "brave", "silly", "kind")
OTHER = {"kind": "curious", "curious": "kind", "brave": "curious", "silly": "curious"}  # the tone a day leaves out


def good_day(i: int) -> dict:
    d = i + 1
    return {
        "day": d, "kind": island_story.SHAPE[i], "with": WHO[i], "at": AT[i], "fits": FITS[i],
        "news": f"{OPENERS[i]} came by in the night, number {d}.",
        "moment": f"I want to peek at the sea, try {d}.",
        "pep": {t: f"{t.title()} words, try {d}." for t in island_story.TONES if t != OTHER[FITS[i]]},
        "turn": {"great": f"{{name}} peeks, try {d}. Nice.", "ok": f"{{name}} squeaks, try {d}.",
                 "oops": f"{{name}} rolls over, try {d}."},
        "evening": {"great": f"I saw a hat, try {d}.", "ok": f"I saw boots, try {d}.",
                    "oops": f"The sky flipped, try {d}."},
        "answers": {"comfort": f"You did well, try {d}.", "teach": f"Peek slowly, try {d}.",
                    "laugh": f"A rolling box, try {d}."},
    }


def good_week() -> dict:
    return {"week": 1, "name": "The box on the beach", "days": [good_day(i) for i in range(7)]}


def plan_for(week: dict) -> dict:
    """The real plan, with week 1 set to agree with the words of `week`."""
    plan = json.loads((STORY / "plan.json").read_text())
    for d in week["days"]:
        plan["days"][d["day"] - 1].update({k: d[k] for k in ("kind", "with", "at", "fits")})
    return plan


class StoryCheck(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        for name in ("cast.json", "places.json"):
            shutil.copy(STORY / name, self.dir / name)
        self.plan = None

    def run_check(self, week: dict | None, plan: dict | None | bool = True) -> list[str]:
        if week is not None:
            (self.dir / "week01.json").write_text(json.dumps(week))
            if plan is True:
                plan = plan_for(good_week())
        if isinstance(plan, dict):
            (self.dir / "plan.json").write_text(json.dumps(plan))
        return island_story.check(self.dir, nodes=NODES)["faults"]

    def broken(self, change) -> list[str]:
        week = good_week()
        change(week)
        faults = self.run_check(week)
        self.assertTrue(faults, "the check let a broken week pass")
        return faults

    def assertFault(self, faults: list[str], words: str):
        self.assertTrue(any(words in f for f in faults), f"no fault with '{words}' in {faults}")

    # ------------------------------------------------ passes

    def test_no_week_written_passes(self):
        result = island_story.check(self.dir, nodes=NODES)
        self.assertEqual(result["faults"], [])
        self.assertEqual(result["weeks"], [])

    def test_a_good_week_passes(self):
        self.assertEqual(self.run_check(good_week()), [])

    def test_the_real_story_passes(self):
        result = island_story.check()
        self.assertEqual(result["faults"], [])

    def test_week_names_come_from_game_md(self):
        names = island_story.game_week_names()
        self.assertEqual(len(names), 26)
        self.assertEqual(names[1], "The box on the beach")
        self.assertEqual(names[22], "Who, me?")

    def test_every_place_is_a_node_on_the_island(self):
        nodes = island_story.island_nodes()
        self.assertGreater(len(nodes), 100)
        places = json.loads((STORY / "places.json").read_text())
        for pid, p in places.items():
            self.assertTrue(p["node"] == "house" or p["node"] in nodes, pid)

    # ------------------------------------------------ the day is whole

    def test_no_news(self):
        self.assertFault(self.broken(lambda w: w["days"][0].pop("news")), "no 'news'")

    def test_two_pep_talks(self):
        self.assertFault(self.broken(lambda w: w["days"][0]["pep"].pop("brave")), "pep wants three")

    def test_no_pep_talk_that_fits(self):
        def change(w):
            w["days"][0]["pep"] = {"brave": "Go on, now.", "curious": "What is in there?", "silly": "Be a crab."}
        self.assertFault(self.broken(change), "no pep talk in the tone that fits")

    def test_a_turn_missing(self):
        self.assertFault(self.broken(lambda w: w["days"][2]["turn"].pop("oops")), "turn wants")

    def test_an_evening_missing(self):
        self.assertFault(self.broken(lambda w: w["days"][2]["evening"].pop("ok")), "evening wants")

    def test_an_answer_missing(self):
        self.assertFault(self.broken(lambda w: w["days"][2]["answers"].pop("teach")), "answers wants")

    def test_an_empty_line(self):
        def change(w):
            w["days"][3]["moment"] = "  "
        self.assertFault(self.broken(change), "moment: is empty")

    # ------------------------------------------------ the week has its shape

    def test_a_day_missing(self):
        self.assertFault(self.broken(lambda w: w["days"].pop()), "wants [1, 2, 3, 4, 5, 6, 7]")

    def test_friday_is_not_big(self):
        def change(w):
            w["days"][4]["kind"] = "small"
        self.assertFault(self.broken(change), "wants big")

    def test_the_wrong_week_name(self):
        def change(w):
            w["name"] = "The box at sea"
        self.assertFault(self.broken(change), "as in GAME.md")

    def test_no_plan_for_written_words(self):
        faults = self.run_check(good_week(), plan=False)
        self.assertFault(faults, "no plan.json")

    def test_no_weekend_event_in_plan(self):
        plan = plan_for(good_week())
        plan["weeks"][0]["event"] = ""
        self.assertFault(self.run_check(good_week(), plan=plan), "no town event")

    # ------------------------------------------------ names and places are real

    def test_someone_not_in_the_cast(self):
        def change(w):
            w["days"][1]["with"] = "bob"
        self.assertFault(self.broken(change), "'bob' is not in the cast")

    def test_a_name_in_a_line_not_in_the_cast(self):
        def change(w):
            w["days"][1]["moment"] = "I want to wave at Gerald today."
        self.assertFault(self.broken(change), "'Gerald' is not a name")

    def test_a_name_that_starts_a_sentence_not_in_the_cast(self):
        for line in ("Gerald waves at the sea.", "I wave. Gerald waves back.", 'TJ says "Gerald is here."'):
            def change(w, line=line):
                w["days"][1]["moment"] = line
            self.assertFault(self.broken(change), "'Gerald' is not a name")

    def test_a_named_thing_is_a_name_from_its_week(self):
        """things.json lists the things the story names, with the week each is first named (F002)."""
        line = "I called my seed Pebble. Pebble is a fine name."

        def change(w):
            w["days"][1]["moment"] = line
        (self.dir / "things.json").write_text(json.dumps({"Pebble": 1}))
        self.assertEqual(self.run_check(self.changed(change)), [])
        (self.dir / "things.json").write_text(json.dumps({"Pebble": 2}))
        self.assertFault(self.broken(change), "Pebble is first named in week 2")

        def gerald(w):
            w["days"][1]["moment"] = "I called my seed Gerald."
        (self.dir / "things.json").write_text(json.dumps({"Pebble": 1}))
        self.assertFault(self.broken(gerald), "'Gerald' is not a name")

    def test_a_thing_of_two_words_is_one_name(self):
        def change(w):
            w["days"][1]["moment"] = "That one is Second Toast."
        (self.dir / "things.json").write_text(json.dumps({"Second Toast": 1}))
        self.assertEqual(self.run_check(self.changed(change)), [])

    def test_a_thing_that_is_not_in_a_week_is_a_fault(self):
        (self.dir / "things.json").write_text(json.dumps({"Pebble": 30, "Gerald": "soon"}))
        faults = self.run_check(None)
        self.assertFault(faults, "thing Pebble: week 30")
        self.assertFault(faults, "thing Gerald: week soon")

    def test_words_and_sounds_may_start_a_sentence(self):
        for line in ("Oops, gulls rolled by.", "Don't peek. TJ's hat flew.", 'Clouds rolled by. "Okay!"'):
            def change(w, line=line):
                w["days"][1]["moment"] = line
            self.assertEqual(self.run_check(self.changed(change)), [], line)

    def changed(self, change) -> dict:
        week = good_week()
        change(week)
        return week

    def test_someone_before_they_arrive(self):
        def change(w):
            w["days"][1]["news"] = "Tofu left a pebble on the sand."
        self.assertFault(self.broken(change), "arrives in week 17")

    def test_with_someone_before_they_arrive(self):
        def change(w):
            w["days"][1]["with"] = "tofu"
        self.assertFault(self.broken(change), "tofu arrives in week 17")

    def test_not_a_place(self):
        def change(w):
            w["days"][1]["at"] = "moon"
        self.assertFault(self.broken(change), "'moon' is not a place")

    def test_a_place_before_it_opens(self):
        def change(w):
            w["days"][1]["at"] = "lighthouse"
        self.assertFault(self.broken(change), "lighthouse opens in week 21")

    def test_a_place_off_the_island(self):
        places = json.loads((self.dir / "places.json").read_text())
        places["beach"]["node"] = "zz9"
        (self.dir / "places.json").write_text(json.dumps(places))
        self.assertFault(self.run_check(None), "not in NODES")

    # ------------------------------------------------ the words match the rules

    def test_words_and_plan_disagree(self):
        plan = plan_for(good_week())
        plan["days"][0]["fits"] = "brave"
        self.assertFault(self.run_check(good_week(), plan=plan), "the plan says 'brave'")

    # ------------------------------------------------ lines are short

    def test_long_news(self):
        def change(w):
            w["days"][0]["news"] = "A box came. " + "It is a very big box. " * 4
        self.assertFault(self.broken(change), "more than 90")

    def test_long_pep_talk(self):
        def change(w):
            w["days"][0]["pep"]["kind"] = "He knocked so softly on the lid of the box. He must be very nice."
        self.assertFault(self.broken(change), "more than 60")

    def test_three_sentences(self):
        def change(w):
            w["days"][0]["moment"] = "I see him. I see his hat. I see his boots."
        self.assertFault(self.broken(change), "3 sentences")

    def test_three_sentences_joined_by_dots(self):
        # "…" is one letter, and three sentences hid behind it.
        def change(w):
            w["days"][0]["moment"] = "I see him… I see his hat… I see his boots."
        self.assertFault(self.broken(change), "3 sentences")

    # ------------------------------------------------ words are plain

    def test_an_em_dash(self):
        def change(w):
            w["days"][0]["moment"] = "I want to peek — just once."
        self.assertFault(self.broken(change), "em dash")

    def test_an_en_dash_or_two_hyphens(self):
        for line in ("I want to peek – just once.", "I want to peek -- just once."):
            def change(w, line=line):
                w["days"][0]["moment"] = line
            self.assertFault(self.broken(change), "dash")

    def test_a_hard_word(self):
        def change(w):
            w["days"][0]["moment"] = "I want to begin my journey out of the box."
        self.assertFault(self.broken(change), "hard word 'journey'")

    def test_a_lesson_said_out_loud(self):
        def change(w):
            w["days"][0]["answers"]["comfort"] = "Never give up, little one."
        self.assertFault(self.broken(change), "never give up")

    def test_a_long_sentence(self):
        def change(w):
            w["days"][0]["moment"] = "I want to peek out of the box at the man with the hat and the big boots."
        self.assertFault(self.broken(change), "more than 14")

    # ------------------------------------------------ nothing repeats

    def test_a_line_twice(self):
        def change(w):
            w["days"][3]["evening"]["ok"] = w["days"][0]["evening"]["ok"]
        self.assertFault(self.broken(change), "the same line")

    def test_two_days_start_the_same(self):
        def change(w):
            w["days"][1]["news"] = "A box floated past the pier at dawn."
        self.assertFault(self.broken(change), "as day 1 does")

    # ------------------------------------------------ the evening says a new thing

    def test_an_evening_that_tells_the_turn_again(self):
        def change(w):
            w["days"][2]["turn"]["great"] = "Sir Gorran accepts the sorry, formally."
            w["days"][2]["evening"]["great"] = "I said sorry. Sir Gorran accepted it formally."
        self.assertFault(self.broken(change), "day 3 evening.great: tells the great turn again")

    def test_an_evening_with_a_new_thing_passes(self):
        def change(w):
            w["days"][2]["turn"]["great"] = "Sir Gorran accepts the sorry, formally."
            w["days"][2]["evening"]["great"] = "I feel so light now, like a balloon."
        week = good_week()
        change(week)
        self.assertEqual(self.run_check(week), [])

    # ------------------------------------------------ the news is not about you

    def test_news_that_says_your(self):
        def change(w):
            w["days"][0]["news"] = "TJ slept on your doormat last night."
        self.assertFault(self.broken(change), "news: says 'your'")

    def test_free_day_news_that_says_your(self):
        free = json.loads((STORY / "free.json").read_text())
        free["days"][0]["news"] = "Wasabi left a note on your door last night."
        (self.dir / "free.json").write_text(json.dumps(free))
        self.assertFault(self.run_check(good_week()), "free day 1 news: says 'your'")

    # ------------------------------------------------ nothing the game does not have

    def test_real_money(self):
        def change(w):
            w["days"][0]["moment"] = "I want to buy a hat for five dollars."
        self.assertFault(self.broken(change), "real money")

    def test_a_brand(self):
        def change(w):
            w["days"][0]["moment"] = "I want to play with the Lego by the door."
        self.assertFault(self.broken(change), "'Lego' is not a name")

    def test_a_brand_in_small_letters(self):
        def change(w):
            w["days"][0]["moment"] = "Wasabi wore new nike shoes."
            w["days"][1]["moment"] = "I want to go to disneyland one day."
        self.assertFault(self.broken(change), "real brand or place 'nike'")
        self.assertFault(self.broken(change), "real brand or place 'disneyland'")

    def test_a_free_day_brand_in_small_letters(self):
        free = json.loads((STORY / "free.json").read_text())
        free["days"][0]["news"] = "Wasabi found a lost nike shoe by the pier."
        (self.dir / "free.json").write_text(json.dumps(free))
        self.assertFault(self.run_check(good_week()), "free day 1 news: names the real brand or place 'nike'")

    def test_a_slot_that_is_not_the_name(self):
        def change(w):
            w["days"][0]["moment"] = "I want to wave at {friend}."
        self.assertFault(self.broken(change), "{friend}")


class PlanCheck(unittest.TestCase):
    """The plan of all 180 days is held to the cast, the places and the shape."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        for name in ("cast.json", "places.json", "plan.json"):
            shutil.copy(STORY / name, self.dir / name)
        self.plan = json.loads((STORY / "plan.json").read_text())

    def faults(self, change) -> list[str]:
        change(self.plan)
        (self.dir / "plan.json").write_text(json.dumps(self.plan))
        return island_story.check(self.dir, nodes=NODES)["faults"]

    def assertFault(self, faults, words):
        self.assertTrue(any(words in f for f in faults), f"no fault with '{words}' in {faults}")

    def test_the_real_plan_has_180_days_in_26_weeks(self):
        self.assertEqual(len(self.plan["days"]), 180)
        self.assertEqual([w["week"] for w in self.plan["weeks"]], list(range(1, 27)))
        names = island_story.game_week_names()
        self.assertEqual({w["week"]: w["name"] for w in self.plan["weeks"]}, names)
        self.assertEqual(self.faults(lambda p: None), [])

    def test_a_day_missing(self):
        self.assertFault(self.faults(lambda p: p["days"].pop(40)), "the plan has 179 days")

    def test_someone_before_they_arrive(self):
        def change(p):
            p["days"][0]["with"] = "tofu"
        self.assertFault(self.faults(change), "plan day 1: tofu arrives in week 17")

    def test_a_place_before_it_opens(self):
        def change(p):
            p["days"][0]["at"] = "peak"
        self.assertFault(self.faults(change), "plan day 1: peak opens in week 16")

    def test_the_wrong_kind(self):
        def change(p):
            p["days"][4]["kind"] = "small"
        self.assertFault(self.faults(change), "plan day 5: kind 'small'")

    def test_a_tone_that_is_not_one(self):
        def change(p):
            p["days"][2]["fits"] = "grumpy"
        self.assertFault(self.faults(change), "plan day 3: fits 'grumpy'")

    def test_no_level(self):
        def change(p):
            p["days"][2].pop("level")
        self.assertFault(self.faults(change), "plan day 3: level")

    def test_the_wrong_week(self):
        def change(p):
            p["days"][9]["week"] = 1
        self.assertFault(self.faults(change), "plan day 10: week 1")

    def test_the_far_hill_moves_on_the_days_the_words_name(self):
        hill = {d["day"]: d["hill"] for d in self.plan["days"] if "hill" in d}
        self.assertEqual(hill, {110: "tail", 131: "eye", 133: "ear", 144: "eye", 147: "tail",
                                162: "gone", 163: "gone", 164: "gone", 165: "gone", 166: "gone",
                                173: "eye", 180: "head"})

    def test_a_far_hill_move_that_is_not_one(self):
        def change(p):
            p["days"][130]["hill"] = "wave"
        self.assertFault(self.faults(change), "plan day 131: hill 'wave'")

    def test_the_far_hill_lifts_its_head_on_day_180_only(self):
        def change(p):
            p["days"][99]["hill"] = "head"
        self.assertFault(self.faults(change), "plan day 100: hill 'head'")

    def test_the_far_hill_is_gone_in_week_24_only(self):
        def change(p):
            p["days"][49]["hill"] = "gone"
        self.assertFault(self.faults(change), "plan day 50: hill 'gone'")


class TheNames(unittest.TestCase):
    """Chris named the cat TJ, and gave five others new names, on 2026-10-07 (FS001)."""
    OLD = ("Neko", "Pico", "Poco", "Sir Lin", "Sir Ko", "Dango")

    def test_the_cat_is_tj_in_the_cast(self):
        cast = json.loads((STORY / "cast.json").read_text())
        self.assertEqual(cast["neko"]["name"], "TJ")
        names = {c["name"] for c in cast.values()}
        for old in self.OLD:
            self.assertNotIn(old, names)

    def test_tj_is_a_name_not_a_thing(self):
        things = json.loads((STORY / "things.json").read_text())
        self.assertNotIn("TJ", things)

    def test_no_page_or_check_writes_an_old_name(self):
        import re
        root = island_story.ROOT
        files = [*(root / "design/village").glob("*.js"), *(root / "design/village").glob("*.mjs"),
                 root / "livingroom/public/games/island.js", root / "design/screensavers/78-smiski-town.html",
                 Path(__file__)]
        old = re.compile(r"\b(" + "|".join(self.OLD) + r")\b")
        for f in files:
            text = f.read_text()
            if f == Path(__file__):  # its own list of the old names is the one place they may stand
                text = "\n".join(s for s in text.splitlines() if not s.strip().startswith("OLD = ("))
            self.assertIsNone(old.search(text), f"{f.relative_to(root)}: {old.search(text) and old.search(text).group(0)}")


class StoryCheckTool(unittest.TestCase):
    def test_the_tool_passes_and_says_what_it_checked(self):
        import subprocess
        import sys
        out = subprocess.run([sys.executable, "tools/island_story_check.py"], cwd=island_story.ROOT,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("story check:", out.stdout)


class FreeDayCheck(unittest.TestCase):
    """The free days after day 180 (free.json) pass the same line rules."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        shutil.copytree(STORY, self.dir, dirs_exist_ok=True)
        self.free = json.loads((STORY / "free.json").read_text())

    def faults_with(self, change) -> list[str]:
        change(self.free)
        (self.dir / "free.json").write_text(json.dumps(self.free))
        return [f for f in island_story.check(self.dir)["faults"] if f.startswith("free day")]

    def test_the_real_free_days_pass(self):
        self.assertEqual(self.faults_with(lambda f: None), [])

    def test_a_name_not_in_the_cast(self):
        def change(f):
            f["days"][0]["turn"]["ok"] = "{name} and Bartholomew sell half the buns."
        self.assertTrue(any("'Bartholomew' is not a name" in x for x in self.faults_with(change)))

    def test_a_line_the_story_has_already(self):
        week1 = json.loads((STORY / "week01.json").read_text())
        line = week1["days"][0]["turn"]["great"]
        def change(f):
            f["days"][0]["turn"]["great"] = line
        self.assertTrue(any("the same line is at week 01" in x for x in self.faults_with(change)))

    def test_a_long_season_line(self):
        def change(f):
            f["seasons"]["spring"] = "Spring is here. " + "Kabu sings to every seed in the whole wide field. " * 3
        self.assertTrue(any("season.spring" in x for x in self.faults_with(change)))

    def test_a_missing_answer(self):
        self.assertTrue(self.faults_with(lambda f: f["days"][2]["answers"].pop("laugh")))


if __name__ == "__main__":
    unittest.main()
