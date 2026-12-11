"""Break the inputs on purpose. Each failure ends in a message or a quarantined row, never a traceback or a silent wrong answer."""
import shutil

import pytest

from commcalc.common import BUILD, InputError, load_config, repo_root
from commcalc.inputs import build_context

SHARED = ["reps.csv", "deals.csv", "customers.csv", "deal_stage_history.csv"]


@pytest.fixture()
def box(tmp_path):
    root = repo_root()
    for n in ("config.yaml", "plan.yaml"):
        shutil.copy(BUILD / n, tmp_path / n)
    shutil.copytree(BUILD / "inputs", tmp_path / "inputs")
    (tmp_path / "data").mkdir()
    for n in SHARED:
        shutil.copy(root / "data" / "out" / n, tmp_path / "data" / n)
    return tmp_path


def cfg_for(box):
    cfg = load_config(box)
    cfg["data_dir"] = str(box / "data")
    return cfg


def reasons(ctx, key=None):
    return [e["reason"] for e in ctx.exceptions if key is None or e["key"] == key]


@pytest.mark.parametrize("name", SHARED)
def test_missing_shared_file_stops_with_its_name(box, name):
    (box / "data" / name).unlink()
    with pytest.raises(InputError, match=name):
        build_context(cfg_for(box))


@pytest.mark.parametrize("name", SHARED)
def test_empty_shared_file_stops_with_a_message(box, name):
    (box / "data" / name).write_text("")
    with pytest.raises(InputError, match="empty"):
        build_context(cfg_for(box))


def test_shared_file_with_a_missing_column_is_named(box):
    p = box / "data" / "deals.csv"
    rows = p.read_text().splitlines()
    rows[0] = rows[0].replace("amount_eur", "amount")
    p.write_text("\n".join(rows) + "\n")
    with pytest.raises(InputError, match="amount_eur"):
        build_context(cfg_for(box))


def test_missing_optional_files_are_noted_and_the_run_goes_on(box):
    for n in ("extra_deals.csv", "disputes.csv", "post_close_changes.csv", "large_deal_approvals.csv", "extra_reps.csv", "extra_stage_history.csv"):
        (box / "inputs" / n).unlink()
    ctx = build_context(cfg_for(box))
    assert sum("optional input file is missing" in r for r in reasons(ctx)) == 6
    assert ctx.deals and not ctx.disputes and not ctx.changes


def test_an_optional_file_with_the_wrong_columns_is_ignored_with_a_message(box):
    (box / "inputs" / "disputes.csv").write_text("a,b\n1,2\n")
    ctx = build_context(cfg_for(box))
    assert any("missing column" in r for r in reasons(ctx))
    assert ctx.disputes == []


def test_an_empty_optional_file_is_ignored_with_a_message(box):
    (box / "inputs" / "post_close_changes.csv").write_text("")
    ctx = build_context(cfg_for(box))
    assert any("empty" in r for r in reasons(ctx))


def put_changes(box, rows):
    head = "change_id,recorded_date,deal_id,change_type,new_value,note\n"
    (box / "inputs" / "post_close_changes.csv").write_text(head + "".join(r + "\n" for r in rows))


def test_malformed_change_rows_are_quarantined_with_reasons(box):
    put_changes(box, [",2026-05-01,D00100,amount_corrected,100,", "C1,31/05/2026,D00100,amount_corrected,100,", "C2,2026-05-01,D00100,wish,100,",
                      "C3,2026-05-01,NOPE,amount_corrected,100,", "C4,2026-05-01,D00100,amount_corrected,abc,", "C5,2026-05-01,D00100,amount_corrected,-5,",
                      "C6,2026-05-01,D00100,reassigned,R99,", "C7,2026-05-01,D00100,reassigned,R12,", "C8,2026-05-01,D00100,churned,tomorrow,",
                      "C9,2026-12-30,D00100,amount_corrected,100,", "C2,2026-05-01,D00100,amount_corrected,100,"])
    ctx = build_context(cfg_for(box))
    assert ctx.changes == []
    r = " | ".join(reasons(ctx))
    for part in ("blank or repeated", "not a valid date", "not one of", "does not exist", "not a positive number", "not a known Account Executive",
                 "not a valid date", "after the as-of date"):
        assert part in r, part


def test_a_change_to_a_deal_that_is_not_paid_is_not_applied(box):
    put_changes(box, ["C1,2026-09-01,X0003,amount_corrected,100,"])
    ctx = build_context(cfg_for(box))
    assert ctx.changes == [] and any("not a paid deal" in r for r in reasons(ctx, "C1"))


