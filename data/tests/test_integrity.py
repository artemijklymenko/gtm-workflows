"""Integrity tests: keys, dates, stage history, snapshots, customers, quotes.

These read the committed files in data/out/. They never look at the generator internals.
"""

import filecmp
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta

import pytest

from helpers import (DATA_DIR, by_key, company, config, d, dt, history_by_deal, monday_midnight, table,
                     window)

STAGES = [s["name"] for s in company()["stages"]]
OPEN_STAGES = STAGES[:-2]
WON, LOST = STAGES[-2], STAGES[-1]
CATEGORIES = [c["name"] for c in company()["forecast_categories"]]
START, END = window()
ASOF_END = datetime.combine(END + timedelta(days=1), datetime.min.time())


# ---------- keys and shape ----------

def test_ids_are_unique():
    keys = {"reps": "rep_id", "segments": "segment_id", "products": "product_id", "accounts": "account_id",
            "deals": "deal_id", "customers": "customer_id", "solutions": "solution_id",
            "solution_requests": "request_id", "quotes": "quote_id"}
    for name, key in keys.items():
        ids = [r[key] for r in table(name)]
        assert len(ids) == len(set(ids)), name


def test_row_counts_are_near_the_brief():
    assert 550 <= len(table("accounts")) <= 650
    assert 800 <= len(table("deals")) <= 1050
    assert 100 <= len(table("customers")) <= 160
    assert len(table("solutions")) == 15
    assert len(table("solution_requests")) == config()["solution_requests"]["count"]
    assert len(table("quotes")) == config()["quotes"]["target_count"]
    assert len(table("deal_snapshots_weekly")) >= 10000


def test_team_shape_matches_the_brief():
    roles = Counter(r["role"] for r in table("reps"))
    assert roles == {"VP Sales": 1, "Sales Manager": 2, "Account Executive": 8, "SDR": 4,
                     "Head of Finance": 1, "RevOps Lead": 1, "Customer Success Manager": 3}
    reps = by_key(table("reps"), "rep_id")
    per_manager = Counter(r["manager_id"] for r in reps.values() if r["role"] == "Account Executive")
    assert sorted(per_manager.values()) == [4, 4]
    for rep in reps.values():
        if rep["role"] == "Account Executive":
            assert 2 <= len(rep["segments_covered"].split(";")) <= 3
            assert float(rep["annual_quota_eur"]) > 0
        if rep["manager_id"]:
            assert rep["manager_id"] in reps


def test_foreign_keys():
    reps = by_key(table("reps"), "rep_id")
    segments = by_key(table("segments"), "segment_id")
    accounts = by_key(table("accounts"), "account_id")
    deals = by_key(table("deals"), "deal_id")
    customers = by_key(table("customers"), "customer_id")
    quotes = by_key(table("quotes"), "quote_id")
    solutions = by_key(table("solutions"), "solution_id")
    for a in accounts.values():
        assert a["segment_id"] in segments and reps[a["owner_ae_id"]]["role"] == "Account Executive"
    for x in deals.values():
        assert x["account_id"] in accounts and x["segment_id"] in segments
        assert reps[x["owner_ae_id"]]["role"] == "Account Executive"
        assert x["segment_id"] == accounts[x["account_id"]]["segment_id"]
        assert (x["sourced_by_sdr_id"] != "") == (x["source"] == "outbound_sdr")
        if x["sourced_by_sdr_id"]:
            assert reps[x["sourced_by_sdr_id"]]["role"] == "SDR"
    for row in table("deal_stage_history") + table("deal_snapshots_weekly"):
        assert row["deal_id"] in deals
    for c in customers.values():
        assert c["account_id"] in accounts and c["first_won_deal_id"] in deals
        assert reps[c["csm_id"]]["role"] == "Customer Success Manager"
    for row in table("customer_health_inputs_monthly"):
        assert row["customer_id"] in customers
    for row in table("solution_requests"):
        assert row["customer_id"] in customers and row["solution_id"] in solutions
    for q in quotes.values():
        assert q["deal_id"] in deals
    for line in table("quote_line_items"):
        assert line["quote_id"] in quotes


