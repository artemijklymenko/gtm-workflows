"""Builds the content of the weekly review pack for one date. Returns plain dicts."""
from datetime import timedelta

from .backtest import snapshots_in_quarter
from .flags import DEAL_FLAGS, OWNER_FLAGS
from .forecast import METHODS, deals_due_in_quarter
from .backtest import context_sentence, horizon_context
from .coverage import coverage_at
from .pullin import bias_note, concentration, late_wins, pull_in_deals, decompose
from .reps import push_rate_by_rep, rep_notes, wins_never_in_commit
from .track import commit_accuracy
from .loader import cutoff_ts
from .outcomes import quarter_window, won_in_quarter
from .quarters import quarter_bounds, quarter_of, weeks_to_quarter_end


def flag_reason(flag, deal_id, item, engine, as_of, stalled_rows, weights):
    """One plain sentence saying why the deal carries the flag."""
    cfg = engine.cfg
    if flag == "pushed":
        mine = [p for p in engine.pushes if p["deal_id"] == deal_id and p["snapshot_date"] <= as_of]
        last = mine[-1]
        return (f"pushed {len(mine)} times; last move {last['from_date']} to {last['to_date']} "
                f"({last['days']} days)")
    if flag == "stalled":
        r = next(r for r in stalled_rows if r["deal_id"] == deal_id)
        return (f"{r['days_in_stage']:.0f} days in {r['stage']} against a typical {r['typical_days']:.0f} "
                f"({r['ratio']:.1f}x)")
    if flag == "late_early_stage":
        return f"expected to close {item['expected_close']} but still in {item['stage']}"
    return flag


def rep_name(data, rep_id):
    """'R10 Alina Rusu'."""
    return f"{rep_id} {data.reps[rep_id]['name']}"


