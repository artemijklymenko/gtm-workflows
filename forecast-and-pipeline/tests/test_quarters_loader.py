from datetime import date

from forecastlib import quarters as q
from forecastlib.loader import load_data, cutoff_ts, add_current_snapshot
from forecastlib.outcomes import won_in_quarter, closed_won_to_date, actual_bookings
from helpers import deal, make_data, ts


def test_quarter_bounds_include_both_ends():
    assert q.quarter_bounds(2026, 1) == (date(2026, 1, 1), date(2026, 3, 31))
    assert q.quarter_bounds(2026, 2) == (date(2026, 4, 1), date(2026, 6, 30))
    assert q.quarter_bounds(2026, 4) == (date(2026, 10, 1), date(2026, 12, 31))


def test_quarter_of_and_label():
    assert q.quarter_of(date(2026, 3, 31)) == (2026, 1)
    assert q.quarter_of(date(2026, 4, 1)) == (2026, 2)
    assert q.parse_quarter("2026-Q3") == (2026, 3)
    assert q.quarter_label((2026, 3)) == "2026-Q3"


def test_weeks_to_quarter_end_hand_computed():
    # Mon 5 Jan 2026 -> 31 Mar: 86 days including both ends -> ceil(86/7) = 13
    assert q.weeks_to_quarter_end(date(2026, 1, 5)) == 13
    # Mon 30 Mar 2026: 2 days left -> 1
    assert q.weeks_to_quarter_end(date(2026, 3, 30)) == 1
    # Mon 28 Dec 2026: 4 days left -> 1
    assert q.weeks_to_quarter_end(date(2026, 12, 28)) == 1
    # Mon 30 Nov 2026: 32 days left -> ceil(4.57) = 5
    assert q.weeks_to_quarter_end(date(2026, 11, 30)) == 5
    # Last day of quarter: 1 day left -> 1
    assert q.weeks_to_quarter_end(date(2026, 6, 30)) == 1


def test_bucket_for():
    b = [[13, 9], [8, 5], [4, 1]]
    assert q.bucket_for(13, b) == 0 and q.bucket_for(9, b) == 0
    assert q.bucket_for(8, b) == 1 and q.bucket_for(1, b) == 2
    assert q.bucket_for(14, b) is None
    assert q.bucket_name([13, 9]) == "13-9"


def test_won_in_quarter_boundaries():
    last_day = deal("a", outcome="won", closed_ts=ts("2026-03-31T23:00:00"))
    next_day = deal("b", outcome="won", closed_ts=ts("2026-04-01T00:00:00"))
    lost = deal("c", outcome="lost", closed_ts=ts("2026-02-01T10:00:00"))
    assert won_in_quarter(last_day, (2026, 1))
    assert not won_in_quarter(next_day, (2026, 1))
    assert not won_in_quarter(lost, (2026, 1))


def test_closed_won_to_date_respects_cutoff():
    deals = {"a": deal("a", amount=100, outcome="won", closed_ts=ts("2026-01-04T10:00")),
             "b": deal("b", amount=200, outcome="won", closed_ts=ts("2026-01-05T00:00")),
             "c": deal("c", amount=400, outcome="won", closed_ts=ts("2026-02-01T10:00"))}
    # A deal closing exactly at the 00:00 cutoff is still open in the snapshot.
    assert closed_won_to_date(deals, (2026, 1), ts("2026-01-05T00:00")) == 100
    assert closed_won_to_date(deals, (2026, 1), ts("2026-03-01T00:00")) == 700
    assert actual_bookings(deals, (2026, 1)) == 700


def test_cutoff_current_snapshot_is_end_of_day():
    data = make_data(current_date=date(2026, 11, 30))
    assert cutoff_ts(data, date(2026, 11, 30)) == ts("2026-12-01T00:00")
    assert cutoff_ts(data, date(2026, 11, 23)) == ts("2026-11-23T00:00")


def test_loader_reads_tiny_csvs(tmp_path):
    (tmp_path / "reps.csv").write_text("rep_id,name,role,manager_id,start_date,segments_covered,annual_quota_eur\nR04,A,Account Executive,R02,2022-01-01,LOG_MM,400000\nR01,V,VP Sales,,2022-01-01,,\n")
    (tmp_path / "segments.csv").write_text("segment_id,name,vertical,size_band,min_employees,max_employees\nLOG_MM,L,Logistics,Mid-Market,101,1000\n")
    (tmp_path / "deals.csv").write_text(
        "deal_id,account_id,owner_ae_id,segment_id,source,sourced_by_sdr_id,cohort,created_date,amount_eur,seats,tier,current_stage,forecast_category,close_date,close_date_type,outcome,loss_reason,contract_term_months,payment_terms_days,discount_pct\n"
        "D1,A1,R04,LOG_MM,inbound,,in_window,2026-01-02,5000,10,Team,Closed Won,Closed,2026-01-20,actual,won,,12,30,0\n"
        "D2,A2,R04,LOG_MM,inbound,,in_window,2026-01-03,7000,10,Team,Proposal,Commit,2026-03-01,expected,open,,12,30,0\n")
    (tmp_path / "deal_stage_history.csv").write_text(
        "deal_id,change_seq,from_stage,to_stage,changed_at,amount_eur\n"
        "D1,1,,Discovery,2026-01-02T09:00:00,4000\nD1,2,Discovery,Closed Won,2026-01-20T09:00:00,5000\n"
        "D2,1,,Discovery,2026-01-03T09:00:00,6000\n")
    (tmp_path / "deal_snapshots_weekly.csv").write_text(
        "snapshot_date,deal_id,stage,amount_eur,expected_close_date,forecast_category\n2026-01-05,D2,Discovery,6000,2026-03-01,Pipeline\n")
    data = load_data(str(tmp_path), current_date=date(2026, 1, 12))
    assert data.deals["D1"]["closed_ts"] == ts("2026-01-20T09:00:00")
    assert data.deals["D2"]["closed_ts"] is None
    assert data.deals["D2"]["size_band"] == "Mid-Market"
    assert data.reps["R04"]["annual_quota_eur"] == 400000 and data.reps["R01"]["annual_quota_eur"] is None
    assert data.snapshot_dates == [date(2026, 1, 5), date(2026, 1, 12)]
    assert list(data.snapshots[date(2026, 1, 12)]) == ["D2"]
    assert data.snapshots[date(2026, 1, 12)]["D2"]["category"] == "Commit"


def test_weeks_to_go_buckets_for_every_monday_of_a_quarter():
    # Q2 2026 Mondays from 6 April: 13 weeks to go down to 1.
    mondays = [date(2026, 4, 6) + __import__("datetime").timedelta(days=7 * i) for i in range(13)]
    weeks = [q.weeks_to_quarter_end(m) for m in mondays]
    assert weeks == list(range(13, 0, -1))
    buckets = [[13, 9], [8, 5], [4, 1]]
    assert [q.bucket_for(w, buckets) for w in weeks] == [0] * 5 + [1] * 4 + [2] * 4
    fine = [[13, 9], [8, 5], [4, 4], [3, 3], [2, 2], [1, 1]]
    assert [q.bucket_for(w, fine) for w in (9, 8, 5, 4, 3, 2, 1)] == [0, 1, 1, 2, 3, 4, 5]
