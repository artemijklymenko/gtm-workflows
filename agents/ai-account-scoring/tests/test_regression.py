"""Pin headline numbers from the real data. If one changes, find out why before updating it."""
import pytest

from acctscore.config import REPO_ROOT, ROOT, load_config
from acctscore.data import load_accounts, load_deals, training_deals
from acctscore.evaluate import labels_for, run_evaluation, time_split
from acctscore.rubric import load_rubric

CFG = load_config()
FOLDER = (REPO_ROOT / CFG["data"]["folder"]).resolve()


@pytest.fixture(scope="module")
def result():
    accounts = load_accounts(FOLDER)
    deals = training_deals(load_deals(FOLDER), CFG)
    train, test = time_split(deals, CFG["evaluation"]["cutoff_date"])
    labels, cuts = labels_for(accounts, CFG, train)
    cfg = dict(CFG, evaluation=dict(CFG["evaluation"], bootstrap_runs=50))
    return deals, run_evaluation(train, test, accounts, labels, cuts, cfg)


def test_training_counts(result):
    deals, res = result
    assert len(deals) == 401 and sum(d["outcome"] == "won" for d in deals) == 60
    assert (res["n_train"], res["n_test"], res["test_wins"]) == (200, 201, 37)


def test_headline_lift_numbers(result):
    _, res = result
    r, s = res["methods"]["rubric"], res["methods"]["segment_only"]
    assert r["tiers"]["A"]["n"] == 60 and r["tiers"]["A"]["wins"] == 9
    assert r["tiers"]["C"]["n"] == 85 and r["tiers"]["C"]["wins"] == 15
    assert round(r["gap_pp"], 1) == -2.6 and round(r["auc"], 2) == 0.45
    assert round(s["gap_pp"], 1) == 11.3 and round(s["auc"], 2) == 0.59


def test_shipped_rubric_matches_a_fresh_derivation(result):
    _, res = result
    shipped = load_rubric(ROOT / "rubric" / "rubric.yaml")
    assert shipped["attributes"] == res["rubric"]["attributes"]
    assert shipped["tiers"] == res["rubric"]["tiers"] == {"A_min": 1, "C_max": -6}


def test_size_in_segment_stays_inside_the_noise_floor():
    """Size within segment has no planted effect. Its points must stay small (here +2 and -3), not echo the segment."""
    shipped = load_rubric(ROOT / "rubric" / "rubric.yaml")
    assert max(abs(v["points"]) for v in shipped["attributes"]["size_in_segment"].values()) <= 3
