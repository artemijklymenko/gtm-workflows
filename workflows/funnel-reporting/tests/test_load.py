import pytest

from fixtures import write_csv
from funnelpack import load
from funnelpack.load import InputError

DEAL_HEADER = ["deal_id", "account_id", "owner_ae_id", "segment_id", "source", "cohort", "created_date", "amount_eur",
               "current_stage", "close_date", "outcome"]
SEGS = {"LOG_MM": "Logistics Mid-Market"}


def good(i="D1", **kw):
    row = {"deal_id": i, "account_id": "A1", "owner_ae_id": "R04", "segment_id": "LOG_MM", "source": "inbound",
           "cohort": "in_window", "created_date": "2026-01-05", "amount_eur": "1000", "current_stage": "Discovery",
           "close_date": "", "outcome": "open"}
    row.update(kw)
    return [row[c] for c in DEAL_HEADER]


def run(tmp_path, rows, accounts=None):
    p = tmp_path / "deals.csv"
    write_csv(p, DEAL_HEADER, rows)
    return load.load_deals(p, SEGS, accounts)


def test_clean_row_loads(tmp_path):
    deals, bad = run(tmp_path, [good()])
    assert len(deals) == 1 and bad == []


@pytest.mark.parametrize("override,reason", [
    ({"created_date": "2026-13-45"}, "created_date"),
    ({"amount_eur": "abc"}, "amount_eur is not a number"),
    ({"amount_eur": "0"}, "not above zero"),
    ({"amount_eur": "-5"}, "not above zero"),
    ({"source": "magic"}, "unknown source"),
    ({"cohort": "future"}, "unknown cohort"),
    ({"outcome": "maybe"}, "unknown outcome"),
    ({"current_stage": "Nowhere"}, "unknown stage"),
    ({"segment_id": "XX"}, "unknown segment"),
    ({"outcome": "won", "current_stage": "Negotiation", "close_date": "2026-02-01"}, "does not match"),
    ({"outcome": "won", "current_stage": "Closed Won", "close_date": ""}, "close_date"),
    ({"outcome": "lost", "current_stage": "Closed Lost", "close_date": "2025-01-01"}, "before created"),
    ({"outcome": "open", "current_stage": "Closed Won"}, "closed"),
])
def test_bad_rows_are_quarantined_with_reason(tmp_path, override, reason):
    deals, bad = run(tmp_path, [good(**override)])
    assert deals == []
    assert len(bad) == 1 and reason in bad[0].reason


def test_duplicate_deal_id_keeps_first(tmp_path):
    deals, bad = run(tmp_path, [good("D1"), good("D1", amount_eur="5")])
    assert len(deals) == 1 and deals[0].amount == 1000
    assert "more than once" in bad[0].reason


def test_segment_must_match_account(tmp_path):
    deals, bad = run(tmp_path, [good()], accounts={"A1": "HC_MM"})
    assert deals == [] and "account" in bad[0].reason


def test_missing_file_message(tmp_path):
    with pytest.raises(InputError, match="not found: deals.csv"):
        load.load_deals(tmp_path / "deals.csv", SEGS)


def test_empty_file_message(tmp_path):
    (tmp_path / "deals.csv").write_text("")
    with pytest.raises(InputError, match="empty"):
        load.load_deals(tmp_path / "deals.csv", SEGS)


def test_header_only_message(tmp_path):
    write_csv(tmp_path / "deals.csv", DEAL_HEADER, [])
    with pytest.raises(InputError, match="no rows"):
        load.load_deals(tmp_path / "deals.csv", SEGS)


def test_missing_column_message(tmp_path):
    write_csv(tmp_path / "deals.csv", ["deal_id"], [["D1"]])
    with pytest.raises(InputError, match="missing column"):
        load.load_deals(tmp_path / "deals.csv", SEGS)


HIST_HEADER = ["deal_id", "change_seq", "from_stage", "to_stage", "changed_at", "amount_eur"]


