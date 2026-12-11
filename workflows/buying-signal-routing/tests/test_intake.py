import pytest

from helpers import raw
from routing.intake import check_row, validate_all


def test_a_good_row_is_parsed(cfg):
    s, why = check_row(raw(), cfg, set())
    assert why is None and s["type"] == "company_news" and s["arrived_at"].hour == 12


@pytest.mark.parametrize("change,reason", [
    ({"feed": "legacy_export"}, "unknown_feed"),
    ({"typ": ""}, "missing_type"),
    ({"typ": "intent_spike"}, "unknown_type"),
    ({"typ": "web_visit"}, "feed_type_mismatch"),
    ({"arrived": "2026-02-30T25:61:00"}, "bad_timestamp"),
    ({"event": "yesterday"}, "bad_timestamp"),
    ({"event": "2026-03-03T09:00:00", "arrived": "2026-03-02T09:00:00"}, "arrival_before_event"),
    ({"name": "", "domain": ""}, "no_company_identifier"),
    ({"name": "  ", "domain": " "}, "no_company_identifier"),
])
def test_each_reason(cfg, change, reason):
    s, why = check_row(raw(**change), cfg, set())
    assert s is None and why == reason


def test_a_domain_alone_is_enough(cfg):
    s, why = check_row(raw(feed="site_analytics", typ="web_visit", name="", domain="alpha.example"), cfg, set())
    assert why is None


def test_second_use_of_an_id_is_rejected_and_numbers_are_kept(cfg):
    rows = [raw(sid="S1"), raw(sid="S2", feed="bogus"), raw(sid="S1"), raw(sid="S3")]
    good, rejects = validate_all(rows, cfg)
    assert [g["row"] for g in good] == [1, 4]
    assert [(r["row_number"], r["reason"]) for r in rejects] == [(2, "unknown_feed"), (3, "duplicate_signal_id")]


def test_a_rejected_first_use_does_not_block_the_id(cfg):
    good, rejects = validate_all([raw(sid="S1", feed="bogus"), raw(sid="S1")], cfg)
    assert len(good) == 1 and len(rejects) == 1
