from datetime import date

import pytest
from conftest import HERE
from partneraudit.config import customer_accounts, load_products, load_yaml
from partneraudit.mechanical import Reference, check_names, check_prices, check_retired, check_state

RB = load_yaml(HERE / "inputs" / "rulebook.yaml", "rulebook.yaml")
ACCOUNTS = customer_accounts()


def ref(register=None, permissions=None):
    return Reference(load_products(), RB, register or {}, permissions or {}, ACCOUNTS)


REF = ref()
DP = RB["parameters"]["statements"]["dp"]
ROI = RB["parameters"]["statements"]["roi"]


@pytest.mark.parametrize("text", ["The Business tier is available at EUR 19 per seat per month.", "Enterprise tier from EUR 30 per seat and month.",
                                  "The standard onboarding package is offered for EUR 2,500.", "Der Business-Tarif ist für 19 EUR pro Platz und Monat erhältlich.",
                                  "Livello Business a 19 EUR per postazione al mese.", "Advanced Analytics costs EUR 500 per month.", "Team tier at EUR 12 per seat."])
def test_price_other_than_list_is_a_finding(text):
    assert check_prices(text, REF)[0]["rule_id"] == "C01"


@pytest.mark.parametrize("text", ["The Business tier lists at EUR 24.00 per seat per month.", "Der Business-Tarif kostet laut Liste 24,00 EUR pro Platz und Monat.",
                                  "Fixed-fee review workshops for planning teams start at EUR 3,500.", "A discount of 15% off list is available for annual billing.",
                                  "Advanced Analytics is EUR 6,000 per year.", "The standard onboarding package is EUR 4,500.", "Business tier at the list price of EUR 24.00; set-up workshop EUR 3,500.",
                                  "Annual billing earns 10% off the published list price.", "No price here at all."])
def test_list_prices_discounts_and_partner_fees_are_not_findings(text):
    assert check_prices(text, REF) == []


def test_price_check_uses_the_shared_product_file():
    prices = {p["name"]: p["price"] for p in load_products()}
    assert prices["Platform Business"] == 24.0 and REF.tier_price["business"] == 24.0 and REF.onboarding == [4500.0, 15000.0]


def test_percent_off_without_a_list_word_and_with_a_new_price_is_still_checked():
    assert check_prices("The Business tier is EUR 19 per seat, 20% off.", REF)


@pytest.mark.parametrize("text", ["The Platform Premium tier suits large planning teams.", "Nethbrook Pro includes advanced rostering.", "The Starter tier from Nethbrook is a fit.",
                                  "Livello Starter per team piccoli.", "Platform Updates are announced every quarter."])
def test_wrong_product_or_tier_names(text):
    assert check_names(text, REF)[0]["rule_id"] == "C04"


@pytest.mark.parametrize("text", ["The Premium Support add-on and the Advanced Analytics add-on can be added to any tier.", "Platform Business is the middle tier.",
                                  "Nethbrook Premium Support is an add-on.", "The planning team is based in Spain."])
def test_published_names_are_fine(text):
    assert check_names(text, REF) == []


@pytest.mark.parametrize("text", ["The Classic Planner view lets planners drag shifts.", "Screenshot of the planning board, version 3.2.", "Bildschirmfoto der Planungstafel, Version 4.9.",
                                  "Captura del tablero, versión 2.0.", "Shift Board v1 is still available."])
def test_retired_features_and_old_screenshots(text):
    assert check_retired(text, REF)[0]["rule_id"] == "C08"


@pytest.mark.parametrize("text", ["Screenshot of the planning board, version 5.4.", "Screenshot, version 5.0.", "Version 3 was released years ago."])
def test_current_screenshots_are_fine(text):
    assert check_retired(text, REF) == []


CERT = "Partner P-1 is a Nethbrook Certified Partner."


def test_certified_wording_with_no_register_row_is_a_finding():
    assert [f["rule_id"] for f in check_state("P-1", "home", CERT, "en", date(2026, 6, 30), ref())] == ["C03"]


def test_certified_wording_in_date_is_fine_and_the_last_valid_day_counts():
    r = ref({"P-1": [(date(2025, 1, 1), date(2026, 7, 31))]})
    assert check_state("P-1", "home", CERT, "en", date(2026, 7, 31), r) == []
    assert check_state("P-1", "home", CERT, "en", date(2026, 8, 31), r)[0]["rule_id"] == "C03"


