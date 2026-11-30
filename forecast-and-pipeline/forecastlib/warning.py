"""Early-warning backtest: were the deals that slipped or were lost flagged, and how many weeks ahead?

Unit = one deal in one quarter, counted if it was in the forecast (Commit or Best Case, expected close
inside the quarter) at some snapshot of that quarter. It "failed" if it did not close won inside the quarter:
lost (closed lost by quarter end) or slipped (still open at quarter end, or closed after it).
Lead time = weeks to quarter end at the first snapshot where the deal carried a flag.
"""
from statistics import median

from .backtest import snapshots_in_quarter
from .outcomes import quarter_window, won_in_quarter
from .quarters import weeks_to_quarter_end


def build_units(data, quarter, flags_by_snapshot):
    """One dict per (deal, quarter). `flags_by_snapshot` is {snapshot_date: {deal_id: [flags]}}."""
    units = {}
    _, q_end = quarter_window(quarter)
    for snap in sorted(flags_by_snapshot):
        weeks = weeks_to_quarter_end(snap)
        for deal_id, flags in flags_by_snapshot[snap].items():
            u = units.setdefault(deal_id, {"deal_id": deal_id, "quarter": quarter, "seen": [], "flagged": {},
                                           "categories": {}})
            u["seen"].append(weeks)
            row = data.snapshots.get(snap, {}).get(deal_id)
            if row:
                u["categories"][weeks] = row["category"]
            if flags:
                u["flagged"][weeks] = flags
    for u in units.values():
        d = data.deals[u["deal_id"]]
        u["amount"] = d["amount"]
        u["won"] = won_in_quarter(d, quarter)
        u["fail_type"] = None if u["won"] else (
            "lost" if d["outcome"] == "lost" and d["closed_ts"] <= q_end else "slipped")
        u["failed"] = not u["won"]
        u["first_flag_weeks"] = first_flag_weeks(u)
        u["top_category"] = "Commit" if "Commit" in u["categories"].values() else "Best Case"
    return list(units.values())


def first_flag_weeks(unit, ignore=()):
    """Weeks to quarter end at the first snapshot where the deal carried a flag not in `ignore`."""
    weeks = [w for w, fl in unit["flagged"].items() if any(f not in ignore for f in fl)]
    return max(weeks) if weeks else None


def build_all_units(engine, quarters):
    """Units for several quarters, using the engine's flags at each Monday."""
    units = []
    for quarter in quarters:
        by_snap = {s: engine.flags(s) for s in snapshots_in_quarter(engine.data, quarter)}
        units += build_units(engine.data, quarter, by_snap)
    return units


def _flagged_by(u, lead, flag=None, ignore=()):
    """True if the unit carried a flag (or the named flag, ignoring `ignore`) at a snapshot with at least `lead` weeks to go."""
    return any(w >= lead and any((flag is None and f not in ignore) or f == flag for f in fl)
               for w, fl in u["flagged"].items())


def precision_recall(units, lead, flag=None, ignore=()):
    """Precision, recall and lift for flags raised at least `lead` weeks before quarter end.

    Universe: deals that were in the forecast at some snapshot with at least `lead` weeks to go.
    precision = failed among flagged / flagged. recall = flagged among failed / failed.
    prevalence = failed / universe, the failure rate if flags carried no information. lift = precision / prevalence.
    """
    universe = [u for u in units if max(u["seen"]) >= lead]
    flagged = [u for u in universe if _flagged_by(u, lead, flag, ignore)]
    failed = [u for u in universe if u["failed"]]
    hit = [u for u in flagged if u["failed"]]
    prevalence = len(failed) / len(universe) if universe else None
    precision = len(hit) / len(flagged) if flagged else None
    return {"lead": lead, "universe": len(universe), "flagged": len(flagged), "failed": len(failed),
            "true_flags": len(hit), "precision": precision,
            "recall": len(hit) / len(failed) if failed else None, "prevalence": prevalence,
            "lift": precision / prevalence if precision is not None and prevalence else None,
            "failed_eur": sum(u["amount"] for u in failed), "caught_eur": sum(u["amount"] for u in hit)}


def baseline_best_case(units, lead):
    """No-skill comparison: 'flag every Best Case deal', evaluated like precision_recall at `lead`."""
    universe = [u for u in units if max(u["seen"]) >= lead]
    flagged = [u for u in universe if any(w >= lead and c == "Best Case" for w, c in u["categories"].items())]
    failed = [u for u in universe if u["failed"]]
    hit = [u for u in flagged if u["failed"]]
    return {"lead": lead, "flagged": len(flagged), "precision": len(hit) / len(flagged) if flagged else None,
            "recall": len(hit) / len(failed) if failed else None}


def lead_time_distribution(units, ignore=()):
    """For failed deals: count by weeks-before-quarter-end of the first flag, and how many were never flagged.

    Flags named in `ignore` do not count (for example the standing rep_record flag).
    """
    failed = [u for u in units if u["failed"]]
    counts = {}
    leads = []
    for u in failed:
        w = first_flag_weeks(u, ignore)
        if w is not None:
            counts[w] = counts.get(w, 0) + 1
            leads.append(w)
    return {"failed": len(failed), "flagged": len(leads), "never_flagged": len(failed) - len(leads),
            "median_lead": median(leads) if leads else None, "by_weeks": dict(sorted(counts.items(), reverse=True)),
            "lead_4_plus": sum(1 for w in leads if w >= 4)}


def flag_share_per_snapshot(flags_by_snapshot):
    """Average share of in-forecast deals carrying at least one flag in a snapshot (alert load)."""
    shares = [sum(1 for f in fl.values() if f) / len(fl) for fl in flags_by_snapshot.values() if fl]
    return sum(shares) / len(shares) if shares else None
