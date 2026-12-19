"""Two stress checks on the flagged cells: does a flag survive without the single colleague who helps it most,
and does it hold on a mature cohort (deals old enough that most have closed)?"""
import datetime as dt

from . import cells as cells_mod
from .stability import cell_call, compare_calls


def probability_for(cell, call):
    """The probability that matters for a flag: P worse for 'below', P better for 'above'."""
    return cell["p_below"] if call == "below" else cell["p_above"]


def without_colleague(tables, cfg, cell, call):
    """Re-run the analysis once for each colleague with closed deals in the segment, with that colleague's segment
    deals removed, and keep the run in which the flag is weakest. Returns the colleague, the probability and
    whether the cell is still flagged. None when the cell has no colleagues."""
    seg, ae = cell["segment_id"], cell["rep_id"]
    closed = [d for d in tables["deals"] if d["segment_id"] == seg and d["outcome"] != "open" and d["owner_ae_id"] != ae]
    colleagues = sorted({d["owner_ae_id"] for d in closed})
    worst = None
    for col in colleagues:
        t = dict(tables, deals=[d for d in tables["deals"] if not (d["owner_ae_id"] == col and d["segment_id"] == seg)])
        other = cells_mod.analyse(t, cfg)["cells"].get((ae, seg))
        if other is None:
            continue
        p = probability_for(other, call)
        if worst is None or p < worst["probability"]:
            worst = {"colleague": col, "probability": p, "reference_rate": other["ref_rate_std"],
                     "still_flagged": cell_call(other, cfg) == call}
    return worst


def mature_cohort(tables, cfg, full_analysis):
    """Analysis restricted to deals created on or before the maturity date, compared with the full run.
    Open deals are still excluded from rates, but few remain in this cohort, so the lean toward fast deals is small."""
    cutoff = dt.date.fromisoformat(str(cfg["maturity"]["created_on_or_before"]))
    a = cells_mod.analyse(tables, cfg, created_by=cutoff)
    in_cohort = [d for d in full_analysis["pipeline_deals"] if d["created_date"] <= cutoff]
    closed_n = sum(d["outcome"] != "open" for d in in_cohort)
    return {"cutoff": cutoff, "analysis": a, "created": len(in_cohort), "closed": closed_n,
            "open": len(in_cohort) - closed_n, "calls": compare_calls(a["cells"], full_analysis["cells"], cfg)}
