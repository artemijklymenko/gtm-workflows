import random
from decimal import Decimal

from helpers import REPS, amounts, deal, run, total, world

D = Decimal


def lines(led, **m):
    return [ln for ln in led.lines if all(ln[k] == v for k, v in m.items())]


def test_one_small_deal_sits_in_the_low_tier():
    led = run(world([deal("D1", "2026-03-10", 20000)]))
    ae = lines(led, rep_id="R04")
    assert [(x["token"], x["amount_eur"], x["attainment_before_pct"], x["attainment_after_pct"]) for x in ae] == [("T1", "700.00", "0.0", "20.0")]


def test_a_deal_that_straddles_the_50_percent_line_is_split_in_two_lines():
    led = run(world([deal("D1", "2026-03-10", 40000), deal("D2", "2026-03-11", 30000)]))
    d2 = lines(led, rep_id="R04", deal_id="D2")
    assert [(x["token"], x["basis_eur"], x["amount_eur"]) for x in d2] == [("T1", "10000", "350.00"), ("T2", "20000", "1400.00")]
    assert sum(D(x["basis_eur"]) for x in d2) == 30000


def test_all_four_tiers_in_one_deal():
    led = run(world([deal("D1", "2026-03-10", 140000)]))
    got = [(x["token"], x["amount_eur"]) for x in lines(led, rep_id="R04")]
    assert got == [("T1", "1750.00"), ("T2", "3500.00"), ("T3", "2187.50"), ("T4", "1575.00")]


def test_a_deal_ending_exactly_on_a_boundary_has_no_empty_line():
    led = run(world([deal("D1", "2026-03-10", 50000)]))
    assert [x["token"] for x in lines(led, rep_id="R04")] == ["T1"]
    led = run(world([deal("D1", "2026-03-10", 50000), deal("D2", "2026-03-11", 50000)]))
    assert [x["token"] for x in lines(led, rep_id="R04", deal_id="D2")] == ["T2"]


def test_attainment_chains_from_line_to_line_inside_a_quarter():
    ds = [deal(f"D{i}", f"2026-0{1 + i // 3}-{10 + i}", 30000 + 7000 * i) for i in range(6)]
    led = run(world(ds))
    ae = sorted(lines(led, rep_id="R04"), key=lambda x: (x["close_date"], x["deal_id"], x["token"]))
    by_q = {}
    for x in ae:
        by_q.setdefault(x["quarter"], []).append(x)
    for q, xs in by_q.items():
        assert D(xs[0]["credit_before_eur"]) == 0
        for a, b in zip(xs, xs[1:]):
            assert a["credit_after_eur"] == b["credit_before_eur"], (q, a["line_id"], b["line_id"])


def test_expansion_is_flat_and_still_moves_attainment():
    led = run(world([deal("D1", "2026-03-10", 10000, source="expansion"), deal("D2", "2026-03-11", 10000)]))
    d1 = lines(led, rep_id="R04", deal_id="D1")
    assert [(x["token"], x["amount_eur"]) for x in d1] == [("EXP", "500.00")]
    d2 = lines(led, rep_id="R04", deal_id="D2")
    assert d2[0]["attainment_before_pct"] == "10.0"


def test_short_term_contract_counts_at_half():
    led = run(world([deal("D1", "2026-03-10", 10000, term="6")]))
    assert [(x["basis_eur"], x["amount_eur"]) for x in lines(led, rep_id="R04")] == [("5000", "175.00")]
    assert total(led, rep_id="R02") == D("50.00")


def test_multi_year_bonus_per_extra_year():
    led = run(world([deal("D1", "2026-03-10", 10000, term="36"), deal("D2", "2026-03-11", 10000, term="24")]))
    assert total(led, rep_id="R04", deal_id="D1", token="BON") == D("300.00")
    assert total(led, rep_id="R04", deal_id="D2", token="BON") == D("150.00")
    led = run(world([deal("D3", "2026-03-10", 10000, term="12"), deal("D4", "2026-03-11", 10000, term="18")]))
    assert not lines(led, token="BON")


