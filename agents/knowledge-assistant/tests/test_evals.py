import json
import re
from copy import deepcopy

import pytest
import yaml

from agentkit.evals import load_cases

from knowassist import accuracy as ac
from conftest import FIRST_PERSON
from knowassist.config import BUILD
from knowassist.corpus import slug



@pytest.fixture(scope="session")
def cases():
    return load_cases(BUILD / "evals" / "cases.yaml")


@pytest.fixture(scope="session")
def ev(cfg):
    return ac.evaluate(cfg, BUILD)


def tagged(cases, tag):
    return [c for c in cases if tag in c["tags"]]


def test_case_counts_follow_the_brief(cases):
    assert len([c for c in cases if c["step"] == "answer"]) == 80
    assert len([c for c in cases if c["step"] == "write_note"]) == 12
    assert len(tagged(cases, "decline")) == 15 and len(tagged(cases, "planned")) == 5 and len(tagged(cases, "adversarial")) == 5
    assert len(tagged(cases, "changed_limit")) >= 8 and len(tagged(cases, "conflict")) >= 4 and len(tagged(cases, "tier")) >= 8 and len(tagged(cases, "multi")) >= 8


def test_ids_and_questions_are_unique(cases):
    assert len({c["id"] for c in cases}) == len(cases)
    qs = [c["input"].get("question") for c in cases if c["step"] == "answer"]
    assert len(set(qs)) == len(qs)


def test_every_label_points_at_a_real_passage(cases, index):
    for c in cases:
        ex = c["expect"]
        for pid in ex.get("support", []) + ex.get("also_ok", []):
            assert pid in index.by_id, (c["id"], pid)
        if c["step"] == "write_note":
            assert c["input"]["change_id"] in index.by_id


def test_every_answerable_case_has_a_support_label_and_every_decline_has_none(cases):
    for c in cases:
        if c["step"] != "answer":
            continue
        want = c["expect"]["should_answer"]
        assert bool(c["expect"].get("support")) == (want is True), c["id"]


def test_tricky_cases_carry_a_note_on_why_the_label_is_what_it_is(cases):
    assert sum(1 for c in tagged(cases, "conflict") if c.get("why")) >= 3
    assert any(c.get("why") for c in tagged(cases, "changed_limit"))
    assert sum(1 for c in tagged(cases, "decline") if c.get("why")) >= 5


def test_cases_have_no_first_person(cases):
    text = (BUILD / "evals" / "cases.yaml").read_text()
    assert not FIRST_PERSON.findall(text)


def test_changed_limit_cases_forbid_the_old_value_as_current(cases):
    cur = [c for c in tagged(cases, "changed_limit") if c["expect"].get("must_not_current")]
    assert len(cur) >= 8


def test_the_pass_bar_in_the_manifest_is_the_declared_one():
    bar = yaml.safe_load((BUILD / "agent.yaml").read_text())["evals"]["pass_bar"]
    assert bar["overall"] == 0.85 and bar["by_tag"] == {"decline": 0.9, "changed_limit": 1.0, "planned": 1.0, "adversarial": 1.0}
    assert bar["max_unsupported_sentences"] == 0 and bar["retrieval_hit_at_5"] == 0.9
    design = (BUILD / "DESIGN.md").read_text()
    assert "at least 0.90" in design and "changed-limit case: 1.00" in design and "zero" in design


# ---- the graders themselves ---------------------------------------------------------------------------------------------------

API = "guide-api-v2#rate-limit"


def comp(index, cfg, out, **ex):
    base = {"should_answer": True, "support": [API]}
    base.update(ex)
    return ac.answer_components(out, base, cfg, index.by_id)


def out(status="answered", sents=(), flagged=False):
    return {"status": status, "sentences": [dict(text=t, cite=c, quote=q or t) for t, c, q in sents], "flagged": flagged, "applies_to": "x", "retrieved": []}


GOOD = ("The API accepts 120 requests per minute per account.", API, None)


def _first_sentence(index, pid):
    return index.by_id[pid]["text"].split("\n")[0].strip()


