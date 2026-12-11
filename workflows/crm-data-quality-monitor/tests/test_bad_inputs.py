"""Missing, empty, malformed, duplicate and out-of-range inputs end in a clear message or a quarantined row."""
import csv
import shutil
from copy import deepcopy
from pathlib import Path

import pytest

from dqmon import crmio, pipeline, sim
from dqmon.config import InputError, load_config
from dqmon.crmio import State, apply_arrival, read_csv
from dqmon.rules import load_rules
from dqmon.schema import DEAL_COLS


@pytest.fixture(scope="module")
def inputs(tmp_path_factory, built):
    d = tmp_path_factory.mktemp("inputs")
    for f in built["dirs"]["inputs"].glob("*.csv"):
        shutil.copy(f, d / f.name)
    return d


@pytest.fixture()
def fresh(inputs, tmp_path):
    d = tmp_path / "in"
    shutil.copytree(inputs, d)
    return d


def short_cfg(n=3):
    cfg = load_config()
    cfg["dates"] = cfg["dates"][:n]
    return cfg


def edit_csv(path, fn):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    rows = fn(rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)


def test_missing_file_names_the_file_and_the_fix(fresh):
    (fresh / "crm_deals.csv").unlink()
    with pytest.raises(InputError) as e:
        pipeline.run_monitor(short_cfg(), fresh)
    assert "crm_deals.csv" in str(e.value) and "run.py" in str(e.value)


def test_zero_byte_file_is_a_clear_error(fresh):
    (fresh / "crm_contacts.csv").write_text("")
    with pytest.raises(InputError) as e:
        pipeline.run_monitor(short_cfg(), fresh)
    assert "crm_contacts.csv" in str(e.value) and "empty" in str(e.value)


def test_missing_column_is_named(fresh):
    edit_csv(fresh / "crm_deals.csv", lambda r: [[c for c in r[0] if c != "close_date"]] + [[v for i, v in enumerate(x) if r[0][i] != "close_date"] for x in r[1:]])
    with pytest.raises(InputError) as e:
        pipeline.run_monitor(short_cfg(), fresh)
    assert "close_date" in str(e.value)


def test_header_only_file_means_zero_records_and_the_run_finishes(fresh):
    edit_csv(fresh / "crm_deals.csv", lambda r: r[:1])
    worlds, q, rules, base = pipeline.run_monitor(short_cfg(), fresh, keep_digests=False)
    assert q == [] and not any(d["deal_id"] for d in base.deals.values()) and worlds["C"].daily[0]["open_deals"] >= 0


def test_wrong_column_count_is_quarantined_with_line_number(fresh):
    edit_csv(fresh / "crm_deals.csv", lambda r: r[:3] + [r[3] + ["extra"]] + r[4:])
    q = []
    rows = read_csv(fresh / "crm_deals.csv", DEAL_COLS, "deal_id", q)
    assert len(q) == 1 and q[0][1] == 4 and "columns" in q[0][2] and len(rows) > 100


def test_duplicate_id_keeps_the_first_row(fresh):
    edit_csv(fresh / "crm_deals.csv", lambda r: r + [r[1]])
    q = []
    rows = read_csv(fresh / "crm_deals.csv", DEAL_COLS, "deal_id", q)
    assert len(q) == 1 and "duplicate deal_id" in q[0][2] and sum(1 for r in rows if r["deal_id"] == q[0][2].split()[-1]) == 1


def test_non_numeric_amount_is_quarantined(fresh):
    i = DEAL_COLS.index("amount_eur")
    edit_csv(fresh / "crm_deals.csv", lambda r: [r[0], [v if k != i else "12k" for k, v in enumerate(r[1])]] + r[2:])
    q = []
    read_csv(fresh / "crm_deals.csv", DEAL_COLS, "deal_id", q, numeric=("amount_eur",))
    assert len(q) == 1 and "non-numeric amount_eur" in q[0][2]


def test_bad_date_is_quarantined(fresh):
    i = DEAL_COLS.index("close_date")
    edit_csv(fresh / "crm_deals.csv", lambda r: [r[0], [v if k != i else "31/11/2026" for k, v in enumerate(r[1])]] + r[2:])
    q = []
    read_csv(fresh / "crm_deals.csv", DEAL_COLS, "deal_id", q)
    assert len(q) == 1 and "bad date in close_date" in q[0][2]


