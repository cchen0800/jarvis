"""The words of Smiski Island: load the story's files, and check them.

The story lives in `design/village/story/` (HOW.md, "The story files"):
`cast.json` (who), `places.json` (where), `plan.json` (the plan of all 180
days, from T004) and `week01.json` to `week26.json` (the words). The rules
in `homectl/island.py` read the words through `load()`. The story check
(`tools/island_story_check.py`, part 2 of `gameloop/BAR.md`) runs `check()`.

The rules of a good line, each one a thing that is easy to get wrong:

- **A day is whole.** News, a moment, three pep talks (the fitting tone among
  them), a turn and an evening line for great, ok and oops, three answers.
- **A week has its shape.** Monday a wish, three small moments, Friday the
  big moment, a weekend. Its name is the name in `design/GAME.md`.
- **Names and places are real.** A capital letter in the middle of a sentence
  is a name, so it must be one of the cast. Nobody shows up before the week
  they arrive, and no place is used before it opens.
- **Short and plain.** News 90 letters, a pep talk 60, any other line 120.
  Two sentences a line, 14 words a sentence. No em dash, no hard word.
- **Nothing repeats.** No line twice in the story, and no day starts with
  the same words as the day before.

`check()` never stops at the first fault. It returns every fault it finds, as
plain lines a session can act on.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORY = ROOT / "design" / "village" / "story"
GAME_MD = ROOT / "design" / "GAME.md"
PLAN_JS = ROOT / "design" / "village" / "plan.js"

WEEKS = 26
LAST_DAY = 180
TONES = ("brave", "kind", "curious", "silly")
TURNS = ("great", "ok", "oops")
ANSWERS = ("comfort", "teach", "laugh")
# The kind of day at each place in a week: 0 is Monday, 6 is Sunday.
SHAPE = ("wish", "small", "small", "small", "big", "weekend", "weekend")
FEAST_WEEKS = (4, 8, 12, 16, 20, 26)   # a month's last week: its weekend is a feast
# What the far hill (the giant TJ out at sea) does on a day the words name it.
# A day with no `hill` is still. HOW.md, "Changed by Chris", TJ in two sizes.
HILL = ("gone", "ear", "eye", "tail", "head")
HILL_GONE_WEEK = 24                    # gone from the sea only while the small TJ is lost
HILL_HEAD_DAY = 180                    # it lifts its head on the last day only
DAY_KEYS = ("day", "kind", "with", "at", "fits", "news", "moment", "pep", "turn", "evening", "answers")

NEWS_MAX = 90
PEP_MAX = 60
LINE_MAX = 120
SENTENCES_MAX = 2
WORDS_MAX = 14
# The news talks about the island, and you are the mentor, not the Smiski:
# a news line names the Smiski's things with {name}, never with "your".
NEWS_YOUR = re.compile(r"\byours?\b", re.I)
# A great evening adds a new thing to the great turn, and does not tell it
# again: the two lines share less than half their words (ECHO_MAX), counted
# as the words both have over the words either has, with the small words out.
ECHO_SMALL = frozenset("the a and i it me my to of was is he she at on in his her with said says "
                       "name then so too".split())
ECHO_MAX = 0.5
START_WORDS = 2                        # a day may not start with the same 2 words as the day before

# From the bible's "Words and habits to stay away from". "roll" is left out:
# Mochi's roll of bread is in week 3.
HARD_WORDS = frozenset("""
    anxiety trauma self-esteem boundaries journey growth healing
    level score stat stats xp quest confidence trust hearts
    suddenly delighted embark vibrant nestled whimsical realm wondrous glimmer cherish
