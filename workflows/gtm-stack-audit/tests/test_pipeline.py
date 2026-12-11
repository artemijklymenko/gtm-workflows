import csv
import filecmp
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import run as run_module
from stackaudit.config import AuditError, HERE

TEXT = ["out/" + n for n in ("tool_costs.csv", "seat_review.csv", "seat_rightsizing.csv", "overlap_pairs.csv", "renewal_calendar.csv", "data_flow_risks.csv",
                              "consolidation_plan.csv", "plan_notes.csv", "tool_request_scores.csv", "quarantine.csv", "summary.csv")] + \
       ["reports/STACK_AUDIT.md", "reports/VALIDATION.md", "reports/TOOL_REQUEST_RUBRIC.md", "inputs/seats.csv", "inputs/usage_monthly.csv", "answer/planted.csv"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("build")
    res = run_module.main(root=root, quiet=True)
    return root, res


def rows(p):
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_a_fresh_run_reproduces_every_committed_text_file(built):
    root, _ = built
    for name in TEXT:
        assert (root / name).read_bytes() == (HERE / name).read_bytes(), name


def test_two_runs_give_identical_files(built, tmp_path):
    root, _ = built
    run_module.main(root=tmp_path, quiet=True)
    for name in TEXT:
        assert (root / name).read_bytes() == (tmp_path / name).read_bytes(), name


def test_three_charts_are_written(built):
    root, _ = built
    for n in ("cost_vs_use.png", "renewal_timeline.png", "savings_by_rung.png"):
        assert (root / "reports" / "charts" / n).stat().st_size > 10_000


def test_renewal_calendar_has_a_row_per_contract_and_the_stated_columns(built):
    root, _ = built
    cal = rows(root / "out" / "renewal_calendar.csv")
    assert len(cal) == 22
    assert {"renewal_date", "notice_deadline", "act_by", "status"} <= set(cal[0])
    assert {r["status"] for r in cal} <= {"missed", "act now", "upcoming", "later"}
    assert [r["tool_name"] for r in cal if r["status"] == "missed"] == ["Intent data"]


def test_consolidation_plan_has_the_stated_fields(built):
    root, _ = built
    plan = rows(root / "out" / "consolidation_plan.csv")
    for f in ("annual_saving_low_eur", "annual_saving_high_eur", "effort", "risk_to_team", "notice_by", "owner_role", "act_by", "saving_starts", "lost"):
        assert f in plan[0]
    assert {r["rung"] for r in plan} == {"quick", "medium", "large"}


def test_rung_totals_in_the_summary_match_the_plan_file(built):
    root, _ = built
    plan = rows(root / "out" / "consolidation_plan.csv")
    summ = {r["key"]: r["value"] for r in rows(root / "out" / "summary.csv")}
    for rung in ("quick", "medium", "large"):
        assert sum(float(r["annual_saving_high_eur"]) for r in plan if r["rung"] == rung) == pytest.approx(float(summ[f"saving_{rung}_high_eur"]))
        assert sum(float(r["annual_saving_low_eur"]) for r in plan if r["rung"] == rung) == pytest.approx(float(summ[f"saving_{rung}_low_eur"]))


def test_total_spend_in_the_summary_is_the_sum_of_the_tool_costs(built):
    root, _ = built
    summ = {r["key"]: r["value"] for r in rows(root / "out" / "summary.csv")}
    assert float(summ["total_annual_spend_eur"]) == pytest.approx(sum(float(r["annual_cost_eur"]) for r in rows(root / "out" / "tool_costs.csv")))


def test_no_saving_starts_before_its_renewal_in_the_files(built):
    root, _ = built
    cal = {r["tool_id"]: r for r in rows(root / "out" / "renewal_calendar.csv")}
    for r in rows(root / "out" / "consolidation_plan.csv"):
        assert r["saving_starts"] >= cal[r["tool_id"]]["renewal_date"]


def test_memo_states_the_missed_and_the_act_now_tools(built):
    root, _ = built
    memo = (root / "reports" / "STACK_AUDIT.md").read_text(encoding="utf-8")
    assert "Missed: Intent data" in memo and "Act now: Conversation recording" in memo
    assert "Left alone: CRM, Sales engagement A" in memo


def test_memo_names_what_is_lost_for_every_retire_item(built):
    root, _ = built
    memo = (root / "reports" / "STACK_AUDIT.md").read_text(encoding="utf-8")
    for item in rows(root / "out" / "consolidation_plan.csv"):
        if item["rung"] != "quick":
            assert f"- {item['item_id']}, " in memo and "Lost:" in memo


def test_validation_report_misses_only_the_planted_false_alarm(built):
    root, _ = built
    text = (root / "reports" / "VALIDATION.md").read_text(encoding="utf-8")
    table = [l for l in text.split("\n") if l.startswith("| ") and l.count("|") == 8 and "Planted" not in l]
    assert len(table) >= 20
    missed = [l.split("|")[1].strip() for l in table if l.split("|")[4].strip() != "0"]
    assert missed == ["Quarterly user, wrongly called unused"]


# the pipeline must never read answer/

SOURCE_FILES = sorted((HERE / "stackaudit").glob("*.py"))


def test_only_the_generator_and_validation_mention_the_answer_folder():
    for p in SOURCE_FILES:
        text = p.read_text(encoding="utf-8")
        mentions = re.search(r"answer", text) is not None
        if p.name in ("generate.py", "validation.py"):
            continue
        assert not mentions, p.name


def test_the_pipeline_gives_the_same_outputs_with_the_answer_folder_moved_away(built, tmp_path, cfg):
    from stackaudit import pipeline
    root, _ = built
    work = tmp_path / "w"
    shutil.copytree(root / "inputs", work / "inputs")
    # no answer folder exists in this work folder at all
    res = pipeline.analyse(work / "inputs", cfg)
    pipeline.write_outputs(res, cfg, work / "out")
    assert not (work / "answer").exists()
    for n in ("consolidation_plan.csv", "renewal_calendar.csv", "overlap_pairs.csv", "summary.csv", "tool_costs.csv"):
        assert filecmp.cmp(work / "out" / n, root / "out" / n, shallow=False), n


def test_the_committed_answer_folder_can_be_renamed_while_the_pipeline_runs(cfg):
    from stackaudit import pipeline
    src = HERE / "answer"
    tmp = HERE / "answer_moved_for_test"
    src.rename(tmp)
    try:
        res = pipeline.analyse(HERE / "inputs", cfg)
        assert res["totals"]["all"]["items"] > 0
    finally:
        tmp.rename(src)


# failure inputs through the whole pipeline

def test_missing_input_stops_with_one_line_and_no_traceback(tmp_path):
    shutil.copytree(HERE / "inputs", tmp_path / "inputs")
    (tmp_path / "inputs" / "contracts.csv").unlink()
    code = ("import sys; sys.path.insert(0, r'%s'); from stackaudit.config import load_config, AuditError; from stackaudit.pipeline import analyse\n"
            "try:\n    analyse(r'%s', load_config())\nexcept AuditError as e:\n    print('Stopped:', e)" % (HERE, tmp_path / "inputs"))
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert "Stopped: Input file missing: contracts.csv" in out.stdout and "Traceback" not in out.stderr


def test_all_contracts_bad_stops_with_a_clear_message(tmp_path, cfg):
    from stackaudit import pipeline
    shutil.copytree(HERE / "inputs", tmp_path / "inputs")
    p = tmp_path / "inputs" / "contracts.csv"
    lines = p.read_text(encoding="utf-8").split("\n")
    p.write_text("\n".join([lines[0]] + [l.replace(",annual,", ",weekly,").replace(",monthly,", ",weekly,").replace(",quarterly,", ",weekly,") for l in lines[1:]]), encoding="utf-8")
    with pytest.raises(AuditError, match="No valid contract"):
        pipeline.analyse(tmp_path / "inputs", cfg)


def test_a_bad_row_in_the_inputs_shows_up_in_the_quarantine_file_and_the_memo(tmp_path, cfg):
    from stackaudit import pipeline, reports
    shutil.copytree(HERE / "inputs", tmp_path / "inputs")
    p = tmp_path / "inputs" / "seats.csv"
    p.write_text(p.read_text(encoding="utf-8") + "T01,R04,standard,2025-06-01\nT02,R04,vip,2025-06-01\n", encoding="utf-8")
    res = pipeline.analyse(tmp_path / "inputs", cfg)
    assert len(res["data"].quarantine) == 5
    assert "5 input rows were set aside" in reports.memo(res, cfg)


def test_a_tool_with_no_valid_contract_is_listed_and_not_costed(tmp_path, cfg):
    from stackaudit import pipeline
    shutil.copytree(HERE / "inputs", tmp_path / "inputs")
    p = tmp_path / "inputs" / "contracts.csv"
    p.write_text(p.read_text(encoding="utf-8").replace(",per_seat_month,75.00,", ",per_seat_month,-1,"), encoding="utf-8")
    res = pipeline.analyse(tmp_path / "inputs", cfg)
    assert "T01" in res["data"].no_contract
    assert all(r["tool_id"] != "T01" for r in res["cal"])
    assert any("T01" in w for w in res["data"].warnings)


def test_run_py_exits_with_a_message_when_a_file_is_missing(tmp_path):
    out = subprocess.run([sys.executable, "-I", "-c",
                          "import sys; sys.path.insert(0, r'%s'); from stackaudit.config import load_config; from stackaudit.load import load_all\n"
                          "from pathlib import Path\ntry:\n    load_all(Path(r'%s'), load_config())\nexcept Exception as e:\n    print(type(e).__name__, e)" % (HERE, tmp_path)],
                         capture_output=True, text=True)
    assert "AuditError" in out.stdout


def test_config_change_moves_the_result(cfg, tmp_path):
    from stackaudit import pipeline
    cfg2 = dict(cfg, usage=dict(cfg["usage"], grace_days=0))
    res = pipeline.analyse(HERE / "inputs", cfg2)
    base = pipeline.analyse(HERE / "inputs", cfg)
    assert sum(1 for s in res["seats"] if s["class"] == "grace") < sum(1 for s in base["seats"] if s["class"] == "grace")
