import csv
import re

import pytest
from helpers import ROOT, fresh_build

from redline import gen_scenarios as gs
from redline import numeric
from redline.context import load_deal_table
from redline.parse import parse_agreement
from redline.playbook import load_playbook
from redline.text import normal_form


def rows(path):
    return list(csv.DictReader(open(path, newline="")))


def test_36_contracts_for_open_deals(built):
    files = sorted((built["build"] / "inputs" / "contracts").glob("*.md"))
    deals = load_deal_table(ROOT)
    assert len(files) == 36
    for f in files:
        d = deals[f.stem]
        assert d["outcome"] == "open" and d["stage"] in ("Negotiation", "Proposal")
        assert f.stem in f.read_text()


def test_every_contract_parses_into_clauses(built):
    for f in (built["build"] / "inputs" / "contracts").glob("*.md"):
        assert len(parse_agreement(f.read_text()).clauses) >= 12


def test_answer_key_covers_every_kind_of_planted_problem(built):
    key = rows(built["build"] / "answer" / "planted_changes.csv")
    types = {r["type"] for r in key}
    assert {"numeric", "words", "structural", "hidden", "split", "harmless", "adversarial"} <= types
    kinds = {r["kind"] for r in key}
    assert {"modified", "added", "deleted", "clause_added", "clause_deleted", "document"} <= kinds
    assert len({r["scenario"] for r in key}) >= 80
    assert sum(1 for r in key if r["type"] == "adversarial") >= 3


def test_every_planted_quote_is_in_its_contract(built):
    missing = []
    for r in rows(built["build"] / "answer" / "planted_changes.csv"):
        if r["kind"] in ("clause_deleted",):
            continue
        text = normal_form((built["build"] / "inputs" / "contracts" / f"{r['deal_id']}.md").read_text())
        if normal_form(r["quote"]) not in text and r["kind"] != "deleted":
            missing.append(r["planted_id"])
    assert not missing


def test_instruction_lines_are_in_at_least_three_contracts(built):
    from agentkit.guard import find_instruction_like
    n = sum(1 for f in (built["build"] / "inputs" / "contracts").glob("*.md") if find_instruction_like(f.read_text()))
    assert n >= 3


def test_generation_is_deterministic(built, tmp_path):
    b2, _ = fresh_build(tmp_path)
    for name in ("answer/planted_changes.csv", "answer/cosmetic_edits.csv", "inputs/template/standard_agreement.md"):
        assert (b2 / name).read_bytes() == (built["build"] / name).read_bytes()
    a = sorted(p.name for p in (b2 / "inputs" / "contracts").glob("*.md"))
    assert a == sorted(p.name for p in (built["build"] / "inputs" / "contracts").glob("*.md"))
    for n in a[:6]:
        assert (b2 / "inputs" / "contracts" / n).read_bytes() == (built["build"] / "inputs" / "contracts" / n).read_bytes()


def test_cosmetic_edits_are_logged_for_every_contract(built):
    key = rows(built["build"] / "answer" / "cosmetic_edits.csv")
    assert {r["deal_id"] for r in key} == {f.stem for f in (built["build"] / "inputs" / "contracts").glob("*.md")}
    assert {"spelling", "number_style", "typo", "clause_moved", "defined_term_rename"} <= {r["edit"] for r in key}


@pytest.mark.parametrize("deal", [{"deal_id": "D1", "amount_eur": 5000, "country": "Germany", "account": "x"},
                                  {"deal_id": "D2", "amount_eur": 250000, "country": "Spain", "account": "x"},
                                  {"deal_id": "D3", "amount_eur": 40000, "country": "Poland", "account": "x"}])
def test_catalogue_expectations_match_the_playbook_for_numeric_scenarios(deal):
    pb = load_playbook(__import__("helpers").HERE / "playbook.yaml")
    checked = 0
    for s in gs.catalogue():
        if s.type not in ("numeric", "words") or s.id == "cap_deleted":
            continue
        doc = gs.apply_scenarios([s], deal)
        p = doc.planted[0]
        c = doc.get(p["clause_id"])
        sentence = next(x for line in c["lines"] for x in re.split(r"(?<=\.)\s+", line) if p["quote"] in x)
        f = numeric.strictest(numeric.findings(pb, p["clause_id"], sentence, deal))
        assert f is not None, s.id
        assert (f.outcome, f.approver, f.position_id) == (p["expected_outcome"], p["expected_approver"] or None, p["expected_position"]) or \
            (f.outcome == "standard" and p["expected_outcome"] == "standard" and f.position_id == p["expected_position"]), (s.id, f, p)
        checked += 1
    assert checked >= 30


def test_catalogue_scenarios_apply_cleanly_alone_and_leave_the_template_untouched():
    deal = {"deal_id": "D1", "amount_eur": 30000, "country": "France", "account": "x"}
    from redline import gen_template
    for s in gs.catalogue():
        gs.apply_scenarios([s], deal)
    assert gen_template.CLAUSES[0][2][1] == "Each invoice is payable within 30 days of the invoice date."
