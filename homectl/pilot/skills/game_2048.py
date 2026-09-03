"""2048, played by hand and not by model.

The proof that the hands work, and also where a model per move would be
wrong: four moves a second is the goal, and a model turn is four seconds.
So the board is read from the page's own structure, a small expectimax
picks the move in a few milliseconds, a real arrow key is pressed, and the
model is never asked. The pilot starts it, the bar shows the score, and
Chris can say stop.

The board is the room's own copy of the game (web/2048.html), which draws
every tile as an element with its value and place in its class the way
Gabriele Cirulli's original did. The original site now redirects to
play2048.co, which draws the board in a canvas under an advert. Reading a
canvas would mean reading a photograph, and a photograph per move is a
model per move by another name.
"""
from __future__ import annotations

import random
import re
import time

from .. import act, job as jobs

from .. import room

NAME = "2048"
# The room's own copy of the game (web/2048.html): the original's markup,
# served by homectl, because the original site now redirects to a canvas.
HOME = room.BASE + "/2048-page"
PROMPT = ""            # the model is not consulted for this one

KEYS = {"left": "ArrowLeft", "right": "ArrowRight", "up": "ArrowUp", "down": "ArrowDown"}
_TILE = re.compile(r"tile-(\d+)\b.*?tile-position-(\d)-(\d)")


# ---- the board ---------------------------------------------------------------

def board_from_dom(found: list[dict]) -> list[list[int]]:
    """A 4x4 grid (rows top to bottom) from the tile elements. A merge
    leaves two elements on one square for a frame; the bigger one wins,
    which is what the square will hold once the animation ends."""
    g = [[0] * 4 for _ in range(4)]
    for e in found:
        cls = e.get("cls") or ""
        m = _TILE.search(cls)
        if not m:
            continue
        v, x, y = int(m.group(1)), int(m.group(2)) - 1, int(m.group(3)) - 1
        if 0 <= x < 4 and 0 <= y < 4:
            g[y][x] = max(g[y][x], v)
    return g


def read_board() -> tuple[list[list[int]] | None, int, str]:
    """(grid, score, state). state is playing, over or won."""
    d = act.room.post("/stage/dom", {"selector": ".tile-container .tile, .game-message, .score-container"})
    if not d.get("ok"):
        return None, 0, d.get("why", "no board")
    found = d.get("found") or []
    tiles = [e for e in found if "tile-position" in (e.get("cls") or "")]
    state = "playing"
    score = 0
    for e in found:
        cls = e.get("cls") or ""
        if "game-message" in cls and "game-over" in cls:
            state = "over"
        elif "game-message" in cls and "game-won" in cls:
            state = "won"
        elif "score-container" in cls:
            m = re.match(r"\s*(\d+)", e.get("text") or "")
            if m:
                score = int(m.group(1))
    return board_from_dom(tiles), score, state


# ---- the moves ---------------------------------------------------------------

def _slide(row: list[int]) -> tuple[list[int], int]:
    """One row, slid left. Returns the row and the points gained."""
    xs = [v for v in row if v]
    out, gained, i = [], 0, 0
    while i < len(xs):
        if i + 1 < len(xs) and xs[i] == xs[i + 1]:
            out.append(xs[i] * 2)
            gained += xs[i] * 2
            i += 2
        else:
            out.append(xs[i])
            i += 1
    return out + [0] * (4 - len(out)), gained


def move(g: list[list[int]], way: str) -> tuple[list[list[int]], int, bool]:
    """The grid after a move. (grid, points, changed)."""
    if way == "left":
        rows = [_slide(r) for r in g]
        ng = [r for r, _ in rows]
    elif way == "right":
        rows = [_slide(r[::-1]) for r in g]
        ng = [r[::-1] for r, _ in rows]
    elif way == "up":
        cols = [_slide([g[y][x] for y in range(4)]) for x in range(4)]
        ng = [[cols[x][0][y] for x in range(4)] for y in range(4)]
        rows = cols
    else:
        cols = [_slide([g[y][x] for y in range(4)][::-1]) for x in range(4)]
        ng = [[cols[x][0][::-1][y] for x in range(4)] for y in range(4)]
        rows = cols
    return ng, sum(p for _, p in rows), ng != g


def empties(g) -> list[tuple[int, int]]:
    return [(y, x) for y in range(4) for x in range(4) if not g[y][x]]


