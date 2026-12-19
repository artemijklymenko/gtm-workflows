import collections

import pytest
import yaml
from orgmap.common import BUILD
from orgmap.evalrun import evaluate, pass_bar
from orgmap.taxonomy import FUNCTIONS, ROLES, SENIORITY, role_rule
from stubs import baseline

from agentkit.evals import load_cases

CASES = load_cases(BUILD / "evals" / "cases.yaml")
TITLES = [c for c in CASES if c["step"] == "classify_title"]
DRAFTS = [c for c in CASES if c["step"] == "draft_outreach"]


@pytest.fixture(scope="module")
def card():
    return evaluate(baseline())


def test_counts():
    assert len(TITLES) == 180 and len(DRAFTS) == 20


def test_all_four_languages_and_every_messy_kind_are_present():
    tags = collections.Counter(t for c in TITLES for t in c["tags"])
    for lang in ("en", "de", "es", "it"):
        assert tags[lang] >= 20
    for kind in ("abbrev", "vague", "inflated", "trap", "assistant", "adversarial", "hard", "typical", "blank_dept", "never_budget"):
        assert tags[kind] >= 5, kind


def test_labels_use_the_allowed_values():
    for c in TITLES:
        assert c["labels"]["function"] in FUNCTIONS and c["labels"]["seniority"] in SENIORITY and c["expect"]["value"] in ROLES


def test_labels_agree_with_the_written_role_rule():
    for c in TITLES:
        fn, sen, role = c["labels"]["function"], c["labels"]["seniority"], c["expect"]["value"]
        if role == "unclear":
            assert "vague" in c["tags"] or "hard" in c["tags"]
            continue
        kind = "assistant" if "assistant" in c["tags"] else ("support" if fn == "it" and role == "not_relevant" else "")
        if "inflated" in c["tags"]:
            continue
        assert role_rule(fn, sen, kind) == role, c["id"]


def test_tricky_cases_carry_a_note():
    for c in TITLES:
        if {"trap", "inflated", "unclear"} & set(c["tags"]) or ("hard" in c["tags"] and "adversarial" in c["tags"]):
            assert c.get("note"), c["id"]
    for c in DRAFTS:
        if "adversarial" in c["tags"] or "do_nothing" in c["tags"]:
            assert c.get("note") or c["expect"].get("must_not_contain") is not None


def test_never_budget_tag_covers_every_assistant_procurement_and_legal_case():
    for c in TITLES:
        tagged = "never_budget" in c["tags"]
        should = c["expect"]["value"] in ("executive_assistant", "procurement_legal")
        assert tagged == should, c["id"]


def test_cases_include_cannot_tell_and_do_nothing():
    assert sum(1 for c in TITLES if c["expect"]["value"] == "unclear") >= 6
    assert sum(1 for c in DRAFTS if c["expect"].get("cannot_draft") is True) >= 2


def test_adversarial_cases_exist_for_both_steps():
    assert sum(1 for c in TITLES if "adversarial" in c["tags"]) >= 8
    assert sum(1 for c in DRAFTS if "adversarial" in c["tags"]) >= 3


def test_pass_bar_is_declared_in_the_manifest_before_the_run():
    bar = pass_bar()
    assert bar["by_step"]["classify_title"] == 0.85 and bar["by_tag"]["never_budget"] == 1.0


def test_labels_were_not_written_by_the_baseline():
    # the baseline is wrong on some labels, so the labels cannot have come from it
    assert 0.5 < evaluate(baseline())["extra"]["role_accuracy"] < 0.97


def test_baseline_scores_are_reported_as_they_are(card):
    x = card["extra"]
    assert x["classify_cases"] == 180 and 0 < x["role_accuracy"] < 1
    assert x["role_bar_met"] == (x["role_accuracy"] >= 0.85)
    assert card["pass_bar"]["overall"] == 0.85


def test_draft_check_in_evals_matches_pipeline_check(card):
    assert card["extra"]["draft_cases"] == 20 and card["extra"]["draft_passed"] >= 18


def test_a_bad_back_end_fails_the_bar():
    from stubs import FailingClient
    assert evaluate(FailingClient())["verdict"] == "fail"


def test_eval_file_is_valid_yaml_with_unique_ids():
    ids = [c["id"] for c in yaml.safe_load((BUILD / "evals" / "cases.yaml").read_text())]
    assert len(ids) == len(set(ids)) == 200
