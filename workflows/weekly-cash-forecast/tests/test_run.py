import csv
import json
import re
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pytest

import run as run_module
from cashcast import ledger, pipeline, util
from cashcast.world import World

BUILD = util.BUILD
CFG = util.load_config()
PIPELINE_MODULES = ["backtest", "charts", "contracts", "forecast", "lateness", "ledger", "pipeline", "render", "util", "warning", "weekly", "world", "worklist"]
OUTPUTS = ["out/forecast_by_week.csv", "out/collections_worklist.csv", "out/early_warning.csv", "out/backtest_detail.csv", "out/quarantine.csv",
           "out/summary.json", "reports/CASH_REPORT_2026-11-30.md", "reports/BACKTEST.md", "reports/EARLY_WARNING.md"]


def fresh_build(tmp_path):
    b = tmp_path / "build"
    b.mkdir()
    shutil.copy(BUILD / "config.yaml", b / "config.yaml")
    return b


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    b = fresh_build(tmp_path_factory.mktemp("run1"))
    summary = run_module.main(b, quiet=True, write_charts=False)
    return b, summary


def rows(path):
    return list(csv.DictReader(open(path)))


def test_every_output_is_written(built):
    b, _ = built
    for o in OUTPUTS:
        assert (b / o).exists() and (b / o).stat().st_size > 0, o


def test_run_twice_gives_identical_files(built, tmp_path):
    b, _ = built
    b2 = fresh_build(tmp_path)
    run_module.main(b2, quiet=True, write_charts=False, seed_check=False)
    for o in OUTPUTS + ["inputs/invoices.csv", "inputs/payments.csv", "answer/payer_profiles.csv"]:
        assert (b / o).read_bytes() == (b2 / o).read_bytes(), o


def test_committed_files_match_a_fresh_run(built):
    """Regression: the reports and csv files in the repo are exactly what the code writes now."""
    b, _ = built
    for o in OUTPUTS + ["inputs/contracts.csv", "inputs/invoices.csv", "inputs/payments.csv", "inputs/disputes.csv", "inputs/write_offs.csv",
                        "answer/payer_profiles.csv", "answer/disputed_invoices.csv"]:
        assert (BUILD / o).read_bytes() == (b / o).read_bytes(), o


def test_forecast_file_is_13_weeks_and_adds_up(built):
    b, _ = built
    r = rows(b / "out/forecast_by_week.csv")
    assert [int(x["week"]) for x in r] == list(range(1, 14))
    for x in r:
        cats = sum(Decimal(x[k]) for k in ("invoiced_expected_eur", "invoiced_at_risk_eur", "scheduled_not_invoiced_eur", "renewals_weighted_eur"))
        assert cats == Decimal(x["total_eur"])
    assert r[0]["week_start"] == "2026-11-30"


def test_worklist_rows_have_reason_owner_and_rank(built):
    b, _ = built
    r = rows(b / "out/collections_worklist.csv")
    assert r and [int(x["rank"]) for x in r] == list(range(1, len(r) + 1))
    assert all(x["reason"] and x["suggested_owner"] in ("finance", "csm") for x in r)


def test_early_warning_rows_are_flags_with_dates(built):
    b, _ = built
    r = rows(b / "out/early_warning.csv")
    assert r and all(x["first_flagged"] <= x["last_flagged"] for x in r)
    assert all(x["flag_type"] in ("trend", "breach") for x in r)


def test_summary_json_agrees_with_the_report_files(built):
    b, s = built
    r = rows(b / "out/forecast_by_week.csv")
    assert Decimal(s["thirteen_week_eur"]) == sum(Decimal(x["total_eur"]) for x in r)
    assert Decimal(s["four_week_eur"]) == sum(Decimal(x["total_eur"]) for x in r[:4])
    assert s["bridge_closes"] is True and s["quarantined"] == 0


def test_report_says_what_it_is_and_is_not(built):
    b, _ = built
    t = (b / "reports/CASH_REPORT_2026-11-30.md").read_text()
    assert "collections forecast" in t.lower() and "no costs, payroll or tax" in t
    assert "adds up to this Monday" in t


# answer key isolation ------------------------------------------------------------------------------------------

def test_pipeline_source_never_mentions_the_answer_folder():
    for name in PIPELINE_MODULES:
        text = (BUILD / "cashcast" / f"{name}.py").read_text()
        assert "answer" not in text.lower(), name


def test_only_the_generator_and_the_validation_touch_answer_files():
    touching = [p.stem for p in (BUILD / "cashcast").glob("*.py") if "answer" in p.read_text().lower()]
    assert set(touching) == {"gen", "render_validation", "validate"}


def test_pipeline_gives_the_same_files_with_the_answer_folder_gone(built, tmp_path):
    b, _ = built
    inputs = tmp_path / "inputs"
    shutil.copytree(b / "inputs", inputs)
    assert not (tmp_path / "answer").exists()
    out, reports = tmp_path / "out", tmp_path / "reports"
    pipeline.run(CFG, inputs, out, reports, World(), write_charts=False)
    for o in ("forecast_by_week.csv", "collections_worklist.csv", "early_warning.csv", "backtest_detail.csv"):
        assert (out / o).read_bytes() == (b / "out" / o).read_bytes(), o
    assert (reports / "BACKTEST.md").read_bytes() == (b / "reports/BACKTEST.md").read_bytes()
    assert (reports / "CASH_REPORT_2026-11-30.md").read_bytes() == (b / "reports/CASH_REPORT_2026-11-30.md").read_bytes()