def test_sourced_deal_splits_credit_85_15_and_manager_gets_full_credit():
    ctx = world([deal("D1", "2026-03-10", 10000, source="outbound_sdr", sdr="R12")])
    led = run(ctx)
    assert total(led, rep_id="R04", token="T1") == D("297.50")           # 8,500 x 3.5%
    assert total(led, rep_id="R12", token="SDR") == D("90.00")            # 1,500 x 6%
    assert total(led, rep_id="R02", token="MGR") == D("100.00")           # 10,000 x 1%
    assert lines(led, rep_id="R04")[0]["credit_after_eur"] == "8500"


def test_each_line_is_rounded_once_half_up():
    led = run(world([deal("D1", "2026-03-10", "100.50")]))
    assert total(led, rep_id="R02") == D("1.01")                          # 1.005 rounds up
    led = run(world([deal("D1", "2026-03-10", "10000.01")]))
    assert total(led, rep_id="R04", token="T1") == D("350.00")            # 350.00035
    assert total(led, rep_id="R02") == D("100.00")                        # 100.0001


def test_a_deal_on_the_last_day_of_a_quarter_stays_in_it_and_the_next_day_starts_fresh():
    led = run(world([deal("D1", "2026-03-31", 60000), deal("D2", "2026-04-01", 30000)]))
    d1, d2 = lines(led, deal_id="D1", rep_id="R04"), lines(led, deal_id="D2", rep_id="R04")
    assert {x["period"] for x in d1} == {"2026-03"} and {x["quarter"] for x in d1} == {"2026Q1"}
    assert {x["period"] for x in d2} == {"2026-04"} and {x["quarter"] for x in d2} == {"2026Q2"}
    assert d2[0]["attainment_before_pct"] == "0.0"


def test_a_deal_crossing_the_plan_change_date_uses_the_close_date_version():
    led = run(world([deal("D1", "2026-06-30", 10000), deal("D2", "2026-07-01", 10000)]))
    assert total(led, deal_id="D1", rep_id="R04") == D("350.00")           # 3.5%
    assert total(led, deal_id="D2", rep_id="R04") == D("400.00")           # 4%
    assert lines(led, deal_id="D1")[0]["plan_version"] == "v1"
    assert lines(led, deal_id="D2")[0]["plan_version"] == "v2"


def test_qualified_payment_follows_the_plan_version_of_its_date():
    q = [{"deal_id": "D1", "sdr_id": "R12", "date": __import__("datetime").date(2026, 6, 30), "account_id": "A1"},
         {"deal_id": "D2", "sdr_id": "R13", "date": __import__("datetime").date(2026, 7, 1), "account_id": "A2"}]
    led = run(world([], qualified=q))
    assert total(led, rep_id="R12") == D("150.00") and total(led, rep_id="R13") == D("175.00")
    assert lines(led, rep_id="R12")[0]["line_id"] == "2026-06-R12-D1-QUAL"


def test_large_deal_lines_are_flagged_for_review():
    led = run(world([deal("D1", "2026-03-10", 250000), deal("D2", "2026-03-11", 249999.99), deal("D3", "2026-03-12", 500000, term="6")]))
    assert {x["needs_review"] for x in lines(led, deal_id="D1")} == {"true"}
    assert {x["needs_review"] for x in lines(led, deal_id="D2")} == {"false"}
    assert {x["needs_review"] for x in lines(led, deal_id="D3")} == {"true"}    # credit 250,000 after the short-term factor


def test_closes_in_october_and_november_count_toward_attainment_but_are_not_paid():
    led = run(world([deal("D0", "2025-11-20", 60000), deal("D1", "2025-12-05", 10000)]))
    assert not lines(led, deal_id="D0")
    d1 = lines(led, deal_id="D1", rep_id="R04")
    assert d1[0]["attainment_before_pct"] == "60.0" and d1[0]["token"] == "T2" and d1[0]["amount_eur"] == "700.00"


def test_ramp_guarantee_tops_up_the_first_three_full_months():
    reps = [dict(r) for r in REPS]
    reps[2]["start_date"] = "2026-01-05"
    led = run(world([deal("D1", "2026-03-10", 10000)], reps=reps))
    ramp = {x["period"]: x["amount_eur"] for x in lines(led, token="RAMP")}
    assert ramp == {"2026-02": "3000.00", "2026-03": "2650.00", "2026-04": "3000.00"}    # March earned 350.00 from D1
    assert "2026-01" not in ramp and "2026-05" not in ramp


