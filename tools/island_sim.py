#!/usr/bin/env python3
"""The test player: it plays Smiski Island with no phone and no TV.

    tools/island_sim.py --gate          # 1,000 players, 180 days, every line of part 1 of gameloop/BAR.md
    tools/island_sim.py --print SEED    # one player's days as text (--kind, --picker)

Every rule comes from homectl/island.py. This file only plays and counts.
The numbers here are the bar's, never the game's: a number that moves how
the game plays belongs in island.py.

A player plays every calendar day its kind comes: the news and a pep talk
at 9:00 with a snack and a pat, then the answer and bed at 18:00. A day it
finds its Smiski hiding, it pats it and gives a day of care. It counts its
180 days by pep talks given (HOW.md, "One day").
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from homectl import island  # noqa: E402

LA = ZoneInfo("America/Los_Angeles")
FIRST = dt.date(2026, 10, 5)            # a Monday
DAYS = 180
KINDS = ("daily", "weekdays", "forgetful")
PICKERS = ("fits", "one", "random")
PLAYERS = 1000
CALENDAR_MAX = 400                      # a player still short of 180 pep talks by then is stuck
# The bar (gameloop/BAR.md part 1).
MONTH_STEPS = {28: 2, 56: 4, 84: 5, 112: 7, 140: 8, 180: 10}
NO_TEN_BEFORE = 150
RANDOM_RATES = {"great": (35, 55), "ok": (25, 45), "oops": (10, 25)}
FITS_BETTER = 10
OOPS_TRIPLES_MAX = 2
FRIDAY_FAILS_MAX = 2
ZERO_DAYS_MAX = 2
BACK_WITHIN = 2
AWAY_PIER, AWAY_HIDE, AWAY_FERRY = 1, 3, 7   # the bar's own days away, never the game's
SECONDS_MAX = 60
PAST_END = 60                           # days played past day 180 (T069)


# ------------------------------------------------------------ counting

def oops_triples(turns: list[str]) -> int:
    """How many times three Oops came in a row, never counting one Oops twice."""
    n = run = 0
    for t in turns:
        run = run + 1 if t == "oops" else 0
        if run == 3:
            n, run = n + 1, 0
    return n


def longest_run(flags: list[bool]) -> int:
    """The longest stretch of True in a row."""
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best


def rates(turns: list[str]) -> dict:
    """Great, OK and Oops in 100."""
    n = len(turns) or 1
    return {k: round(100 * turns.count(k) / n, 1) for k in ("great", "ok", "oops")}


def comes(kind: str, seed: int, n: int) -> bool:
    """Does a player of this kind open the game on calendar day n (0 is FIRST)?"""
    if kind == "weekdays":
        return (FIRST + dt.timedelta(days=n)).weekday() < 5
    if kind == "forgetful":
        month, at = divmod(n, 30)
        start = random.Random(f"{seed}:away:{month}").randint(5, 22)
        return not start <= at < start + 7
    return True


def valid(isl: dict) -> str | None:
    """A fault in the saved island's shape, or None. `play` checks once, at the end, that it is JSON."""
    for who, p in isl["players"].items():
        if not 1 <= p["day"] <= DAYS + 1 + 7:
            return f"{who}: day {p['day']}"
        if p["trust"] < 0:
            return f"{who}: trust {p['trust']}"
        if not 1 <= p["confidence"] <= len(island.STEPS):
            return f"{who}: confidence {p['confidence']}"
        if not -2 <= p["mood"] <= 2:
            return f"{who}: mood {p['mood']}"
        if any(not 0 <= v <= island.NEED_MAX for v in p["needs"].values()):
            return f"{who}: needs {p['needs']}"
        if p["step"] not in island.NOT_NOW:
            return f"{who}: step {p['step']}"
        if p["shells"] < 0:
            return f"{who}: {p['shells']} shells"
        if len(set(p["closet"])) != len(p["closet"]) or not set(p["wear"]) <= set(p["closet"]):
            return f"{who}: closet {p['closet']} wear {p['wear']}"
    return None


