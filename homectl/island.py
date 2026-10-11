"""The rules of Smiski Island: what a day is, and how a moment turns out.

Every rule of the game lives here (gameloop/BAR.md part 5). The phone page
and the TV page draw what this file says and decide nothing. The shape of
the saved island and every action are in design/village/game/HOW.md.

The rules, each one a thing that is easy to get wrong:

- **No clock.** Every function that needs the time takes `now`, an aware
  datetime. A test passes a fixed one.
- **No I/O but the story.** The saved island is a dict that the caller
  loads and saves (homectl/island_store.py, T011). The story's files are
  read once, through homectl/island_story.py.
- **The same seed gives the same game.** Every roll comes from
  `random.Random(f"{seed}:{player}:{day}:{what}")`. Never the module
  `random`, and never `hash()`, which Python salts per process.
- **A refusal changes nothing.** `act` works on a copy and hands it back
  only when the action fits.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import random

from . import island_story

VERSION = 1
DAY_STARTS_HOUR = 3            # 01:30 on Tuesday still belongs to Monday
EVENING_HOUR = 17              # a pep talk before this leaves it out until then
MONTH_ENDS = (28, 56, 84, 112, 140, 180)
HOUSES = range(1, 29)          # HOMES in plan.js: HOUSES[0] there is the hall; 23 to 28 are the far village (W001)
BODIES = 50                    # the town's Smiskis, CAST in plan.js
NAME_MAX = 12
TONES = island_story.TONES
ANSWERS = island_story.ANSWERS
# What each pick feeds. Silly feeds the lowest trait, so it has no row here.
FEEDS = {"brave": "brave", "kind": "kind", "curious": "curious",
         "comfort": "kind", "teach": "curious", "laugh": "brave"}
TRAITS = ("brave", "kind", "curious")
STEPS = ("Hides", "Peeks", "Says hi", "Joins in", "Has a friend", "Has a thing",
         "Speaks up", "Helps others", "Leads", "Heart of the island")
# Confidence: step n + 1 needs STEP_DAYS[n] story days lived, and traits that
# add up to TRAITS_PER_DAY of those days. Step 10 needs only day 180 lived:
# it comes with the feast. Months end on days 28, 56, 84, 112, 140, 180 at
# steps 2, 4, 5, 7, 8, 10 (gameloop/BAR.md part 1).
STEP_DAYS = (0, 14, 42, 56, 70, 91, 105, 126, 154, 180)
TRAITS_PER_DAY = 0.75
PEP_FITS, PEP_OTHER = 3, 0
TRAIT_STEP = 9                 # a trait adds 1 to the score for each TRAIT_STEP points
                               # (9, not 7, since F016: a cared-for Smiski meets its moment at mood 0)
ROLL_MAX = 5
GREAT_OVER = 4                 # great when score >= level + GREAT_OVER
OOPS_UNDER = 0                 # oops when score < level - OOPS_UNDER
EASE_AFTER = {"ok": 1, "oops": 3}    # a small moment after an OK or an Oops is this much easier
FRIDAY_EASE = 2                # Friday is this much easier for each Great and OK of the week
HEARTS_MAX = 5
NEEDS_START = {"rest": 70, "food": 60, "fun": 60, "friends": 40}
NEED_MAX = 100
SNACKS_A_DAY = 3
SNACK_FOOD = 20                # a snack fills food this much
PAT_FUN, PAT_FRIENDS = 5, 10   # a pat warms these
# Mood from the mean of the needs: below 20 is -2, below 40 is -1, from 60 is 1, from 80 is 2.
MOOD_BANDS = ((20, -2), (40, -1), (60, 0), (80, 1))
# Each need falls this much an hour. The Smiski looks after itself, so time
# alone never takes a need below SELF_CARE: only you can fill it higher.
NEED_FALL = {"rest": 2, "food": 3, "fun": 2, "friends": 1}
SELF_CARE = 30
SLEEP_REST = NEED_MAX          # a night in bed fills rest to this, and rest does not fall while asleep
WALK_MINUTES = 30              # a walk takes this long, then it stands at the place
WALK_FUN = 10
# The night. A day played raises trust, a day missed lowers it, never below 0.
TRUST_UP, TRUST_DOWN = 1, 1
AWAY_PIER, AWAY_HIDE, AWAY_FERRY = 1, 3, 7     # days away: waits at the pier, hides, leaves on the ferry
EVENTS = ("dream", "visitor", "weather", "mischief", "town")
WEATHERS = ("sun", "rain", "fog", "storm", "rainbow")
# Chris, 2026-10-10: "remove the rain from the game". No day is wet: a night
# picks from these, and sun has the days that rain and a storm had. A saved
# island whose day was wet reads as sun. The TV page can still draw rain;
# the rules never ask for it.
DRY = ("sun", "sun", "sun", "fog", "rainbow")
WET = ("rain", "storm")
MISCHIEF = ("hat", "doormat", "scarf", "bucket")
TOWN = ("stall", "arrival", "lanterns")
STALLS_MAX = 8
# The seasons after day 180 (T069), by the month of the play date.
SEASONS = {m: s for s, months in (("winter", (12, 1, 2)), ("spring", (3, 4, 5)),
                                  ("summer", (6, 7, 8)), ("autumn", (9, 10, 11))) for m in months}
# Two players who both came on one day meet (M001). The next morning both
# read the same line, `{who}` filled with their names ("Pip and Burse"). A
# line is at most MEET_MAX letters with "{who}", so three long names fit
# island_story.NEWS_MAX. Each is (lowest step it fits, place in places.json,
# what they do, line). The night picks only lines at or under the lower
# step of the two (F028): a Smiski that hides in its box cannot skate.
MEET_EVERY = 3                 # one heart between two players for every third meeting
MEET_MAX = 50
MEET_WINDOW = 7                # days a pair does not read the same meeting line again (F029)
MEETINGS = (
    # step 1, Hides (weeks 1 and 2): the boxes on the beach, a doorstep at most
    (1, "beach", "sit", "{who} squeaked at each other through the box."),
    (1, "beach", "sit", "{who} sat in their boxes, side by side, lids down."),
    (1, "beach", "sit", "{who} peeked out at the same time. Then back in."),
    (1, "beach", "chat", "{who} tapped on each other's box. Three taps each."),
    (1, "beach", "sit", "{who} sat on their doorsteps and watched the sea."),
    (1, "beach", "walk", "{who} rolled their boxes closer. A little closer."),
    # step 2, Peeks: out of the box, sitting and short walks
    (2, "pier", "sit", "{who} sat on the pier until the lamps came on."),
    (2, "beach", "walk", "{who} walked the beach and raced the waves."),
    (2, "beach", "sit", "{who} sat on the sand and watched a crab dig."),
    (2, "square", "sit", "{who} shared a bench in the square."),
    (2, "pond", "sit", "{who} sat by the pond and fed the ducks."),
    (2, "stairs", "sit", "{who} sat on the stairs and watched the sea."),
    # step 3, Says hi: around the town, still quiet
    (3, "hall", "sit", "{who} sat in the hall and counted the chairs."),
    (3, "quay", "walk", "{who} waved at the ferry from the quay."),
    (3, "field", "walk", "{who} walked the field and chased a hat."),
    (3, "back beach", "walk", "{who} walked the back beach at low tide."),
    (3, "hall", "chat", "{who} whispered in the hall and got shushed."),
    # step 4, Joins in: play, food and talk
    (4, "square", "chat", "{who} talked in the square until it got dark."),
    (4, "playground", "chat", "{who} took turns on the slide. Twice."),
    (4, "playground", "walk", "{who} raced round the playground. A tie."),
    (4, "market", "chat", "{who} smelled every bread at the market."),
    (4, "pond", "fish", "{who} fished at the pond and caught a boot."),
    (4, "quay", "fish", "{who} fished off the quay. Nothing bit."),
    (4, "field", "picnic", "{who} had a picnic in the field with Kabu."),
    (4, "windmill", "chat", "{who} told jokes under the windmill."),
    (4, "windmill", "picnic", "{who} ate buns in the shade of the windmill."),
    (4, "back beach", "picnic", "{who} had a picnic on the back beach."),
    (4, "pier", "fish", "{who} fished from the pier and shared the bait."),
    (4, "square", "picnic", "{who} had a picnic on the square's steps."),
    # step 5, Has a friend: dares and big things
    (5, "market", "walk", "{who} carried a big fish home from the market."),
    (5, "skate", "skate", "{who} rode the skate spot until the stars came."),
    (5, "skate", "chat", "{who} dared each other to try the big ramp."),
)
HILL_DAY_OF = "owner"          # the far hill keeps this player's story day: the owner plays
# The shared weekend (M004): on the island's Friday and Saturday each player
# picks one of these for Sunday. `at` is the place id in places.json.
WEEKEND = ("picnic", "film", "fishing")
WEEKEND_AT = {"picnic": "windmill", "film": "square", "fishing": "pier"}
WEEKEND_LINES = {"picnic": "The island had a picnic by the windmill.",
                 "film": "The island watched a film on the square, under the stars.",
                 "fishing": "The island held a fishing contest off the pier."}
WEEKEND_NAMES = 3              # how many who came Sunday's line names; the rest are "and N more" (F030)
VOTE_DAYS = (4, 5)             # Friday and Saturday, as (day - 1) % 7; Sunday is 6
# Its own way (T067): on these days the out and evening cards quote lines the
# player picked. Day 124 it gives Tofu a pep talk in your tone; on the speech
# days its speech is made of your lines, your most used tone first.
OWN_PEP_DAYS = (124,)
SPEECH_DAYS = (156, 159, 180)
SPEECH_LINES = 5
# The tone of each evening answer, so an answer can join the speech in your tone.
ANSWER_TONE = {"comfort": "kind", "teach": "curious", "laugh": "silly"}
# How your Smiski shows it heard your evening answer (F017): a sign the phone
# draws over it, and a short line under your words.
SIGNS = {"comfort": "heart", "teach": "nod", "laugh": "note"}
SIGN_WORDS = {"comfort": "{name} hugs your thumb.", "teach": "{name} nods, slowly.",
              "laugh": "{name} giggles into its hands."}


class Refused(ValueError):
    """An action that does not fit now. The text is a line a player may see."""


# ------------------------------------------------------------ time

def dry(weather: str) -> str:
    """The day's weather with no rain in it: a wet day of an old save is sun."""
    return "sun" if weather in WET else weather