""".split())
HARD_PHRASES = ("believe in yourself", "never give up", "the real treasure", "you learned that", "it is okay to")
BAD_STARTS = ("oh,", "well,")
# No real money: shells are the only money.
MONEY = re.compile(r"[$€£¥]|\b(dollars?|cents?|euros?|yen|bucks|credit card|cash)\b", re.I)
# No real brands or real places, in any case: a capital one is already no
# name in the cast, and this catches "nike" and "disneyland" too.
BRANDS = re.compile(r"\b(nike|adidas|lego|disney|disneyland|disneyworld|mcdonald'?s|starbucks|"
                    r"coca-cola|coke|pepsi|walmart|amazon|google|iphone|ipad|netflix|youtube|"
                    r"tiktok|instagram|nintendo|playstation|xbox|pokemon|barbie|ikea|"
                    r"hollywood|paris|london|tokyo|new york|california|america|japan)\b", re.I)
# Words that may carry a capital in the middle of a sentence and are no name.
NOT_NAMES = frozenset({"I", "I'm", "I'll", "I've", "I'd", "OK", "Smiski", "Smiskis",
                       "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"})
SLOT = re.compile(r"\{(\w*)\}")
EM_DASH = "—"
OTHER_DASHES = ("–", "--")           # an en dash or two hyphens is the same pause
# A capital word that starts a sentence is a name unless the word list holds
# it. The list lacks these sounds. With no list on the machine, no start is checked.
WORDS_FILE = Path("/usr/share/dict/words")
SOUNDS = frozenset("""
    ok okay oops hmm ooh aww yay psst shh uh um yum boop goodnight eek oof whoa
    hooray yikes huh mm phew bye ta-da
