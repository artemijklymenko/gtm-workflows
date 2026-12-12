"""The registry is generated from the manifests and the evidence, and regenerating it gives the committed files."""
import json
import re
from pathlib import Path

import yaml
from agentreg import build, evidence, gate, promotion
from agentreg.stats import agent_stats
from conftest import HERE, ROOT, make_agent, scorecard_dict, write_audit


def test_the_committed_files_equal_a_fresh_run(policy):
    files, _ = build.render(ROOT, policy)
    for rel, text in files.items():
        assert (HERE / rel).read_text(encoding="utf-8") == text, rel


def test_there_is_one_registry_row_per_agent_manifest(policy):
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    manifests = sorted(p.parent.name for p in (ROOT / "agents").glob("*/agent.yaml"))
    assert sorted(a["folder"].split("/")[1] for a in reg["agents"]) == manifests
    md = (HERE / "REGISTRY.md").read_text()
    for name in manifests:
        assert f"[{name}]({name}/)" in md


def test_every_row_field_comes_from_the_manifest():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        m = yaml.safe_load((ROOT / a["folder"] / "agent.yaml").read_text())
        assert (a["name"], a["purpose"], a["owner_role"], a["status"], a["risk_tier"], a["budget"]) == (
            m["name"], m["purpose"], m["owner_role"], m["status"], m["risk_tier"], m["budget"])
        assert [s["step"] for s in a["model_steps"]] == [s["step"] for s in m["model_steps"]]
        assert [(w["tool"], w["approval"]) for w in a["writes"]] == [(t["name"], t["approval"]) for t in m["tools"] if t["kind"] == "write"]
        assert [r["tool"] for r in a["reads"]] == [t["name"] for t in m["tools"] if t["kind"] == "read"]


def test_the_package_never_names_an_agent_folder():
    names = [p.name for p in (ROOT / "agents").iterdir() if p.is_dir() and p.name != "agent-registry"]
    assert names
    for src in list((HERE / "agentreg").glob("*.py")) + [HERE / "check.py", HERE / "run.py"]:
        text = src.read_text()
        for n in names:
            assert n not in text, (src.name, n)


def test_the_gate_passes_on_the_committed_repository(policy):
    evs, vs = gate.check_all(ROOT, policy)
    new, known, stale = gate.split_known(vs, policy)
    assert new == [] and stale == []
    assert len(evs) == len(list((ROOT / "agents").glob("*/agent.yaml")))


def test_known_violations_each_have_a_reason_and_name_a_real_rule(policy):
    for k in policy["known_violations"]:
        assert k["reason"].strip() and k["rule"] in policy["rules"]
        assert (ROOT / "agents" / k["agent"] / "agent.yaml").is_file()


def test_a_known_violation_is_tolerated_and_an_unknown_one_is_not(repo, policy):
    make_agent(repo, manifest={"budget": None})
    _, vs = gate.check_all(repo, policy)
    assert [v.rule for v in vs] == ["budget-set"]
    tolerant = dict(policy, known_violations=[{"agent": "fixture-agent", "rule": "budget-set", "reason": "test"}])
    new, known, stale = gate.split_known(vs, tolerant)
    assert new == [] and len(known) == 1 and stale == []
    wrong = dict(policy, known_violations=[{"agent": "fixture-agent", "rule": "write-approval", "reason": "test"}])
    new, known, stale = gate.split_known(vs, wrong)
    assert len(new) == 1 and known == [] and stale == [("fixture-agent", "write-approval")]


def test_the_agent_that_predates_the_library_is_marked_as_having_its_own_controls():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    by = {a["name"]: a for a in reg["agents"]}
    assert by["ai-account-scoring"]["controls"].startswith("own controls")
    assert all(a["controls"] == "shared library" for n, a in by.items() if n != "ai-account-scoring")


def test_the_registry_shows_only_whether_a_model_is_configured():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        assert set(a["live"]) == {"model_configured", "run_switch_on", "recorded"}
        assert isinstance(a["live"]["model_configured"], bool)


def test_the_last_run_date_is_the_one_in_each_runs_config():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        cfg = yaml.safe_load((ROOT / a["folder"] / "config.yaml").read_text())
        expected = str(cfg["as_of"]) if cfg.get("as_of") else None
        if expected:
            assert a["last_run"] == expected


def test_eval_rows_carry_the_declared_bar_and_the_recorded_result():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        m = yaml.safe_load((ROOT / a["folder"] / "agent.yaml").read_text())
        overall = a["evals"]["rows"][0]
        assert overall["name"] == "overall" and overall["bar"] == m["evals"]["pass_bar"]["overall"]
        for r in a["evals"]["rows"]:
            if r["baseline"] is not None and r["bar"] is not None:
                assert r["baseline_met"] == (r["baseline"] >= r["bar"])


# ---- promotion --------------------------------------------------------------------------------------------------

def test_with_no_live_run_recorded_no_agent_qualifies_for_the_top_status():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    assert not any((ROOT / a["folder"] / "live" / "results").exists() for a in reg["agents"])
    assert reg["summary"]["qualify_for_live"] == 0
    assert all(a["promotion"]["earned"] != "live-with-approval" for a in reg["agents"])
    page = (HERE / "reports" / "PROMOTION.md").read_text()
    assert "0 of 8 agents qualify for live-with-approval. No live run is recorded for any agent, so none can." in page


