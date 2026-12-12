from fulfil.printspec import COLUMNS, build_payload, line_key, payload_hash, rows_for

from helpers import cfg, payload

C = cfg()


def test_one_row_per_badge_plus_the_line_row():
    d = payload(qty=7)
    p = build_payload("O1", d, d["lines"][0], 1, C)
    assert len(p["badges"]) == 7
    rows = rows_for(p, "2026-09-01")
    assert [r["row_type"] for r in rows] == ["LINE"] + ["BADGE"] * 7


def test_badge_rows_hold_the_exact_print_fields_and_a_preview():
    d = payload(qty=2)
    p = build_payload("O1", d, d["lines"][0], 1, C)
    b = rows_for(p, "2026-09-01")[1]
    assert (b["name_line"], b["role_line"], b["staff_no"], b["photo_ref"], b["template"]) == ("Person Number1", "Technician", "00001", "ph/0001/0001.jpg", "STD-86x54")
    assert b["preview"] == "O1 L1 badge 1/2: Person Number1 | Technician | no. 00001 | ph/0001/0001.jpg | STD-86x54"
    assert set(b) <= set(COLUMNS)


def test_name_and_role_fit_the_template_limits_after_validation():
    d = payload(qty=3)
    p = build_payload("O1", d, d["lines"][0], 1, C)
    assert all(len(b["name_line"]) <= 28 and len(b["role_line"]) <= 32 for b in p["badges"])


def test_terminal_line_has_no_badge_rows():
    d = payload(qty=1, terminals=4)
    p = build_payload("O1", d, d["lines"][1], 1, C)
    assert p["kind"] == "terminal" and p["badges"] == [] and len(rows_for(p, "2026-09-01")) == 1


def test_key_names_order_line_and_revision():
    assert line_key("SO-10001", 2, 3) == "SO-10001:2:r3"


def test_payload_hash_changes_with_any_print_field():
    d = payload(qty=2)
    h1 = payload_hash(build_payload("O1", d, d["lines"][0], 1, C))
    d["lines"][0]["personalisation"][1]["staff_no"] = "99999"
    assert payload_hash(build_payload("O1", d, d["lines"][0], 1, C)) != h1


def test_customs_block_is_only_sent_outside_the_eu():
    d = payload(qty=1, country="Germany")
    d["customs"] = {"declared_value_eur": 1, "tariff_code": "1", "contact_role": "x"}
    assert build_payload("O1", d, d["lines"][0], 1, C)["customs"] is None
    d["ship_to"]["country"] = "Norway"
    assert build_payload("O1", d, d["lines"][0], 1, C)["customs"]["tariff_code"] == "1"
