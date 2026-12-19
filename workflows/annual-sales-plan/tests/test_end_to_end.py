import csv
import os
import re

import run
from helpers import HERE, ROOT, copy_data

BUILD = os.path.dirname(HERE)


def read_csv(name):
    with open(os.path.join(BUILD, "out", name), newline="") as f:
        return list(csv.DictReader(f))


def test_run_writes_all_files(tmp_path, cfg):
    res, files = run.build_texts(cfg)
    for rel in ["out/quota_sheet.csv", "out/territory_moves.csv", "out/hiring_plan.csv", "out/capacity_by_month.csv",
                "reports/PLAN_MEMO.md", "reports/ASSUMPTIONS.md"]:
        assert rel in files and files[rel]


def test_committed_outputs_match_a_fresh_run(cfg):
    _, files = run.build_texts(cfg)
    for rel, text in files.items():
        with open(os.path.join(BUILD, rel), newline="") as f:
            assert f.read() == text, rel


def test_two_runs_identical(cfg):
    _, a = run.build_texts(cfg)
    _, b = run.build_texts(cfg)
    assert a == b


def test_run_is_independent_of_cwd(tmp_path, cfg, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _, a = run.build_texts(cfg)
    monkeypatch.chdir(ROOT)
    _, b = run.build_texts(cfg)
    assert a == b


def test_main_returns_zero_without_writing(capsys):
    assert run.main(write=False) == 0
    out = capsys.readouterr().out
    assert "checks passed: 13 of 13" in out


def test_all_checks_pass(res):
    from salesplan import checks
    results = checks.run_checks(res)
    assert len(results) >= 12
    assert all(r["passed"] for r in results), [r for r in results if not r["passed"]]


def test_quota_sheet_sums():
    rows = read_csv("quota_sheet.csv")
    ae = [r for r in rows if r["role"].startswith("Account Executive")]
    total = sum(int(r["quota_fy2027_eur"]) for r in ae)
    vp = next(r for r in rows if r["role"] == "VP Sales")
    assert total == int(vp["quota_fy2027_eur"])


def test_capacity_csv_rows_and_sums():
    rows = read_csv("capacity_by_month.csv")
    assert len(rows) == 12 * 7
    allr = [r for r in rows if r["segment"] == "ALL"]
    assert len(allr) == 12
    seg_sum = sum(int(r["capacity_total_eur"]) for r in rows if r["segment"] != "ALL")
    all_sum = sum(int(r["capacity_total_eur"]) for r in allr)
    assert abs(seg_sum - all_sum) <= 80  # rounding of 72 whole-euro cells
    assert allr[-1]["cumulative_target_eur"] == str(round(float(allr[-1]["cumulative_target_eur"])))


def test_owner_file_has_one_row_per_account():
    rows = read_csv("account_owner_after.csv")
    assert len(rows) == 600 and len({r["account_id"] for r in rows}) == 600


def test_moves_file_matches_owner_file():
    own = {r["account_id"]: r["owner_after"] for r in read_csv("account_owner_after.csv")}
    base = {r["account_id"]: r["owner_before"] for r in read_csv("account_potential.csv")}
    moves = read_csv("territory_moves.csv")
    changed = {a for a in own if own[a] != base[a]}
    assert changed == {m["account_id"] for m in moves}
    for m in moves:
        assert own[m["account_id"]] == m["to_ae"] and base[m["account_id"]] == m["from_ae"]


def test_hiring_plan_rows():
    rows = read_csv("hiring_plan.csv")
    assert rows
    for r in rows:
        assert r["planned_start_month"] <= r["latest_start_month"]
        assert int(r["capacity_if_start_june_eur"]) < int(r["capacity_if_start_january_eur"])


def test_quarantine_empty_on_shared_data():
    assert read_csv("quarantine.csv") == []


def test_no_forbidden_style_in_text_outputs():
    banned = ["—", "–", "seamless", "robust", "leverage", "comprehensive", "ensures"]
    for folder in ("reports",):
        for f in os.listdir(os.path.join(BUILD, folder)):
            if f.endswith(".md"):
                text = open(os.path.join(BUILD, folder, f)).read()
                for b in banned:
                    assert b not in text.lower(), (f, b)
                assert not re.search(r"\b(I|my|we|our|us)\b", re.sub(r"`[^`]*`", "", text)), f


def test_changing_growth_changes_target_and_hires(cfg, tmp_path):
    from salesplan import pipeline
    from salesplan.config import with_overrides
    a = pipeline.run(cfg)
    b = pipeline.run(with_overrides(cfg, target={"growth_rate": 0.05}))
    assert b["target"]["total"] < a["target"]["total"]
    assert len(b["hires"]) <= len(a["hires"])
    assert b["eval"]["shortfall"] < a["eval"]["shortfall"]


def test_pipeline_survives_quarantined_rows(tmp_path, cfg):
    from salesplan import pipeline

    from helpers import edit
    p = copy_data(tmp_path / "d")

    def f(rows):
        rows[0]["amount_eur"] = "x"
        rows.append(dict(rows[1]))
    edit(p, "deals.csv", f)
    r = pipeline.run(cfg, p)
    assert len(r["data"]["quarantine"]) == 2
    from salesplan import checks
    assert all(c["passed"] for c in checks.run_checks(r))
    csvtext = __import__("salesplan.outputs", fromlist=["x"]).quarantine_csv(r)
    assert "duplicate deal_id" in csvtext


def test_empty_deals_after_validation_is_a_clear_error(tmp_path, cfg, capsys):
    from helpers import edit
    p = copy_data(tmp_path / "d")
    edit(p, "deals.csv", lambda rows: [dict(r, amount_eur="-1") for r in rows])
    assert run.main(data_dir=p, write=False) == 2
    assert "No usable deal rows" in capsys.readouterr().out


def _run_bad(tmp_path, capsys, name, fn):
    from helpers import edit
    p = copy_data(tmp_path / "d")
    edit(p, name, fn)
    rc = run.main(data_dir=p, write=False)
    return rc, capsys.readouterr().out


def test_no_won_deals_is_a_clear_error(tmp_path, capsys):
    rc, out = _run_bad(tmp_path, capsys, "deals.csv", lambda rows: [dict(r, outcome="lost") for r in rows])
    assert rc == 2 and "no baseline" in out


def test_all_deals_open_is_a_clear_error(tmp_path, capsys):
    def f(rows):
        return [dict(r, outcome="open", close_date="") for r in rows]
    rc, out = _run_bad(tmp_path, capsys, "deals.csv", f)
    assert rc == 2 and "Plan not built" in out


def test_a_missing_segment_does_not_crash(tmp_path, capsys):
    rc, out = _run_bad(tmp_path, capsys, "deals.csv", lambda rows: [r for r in rows if r["segment_id"] != "LOG_ENT"])
    assert rc in (0, 1) and "Traceback" not in out


def test_ae_without_last_year_quota_does_not_crash(tmp_path, capsys):
    def f(rows):
        rows[3]["annual_quota_eur"] = ""
    rc, out = _run_bad(tmp_path, capsys, "reps.csv", f)
    assert rc == 0 and "checks passed" in out


def test_unusable_ae_row_stops_the_plan(tmp_path, capsys):
    def f(rows):
        rows[9]["start_date"] = "garbage"
    rc, out = _run_bad(tmp_path, capsys, "reps.csv", f)
    assert rc == 2 and "Account Executive" in out and "R10" in out


def test_absurd_won_amount_is_quarantined(tmp_path, cfg):
    from salesplan import dataio

    from helpers import edit
    p = copy_data(tmp_path / "d")

    def f(rows):
        next(r for r in rows if r["outcome"] == "won")["amount_eur"] = "1e12"
    edit(p, "deals.csv", f)
    q = dataio.load(p, cfg)["quarantine"]
    assert len(q) == 1 and "ceiling" in q[0]["reason"]


def test_run_reports_the_quarantine_count(tmp_path, capsys):
    def f(rows):
        rows[0]["amount_eur"] = "x"
    rc, out = _run_bad(tmp_path, capsys, "deals.csv", f)
    assert rc == 0 and "rows quarantined: 1 (see out/quarantine.csv)" in out


def test_readme_builds_when_no_account_moves(cfg, res):

    from salesplan import readme
    r = dict(res)
    t = dict(res["territory"])
    t["moves"] = []
    r["territory"] = t
    files = {k: "" for k in ("out/account_potential.csv", "out/territory_moves.csv", "out/hiring_plan.csv", "out/quota_sheet.csv")}
    assert readme.readme_md(r, files)
    text = readme.detail_md(r, files)
    assert "No account moves in this run" in text
