"""Build the registry: one record per agent, generated from manifests and evidence. Nothing here is typed by hand."""
from agentreg import gate, promotion
from agentreg.permissions import agent_access, classify, matrix
from agentreg.stats import agent_stats


def eval_rows(ev):
    """One row per model step, plus overall: baseline result against the declared bar, and live when recorded."""
    raw = ev["raw"]
    bar = (raw.get("evals") or {}).get("pass_bar") if isinstance(raw.get("evals"), dict) else {}
    bar = bar if isinstance(bar, dict) else {}
    base = ev["scorecard"]["baseline"]
    live = ev["live"]["scorecard"]
    steps = list((bar.get("by_step") or {}).keys())
    steps += [s["step"] for s in raw.get("model_steps") or [] if isinstance(s, dict) and "step" in s and s["step"] not in steps]

    def row(label, declared, group):
        def actual(sc):
            if not sc:
                return None
            if group == "overall":
                return sc.get("pass_rate")
            return ((sc.get("by_step") or {}).get(label) or {}).get("pass_rate")
        b, lv = actual(base), actual(live)
        return {"name": label, "bar": declared, "baseline": b, "baseline_met": None if b is None or declared is None else b >= declared,
                "live": lv, "live_met": None if lv is None or declared is None else lv >= declared}

    rows = [row("overall", bar.get("overall"), "overall")]
    for s in steps:
        rows.append(row(s, (bar.get("by_step") or {}).get(s), "step"))
    return rows


def missing_evidence(ev, policy):
    m = []
    if ev["scorecard"]["baseline"] is None:
        m.append("baseline scorecard")
    if not ev["audit_logs"]:
        m.append("audit log")
    if not ev["queue"]:
        m.append("approval queue")
    if ev["live"]["scorecard"] is None:
        m.append("live scorecard")
    if ev["last_run"] is None:
        m.append("run date")
    if ev["model_calls"] is None:
        m.append("model call count")
    return m


def build(root, policy=None):
    policy = policy or gate.load_policy()
    evs, violations = gate.check_all(root, policy)
    new, known, _ = gate.split_known(violations, policy)
    known_set = {(x.agent, x.rule) for x in known}
    agents = []
    for ev in evs:
        raw = ev["raw"]
        mine = [x for x in violations if x.agent == ev["name"]]
        conds = promotion.conditions(ev, mine, policy)
        tools = [t for t in raw.get("tools") or [] if isinstance(t, dict)]
        stats = agent_stats(ev)
        steps = [s for s in raw.get("model_steps") or [] if isinstance(s, dict)]
        agents.append({
            "name": ev["name"],
            "folder": f"agents/{ev['folder']}",
            "purpose": raw.get("purpose"),
            "owner_role": raw.get("owner_role"),
            "status": raw.get("status"),
            "risk_tier": raw.get("risk_tier"),
            "controls": "shared library" if ev["scan"]["shared_library"] else "own controls, not the shared library",
            "model_steps": [{"step": s.get("step"), "decides": s.get("what_it_decides"), "baseline": s.get("baseline")} for s in steps],
            "reads": [{"tool": t["name"], "target": t.get("target"), "system": classify(t.get("target", ""), policy["systems"])} for t in tools if t.get("kind") == "read"],
            "data_read": raw.get("data_read") or [],
            "data_never_read": raw.get("data_never_read") or [],
            "writes": [{"tool": t["name"], "target": t.get("target"), "approval": t.get("approval"), "system": classify(t.get("target", ""), policy["systems"])}
                       for t in tools if t.get("kind") == "write"],
            "budget": raw.get("budget"),
            "evals": {"scorecard_source": ev["scorecard"]["source"], "scorecard_kind": ev["scorecard"]["kind"],
                      "verdict": (ev["scorecard"]["baseline"] or {}).get("verdict"),
                      "cases": (ev["scorecard"]["baseline"] or {}).get("total"), "rows": eval_rows(ev)},
            "live": {"model_configured": ev["live"]["model_configured"], "run_switch_on": ev["live"]["run_switch"], "recorded": ev["live"]["scorecard"] is not None},
            "last_run": ev["last_run"], "last_run_source": ev["last_run_source"],
            "stats": stats,
            "violations": [{"rule": x.rule, "message": x.message, "known": (x.agent, x.rule) in known_set} for x in mine],
            "missing_evidence": missing_evidence(ev, policy),
            "promotion": {"declared": raw.get("status"), "earned": promotion.earned_status(conds), "conditions": conds},
        })
    used, rows = matrix(evs, policy["systems"])
    return {"as_of": str(policy["as_of"]), "agents": agents, "systems": used,
            "permissions": [{"agent": r["agent"], "cells": r["cells"]} for r in rows],
            "summary": {"agents": len(agents), "violations": len(new), "known_violations": len(known),
                        "qualify_for_live": sum(1 for a in agents if a["promotion"]["earned"] == "live-with-approval")}}, evs, violations
