import pytest

from stackaudit.config import AuditError, load_config
from stackaudit.load import load_all


def test_clean_inputs_load(data):
    assert len(data.tools) == 22 and len(data.contracts) == 22
    assert data.no_contract == []


def test_exactly_the_three_planted_rows_are_quarantined(data):
    reasons = sorted(q[2] for q in data.quarantine)
    assert len(reasons) == 3
    assert any("duplicate seat" in r for r in reasons)
    assert any("user_id not in users.csv" in r for r in reasons)
    assert any("key_actions out of range" in r for r in reasons)


def test_duplicate_seat_keeps_the_first_row(data):
    assert len([s for s in data.seats if (s["tool_id"], s["user_id"]) == ("T07", "R05")]) == 1


def test_seat_month_missing_a_usage_row_counts_as_zero(data):
    assert data.usage[("T09", "F02")][__import__("datetime").date(2026, 3, 1)] == (0, 0)
    assert data.missing_usage_months == 1


def test_missing_file_is_a_clear_message(inputs_copy, cfg):
    for name in ["tools.csv", "contracts.csv", "users.csv", "seats.csv", "usage_monthly.csv", "capabilities.csv", "tool_requests.csv"]:
        (inputs_copy / name).rename(inputs_copy / (name + ".hidden"))
        with pytest.raises(AuditError, match=f"Input file missing: {name}"):
            load_all(inputs_copy, cfg)
        (inputs_copy / (name + ".hidden")).rename(inputs_copy / name)


def test_empty_file_is_a_clear_message(inputs_copy, cfg):
    for name in ["tools.csv", "contracts.csv", "seats.csv", "usage_monthly.csv", "capabilities.csv"]:
        keep = (inputs_copy / name).read_text(encoding="utf-8")
        (inputs_copy / name).write_text("", encoding="utf-8")
        with pytest.raises(AuditError, match="empty"):
            load_all(inputs_copy, cfg)
        (inputs_copy / name).write_text(keep, encoding="utf-8")


def test_header_only_file_is_a_clear_message(inputs_copy, cfg):
    p = inputs_copy / "seats.csv"
    p.write_text(p.read_text(encoding="utf-8").split("\n")[0] + "\n", encoding="utf-8")
    with pytest.raises(AuditError, match="no data rows"):
        load_all(inputs_copy, cfg)


def test_missing_column_names_the_column(inputs_copy, cfg):
    p = inputs_copy / "contracts.csv"
    text = p.read_text(encoding="utf-8").replace("notice_days", "notice")
    p.write_text(text, encoding="utf-8")
    with pytest.raises(AuditError, match="lacks column.*notice_days"):
        load_all(inputs_copy, cfg)


def edit(path, old, new, count=1):
    t = path.read_text(encoding="utf-8")
    assert old in t
    path.write_text(t.replace(old, new, count), encoding="utf-8")


def test_negative_price_is_quarantined_and_the_tool_has_no_contract(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", ",75.00,", ",-75.00,")
    d = load_all(inputs_copy, cfg)
    assert "T01" in d.no_contract
    assert any("above zero" in q[2] for q in d.quarantine)


def test_renewal_that_is_not_start_plus_term_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", "2027-06-30,90", "2027-07-30,90")
    d = load_all(inputs_copy, cfg)
    assert "T01" in d.no_contract and any("start_date plus term" in q[2] for q in d.quarantine)


def test_stale_renewal_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", "2026-04-15,2027-04-15", "2025-04-15,2026-04-15")
    d = load_all(inputs_copy, cfg)
    assert "T02" in d.no_contract and any("stale" in q[2] for q in d.quarantine)


def test_non_numeric_seats_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", "T04,12,", "T04,twelve,")
    d = load_all(inputs_copy, cfg)
    assert "T04" in d.no_contract


def test_bad_date_in_seats_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "seats.csv", "T01,R04,standard,", "T01,R04,standard,31/12/2025,")
    d = load_all(inputs_copy, cfg)
    assert any("not a date" in q[2] for q in d.quarantine)


