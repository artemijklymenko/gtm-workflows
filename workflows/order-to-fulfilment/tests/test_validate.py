import copy
from datetime import timedelta

import pytest
from helpers import T0, cfg, drive, ev, make, paid, payload, people

from fulfil.printspec import build_payload
from fulfil.validate import apply_fixes, name_case_is_safe, title_case_name, validate

C = cfg()


def codes(doc, **kw):
    return [f.code for f in validate(doc, C, kw.pop("payments", ()), kw.pop("available", None), kw.pop("known", None), kw.pop("override", False))]


def with_(path, value, doc=None):
    d = copy.deepcopy(doc or payload())
    node = d
    parts = path.split(".")
    for p in parts[:-1]:
        node = node[int(p)] if isinstance(node, list) else node[p]
    node[int(parts[-1]) if isinstance(node, list) else parts[-1]] = value
    return d


def test_clean_order_has_no_failures():
    assert codes(payload(), payments=[{"payment_id": "P1", "amount_eur": 26.7}], known={"A0001"}) == []


def test_postcode_missing_or_placeholder():
    for pc in ["", " ", "n/a", "-", "TBC", "tbc", "none", "0"]:
        assert "ADDR_POSTCODE_MISSING" in codes(with_("ship_to.postcode", pc)), pc


def test_postcode_present_passes():
    assert "ADDR_POSTCODE_MISSING" not in codes(with_("ship_to.postcode", "20095"))


def test_country_not_shipped():
    for country in ["Brazil", "Japan", "", "Atlantis"]:
        assert "COUNTRY_NOT_SHIPPED" in codes(with_("ship_to.country", country)), country


def test_non_eu_needs_customs_fields():
    d = payload(country="United Kingdom")
    assert "CUSTOMS_MISSING" in codes(d)
    d["customs"] = {"declared_value_eur": 26.7, "tariff_code": "850219", "contact_role": "Facilities manager"}
    assert "CUSTOMS_MISSING" not in codes(d)
    d["customs"]["tariff_code"] = "  "
    assert "CUSTOMS_MISSING" in codes(d)


def test_eu_destination_does_not_need_customs():
    assert "CUSTOMS_MISSING" not in codes(payload(country="France"))


def test_name_length_boundary():
    for n, expected in [(27, False), (28, False), (29, True), (45, True)]:
        d = with_("lines.0.personalisation.0.name", "x" * n)
        assert ("NAME_TOO_LONG" in codes(d)) == expected, n


def test_name_length_is_measured_after_trim():
    assert "NAME_TOO_LONG" not in codes(with_("lines.0.personalisation.0.name", "  " + "x" * 28 + "  "))


def test_role_line_too_long():
    assert "NAME_TOO_LONG" in codes(with_("lines.0.personalisation.0.role_line", "r" * 33))


def test_name_too_long_row_proposes_a_shorter_name():
    f = [f for f in validate(with_("lines.0.personalisation.0.name", "Maximiliana-Josephine Brandvoldsson-Ketterman"), C) if f.code == "NAME_TOO_LONG"][0]
    assert len(f.params["proposal"]) <= 28 and f.params["n"] > 28


def test_photo_ref_missing():
    for ref in ["", "  ", "TBC", "n/a", "-", "none"]:
        assert "PHOTO_REF_MISSING" in codes(with_("lines.0.personalisation.1.photo_ref", ref)), ref


def test_personalisation_count_must_match_quantity():
    d = payload(qty=3)
    d["lines"][0]["personalisation"].pop()
    assert "PERSONALISATION_COUNT" in codes(d)
    d2 = payload(qty=3)
    d2["lines"][0]["personalisation"] += people(1, 9)
    assert "PERSONALISATION_COUNT" in codes(d2)


def test_staff_number_format():
    for v in ["12 345", "A#1", "12345678901", ""]:
        assert "STAFF_NO_FORMAT" in codes(with_("lines.0.personalisation.0.staff_no", v)), v


def test_staff_number_with_hyphen_and_letters_is_valid():
    assert "STAFF_NO_FORMAT" not in codes(with_("lines.0.personalisation.0.staff_no", "T-104"))


def test_duplicate_staff_number_in_one_line():
    assert "DUPLICATE_STAFF_NO" in codes(with_("lines.0.personalisation.1.staff_no", "00001"))


def test_quantity_must_be_a_whole_number_in_range():
    for q in [0, -3, 501, "12", 2.5, None, True, [3]]:
        assert "QTY_OUT_OF_RANGE" in codes(with_("lines.0.qty", q)), q


def test_quantity_bounds_are_inclusive():
    for q in [1, 3, 500]:
        assert "QTY_OUT_OF_RANGE" not in codes(payload(qty=q)), q


def test_out_of_stock_uses_the_stock_callback_and_the_override():
    d = payload(qty=2, terminals=5)
    assert "OUT_OF_STOCK" in codes(d, available=lambda sku: 4)
    assert "OUT_OF_STOCK" not in codes(d, available=lambda sku: 5)
    assert "OUT_OF_STOCK" not in codes(d, available=lambda sku: 0, override=True)