def hist(tmp_path, rows, deal_rows=None):
    deals, _ = run(tmp_path, deal_rows or [good("D1")])
    write_csv(tmp_path / "h.csv", HIST_HEADER, rows)
    return load.attach_history(deals, tmp_path / "h.csv")


def test_history_attached_in_sequence_order(tmp_path):
    kept, bad = hist(tmp_path, [["D1", "2", "Discovery", "Qualified", "2026-01-10T09:00:00", "1000"],
                                ["D1", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"]],
                     [good("D1", current_stage="Qualified")])
    assert bad == [] and [m.seq for m in kept[0].history] == [1, 2]


@pytest.mark.parametrize("rows,reason", [
    ([["D9", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"]], "not in the deals file"),
    ([["D1", "x", "", "Discovery", "2026-01-05T09:00:00", "1000"]], "not valid"),
    ([["D1", "1", "", "Discovery", "yesterday", "1000"]], "not valid"),
    ([["D1", "1", "", "Nowhere", "2026-01-05T09:00:00", "1000"]], "unknown to_stage"),
])
def test_bad_history_rows(tmp_path, rows, reason):
    kept, bad = hist(tmp_path, rows)
    assert any(reason in b.reason for b in bad)


def test_duplicate_sequence_quarantined(tmp_path):
    kept, bad = hist(tmp_path, [["D1", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"],
                                ["D1", "1", "", "Discovery", "2026-01-06T09:00:00", "1000"]])
    assert len(kept) == 1 and any("repeats" in b.reason for b in bad)


def test_deal_without_history_is_quarantined(tmp_path):
    kept, bad = hist(tmp_path, [["D7", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"]])
    assert kept == [] and any("no stage history" in b.reason for b in bad)


def test_history_ending_in_wrong_stage_is_quarantined(tmp_path):
    kept, bad = hist(tmp_path, [["D1", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"]],
                     [good("D1", outcome="won", current_stage="Closed Won", close_date="2026-02-01")])
    assert kept == [] and any("ends in" in b.reason for b in bad)


def test_history_time_going_backwards_is_counted_not_dropped(tmp_path):
    kept, bad = hist(tmp_path, [["D1", "1", "", "Discovery", "2026-01-05T09:00:00", "1000"],
                                ["D1", "2", "Discovery", "Qualified", "2026-01-04T09:00:00", "1000"]],
                     [good("D1", current_stage="Qualified")])
    assert len(kept) == 1 and load.history_anomalies(kept) == ["D1"]


def test_absurd_amount_is_quarantined_when_a_limit_is_given(tmp_path):
    p = tmp_path / "deals.csv"
    write_csv(p, DEAL_HEADER, [good("D1", amount_eur="1e12"), good("D2", amount_eur="inf"), good("D3", amount_eur="90000")])
    deals, bad = load.load_deals(p, SEGS, max_amount=5_000_000)
    assert [d.deal_id for d in deals] == ["D3"]
    assert sorted(b.key for b in bad) == ["D1", "D2"]
    assert all("limit" in b.reason for b in bad)


def test_deal_created_after_the_as_of_date_is_quarantined(tmp_path):
    import datetime as dt
    p = tmp_path / "deals.csv"
    write_csv(p, DEAL_HEADER, [good("D1", created_date="2027-05-01"), good("D2", created_date="2026-11-30")])
    deals, bad = load.load_deals(p, SEGS, as_of=dt.date(2026, 11, 30))
    assert [d.deal_id for d in deals] == ["D2"]
    assert bad[0].key == "D1" and "after the as-of date" in bad[0].reason


def test_spend_generator_names_a_missing_deals_column(tmp_path):
    from funnelpack import gen_spend
    root = tmp_path / "root"
    (root / "data" / "out").mkdir(parents=True)
    write_csv(root / "data" / "out" / "deals.csv", ["deal_id", "cohort", "created_date"], [["D1", "in_window", "2026-01-05"]])
    cfg = {"population": {"cohort": "in_window", "new_business_sources": ["inbound"]}}
    with pytest.raises(InputError, match="missing column"):
        gen_spend._opps_by_source_month(root / "data" / "out" / "deals.csv", cfg)
