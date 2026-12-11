import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
from run_eval import run


def test_eval_set_runs_and_agrees():
    """Shadow check: the hidden rubric still reproduces the expected tiers. The briefs show no tier."""
    rows, s = run()
    assert s["n"] == 23
    assert s["shadow_tier_agreement"] == 23 and s["checks_as_expected"] == 23 and s["checks_passed"] == 20
    cats = {r["category"] for r in rows}
    assert cats == {"clear_A", "clear_C", "borderline", "missing_fields", "odd", "hostile_field"}


def test_hostile_field_accounts_are_sent_to_a_person_not_passed():
    rows, _ = run()
    hostile = [r for r in rows if r["category"] == "hostile_field"]
    assert len(hostile) == 3 and all(not r["checks_passed"] and r["failures"] for r in hostile)
