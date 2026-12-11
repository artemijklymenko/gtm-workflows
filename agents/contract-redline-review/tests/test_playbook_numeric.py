import copy

import pytest
import yaml
from oracle import ORACLES, SENTENCES

from redline import numeric
from redline.playbook import Playbook, PlaybookError, load_playbook, validate_playbook

HERE = __import__("pathlib").Path(__file__).resolve().parent.parent
BIG = {"amount_eur": 500000, "country": "Germany"}
SMALL = {"amount_eur": 1000, "country": "Germany"}


@pytest.fixture(scope="module")
def pb():
    return load_playbook(HERE / "playbook.yaml")


def raw():
    return yaml.safe_load((HERE / "playbook.yaml").read_text())


def test_playbook_loads_and_covers_every_template_clause(pb):
    from redline import gen_template
    assert set(pb.clause_ids()) == set(c[0] for c in gen_template.CLAUSES)
    for cid, c in pb.clauses.items():
        assert c["standard"] and c["positions"], cid


def test_every_fallback_has_exact_wording_and_the_deal_owner_as_approver(pb):
    fallbacks = [p for _, p in pb.all_positions() if p["outcome"] == "fallback"]
    assert len(fallbacks) >= 12
    for p in fallbacks:
        assert p.get("wording") or p.get("wording_by_country")
        assert p["approver"] == "Deal owner"


def test_every_playbook_problem_is_listed_at_once():
    data = raw()
    data["clauses"]["fees_payment"]["numeric"][0]["bands"][0]["position"] = "nope"
    data["clauses"]["liability"]["positions"][1].pop("wording")
    data["clauses"]["liability"]["positions"][2]["approver"] = "Nobody"
    data["clauses"]["notices"]["positions"].append(copy.deepcopy(data["clauses"]["notices"]["positions"][0]))
    problems = validate_playbook(data)
    text = " ".join(problems)
    assert "nope" in text and "needs exact wording" in text and "Nobody" in text and "duplicated" in text


def test_missing_and_broken_playbook_files_stop_with_a_message(tmp_path):
    with pytest.raises(PlaybookError, match="not found"):
        load_playbook(tmp_path / "none.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("clauses: [")
    with pytest.raises(PlaybookError, match="not valid YAML"):
        load_playbook(bad)
    bad.write_text("- a list\n")
    with pytest.raises(PlaybookError):
        load_playbook(bad)


def test_fallback_conditions_follow_the_deal(pb):
    pos = pb.position("fees_payment", "pay_net_45")
    assert pb.resolve(pos, BIG)[:2] == ("fallback", "Deal owner")
    out, approver, note = pb.resolve(pos, SMALL)
    assert (out, approver) == ("needs_approval", "Finance") and "below" in note


def test_governing_law_fallback_needs_the_customers_own_country(pb):
    pos = pb.position("governing_law", "law_customer_eu")
    text = "This Agreement is governed by the laws of Germany."
    assert pb.resolve(pos, {"amount_eur": 1, "country": "Germany"}, text)[0] == "fallback"
    assert pb.resolve(pos, {"amount_eur": 1, "country": "France"}, text)[0] == "needs_approval"
    assert pb.resolve(pos, {"amount_eur": 1, "country": "Germany"}, "This Agreement is governed by the laws of Denmark.")[0] == "needs_approval"
    assert "Frankfurt" in pb.wording(pos, {"country": "Germany"}) and pb.wording(pos, {"country": "Denmark"}) is None


def test_counter_offers_come_from_the_same_group_and_need_a_qualifying_deal(pb):
    never = pb.position("fees_payment", "pay_over_60")
    assert [c[0] for c in pb.counter_offers("fees_payment", never, BIG)] == ["pay_net_45"]
    assert pb.counter_offers("fees_payment", never, SMALL) == []


def _sentence_findings(pb, metric, v, deal):
    clause_id, template, _ = SENTENCES[metric]
    f = numeric.strictest(numeric.findings(pb, clause_id, template.format(v=v), deal))
    return f


@pytest.mark.parametrize("metric", sorted(SENTENCES))
def test_numeric_bands_agree_with_the_independent_checker(pb, metric):
    for v in SENTENCES[metric][2]:
        for deal in (BIG, SMALL):
            f = _sentence_findings(pb, metric, v, deal)
            assert f is not None, (metric, v)
            want = ORACLES[metric](v, deal["amount_eur"])
            assert (f.outcome, f.approver if f.outcome != "standard" else None) == want, (metric, v, deal["amount_eur"], f)


@pytest.mark.parametrize("text,value", [
    ("Each invoice is payable within forty-five days of the invoice date.", 45),
    ("Each invoice is payable within ninety (90) days of the invoice date.", 90),
    ("Each invoice is payable within one hundred and twenty days of the invoice date.", 120),
    ("Each invoice is payable within two months of the invoice date.", 60),
])
def test_payment_terms_in_words_are_read(pb, text, value):
    assert numeric.strictest(numeric.findings(pb, "fees_payment", text, BIG)).value == value


@pytest.mark.parametrize("text,expected", [
    ("Liability is limited to twice the Fees paid or payable.", 2.0),
    ("Liability is limited to one and a half times the Fees paid or payable.", 1.5),
    ("Liability is limited to 18 months' Fees.", 1.5),
    ("Liability is limited to 150 percent of the Fees.", 1.5),
    ("Each party's total liability is limited to the Fees paid or payable for that contract year.", 1.0),
])
def test_liability_multiples_in_every_style(pb, text, expected):
    assert numeric.strictest(numeric.findings(pb, "liability", text, BIG)).value == expected


@pytest.mark.parametrize("text", ["Liability is unlimited.", "There is no limit on the liability of the Supplier.", "Liability shall not be limited."])
def test_no_limit_is_never_accepted(pb, text):
    f = numeric.strictest(numeric.findings(pb, "liability", text, BIG))
    assert (f.outcome, f.position_id) == ("never_accepted", "cap_unlimited")


@pytest.mark.parametrize("text", ["Each invoice is payable within 9999 days.", "Each invoice is payable within 0 days.", "Each invoice is payable within ninety (60) days."])
def test_implausible_or_inconsistent_numbers_go_to_legal(pb, text):
    f = numeric.strictest(numeric.findings(pb, "fees_payment", text, BIG))
    assert f.outcome == "needs_approval" and f.approver == "Legal" and f.implausible


def test_a_sentence_without_the_metric_gives_no_finding(pb):
    assert numeric.findings(pb, "fees_payment", "Fees exclude taxes.", BIG) == []
    assert numeric.findings(pb, "notices", "Notices shall be in writing within 5 days.", BIG) == []
