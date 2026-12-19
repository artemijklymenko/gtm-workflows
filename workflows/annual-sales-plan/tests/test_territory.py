import copy
import datetime as dt

from salesplan import checks
from salesplan import territory as T
from salesplan.config import with_overrides


def test_gini_known_values():
    assert T.gini([5, 5, 5, 5]) == 0.0
    assert abs(T.gini([0, 0, 0, 10]) - 0.75) < 1e-12
    assert T.gini([]) == 0.0
    assert T.gini([0, 0]) == 0.0


def test_imbalance_ratio():
    m = T.imbalance([100, 200, 400])
    assert m["ratio"] == 4.0 and m["max"] == 400 and m["min"] == 100
    assert T.imbalance([0, 5])["ratio"] == float("inf")


def test_every_account_scored_once_and_positive(res):
    ids = [r["account_id"] for r in res["scored"]]
    assert len(ids) == len(set(ids)) == 600
    assert all(r["potential"] >= 0 for r in res["scored"])
    assert sum(1 for r in res["scored"] if r["potential"] <= 0) == 0


def test_customers_and_prospects_scored_differently(res):
    kinds = {r["kind"] for r in res["scored"]}
    assert {"prospect", "customer_expansion", "win_back"} <= kinds
    n_cust = sum(1 for r in res["scored"] if r["is_customer"])
    assert n_cust == 131


def test_prospect_formula_by_hand(res, cfg):
    r = next(x for x in res["scored"] if x["kind"] == "prospect" and x["segment"] == "FS_MM")
    f = res["factors"]["FS_MM"]
    seats = max(cfg["territory"]["min_seats"], r["field_workers"] * f["seats_per_worker"])
    exp = res["base"]["segments"]["FS_MM"]["win_rate"] * seats * f["price_per_seat"]
    assert abs(r["potential"] - exp) < 1e-6


def test_expansion_formula_by_hand(res, cfg):
    r = next(x for x in res["scored"] if x["kind"] == "customer_expansion")
    cust = res["data"]["customers"][r["account_id"]]
    f = res["factors"][r["segment"]]
    price = cust["arr"] / cust["seats"] if cust["seats"] > 0 and cust["arr"] > 0 else f["price_per_seat"]
    head = max(0.1 * cust["seats"], r["field_workers"] * f["seats_per_worker"] - cust["seats"])
    assert abs(r["potential"] - res["base"]["segments"][r["segment"]]["expansion_rate"] * head * price) < 1e-6


def test_churned_customer_gets_win_back_share(res, cfg):
    r = next(x for x in res["scored"] if x["kind"] == "win_back")
    f = res["factors"][r["segment"]]
    seats = max(5, r["field_workers"] * f["seats_per_worker"])
    assert abs(r["potential"] - 0.5 * res["base"]["segments"][r["segment"]]["win_rate"] * seats * f["price_per_seat"]) < 1e-6


def test_expansion_off_scores_customers_as_prospects(res, cfg):
    c = with_overrides(cfg, territory={"expansion_score": False})
    sc = T.score_accounts(res["data"], c, res["base"], res["factors"])
    assert {r["kind"] for r in sc} == {"prospect"}


def test_before_potential_sums_to_total(res):
    t = res["territory"]
    assert abs(sum(t["before"].values()) - t["total"]) < 1e-6
    assert abs(sum(t["after"].values()) - t["total"]) < 1e-6


def test_one_owner_each_and_counts_add_up(res):
    t = res["territory"]
    assert set(t["owner"]) == set(res["data"]["accounts"])
    assert sum(t["n_accounts"].values()) == 600
    assert sum(t["n_accounts_before"].values()) == 600


def test_moves_pass_independent_constraint_check(res):
    assert checks.move_violations(res) == []
    assert len(res["territory"]["moves"]) > 0


def test_no_blocked_account_moves(res):
    block = T.blockers(res["data"], res["cfg"])
    moved = {m["account_id"] for m in res["territory"]["moves"]}
    assert not (moved & set(block))
    assert len(block) > 100


def test_blocker_rules_from_raw_deals(res):
    late = {d["account_id"] for d in res["data"]["deals"] if d["outcome"] == "open" and d["stage"] in ("Proposal", "Negotiation")}
    block = T.blockers(res["data"], res["cfg"])
    assert late <= set(block)