def test_a_change_to_the_current_owner_is_refused(box):
    import csv
    deal = next(d for d in csv.DictReader(open(box / "data" / "deals.csv")) if d["outcome"] == "won" and d["close_date"] >= "2026-01-01")
    put_changes(box, [f"C1,2026-11-15,{deal['deal_id']},reassigned,{deal['owner_ae_id']},"])
    ctx = build_context(cfg_for(box))
    assert any("current owner" in r for r in reasons(ctx, "C1"))


def test_malformed_dispute_rows_never_crash_the_run(box):
    head = "dispute_id,filed_date,rep_id,line_id,deal_id,reason,resolved_date,approver_role,decision,adjustment_eur,resolution_note\n"
    rows = ["X1,not-a-date,R04,,D00100,r,2026-05-01,Head of Finance,upheld,10,n", "X2,2026-04-01,,,D00100,r,2026-05-01,Head of Finance,upheld,10,n",
            "X3,2026-04-01,R04,,D00100,r,2026-05-01,,upheld,10,n", "X4,2026-04-01,R04,,D00100,r,2026-05-01,VP Sales,upheld,,n",
            "X5,2026-04-01,R04,,D00100,r,,VP Sales,,,", "X6,2026-04-01,R04,,D00100,r,2026-05-01,VP Sales,upheld,inf,n"]
    (box / "inputs" / "disputes.csv").write_text(head + "\n".join(rows) + "\n")
    cfg = cfg_for(box)
    from commcalc.engine import evaluate_dispute
    ctx = build_context(cfg)
    got = {d["dispute_id"]: evaluate_dispute(ctx, d, {})[0] for d in ctx.disputes}
    assert got == {"X1": "invalid", "X2": "invalid", "X3": "invalid", "X4": "invalid", "X5": "open", "X6": "invalid"}


def test_malformed_deal_rows_in_the_shared_file_are_quarantined(box):
    p = box / "data" / "deals.csv"
    text = p.read_text()
    extra = ("D90001,A0001,R04,FS_SMB,inbound,,in_window,2026-01-01,abc,10,Team,Closed Won,Closed,2026-02-02,actual,won,,12,30,0\n"
             "D90002,A0001,R04,FS_SMB,inbound,,in_window,2026-01-01,5000,10,Team,Closed Won,Closed,,actual,won,,12,30,0\n"
             "D90003,A0001,R04,FS_SMB,inbound,,in_window,2026-01-01,5000,10,Team,Closed Won,Closed,2026-02-02,actual,won,,,30,0\n")
    p.write_text(text + extra)
    ctx = build_context(cfg_for(box))
    assert {"D90001", "D90002", "D90003"}.isdisjoint(ctx.deals)
    assert len([e for e in ctx.exceptions if e["key"] in ("D90001", "D90002", "D90003")]) == 3


def test_a_junk_churn_date_is_a_warning_not_a_crash(box):
    p = box / "data" / "customers.csv"
    lines = p.read_text().splitlines()
    cols = lines[0].split(",")
    i = cols.index("churn_or_downgrade_date")
    j = next(k for k, line in enumerate(lines) if ",churned," in line)
    parts = lines[j].split(",")
    parts[i] = "soon"
    lines[j] = ",".join(parts)
    p.write_text("\n".join(lines) + "\n")
    ctx = build_context(cfg_for(box))
    assert any("no clawback possible" in r for r in reasons(ctx))


def test_bad_approvals_are_ignored_with_a_reason(box):
    (box / "inputs" / "large_deal_approvals.csv").write_text("deal_id,approved_date,approver_role\nD00034,2026-08-25,Intern\nD00080,someday,VP Sales\nD00090,2026-12-30,VP Sales\n")
    ctx = build_context(cfg_for(box))
    assert ctx.approvals == {}
    assert len([r for r in reasons(ctx) if "ignored" in r]) >= 2


def test_a_stage_history_row_with_a_bad_timestamp_is_quarantined(box):
    with open(box / "data" / "deal_stage_history.csv", "a") as f:
        f.write("D00057,9,Discovery,Qualified,garbage,\n")
    ctx = build_context(cfg_for(box))
    assert any("invalid timestamp" in r for r in reasons(ctx))


def test_bad_config_and_plan_files_give_messages(box):
    (box / "plan.yaml").write_text("versions: [")
    with pytest.raises(InputError):
        build_context(cfg_for(box))
    (box / "plan.yaml").write_text("quarter_weights: ['0.25','0.25','0.25','0.25']\nversions: []\n")
    with pytest.raises(InputError, match="no versions"):
        build_context(cfg_for(box))
    (box / "config.yaml").unlink()
    with pytest.raises(InputError, match="config.yaml"):
        load_config(box)


def test_no_plan_in_force_quarantines_the_deal(box):
    (box / "plan.yaml").write_text(open(BUILD / "plan.yaml").read().replace("2025-01-01", "2026-02-01"))
    ctx = build_context(cfg_for(box))
    assert any("no plan version in force" in r for r in reasons(ctx))
