import csv
from pathlib import Path

from commcalc.common import BUILD
from commcalc.generate_inputs import generate

NAMES = ["extra_reps.csv", "extra_deals.csv", "extra_stage_history.csv", "post_close_changes.csv", "disputes.csv", "large_deal_approvals.csv"]


def test_generation_is_deterministic_and_matches_the_committed_files(cfg, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(cfg, a / "inputs", a / "answer")
    generate(cfg, b / "inputs", b / "answer")
    for n in NAMES:
        assert (a / "inputs" / n).read_bytes() == (b / "inputs" / n).read_bytes()
        assert (a / "inputs" / n).read_bytes() == (BUILD / "inputs" / n).read_bytes(), n
    assert (a / "answer" / "planted.csv").read_bytes() == (BUILD / "answer" / "planted.csv").read_bytes()


def test_the_planted_problems_are_all_in_the_inputs():
    deals = {r["deal_id"]: r for r in csv.DictReader(open(BUILD / "inputs" / "extra_deals.csv"))}
    assert deals["X0003"]["amount_eur"] == "0"
    assert deals["X0004"]["amount_eur"] == ""
    assert deals["X0005"]["owner_ae_id"] == ""
    assert deals["X0006"]["sourced_by_sdr_id"] == "" and deals["X0006"]["source"] == "outbound_sdr"
    assert deals["X0001"]["close_date"] == "2026-03-31"
    assert deals["X0009"]["created_date"] < "2026-07-01" <= deals["X0009"]["close_date"]


def test_three_changes_to_closed_months_are_present():
    rows = list(csv.DictReader(open(BUILD / "inputs" / "post_close_changes.csv")))
    kinds = {r["change_type"] for r in rows}
    assert kinds == {"amount_corrected", "reassigned", "churned"}


def test_four_worked_disputes_and_two_invalid_ones():
    rows = list(csv.DictReader(open(BUILD / "inputs" / "disputes.csv")))
    assert [r["dispute_id"] for r in rows] == [f"DSP-0{i}" for i in range(1, 7)]
    assert sorted(r["decision"] for r in rows[:4]) == ["partially_upheld", "rejected", "upheld", "upheld"]


def test_the_answer_key_lists_every_planted_case():
    rows = list(csv.DictReader(open(BUILD / "answer" / "planted.csv")))
    keys = {r["key"] for r in rows}
    assert {"X0001", "X0003", "X0005", "X0007", "C01", "C02", "C03", "DSP-01", "DSP-06"} <= keys
