"""Stability check: redo the analysis on the first three quarters and compare with the full year."""
import datetime as dt

from . import assign, cells as cells_mod, scorecard


def cell_call(cell, cfg):
    """'below', 'above' or 'none' for a cell, using the same bar and minimum deals as a move."""
    ev = cfg["evidence"]
    if cell["closed"] < ev["min_deals_for_move"]:
        return "none"
    if cell["p_below"] >= ev["bar_probability"]:
        return "below"
    if cell["p_above"] >= ev["bar_probability"]:
        return "above"
    return "none"


def compare_calls(partial_cells, full_cells, cfg):
    """Cells whose call differs between the partial and the full data. Returns a list of dicts."""
    out = []
    for key in sorted(set(partial_cells) | set(full_cells)):
        p = cell_call(partial_cells[key], cfg) if key in partial_cells else "none"
        f = cell_call(full_cells[key], cfg) if key in full_cells else "none"
        out.append({"cell": key, "partial": p, "full": f, "flipped": p != f})
    return out


def compare_moves(partial_changes, full_changes):
    """Which slot changes held, appeared only with the full year, or vanished with it."""
    p, f = set(partial_changes), set(full_changes)
    return {"held": sorted(p & f), "only_full": sorted(f - p), "only_partial": sorted(p - f)}


def stability_check(tables, cfg, current, manager_of, largest, load_ok, full_analysis, full_result):
    """Run the whole rule on deals closed up to the cutoff and compare with the full-year run."""
    cutoff = dt.date.fromisoformat(str(cfg["stability"]["cutoff_close_date"]))
    part = cells_mod.analyse(tables, cfg, closed_by=cutoff)
    part_res = assign.propose_map(part, current, manager_of, largest, cfg, load_ok)
    part_rows = scorecard.segment_scorecard(part, tables, cfg, current)
    full_rows = scorecard.segment_scorecard(full_analysis, tables, cfg, current)
    return {"cutoff": cutoff, "analysis": part, "result": part_res,
            "moves": compare_moves(part_res["changes"], full_res_changes(full_result)),
            "calls": compare_calls(part["cells"], full_analysis["cells"], cfg),
            "status": {s: (part_rows[s]["status"], full_rows[s]["status"]) for s in full_rows},
            "closed_partial": len(part["closed"]), "closed_full": len(full_analysis["closed"])}


def full_res_changes(result):
    """Slot changes of a result (kept as a function so tests can pass plain dicts)."""
    return result["changes"]