def build_review(engine, as_of, prev_date, backtest_rows=(), components=()):
    """Everything a pack needs for `as_of` compared with `prev_date` (the Monday a week earlier).

    `as_of` is a Monday snapshot (taken at 00:00) or the current-state snapshot (taken at the end of its day).
    Nothing here reads data dated after the snapshot's cutoff: weights, flags, typical stage times, rep records and
    context all come from the engine's as-of methods and from backtest quarters that had finished.
    """
    data, cfg = engine.data, engine.cfg
    quarter = quarter_of(as_of)
    q_start, q_end = quarter_bounds(*quarter)
    weeks = weeks_to_quarter_end(as_of)
    methods = METHODS
    forecasts = {m: engine.forecast(as_of, m) for m in methods}
    previous = {m: engine.forecast(prev_date, m) for m in methods}
    due, stale = deals_due_in_quarter(data, as_of)
    due_prev, _ = deals_due_in_quarter(data, prev_date)
    flags, flags_prev = engine.flags(as_of), engine.flags(prev_date)
    weights = engine.weights(as_of)
    stalled_rows = engine.stalled(as_of)
    p_by_deal = {r["deal_id"]: r["p"] for r in forecasts["team_all"]["deals"]}
    by_id = {d["deal_id"]: d for d in due}
    cut = cutoff_ts(data, as_of)

    inspect = []                       # Commit deals only: deal-level flags and the owner record are separate columns
    for deal_id, fl in flags.items():
        item = by_id[deal_id]
        if not fl or item["category"] != "Commit":
            continue
        rec = weights["reps"].get((item["owner"], "Commit"), {"n": 0, "wins": 0})
        inspect.append({
            "deal_id": deal_id, "owner": item["owner"], "stage": item["stage"], "category": item["category"],
            "amount": item["amount"], "expected_close": item["expected_close"], "flags": fl,
            "deal_flags": [f for f in fl if f in DEAL_FLAGS], "owner_flag": any(f in OWNER_FLAGS for f in fl),
            "owner_record": f"{rec['wins']} of {rec['n']}", "overdue_days": max((as_of - item["expected_close"]).days, 0),
            "weighted": item["amount"] * p_by_deal.get(deal_id, 0.0), "p": p_by_deal.get(deal_id, 0.0),
            "reasons": [flag_reason(f, deal_id, item, engine, as_of, stalled_rows, weights) for f in fl if f in DEAL_FLAGS]})
    inspect.sort(key=lambda r: (-r["weighted"], -len(r["flags"])))
    commit_due = [d for d in due if d["category"] == "Commit"]

    habits = {"push": push_rate_by_rep(data, engine.pushes, as_of), "wins": wins_never_in_commit(data, as_of, cfg["rep_habits"]["window_start"])}
    track = commit_accuracy(weights["obs"])
    team = commit_accuracy(weights["obs"], by=None)["team"]
    names = {k: rep_name(data, k) for k, r in data.reps.items() if r["annual_quota_eur"]}
    reps = []
    for rep, label in names.items():
        mine = [r for r in forecasts["team_all"]["deals"] if r["owner"] == rep]
        won = sum(d["amount"] for d in data.deals.values() if d["owner"] == rep and won_in_quarter(d, quarter) and d["closed_ts"] < cut)
        quota = data.reps[rep]["annual_quota_eur"] / cfg["quarters_per_year"]
        mine_commit = [r for r in mine if r["category"] == "Commit"]
        rec = track.get(rep, {"deals": 0, "won": 0})
        w = habits["wins"].get(rep, {"wins": 0, "never": 0})
        reps.append({
            "rep": rep, "name": label, "won": won, "quota": quota, "attainment": won / quota,
            "due_eur": sum(r["amount"] for r in mine), "commit_due_eur": sum(r["amount"] for r in mine_commit), "n_commit_due": len(mine_commit),
            "n_commit_flagged": sum(1 for r in mine_commit if flags.get(r["deal_id"])),
            "coverage": sum(r["amount"] for r in mine) / (quota - won) if quota > won else None,
            "commit_record": rec, "never_in_commit": w, "push": habits["push"][rep]})
    notes = rep_notes(names, track, team, habits, cfg)

    closeout = []
    for r in stalled_rows:
        if not r["stalled"]:
            continue
        deal = data.deals[r["deal_id"]]
        row = data.snapshots[as_of][r["deal_id"]]
        overdue = (as_of - row["expected_close"]).days
        if r["days_in_stage"] >= cfg["stalled"]["closeout_days"] or overdue >= cfg["stalled"]["closeout_overdue_days"]:
            closeout.append({**r, "owner": deal["owner"], "amount": row["amount"], "category": row["category"],
                             "expected_close": row["expected_close"], "overdue_days": max(overdue, 0)})
    closeout.sort(key=lambda r: -r["days_in_stage"])

    prev_ids, cur_ids = set(data.snapshots[prev_date]), set(data.snapshots[as_of])
    start_week = cutoff_ts(data, prev_date)
    due_prev_ids = {x["deal_id"] for x in due_prev}
    won_week = [d for d in data.deals.values() if d["outcome"] == "won" and won_in_quarter(d, quarter) and start_week <= d["closed_ts"] < cut]
    lost_week = [{**data.deals[k], "was_due_this_quarter": k in due_prev_ids, "amount_then": data.snapshots[prev_date][k]["amount"]}
                 for k in prev_ids - cur_ids if data.deals[k]["outcome"] == "lost" and data.deals[k]["closed_ts"] < cut]
    pushed_week = [p for p in engine.pushes if p["snapshot_date"] == as_of]
    entered = [d for d in due if d["deal_id"] not in due_prev_ids]
    newly_flagged = [k for k, fl in flags.items() if fl and not flags_prev.get(k)]
    ctx = horizon_context(backtest_rows, weeks, as_of, ("raw_commit", "team_cb", "team_all"))
    note = bias_note(components, weeks, as_of)
    pi_deals = pull_in_deals(data, weights["pull_in"]["quarters"])
    raw, chal = forecasts["raw_commit"], forecasts["team_all"]
    return {
        "bias_note": note, "pull_in_term": forecasts["team_all_pullin"]["pull_in_term"],
        "pull_in_basis": {**concentration(pi_deals), "quarters": weights["pull_in"]["quarters"]},
        "as_of": as_of, "prev_date": prev_date, "quarter": quarter, "q_end": q_end, "weeks": weeks,
        "context": {**ctx, "sentence": context_sentence(ctx, {"raw_commit": "raw rep Commit", "team_all": "the challenge figure"})},
        "forecasts": forecasts, "previous": previous, "inspect": inspect, "reps": reps, "rep_notes": notes,
        "closeout": closeout, "closeout_total_stalled": sum(1 for r in stalled_rows if r["stalled"]),
        "open_total": len(stalled_rows), "stale": len(stale), "due": due, "commit_due": commit_due, "flags": flags, "weights": weights,
        "coverage": coverage_at(data, as_of, cfg["quarters_per_year"]),
        "won_week": won_week, "lost_week": lost_week, "pushed_week": pushed_week,
        "entered": entered, "newly_flagged": newly_flagged,
        "open_share": (raw["open_weighted"] / raw["expected"]) if raw["expected"] else None}


