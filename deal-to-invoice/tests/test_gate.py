from d2ilib.gate import check_data, needs_vat_id, vat_id_well_formed
from helpers import fresh


def reasons(billing, quote, lines, country="France", cfg=None):
    cfg = cfg or fresh()[0]
    return [f.reason for f in check_data("D1", country, billing, quote, lines, cfg)]


def test_clean_deal_passes():
    cfg, b, q, l = fresh()
    assert check_data("D1", "France", b, q, l, cfg) == []


def test_each_blank_fails_with_its_own_reason_and_role():
    cfg, b, q, l = fresh()
    b["legal_entity"] = ""
    b["billing_contact_email"] = "not-an-email"
    b["vat_id"] = ""
    fails = check_data("D1", "France", b, q, l, cfg)
    assert [f.reason for f in fails] == ["no_legal_entity", "no_billing_contact", "no_vat_id"]
    assert [f.owner_role for f in fails] == ["finance_ops", "account_manager", "finance_ops"]


def test_vat_id_needed_only_for_other_eu_countries():
    cfg = fresh()[0]
    assert needs_vat_id("France", cfg) and not needs_vat_id("Germany", cfg) and not needs_vat_id("United Kingdom", cfg)
    _, b, q, l = fresh()
    b["vat_id"] = ""
    assert reasons(b, q, l, country="Germany") == []
    assert reasons(b, q, l, country="United Kingdom") == []


def test_vat_format():
    cfg = fresh()[0]
    assert vat_id_well_formed("FR123456789", "France", cfg)
    assert not vat_id_well_formed("DE123456789", "France", cfg)      # wrong prefix
    assert not vat_id_well_formed("FR12", "France", cfg)              # too short
    assert not vat_id_well_formed("FR12345678901234", "France", cfg)  # too long


def test_po_required_but_blank():
    _, b, q, l = fresh()
    b["po_required"] = "true"
    assert reasons(b, q, l) == ["no_po_number"]
    b["po_number"] = "PO-1"
    assert reasons(b, q, l) == []


def test_lines_that_do_not_add_up():
    _, b, q, l = fresh()
    l[0]["unit_price"] = "11.00"          # line value still says 1200
    assert reasons(b, q, l) == ["lines_do_not_add_up"]
    _, b, q, l = fresh()
    q["total_contract_value_eur"] = "13200.50"
    assert reasons(b, q, l) == ["lines_do_not_add_up"]
    _, b, q, l = fresh()
    q["total_contract_value_eur"] = "13200.01"   # exactly at the tolerance: passes
    assert reasons(b, q, l) == []
    q["total_contract_value_eur"] = "13200.02"
    assert reasons(b, q, l) == ["lines_do_not_add_up"]


def test_quote_level_discount_is_part_of_the_total():
    _, b, q, l = fresh()
    q["quote_level_discount_pct"] = "10"
    q["total_contract_value_eur"] = "11880.00"
    assert reasons(b, q, l) == []


def test_currency_mismatch_and_unsupported():
    _, b, q, l = fresh()
    b["billing_currency"] = "USD"
    assert reasons(b, q, l) == ["currency_unsupported_or_mismatch"]
    _, b, q, l = fresh()
    q["currency"] = b["billing_currency"] = "GBP"
    assert reasons(b, q, l) == ["currency_unsupported_or_mismatch"]


def test_blank_payment_terms_term_and_frequency_are_not_guessed():
    _, b, q, l = fresh()
    q["payment_terms_days"] = ""
    l[0]["term_months"] = ""
    l[1]["billing_frequency"] = ""
    assert reasons(b, q, l) == ["no_payment_terms", "no_term", "no_billing_frequency"]


def test_frequency_conflicts():
    _, b, q, l = fresh()
    l[1]["billing_frequency"] = "monthly"
    assert reasons(b, q, l) == ["billing_frequency_conflict"]
    _, b, q, l = fresh()
    b["billing_frequency"] = "quarterly"
    assert reasons(b, q, l) == ["billing_frequency_conflict"]
    _, b, q, l = fresh()
    b["billing_frequency"] = ""     # a blank record is not a conflict
    assert reasons(b, q, l) == []


def test_unreadable_number_fails_instead_of_crashing():
    _, b, q, l = fresh()
    l[0]["quantity"] = "ten"
    assert reasons(b, q, l) == ["lines_do_not_add_up"]