def test_ramp_starting_on_the_first_counts_that_month():
    reps = [dict(r) for r in REPS]
    reps[2]["start_date"] = "2026-02-01"
    led = run(world([], reps=reps))
    assert sorted(x["period"] for x in lines(led, token="RAMP")) == ["2026-02", "2026-03", "2026-04"]


def test_ramp_is_not_paid_when_commission_beats_the_floor():
    reps = [dict(r) for r in REPS]
    reps[2]["start_date"] = "2026-01-05"
    led = run(world([deal("D1", "2026-02-10", 60000)], reps=reps))      # quota is cut to 2/3 for the quarter: 33,333; 60,000 is far above
    assert "2026-02" not in {x["period"] for x in lines(led, token="RAMP")}


def test_input_order_does_not_change_a_single_line():
    ds = [deal(f"D{i:02d}", f"2026-0{1 + i % 9}-{1 + (i * 7) % 27:02d}", 5000 + 3100 * i, owner=("R04", "R05")[i % 2],
              source=("inbound", "outbound_sdr", "expansion")[i % 3], sdr="R12" if i % 3 == 1 else "") for i in range(30)]
    base = run(world(ds)).lines
    rng = random.Random(7)
    for _ in range(3):
        sh = list(ds)
        rng.shuffle(sh)
        assert run(world(sh)).lines == base


def test_deals_on_the_same_day_are_taken_in_deal_id_order():
    led = run(world([deal("D2", "2026-03-10", 30000), deal("D1", "2026-03-10", 30000)]))
    assert lines(led, deal_id="D1", rep_id="R04")[0]["attainment_before_pct"] == "0.0"
    assert lines(led, deal_id="D2", rep_id="R04")[0]["attainment_before_pct"] == "30.0"


def test_every_line_has_a_unique_id_and_an_explanation_with_its_numbers():
    led = run(world([deal("D1", "2026-03-10", 40000), deal("D2", "2026-03-11", 30000, source="outbound_sdr", sdr="R13")]))
    ids = [x["line_id"] for x in led.lines]
    assert len(ids) == len(set(ids))
    for x in led.lines:
        assert x["deal_id"] in x["explanation"]
        assert f"{D(x['amount_eur']):,.2f}" in x["explanation"]


def test_payment_follows_the_invoice_due_date():
    led = run(world([deal("D1", "2026-03-10", 1000, terms="30"), deal("D2", "2026-03-10", 1000, terms="60"), deal("D3", "2026-03-10", 1000, terms="0"),
                     deal("D4", "2026-03-31", 1000, terms="45")]))
    pay = {x["deal_id"]: x["pay_not_before"] for x in lines(led, rep_id="R04")}
    assert pay == {"D1": "2026-05", "D2": "2026-06", "D3": "2026-04", "D4": "2026-06"}


def test_a_quarter_in_which_an_ae_has_credit_in_two_places_keeps_separate_ledgers():
    led = run(world([deal("D1", "2026-03-10", 40000, owner="R04"), deal("D2", "2026-03-10", 40000, owner="R05")]))
    assert lines(led, deal_id="D2", rep_id="R05")[0]["attainment_before_pct"] == "0.0"
    assert lines(led, deal_id="D2", rep_id="R05")[0]["quota_eur"] == "200000.00"


def test_deals_are_taken_in_close_date_order_even_when_the_later_one_has_the_lower_id():
    led = run(world([deal("D1", "2026-03-20", 30000), deal("D9", "2026-03-02", 30000)]))
    assert lines(led, deal_id="D9", rep_id="R04")[0]["attainment_before_pct"] == "0.0"
    assert lines(led, deal_id="D1", rep_id="R04")[0]["attainment_before_pct"] == "30.0"


def test_only_the_ae_share_of_a_sourced_deal_moves_attainment():
    led = run(world([deal("D1", "2026-03-02", 40000, source="outbound_sdr", sdr="R12"), deal("D2", "2026-03-20", 10000)]))
    assert lines(led, deal_id="D2", rep_id="R04")[0]["attainment_before_pct"] == "34.0"