def deal_outcome(deal, quarter, data_end):
    """What became of a deal, for the hindsight section. Uses data after the pack date by design."""
    _, q_end = quarter_window(quarter)
    day = lambda ts: ts.date().isoformat()
    if won_in_quarter(deal, quarter):
        return f"won {day(deal['closed_ts'])}, in the quarter"
    if deal["outcome"] == "lost":
        return (f"lost {day(deal['closed_ts'])}, in the quarter" if deal["closed_ts"] <= q_end
                else f"slipped, then lost {day(deal['closed_ts'])}")
    if deal["outcome"] == "won":
        return f"slipped, then won {day(deal['closed_ts'])}"
    return f"slipped, still open on {data_end}"


def deal_level_example(engine, as_of, backtest_rows=(), components=()):
    """The nearest Monday on or before `as_of`, in the same quarter, on which a Commit deal due that quarter carried a deal-level flag.

    Returns None if there is no such Monday, else {date, weeks, rows (the Commit deals with a deal-level flag, with their outcomes), won}.
    Uses hindsight for the outcomes, so it belongs in the hindsight section only.
    """
    data, quarter = engine.data, quarter_of(as_of)
    for snap in sorted((s for s in snapshots_in_quarter(data, quarter) if s <= as_of), reverse=True):
        due, _ = deals_due_in_quarter(data, snap)
        category = {d["deal_id"]: d["category"] for d in due}
        if not any(category.get(k) == "Commit" and any(f in DEAL_FLAGS for f in fl) for k, fl in engine.flags(snap).items()):
            continue
        rv = build_review(engine, snap, snap - timedelta(days=7), backtest_rows, components)
        rows = [{**d, "outcome": deal_outcome(data.deals[d["deal_id"]], quarter, data.current_date)} for d in rv["inspect"] if d["reasons"]]
        return {"date": snap, "weeks": rv["weeks"], "rows": rows, "won": sum(1 for d in rows if won_in_quarter(data.deals[d["deal_id"]], quarter))}
    return None


def what_happened(engine, rv, components_rows=None):
    """The hindsight section for a past pack: the final number, each method's error split by cause, and what became of the flagged deals."""
    data, as_of, quarter = engine.data, rv["as_of"], rv["quarter"]
    methods = METHODS
    decs = {m: decompose(data, as_of, rv["forecasts"][m], m) for m in methods}
    actual = decs["raw_commit"]["actual"]
    inspect = [{**d, "outcome": deal_outcome(data.deals[d["deal_id"]], quarter, data.current_date)} for d in rv["inspect"]]
    flagged_ids = {d["deal_id"] for d in rv["inspect"]}
    commit_ids = {d["deal_id"] for d in rv["commit_due"]}
    unflagged = [data.deals[k] for k in commit_ids - flagged_ids]
    lw = late_wins(data, as_of)
    pulled = [{"deal_id": k, "owner": d["owner"], "amount": d["amount"], "dated": data.snapshots[as_of][k]["expected_close"], "closed": d["closed_ts"].date()}
              for k, d in data.deals.items()
              if won_in_quarter(d, quarter) and d["closed_ts"] >= cutoff_ts(data, as_of) and k in data.snapshots[as_of]
              and k not in {x["deal_id"] for x in rv["due"]}]
    pulled.sort(key=lambda r: -r["amount"])
    return {"actual": actual, "decs": decs, "inspect": inspect, "late_wins": lw, "pulled": pulled,
            "flagged_won": sum(1 for d in inspect if won_in_quarter(data.deals[d["deal_id"]], quarter)),
            "unflagged": len(unflagged), "unflagged_won": sum(1 for d in unflagged if won_in_quarter(d, quarter))}
