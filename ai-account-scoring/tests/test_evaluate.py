from acctscore.evaluate import time_split, auc, tier_table, ac_gap, tier_for, run_evaluation, observed_vs_expected
from acctscore.config import load_config
from acctscore.features import segment_size_cuts, account_labels


def test_auc_hand_computed():
    # winners score 3,1; losers score 2,1 -> pairs: 3>2 1, 3>1 1, 1<2 0, 1=1 0.5 => 2.5/4
    assert auc([3, 1, 2, 1], [1, 1, 0, 0]) == 0.625
    assert auc([1, 2], [1, 1]) is None


def test_tier_table_and_gap():
    tiers = ["A", "A", "C", "C", "C", "B"]
    wins = [1, 0, 0, 0, 1, 1]
    t = tier_table(tiers, wins)
    assert t["A"]["rate"] == 0.5 and t["C"]["rate"] == 1 / 3 and t["B"]["n"] == 1
    assert round(ac_gap(tiers, wins), 2) == 16.67
    assert ac_gap(["A", "B"], [1, 0]) is None


def test_tier_for_and_split():
    cut = {"A_min": 5, "C_max": -2}
    assert [tier_for(s, cut) for s in (5, 0, -2, 9, -9)] == ["A", "B", "C", "A", "C"]
    deals = [{"close_date": "2026-06-30"}, {"close_date": "2026-07-01"}]
    tr, te = time_split(deals, "2026-07-01")
    assert len(tr) == 1 and len(te) == 1 and te[0]["close_date"] == "2026-07-01"


def test_observed_vs_expected():
    # segment X rate 0.5 (2 deals), Y rate 1.0; tier A = deals 0 and 2
    tiers, wins, segs = ["A", "C", "A", "C"], [1, 0, 1, 1], ["X", "X", "Y", "Y"]
    assert observed_vs_expected(tiers, wins, segs, "A") == (2, 1.5)


def _acct(i, seg, tool):
    return {"account_id": i, "segment_id": seg, "employees": 100, "field_workers": 50,
            "number_of_sites": 3, "current_tooling": tool, "hiring_field_staff": "yes"}


def _deal(i, acct, date, won):
    return {"account_id": acct, "segment_id": "S", "close_date": date, "outcome": "won" if won else "lost"}


def test_no_deal_after_cutoff_influences_rubric():
    """Time-split test: change every post-cutoff outcome; the derived rubric must not change."""
    cfg = load_config()
    cfg["rubric"].update(min_deals_per_value=3, min_abs_points=0)
    accts = {f"A{i}": _acct(f"A{i}", "S", "good" if i % 2 else "bad") for i in range(40)}
    labels = {k: account_labels(a, cfg, segment_size_cuts(accts, 3)) for k, a in accts.items()}
    cuts = segment_size_cuts(accts, 3)
    deals = [_deal(i, f"A{i}", "2026-05-01" if i < 20 else "2026-08-01", (i % 2 == 1) == (i % 3 != 0))
             for i in range(40)]
    flipped = [dict(d, outcome="lost" if d["outcome"] == "won" else "won") if d["close_date"] >= "2026-07-01" else d
               for d in deals]
    tr1, te1 = time_split(deals, "2026-07-01")
    tr2, te2 = time_split(flipped, "2026-07-01")
    r1 = run_evaluation(tr1, te1, accts, labels, cuts, cfg)["rubric"]
    r2 = run_evaluation(tr2, te2, accts, labels, cuts, cfg)["rubric"]
    assert r1["attributes"] == r2["attributes"] and r1["tiers"] == r2["tiers"]
    assert max(d["close_date"] for d in tr1) < "2026-07-01"
