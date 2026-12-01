import csv
from pathlib import Path

from d2ilib.config import REPO_ROOT, load_config
from d2ilib.crm import invoiceable_deals, load_crm, scope_counts, scope_deals
from d2ilib.generate_inputs import ANSWER_FILE, FILES, generate
from d2ilib.inputs import RecordStore, load_inputs

HERE = Path(__file__).resolve().parent.parent


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def make(tmp_path, cfg=None, name="a"):
    cfg = cfg or load_config()
    generate(cfg, tmp_path / name / "inputs", tmp_path / name / "answer")
    return tmp_path / name


def test_scope_is_every_closed_won_deal_in_the_window_and_35_of_them_have_an_accepted_quote():
    cfg = load_config()
    crm = load_crm(cfg)
    assert len(scope_deals(crm, cfg)) == 126 and len(invoiceable_deals(crm, cfg)) == 35
    c = scope_counts(crm, cfg)
    assert c["won_all"] == 161 and c["won_in_window"] == c["in_scope"] == 126 and c["with_accepted_quote"] == 35
    assert c["no_quote_at_all"] + c["quote_not_accepted"] + c["with_accepted_quote"] == c["won_in_window"]
    assert c["before_window"] == 35


def test_close_times_cover_every_scope_deal_and_match_the_committed_file(tmp_path):
    cfg = load_config()
    a = make(tmp_path)
    times = {r["deal_id"]: r["closed_at"] for r in rows(a / "inputs" / FILES["close_times"])}
    assert len(times) == 126
    old = {r["deal_id"]: r["closed_at"] for r in rows(HERE / "inputs" / FILES["close_times"])}
    assert times == old


def test_same_seed_same_bytes(tmp_path):
    a, b = make(tmp_path, name="a"), make(tmp_path, name="b")
    for sub, name in [("inputs", n) for n in FILES.values()] + [("answer", ANSWER_FILE)]:
        assert (a / sub / name).read_bytes() == (b / sub / name).read_bytes()


def test_committed_files_are_what_the_generator_writes(tmp_path):
    a = make(tmp_path)
    for sub, name in [("inputs", n) for n in FILES.values()] + [("answer", ANSWER_FILE)]:
        assert (a / sub / name).read_bytes() == (HERE / sub / name).read_bytes(), name


def test_different_seed_changes_the_gaps(tmp_path):
    cfg = load_config()
    cfg["generator"]["seed"] = 8
    b = make(tmp_path, cfg, "b")
    a = make(tmp_path, name="a")
    assert (a / "answer" / ANSWER_FILE).read_bytes() != (b / "answer" / ANSWER_FILE).read_bytes()


def test_one_billing_row_per_customer_and_gaps_are_real_blanks(tmp_path):
    a = make(tmp_path)
    billing = rows(a / "inputs" / FILES["billing"])
    customers = rows(REPO_ROOT / "data/out/customers.csv")
    assert {r["customer_id"] for r in billing} == {c["customer_id"] for c in customers}
    ans = rows(a / "answer" / ANSWER_FILE)
    by_cust = {r["customer_id"]: r for r in billing}
    for r in ans:
        if r["kind"] == "no_legal_entity":
            assert by_cust[r["customer_id"]]["legal_entity"] == ""
        if r["kind"] == "no_po_number":
            assert by_cust[r["customer_id"]]["po_required"] == "true" and by_cust[r["customer_id"]]["po_number"] == ""


def test_every_gap_has_a_correction_and_undetectable_ones_are_marked(tmp_path):
    a = make(tmp_path)
    corr = rows(a / "inputs" / FILES["corrections"])
    keys = {(c["scope"], c["key"]) for c in corr}
    for r in rows(a / "answer" / ANSWER_FILE):
        if r["kind"].startswith("lines_") or r["kind"] in ("no_term", "no_billing_frequency"):
            assert ("crm", r["quote_id"]) in keys
        else:
            assert ("billing", r["customer_id"]) in keys
        assert (r["detectable_by_gate"] == "no") == (r["expected_reason"] == "")


def test_at_most_one_edit_per_quote_and_only_in_scope(tmp_path):
    cfg = load_config()
    a = make(tmp_path)
    edits = rows(a / "inputs" / FILES["edits"])
    crm = load_crm(cfg)
    quotes = [e["quote_id"] for e in edits]
    assert len(quotes) == len(set(quotes))
    scope_quotes = {crm.quote_by_deal[d]["quote_id"] for d in invoiceable_deals(crm, cfg)}
    assert set(quotes) <= scope_quotes


def test_baseline_covers_every_deal_and_respects_the_floor(tmp_path):
    cfg = load_config()
    a = make(tmp_path)
    base = rows(a / "inputs" / FILES["baseline"])
    assert len(base) == 35
    assert min(int(b["lag_days"]) for b in base) >= cfg["generator"]["baseline"]["min_days"]


def test_natural_payment_term_gaps_are_corrected_but_not_in_the_answer_file(tmp_path):
    a = make(tmp_path)
    corr = [c for c in rows(a / "inputs" / FILES["corrections"]) if c["scope"] == "crm_quote"]
    assert {c["key"] for c in corr} == {"Q0111", "Q0131"}
    assert not any(r["quote_id"] in ("Q0111", "Q0131") and r["kind"] == "no_payment_terms" for r in rows(a / "answer" / ANSWER_FILE))


def test_record_store_applies_edits_then_corrections():
    cfg = load_config()
    crm, inp = load_crm(cfg), load_inputs(cfg)
    store = RecordStore(crm, inp, cfg)
    e = inp.edits[0]
    assert [l for l in store.lines(e["quote_id"]) if l["line_number"] == e["line_number"]][0][e["field"]] == e["value"]
    deal = [d for d, q in crm.quote_by_deal.items() if q["quote_id"] == e["quote_id"]][0]
    reason = {"unit_price": "lines_do_not_add_up", "billing_frequency": "no_billing_frequency", "term_months": "no_term"}[e["field"]]
    assert store.fix(deal, reason) >= 1
    assert [l for l in store.lines(e["quote_id"]) if l["line_number"] == e["line_number"]][0][e["field"]] != e["value"]
    assert crm.lines[e["quote_id"]][0] is not store.lines(e["quote_id"])[0]   # the shared data is never mutated