def play_date(now: dt.datetime) -> str:
    """The play date of `now`: a day starts at 03:00."""
    return (now - dt.timedelta(hours=DAY_STARTS_HOUR)).date().isoformat()


def is_evening(now: dt.datetime) -> bool:
    return (now - dt.timedelta(hours=DAY_STARTS_HOUR)).hour >= EVENING_HOUR - DAY_STARTS_HOUR


def week_of(day: int) -> int:
    return (day - 1) // 7 + 1


def rng(isl: dict, player: str, day: int, what: str) -> random.Random:
    return random.Random(f"{isl['seed']}:{player}:{day}:{what}")


# ------------------------------------------------------------ the story

_STORY: dict | None = None


def story() -> dict:
    global _STORY
    if _STORY is None:
        _STORY = island_story.load()
    return _STORY


def free_day(day: int) -> dict | None:
    """The free day after the story, or None while the story still runs (T069).

    Past the plan's last day the free days of story/free.json come round in
    order, one a day, each with its own plan and words. A second story only
    has to add plan days and week files: a day it covers is no longer free.
    """
    days = story()["plan"]["days"]
    if day <= len(days):
        return None
    free = story()["free"]["days"]
    return dict(free[(day - len(days) - 1) % len(free)], day=day, week_name=story()["free"].get("week_name"))


def plan_day(day: int) -> dict:
    """The plan of a day: the story's, or after the story a free day's."""
    return free_day(day) or story()["plan"]["days"][day - 1]


def day_words(day: int) -> dict | None:
    """The words of a day: the story's, or a free day's, or None when its week is not written."""
    return island_story.day_words(story(), day) or free_day(day)


def season_of(date: str) -> str:
    return SEASONS[dt.date.fromisoformat(date).month]


def news_of(p: dict, day: int) -> str | None:
    """The morning's news. The first free day of each week tells the season of the play date."""
    words = day_words(day) or {}
    if words.get("kind") == "free" and (day - len(story()["plan"]["days"]) - 1) % 7 == 0:
        return story()["free"]["seasons"][season_of(p["date"])]
    return words.get("news")


def day_tones(isl: dict, player: str, day: int) -> list[str]:
    """The three pep talks offered on a day: always the one that fits."""
    words = day_words(day)
    if words:
        return [t for t in TONES if t in words["pep"]]
    fits = plan_day(day)["fits"]
    others = [t for t in TONES if t != fits]
    rng(isl, player, day, "tones").shuffle(others)
    return [t for t in TONES if t == fits or t in others[:2]]


# ------------------------------------------------------------ a new island

def new(seed: int, now: dt.datetime | None = None) -> dict:
    return {"version": VERSION, "seed": seed,
            "made": now.isoformat() if now else None,
            "night": None, "weather": "sun",
            "town": {"feast": None, "arrival": False, "stalls": 3},
            "players": {}}


def free_houses(isl: dict) -> list[int]:
    taken = {p["house"] for p in isl["players"].values()}
    return [h for h in HOUSES if h not in taken]


def _pick_body(isl: dict, player: str) -> int:
    used = {c["body"] for c in story()["cast"].values() if c.get("body") is not None}
    used |= {p["body"] for p in isl["players"].values()}
    free = [b for b in range(BODIES) if b not in used]
    return rng(isl, player, 0, "body").choice(free)


def _start(isl: dict, player: str, body: dict, now: dt.datetime) -> None:
    if player in isl["players"]:
        raise Refused("You already have a Smiski.")
    name = str(body.get("name", "")).strip()
    if not name or len(name) > NAME_MAX or not all(c.isalpha() or c in " -'" for c in name):
        raise Refused(f"A name is 1 to {NAME_MAX} letters.")
    house = body.get("house")
    if house not in free_houses(isl):
        raise Refused("That house is taken. Pick another.")
    date = play_date(now)
    isl["players"][player] = {
        "name": name, "house": house, "body": _pick_body(isl, player),
        "joined": date, "since": now.isoformat(), "day": 1, "step": "news", "date": date, "seen": date,
        "away": 0, "state": "home", "where": f"h{house}",
        "traits": {t: 0 for t in TRAITS}, "confidence": 1,
        "needs": dict(NEEDS_START), "mood": 0, "trust": 0, "hearts": {},
        "tones": {t: 0 for t in TONES}, "today": None, "timers": [],
        "shells": 0, "wear": [], "closet": [], "charms": [], "log": [],
    }


