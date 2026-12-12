"""Run every piece in order and return one results dict."""
from . import assign, capacity, checks, decision, load, nulltest, scorecard, sensitivity, shrinkage, stability
from . import cells as cells_mod


def mix_closed(tables, cfg):
    """The closed new-business deals the rates use (the segment shuffle permutes their outcomes)."""
    return cells_mod.scope_deals(tables, cfg)[0]


def run_all(config_path, null_runs=None, select_bar=False, sens_runs=None):
    """Load data, build tables, propose the map, estimate impact, check stability and sensitivity.
    select_bar=True applies the bar-selection rule (shuffle test over the candidate bars) and uses the bar it picks;
    otherwise the bar in config.yaml is used. null_runs and sens_runs shorten the shuffle tests (tests do this)."""
    cfg = load.load_config(config_path)
    tables = load.load_tables(cfg["data_dir_abs"])
    bar_choice = seg_choice = None
    if select_bar:
        bs = cfg["bar_selection"]
        table = nulltest.bar_table(tables, cfg, runs=null_runs)
        bar_choice = nulltest.choose_bar(table, bs["max_chance_flags_per_run"], cfg["evidence"]["min_deals_for_move"])
        bar_choice["runs"], bar_choice["seeds"] = table["runs"], table["seeds"]
        bar_choice["config_bar"] = cfg["evidence"]["bar_probability"]
        cfg = cells_mod.with_overrides(cfg, evidence={"bar_probability": bar_choice["bar"]})
        sbs = cfg["segment_bar_selection"]
        seg_table = nulltest.segment_bar_table(mix_closed(tables, cfg), cfg, runs=null_runs)
        seg_choice = nulltest.choose_bar(seg_table, sbs["max_chance_flags_per_run"], None)
        seg_choice["runs"], seg_choice["seeds"] = seg_table["runs"], seg_table["seeds"]
        seg_choice["config_bar"] = cfg["sunset"]["win_rate_probability"]
        cfg = cells_mod.with_overrides(cfg, sunset={"win_rate_probability": seg_choice["bar"]})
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
    cap_now = capacity.load_view(current, demand, cap_per_ae, typical_cap, cfg)
    dec = decision.build(analysis, current, result, rows, cfg, cap_now)
    for w in dec["watch"]:
        w["colleague_check"] = checks.without_colleague(tables, cfg, w["cell"], w["call"])
    return {
        "cfg": cfg, "tables": tables, "names": names, "seg_names": seg_names, "manager_of": manager_of,
        "current": current, "analysis": analysis, "raw_analysis": raw_analysis, "scorecard": rows,
        "largest": largest, "result": result, "decision": dec,
        "no_change": assign.no_change_cells(analysis, current, result, cfg),
        "violations_current": assign.check_constraints(current, manager_of, largest, cfg),
        "alternatives": {s: scorecard.cost_alternatives(r) for s, r in rows.items() if r["status"] in ("sunset_candidate", "lead")},
        "impact": dec["optional"][0]["impact"] if dec["optional"] else None,
        "mature": checks.mature_cohort(tables, cfg, analysis), "k_scan": {"others": shrinkage.scan(analysis, cfg["shrinkage_scan"]),
                   "whole": shrinkage.scan(cells_mod.analyse(tables, cfg, leave_one_out=False), cfg["shrinkage_scan"])},
        "open_new_business": sum(d["outcome"] == "open" for d in analysis["pipeline_deals"]),
        "sensitivity": sensitivity.grid(tables, cfg, (current, manager_of, largest, load_ok), null_runs=sens_runs),
        "stability": stability.stability_check(tables, cfg, current, manager_of, largest, load_ok, analysis, result),
        "null": nulltest.null_test(tables, cfg, runs=null_runs, rule=lambda a: assign.propose_map(a, current, manager_of, largest, cfg, load_ok)),
        "bar_choice": bar_choice, "segment_bar_choice": seg_choice,
        "capacity": {"per_ae": cap_per_ae, "typical": typical_cap, "demand": demand, "weeks": len(weeks), "current": cap_now},
    }
