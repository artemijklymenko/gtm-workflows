from acctscore.scorer import score_account
from acctscore.config import load_config

CFG = load_config()
RUBRIC = {
    "reviewed_by": "tester",
    "size_in_segment_cuts": {"S": [100, 500]},
    "tiers": {"A_min": 5, "C_max": -5},
    "attributes": {
        "field_workers": {"200-999": {"points": -4}, "50-199": {"points": 2}},
        "current_tooling": {"spreadsheets": {"points": 3}, "legacy_scheduling_software": {"points": -11}},
        "number_of_sites": {"2-4": {"points": 1}},
    },
}


def acct(**kw):
    a = {"account_id": "A1", "segment_id": "S", "employees": 300, "field_workers": 100,
         "number_of_sites": 3, "current_tooling": "spreadsheets", "hiring_field_staff": "yes"}
    a.update(kw)
    return a


def test_score_hand_computed():
    r = score_account(acct(), RUBRIC, CFG)       # 2 + 3 + 1 = 6 -> A
    assert r["score"] == 6 and r["tier"] == "A"
    assert r["reasons"][0] == "current tooling: spreadsheets (+3 points)"


def test_low_tier_and_reason_order():
    r = score_account(acct(current_tooling="legacy_scheduling_software", field_workers=300), RUBRIC, CFG)
    assert r["score"] == -4 - 11 + 1 and r["tier"] == "C"
    assert r["reasons"][0].startswith("current tooling: legacy scheduling software (-11")


def test_missing_field_scores_zero_and_is_flagged():
    r = score_account(acct(field_workers=None), RUBRIC, CFG)
    assert r["score"] == 3 + 1 and any("field_workers is missing" in f for f in r["flags"])


def test_small_account_flag_and_unreviewed_flag():
    r = score_account(acct(field_workers=10), dict(RUBRIC, reviewed_by=None), CFG)
    assert any("below the Qualified-stage minimum" in f for f in r["flags"])
    assert any("not been reviewed" in f for f in r["flags"])


def test_same_input_same_output():
    assert score_account(acct(), RUBRIC, CFG) == score_account(acct(), RUBRIC, CFG)


def test_existing_customer_is_flagged():
    r = score_account(acct(is_customer="true"), RUBRIC, CFG)
    assert any("already a customer" in f for f in r["flags"])
    assert not any("already a customer" in f for f in score_account(acct(is_customer="false"), RUBRIC, CFG)["flags"])


def test_account_notes_are_account_facts_not_score_flags():
    r = score_account(acct(field_workers=10, is_customer="true"), dict(RUBRIC, reviewed_by=None), CFG)
    assert len(r["account_notes"]) == 2 and all(n in r["flags"] for n in r["account_notes"])
    assert not any("rubric" in n or "scored" in n for n in r["account_notes"])
