#!/usr/bin/env python3
"""Merge two copies of the list of work (design/village/game/BACKLOG.md).

    merge_list.py BASE OURS THEIRS      (git calls it as a merge driver: %O %A %B)

Two lanes of the loop edit the same list at the same time: each marks its
own items done and adds items for the faults it finds. A plain merge of text
stops on two marks that sit near each other. This merges by item instead:

- An item that only one side changed takes that side's lines.
- An item both sides changed takes the side that is further on:
  done [x], then set aside [!], then waits for Chris [?], then open [ ].
- An item, a heading or a paragraph that one side added goes in after the
  item or heading before it on that side.
- An item that one side took out, and the other left as it was, goes.
- The order of the list, and a heading or paragraph that both sides have,
  come from one side: ours, or theirs when ISLAND_LIST_FRAME=theirs. The
  runner sets that when a lane merges the main lane's work, so the order
  is always main's. Without it, a heading the main lane added was lost in a
  lane's copy, and main took that copy back whole (2026-10-07: Chris's
  "First" section; 2026-10-08: the day and night section).

It writes the result over OURS and exits 0, as git asks of a merge driver.
"""
import os
import re
import sys

HEAD = re.compile(r"^- \[(.)\] ([A-Za-z0-9]+) ")
RANK = {"x": 3, "!": 2, "?": 1, " ": 0}


def chunks(text):
    """The file as a list of (id or None, lines). An item runs from its first
    line to the next item, heading or blank line before a heading."""
    out, cur_id, cur = [], None, []
    for line in text.splitlines(keepends=True):
        m = HEAD.match(line)
        if m or line.startswith("#"):
            if cur:
                out.append((cur_id, cur))
            cur_id, cur = (m.group(2) if m else None), [line]
            if not m:
                out.append((None, cur))
                cur_id, cur = None, []
        else:
            cur.append(line)
    if cur:
        out.append((cur_id, cur))
    return out


def items(cs):
    return {i: "".join(lines) for i, lines in cs if i}


def rank(text):
    m = HEAD.match(text)
    return RANK.get(m.group(1), 0) if m else 0


def key(i, lines):
    """An item by its id, anything else by its words."""
    return ("i", i) if i else ("t", "".join(lines))


def merge(base, ours, theirs, frame="ours"):
    if frame == "theirs":
        return merge(base, theirs, ours)
    bc, o, t = chunks(base), chunks(ours), chunks(theirs)
    b, oi, ti = items(bc), items(o), items(t)
    btext = {"".join(lines) for i, lines in bc if i is None}
    out = []
    for i, lines in o:
        if i is None:
            out.append((key(i, lines), "".join(lines)))
            continue
        mine = oi[i]
        if i not in ti:
            # They took it out. It goes if we left it as it was.
            if b.get(i) == mine:
                continue
            out.append((("i", i), mine))
            continue
        yours = ti[i]
        if mine == yours or yours == b.get(i):
            pick = mine
        elif mine == b.get(i):
            pick = yours
        else:
            pick = yours if rank(yours) > rank(mine) else mine
        out.append((("i", i), pick))
    # What they added, each after the item or heading before it on their
    # side. A paragraph found more than once (a blank line) is no place to
    # stand on.
    have = {k for k, _ in out}
    before = None
    for i, lines in t:
        k = key(i, lines)
        added = k not in have and (i not in b if i else k[1] not in btext)
        if added:
            text = ti[i] if i else k[1]
            if not text.endswith("\n"):
                text += "\n"
            at = next((n for n, (j, _) in enumerate(out) if j == before), None)
            if at is None:
                out.append((k, text))
            else:
                out.insert(at + 1, (k, text))
            have.add(k)
        if i or sum(1 for j, _ in out if j == k) == 1:
            before = k
    return "".join(text for _, text in out)


def main():
    base_p, ours_p, theirs_p = sys.argv[1:4]
    read = lambda p: open(p, encoding="utf-8").read()
    result = merge(read(base_p), read(ours_p), read(theirs_p),
                   os.environ.get("ISLAND_LIST_FRAME", "ours"))
    with open(ours_p, "w", encoding="utf-8") as f:
        f.write(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