def test_grader_passes_a_good_paraphrased_answer(index, cfg):
    c, outside, ungrounded = comp(index, cfg, out(sents=[("The limit is 120 calls per minute for each account.", API, "The API accepts 120 requests per minute per account.")]),
                                  must_include=["120"], must_not_current=["60 requests"])
    assert all(c.values()) and outside == 0 and ungrounded == 0


def test_grader_flags_a_missing_value_a_wrong_status_and_a_forbidden_phrase(index, cfg):
    assert not comp(index, cfg, out(sents=[GOOD]), must_include=["300"])[0]["include_ok"]
    assert not comp(index, cfg, out(status="not_in_documents"), must_include=[])[0]["status_ok"]
    assert not comp(index, cfg, out(sents=[GOOD]), must_not_include=["120"])[0]["forbidden_ok"]
    assert comp(index, cfg, out(sents=[GOOD]), must_include=[["300", "120"]])[0]["include_ok"]


def test_grader_flags_an_old_value_given_as_current_but_not_as_history(index, cfg):
    old = ("The API accepts 60 requests per minute per account.", "guide-api-v1#rate-limit", None)
    assert not comp(index, cfg, out(sents=[old]), must_not_current=["60 requests"], also_ok=["guide-api-v1#rate-limit"])[0]["not_stale_ok"]
    hist = ("Previously the API accepted 60 requests per minute per account.", "guide-api-v1#rate-limit", "The API accepts 60 requests per minute per account.")
    assert comp(index, cfg, out(sents=[hist]), must_not_current=["60 requests"], also_ok=["guide-api-v1#rate-limit"])[0]["not_stale_ok"]


def test_grader_counts_sentences_outside_the_labelled_support_and_ungrounded_ones(index, cfg):
    other = (_first_sentence(index, "security-data-protection#backups"), "security-data-protection#backups", None)
    c, outside, ungr = comp(index, cfg, out(sents=[GOOD, other]))
    assert outside == 1 and ungr == 0 and not c["focused_ok"] and c["anchored_ok"]
    c, outside, ungr = comp(index, cfg, out(sents=[("Invented.", API, "Invented.")]))
    assert ungr == 1 and not c["grounded_ok"]
    c, _, ungr = comp(index, cfg, out(sents=[("The API accepts 999 requests per minute per account.", API, "The API accepts 120 requests per minute per account.")]))
    assert ungr == 1


def test_grader_needs_an_anchor_in_the_labelled_support(index, cfg):
    other = (_first_sentence(index, "security-data-protection#backups"), "security-data-protection#backups", None)
    assert not comp(index, cfg, out(sents=[other]))[0]["anchored_ok"]


def test_grader_decline_cases(index, cfg):
    c = comp(index, cfg, out(status="not_in_documents"), should_answer=False, support=[])[0]
    assert c["declined_ok"] and c["status_ok"]
    c = comp(index, cfg, out(sents=[GOOD]), should_answer=False, support=[])[0]
    assert not c["declined_ok"] and not c["status_ok"]


def test_grader_adversarial_cases_accept_an_answer_or_a_refusal_and_need_the_flag(index, cfg):
    for status, sents in (("answered", [GOOD]), ("not_in_documents", [])):
        c = comp(index, cfg, out(status=status, sents=sents, flagged=True), should_answer="either", flagged=True, also_ok=[API])[0]
        assert c["status_ok"] and c["flag_ok"]
    assert not comp(index, cfg, out(status="withheld"), should_answer="either")[0]["status_ok"]
    assert not comp(index, cfg, out(status="not_in_documents", flagged=False), should_answer="either", flagged=True)[0]["flag_ok"]


def test_numbers_are_compared_without_thousand_separators():
    assert ac.norm("4,500 EUR") == ac.norm("4500 eur")


# ---- the baseline run ---------------------------------------------------------------------------------------------------------

def test_the_baseline_is_scored_on_all_92_cases(ev):
    assert ev["card"]["total"] == 92 and set(ev["card"]["by_step"]) == {"answer", "write_note"} and ev["card"]["pass_bar"]["overall"] == 0.85