# ------------------------------------------------------------ one day

def _node(p: dict, place: str) -> str:
    node = story()["places"][place]["node"]
    return f"h{p['house']}" if node == "house" else node


def _ease(p: dict, day: int) -> int:
    """How much easier today is: after an OK or Oops, and on Friday for each Great and OK of the week and after an Oops last Friday."""
    log = [r for r in p["log"] if week_of(r["day"]) == week_of(day)]
    if (day - 1) % 7 == 4:
        last_friday = next((r for r in p["log"] if r["day"] == day - 7), None)
        again = EASE_AFTER["oops"] if last_friday and last_friday.get("turn") == "oops" else 0
        return FRIDAY_EASE * sum(1 for r in log if r.get("turn") in ("great", "ok")) + again
    last = next((r for r in reversed(p["log"]) if r["day"] == day - 1), None)
    return EASE_AFTER.get(last.get("turn"), 0) if last else 0


def _trait_for(p: dict, tone: str) -> str:
    return FEEDS.get(tone) or min(TRAITS, key=lambda t: (p["traits"][t], t))


def turn_of(score: int, level: int) -> str:
    if score >= level + GREAT_OVER:
        return "great"
    if score < level - OOPS_UNDER:
        return "oops"
    return "ok"


def _pep(isl: dict, player: str, p: dict, tone, now: dt.datetime) -> None:
    day = p["day"]
    tones = day_tones(isl, player, day)
    if tone not in tones:
        raise Refused("Pick one of the three.")
    plan = plan_day(day)
    fits = tone == plan["fits"]
    roll = rng(isl, player, day, "moment").randint(0, ROLL_MAX)
    score = (p["traits"][_trait_for(p, plan["fits"])] // TRAIT_STEP + p["mood"] + p["hearts"].get(plan["with"], 0)
             + (PEP_FITS if fits else PEP_OTHER) + roll + _ease(p, day))
    turn = turn_of(score, plan["level"])
    if turn == "great":
        p["hearts"][plan["with"]] = min(HEARTS_MAX, p["hearts"].get(plan["with"], 0) + 1)
    if turn == "oops":
        p["traits"][_trait_for(p, plan["fits"])] += 1      # it grows anyway
    p["tones"][tone] += 1
    p["today"] = {"day": day, "news": (p.get("news") or {}).get("kind"), "pep": tone, "fits": fits,
                  "roll": roll, "score": score, "turn": turn, "answer": None}
    p["state"], p["where"] = "out", _node(p, plan["at"])
    p["step"] = "evening" if is_evening(now) else "out"


def _answer(p: dict, pick) -> None:
    if pick not in ANSWERS:
        raise Refused("Pick one of the three.")
    p["traits"][FEEDS[pick]] += 1
    p["today"]["answer"] = pick
    # A day heard out pays shells: more when the moment went well.
    closet(p)["shells"] += DAY_SHELLS + TURN_SHELLS.get(p["today"]["turn"], 0)
    p["log"].append({"day": p["day"], "pep": p["today"]["pep"], "turn": p["today"]["turn"], "answer": pick})


# ------------------------------------------------------------ the closet
# The things a Smiski collects (Chris, 2026-10-09: "rolling for outfits and
# cool new stuff", "like 100 of them with different rarities"). The list is
# design/village/items.js, written out for this file as story/items.json
# (node design/village/items_json.mjs). A roll costs shells and gives one
# thing. A thing it has already pays some shells back.
ROLL_COST = 25
START_SHELLS = 100           # the first visit to the closet: four rolls
DAY_SHELLS = 30              # for a day heard out (the evening's answer)
TURN_SHELLS = {"great": 15, "ok": 5}
BACK = (10, 15, 25, 50, 100)  # shells back for a thing it has, by rarity
PITY = 10                    # every this many rolls with nothing rare, the next is rare or better
RARE = 2


@functools.lru_cache(maxsize=1)
def items() -> dict:
    """The list of things: {"odds": [...], "items": [{id, name, slot, rare}], "by": {id: item}}."""
    got = json.loads((island_story.STORY / "items.json").read_text())
    got["by"] = {it["id"]: it for it in got["items"]}
    return got


def closet(p: dict) -> dict:
    """The player, with the closet's fields. A Smiski from before the closet
    gets them here, and its first shells."""
    if "rolls" not in p:
        p["rolls"], p["dry"], p["last"] = 0, 0, None
        p["shells"] = p.get("shells", 0) + START_SHELLS
        p["closet"] = [i for i in p.get("closet", []) if i in items()["by"]]
        p["wear"] = [i for i in p.get("wear", []) if i in items()["by"]]
    return p


def _roll(isl: dict, player: str, p: dict) -> None:
    closet(p)
    if p["shells"] < ROLL_COST:
        raise Refused(f"A roll is {ROLL_COST} shells. A day with your Smiski pays {DAY_SHELLS}.")
    all_items = items()
    r = rng(isl, player, p["rolls"], "roll")
    odds = list(all_items["odds"])
    if p["dry"] >= PITY - 1:
        odds = [0] * RARE + odds[RARE:]
    rare = r.choices(range(len(odds)), weights=odds)[0]
    thing = r.choice([it for it in all_items["items"] if it["rare"] == rare])
    new = thing["id"] not in p["closet"]
    back = 0 if new else BACK[rare]
    if new:
        p["closet"].append(thing["id"])
    p["shells"] += back - ROLL_COST
    p["dry"] = 0 if rare >= RARE else p["dry"] + 1
    p["rolls"] += 1
    p["last"] = {"n": p["rolls"], "item": thing["id"], "new": new, "back": back}


def _wear(p: dict, item) -> None:
    """Put a thing on, in place of what is in its slot, or take it off."""
    closet(p)
    thing = items()["by"].get(item) if isinstance(item, str) else None
    if thing is None or item not in p["closet"]:
        raise Refused("It does not have that.")
    if item in p["wear"]:
        p["wear"].remove(item)
        return
    by = items()["by"]
    p["wear"] = [i for i in p["wear"] if by[i]["slot"] != thing["slot"]] + [item]


def _gift(isl: dict, player: str, p: dict, body: dict, now: dt.datetime) -> None:
    """Give a friend a thing from the closet: one a day, and it reaches them in the morning.

    The thing leaves `closet` and `wear` now. The friend's `parcels` holds it
    until their night, when `_open_parcels` puts it in their closet (or pays
    its shells back, as a roll does) and tells it in the morning's news.
    A gift counts as a meeting between the two (M001's hearts).
    """
    closet(p)
    to, item = body.get("to"), body.get("item")
    friend = isl["players"].get(to) if isinstance(to, str) else None
    if friend is None:
        raise Refused("Nobody by that name lives here.")
    if to == player:
        raise Refused("It cannot give a gift to itself.")
    if not isinstance(item, str) or item not in p["closet"] or item not in items()["by"]:
        raise Refused("It does not have that.")
    today = play_date(now)
    if (p.get("gave") or {}).get("date") == today:
        raise Refused("One gift a day. Tomorrow it can give another.")
    p["closet"].remove(item)
    if item in p["wear"]:
        p["wear"].remove(item)
    p["gave"] = {"date": today, "to": to, "item": item}
    friend.setdefault("parcels", []).append({"from": player, "item": item, "date": today})
    key = "|".join(sorted((player, to)))
    isl.setdefault("meetings", {})[key] = isl.get("meetings", {}).get(key, 0) + 1