def test_usage_for_a_seat_that_does_not_exist_is_quarantined(inputs_copy, cfg):
    p = inputs_copy / "usage_monthly.csv"
    p.write_text(p.read_text(encoding="utf-8") + "2026-05-01,T20,R01,3,4\n", encoding="utf-8")
    d = load_all(inputs_copy, cfg)
    assert any("no seat" in q[2] for q in d.quarantine)


def test_duplicate_usage_row_is_quarantined(inputs_copy, cfg):
    p = inputs_copy / "usage_monthly.csv"
    first = p.read_text(encoding="utf-8").split("\n")[1]
    p.write_text(p.read_text(encoding="utf-8") + first + "\n", encoding="utf-8")
    d = load_all(inputs_copy, cfg)
    assert any("duplicate usage" in q[2] for q in d.quarantine)


def test_non_numeric_usage_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "usage_monthly.csv", "2025-12-01,T01,R04,", "2025-12-01,T01,R04,x")
    d = load_all(inputs_copy, cfg)
    assert any("not a whole number" in q[2] for q in d.quarantine)


def test_capability_level_out_of_range_excludes_the_tool_from_overlap(inputs_copy, cfg):
    edit(inputs_copy / "capabilities.csv", "T04,contact_enrichment,2", "T04,contact_enrichment,3")
    d = load_all(inputs_copy, cfg)
    assert "T04" not in d.caps and any(t == "T04" for t, _ in d.excluded_from_overlap)


def test_shares_that_do_not_add_to_one_exclude_the_tool(inputs_copy, cfg):
    edit(inputs_copy / "capabilities.csv", "T04,list_cleaning,1,0.15", "T04,list_cleaning,1,0.40")
    d = load_all(inputs_copy, cfg)
    assert "T04" not in d.caps


def test_unknown_crm_link_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "tools.csv", ",writes,true,false,R17", ",syncs,true,false,R17")
    d = load_all(inputs_copy, cfg)
    assert any("crm_link" in q[2] for q in d.quarantine)


def test_rep_id_missing_from_reps_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "users.csv", "R20,", "R99,")
    d = load_all(inputs_copy, cfg)
    assert any("reps.csv" in q[2] for q in d.quarantine)


def test_leaver_without_date_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "users.csv", ",left,2026-03-20", ",left,")
    d = load_all(inputs_copy, cfg)
    assert any("left_date" in q[2] for q in d.quarantine)


def test_missing_config_file_is_a_clear_message(tmp_path):
    with pytest.raises(AuditError, match="Config file not found"):
        load_config(tmp_path / "nope.yaml")


def test_a_usage_export_cut_off_before_the_last_month_stops_the_run(inputs_copy, cfg):
    p = inputs_copy / "usage_monthly.csv"
    p.write_text("".join(l for l in p.read_text(encoding="utf-8").splitlines(True) if not l.startswith("2026-11")), encoding="utf-8")
    with pytest.raises(AuditError, match="export looks cut off"):
        load_all(inputs_copy, cfg)


def test_a_small_gap_in_the_last_month_is_only_a_warning(inputs_copy, cfg):
    p = inputs_copy / "usage_monthly.csv"
    lines = p.read_text(encoding="utf-8").splitlines(True)
    drop = [i for i, l in enumerate(lines) if l.startswith("2026-11")][:5]
    p.write_text("".join(l for i, l in enumerate(lines) if i not in drop), encoding="utf-8")
    d = load_all(inputs_copy, cfg)
    assert any("no usage row" in w for w in d.warnings)


def test_an_absurd_price_is_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", ",per_seat_month,75.00,", ",per_seat_month,75000000.00,")
    d = load_all(inputs_copy, cfg)
    assert any("above the limit" in q[2] for q in d.quarantine) and "T01" not in d.contracts


def test_an_absurd_flat_fee_and_notice_period_are_quarantined(inputs_copy, cfg):
    edit(inputs_copy / "contracts.csv", ",flat_year,24000.00,", ",flat_year,24000000.00,")
    edit(inputs_copy / "contracts.csv", ",90,true,5,", ",9000,true,5,")
    d = load_all(inputs_copy, cfg)
    reasons = [q[2] for q in d.quarantine]
    assert any("above the limit" in r for r in reasons) and any("notice_days out of range" in r for r in reasons)