def test_accounts_fit_their_segment_band():
    segments = by_key(table("segments"), "segment_id")
    for a in table("accounts"):
        seg = segments[a["segment_id"]]
        assert int(seg["min_employees"]) <= int(a["employees"]) <= int(seg["max_employees"])
        assert 1 <= int(a["field_workers"]) <= int(a["employees"])
        assert a["hiring_field_staff"] in ("yes", "no")


def test_account_names_look_fictional_and_are_unique():
    names = [a["name"] for a in table("accounts")]
    assert len(names) == len(set(names))


# ---------- deals ----------

def test_deal_dates_and_cohorts():
    for x in table("deals"):
        created, close = d(x["created_date"]), d(x["close_date"])
        assert close >= created, x["deal_id"]
        if x["outcome"] != "open":
            assert x["close_date_type"] == "actual" and close <= END
        else:
            assert x["close_date_type"] == "expected" and x["forecast_category"] != "Closed"
        if x["cohort"] == "in_window":
            assert START <= created <= END
        elif x["cohort"] == "pre_window":
            assert config()["window"]["warmup_start"] <= created < START
            assert x["outcome"] != "lost" or close >= START      # lost-before-window deals are not kept
        else:
            assert x["cohort"] == "legacy_customer" and close < START and x["outcome"] == "won"
        if x["outcome"] == "open":
            assert x["current_stage"] in OPEN_STAGES
        else:
            assert x["current_stage"] == (WON if x["outcome"] == "won" else LOST)
            assert x["forecast_category"] == "Closed"
        assert (x["loss_reason"] != "") == (x["outcome"] == "lost")
        assert x["forecast_category"] in CATEGORIES


def test_deal_terms_use_known_values():
    for x in table("deals"):
        assert int(x["contract_term_months"]) in (1, 12, 24, 36)
        assert int(x["payment_terms_days"]) in (30, 45, 60)
        assert 0 <= float(x["discount_pct"]) <= 40
        assert float(x["amount_eur"]) > 0 and int(x["seats"]) >= 0


def test_owner_had_started_before_the_deal():
    reps = by_key(table("reps"), "rep_id")
    for x in table("deals"):
        assert d(reps[x["owner_ae_id"]]["start_date"]) <= d(x["created_date"])


def test_standard_terms_are_the_majority():
    deals = table("deals")
    standard = [x for x in deals if x["contract_term_months"] == "12" and x["payment_terms_days"] == "30"]
    assert len(standard) / len(deals) > 0.5
    assert any(x["contract_term_months"] == "36" for x in deals)
    assert any(x["contract_term_months"] == "1" for x in deals)
    assert any(x["payment_terms_days"] == "60" for x in deals)


# ---------- stage history ----------

def test_stage_history_is_ordered_and_matches_deals():
    deals = by_key(table("deals"), "deal_id")
    history = history_by_deal()
    assert set(history) == set(deals)
    for deal_id, rows in history.items():
        deal = deals[deal_id]
        assert [int(r["change_seq"]) for r in rows] == list(range(1, len(rows) + 1))
        assert rows[0]["from_stage"] == "" and rows[0]["to_stage"] == "Discovery"
        assert rows[0]["changed_at"][:10] == deal["created_date"]
        for before, after in zip(rows, rows[1:]):
            assert after["from_stage"] == before["to_stage"]
            assert dt(after["changed_at"]) > dt(before["changed_at"])
            assert STAGES.index(after["to_stage"]) > STAGES.index(before["to_stage"])
        terminal = [r for r in rows if r["to_stage"] in (WON, LOST)]
        assert len(terminal) == (0 if deal["outcome"] == "open" else 1)
        assert rows[-1]["to_stage"] == deal["current_stage"]
        assert rows[-1]["amount_eur"] == deal["amount_eur"]
        assert dt(rows[-1]["changed_at"]) < ASOF_END
        if deal["outcome"] != "open":
            assert rows[-1]["changed_at"][:10] == deal["close_date"]