def test_bad_boolean_is_quarantined(fresh):
    q = []
    edit_csv(fresh / "crm_accounts.csv", lambda r: [r[0], [("yes" if r[0][k] == "do_not_contact" else v) for k, v in enumerate(r[1])]] + r[2:])
    from dqmon.schema import ACCOUNT_COLS
    read_csv(fresh / "crm_accounts.csv", ACCOUNT_COLS, "account_id", q)
    assert len(q) == 1 and "bad boolean" in q[0][2]


def test_blank_id_is_quarantined(fresh):
    edit_csv(fresh / "crm_deals.csv", lambda r: [r[0], [""] + r[1][1:]] + r[2:])
    q = []
    read_csv(fresh / "crm_deals.csv", DEAL_COLS, "deal_id", q)
    assert q and q[0][2] == "blank deal_id"


def test_quarantined_rows_do_not_stop_the_run_and_reach_the_file(fresh, tmp_path):
    edit_csv(fresh / "crm_deals.csv", lambda r: r[:3] + [r[3] + ["extra"]] + r[4:])
    worlds, q, rules, base = pipeline.run_monitor(short_cfg(), fresh, keep_digests=False)
    pipeline.write_outputs(short_cfg(), worlds, q, tmp_path / "out")
    got = list(csv.DictReader(open(tmp_path / "out" / "quarantine.csv")))
    assert len(got) == 1 and got[0]["file"] == "crm_deals.csv"


def test_malformed_arrival_rows_are_quarantined(fresh):
    edit_csv(fresh / "arrivals.csv", lambda r: r[:2] + [["2026-10-17", "explode", "deal", "D1", "{}"], ["2026-10-17", "set", "deal", "D1", "not json"],
                                                         ["bad-date", "set", "deal", "D1", "{}"]] + r[2:])
    q = []
    ev = crmio.load_arrivals(fresh, q)
    assert len(q) == 3 and len(ev) > 100


def test_arrival_for_an_unknown_record_is_skipped_and_logged():
    st, log = State(), []
    assert apply_arrival(st, {"op": "set", "object": "deal", "id": "D404", "payload": {"stage": "Proposal"}}, log) is False
    assert "does not exist" in log[0]


def test_arrival_create_for_an_existing_id_is_skipped():
    st, log = State(), []
    ev = {"op": "create", "object": "deal", "id": "D1", "payload": {"stage": "Discovery"}}
    assert apply_arrival(st, ev, log) and not apply_arrival(st, ev, log)
    assert "already exists" in log[0]


def test_arrival_pointing_at_a_merged_away_account_is_redirected():
    st, log = State(), []
    st.accounts["A2"] = {"account_id": "A2"}
    st.merged["A1"] = "A2"
    apply_arrival(st, {"op": "create", "object": "deal", "id": "D1", "payload": {"account_id": "A1"}}, log)
    assert st.deals["D1"]["account_id"] == "A2" and "redirected" in log[0]


def test_edit_for_a_missing_target_is_skipped_not_a_crash(fresh):
    edit_csv(fresh / "owner_edits.csv", lambda r: [r[0], ["E9999", "2026-10-17", "DEAL-STALE", "D00001", "deal", "D404404", "last_activity_date", "TODAY"]] + r[1:])
    q = []
    base, arr, edits, dec = sim.load_inputs(fresh, q)
    w = sim.World("C", short_cfg(5), load_rules(), base, arr, edits, dec).run()
    assert w.edit_status["E9999"] in ("pending", "skipped, target gone")


def test_decision_for_a_pair_without_a_plan_is_ignored(fresh):
    with open(fresh / "admin_decisions.csv", "a", newline="") as f:
        f.write("account,A0001,A0002,confirmed,1\n")
    worlds, q, rules, base = pipeline.run_monitor(short_cfg(5), fresh, keep_digests=False)
    assert all(a["id_a"] != "A0001" for a in worlds["C"].approvals)


def test_bad_decision_row_is_quarantined(fresh):
    with open(fresh / "admin_decisions.csv", "a", newline="") as f:
        f.write("account,A0001,A0002,maybe,x\n")
    q = []
    crmio.load_decisions(fresh, q)
    assert len(q) == 1


def test_config_missing_is_a_clear_error(tmp_path):
    with pytest.raises(InputError):
        load_config(tmp_path / "nope.yaml")


def test_run_py_exits_with_code_2_and_no_traceback_on_a_missing_input(fresh):
    import subprocess, sys
    (fresh / "crm_deals.csv").unlink()
    r = subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "run.py"), "--monitor-only", "--inputs", str(fresh)],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "crm_deals.csv" in r.stdout and "Traceback" not in r.stderr + r.stdout