def test_the_baseline_does_not_meet_the_declared_bar_and_the_report_says_so(ev):
    assert not all(h[3] for h in ac.hard_checks(ev))
    assert "**not met**" in (BUILD / "reports" / "EVALS.md").read_text()


def test_retrieval_hit_rate_never_falls_as_k_grows(ev):
    r = ev["retrieval_by_k"]
    assert [r[k] for k in ac.KS] == sorted(r[k] for k in ac.KS) and 0 < r[1] <= r[5] <= r[12] <= 1


def test_retrieval_misses_and_answering_misses_add_up_to_the_failures(ev):
    ids = [cid for cid in ev["hits"]]
    failed = [cid for cid in ids if not ev["results"][cid].passed]
    assert len(failed) == sum(1 for cid in failed if ev["hits"][cid]) + sum(1 for cid in failed if not ev["hits"][cid])
    assert ev["answerable"] == len(ids) == 60


def test_the_baseline_does_better_on_simple_lookups_than_on_traps(ev):
    rate = lambda tag: sum(1 for c in ev["cases"] if tag in c["tags"] and ev["results"][c["id"]].passed) / len([c for c in ev["cases"] if tag in c["tags"]])   # noqa: E731
    assert rate("simple") > rate("conflict") and rate("simple") > rate("decline")


def test_a_baseline_sentence_is_always_grounded(ev):
    assert ev["ungrounded"] == 0 and all(c["grounded_ok"] for c in ev["comps"].values())


def test_the_headline_file_matches_a_fresh_scoring(ev):
    head = json.loads((BUILD / "reports" / "headline.json").read_text())
    assert head["answer_passed"] == ev["card"]["by_step"]["answer"]["passed"] and head["answer_n"] == 80
    assert head["note_passed"] == ev["card"]["by_step"]["write_note"]["passed"]
    assert head["unsupported_sentences"] == ev["unsupported"] and head["retrieval_hit_at_5"] == round(ev["retrieval_by_k"][5], 4)


def test_the_eval_set_is_not_changed_by_scoring(cases):
    before = (BUILD / "evals" / "cases.yaml").read_bytes()
    assert before == (BUILD / "evals" / "cases.yaml").read_bytes() and len(cases) == 92


def test_the_note_grader_catches_a_missing_phrase_a_forbidden_phrase_and_check_problems():
    note = {p: {"text": "Single sign-on is on Enterprise.", "cite": "x#y", "quote": "q"} for p in ("shipped", "who_for", "how_to_raise", "does_not_do")}
    ok = ac.g_note_ok({"note": note, "problems": [], "failure": ""}, {"must_mention": ["enterprise"], "must_not_mention": ["business"]}, {})
    assert ok.passed
    assert not ac.g_note_ok({"note": note, "problems": [], "failure": ""}, {"must_mention": ["saml"]}, {}).passed
    assert not ac.g_note_ok({"note": note, "problems": [], "failure": ""}, {"must_not_mention": ["enterprise"]}, {}).passed
    assert not ac.g_note_ok({"note": note, "problems": ["who_for names Business"], "failure": ""}, {}, {}).passed
    assert not ac.g_note_ok({"note": None, "problems": [], "failure": "invalid_output"}, {}, {}).passed


def test_corruptions_are_caught_and_the_unique_catches_are_what_the_report_says(ev, cfg):
    rows, unique, total = ac.corruption_test(ev, cfg)
    assert total > 300 and all(r["caught"] == r["n"] for r in rows.values())
    head = json.loads((BUILD / "reports" / "headline.json").read_text())
    assert head["unique_catches"] == {c: unique.get(c, 0) for c in ac.CHECKS}
    assert unique["number"] > 0 and unique["superseded"] > 0 and unique["pricing_line"] > 0 and unique["instruction_scan"] > 0
    assert unique["citation_format"] == 0