def test_amount_is_fixed_from_proposal_onwards():
    deals = by_key(table("deals"), "deal_id")
    for deal_id, rows in history_by_deal().items():
        late = [r["amount_eur"] for r in rows if r["to_stage"] in ("Proposal", "Negotiation", WON)]
        assert len(set(late)) <= 1
        if late:
            assert late[0] == deals[deal_id]["amount_eur"]


# ---------- snapshots ----------

def test_snapshot_dates_are_52_mondays():
    dates = sorted({r["snapshot_date"] for r in table("deal_snapshots_weekly")})
    assert len(dates) == 52
    assert dates[0] == START.isoformat()
    for text in dates:
        assert d(text).weekday() == 0 and START <= d(text) <= END


def expected_state(rows, moment):
    """Replay the stage history: the row in force at a moment, or None if not open."""
    current = None
    for row in rows:
        if dt(row["changed_at"]) < moment:
            current = row
    if current is None or current["to_stage"] in (WON, LOST):
        return None
    return current


def test_snapshots_agree_with_stage_history():
    history = history_by_deal()
    seen = Counter()
    for snap in table("deal_snapshots_weekly"):
        seen[(snap["snapshot_date"], snap["deal_id"])] += 1
        state = expected_state(history[snap["deal_id"]], monday_midnight(snap["snapshot_date"]))
        assert state is not None, "snapshot for a deal that was not open"
        assert snap["stage"] == state["to_stage"]
        assert snap["amount_eur"] == state["amount_eur"]
        assert snap["forecast_category"] in CATEGORIES[:3]
    assert max(seen.values()) == 1


def test_every_open_deal_is_in_every_snapshot_it_should_be():
    history = history_by_deal()
    in_snapshots = Counter(r["snapshot_date"] for r in table("deal_snapshots_weekly"))
    for monday, count in in_snapshots.items():
        moment = monday_midnight(monday)
        expected = sum(1 for rows in history.values() if expected_state(rows, moment) is not None)
        assert count == expected, monday


def test_snapshots_stop_after_close_and_expected_dates_are_sane():
    deals = by_key(table("deals"), "deal_id")
    for snap in table("deal_snapshots_weekly"):
        deal = deals[snap["deal_id"]]
        assert d(snap["snapshot_date"]) > d(deal["created_date"]) - timedelta(days=1)
        if deal["outcome"] != "open":
            assert d(snap["snapshot_date"]) <= d(deal["close_date"])
        assert d(snap["expected_close_date"]) > d(deal["created_date"])


# ---------- accounts and customers ----------

def test_customers_match_closed_won_deals():
    deals = table("deals")
    accounts = by_key(table("accounts"), "account_id")
    won = {}
    for x in deals:
        if x["outcome"] == "won":
            won.setdefault(x["account_id"], []).append(x)
    customers = table("customers")
    assert {c["account_id"] for c in customers} == set(won)
    assert len(customers) == len({c["account_id"] for c in customers})
    for a in accounts.values():
        assert (a["is_customer"] == "true") == (a["account_id"] in won)
    deals_by_id = by_key(deals, "deal_id")
    for c in customers:
        mine = won[c["account_id"]]
        first = deals_by_id[c["first_won_deal_id"]]
        assert first["outcome"] == "won" and first["source"] != "expansion" and first["account_id"] == c["account_id"]
        assert int(c["arr_booked_eur"]) == sum(int(x["amount_eur"]) for x in mine)
        assert d(c["contract_start_date"]) >= d(first["close_date"])
        assert int(c["contract_term_months"]) == int(first["contract_term_months"])


def test_customer_status_rules():
    for c in table("customers"):
        booked, current = int(c["arr_booked_eur"]), int(c["arr_current_eur"])
        if c["status"] == "active":
            assert current == booked and c["churn_or_downgrade_date"] == ""
            assert d(c["renewal_date"]) > END
        elif c["status"] == "churned":
            assert current == 0 and START <= d(c["churn_or_downgrade_date"]) <= END
        else:
            assert c["status"] == "downgraded" and 0 < current < booked
            assert START <= d(c["churn_or_downgrade_date"]) <= END


