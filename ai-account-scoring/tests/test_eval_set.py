import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
from run_eval import run


def test_eval_set_runs_and_agrees():
    """Shadow check: the hidden rubric still reproduces the expected tiers. The briefs show no tier."""
    rows, s = run()
    assert s["n"] == 20
    assert s["shadow_tier_agreement"] == 20 and s["checks_passed"] == 20
    cats = {r["category"] for r in rows}
    assert cats == {"clear_A", "clear_C", "borderline", "missing_fields", "odd"}
