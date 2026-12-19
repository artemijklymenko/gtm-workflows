from datetime import date

from meetcrm.controls import run_controls_demo


def test_four_outcomes_of_the_approval_gate(tmp_path):
    r = run_controls_demo(tmp_path / "demo", date(2026, 11, 30))
    assert (r["approved"], r["rejected"], r["edited"], r["tampered"]) == ("executed", "rejected", "executed", "refused")
    assert "changed after approval" in r["tampered_reason"]
    assert r["close_dates"] == {"D90001": "2027-01-29", "D90002": "2026-12-15", "D90003": "2027-02-26", "D90004": "2026-12-15"}
    assert r["audit_ok"]


def test_demo_is_repeatable(tmp_path):
    a = run_controls_demo(tmp_path / "d", date(2026, 11, 30))
    b = run_controls_demo(tmp_path / "d", date(2026, 11, 30))
    assert a == b