# breaking it on purpose ----------------------------------------------------------------------------------------

def broken_inputs(tmp_path, mutate):
    inputs = tmp_path / "inputs"
    shutil.copytree(BUILD / "inputs", inputs)
    mutate(inputs)
    return inputs


def run_pipeline(inputs, tmp_path):
    return pipeline.run(CFG, inputs, tmp_path / "out", tmp_path / "reports", World(), write_charts=False)


def test_missing_input_file_stops_with_a_named_message(tmp_path):
    inputs = broken_inputs(tmp_path, lambda i: (i / "payments.csv").unlink())
    with pytest.raises(ledger.InputError, match="payments.csv"):
        run_pipeline(inputs, tmp_path)


def test_main_prints_a_message_and_returns_none_not_a_traceback(tmp_path, monkeypatch, capsys):
    def gen_then_break(cfg, inputs, answer):
        run_module.gen.__dict__["_real"](cfg, inputs, answer)
        (Path(inputs) / "invoices.csv").unlink()
    monkeypatch.setitem(run_module.gen.__dict__, "_real", run_module.gen.generate)
    monkeypatch.setattr(run_module.gen, "generate", gen_then_break)
    b = fresh_build(tmp_path)
    assert run_module.main(b, quiet=True, write_charts=False, seed_check=False) is None
    assert "invoices.csv" in capsys.readouterr().err


def test_empty_invoice_file_gives_a_plain_report(tmp_path):
    def mutate(i):
        (i / "invoices.csv").write_text("invoice_id,customer_id,period_start,kind,issue_date,due_date,amount_eur\n")
    inputs = broken_inputs(tmp_path, mutate)
    summary, ctx = run_pipeline(inputs, tmp_path)
    assert ctx is None and summary["empty"]
    assert "Nothing to forecast" in (tmp_path / "reports/CASH_REPORT_2026-11-30.md").read_text()


def test_malformed_duplicate_and_out_of_range_rows_are_quarantined_and_the_run_finishes(tmp_path):
    def mutate(i):
        with open(i / "invoices.csv", "a") as f:
            f.write("INV-90001,C0001,2026-01-01,instalment,not-a-date,2026-02-01,100.00\n")
            f.write("INV-90002,C0001,2026-01-01,instalment,2026-01-01,2026-02-01,-50.00\n")
            f.write("INV-00001,C0001,2024-12-26,initial,2024-12-26,2025-01-25,1.00\n")
        with open(i / "payments.csv", "a") as f:
            f.write("PAY-90001,INV-00001,2026-01-01,99999999.00\n")
            f.write("PAY-90002,INV-77777,2026-01-01,10.00\n")
            f.write("PAY-00001,INV-00001,2026-01-01,10.00\n")
    inputs = broken_inputs(tmp_path, mutate)
    summary, ctx = run_pipeline(inputs, tmp_path)
    q = rows(tmp_path / "out/quarantine.csv")
    reasons = " | ".join(x["reason"] for x in q)
    assert summary["quarantined"] == 6 == len(q)
    for word in ("bad invoice row", "must be positive", "duplicate invoice id", "overpayment", "unknown invoice", "duplicate payment id"):
        assert word in reasons
    assert ctx is not None and (tmp_path / "reports/BACKTEST.md").exists()


def test_a_missing_dispute_and_write_off_file_is_a_clear_error(tmp_path):
    inputs = broken_inputs(tmp_path, lambda i: (i / "disputes.csv").unlink())
    with pytest.raises(ledger.InputError, match="disputes.csv"):
        run_pipeline(inputs, tmp_path)


def test_a_customer_with_no_payment_history_still_forecasts(tmp_path):
    inputs = broken_inputs(tmp_path, lambda i: (i / "payments.csv").write_text("payment_id,invoice_id,payment_date,amount_eur\n"))
    summary, ctx = run_pipeline(inputs, tmp_path)
    assert ctx is not None and Decimal(summary["thirteen_week_eur"]) > 0


def test_reconciliation_holds_at_the_as_of_date(built):
    L = ledger.load_ledger(built[0] / "inputs")
    r = ledger.reconcile(L.snapshot(CFG["as_of"]))
    assert r["collected"] + r["open"] + r["written_off"] == r["issued"]
    for m in ("2026-01-05", "2026-06-01", "2026-10-05"):
        r = ledger.reconcile(L.snapshot(util.parse_date(m)))
        assert r["collected"] + r["open"] + r["written_off"] == r["issued"]


def test_python_312_compatible_syntax():
    import ast
    for p in list((BUILD / "cashcast").glob("*.py")) + [BUILD / "run.py"]:
        ast.parse(p.read_text(), feature_version=(3, 12))


def test_report_for_any_earlier_monday(tmp_path):
    before = {p: p.read_bytes() for p in (BUILD / "reports").glob("*.md")}
    s = run_module.report_for_monday("2026-06-01", tmp_path)
    assert s is not None
    text = (tmp_path / "reports/CASH_REPORT_2026-06-01.md").read_text()
    assert text.startswith("# Cash report for Monday 2026-06-01")
    assert {p: p.read_bytes() for p in (BUILD / "reports").glob("*.md")} == before


def test_report_for_a_bad_date_is_refused_with_a_message(tmp_path, capsys):
    assert run_module.report_for_monday("2026-06-02", tmp_path) is None          # a Tuesday
    assert run_module.report_for_monday("2027-01-04", tmp_path) is None          # after the as-of date
    assert "must be a Monday" in capsys.readouterr().err
