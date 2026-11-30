"""Rep track records, described and never used to weight a forecast.

Counts only: Commit and Best Case deals that closed in the quarter, wins that never passed through Commit, how often a rep
moves dates, and how many of a rep's deals closed in a quarter although they were dated after it (pull-ins).
"""
from collections import Counter, defaultdict
from datetime import datetime

from .backtest import snapshots_in_quarter
from .loader import cutoff_ts
from .outcomes import won_in_quarter
from .quarters import quarter_bounds


def push_rate_by_rep(data, pushes, as_of):
    """Per owner: pushes, deal-weeks observed, pushes per 100 deal-weeks (snapshots up to `as_of`).

    A deal-week is one deal open in a snapshot that has a snapshot before it, which is the chance it had to be pushed.
    """
    dates = [d for d in data.snapshot_dates if d <= as_of]
    weeks = Counter()
    for d in dates[1:]:
        for deal_id in data.snapshots[d]:
            if deal_id in data.snapshots[dates[dates.index(d) - 1]]:
                weeks[data.deals[deal_id]["owner"]] += 1
    count = Counter(data.deals[p["deal_id"]]["owner"] for p in pushes if p["snapshot_date"] <= as_of)
    return {r: {"pushes": count[r], "deal_weeks": w, "per_100": 100 * count[r] / w} for r, w in sorted(weeks.items())}


def wins_never_in_commit(data, as_of, since):
    """Per owner: deals won between `since` and the end of `as_of`, and the share never in Commit at any snapshot.

    Uses only snapshots up to `as_of`. A high share means the rep does not commit what they close (sandbagging).
    """
    end = datetime.combine(as_of, datetime.min.time()).replace(hour=23, minute=59, second=59)
    ever = set()
    for d in data.snapshot_dates:
        if d <= as_of:
            ever |= {k for k, r in data.snapshots[d].items() if r["category"] == "Commit"}
    out = defaultdict(lambda: {"wins": 0, "never": 0})
    for deal in data.deals.values():
        if deal["outcome"] == "won" and deal["closed_ts"] and since <= deal["closed_ts"].date() and deal["closed_ts"] <= end:
            g = out[deal["owner"]]
            g["wins"] += 1
            g["never"] += deal["deal_id"] not in ever
    return {r: {**v, "share": v["never"] / v["wins"]} for r, v in sorted(out.items())}


def pull_ins_by_owner_and_quarter(data, quarters):
    """{owner: {quarter: (pulled deals, deals open and dated after the quarter at some Monday)}}, distinct deals.

    A deal counts as pulled when, on some Monday of the quarter, it was dated after the quarter end and it then closed
    won inside the quarter after that Monday.
    """
    out = defaultdict(dict)
    for q in quarters:
        _, q_end = quarter_bounds(*q)
        open_after, pulled = defaultdict(set), defaultdict(set)
        for snap in snapshots_in_quarter(data, q):
            cut = cutoff_ts(data, snap)
            for deal_id, row in data.snapshots[snap].items():
                if row["expected_close"] <= q_end:
                    continue
                d = data.deals[deal_id]
                open_after[d["owner"]].add(deal_id)
                if won_in_quarter(d, q) and d["closed_ts"] >= cut:
                    pulled[d["owner"]].add(deal_id)
        for owner in open_after:
            out[owner][q] = (len(pulled[owner]), len(open_after[owner]))
    return {o: dict(v) for o, v in out.items()}


def small_sample(n, threshold):
    """True when a rate rests on fewer deals than the threshold."""
    return n < threshold


def rep_notes(names, commit_by_rep, commit_team, habits, cfg):
    """Plain sentences about reps. Every statement carries counts, and none is a verdict.

    names {rep: label}; commit_by_rep {rep: {deals, won}}; commit_team {deals, won}; habits {"push", "wins"}; cfg the config dict.
    """
    h, small = cfg["rep_habits"], cfg["small_sample_deals"]
    team_rate = commit_team["won"] / commit_team["deals"]
    notes, few = [], []
    for rep, label in names.items():
        c = commit_by_rep.get(rep)
        if not c:
            continue
        if c["deals"] < small:
            few.append(f"{label} ({c['won']} of {c['deals']})")
            continue
        rate = c["won"] / c["deals"]
        if rate <= h["record_ratio_low"] * team_rate or rate >= h["record_ratio_high"] * team_rate:
            notes.append(f"{label}: {c['won']} of {c['deals']} Commit deals closed in the quarter ({rate * 100:.0f}%) against {commit_team['won']} of {commit_team['deals']} "
                         f"({team_rate * 100:.0f}%) for the team. A pattern to raise in a one-to-one: what makes a deal Commit for this rep.")
    if few:
        notes.append(f"Small sample, no Commit pattern described (fewer than {small} Commit deals on record, closed in the quarter of deals): " + ", ".join(few) + ".")
    push = habits["push"]
    med = sorted(v["per_100"] for v in push.values())[len(push) // 2]
    team_never = sum(v["never"] for v in habits["wins"].values()) / sum(v["wins"] for v in habits["wins"].values())
    for rep, v in push.items():
        if rep in names and v["per_100"] >= h["push_rate_multiple"] * med:
            notes.append(f"{names[rep]}: {v['pushes']} pushes in {v['deal_weeks']} deal-weeks ({v['per_100']:.1f} per 100) against a median of {med:.1f} across reps. "
                         "A pattern to raise in a one-to-one: how close dates are set.")
    for rep, v in habits["wins"].items():
        if rep in names and v["wins"] >= h["never_commit_min_wins"] and v["share"] >= h["never_commit_min_share"]:
            notes.append(f"{names[rep]}: {v['never']} of {v['wins']} wins since {h['window_start']} were never in Commit at any snapshot (all reps: "
                         f"{sum(x['never'] for x in habits['wins'].values())} of {sum(x['wins'] for x in habits['wins'].values())}, {team_never * 100:.0f}%). "
                         "A pattern to raise in a one-to-one: when a deal moves into Commit.")
    return notes