def _vote(isl: dict, player: str, body: dict) -> None:
    """Pick the weekend's event, on the island's Friday or Saturday. A new pick replaces the old."""
    sunday = _weekend_sunday(isl)
    if sunday is None or (island_day(isl) - 1) % 7 not in VOTE_DAYS:
        raise Refused("The island votes on Friday and Saturday.")
    event = body.get("event")
    if event not in WEEKEND:
        raise Refused("Pick a picnic, a film night or a fishing contest.")
    isl.setdefault("votes", {}).setdefault(str(sunday), {})[player] = event


def _open_parcels(isl: dict, p: dict, ended: str, date: str) -> None:
    """The night opens the parcels sent on or before `ended`: into the closet, or shells back.
    `p["got"]` tells of them on the morning of `date`, and on that morning only."""
    closet(p)
    opened, kept = [], []
    for parcel in p.get("parcels", []):
        if parcel["date"] > ended:
            kept.append(parcel)
            continue
        thing = items()["by"].get(parcel["item"])
        if thing is None:
            continue
        new = thing["id"] not in p["closet"]
        back = 0 if new else BACK[thing["rare"]]
        if new:
            p["closet"].append(thing["id"])
        p["shells"] += back
        sender = isl["players"].get(parcel["from"], {}).get("name", "a friend")
        opened.append({"from": sender, "item": thing["id"], "new": new, "back": back})
    p["parcels"] = kept
    if opened:
        p["got"] = {"date": date, "items": opened}
    else:
        p.pop("got", None)


def gift_lines(p: dict) -> list[str]:
    """The morning's lines about the parcels opened in the night, while it is still that morning."""
    got = p.get("got")
    if not got or got["date"] != p["date"]:
        return []
    by = items()["by"]
    return [f"A parcel from {g['from']}: {by[g['item']]['name']}."
            + ("" if g["new"] else f" It had one, so {g['back']} shells back.") for g in got["items"]]


def gave_today(p: dict, now: dt.datetime) -> dict | None:
    """The gift sent today, {to, item}, or None."""
    gave = p.get("gave")
    if not gave or gave["date"] != play_date(now):
        return None
    return {"to": gave["to"], "item": gave["item"]}


def closet_view(p: dict) -> dict:
    return {"shells": p["shells"], "cost": ROLL_COST, "owned": list(p["closet"]), "wear": list(p["wear"]),
            "rolls": p["rolls"], "last": p["last"], "of": len(items()["items"])}


def confidence_of(p: dict) -> int:
    """The step of confidence, 1 to 10, from the story days lived and the traits. It never falls."""
    lived, grown = p["day"] - 1, sum(p["traits"].values())
    step = 1
    for n, days in enumerate(STEP_DAYS[1:], start=2):
        if lived >= days and (n == len(STEPS) or grown >= days * TRAITS_PER_DAY):
            step = n
    return max(p.get("confidence", 1), step)


def step_name(p: dict) -> str:
    return STEPS[p["confidence"] - 1]


def mood_of(needs: dict) -> int:
    """Mood, -2 to 2, from the mean of the four needs."""
    mean = sum(needs.values()) / len(needs)
    for below, mood in MOOD_BANDS:
        if mean < below:
            return mood
    return 2


def _fill(p: dict, need: str, amount: int) -> None:
    p["needs"][need] = max(0, min(NEED_MAX, p["needs"][need] + amount))
    p["mood"] = mood_of(p["needs"])


def _snack(p: dict, now: dt.datetime) -> None:
    fed = p.get("fed") or {}
    n = fed.get("n", 0) if fed.get("date") == play_date(now) else 0
    if n >= SNACKS_A_DAY:
        raise Refused("It is full. No more snacks today.")
    p["fed"] = {"date": play_date(now), "n": n + 1}
    _fill(p, "food", SNACK_FOOD)


def _come_out(p: dict) -> None:
    """A pat or a walk brings a hiding Smiski out, to a day of care: the story goes on tomorrow."""
    if p["step"] == "coax":
        p["step"] = "care"
        if p["state"] == "hide":
            p["state"] = "home"


def _pat(p: dict) -> None:
    _fill(p, "fun", PAT_FUN)
    _fill(p, "friends", PAT_FRIENDS)
    _come_out(p)


def _walk(p: dict, to, now: dt.datetime) -> None:
    places = story()["places"]
    if to not in places:
        raise Refused("It does not know that place.")
    if places[to].get("opens", 1) > week_of(p["day"]):
        raise Refused("It is not ready to go there yet.")
    node = _node(p, to)
    p["timers"] = [t for t in p["timers"] if t["kind"] != "walk"]
    p["timers"].append({"kind": "walk", "to": node,
                        "ends": (now + dt.timedelta(minutes=WALK_MINUTES)).isoformat()})
    _come_out(p)
    p["state"] = "walk"
    _fill(p, "fun", WALK_FUN)


def _end_timers(p: dict, now: dt.datetime) -> None:
    """A timer ends on the first read after its end."""
    for t in [t for t in p["timers"] if dt.datetime.fromisoformat(t["ends"]) <= now]:
        p["timers"].remove(t)
        if t["kind"] == "walk":
            p["where"] = t["to"]
            if p["state"] == "walk":
                p["state"] = "home" if t["to"] == f"h{p['house']}" else "out"


