"""Run every piece in order and return one results dict."""
from . import assign, capacity, cells as cells_mod, checks, decision, impact, load, nulltest, scorecard, sensitivity, shrinkage, stability


def run_all(config_path, null_runs=None):
    """Load data, build tables, propose the map, estimate impact, check stability and sensitivity."""
    cfg = load.load_config(config_path)
    tables = load.load_tables(cfg["data_dir_abs"])
    names = {r["rep_id"]: r["name"] for r in tables["reps"]}
    seg_names = {s["segment_id"]: s["name"] for s in tables["segments"]}
    manager_of = {r["rep_id"]: r["manager_id"] for r in tables["reps"]}
    current = load.current_map(tables["reps"])

    analysis = cells_mod.analyse(tables, cfg)
    raw_analysis = cells_mod.analyse(tables, cfg, adjust_mix=False)
    rows = scorecard.segment_scorecard(analysis, tables, cfg, current)
    n_largest = cfg["constraints"]["largest_segments_count"]
    largest = set(sorted(rows, key=lambda s: -rows[s]["pipeline"])[:n_largest])

    deals_by_id = {d["deal_id"]: d for d in tables["deals"]}
    ae_week, seg_week, weeks = capacity.weekly_open_counts(tables["snapshots"], deals_by_id)
    aes = sorted(current)
    cap_per_ae, typical_cap = capacity.ae_capacity(ae_week, weeks, aes, cfg["capacity"]["load_percentile"])
    demand = capacity.segment_demand(seg_week, weeks)
    load_ok = capacity.make_load_ok(current, demand, cap_per_ae, typical_cap, cfg)

    result = assign.propose_map(analysis, current, manager_of, largest, cfg, load_ok)
    proposed = current                      # default: no rep moves this cycle
    cap_now = capacity.load_view(current, demand, cap_per_ae, typical_cap, cfg)
    dec = decision.build(analysis, current, result, rows, cfg, cap_now)
    for w in dec["watch"]:
        w["colleague_check"] = checks.without_colleague(tables, cfg, w["cell"], w["call"])
    return {
        "cfg": cfg, "tables": tables, "names": names, "seg_names": seg_names, "manager_of": manager_of,
        "current": current, "analysis": analysis, "raw_analysis": raw_analysis, "scorecard": rows,
        "largest": largest, "result": result, "proposed": proposed, "decision": dec,
        "no_change": assign.no_change_cells(analysis, current, result, cfg),
        "violations_current": assign.check_constraints(current, manager_of, largest, cfg),
        "violations_proposed": assign.check_constraints(proposed, manager_of, largest, cfg),
        "alternatives": {s: scorecard.cost_alternatives(r) for s, r in rows.items() if r["status"] == "sunset_candidate"},
        "impact": dec["optional"][0]["impact"] if dec["optional"] else None,
        "mature": checks.mature_cohort(tables, cfg, analysis), "k_scan": {"others": shrinkage.scan(analysis, cfg["shrinkage_scan"]),
                   "whole": shrinkage.scan(cells_mod.analyse(tables, cfg, leave_one_out=False), cfg["shrinkage_scan"])},
        "open_new_business": sum(d["outcome"] == "open" for d in analysis["pipeline_deals"]),
        "sensitivity": sensitivity.grid(tables, cfg, (current, manager_of, largest, load_ok)),
        "stability": stability.stability_check(tables, cfg, current, manager_of, largest, load_ok, analysis, result),
        "null": nulltest.null_test(tables, cfg, runs=null_runs, rule=lambda a: assign.propose_map(a, current, manager_of, largest, cfg, load_ok)),
        "capacity": {"per_ae": cap_per_ae, "typical": typical_cap, "demand": demand, "weeks": len(weeks),
                     "current": capacity.load_view(current, demand, cap_per_ae, typical_cap, cfg),
                     "proposed": capacity.load_view(proposed, demand, cap_per_ae, typical_cap, cfg),
                     "hire_current": capacity.hiring_view(capacity.load_view(current, demand, cap_per_ae, typical_cap, cfg), cfg),
                     "hire_proposed": capacity.hiring_view(capacity.load_view(proposed, demand, cap_per_ae, typical_cap, cfg), cfg)},
    }