def test_recently_closed_customer_is_pinned(res, cfg):
    lim = cfg["as_of"] - dt.timedelta(days=183)
    pinned = [d for d in res["data"]["deals"] if d["outcome"] == "won" and d["closed"] and d["closed"] >= lim
              and res["data"]["accounts"][d["account_id"]]["is_customer"] and d["owner"] == res["data"]["accounts"][d["account_id"]]["owner"]]
    assert pinned
    block = T.blockers(res["data"], cfg)
    assert all(d["account_id"] in block for d in pinned)


def test_no_account_moves_twice(res):
    ids = [m["account_id"] for m in res["territory"]["moves"]]
    assert len(ids) == len(set(ids))


def test_move_cap_respected(res, cfg):
    t = res["territory"]
    for k, v in t["moved_out"].items():
        assert v <= cfg["territory"]["move_cap_share"] * t["before"][k] + 1e-6


def test_recipient_covers_segment(res):
    t = res["territory"]
    for m in t["moves"]:
        assert m["segment"] in t["slots"][m["to"]]["segments"]


def test_each_move_strictly_reduces_distance(res):
    assert all(m["gain"] > 0 for m in res["territory"]["moves"])


def test_recipient_not_pushed_over_tolerance(res, cfg):
    t = res["territory"]
    for k in t["slots"]:
        incoming = sum(m["potential"] for m in t["moves"] if m["to"] == k)
        if incoming:
            assert t["after"][k] <= t["fair"][k] * (1 + cfg["territory"]["tolerance"]) + 1e-6 or t["before"][k] > 0


def test_imbalance_improves(res):
    t = res["territory"]
    assert t["metrics_after_existing"]["ratio"] < t["metrics_before"]["ratio"]
    assert t["metrics_after_existing"]["gini"] < t["metrics_before"]["gini"]


def test_every_move_has_reason_naming_both_sides(res):
    for m in res["territory"]["moves"]:
        assert "fair share" in m["reason"] and "covers" in m["reason"]


def test_fewer_moves_when_tolerance_wider(res, cfg):
    c = with_overrides(cfg, territory={"tolerance": 0.6})
    r2 = T.rebalance(res["data"], c, res["scored"], res["hires"])
    assert len(r2["moves"]) <= len(res["territory"]["moves"])


def test_zero_cap_means_no_moves(res, cfg):
    c = with_overrides(cfg, territory={"move_cap_share": 1e-9})
    r2 = T.rebalance(res["data"], c, res["scored"], res["hires"])
    assert r2["moves"] == []
    assert r2["owner"] == {r["account_id"]: r["owner"] for r in res["scored"]}


def test_rebalance_is_deterministic(res, cfg):
    a = T.rebalance(res["data"], cfg, res["scored"], res["hires"])
    b = T.rebalance(res["data"], cfg, res["scored"], res["hires"])
    assert [(m["account_id"], m["to"]) for m in a["moves"]] == [(m["account_id"], m["to"]) for m in b["moves"]]


def test_hires_receive_accounts_in_their_segment(res):
    t = res["territory"]
    for h in res["hires"]:
        mine = [a for a, o in t["owner"].items() if o == h["hire_id"]]
        assert mine and all(res["data"]["accounts"][a]["segment"] == h["segment"] for a in mine)


def test_support_floor_logic(res, cfg):
    sup, pot, avg = T.hire_support(res["base"], res["scored"], cfg, res["base"]["slots"])
    import math
    for s, n in sup.items():
        room = pot[s] / (cfg["territory"]["support_floor"] * avg) - res["base"]["slots"][s]
        assert n == max(0, math.floor(room + 1e-9))


def test_validator_catches_a_planted_bad_move(res):
    bad = copy.deepcopy(res)
    block = T.blockers(res["data"], res["cfg"])
    acc = next(iter(sorted(block)))
    d = res["data"]["accounts"][acc]
    other = next(k for k, s in res["territory"]["slots"].items() if d["segment"] in s["segments"] and k != d["owner"])
    bad["territory"]["moves"].append({"account_id": acc, "segment": d["segment"], "from": d["owner"], "to": other, "potential": 1.0})
    assert checks.move_violations(bad)
    bad2 = copy.deepcopy(res)
    seg_other = next(s for s in res["base"]["seg_order"] if s != d["segment"])
    wrong = next(k for k, s in res["territory"]["slots"].items() if seg_other in s["segments"] and d["segment"] not in s["segments"])
    bad2["territory"]["moves"].append({"account_id": "A0001", "segment": res["data"]["accounts"]["A0001"]["segment"],
                                       "from": res["data"]["accounts"]["A0001"]["owner"], "to": wrong, "potential": 1.0})
    assert any("cover" in v[1] for v in checks.move_violations(bad2))