def _fall(p: dict, now: dt.datetime) -> None:
    """Needs fall with the whole hours since `since`, never below SELF_CARE by falling.

    Rest holds while it is asleep: you put it to bed, so it wakes rested (F016).
    """
    since = dt.datetime.fromisoformat(p["since"])
    hours = int((now - since).total_seconds() // 3600)
    if hours <= 0:
        return
    for need, per_hour in NEED_FALL.items():
        value = p["needs"][need]
        if value > SELF_CARE and not (need == "rest" and p["step"] == "asleep"):
            p["needs"][need] = max(SELF_CARE, value - per_hour * hours)
    p["mood"] = mood_of(p["needs"])
    p["since"] = (since + dt.timedelta(hours=hours)).isoformat()


def _tick(p: dict, now: dt.datetime) -> None:
    """What the time alone moves: timers end, needs fall, and out turns to evening at 17:00."""
    _end_timers(p, now)
    _fall(p, now)
    if p["step"] == "out" and p["date"] == play_date(now) and is_evening(now):
        p["step"] = "evening"


# ------------------------------------------------------------ the night

def _night_at(date: dt.date, tz) -> dt.datetime:
    return dt.datetime(date.year, date.month, date.day, DAY_STARTS_HOUR, tzinfo=tz)


def _event(isl: dict, player: str, p: dict, date: str) -> dict:
    """The night's one event for a player: it becomes the morning's news."""
    r = rng(isl, player, p["day"], f"night:{date}")
    kind = r.choice(EVENTS)
    if kind == "dream":
        return {"kind": "dream"}
    if kind == "visitor":
        met = sorted(p["hearts"]) or [plan_day(p["day"])["with"]]
        return {"kind": "visitor", "who": r.choice(met)}
    if kind == "weather":
        return {"kind": "weather", "weather": dry(isl["weather"])}
    if kind == "mischief":
        return {"kind": "mischief", "what": r.choice(MISCHIEF)}
    what = r.choice(TOWN)
    if what == "stall":
        isl["town"]["stalls"] = min(STALLS_MAX, isl["town"]["stalls"] + 1)
    elif what == "arrival":
        isl["town"]["arrival"] = True
    return {"kind": "town", "what": what}


def _night(isl: dict, player: str, p: dict, ended: str, when: dt.datetime) -> None:
    """One night for one player. `ended` is the play date the night closes."""
    _end_timers(p, when)
    _fall(p, when)
    p["timers"] = [t for t in p["timers"] if t["kind"] != "walk"]    # it walks home for the night
    today = p["today"]
    if p["step"] == "care":                  # a day of care: it is itself again, the story day waits
        p["away"] = 0
        p["trust"] += TRUST_UP
        p["state"], p["where"] = "home", f"h{p['house']}"
    elif today and today.get("day") == p["day"] and today.get("pep"):
        if not today.get("answer"):          # it went to bed untold: the day still counts
            p["log"].append({"day": p["day"], "pep": today["pep"], "turn": today["turn"], "answer": None})
        p["day"] += 1
        p["away"] = 0
        p["trust"] += TRUST_UP
        p["confidence"] = confidence_of(p)
        p["state"], p["where"] = "home", f"h{p['house']}"
    else:
        p["away"] += 1
        p["trust"] = max(0, p["trust"] - TRUST_DOWN)
        if p["away"] >= AWAY_FERRY:
            p["state"], p["where"] = "ferry", _node(p, "quay")
            for need in p["needs"]:          # it comes back tired and hungry, but whole
                p["needs"][need] = min(p["needs"][need], SELF_CARE)
            p["mood"] = mood_of(p["needs"])
        elif p["away"] >= AWAY_HIDE:
            p["state"], p["where"] = "hide", f"h{p['house']}"
        else:
            p["state"], p["where"] = "pier", _node(p, "pier")
    date = (dt.date.fromisoformat(ended) + dt.timedelta(days=1)).isoformat()
    p["news"] = ({"kind": "away", "days": p["away"], "state": p["state"]} if p["away"]
                 else _event(isl, player, p, date))
    p["today"] = None
    p["date"] = date
    p["step"] = "coax" if p["away"] >= AWAY_HIDE else "news"
    _open_parcels(isl, p, ended, date)


def _meet(isl: dict, came: list[str], date: str) -> None:
    """The players who came on one day meet, two by two (three when the count is odd).

    `date` is the morning that tells of it. Each one's `met` holds the
    others, the line, and that date; a player alone meets nobody and keeps
    no `met`. Every pair's count of meetings goes up by one.
    """
    came = sorted(came)
    for player in came:
        isl["players"][player].pop("met", None)
    if len(came) < 2:
        return
    r = rng(isl, "island", 0, f"meet:{date}")
    r.shuffle(came)
    groups = [came[i:i + 2] for i in range(0, len(came), 2)]
    if len(groups[-1]) == 1:
        groups[-2].append(groups.pop()[0])
    read = isl.setdefault("met_lines", {})
    for group in groups:
        step = min(isl["players"][a]["confidence"] for a in group)
        fits = [i for i, m in enumerate(MEETINGS) if m[0] <= step]
        keys = ["|".join(sorted((a, b))) for i, a in enumerate(group) for b in group[i + 1:]]
        line = r.choice(_fresh(fits, [read.get(k, {}) for k in keys], date))
        for a in group:
            isl["players"][a]["met"] = {"date": date, "with": [b for b in group if b != a], "line": line}
        for key in keys:
            isl.setdefault("meetings", {})[key] = isl.get("meetings", {}).get(key, 0) + 1
            read.setdefault(key, {})[str(line)] = date


def _fresh(fits: list[int], read: list[dict], date: str) -> list[int]:
    """The lines in `fits` that no pair in `read` saw in the last MEET_WINDOW days (F029).

    `read` holds one map per pair, from a line's index (as text) to the
    morning that pair last read it.
    When every fitting line is that recent, the half of them read longest ago,
    so a pair with few lines does not read them in the same order every week.
    """
    last = {}
    for seen in read:
        for line, when in seen.items():
            last[int(line)] = max(last.get(int(line), when), when)
    since = (dt.date.fromisoformat(date) - dt.timedelta(days=MEET_WINDOW)).isoformat()
    fresh = [i for i in fits if last.get(i, "") <= since]
    if fresh:
        return fresh
    by_age = sorted(fits, key=lambda i: last[i])
    return by_age[:max(1, len(by_age) // 2)]


def hearts_between(isl: dict, a: str, b: str) -> int:
    """The hearts between two players, 0 to HEARTS_MAX: one for every MEET_EVERY meetings."""
    return min(HEARTS_MAX, isl.get("meetings", {}).get("|".join(sorted((a, b))), 0) // MEET_EVERY)


def _met_today(isl: dict, player: str) -> dict | None:
    """The meeting the morning's news tells, while this is still that day, or None."""
    p = isl["players"][player]
    met = p.get("met")
    if not met or met["date"] != p["date"] or not all(b in isl["players"] for b in met["with"]):
        return None
    return met


def meet_line(isl: dict, player: str) -> str | None:
    """The line of today's meeting with the names in, or None."""
    met = _met_today(isl, player)
    if not met:
        return None
    names = [isl["players"][b]["name"] for b in sorted(met["with"] + [player])]    # the same line for both
    who = ", ".join(names[:-1]) + " and " + names[-1]
    return MEETINGS[met["line"]][3].replace("{who}", who)


def catch_up(isl: dict, now: dt.datetime) -> int:
    """Run one night for each 03:00 since the last one. Answers how many ran."""
    current = dt.date.fromisoformat(play_date(now))
    if isl["night"] is None:
        isl["night"] = _night_at(current, now.tzinfo).isoformat()
        return 0
    last = dt.datetime.fromisoformat(isl["night"]).date()
    nights = max(0, (current - last).days)
    for n in range(1, nights + 1):
        date = last + dt.timedelta(days=n)
        ended = (date - dt.timedelta(days=1)).isoformat()
        isl["weather"] = rng(isl, "island", 0, f"weather:{date}").choice(DRY)
        came = [player for player, p in isl["players"].items()
                if p["date"] == ended and (p["today"] or {}).get("day") == p["day"] and (p["today"] or {}).get("pep")]
        for player, p in isl["players"].items():
            if p["date"] <= ended:
                _night(isl, player, p, ended, _night_at(date, now.tzinfo))
        _meet(isl, came, date.isoformat())
    if nights:
        isl["night"] = _night_at(current, now.tzinfo).isoformat()
    return nights


def _back(p: dict) -> None:
    """The day the player comes back, it comes home from the pier or the ferry."""
    if p["state"] in ("pier", "ferry"):
        p["state"], p["where"] = "home", f"h{p['house']}"


CARE = ("coax", "care", "news", "moment", "out", "evening")
ALLOWED = {"read": ("news",), "pep": ("moment",), "answer": ("evening",), "sleep": ("evening",),
           "snack": CARE, "pat": CARE, "walk": CARE}
NOT_NOW = {
    "coax": "It is hiding. Give it a pat first.",
    "care": "It needs a quiet day with you. The story goes on tomorrow.",
    "news": "Read the news first.",
    "moment": "Pick a pep talk first.",
    "out": "It is out. Come back at 5.",
    "evening": "It wants to tell you about its day.",
    "asleep": "It is asleep. Come back in the morning.",
}


# ------------------------------------------------------------ what the phone gets

LATER = {"out": "Back at 5", "asleep": "Up in the morning"}
# What a friend's Smiski does now, one word for its step of the day (the
# Friends tab, M003b). A step not here reads as "Up".
DOES = {"asleep": "Asleep", "news": "Waking", "moment": "Up", "out": "Out",
        "evening": "Home", "coax": "Hiding", "care": "Resting"}


def does_now(p: dict) -> str:
    """One word for what a Smiski does now: Asleep, Waking, Up, Out, Home, Hiding, Resting."""
    return DOES.get(p["step"], "Up")


def known(isl: dict, player: str) -> list[dict]:
    """The named ones a player's Smiski has met, in the order it met them, each with its hearts.

    One is met on the first day it is the day's `with` (plan.json), up to
    today (F031). After those come, in the cast's order, the ones the player
    has hearts with, and the ones that arrive later than week 1 (`arrives`
    in cast.json: Tofu from week 17) once their week has come. `hearts` is
    the player's own count with that one (0 to HEARTS_MAX), `about` the
    cast's one line about it.
    """
    p = isl["players"][player]
    day = max(p["day"], 1)
    hearts = p.get("hearts", {})
    cast = story()["cast"]
    met: list[str] = []
    for d in range(1, min(day, island_story.LAST_DAY) + 1):
        w = plan_day(d).get("with")
        if w in cast and w not in met:
            met.append(w)
    met += [key for key, c in cast.items() if key not in met
            and (hearts.get(key, 0) > 0 or 1 < c.get("arrives", 1) <= week_of(day))]
    return [{"id": key, "name": cast[key]["name"], "hearts": min(HEARTS_MAX, hearts.get(key, 0)),
             "about": cast[key].get("about", "")} for key in met]
CAN_ORDER = ("read", "pep", "answer", "sleep", "snack", "pat", "walk")


def _fill_name(text, name: str):
    return text.replace("{name}", name) if isinstance(text, str) else text


def way_of(p: dict) -> str | None:
    """The tone the player picked most, or None before the first pep talk. A tie goes to the first in TONES."""
    tones = p.get("tones") or {}
    best = max(TONES, key=lambda t: (tones.get(t, 0), -TONES.index(t)))
    return best if tones.get(best, 0) else None


def own_lines(p: dict, day: int) -> list[str] | None:
    """The lines it says in its own way on `day`, each one a line the player picked, or None on any other day.

    Day 124: one pep talk you gave in your most used tone, the latest that went
    great if one did. A speech day: up to SPEECH_LINES of your pep talks and
    answers, your tone first, then the ones that went great, in day order.
    """
    if day not in OWN_PEP_DAYS and day not in SPEECH_DAYS:
        return None
    way = way_of(p)
    said = []                  # (part, tone, turn, day, text) of each line the player picked
    for row in p.get("log") or []:
        if row["day"] >= day:
            continue           # today's own pick is not a line it learned yet
        words = day_words(row["day"]) or {}
        for part, key, tone in (("pep", row.get("pep"), row.get("pep")),
                                ("answers", row.get("answer"), ANSWER_TONE.get(row.get("answer")))):
            text = (words.get(part) or {}).get(key) if key else None
            if text:
                said.append((part, tone, row.get("turn"), row["day"], _fill_name(text, p["name"])))
    if day in OWN_PEP_DAYS:
        peps = sorted((s for s in said if s[0] == "pep" and s[1] == way), key=lambda s: (s[2] == "great", s[3]))
        return [peps[-1][4]] if peps else []
    picked = sorted(said, key=lambda s: (s[1] != way, s[2] != "great", s[3]))[:SPEECH_LINES]
    return [s[4] for s in sorted(picked, key=lambda s: s[3])]


PLAYBACK_SECONDS = 60          # the play-back after the feast lasts about this long


def playback(isl: dict, player: str, now: dt.datetime) -> dict:
    """The play-back after the feast (T068): the first day, each friend, each feast, the speech, the light.

    `ready` once day 180 has a log row. Each scene has its `day`, the turn
    line the player lived that day (the speech has `lines`), and `seconds`,
    an even share of PLAYBACK_SECONDS. A friend shows on the first day they
    gained a heart. It works on a copy, so it changes nothing.
    """
    isl = json.loads(json.dumps(isl))
    catch_up(isl, now)
    p = isl["players"].get(player)
    if p is None or not any(r["day"] == island_story.LAST_DAY for r in p["log"]):
        return {"ok": True, "player": player, "ready": False, "scenes": []}
    rows = {r["day"]: r for r in p["log"] if r["day"] <= island_story.LAST_DAY}

    def scene(kind: str, day: int, **more) -> dict:
        words = day_words(day) or {}
        text = _fill_name((words.get("turn") or {}).get(rows[day]["turn"]), p["name"])
        return dict({"kind": kind, "day": day, "text": text}, **more)

    scenes, met = [scene("first", min(rows))], set()
    for day in sorted(rows):
        plan, great = plan_day(day), rows[day]["turn"] == "great"
        if plan["kind"] == "feast":
            scenes.append(scene("feast", day))
        elif great and plan["with"] not in met and day > min(rows):
            scenes.append(scene("friend", day, **{"with": plan["with"]}))
        if great:
            met.add(plan["with"])      # a friend won on the first day or at a feast is not shown twice
    # The speech comes just before the feast of lights: "it speaks, then lights the lamp".
    scenes.insert(len(scenes) - 1, {"kind": "speech", "day": island_story.LAST_DAY,
                                    "lines": own_lines(p, island_story.LAST_DAY)})
    for s in scenes:
        s["seconds"] = round(PLAYBACK_SECONDS / len(scenes), 1)
    return {"ok": True, "player": player, "ready": True, "scenes": scenes}


def view(isl: dict, player: str, now: dt.datetime) -> dict:
    """What the phone draws at `now`: the card of the step, its choices, and what fits now.

    It works on a copy, so it changes nothing. A day whose week has no words
    yet has None for every text.
    """
    isl = json.loads(json.dumps(isl))
    catch_up(isl, now)
    p = isl["players"].get(player)
    if p is None:
        return {"ok": True, "player": player, "smiski": None, "houses": free_houses(isl), "can": ["start"]}
    _tick(p, now)
    _back(p)
    closet(p)
    day, step = p["day"], p["step"]
    words = day_words(day) or {}
    plan = plan_day(day)
    say = lambda text: _fill_name(text, p["name"])     # noqa: E731
    card, picks = {"kind": step}, []
    turn = (p["today"] or {}).get("turn")
    if step == "news":
        card["text"] = say(news_of(p, day))
        meet = meet_line(isl, player)
        if meet:
            card["meet"] = meet
        gifts = gift_lines(p)
        if gifts:
            card["gifts"] = gifts
        sunday = weekend_line(isl, player)
        if sunday:
            card["weekend"] = sunday
    elif step == "moment":
        card.update(text=say(words.get("moment")), **{"with": plan["with"]}, at=_node(p, plan["at"]))
        picks = [{"tone": t, "text": say((words.get("pep") or {}).get(t))} for t in day_tones(isl, player, day)]
    elif step == "out":
        card["text"] = say((words.get("turn") or {}).get(turn))
    elif step == "evening":
        card["text"] = say((words.get("evening") or {}).get(turn))
        answer = p["today"].get("answer")
        if not answer:
            picks = [{"pick": a, "text": say((words.get("answers") or {}).get(a))} for a in ANSWERS]
        elif answer in SIGNS:
            card["answer"] = {"pick": answer, "you": say((words.get("answers") or {}).get(answer)),
                              "reply": say(SIGN_WORDS[answer]), "sign": SIGNS[answer]}
    own = own_lines(p, day) if step in ("out", "evening") else None
    if own:
        card["own"] = own
    fed = p.get("fed") or {}
    full = fed.get("date") == play_date(now) and fed.get("n", 0) >= SNACKS_A_DAY
    can = [a for a in CAN_ORDER if step in ALLOWED[a] and not (a == "snack" and full)
           and not (a == "answer" and p["today"].get("answer"))
           and not (a == "sleep" and not p["today"].get("answer"))]
    week = week_of(day)
    names = {w["week"]: w["name"] for w in (story()["plan"] or {}).get("weeks", [])}
    keep = ("name", "house", "wear", "state", "where", "mood", "needs", "confidence", "trust", "shells")
    return {"ok": True, "player": player,
            "smiski": dict({k: p[k] for k in keep}, step_name=step_name(p)),
            "day": day, "week": week, "week_name": plan.get("week_name") or names.get(min(week, len(names) or 1)),
            "step": step, "card": card, "picks": picks, "can": can, "later": LATER.get(step),
            "closet": closet_view(p), "gave": gave_today(p, now), "vote": vote_view(isl, player)}


def _last_turn(p: dict) -> str | None:
    """How the friend's last played day went (F033): the moment's outcome line, with its name. None before a day."""
    row = p["log"][-1] if p.get("log") else None
    if row is None:
        return None
    words = day_words(row["day"]) or {}
    return _fill_name((words.get("turn") or {}).get(row["turn"]), p["name"])


def friends(isl: dict, player: str, now: dt.datetime) -> dict:
    """The Friends tab at `now`: the other players, in id order.

    Each one: `id`, `name`, `house`, `wear`, `state`, `where`, `step` (its
    step of confidence, "Says hi"), `hearts` between you (0 to 5) and `ago`,
    the days since it last came (0 is today). It works on a copy.
    """
    isl = json.loads(json.dumps(isl))
    catch_up(isl, now)
    me = isl["players"].get(player)
    if me is None:
        return {"ok": True, "player": player, "smiski": None, "friends": [], "named": [], "hearts_max": HEARTS_MAX}
    today = dt.date.fromisoformat(play_date(now))
    out = []
    for who, p in sorted(isl["players"].items()):
        if who == player:
            continue
        _tick(p, now)
        _back(p)
        closet(p)
        seen = dt.date.fromisoformat(p.get("seen") or p["date"])
        out.append({"id": who, "name": p["name"], "house": p["house"], "wear": list(p["wear"]),
                    "state": p["state"], "where": p["where"], "step": step_name(p), "does": does_now(p),
                    "hearts": hearts_between(isl, player, who), "ago": max(0, (today - seen).days),
                    "last": _last_turn(p)})
    _tick(me, now)
    return {"ok": True, "player": player, "smiski": me["name"], "friends": out, "named": known(isl, player),
            "hearts_max": HEARTS_MAX}


def path(isl: dict, player: str, now: dt.datetime) -> dict:
    """The Story tab at `now`: the 26 weeks in order, and the lines of each day played.

    A week is `done`, `now` or `later`. A done week and this week keep their
    played days, each with the lines of that day: what you said, how it went,
    what it said in the evening, and your answer. A later week has its name
    only. Every text is filled with the name; a word not written is None.
    """
    isl = json.loads(json.dumps(isl))
    catch_up(isl, now)
    p = isl["players"].get(player)
    if p is None:
        return {"ok": True, "player": player, "smiski": None, "weeks": []}
    _tick(p, now)
    say = lambda text: _fill_name(text, p["name"])     # noqa: E731
    names = [w["name"] for w in story()["plan"]["weeks"]]
    last = len(names)
    here = week_of(p["day"]) if p["day"] <= island_story.LAST_DAY else last + 1
    played: dict[int, list] = {}
    for row in p["log"]:
        words = day_words(row["day"]) or {}
        line = lambda part, key: say((words.get(part) or {}).get(key)) if key else None     # noqa: E731
        played.setdefault(week_of(row["day"]), []).append({
            "day": row["day"], "pep": line("pep", row["pep"]), "turn": line("turn", row["turn"]),
            "evening": line("evening", row["turn"]), "answer": line("answers", row["answer"])})
    weeks = []
    for n, name in enumerate(names, 1):
        state = "done" if n < here else "now" if n == here else "later"
        weeks.append({"week": n, "name": name, "state": state,
                      "days": played.get(n, []) if state != "later" else []})
    return {"ok": True, "player": player, "week": min(here, last), "weeks": weeks}


def tv(isl: dict, now: dt.datetime) -> dict:
    """What the TV page draws at `now` (HOW.md "The message the TV page takes").

    Each player's Smiski in the town. The name is the only text a player
    typed that is in it. It works on a copy, so it changes nothing.
    """
    isl = json.loads(json.dumps(isl))
    catch_up(isl, now)
    smiskis = []
    for player, p in sorted(isl["players"].items()):
        _tick(p, now)
        _back(p)
        smiskis.append({"id": player, "name": p["name"], "body": p["body"], "house": p["house"],
                        "wear": list(p["wear"]), "state": p["state"], "to": p["where"]})
    _together(isl, smiskis)
    out = {"v": VERSION, "smiskis": smiskis, "named": named(isl), "weather": dry(isl["weather"]),
           "hill": hill(isl), "feast": feast(isl), "arrival": bool(isl["town"]["arrival"])}
    w = weekend(isl)
    if w:
        out["weekend"] = {"event": w["event"], "at": w["at"]}
    return out


def _together(isl: dict, smiskis: list[dict]) -> None:
    """While two or three who met are awake on the day their news tells of it, they are at the line's place.

    Each one gets `with` (the others' ids), `does`, and the same `to`. One
    whose friends are asleep is alone, as on any day.
    """
    awake = {s["id"] for s in smiskis if isl["players"][s["id"]]["step"] != "asleep"}
    for s in smiskis:
        met = _met_today(isl, s["id"]) if s["id"] in awake else None
        others = [b for b in met["with"] if b in awake] if met else []
        if others:
            _, place, does, _ = MEETINGS[met["line"]]
            s.update(**{"with": others}, does=does, to=_node(isl["players"][s["id"]], place))


def named(isl: dict) -> dict:
    """Where each named one with a body is today, on the owner's story day.

    `at` is the node of its home place, or of the day's place for the friend
    of the day (the owner's door on a day at home), or None before the week
    it arrives. TJ has no body: he is
    `hill` and the cat, not one of these.
    """
    owner = isl["players"].get(HILL_DAY_OF)
    day = owner["day"] if owner else 0
    places = story()["places"]
    plan = plan_day(day) if day >= 1 else {}
    out = {}
    for key, c in story()["cast"].items():
        if c.get("body") is None:
            continue
        place = plan.get("at") if plan.get("with") == key else c.get("home")
        here = week_of(max(day, 1)) >= c.get("arrives", 1) and place in places
        at = (_node(owner, place) if owner else places[place]["node"]) if here else None
        out[key] = {"body": c["body"], "name": c["name"], "at": None if at == "house" else at}
    return out


def feast(isl: dict) -> dict | None:
    """The month's feast, on the owner's story day that the plan names a feast, or None.

    `at` is the node where the town meets. `last` is day 180's feast of lights.
    """
    owner = isl["players"].get(HILL_DAY_OF)
    day = owner["day"] if owner else 0
    if not 1 <= day <= island_story.LAST_DAY:
        return None
    plan = plan_day(day)
    if plan.get("kind") != "feast":
        return None
    return {"day": day, "at": story()["places"][plan["at"]]["node"], "last": day == island_story.LAST_DAY}


def island_day(isl: dict) -> int:
    """The island's story day: the owner's, or with no owner the first player's (by id), or 0."""
    p = isl["players"].get(HILL_DAY_OF)
    if p is None and isl["players"]:
        p = isl["players"][sorted(isl["players"])[0]]
    return p["day"] if p else 0


def _weekend_sunday(isl: dict) -> int | None:
    """The Sunday of the island's week, from Friday to Sunday, or None (no week, past day 180, a feast)."""
    day = island_day(isl)
    wd = (day - 1) % 7
    if not 1 <= day <= island_story.LAST_DAY or wd not in VOTE_DAYS + (6,):
        return None
    sunday = day + 6 - wd
    if sunday > island_story.LAST_DAY or plan_day(sunday).get("kind") == "feast":
        return None
    return sunday


def vote_view(isl: dict, player: str) -> dict | None:
    """The vote the phone draws on Friday and Saturday: the three picks and this player's, or None."""
    sunday = _weekend_sunday(isl)
    if sunday is None or (island_day(isl) - 1) % 7 not in VOTE_DAYS:
        return None
    return {"day": sunday, "picks": list(WEEKEND), "mine": isl.get("votes", {}).get(str(sunday), {}).get(player)}


def weekend(isl: dict) -> dict | None:
    """The weekend's event, on the island's Sunday, or None.

    The event with the most votes happens. A tie goes to the seed's pick
    among the tied; with no vote the seed picks. `came` lists the players
    who voted, in id order. `at` is the town's node.
    """
    sunday = _weekend_sunday(isl)
    if sunday is None or (island_day(isl) - 1) % 7 != 6:
        return None
    votes = isl.get("votes", {}).get(str(sunday), {})
    count = {e: sum(1 for v in votes.values() if v == e) for e in WEEKEND}
    order = list(WEEKEND)
    rng(isl, "island", sunday, "weekend").shuffle(order)
    event = next(e for e in order if count[e] == max(count.values()))
    came = sorted(p for p, e in votes.items() if p in isl["players"] and e in WEEKEND)
    return {"day": sunday, "event": event, "at": story()["places"][WEEKEND_AT[event]]["node"], "came": came}


def weekend_line(isl: dict, player: str | None = None) -> str | None:
    """Sunday's line for the news: what happened, and who came.

    It names at most `WEEKEND_NAMES` (three) who came, the reader first if
    they came, then "and 25 more came" (F030). With long names it names
    fewer, so the line stays under `island_story.NEWS_MAX`; one name and the
    count always fit.
    """
    w = weekend(isl)
    if w is None:
        return None
    line = WEEKEND_LINES[w["event"]]
    came = ([player] if player in w["came"] else []) + [p for p in w["came"] if p != player]
    names = [isl["players"][p]["name"] for p in came]
    if not names:
        return line
    for n in range(min(WEEKEND_NAMES, len(names)), 0, -1):
        rest = len(names) - n
        head = names[:n] if rest else names[:n - 1]           # "Pip, Burse and Nav" or "Pip, Burse, Nav and 2 more"
        tail = f"{rest} more" if rest else names[n - 1]
        who = ", ".join(head) + " and " + tail if head else tail
        out = f"{line} {who} came."
        if len(out) <= island_story.NEWS_MAX or n == 1:
            return out


def hill(isl: dict) -> dict:
    """What the far hill, the giant TJ out at sea, does today: still, gone, or one slow move.

    It keeps the owner's story day. With no owner yet it is day 0, here and still.
    After day 180 it is still: day 180's move is that day's alone.
    """
    owner = isl["players"].get(HILL_DAY_OF)
    day = owner["day"] if owner else 0
    does = plan_day(day).get("hill") if 1 <= day <= island_story.LAST_DAY else None
    return {"day": day, "here": does != "gone", "does": None if does == "gone" else does}


def act(isl: dict, player: str, body: dict, now: dt.datetime) -> dict:
    """Do one action. Answers the new island, or raises Refused and changes nothing."""
    new_isl = json.loads(json.dumps(isl))     # the island is JSON, and this copy is 10 times a deepcopy
    act_in_place(new_isl, player, body, now)
    return new_isl


def act_in_place(isl: dict, player: str, body: dict, now: dt.datetime) -> None:
    """`act` with no copy: it changes `isl`, and a refusal may leave it half changed.

    Only the test player uses it, and a refusal ends its game. The copy in
    `act` was three quarters of the test player's time (F003).
    """
    catch_up(isl, now)
    action = body.get("action")
    if action == "start":
        _start(isl, player, body, now)
        return
    p = isl["players"].get(player)
    if p is None:
        raise Refused("Name your Smiski first.")
    _tick(p, now)
    _back(p)
    if action in ("roll", "wear", "gift", "vote"):
        # The closet and the vote are open at any hour, whatever the day's step.
        if action == "roll":
            _roll(isl, player, p)
        elif action == "wear":
            _wear(p, body.get("item"))
        elif action == "vote":
            _vote(isl, player, body)
        else:
            _gift(isl, player, p, body, now)
        p["seen"] = play_date(now)
        return
    if action not in ALLOWED:
        raise Refused("That is not something it can do.")
    if p["step"] not in ALLOWED[action]:
        raise Refused(NOT_NOW[p["step"]])
    if action == "read":
        p["step"] = "moment"
    elif action == "pep":
        _pep(isl, player, p, body.get("tone"), now)
    elif action == "answer":
        if p["today"].get("answer"):
            raise Refused("You already answered. Say good night.")
        _answer(p, body.get("pick"))
    elif action == "snack":
        _snack(p, now)
    elif action == "pat":
        _pat(p)
    elif action == "walk":
        _walk(p, body.get("to"), now)
    elif action == "sleep":
        if not p["today"].get("answer"):
            raise Refused("It wants to hear from you first.")
        p["step"], p["state"], p["where"] = "asleep", "home", f"h{p['house']}"
        p["needs"]["rest"] = max(p["needs"]["rest"], SLEEP_REST)
        p["mood"] = mood_of(p["needs"])
        p["timers"] = [t for t in p["timers"] if t["kind"] != "walk"]     # it walks home to bed
    p["seen"] = play_date(now)
