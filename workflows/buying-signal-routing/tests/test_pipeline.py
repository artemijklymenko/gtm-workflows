"""The stages joined: every signal ends in one place, counts add up, the answer file is never read."""
import builtins
import hashlib
import io
import re
import shutil
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from helpers import acct, deal, make_ctx, raw
from routing import crm, outcomes
from routing.context import load_context, read_signal_rows
from routing.pipeline import STAGES, run_pipeline

HERE = Path(__file__).resolve().parent.parent


def test_every_signal_ends_in_exactly_one_place(full_run):
    r = full_run["result"]
    assert len(r["decisions"]) == len(full_run["raw"])
    assert [d["row"] for d in r["decisions"]] == list(range(1, len(full_run["raw"]) + 1))
    for d in r["decisions"]:
        assert d["final_stage"] in STAGES + ["alert"]
        assert (d["reason"] != "") or d["final_stage"] == "alert" or d["final_stage"] == "scoring"
        if d["final_stage"] == "alert":
            assert d["alert_id"] and d["receiver"] and d["delivery"] in ("instant", "digest")


def test_stage_counts_add_up(full_run):
    st = full_run["result"]["stages"]
    left = st["total_in"]
    for row in st["rows"]:
        assert row["in"] == left
        assert row["out"] == row["in"] - sum(row["removed"].values())
        left = row["out"]
    assert left == st["alerts"] == st["instant"] + st["digest"]
    assert st["total_in"] == len(full_run["raw"])


def test_side_files_match_the_counts(full_run):
    r = full_run["result"]
    by = Counter(d["final_stage"] + ":" + d["reason"] for d in r["decisions"])
    assert len(r["rejects"]) == sum(v for k, v in by.items() if k.startswith("intake:"))
    assert len(r["queue"]) == by["matching:ambiguous"]
    assert len(r["unmatched"]) == by["matching:no_account"]
    assert len(r["unrouted"]) == by["routing:unrouted"]


def test_each_alert_is_unique_per_signal_and_has_its_text(full_run):
    alerts = full_run["result"]["alerts"]
    assert len({a["row"] for a in alerts}) == len(alerts)
    for a in alerts:
        assert "Suggested next step:" in a["text"] and a["signal_id"] in a["text"]
        assert "—" not in a["text"]


def test_an_account_gets_one_alert_per_recent_window(cfg, full_run):
    last = {}
    for a in full_run["result"]["alerts"]:
        day = a["arrived_at"].date()
        if a["account_id"] in last:
            assert (day - last[a["account_id"]]).days > cfg["suppression"]["recently_alerted_days"]
        last[a["account_id"]] = day


def test_no_alert_to_a_person_who_is_away(full_run):
    ctx = full_run["ctx"]
    for a in full_run["result"]["alerts"]:
        assert ctx.rep_state(a["receiver"], a["arrived_at"].date()) == ""


def test_the_daily_cap_holds_for_instant_alerts(cfg, full_run):
    load = Counter((a["receiver"], a["arrived_at"].date()) for a in full_run["result"]["alerts"] if a["delivery"] == "instant")
    assert max(load.values()) <= cfg["routing"]["daily_cap"]


def test_overflow_is_kept_as_a_digest_item(cfg):
    ctx = make_ctx([acct(f"A{i}", f"Name{i} Freight", owner="R04", fw=500) for i in range(1, 6)])
    rows = [raw(feed="hire_tracker", typ="new_hire", name=f"Name{i} Freight", sid=f"S{i}", arrived=f"2026-03-02T1{i}:00:00", event=f"2026-03-02T0{i}:00:00") for i in range(1, 6)]
    r = run_pipeline(ctx, rows, {**cfg, "routing": {**cfg["routing"], "daily_cap": 3}})
    assert Counter(a["delivery"] for a in r["alerts"]) == {"instant": 3, "digest": 2}
    assert all(d["final_stage"] == "alert" for d in r["decisions"])
    assert all(a["deliver_at"].date() == date(2026, 3, 3) for a in r["alerts"] if a["delivery"] == "digest")


