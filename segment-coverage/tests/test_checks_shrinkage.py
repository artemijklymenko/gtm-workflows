import datetime as dt
import math
import os

import pytest

from fixtures import history_for, make_deal, rep
from segcov import cells, checks, load, shrinkage

CFG = load.load_config(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"))


def tables():
    """Segment A: R1 0 of 20 (the cell under test); R2 8 of 20 (strong colleague); R3 2 of 20; R4 2 of 20."""
    ds = []
    for ae, wins in (("R1", 0), ("R2", 8), ("R3", 2), ("R4", 2)):
        ds += [make_deal(f"{ae}-{i}", ae, "A", "won" if i < wins else "lost", created="2026-01-05" if i < 10 else "2026-08-01",
                         close="2026-03-05" if i < 10 else "2026-10-01") for i in range(20)]
    return {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
            "reps": [rep(r, ["A"]) for r in ("R1", "R2", "R3", "R4")]}


def test_without_colleague_picks_the_colleague_whose_removal_weakens_the_flag_most():
    t = tables()
    cell = cells.analyse(t, CFG)["cells"][("R1", "A")]
    assert cell["p_below"] > 0.9
    out = checks.without_colleague(t, CFG, cell, "below")
    assert out["colleague"] == "R2"                         # the strong colleague lifts the comparator most
    assert out["probability"] < cell["p_below"]
    assert out["reference_rate"] == pytest.approx(4 / 40)   # R3 and R4 only


def test_mature_cohort_keeps_only_deals_created_by_the_cutoff():
    t = tables()
    cfg = cells.with_overrides(CFG, maturity={"created_on_or_before": dt.date(2026, 3, 31)})
    full = cells.analyse(t, cfg)
    m = checks.mature_cohort(t, cfg, full)
    assert (m["created"], m["closed"], m["open"]) == (40, 40, 0)
    assert len(m["analysis"]["closed"]) == 40 and len(full["closed"]) == 80


# ---- shrinkage scan ----
def test_cell_log_likelihood_hand_computed():
    # 1 win in 2 deals, prior Beta(1, 1) (p = 0.5, k = 2): marginal = B(2, 2) / B(1, 1) = 1/6
    assert shrinkage.cell_log_likelihood(1, 2, 0.5, 2) == pytest.approx(math.log(1 / 6))


def test_scan_prefers_strong_shrinkage_when_reps_do_not_differ():
    ds = []
    for ae in ("R1", "R2", "R3", "R4"):
        ds += [make_deal(f"{ae}-{i}", ae, "A", "won" if i % 5 == 0 else "lost") for i in range(20)]
    t = {"deals": ds, "history": history_for(ds), "snapshots": [], "segments": [], "accounts": [],
         "reps": [rep(r, ["A"]) for r in ("R1", "R2", "R3", "R4")]}
    out = shrinkage.scan(cells.analyse(t, CFG), [1, 5, 15, 100, 1000])
    assert out["best_k"] == 1000
    assert [r["gap"] for r in out["rows"]] == sorted((r["gap"] for r in out["rows"]), reverse=True)


def test_scan_prefers_weak_shrinkage_when_reps_differ_a_lot():
    out = shrinkage.scan(cells.analyse(tables(), CFG), [1, 5, 15, 100, 1000])
    assert out["best_k"] in (1, 5) and out["plausible_max"] < 1000