def test_a_renewal_row_clears_the_finding():
    r = ref({"P-1": [(date(2025, 1, 1), date(2026, 9, 15)), (date(2026, 11, 10), date(2028, 11, 9))]})
    months = [date(2026, 9, 30), date(2026, 10, 31), date(2026, 11, 30)]
    assert [bool(check_state("P-1", "home", CERT, "en", d, r)) for d in months] == [True, True, False]


@pytest.mark.parametrize("text", ["Nethbrook Zertifizierter Partner", "Nethbrook Partner Certificato", "Nethbrook Partner Certificado", "Certified Nethbrook Partner"])
def test_certified_wording_in_four_languages(text):
    assert check_state("P-1", "home", text, "en", date(2026, 6, 30), ref())[0]["rule_id"] == "C03"


def test_certified_consultants_is_not_certified_partner_wording():
    assert check_state("P-1", "home", "Two certified consultants work on every project.", "en", date(2026, 6, 30), ref()) == []


@pytest.mark.parametrize("lang", ["en", "it", "de", "es"])
def test_contact_form_needs_the_statement_in_the_page_language(lang):
    form = {"en": "Contact form: name, message.", "it": "Modulo di contatto: nome.", "de": "Kontaktformular: Name.", "es": "Formulario de contacto: nombre."}[lang]
    assert [f["rule_id"] for f in check_state("P-1", "contact", f"# C\n\n{form}", lang, date(2026, 6, 30), ref())] == ["C05"]
    assert check_state("P-1", "contact", f"# C\n\n{form}\n\n{DP[lang]}", lang, date(2026, 6, 30), ref()) == []


def test_statement_in_the_wrong_language_does_not_count():
    assert check_state("P-1", "contact", f"Contact form: name.\n\n{DP['de']}", "en", date(2026, 6, 30), ref())[0]["rule_id"] == "C05"


@pytest.mark.parametrize("lang,title", [("en", "ROI calculator"), ("it", "Calcolatore ROI"), ("de", "ROI-Rechner"), ("es", "Calculadora de ROI")])
def test_roi_calculator_needs_the_disclaimer(lang, title):
    assert [f["rule_id"] for f in check_state("P-1", "roi", f"# {title}\n\nInputs.", lang, date(2026, 6, 30), ref())] == ["C09"]
    assert check_state("P-1", "roi", f"# {title}\n\nInputs.\n\n{ROI[lang]}", lang, date(2026, 6, 30), ref()) == []


def test_a_page_that_mentions_roi_without_a_calculator_is_not_flagged():
    assert check_state("P-1", "news", "Article about ROI and planning.", "en", date(2026, 6, 30), ref()) == []


def test_customer_name_needs_a_permission_that_is_in_date():
    acc, name = ACCOUNTS[0]
    text = f"Reference project: {name}, shift planning."
    assert check_state("P-1", "customers", text, "en", date(2026, 6, 30), ref())[0]["anchor"] == acc
    r = ref(permissions={"P-1": [(acc, date(2025, 1, 1), date(2026, 8, 31))]})
    assert check_state("P-1", "customers", text, "en", date(2026, 8, 31), r) == []
    assert check_state("P-1", "customers", text, "en", date(2026, 9, 30), r)[0]["rule_id"] == "C07"


def test_a_permission_for_one_partner_does_not_cover_another():
    acc, name = ACCOUNTS[1]
    r = ref(permissions={"P-2": [(acc, date(2025, 1, 1), date(2027, 1, 1))]})
    assert check_state("P-1", "customers", f"Project for {name}.", "en", date(2026, 6, 30), r)


def test_customer_name_match_ignores_case_and_each_customer_is_reported_once():
    acc, name = ACCOUNTS[2]
    out = check_state("P-1", "customers", f"{name.upper()} and again {name}.", "en", date(2026, 6, 30), ref())
    assert len([f for f in out if f["rule_id"] == "C07"]) == 1


def test_every_quote_is_a_substring_of_the_page():
    text = f"# Contact\n\nContact form: name.\n\n{CERT}\n\nThe Business tier is EUR 19 per seat."
    for f in check_state("P-1", "contact", text, "en", date(2026, 6, 30), ref()) + check_prices(text, REF):
        assert f["quote"] in text