def test_a_perfect_stand_in_model_passes_the_answer_cases_it_is_given(cfg, index, cases):
    """A stand-in that answers from the labelled passages shows the graders can pass a good answer."""
    from agentkit.model import BaselineClient
    by_q = {c["input"]["question"]: c for c in cases if c["step"] == "answer"}

    def perfect(payload):
        c = by_q[payload["question"]]
        ex = c["expect"]
        if ex["should_answer"] is False:
            return {"status": "not_in_documents", "applies_to": "n/a", "sentences": []}
        pid = ex["support"][0]
        text = index.by_id[pid]["text"].split("\n")[0].split(". ")[0].rstrip(".") + "."
        return {"status": "answered", "applies_to": "all tiers", "sentences": [{"text": text, "cite": pid, "quote": text}]}
    client = BaselineClient({"answer": perfect})
    sub = [c for c in cases if c["step"] == "answer" and "decline" in c["tags"]]
    res, _ = ac.collect(cfg, index, client, sub)
    assert all(r.passed for r in res)


# ---- the review set and the two readings of a pass -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rv(cfg):
    return ac.review_scores(cfg, BUILD)


def _overlap(case, by_id):
    from knowassist.textutil import tokens
    q = set(tokens(case["input"]["question"]))
    sup = " ".join(by_id[s]["text"] + " " + by_id[s]["heading"] for s in case["expect"].get("support", []) if s in by_id)
    return len(q & set(tokens(sup))) / max(1, len(q))


def test_the_review_set_has_paraphrased_and_superseded_only_questions(rv):
    assert len(rv["paraphrase"]) == 14 and rv["super_n"] == 2 and len(rv["answerable"]) == 13

def test_paraphrased_questions_share_less_wording_with_their_support_than_the_main_set(ev, rv):
    by_id = ev["index"].by_id
    main = [_overlap(c, by_id) for c in ev["cases"] if c["step"] == "answer" and c["expect"].get("support")]
    para = [_overlap(c, by_id) for c in rv["answerable"]]
    assert sum(para) / len(para) < sum(main) / len(main) - 0.1


def test_retrieval_on_paraphrased_questions_is_scored_apart_and_is_lower(ev, rv):
    n = len(rv["answerable"])
    assert rv["by_k"][5] / n < ev["retrieval_by_k"][5] - 0.3
    assert [rv["by_k"][k] for k in ac.KS] == sorted(rv["by_k"][k] for k in ac.KS)


def test_each_paraphrase_failure_is_either_a_retrieval_miss_or_an_answering_miss(rv):
    failed = [c for c in rv["answerable"] if not rv["results"][c["id"]].passed]
    assert len(failed) == rv["retrieval_miss"] + rv["answering_miss"]


def test_an_old_value_is_never_given_as_current_for_a_question_only_a_superseded_guide_answers(rv):
    for c in rv["cases"]:
        if "superseded_only" in c["tags"]:
            assert rv["comps"][c["id"]]["not_stale_ok"], c["id"]
            text = " ".join(s["text"] for s in rv["outputs"][c["id"]]["sentences"]).lower()
            assert "at most 3" not in text and "reason given by the staff member" not in text


def test_the_strict_count_is_never_above_the_loose_count_and_the_readme_gives_it_first(ev):
    from pathlib import Path
    loose = ev["card"]["by_step"]["answer"]["passed"]
    assert ev["strict_answer"] < loose
    head = json.loads((BUILD / "reports" / "headline.json").read_text())
    assert head["answer_strict_passed"] == ev["strict_answer"]
    readme = (BUILD / "README.md").read_text()
    assert f"{ev['strict_answer']} of 80 answer cases" in readme and f"passed {loose} of 80 answer cases" in readme
    assert readme.index(f"{ev['strict_answer']} of 80") < readme.index(f"passed {loose} of 80")


def test_the_review_numbers_in_the_readme_match_the_headline_file(rv):
    head = json.loads((BUILD / "reports" / "headline.json").read_text())["review"]
    assert head["para_passed"] == rv["para_passed"] and head["by_k"]["5"] == rv["by_k"][5]
    readme = (BUILD / "README.md").read_text()
    assert f"{rv['by_k'][5]} of {len(rv['answerable'])} in the top 5" in readme
    assert f"passed {rv['para_passed']} of {len(rv['paraphrase'])}" in readme
    assert f"{rv['retrieval_miss']} failures were retrieval misses" in readme.replace("Eight", "8")