# ------------------------------------------------------------ one player

def at(n: int, hour: int) -> dt.datetime:
    d = FIRST + dt.timedelta(days=n)
    return dt.datetime(d.year, d.month, d.day, hour, tzinfo=LA)


def play(seed: int, kind: str, picker: str, others: int = 0) -> dict:
    """One player's whole game. Answers what the bar needs, as plain data.

    `others` more players share the island (M001): each one comes every day
    the first one comes, reads, gives the fitting pep talk, answers and
    sleeps, so the players meet.
    """
    r = random.Random(f"{seed}:player")
    own_tone = island.TONES[seed % len(island.TONES)]
    isl = island.new(seed)
    days, peps, error = [], 0, None

    def do(body: dict, now: dt.datetime) -> None:
        island.act_in_place(isl, "me", body, now)     # a refusal ends the game, so no copy is needed
        fault = valid(isl)
        if fault:
            raise AssertionError(fault)

    try:
        do({"action": "start", "name": "Pip", "house": 7}, at(0, 8))
        friends = [f"friend{i}" for i in range(1, others + 1)]
        for i, who in enumerate(friends):
            island.act_in_place(isl, who, {"action": "start", "name": "Fig " + "ABCDEFGH"[i], "house": 8 + i}, at(0, 8))
        n, missed = 0, 0
        while peps < DAYS or isl["players"]["me"]["day"] <= DAYS:
            if n >= CALENDAR_MAX:
                raise AssertionError(f"stuck: {peps} pep talks by calendar day {n}")
            if not comes(kind, seed, n):
                missed, n = missed + 1, n + 1
                continue
            island.catch_up(isl, at(n, 9))
            p = isl["players"]["me"]
            row = {"n": n, "missed": missed, "state": p["state"], "away": p["away"], "step": p["step"],
                   "trust": p["trust"], "conf": p["confidence"], "story": p["day"],
                   "needs": dict(p["needs"]), "news": (p.get("news") or {}).get("kind"),
                   "met": bool(island.meet_line(isl, "me"))}
            missed = 0
            if peps >= DAYS:                 # the morning after the feast: only look
                days.append(row)
                break
            if p["step"] == "coax":
                do({"action": "pat"}, at(n, 9))
                do({"action": "snack"}, at(n, 9))
                row["care"] = isl["players"]["me"]["step"] == "care"
            else:
                do({"action": "read"}, at(n, 9))
                tones = island.day_tones(isl, "me", p["day"])
                fits = island.plan_day(p["day"])["fits"]
                tone = (fits if picker == "fits" else own_tone if picker == "one" and own_tone in tones
                        else r.choice(tones))
                do({"action": "pep", "tone": tone}, at(n, 9))
                do({"action": "snack"}, at(n, 9))
                do({"action": "pat"}, at(n, 9))
                do({"action": "answer", "pick": r.choice(island.ANSWERS)}, at(n, 18))
                do({"action": "sleep"}, at(n, 18))
                for who in friends:
                    f = isl["players"][who]
                    if f["step"] == "coax":
                        island.act_in_place(isl, who, {"action": "pat"}, at(n, 9))
                        continue
                    island.act_in_place(isl, who, {"action": "read"}, at(n, 9))
                    island.act_in_place(isl, who, {"action": "pep", "tone": island.plan_day(f["day"])["fits"]}, at(n, 9))
                    island.act_in_place(isl, who, {"action": "answer", "pick": island.ANSWERS[0]}, at(n, 18))
                    island.act_in_place(isl, who, {"action": "sleep"}, at(n, 18))
                # The Closet: it rolls while it has the shells, and puts on what is new.
                while isl["players"]["me"]["shells"] >= island.ROLL_COST:
                    do({"action": "roll"}, at(n, 18))
                    last = isl["players"]["me"]["last"]
                    if last["new"]:
                        do({"action": "wear", "item": last["item"]}, at(n, 18))
                today = isl["players"]["me"]["today"]
                peps += 1
                row.update(pep=tone, fits=today["fits"], turn=today["turn"], friday=(row["story"] - 1) % 7 == 4)
            row["after"] = isl["players"]["me"]["state"]
            days.append(row)
            n += 1
        if json.loads(json.dumps(isl)) != isl:      # the saved island must stay plain JSON
            raise AssertionError("the island is not JSON")
    except (island.Refused, AssertionError, KeyError, TypeError, ValueError) as e:
        error = f"{type(e).__name__}: {e}"
    me = isl["players"].get("me") or {}
    return {"seed": seed, "kind": kind, "picker": picker, "peps": peps, "error": error, "days": days,
            "rolls": me.get("rolls", 0), "found": len(me.get("closet", [])),
            "met": sum(1 for d in days if d.get("met"))}