def test_payment_rules():
    d = payload(qty=3)
    pay = lambda *a: [{"payment_id": f"P{i}", "amount_eur": x} for i, x in enumerate(a)]
    assert codes(d, payments=pay(26.70)) == []
    assert "PAYMENT_AMOUNT_MISMATCH" in codes(d, payments=pay(20.0))
    assert "PAYMENT_AMOUNT_MISMATCH" in codes(d, payments=pay(30.0))
    assert "DOUBLE_PAYMENT" in codes(d, payments=pay(26.70, 26.70))
    assert codes(d, payments=pay(20.0, 6.70)) == []
    assert codes(d, payments=pay(26.705)) == []


def test_unknown_account_is_flagged_but_guest_is_fine():
    assert "ACCOUNT_NOT_FOUND" in codes(with_("customer_ref", "A9999"), known={"A0001"})
    assert "ACCOUNT_NOT_FOUND" not in codes(with_("customer_ref", None), known={"A0001"})


def test_unreadable_shapes_become_a_reason_not_a_crash():
    for d in ({"lines": "abc"}, {"ship_to": "x"}, {"ship_to": {"country": "Germany", "postcode": "1"}, "lines": [5]}, {"ship_to": {"country": "Germany", "postcode": "1"}, "lines": [{"line_no": 1, "sku": "NOPE", "qty": 1}]},
              {"ship_to": {"country": "Germany", "postcode": "1"}, "lines": [{"line_no": 1, "sku": "BADGE-STD", "qty": 1, "personalisation": "x"}]}):
        assert "VALIDATION_ERROR" in codes(d)


def test_one_bad_order_does_not_stop_the_others(tmp_path):
    pipe, store, _ = make(tmp_path)
    bad = payload()
    bad["lines"] = "abc"
    good = payload()
    drive(pipe, [ev("BAD", "order_created", T0, bad), paid("BAD", T0, bad["total_eur"]), ev("GOOD", "order_created", T0, good), paid("GOOD", T0, good["total_eur"])], days=1)
    assert store.one("SELECT state FROM orders WHERE order_id='BAD'")["state"] == "held"
    assert store.one("SELECT code FROM exceptions WHERE order_id='BAD'")["code"] == "VALIDATION_ERROR"
    assert store.one("SELECT state FROM orders WHERE order_id='GOOD'")["state"] != "held"
    assert store.one("SELECT COUNT(*) n FROM lines WHERE order_id='BAD'")["n"] == 0


# ---- safe fixes
def fixed(doc):
    return apply_fixes(doc, C)


def test_trim_whitespace_everywhere_and_logged():
    d = with_("ship_to.city", "  Hamburg ")
    d2, fx = fixed(d)
    assert d2["ship_to"]["city"] == "Hamburg"
    assert fx[0]["rule"] == "trim_whitespace" and fx[0]["before"] == "  Hamburg " and fx[0]["after"] == "Hamburg" and fx[0]["field"] == "ship_to.city"


def test_country_names_are_normalised():
    for raw, canon in [("UK", "United Kingdom"), ("Deutschland", "Germany"), (" holland ", "Netherlands"), ("espana", "Spain"), ("Germany", "Germany")]:
        d2, _ = fixed(with_("ship_to.country", raw))
        assert d2["ship_to"]["country"] == canon, raw


def test_unknown_country_is_left_alone_for_the_rule_to_flag():
    d2, _ = fixed(with_("ship_to.country", "Atlantis"))
    assert d2["ship_to"]["country"] == "Atlantis"


def test_postcode_is_upper_cased():
    d2, _ = fixed(with_("ship_to.postcode", "sw1a 1aa"))
    assert d2["ship_to"]["postcode"] == "SW1A 1AA"


def test_all_caps_or_all_lower_names_are_title_cased():
    for raw, want in [("ANNA KOWALSKA", "Anna Kowalska"), ("anna van der berg", "Anna van der Berg"), ("JEAN-LUC PICARD", "Jean-Luc Picard")]:
        d2, fx = fixed(with_("lines.0.personalisation.0.name", raw))
        assert d2["lines"][0]["personalisation"][0]["name"] == want
        assert any(f["rule"] == "title_case_name" and f["applied"] == 1 for f in fx)


def test_names_that_would_be_mangled_are_left_alone_and_logged_as_skipped():
    for raw in ["RUAIRI O'BRANDT", "KIRSTEN MCVALE", "ANNA MACLORE", "mcdonald", "JOSS 2ND"]:
        d2, fx = fixed(with_("lines.0.personalisation.0.name", raw))
        assert d2["lines"][0]["personalisation"][0]["name"] == raw
        assert any(f["rule"] == "title_case_name" and f["applied"] == 0 for f in fx)
        assert not name_case_is_safe(raw)