def test_small_world_end_to_end(cfg):
    ctx = make_ctx(
        [acct("A1", "Alpha Freight", fw=300), acct("A2", "Beta Haulage", fw=300), acct("A3", "Gamma Stores", fw=300), acct("A4", "Delta Care", fw=300)],
        deals={"A2": [deal("D1", date(2026, 1, 1), date(2026, 2, 1), "won")], "A3": [deal("D2", date(2026, 2, 20))]},
        dnc={"A4": date(2026, 1, 1)})
    rows = [raw(feed="hire_tracker", typ="new_hire", name=n, sid=f"S{i}", arrived=f"2026-03-02T1{i}:00:00", event=f"2026-03-02T0{i}:00:00")
            for i, n in enumerate(["Alpha Freight", "Beta Haulage", "Gamma Stores", "Delta Care", "Nobody Known Ltd"], start=1)]
    rows.append(raw(feed="hire_tracker", typ="new_hire", name="Alpha Freight", sid="S6", arrived="2026-03-02T15:00:00", event="2026-03-02T10:00:00"))
    got = {d["signal_id"]: (d["final_stage"], d["reason"]) for d in run_pipeline(ctx, rows, cfg)["decisions"]}
    assert got == {"S1": ("alert", ""), "S2": ("suppression", "existing_customer"), "S3": ("suppression", "open_deal"),
                   "S4": ("suppression", "do_not_contact"), "S5": ("matching", "no_account"), "S6": ("dedupe", "duplicate_same_feed")}


def test_two_runs_give_identical_decisions_and_text(cfg, full_run):
    again = run_pipeline(full_run["ctx"], full_run["raw"], cfg)
    assert again["decisions"] == full_run["result"]["decisions"]
    assert [a["text"] for a in again["alerts"]] == [a["text"] for a in full_run["result"]["alerts"]]


# ---- the answer file is never read

def _run_everything(cfg, inputs, out):
    ctx = load_context(cfg, inputs_dir=inputs)
    rows = read_signal_rows(cfg, inputs_dir=inputs)
    result = run_pipeline(ctx, rows, cfg)
    crm.write_outputs(result, ctx, cfg, out)
    return result


def _digests(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).glob("*.csv"))}


def test_the_pipeline_never_opens_the_answer_file_or_the_generator_config(cfg, generated, tmp_path, monkeypatch):
    opened = []
    real_builtin, real_io = builtins.open, io.open

    def watch(real):
        def wrapper(file, *a, **k):
            opened.append(str(file))
            if "signals_truth" in str(file) or "generator_config" in str(file) or "/answer/" in str(file):
                raise AssertionError(f"the pipeline opened {file}")
            return real(file, *a, **k)
        return wrapper

    monkeypatch.setattr(builtins, "open", watch(real_builtin))
    monkeypatch.setattr(io, "open", watch(real_io))
    _run_everything(cfg, generated["inputs"], tmp_path / "out1")
    assert opened and not any("signals_truth" in p for p in opened)


def test_the_output_is_the_same_without_the_answer_file(cfg, generated, tmp_path):
    _run_everything(cfg, generated["inputs"], tmp_path / "with")
    only_inputs = tmp_path / "only_inputs"
    shutil.copytree(generated["inputs"], only_inputs)          # the answer folder is not beside this copy
    assert not (only_inputs.parent / "answer").exists()
    _run_everything(cfg, only_inputs, tmp_path / "without")
    assert _digests(tmp_path / "with") == _digests(tmp_path / "without")


def test_no_pipeline_module_names_the_answer_file():
    banned = ("signals_truth", "generator_config", "answer/", "answer\"")
    allowed = {"generate.py", "validation.py"}
    for p in (HERE / "routing").glob("*.py"):
        if p.name in allowed:
            continue
        text = p.read_text()
        for word in banned:
            assert word not in text, f"{p.name} mentions {word}"


# ---- outcomes and CRM files

def _alert(delivery="instant"):
    from datetime import datetime
    return {"alert_id": "A000001", "delivery": delivery, "arrived_at": datetime(2026, 3, 2, 10), "deliver_at": datetime(2026, 3, 3, 8)}


def _with(cfg, **sim):
    return {**cfg, "outcomes": {**cfg["outcomes"], "simulation": {**cfg["outcomes"]["simulation"], **sim}}}


def test_states_acted_dismissed_expired_digested(cfg):
    from datetime import datetime
    cut = datetime(2026, 12, 31)
    acted = outcomes.simulate_states(_alert(), _with(cfg, p_acknowledge=1.0, p_act_given_ack=1.0), cut)
    assert [h[0] for h in acted] == ["sent", "acknowledged", "acted"]
    dism = outcomes.simulate_states(_alert(), _with(cfg, p_acknowledge=1.0, p_act_given_ack=0.0, p_dismiss_given_ack=1.0), cut)
    assert [h[0] for h in dism] == ["sent", "acknowledged", "dismissed"] and dism[-1][2] in cfg["outcomes"]["dismiss_reasons"]
    exp = outcomes.simulate_states(_alert(), _with(cfg, p_acknowledge=0.0, p_dismiss_without_ack=0.0), cut)
    assert [h[0] for h in exp] == ["sent", "expired"] and (exp[1][1] - exp[0][1]).total_seconds() == 72 * 3600
    dig = outcomes.simulate_states(_alert("digest"), _with(cfg, p_acknowledge=0.0, p_dismiss_without_ack=0.0), cut)
    assert dig[0][0] == "digested" and dig[0][1].day == 3