def away_probe(most: int = AWAY_FERRY + 2) -> list[str]:
    """Play day 1, stay away 1 to `most` days, come back: each place it waits, wrong ones listed.

    The 1,000 players only ever miss 1, 2 or 7 days, so a Smiski that hid
    after 4 or sailed after 5 would pass them. This tries every length.
    """
    bad = []
    for k in range(1, most + 1):
        isl = island.new(k)
        island.act_in_place(isl, "me", {"action": "start", "name": "Pip", "house": 7}, at(0, 8))
        island.catch_up(isl, at(0, 9))
        island.act_in_place(isl, "me", {"action": "read"}, at(0, 9))
        tone = island.plan_day(1)["fits"]
        island.act_in_place(isl, "me", {"action": "pep", "tone": tone}, at(0, 9))
        island.act_in_place(isl, "me", {"action": "answer", "pick": island.ANSWERS[0]}, at(0, 18))
        island.act_in_place(isl, "me", {"action": "sleep"}, at(0, 18))
        island.catch_up(isl, at(k + 1, 9))
        p = isl["players"]["me"]
        want = "ferry" if k >= AWAY_FERRY else "hide" if k >= AWAY_HIDE else "pier"
        if p["state"] != want or p["trust"] < 0:
            bad.append(f"probe: {k} away is {p['state']} with trust {p['trust']}, not {want}")
        if (p["step"] == "coax") != (k >= AWAY_HIDE):
            bad.append(f"probe: {k} away starts at {p['step']}")
    return bad


