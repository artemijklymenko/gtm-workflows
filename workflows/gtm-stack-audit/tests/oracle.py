"""A second, separately written implementation of the overlap rule, used only for checking.
It works from the CSV files with exact fractions and a capability-by-tool matrix, not from stackaudit.overlap."""
import csv
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def matrix():
    with open(HERE / "inputs" / "capabilities.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    tools = sorted({r["tool_id"] for r in rows})
    caps = sorted({r["capability_id"] for r in rows})
    lvl = {t: {c: 0 for c in caps} for t in tools}
    share = {t: {c: Fraction(0) for c in caps} for t in tools}
    for r in rows:
        lvl[r["tool_id"]][r["capability_id"]] = int(r["level"])
        share[r["tool_id"]][r["capability_id"]] = Fraction(r["usage_share"])
    return tools, caps, lvl, share


def weighted(x, y, caps, lvl, share):
    """How much of x's use can y carry. Full where y is at least as strong, half where y is partial and x full."""
    tot = sum(share[x][c] for c in caps)
    num = Fraction(0)
    for c in caps:
        if lvl[x][c] == 0:
            continue
        if lvl[y][c] >= lvl[x][c]:
            num += share[x][c]
        elif lvl[y][c] == 1 and lvl[x][c] == 2:
            num += share[x][c] / 2
    return num / tot


def plain(x, y, caps, lvl):
    mine = [c for c in caps if lvl[x][c] > 0]
    return Fraction(len([c for c in mine if lvl[y][c] > 0]), len(mine))


def all_pairs():
    tools, caps, lvl, share = matrix()
    out = {}
    for i, a in enumerate(tools):
        for b in tools[i + 1:]:
            out[(a, b)] = (weighted(a, b, caps, lvl, share), weighted(b, a, caps, lvl, share), plain(a, b, caps, lvl), plain(b, a, caps, lvl))
    return out