def test_mixed_case_name_is_not_touched():
    d2, fx = fixed(with_("lines.0.personalisation.0.name", "Anna McKay"))
    assert d2["lines"][0]["personalisation"][0]["name"] == "Anna McKay" and fx == []


def test_a_name_that_is_too_long_is_never_shortened_silently():
    long = "Maximiliana-Josephine Brandvoldsson-Ketterman"
    d2, _ = fixed(with_("lines.0.personalisation.0.name", long))
    assert d2["lines"][0]["personalisation"][0]["name"] == long


def test_fixes_are_idempotent_and_do_not_mutate_the_input():
    d = with_("ship_to.city", " Kiel ")
    before = copy.deepcopy(d)
    d2, _ = fixed(d)
    d3, fx3 = fixed(d2)
    assert d == before and d3 == d2 and fx3 == []


def test_title_case_helper_keeps_particles_lower():
    assert title_case_name("MARA DE LA VEGA", set(C["validation"]["name_particles"])) == "Mara de la Vega"


def test_blocking_exception_keeps_the_order_out_of_the_queue(tmp_path):
    pipe, store, _ = make(tmp_path)
    d = with_("ship_to.postcode", "")
    drive(pipe, [ev("O1", "order_created", T0, d), paid("O1", T0, d["total_eur"])], days=2)
    assert store.one("SELECT state FROM orders")["state"] == "held"
    assert store.one("SELECT COUNT(*) n FROM lines")["n"] == 0
    assert store.one("SELECT COUNT(*) n FROM batches WHERE n_lines>0")["n"] == 0


def test_exception_rows_carry_owner_code_and_fix(tmp_path):
    pipe, store, _ = make(tmp_path)
    d = with_("ship_to.postcode", "")
    drive(pipe, [ev("O1", "order_created", T0, d), paid("O1", T0, d["total_eur"])], days=1)
    row = store.one("SELECT * FROM exceptions")
    assert (row["code"], row["owner"], row["blocking"]) == ("ADDR_POSTCODE_MISSING", "customer", 1)
    assert "postcode" in row["suggested_fix"] and "Test Account" in row["detail"]


def test_print_spec_refuses_data_it_cannot_print():
    d = payload(qty=2)
    del d["lines"][0]["personalisation"][0]["name"]
    with pytest.raises(KeyError):
        build_payload("O1", d, d["lines"][0], 1, C)


# ---- postcode shape
def test_every_country_the_vendor_ships_to_has_a_postcode_shape():
    c = cfg()["validation"]
    assert set(c["ship_countries"]) == set(c["postcode_formats"])


def test_the_example_in_each_postcode_shape_passes_its_own_shape():
    import re
    for country, f in cfg()["validation"]["postcode_formats"].items():
        assert re.match(f["pattern"], f["example"]), country


def test_postcodes_of_the_wrong_shape_are_caught_for_each_country():
    import re
    for country, f in cfg()["validation"]["postcode_formats"].items():
        good = f["example"]
        for bad in (good[:-1], good + "0", "12", "ABCDE"):
            if re.match(f["pattern"], bad):
                continue
            doc = with_("ship_to.country", country)
            doc = {**doc, "ship_to": {**doc["ship_to"], "country": country, "postcode": bad}}
            doc["customs"] = {"declared_value_eur": 1, "tariff_code": "x", "contact_role": "y"}
            assert "ADDR_POSTCODE_FORMAT" in codes(doc), (country, bad)
            assert "ADDR_POSTCODE_MISSING" not in codes(doc)


def test_the_postcodes_the_generator_makes_pass_the_shape_for_every_country():
    import random
    from fulfil.gen_inputs import postcode
    rng = random.Random(7)
    for country in cfg()["validation"]["ship_countries"]:
        for _ in range(200):
            doc = payload(country=country)
            doc["ship_to"]["postcode"] = postcode(rng, country)
            doc["customs"] = {"declared_value_eur": 1, "tariff_code": "x", "contact_role": "y"}
            assert "ADDR_POSTCODE_FORMAT" not in codes(doc), (country, doc["ship_to"]["postcode"])


def test_a_lower_case_postcode_is_fixed_before_the_shape_is_checked():
    from fulfil.validate import apply_fixes
    doc = payload(country="United Kingdom")
    doc["ship_to"]["postcode"] = "ls1 4ap"
    doc["customs"] = {"declared_value_eur": 1, "tariff_code": "x", "contact_role": "y"}
    fixed, fixes = apply_fixes(doc, cfg())
    assert fixes and "ADDR_POSTCODE_FORMAT" not in codes(fixed)


def test_the_postcode_shape_failure_names_the_country_and_an_example():
    doc = payload(country="Germany")
    doc["ship_to"]["postcode"] = "2009"
    f = [x for x in validate(doc, cfg()) if x.code == "ADDR_POSTCODE_FORMAT"][0]
    assert f.params["country"] == "Germany" and f.params["example"] == "20095" and f.params["value"] == "2009"