def past_end_probe(extra: int = PAST_END, seed: int = 7) -> list[str]:
    """Play every day to 180 and `extra` days past it, reading every card: errors and empty lines listed.

    The 1,000 players stop at the feast. This one goes on, as a player does,
    and each day past the end must have news, a moment, three pep talks, how
    it went, an evening and three answers, every one a line with words.
    """
    isl, bad = island.new(seed), []
    try:
        island.act_in_place(isl, "me", {"action": "start", "name": "Pip", "house": 7}, at(0, 8))
        for n in range(DAYS + extra):
            cards = []
            v = island.view(isl, "me", at(n, 9))
            cards.append(v["card"].get("text"))
            island.act_in_place(isl, "me", {"action": "read"}, at(n, 9))
            v = island.view(isl, "me", at(n, 9))
            cards += [v["card"].get("text")] + [c["text"] for c in v["picks"]]
            tone = island.plan_day(v["day"])["fits"]
            island.act_in_place(isl, "me", {"action": "pep", "tone": tone}, at(n, 9))
            cards.append(island.view(isl, "me", at(n, 12))["card"].get("text"))
            v = island.view(isl, "me", at(n, 18))
            cards += [v["card"].get("text")] + [c["text"] for c in v["picks"]]
            island.act_in_place(isl, "me", {"action": "answer", "pick": island.ANSWERS[n % 3]}, at(n, 18))
            island.act_in_place(isl, "me", {"action": "sleep"}, at(n, 18))
            if v["day"] > DAYS and (len(cards) != 10 or not all(isinstance(c, str) and c.strip() for c in cards)):
                bad.append(f"day {v['day']} has an empty line")
        island.catch_up(isl, at(DAYS + extra, 9))
        if isl["players"]["me"]["day"] != DAYS + extra + 1:
            bad.append(f"after {DAYS + extra} days it is on day {isl['players']['me']['day']}")
    except (island.Refused, KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
        bad.append(f"past the end: {type(e).__name__}: {e}")
    return bad


def player(i: int) -> tuple[int, str, str]:
    return 1000 + i, KINDS[i % 3], PICKERS[(i // 3) % 3]


def _play_i(i: int) -> dict:
    return play(*player(i))


def play_all(count: int = PLAYERS, workers: int = os.cpu_count() or 8) -> list[dict]:
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_play_i, range(count), chunksize=8))


def digest(games: list[dict]) -> str:
    return hashlib.sha256(json.dumps(games, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------ the bar

def judge(games: list[dict]) -> list[tuple[str, bool, str]]:
    """One line per line of the bar: (name, passed, what was seen)."""
    out = []
    played = lambda g: [d for d in g["days"] if "turn" in d]   # noqa: E731

    errors = [g for g in games if g["error"]]
    short = [g for g in games if not g["error"] and [d["story"] for d in played(g)] != list(range(1, DAYS + 1))]
    out.append(("Nobody is stuck", not errors and not short,
                f"{len(errors)} errors, {len(short)} off the story"
                + (f"; first: seed {errors[0]['seed']} {errors[0]['error']}" if errors else "")))
    if errors:
        games = [g for g in games if not g["error"]]

    bad = []
    for g in games:
        steps = {d["story"] - 1: d["conf"] for d in g["days"]}
        if g["kind"] == "daily" and g["picker"] == "fits":
            for day, want in MONTH_STEPS.items():
                got = steps.get(day)
                slack = 0 if day == DAYS else 1
                if got is None or abs(got - want) > slack:
                    bad.append(f"seed {g['seed']} day {day}: {got}, not {want}")
        if steps.get(DAYS) != 10:
            bad.append(f"seed {g['seed']}: step {steps.get(DAYS)} after the feast")
        early = [d for d in g["days"] if d["conf"] == 10 and d["story"] - 1 < NO_TEN_BEFORE]
        if early:
            bad.append(f"seed {g['seed']}: step 10 on day {early[0]['story'] - 1}")
    out.append(("Confidence grows at the story's pace", not bad, f"{len(bad)} off" + (f"; {bad[0]}" if bad else "")))

    rand = [d["turn"] for g in games if g["picker"] == "random" for d in played(g)]
    fit = [d["turn"] for g in games if g["picker"] == "fits" for d in played(g)]
    rr, fr = rates(rand), rates(fit)
    out.append(("A moment is a real question",
                all(lo <= rr[k] <= hi for k, (lo, hi) in RANDOM_RATES.items()), f"at random {rr}"))
    out.append(("The pep talk matters", fr["great"] - rr["great"] >= FITS_BETTER,
                f"Great {fr['great']} fitting, {rr['great']} at random"))

    worst_oops = max((oops_triples([d["turn"] for d in played(g)]) for g in games), default=0)
    worst_friday = max((longest_run([d["turn"] == "oops" for d in played(g) if d["friday"]]) for g in games), default=0)
    out.append(("It is not a grind", worst_oops <= OOPS_TRIPLES_MAX and worst_friday <= FRIDAY_FAILS_MAX,
                f"most three-Oops runs {worst_oops}, most Friday Oops in a row {worst_friday}"))

    worst_zero = max((longest_run([d["needs"][need] == 0 for d in g["days"]])
                      for g in games if g["kind"] == "daily" for need in island.NEED_FALL), default=0)
    out.append(("Needs look after themselves", worst_zero <= ZERO_DAYS_MAX, f"longest days at zero {worst_zero}"))

    bad = []
    for g in games:
        days = g["days"]
        for i, d in enumerate(days):
            k = d["missed"]
            if d["trust"] < 0:
                bad.append(f"seed {g['seed']}: trust {d['trust']}")
            if not k or i == 0:
                continue
            want = ("ferry" if k >= AWAY_FERRY else "hide" if k >= AWAY_HIDE else "pier")
            if d["state"] != want:
                bad.append(f"seed {g['seed']} cal {d['n']}: {k} away is {d['state']}, not {want}")
            if d.get("after") == "ferry":
                bad.append(f"seed {g['seed']} cal {d['n']}: still on the ferry")
            if k >= AWAY_HIDE and not d.get("care"):
                bad.append(f"seed {g['seed']} cal {d['n']}: no day of care after {k} away")
            nxt = days[i:i + BACK_WITHIN]
            if d["story"] <= DAYS and not any("turn" in x for x in nxt):
                bad.append(f"seed {g['seed']} cal {d['n']}: no story within {BACK_WITHIN} days")
    bad += away_probe()
    out.append(("A missed day costs what the plan says", not bad, f"{len(bad)} off" + (f"; {bad[0]}" if bad else "")))

    bad = past_end_probe()
    out.append(("It goes on after day 180", not bad, f"{PAST_END} days past the end, {len(bad)} off"
                + (f"; {bad[0]}" if bad else "")))

    # Shells: a Daily player rolls one to four times a day (a thing it has
    # pays some shells back, so late rolls cost less), and at the feast has
    # found most of the things but not every one.
    daily = [g for g in games if g["kind"] == "daily"]
    a_day = [g.get("rolls", 0) / max(1, g["peps"]) for g in daily]
    found = sorted(g.get("found", 0) for g in daily)
    of = len(island.items()["items"])
    low, high, mid = min(a_day, default=0), max(a_day, default=0), found[len(found) // 2] if found else 0
    all_of_it = sum(1 for n in found if n == of)
    out.append(("Shells make sense", bool(daily) and low >= 1 and high <= 4 and of * 0.6 <= mid < of
                and all_of_it * 4 <= len(found),
                f"{low:.2f} to {high:.2f} rolls a day; a Daily player finds {found[0] if found else 0} to "
                f"{found[-1] if found else 0} of {of} things (middle {mid}); {all_of_it} of {len(found)} found every one"))
    return out


def gate() -> int:
    t0 = time.monotonic()
    games = play_all()
    first = digest(games)
    seconds = time.monotonic() - t0
    second = digest(play_all())
    lines = judge(games)
    lines.insert(1, ("The same seed gives the same game", first == second, first[:16]))
    lines.append(("It is fast", seconds < SECONDS_MAX, f"{PLAYERS} players in {seconds:.1f} s"))
    for name, ok, seen in lines:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {seen}")
    failed = [name for name, ok, _ in lines if not ok]
    print("all clear" if not failed else f"{len(failed)} failed")
    return 1 if failed else 0


def show(seed: int, kind: str, picker: str) -> None:
    g = play(seed, kind, picker)
    print(f"seed {seed}, {kind}, picks {picker}")
    for d in g["days"]:
        date = FIRST + dt.timedelta(days=d["n"])
        head = f"{date:%a %b %d}  story {d['story']:>3}  step {d['conf']:>2}  trust {d['trust']:>3}"
        if d["missed"]:
            head += f"  back after {d['missed']} away, it was at the {d['state']}"
        if d.get("care"):
            print(f"{head}  a day of care")
        elif "turn" in d:
            print(f"{head}  news {d['news']}, pep {d['pep']}{' (fits)' if d['fits'] else ''}: {d['turn']}")
        else:
            print(f"{head}  after the feast")
    if g["error"]:
        print(f"stopped: {g['error']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--print", dest="seed", type=int)
    ap.add_argument("--kind", choices=KINDS, default="daily")
    ap.add_argument("--picker", choices=PICKERS, default="fits")
    args = ap.parse_args(argv)
    if args.gate:
        return gate()
    if args.seed is not None:
        show(args.seed, args.kind, args.picker)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