def test_every_agent_fails_the_first_live_condition_today():
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        l1 = next(c for c in a["promotion"]["conditions"] if c["id"] == "L1")
        assert l1["met"] is False


def _earned(repo, policy, **kw):
    d = make_agent(repo, **kw)
    ev = evidence.collect(d, policy)
    vs = gate.check_agent(ev, policy)
    return promotion.earned_status(promotion.conditions(ev, vs, policy))


def test_a_clean_agent_with_a_run_earns_assisted_and_no_more(repo, policy):
    assert _earned(repo, policy) == "assisted"


def test_an_agent_with_no_scorecard_earns_nothing(repo, policy):
    assert _earned(repo, policy, scorecard=None, manifest={"status": "shadow"}) == "none"


def test_an_agent_with_no_run_earns_shadow(repo, policy):
    assert _earned(repo, policy, with_run=False, manifest={"status": "shadow"}) == "shadow"


def test_a_passing_live_scorecard_and_enough_good_decisions_earn_the_top_status(repo, policy):
    d = make_agent(repo, live_scorecard=scorecard_dict("pass", 0.95), manifest={"status": "live-with-approval"})
    events = []
    for i in range(30):
        events += [("proposed", f"P-{i}"), ("approved", f"P-{i}")]
    write_audit(d / "out" / "audit.jsonl", events)
    ev = evidence.collect(d, policy)
    conds = promotion.conditions(ev, gate.check_agent(ev, policy), policy)
    assert promotion.earned_status(conds) == "live-with-approval"


def test_too_many_edited_proposals_block_the_top_status(repo, policy):
    d = make_agent(repo, live_scorecard=scorecard_dict("pass", 0.95), manifest={"status": "live-with-approval"})
    events = []
    for i in range(30):
        events += [("proposed", f"P-{i}"), ("rejected" if i % 2 else "approved", f"P-{i}")]
    write_audit(d / "out" / "audit.jsonl", events)
    ev = evidence.collect(d, policy)
    conds = promotion.conditions(ev, gate.check_agent(ev, policy), policy)
    assert next(c for c in conds if c["id"] == "L4")["met"] is False
    assert promotion.earned_status(conds) == "assisted"


def test_a_live_model_worse_than_the_baseline_does_not_earn_the_top_status(repo, policy):
    d = make_agent(repo, live_scorecard=scorecard_dict("pass", 0.82), scorecard="pass")
    (d / "reports" / "scorecard.json").write_text(json.dumps({"baseline": scorecard_dict("pass", 0.95), "live": None}))
    ev = evidence.collect(d, policy)
    conds = promotion.conditions(ev, [], policy)
    assert next(c for c in conds if c["id"] == "L3")["met"] is False


def test_a_violation_blocks_every_status(repo, policy):
    assert _earned(repo, policy, manifest={"budget": None}) == "none"


def test_status_rank_orders_the_three_statuses():
    assert [promotion.rank(s) for s in ("shadow", "assisted", "live-with-approval", "none")] == [0, 1, 2, -1]


# ---- statistics -------------------------------------------------------------------------------------------------

def _raw_count(folder, event):
    n = 0
    for p in sorted((folder / "out").rglob("*.jsonl")):
        if "audit" in p.relative_to(folder / "out").as_posix():
            n += sum(1 for line in p.read_text().splitlines() if f'"event": "{event}"' in line)
    return n


def test_statistics_equal_a_second_count_on_the_raw_lines(policy):
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        folder = ROOT / a["folder"]
        s = a["stats"]
        assert s["proposed"] == _raw_count(folder, "proposed")
        assert s["approved"] == _raw_count(folder, "approved")
        assert s["edited"] == _raw_count(folder, "edited_and_approved")
        assert s["rejected"] == _raw_count(folder, "rejected")
        assert s["expired"] == _raw_count(folder, "expired")
        assert s["executed"] == _raw_count(folder, "executed")
        assert s["auto_applied"] == _raw_count(folder, "auto_approved") + _raw_count(folder, "crm_write")


def test_the_edit_share_is_edited_plus_rejected_over_decisions_by_people(repo, policy):
    d = make_agent(repo, with_run=False)
    write_audit(d / "out" / "audit.jsonl", [("approved", "a"), ("approved", "b"), ("edited_and_approved", "c"), ("rejected", "d"), ("auto_approved", "e"), ("expired", "f")])
    s = agent_stats(evidence.collect(d, policy))
    assert (s["decisions_by_people"], s["edited_or_rejected"], s["edited_or_rejected_share"], s["auto_applied"], s["expired"]) == (4, 2, 0.5, 1, 1)


def test_an_agent_with_no_decisions_has_no_share_rather_than_a_zero(repo, policy):
    d = make_agent(repo, with_run=False)
    s = agent_stats(evidence.collect(d, policy))
    assert s["edited_or_rejected_share"] is None and s["model_calls"] is None


def test_failed_model_steps_sent_to_a_person_are_counted(repo, policy):
    d = make_agent(repo, with_run=False)
    write_audit(d / "out" / "audit.jsonl", [("model_failed", "x"), ("model_failed", "y"), ("proposed", "z")])
    assert agent_stats(evidence.collect(d, policy))["model_failures_routed_to_person"] == 2


def test_the_run_stats_page_lists_every_agent_and_the_share():
    page = (HERE / "reports" / "RUN_STATS.md").read_text()
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    for a in reg["agents"]:
        assert f"| {a['name']} |" in page
    assert re.search(r"\d+\.\d%", page)