def score_board(g: list[list[int]]) -> float:
    """How good a board is. Empty squares, big tiles in a corner, rows that
    run one way, neighbours that are close: the usual four, weighted by
    hand and good enough to reach 2048 most games."""
    empty = len(empties(g))
    mx = max(max(r) for r in g)
    corner = mx if mx in (g[0][0], g[0][3], g[3][0], g[3][3]) else 0
    mono = 0.0
    smooth = 0.0
    for line in g + [[g[y][x] for y in range(4)] for x in range(4)]:
        vals = [v.bit_length() if v else 0 for v in line]
        inc = sum(max(0, vals[i + 1] - vals[i]) for i in range(3))
        dec = sum(max(0, vals[i] - vals[i + 1]) for i in range(3))
        mono -= min(inc, dec)
        for i in range(3):
            if vals[i] and vals[i + 1]:
                smooth -= abs(vals[i] - vals[i + 1])
    return (empty * 2.7 + corner.bit_length() * 1.5 + mono * 1.0
            + smooth * 0.1 + max(max(r) for r in g).bit_length())


def expectimax(g, depth: int, chance: bool) -> float:
    if depth == 0:
        return score_board(g)
    if chance:
        cells = empties(g)
        if not cells:
            return score_board(g)
        # Sample when the board is open: every empty square twice is a lot
        # of boards, and the estimate is good enough from a handful.
        sample = cells if len(cells) <= 6 else random.sample(cells, 6)
        total = 0.0
        for (y, x) in sample:
            for v, p in ((2, 0.9), (4, 0.1)):
                g[y][x] = v
                total += p * expectimax(g, depth - 1, False)
                g[y][x] = 0
        return total / len(sample)
    best = None
    for way in KEYS:
        ng, pts, changed = move(g, way)
        if not changed:
            continue
        val = pts * 0.01 + expectimax(ng, depth - 1, True)
        if best is None or val > best:
            best = val
    return best if best is not None else score_board(g) - 100


def choose(g: list[list[int]]) -> str | None:
    """The move to make, or None when nothing moves."""
    depth = 3 if len(empties(g)) <= 4 else 2
    best, best_way = None, None
    for way in KEYS:
        ng, pts, changed = move(g, way)
        if not changed:
            continue
        val = pts * 0.01 + expectimax(ng, depth, True)
        if best is None or val > best:
            best, best_way = val, way
    return best_way


# ---- the game ----------------------------------------------------------------

def play(job: dict) -> None:
    """Take the job from start to game over with no model at all."""
    job["max_seconds"] = max(job["max_seconds"], 900.0)
    job["max_steps"] = 10_000
    jobs.note(job, "opening 2048")
    page = act.open(HOME, size="half", at="center")
    if page.get("ok") is False:
        return jobs.end(job, "stuck", summary=page.get("why", "could not open the game"),
                        needs="The game page would not open.")
    act.wait(text="Join the numbers", seconds=8)
    g, score, state = read_board()
    if g is None or not any(any(r) for r in g):
        # A fresh page starts with two tiles; none means the site has changed
        # or the board is not the DOM one this reads.
        return jobs.end(job, "stuck", summary="no board to read on the page",
                        needs="The 2048 page does not show a board I can read.")
    if state == "over":
        _restart()
        g, score, state = read_board()
    moves = 0
    stuck_in_a_row = 0
    best_tile = 0
    last_note = 0.0
    while True:
        why = jobs.over_budget(job)
        if why:
            return jobs.end(job, "stopped" if job.get("stop_asked") else "done",
                            summary=f"{why}; score {score}, best tile {best_tile}, {moves} moves",
                            say=f"Stopped at {score}." if job.get("stop_asked")
                                else f"Score {score}, best tile {best_tile}.")
        if state == "over":
            return jobs.end(job, "done",
                            summary=f"game over at {score}, best tile {best_tile}, {moves} moves",
                            say=f"Game over. {score} points, best tile {best_tile}.")
        if state == "won":
            # Keep going. The button says so in words, so find it.
            f = act.find("keep going")
            for e in f.get("found") or []:
                act.click(e["ref"])
                break
            time.sleep(0.6)
        way = choose(g)
        if way is None:
            stuck_in_a_row += 1
            if stuck_in_a_row >= 3:
                return jobs.end(job, "done",
                                summary=f"nothing moves; score {score}, best tile {best_tile}",
                                say=f"No moves left. {score} points.")
            time.sleep(0.3)
        else:
            stuck_in_a_row = 0
            r = act.key(KEYS[way], quick=True)
            if not r.get("ok"):
                return jobs.end(job, "failed", summary=f"a key press failed: {r.get('why')}")
            moves += 1
        time.sleep(0.16)          # the tile animation
        g2, score, state = read_board()
        if g2 is None:
            return jobs.end(job, "failed", summary="lost the board mid-game")
        g = g2
        best_tile = max(best_tile, max(max(r) for r in g))
        if time.time() - last_note > 2.5:
            jobs.note(job, f"score {score}, best {best_tile}", {"do": "moves", "n": moves})
            last_note = time.time()


def _restart() -> None:
    f = act.find("new game")
    for e in f.get("found") or []:
        act.click(e["ref"])
        break
    time.sleep(0.8)
