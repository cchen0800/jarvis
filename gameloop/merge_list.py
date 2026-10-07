#!/usr/bin/env python3
"""Merge two copies of the list of work (design/village/game/BACKLOG.md).

    merge_list.py BASE OURS THEIRS      (git calls it as a merge driver: %O %A %B)

Two lanes of the loop edit the same list at the same time: each marks its
own items done and adds items for the faults it finds. A plain merge of text
stops on two marks that sit near each other. This merges by item instead:

- An item that only one side changed takes that side's lines.
- An item both sides changed takes the side that is further on:
  done [x], then set aside [!], then waits for Chris [?], then open [ ].
- An item that one side added goes in after the item before it on that side.
- An item that one side took out, and the other left as it was, goes.
- Everything that is not an item (headings, the words at the top) is ours.

It writes the result over OURS and exits 0, as git asks of a merge driver.
"""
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


def merge(base, ours, theirs):
    b, o, t = items(chunks(base)), chunks(ours), chunks(theirs)
    oi, ti = items(o), items(t)
    out = []
    for i, lines in o:
        if i is None:
            out.append((None, "".join(lines)))
            continue
        mine = oi[i]
        if i not in ti:
            # They took it out. It goes if we left it as it was.
            if b.get(i) == mine:
                continue
            out.append((i, mine))
            continue
        yours = ti[i]
        if mine == yours or yours == b.get(i):
            pick = mine
        elif mine == b.get(i):
            pick = yours
        else:
            pick = yours if rank(yours) > rank(mine) else mine
        out.append((i, pick))
    # Their new items, each after the item that comes before it on their side.
    have = {i for i, _ in out if i}
    before = None
    for i, _ in t:
        if i is None:
            continue
        if i not in have and i not in b:
            at = next((k for k, (j, _) in enumerate(out) if j == before), None)
            text = ti[i]
            if not text.endswith("\n"):
                text += "\n"
            if at is None:
                out.append((i, text))
            else:
                out.insert(at + 1, (i, text))
            have.add(i)
        before = i
    return "".join(text for _, text in out)


def main():
    base_p, ours_p, theirs_p = sys.argv[1:4]
    read = lambda p: open(p, encoding="utf-8").read()
    result = merge(read(base_p), read(ours_p), read(theirs_p))
    with open(ours_p, "w", encoding="utf-8") as f:
        f.write(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
