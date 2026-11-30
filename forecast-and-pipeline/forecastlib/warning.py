"""Early-warning backtest: do the flags tell us which forecast deals will miss the quarter, and when?

Unit = one deal in one quarter, counted if it was in the forecast (Commit or Best Case, expected close inside the
quarter) at some Monday of that quarter. It missed the quarter if it did not close won inside it. A miss is one of:
  lost_in_quarter  closed lost on or before quarter end
  slipped_lost     did not close in the quarter, closed lost later
  slipped_won      did not close in the quarter, closed won later
  slipped_open     did not close in the quarter, still open at the end of the data
Flags are split in two kinds. Deal-level flags describe the deal (pushed, stalled, late and early stage).
The owner-record flag describes the owner's history and sits on all of that owner's deals from the first week.
"""
from statistics import median

from .backtest import snapshots_in_quarter
from .flags import DEAL_FLAGS, FLAG_NAMES, OWNER_FLAGS
from .outcomes import quarter_window, won_in_quarter
from .quarters import quarter_bounds, weeks_to_quarter_end

MISS_CLASSES = ("lost_in_quarter", "slipped_lost", "slipped_won", "slipped_open")
TARGETS = {"missed": lambda u: u["failed"],
           "slipped": lambda u: u["failed"] and u["miss_class"] != "lost_in_quarter",
           "lost_in_quarter": lambda u: u["miss_class"] == "lost_in_quarter"}


def miss_class(deal, quarter):
    """None if the deal won inside the quarter, else one of MISS_CLASSES."""
    if won_in_quarter(deal, quarter):
        return None
    _, q_end = quarter_window(quarter)
    if deal["outcome"] == "lost":
        return "lost_in_quarter" if deal["closed_ts"] <= q_end else "slipped_lost"
    return "slipped_won" if deal["outcome"] == "won" else "slipped_open"


def build_units(data, quarter, flags_by_snapshot):
    """One dict per (deal, quarter). `flags_by_snapshot` is {snapshot_date: {deal_id: [flags]}}."""
    units = {}
    for snap in sorted(flags_by_snapshot):
        weeks = weeks_to_quarter_end(snap)
        for deal_id, flags in flags_by_snapshot[snap].items():
            u = units.setdefault(deal_id, {"deal_id": deal_id, "quarter": quarter, "seen": [], "flagged": {}, "categories": {}})
            u["seen"].append(weeks)
            row = data.snapshots.get(snap, {}).get(deal_id)
            if row:
                u["categories"][weeks] = row["category"]
            if flags:
                u["flagged"][weeks] = flags
    q_end = quarter_bounds(*quarter)[1]
    for u in units.values():
        d = data.deals[u["deal_id"]]
        u["amount"] = d["amount"]
        u["owner"] = d["owner"]
        u["won"] = won_in_quarter(d, quarter)
        u["miss_class"] = miss_class(d, quarter)
        u["failed"] = not u["won"]
        u["top_category"] = "Commit" if "Commit" in u["categories"].values() else "Best Case"
        u["moved_out"] = None                      # first Monday on which the date sat after quarter end, after being inside
        inside = False
        for snap in snapshots_in_quarter(data, quarter):
            row = data.snapshots[snap].get(u["deal_id"])
            if row is None:
                continue
            if row["expected_close"] <= q_end:
                inside = True
            elif inside:
                u["moved_out"] = snap
                break
    return list(units.values())


def build_all_units(engine, quarters):
    """Units for several quarters, using the engine's flags at each Monday."""
    units = []
    for quarter in quarters:
        by_snap = {s: engine.flags(s) for s in snapshots_in_quarter(engine.data, quarter)}
        units += build_units(engine.data, quarter, by_snap)
    return units


def flagged_by(u, lead, names):
    """True if the unit carried one of the flags `names` at a Monday with at least `lead` weeks to go."""
    return any(w >= lead and any(f in names for f in fl) for w, fl in u["flagged"].items())


def committed_by(u, lead):
    """True if the deal was in Commit at a Monday with at least `lead` weeks to go (no hindsight about later categories)."""
    return any(w >= lead and c == "Commit" for w, c in u["categories"].items())


def evaluate(units, lead, names, target="missed", commit_only=False, naive_best_case=False):
    """Precision, recall, base rate and lift for a set of flags raised at least `lead` weeks before quarter end.

    Universe: deals that were in the forecast at some Monday with at least `lead` weeks to go (Commit only if asked).
    precision = hits among flagged / flagged. recall = hits among flagged / all hits in the universe.
    base rate = hits / universe. lift = precision / base rate. `naive_best_case` flags every deal that was in Best Case.
    """
    universe = [u for u in units if max(u["seen"]) >= lead and (not commit_only or committed_by(u, lead))]
    if naive_best_case:
        flagged = [u for u in universe if any(w >= lead and c == "Best Case" for w, c in u["categories"].items())]
    else:
        flagged = [u for u in universe if flagged_by(u, lead, names)]
    hit_fn = TARGETS[target]
    hits = [u for u in flagged if hit_fn(u)]
    base = [u for u in universe if hit_fn(u)]
    precision = len(hits) / len(flagged) if flagged else None
    base_rate = len(base) / len(universe) if universe else None
    return {"lead": lead, "universe": len(universe), "flagged": len(flagged), "hits": len(hits), "targets": len(base),
            "precision": precision, "recall": len(hits) / len(base) if base else None, "base_rate": base_rate,
            "lift": precision / base_rate if precision is not None and base_rate else None,
            "unflagged": len(universe) - len(flagged), "unflagged_hits": len(base) - len(hits)}


def miss_class_table(units):
    """Counts and euros per miss class, plus the units that won."""
    out = {c: {"deals": 0, "eur": 0} for c in MISS_CLASSES}
    won = {"deals": 0, "eur": 0}
    for u in units:
        g = won if u["won"] else out[u["miss_class"]]
        g["deals"] += 1
        g["eur"] += u["amount"]
    slipped = [u for u in units if u["failed"] and u["miss_class"] != "lost_in_quarter"]
    return {"classes": out, "won": won, "slipped": len(slipped), "slipped_later_won": sum(1 for u in slipped if u["miss_class"] == "slipped_won")}


def weeks_of_warning(units, lead, names=DEAL_FLAGS):
    """Of the deals whose expected close was later moved out of the quarter: how many carried one of `names`
    at least `lead` weeks before quarter end and before the move, and how many weeks before the move the first such flag came."""
    moved = [u for u in units if u["moved_out"]]
    caught, lead_weeks = [], []
    for u in moved:
        first = [w for w, fl in u["flagged"].items() if w >= lead and any(f in names for f in fl)
                 and w > weeks_to_quarter_end(u["moved_out"])]
        if first:
            caught.append(u)
            lead_weeks.append(max(first) - weeks_to_quarter_end(u["moved_out"]))
    eur = sum(u["amount"] for u in moved)
    return {"moved": len(moved), "caught": len(caught), "share": len(caught) / len(moved) if moved else None,
            "eur": eur, "eur_caught": sum(u["amount"] for u in caught), "eur_share": sum(u["amount"] for u in caught) / eur if eur else None,
            "median_weeks": median(lead_weeks) if lead_weeks else None}