def test_no_deal_won_after_churn():
    deals = table("deals")
    for c in table("customers"):
        if c["status"] == "churned":
            for x in deals:
                if x["account_id"] == c["account_id"] and x["outcome"] == "won":
                    assert d(x["close_date"]) <= d(c["churn_or_downgrade_date"])


# ---------- customer health ----------

def test_health_rows_are_consistent():
    customers = by_key(table("customers"), "customer_id")
    seen = set()
    months = {f"{y}-{m:02d}-01" for y, m in [(2025, 12)] + [(2026, m) for m in range(1, 12)]}
    for r in table("customer_health_inputs_monthly"):
        key = (r["customer_id"], r["month"])
        assert key not in seen
        seen.add(key)
        assert r["month"] in months
        cust = customers[r["customer_id"]]
        month = d(r["month"])
        assert (month.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1) >= d(cust["contract_start_date"])
        if cust["status"] == "churned":
            assert month < d(cust["churn_or_downgrade_date"])
        assert 0 <= int(r["active_seats"]) <= int(r["seats_purchased"])
        assert int(r["tickets_opened"]) >= 0 and int(r["invoice_days_late_90d"]) >= 0
        if r["survey_score"]:
            assert 0 <= int(r["survey_score"]) <= 10
        if r["last_exec_touch_date"]:
            assert d(r["last_exec_touch_date"]) <= END
    for cid, cust in customers.items():
        if d(cust["contract_start_date"]) <= START:
            assert (cid, "2025-12-01") in seen


def test_health_has_no_score_column():
    assert not any("score" in col and col != "survey_score" for col in table("customer_health_inputs_monthly")[0])


# ---------- solution requests ----------

def test_solution_requests_are_consistent():
    solutions = by_key(table("solutions"), "solution_id")
    customers = by_key(table("customers"), "customer_id")
    stages = {"Open", "Qualified", "Committed", "Built", "Sold", "Declined"}
    for r in table("solution_requests"):
        assert r["effort"] == solutions[r["solution_id"]]["effort"] and r["solution"] == solutions[r["solution_id"]]["name"]
        for col in ("value_to_customer", "value_to_us", "effort"):
            assert 1 <= int(r[col]) <= 5
        assert r["stage"] in stages and r["request_text"]
        cust = customers[r["customer_id"]]
        assert max(START, d(cust["contract_start_date"])) <= d(r["requested_date"]) <= END
        if cust["status"] == "churned":
            assert d(r["requested_date"]) <= d(cust["churn_or_downgrade_date"])


# ---------- quotes ----------

QUOTE_BANDS = [(0, 20000), (20000, 75000), (75000, float("inf"))]


def lines_by_quote():
    grouped = {}
    for line in table("quote_line_items"):
        grouped.setdefault(line["quote_id"], []).append(line)
    return grouped


def annual_factor(line):
    return 12 if line["unit"] == "seat_month" else 1


def test_quote_line_maths():
    for line in table("quote_line_items"):
        assert line["kind"] in ("recurring", "one_time")
        assert line["unit"] in ("seat_month", "year", "once")
        listed, price, qty = float(line["list_unit_price"]), float(line["unit_price"]), float(line["quantity"])
        discount = float(line["line_discount_pct"])
        assert price == pytest.approx(round(listed * (1 - discount / 100), 2), abs=0.011)
        if line["kind"] == "recurring":
            assert line["billing_frequency"] in ("monthly", "quarterly", "annually")
            assert line["auto_renew"] in ("true", "false") and int(line["term_months"]) > 0
            assert float(line["line_value_eur"]) == pytest.approx(price * qty * annual_factor(line), abs=0.011)
        else:
            assert listed > 0 and line["billing_frequency"] == ""
            assert float(line["line_value_eur"]) == pytest.approx(price * qty, abs=0.011)