def test_history_is_cut_at_the_end_of_the_data(cfg):
    from datetime import datetime
    h = outcomes.simulate_states(_alert(), _with(cfg, p_acknowledge=0.0, p_dismiss_without_ack=0.0), datetime(2026, 3, 3, 0, 0))
    assert [x[0] for x in h] == ["sent"]


def test_every_simulated_history_follows_the_allowed_transitions(cfg, full_run):
    alerts = full_run["result"]["alerts"]
    assert alerts
    for a in alerts:
        assert outcomes.check_transitions(a["history"], cfg)
    states = Counter(a["final_state"] for a in alerts)
    assert {"acted", "dismissed", "expired"} <= set(states)
    assert check_not_allowed(cfg)


def check_not_allowed(cfg):
    from datetime import datetime
    t = datetime(2026, 1, 1)
    return not outcomes.check_transitions([("sent", t, ""), ("acted", t, "")], cfg) and not outcomes.check_transitions([("expired", t, ""), ("acted", t, "")], cfg)


def test_crm_files(cfg, full_run, tmp_path):
    crm.write_outputs(full_run["result"], full_run["ctx"], cfg, tmp_path)
    from routing.common import read_csv
    log, tasks, notes, alerts = (read_csv(tmp_path / n) for n in ("crm_signal_log.csv", "crm_tasks.csv", "crm_notes.csv", "alerts.csv"))
    n_alerts = len(full_run["result"]["alerts"])
    assert len(log) == len(full_run["raw"]) and len(tasks) == len(notes) == len(alerts) == n_alerts
    assert {r["status"] for r in tasks} <= {"open", "completed", "cancelled"}
    for t in tasks:
        assert (t["status"] == "completed") == (t["state"] == "acted")
    assert all(n["author"] == "signal-router" and "Suggested next step:" in n["body"] for n in notes)
    assert {r["reason_code"] for r in log if r["final_stage"] == "suppression"} == set(cfg["suppression"]["order"])
    assert all(r["dismiss_reason"] in cfg["outcomes"]["dismiss_reasons"] for r in alerts if r["final_state"] == "dismissed")


def test_crm_files_are_byte_identical_on_a_second_write(cfg, full_run, tmp_path):
    crm.write_outputs(full_run["result"], full_run["ctx"], cfg, tmp_path / "a")
    crm.write_outputs(run_pipeline(full_run["ctx"], full_run["raw"], cfg), full_run["ctx"], cfg, tmp_path / "b")
    assert _digests(tmp_path / "a") == _digests(tmp_path / "b")


def test_digest_delivered_after_the_end_of_the_data_is_not_delivered_in_the_window(cfg):
    """A digest alert made on the last day is delivered the next weekday, after the data ends. It has no history and no crash."""
    import copy
    c = copy.deepcopy(cfg)
    c["scoring"]["alert_threshold"] = 0
    c["suppression"]["recently_alerted_days"] = 7
    names = ["Alpha Freight", "Bravo Logistics", "Cargo Nine", "Delta Haulage"]
    ctx = make_ctx([acct(f"A{i}", n, fw=50) for i, n in enumerate(names, 1)])
    last = "2026-11-30T09:00:00"
    rows = [raw(feed="hire_tracker", typ="new_hire", name=n, event=last, arrived=last, sid=f"S{i:06d}") for i, n in enumerate(names, 1)]
    res = run_pipeline(ctx, rows, c)
    digests = [a for a in res["alerts"] if a["delivery"] == "digest"]
    assert len(res["alerts"]) == 4 and len(digests) == 1
    d = digests[0]
    assert d["deliver_at"].date() > date(2026, 11, 30)
    assert d["history"] == [] and d["final_state"] == outcomes.NOT_DELIVERED
    assert all(a["final_state"] != outcomes.NOT_DELIVERED and a["history"] for a in res["alerts"] if a is not d)
    assert crm.TASK_STATUS.get(d["final_state"], "open") == "open"