""".split())


def week_days(week: int) -> list[int]:
    """The story days of a week: seven, but five in week 26."""
    first = (week - 1) * 7 + 1
    return [d for d in range(first, first + 7) if d <= LAST_DAY]


def expected_kinds(week: int, place: int) -> tuple[str, ...]:
    """The kinds a day may have at its place in its week."""
    if week == WEEKS and place == 4:
        return ("big", "feast")
    if week in FEAST_WEEKS and place >= 5:
        return ("weekend", "feast")
    return (SHAPE[place],)


# ------------------------------------------------------------ loading

def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def game_week_names(game_md: Path = GAME_MD) -> dict[int, str]:
    """The week names from GAME.md: `1. *The box on the beach.* ...`."""
    text = game_md.read_text(encoding="utf-8")
    start = text.index("## The story")
    end = text.find("\n## ", start + 1)
    names = {}
    for m in re.finditer(r"^(\d+)\.\s+\*([^*]+?)\.?\*", text[start:end if end > 0 else None], re.M):
        names[int(m.group(1))] = m.group(2).strip()
    return names


def island_nodes(plan_js: Path = PLAN_JS) -> set[str]:
    """The node ids of `NODES` in plan.js, read with node."""
    code = (f"import * as P from {json.dumps(plan_js.as_uri())}; "
            "console.log(JSON.stringify(Object.keys(P.NODES)))")
    out = subprocess.run(["node", "--input-type=module", "-e", code],
                         capture_output=True, text=True, timeout=60, check=True)
    return set(json.loads(out.stdout))


def week_files(story: Path = STORY) -> dict[int, Path]:
    found = {}
    for p in sorted(story.glob("week*.json")):
        m = re.fullmatch(r"week(\d\d)\.json", p.name)
        if m:
            found[int(m.group(1))] = p
    return found


def load(story: Path = STORY) -> dict:
    """Everything the rules need: cast, places, plan (or None), and the written weeks."""
    plan_file, things_file = story / "plan.json", story / "things.json"
    return {
        "cast": _read(story / "cast.json"),
        "places": _read(story / "places.json"),
        "plan": _read(plan_file) if plan_file.exists() else None,
        "things": _read(things_file) if things_file.exists() else {},
        "free": _read(story / "free.json") if (story / "free.json").exists() else {"days": [], "seasons": {}},
        "weeks": {n: _read(p) for n, p in week_files(story).items()},
    }


def day_words(story: dict, day: int) -> dict | None:
    """The words of one story day, or None when its week is not written."""
    week = story["weeks"].get((day - 1) // 7 + 1)
    for d in (week or {}).get("days", []):
        if d.get("day") == day:
            return d
    return None


# ------------------------------------------------------------ one line

def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])['\"]?\s+", text.strip())
    return [p for p in parts if p.strip()]


def _words(sentence: str) -> list[str]:
    return [w for w in sentence.split() if re.search(r"\w", w)]


def line_faults(text, limit: int) -> list[str]:
    """What is wrong with one line, on its own."""
    if not isinstance(text, str) or not text.strip():
        return ["is empty"]
    out = []
    if len(text) > limit:
        out.append(f"is {len(text)} letters, more than {limit}")
    if EM_DASH in text:
        out.append("has an em dash")
    if any(d in text for d in OTHER_DASHES):
        out.append("has a dash (– or --)")
    sentences = _sentences(text)
    if len(sentences) > SENTENCES_MAX:
        out.append(f"has {len(sentences)} sentences, more than {SENTENCES_MAX}")
    for s in sentences:
        n = len(_words(s))
        if n > WORDS_MAX:
            out.append(f"has a sentence of {n} words, more than {WORDS_MAX}")
    low = text.lower()
    for w in re.findall(r"[a-z][a-z'-]*", low):
        if w in HARD_WORDS:
            out.append(f"has the hard word '{w}'")
    for p in HARD_PHRASES:
        if p in low:
            out.append(f"says '{p}'")
    if low.lstrip().startswith(BAD_STARTS):
        out.append("starts with 'Oh,' or 'Well,'")
    if MONEY.search(text):
        out.append("names real money (shells are the only money)")
    for b in sorted({m.lower() for m in BRANDS.findall(text)}):
        out.append(f"names the real brand or place '{b}'")
    for slot in SLOT.findall(text):
        if slot != "name":
            out.append(f"has the slot {{{slot}}}; only {{name}} is filled in")
    return out


def _names_in(text: str) -> list[str]:
    """Words with a capital letter in the middle of a sentence."""
    found = []
    for s in _sentences(SLOT.sub("it", text)):
        for w in s.split()[1:]:
            if w[0] in "'\"":           # the first word of a quote
                continue
            core = re.sub(r"^[^\w]+|[^\w']+$", "", w)
            core = re.sub(r"'s$", "", core)
            if core[:1].isupper():
                found.append(core)
    return found


_ENGLISH: frozenset | None = None


def _english() -> frozenset:
    global _ENGLISH
    if _ENGLISH is None:
        try:
            _ENGLISH = frozenset(w for w in WORDS_FILE.read_text().split() if w.islower())
        except OSError:
            _ENGLISH = frozenset()
    return _ENGLISH


def _is_word(word: str) -> bool:
    """A word in the list, a sound, or a word with a common ending added."""
    low = word.lower()
    if low in SOUNDS or not _english():
        return True
    if "-" in low:
        return all(_is_word(part) for part in low.split("-") if part)
    stems = set()
    for base in (low, low.replace("our", "or")):  # the list spells "neighbor", the story "neighbour"
        stems.add(base)
        for end, put in (("ies", "y"), ("es", ""), ("s", ""), ("ed", ""), ("ed", "e"),
                         ("ing", ""), ("ing", "e"), ("ly", "")):
            if base.endswith(end):
                stems.add(base[:-len(end)] + put)
    return bool(stems & _english())


def _starts_in(text: str) -> list[str]:
    """Capital words that start a sentence or a quote and are no word: names, it seems."""
    found = []
    for s in _sentences(SLOT.sub("it", text)):
        words = s.split()
        for i, w in enumerate(words):
            if i and w[0] not in "'\"“":
                continue
            core = re.sub(r"^[^\w]+|[^\w'-]+$", "", w)
            core = re.sub(r"'s$", "", core)
            if core[:1].isupper() and "'" not in core and not _is_word(core):
                found.append(core)
    return found


def echo(turn, evening) -> float:
    """How much of a great evening tells its turn again: 0 is all new, 1 is the same words."""
    def words(t):
        return {w for w in re.findall(r"[a-z']+", t.lower()) if w not in ECHO_SMALL}
    if not isinstance(turn, str) or not isinstance(evening, str):
        return 0.0
    a, b = words(turn), words(evening)
    return len(a & b) / len(a | b) if a | b else 0.0


# ------------------------------------------------------------ the check

def _day_lines(day: dict) -> list[tuple[str, str, int]]:
    """Every line of a day as (where, text, limit)."""
    lines = [("news", day.get("news"), NEWS_MAX), ("moment", day.get("moment"), LINE_MAX)]
    for group, limit in (("pep", PEP_MAX), ("turn", LINE_MAX), ("evening", LINE_MAX), ("answers", LINE_MAX)):
        for key, text in (day.get(group) or {}).items():
            lines.append((f"{group}.{key}", text, limit))
    return lines


def _plan_faults(plan: dict, plan_weeks: dict, cast: dict, places: dict) -> list[str]:
    """The plan of all 180 days: every day once, in its week, with real people and places."""
    out = []
    if sorted(plan_weeks) != list(range(1, WEEKS + 1)):
        out.append(f"the plan has weeks {sorted(plan_weeks)}, wants 1 to {WEEKS}")
    days = plan.get("days", [])
    if len(days) != LAST_DAY:
        out.append(f"the plan has {len(days)} days, wants {LAST_DAY}")
    if sorted(d.get("day", 0) for d in days) != list(range(1, len(days) + 1)):
        out.append("the plan's days are not 1, 2, 3 and on, each once")
    for d in days:
        dn = d.get("day")
        if not isinstance(dn, int) or not 1 <= dn <= LAST_DAY:
            out.append(f"plan day {dn}: not a story day")
            continue
        wn, place, at = (dn - 1) // 7 + 1, (dn - 1) % 7, f"plan day {dn}"
        if d.get("week") != wn:
            out.append(f"{at}: week {d.get('week')}, wants {wn}")
        if d.get("kind") not in expected_kinds(wn, place):
            out.append(f"{at}: kind '{d.get('kind')}', wants {' or '.join(expected_kinds(wn, place))}")
        who, where = d.get("with"), d.get("at")
        if who not in cast:
            out.append(f"{at}: '{who}' is not in the cast")
        elif cast[who].get("arrives", 1) > wn:
            out.append(f"{at}: {who} arrives in week {cast[who]['arrives']}")
        if where not in places:
            out.append(f"{at}: '{where}' is not a place")
        elif places[where].get("opens", 1) > wn:
            out.append(f"{at}: {where} opens in week {places[where]['opens']}")
        if d.get("fits") not in TONES:
            out.append(f"{at}: fits '{d.get('fits')}' is not a tone")
        if not isinstance(d.get("level"), int):
            out.append(f"{at}: level '{d.get('level')}' is not a whole number")
        hill = d.get("hill")
        if hill is None:
            pass
        elif hill not in HILL:
            out.append(f"{at}: hill '{hill}' is not one of {', '.join(HILL)}")
        elif hill == "head" and dn != HILL_HEAD_DAY:
            out.append(f"{at}: hill 'head' is day {HILL_HEAD_DAY}'s alone")
        elif hill == "gone" and wn != HILL_GONE_WEEK:
            out.append(f"{at}: hill 'gone' is for week {HILL_GONE_WEEK} only")
    return out


def check(story_dir: Path = STORY, game_md: Path = GAME_MD, nodes: set[str] | None = None) -> dict:
    """Check the whole story. Answers {"faults": [...], "weeks": [...], "days": n}."""
    faults: list[str] = []
    try:
        story = load(story_dir)
    except (OSError, ValueError) as e:
        return {"faults": [f"the story's files do not load: {e}"], "weeks": [], "days": 0}
    cast, places, plan = story["cast"], story["places"], story["plan"]
    names = game_week_names(game_md)
    if len(names) != WEEKS:
        faults.append(f"GAME.md names {len(names)} weeks, wants {WEEKS}")
    if nodes is None:
        nodes = island_nodes()

    # The cast and the places, written or not.
    name_words = {"Captain", "Sir", "Mayor", "Old"}
    arrives = {}
    for cid, c in cast.items():
        for w in c["name"].split():
            name_words.add(w)
        short = c["name"].split()[-1]
        arrives[short] = c.get("arrives", 1)
        if c.get("home") not in places:
            faults.append(f"cast {cid}: home '{c.get('home')}' is not a place")
    # Things the story names (a seed, a star, a turnip), each from the week it is first named.
    thing_words: dict[str, int] = {}
    for thing, wk in story["things"].items():
        if not isinstance(wk, int) or not 1 <= wk <= WEEKS:
            faults.append(f"thing {thing}: week {wk}, wants 1 to {WEEKS}")
            continue
        for w in thing.split():
            thing_words[w] = min(wk, thing_words.get(w, wk))
    for pid, p in places.items():
        node = p.get("node")
        if node != "house" and node not in nodes:
            faults.append(f"place {pid}: node '{node}' is not in NODES of plan.js")

    plan_days = {d["day"]: d for d in (plan or {}).get("days", [])}
    plan_weeks = {w["week"]: w for w in (plan or {}).get("weeks", [])}
    for wn, w in plan_weeks.items():
        if names.get(wn) and w.get("name") != names[wn]:
            faults.append(f"plan week {wn}: name '{w.get('name')}' is not '{names[wn]}' as in GAME.md")
        if wn != WEEKS and not w.get("event"):
            faults.append(f"plan week {wn}: no town event for the weekend")
    if plan is not None:
        faults += _plan_faults(plan, plan_weeks, cast, places)

    seen: dict[str, str] = {}
    last_start: tuple[int, str] | None = None
    count = 0
    for wn in sorted(story["weeks"]):
        week = story["weeks"][wn]
        at_w = f"week {wn:02d}"
        if not 1 <= wn <= WEEKS:
            faults.append(f"{at_w}: there are only {WEEKS} weeks")
            continue
        if week.get("week") != wn:
            faults.append(f"{at_w}: says it is week {week.get('week')}")
        if week.get("name") != names.get(wn):
            faults.append(f"{at_w}: name '{week.get('name')}' is not '{names.get(wn)}' as in GAME.md")
        if plan is None:
            faults.append(f"{at_w}: there is no plan.json to hold the words to")
        days = {d.get("day"): d for d in week.get("days", [])}
        if sorted(k for k in days if isinstance(k, int)) != week_days(wn) or len(days) != len(week.get("days", [])):
            faults.append(f"{at_w}: has days {sorted(days, key=str)}, wants {week_days(wn)}")
        for dn in week_days(wn):
            day = days.get(dn)
            if day is None:
                continue
            count += 1
            at = f"{at_w} day {dn}"
            place = (dn - 1) % 7
            for k in DAY_KEYS:
                if k not in day:
                    faults.append(f"{at}: no '{k}'")
            for k in day:
                if k not in DAY_KEYS:
                    faults.append(f"{at}: '{k}' is not part of a day")
            if day.get("kind") not in expected_kinds(wn, place):
                faults.append(f"{at}: kind '{day.get('kind')}', wants {' or '.join(expected_kinds(wn, place))}")
            # who and where
            who = day.get("with")
            if who not in cast:
                faults.append(f"{at}: '{who}' is not in the cast")
            elif cast[who].get("arrives", 1) > wn:
                faults.append(f"{at}: {who} arrives in week {cast[who]['arrives']}")
            where = day.get("at")
            if where not in places:
                faults.append(f"{at}: '{where}' is not a place")
            elif places[where].get("opens", 1) > wn:
                faults.append(f"{at}: {where} opens in week {places[where]['opens']}")
            # the words match the plan
            pd = plan_days.get(dn)
            if plan is not None and pd is None:
                faults.append(f"{at}: the plan has no day {dn}")
            elif pd is not None:
                for k in ("kind", "with", "at", "fits"):
                    if day.get(k) != pd.get(k):
                        faults.append(f"{at}: {k} is '{day.get(k)}', the plan says '{pd.get(k)}'")
            # the parts of a day
            pep = day.get("pep") or {}
            if len(pep) != 3 or not set(pep) <= set(TONES):
                faults.append(f"{at}: pep wants three of {', '.join(TONES)}, has {sorted(pep)}")
            if day.get("fits") not in TONES:
                faults.append(f"{at}: fits '{day.get('fits')}' is not a tone")
            elif day["fits"] not in pep:
                faults.append(f"{at}: no pep talk in the tone that fits ({day['fits']})")
            for group, keys in (("turn", TURNS), ("evening", TURNS), ("answers", ANSWERS)):
                if sorted(day.get(group) or {}) != sorted(keys):
                    faults.append(f"{at}: {group} wants {', '.join(keys)}, has {sorted(day.get(group) or {})}")
            share = echo((day.get("turn") or {}).get("great"), (day.get("evening") or {}).get("great"))
            if share >= ECHO_MAX:
                faults.append(f"{at} evening.great: tells the great turn again "
                              f"({round(share * 100)}% of the words), say a new thing")
            # each line
            for where_in, text, limit in _day_lines(day):
                for f in line_faults(text, limit):
                    faults.append(f"{at} {where_in}: {f}")
                if not isinstance(text, str):
                    continue
                if where_in == "news" and NEWS_YOUR.search(text):
                    faults.append(f"{at} news: says 'your', use {{name}} for the Smiski's things")
                for nm in _names_in(text) + _starts_in(text):
                    if nm in thing_words and nm not in name_words:
                        if thing_words[nm] > wn:
                            faults.append(f"{at} {where_in}: {nm} is first named in week {thing_words[nm]}")
                    elif nm not in name_words and nm not in NOT_NAMES:
                        faults.append(f"{at} {where_in}: '{nm}' is not a name in the cast")
                for short, wk in arrives.items():
                    if wk > wn and re.search(rf"\b{re.escape(short)}\b", text):
                        faults.append(f"{at} {where_in}: names {short}, who arrives in week {wk}")
                key = re.sub(r"\s+", " ", text.strip().lower())
                if key in seen:
                    faults.append(f"{at} {where_in}: the same line is at {seen[key]}")
                else:
                    seen[key] = f"{at} {where_in}"
            news = day.get("news")
            if isinstance(news, str):
                start = " ".join(w.strip(".,!?").lower() for w in news.split()[:START_WORDS])
                if last_start and last_start[0] == dn - 1 and last_start[1] == start:
                    faults.append(f"{at} news: starts with '{start}', as day {dn - 1} does")
                last_start = (dn, start)

    # The free days after day 180 (free.json): the same rules for every line,
    # every name from the cast, and no line that the story has already.
    free = story.get("free") or {}
    for i, day in enumerate(free.get("days") or []):
        at = f"free day {i + 1}"
        if day.get("with") not in cast:
            faults.append(f"{at}: '{day.get('with')}' is not in the cast")
        if day.get("at") not in places:
            faults.append(f"{at}: '{day.get('at')}' is not a place")
        pep = day.get("pep") or {}
        if len(pep) != 3 or not set(pep) <= set(TONES) or day.get("fits") not in pep:
            faults.append(f"{at}: pep wants three tones with the one that fits, has {sorted(pep)}")
        for group, keys in (("turn", TURNS), ("evening", TURNS), ("answers", ANSWERS)):
            if sorted(day.get(group) or {}) != sorted(keys):
                faults.append(f"{at}: {group} wants {', '.join(keys)}, has {sorted(day.get(group) or {})}")
        lines = _day_lines(day)
        if i == 0:
            lines += [(f"season.{k}", t, NEWS_MAX) for k, t in (free.get("seasons") or {}).items()]
        for where_in, text, limit in lines:
            if where_in == "news" and text is None:
                continue                    # a free day's news is the season's, once a week
            for f in line_faults(text, limit):
                faults.append(f"{at} {where_in}: {f}")
            if not isinstance(text, str):
                continue
            if (where_in == "news" or where_in.startswith("season.")) and NEWS_YOUR.search(text):
                faults.append(f"{at} {where_in}: says 'your', use {{name}} for the Smiski's things")
            for nm in _names_in(text) + _starts_in(text):
                if nm not in name_words and nm not in NOT_NAMES and nm not in thing_words:
                    faults.append(f"{at} {where_in}: '{nm}' is not a name in the cast")
            key = re.sub(r"\s+", " ", text.strip().lower())
            if key in seen:
                faults.append(f"{at} {where_in}: the same line is at {seen[key]}")
            else:
                seen[key] = f"{at} {where_in}"
    return {"faults": faults, "weeks": sorted(story["weeks"]), "days": count}