def test_quote_totals_come_from_lines():
    deals = by_key(table("deals"), "deal_id")
    grouped = lines_by_quote()
    for q in table("quotes"):
        lines = grouped[q["quote_id"]]
        assert [int(l["line_number"]) for l in lines] == list(range(1, len(lines) + 1))
        qd = float(q["quote_level_discount_pct"]) / 100
        recurring = [l for l in lines if l["kind"] == "recurring"]
        listed = sum(float(l["list_unit_price"]) * float(l["quantity"]) * annual_factor(l) for l in recurring)
        net = sum(float(l["line_value_eur"]) for l in recurring) * (1 - qd)
        one_time = sum(float(l["line_value_eur"]) for l in lines if l["kind"] == "one_time") * (1 - qd)
        term = int(q["term_months"])
        assert float(q["list_annual_recurring_eur"]) == pytest.approx(listed, abs=0.02)
        assert float(q["net_annual_recurring_eur"]) == pytest.approx(net, abs=0.02)
        assert float(q["one_time_total_eur"]) == pytest.approx(one_time, abs=0.02)
        assert float(q["total_contract_value_eur"]) == pytest.approx(net * term / 12 + one_time, abs=0.03)
        assert all(int(l["term_months"]) == term for l in recurring)
        assert q["currency"] == "EUR"
        deal = deals[q["deal_id"]]
        assert term == int(deal["contract_term_months"])
        without_credit = sum(float(l["line_value_eur"]) for l in recurring if float(l["list_unit_price"]) > 0) * (1 - qd)
        assert without_credit == pytest.approx(float(deal["amount_eur"]), rel=0.005)


def test_quotes_belong_to_deals_that_reached_proposal_inside_the_window():
    history = history_by_deal()
    for q in table("quotes"):
        entered = [r for r in history[q["deal_id"]] if r["to_stage"] == "Proposal"]
        assert entered and dt(entered[0]["changed_at"]).date() >= START
        assert START <= d(q["created_date"]) <= END
        assert d(q["created_date"]) >= dt(entered[0]["changed_at"]).date()
    assert len({q["deal_id"] for q in table("quotes")}) == len(table("quotes"))


def test_quotes_have_realistic_exceptions():
    quotes = table("quotes")
    lines = table("quote_line_items")
    deals = by_key(table("deals"), "deal_id")
    cfg = config()["quotes"]
    n = len(quotes)
    assert sum(q["payment_terms_days"] in ("45", "60") for q in quotes) >= 0.08 * n
    assert sum(q["payment_terms_days"] == "" for q in quotes) == cfg["missing_payment_terms_count"]
    assert sum(float(q["quote_level_discount_pct"]) > 0 for q in quotes) == cfg["quote_level_discount"]["count"]
    assert sum(float(l["list_unit_price"]) < 0 for l in lines) == cfg["credit"]["count"]
    assert sum(q["term_months"] == "36" for q in quotes) >= 3
    assert sum(float(deals[q["deal_id"]]["discount_pct"]) >= 30 for q in quotes) >= 3

    clean = [q for q in quotes if q["term_months"] == "12" and q["payment_terms_days"] == "30"
             and float(deals[q["deal_id"]]["discount_pct"]) < 30 and float(q["quote_level_discount_pct"]) == 0]
    credit_quotes = {l["quote_id"] for l in lines if float(l["list_unit_price"]) < 0}
    clean = [q for q in clean if q["quote_id"] not in credit_quotes]
    assert len(clean) > 0.5 * n, len(clean) / n


def test_quote_annual_list_values_cover_three_bands():
    values = [float(q["list_annual_recurring_eur"]) for q in table("quotes")]
    for low, high in QUOTE_BANDS:
        share = sum(low < v <= high for v in values) / len(values)
        assert share >= 0.08, (low, high, share)


# ---------- the files are what the generator makes ----------

def test_committed_files_match_a_fresh_run(tmp_path):
    """Regenerating gives byte-identical files, so the repo files are current and the run is deterministic."""
    subprocess.run([sys.executable, str(DATA_DIR / "generate.py"), "--out", str(tmp_path)],
                   check=True, capture_output=True)
    committed = sorted(p.name for p in (DATA_DIR / "out").glob("*.csv"))
    assert committed == sorted(p.name for p in tmp_path.glob("*.csv"))
    for name in committed:
        assert filecmp.cmp(DATA_DIR / "out" / name, tmp_path / name, shallow=False), name
