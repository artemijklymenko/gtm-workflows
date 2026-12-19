"""Markdown reports from the registry dict. Pure functions: the same registry gives the same text."""
from agentreg.promotion import RULES, TIERS, rank


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def yn(x):
    return "n/a" if x is None else ("yes" if x else "no")


def _link(a):
    return f"[{a['name']}](../{a['folder'].split('/', 1)[1]}/)"


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


def registry_md(reg):
    s = reg["summary"]
    out = ["# Agent registry", "",
           f"Generated from every `agents/*/agent.yaml` and the evidence each agent committed. State as of {reg['as_of']}. Do not edit by hand: `python agents/agent-registry/run.py` rewrites it.", "",
           f"{s['agents']} agents. {s['qualify_for_live']} qualify for live-with-approval on the evidence. "
           f"{s['violations']} policy violations and {s['known_violations']} known violations (named in `policy.yaml`).", "",
           "## One row per agent", "",
           "| Agent | Purpose | Owner role | Status | Risk tier | Model steps | Reads | Writes and how each is approved | Budget per run | Baseline against bar | Live run | Last run |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for a in reg["agents"]:
        ov = a["evals"]["rows"][0] if a["evals"]["rows"] else {}
        base = "no scorecard" if a["evals"]["verdict"] is None else f"{a['evals']['verdict']}: {pct(ov.get('baseline'))} against {pct(ov.get('bar'))}"
        live = "recorded" if a["live"]["recorded"] else ("none recorded, model configured" if a["live"]["model_configured"] else "none recorded, no model configured")
        b = a["budget"] or {}
        budget = f"{b.get('max_calls_per_run', 'n/a')} calls, {b.get('max_output_tokens_per_run', 'n/a')} output tokens"
        writes = ", ".join(f"{w['tool']} ({w['approval']})" for w in a["writes"]) or "none"
        reads = ", ".join(r["tool"] for r in a["reads"]) or "none"
        steps = ", ".join(m["step"] for m in a["model_steps"]) or "none"
        out.append("| " + " | ".join(_cell(x) for x in (_link(a), a["purpose"], a["owner_role"], a["status"], a["risk_tier"], steps, reads, writes, budget, base, live,
                                                         a["last_run"] or "not recorded")) + " |")
    out += ["", "## Baseline result against the declared bar, per step", "",
            "The baseline is the rules back end. A blank bar means the manifest declares none for that step. Live scores appear only when a live scorecard is recorded.", "",
            "| Agent | Step | Bar | Baseline | Met | Live |", "| --- | --- | --- | --- | --- | --- |"]
    for a in reg["agents"]:
        for r in a["evals"]["rows"]:
            out.append(f"| {a['name']} | {r['name']} | {pct(r['bar']) if r['bar'] is not None else ''} | {pct(r['baseline'])} | {yn(r['baseline_met'])} | {pct(r['live'])} |")
    out += ["", "## Controls and evidence", "",
            "| Agent | Controls | Live model configured | Live switch on | Approval queue files | Audit logs | Missing evidence |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for a in reg["agents"]:
        out.append(f"| {a['name']} | {a['controls']} | {yn(a['live']['model_configured'])} | {yn(a['live']['run_switch_on'])} | {a['stats']['queue_files']} | {a['stats']['logs']} | "
                   f"{', '.join(a['missing_evidence']) or 'none'} |")
    out += ["", "## Policy violations", ""]
    rows = [(a["name"], v) for a in reg["agents"] for v in a["violations"]]
    if not rows:
        out.append("None.")
    else:
        out += ["| Agent | Rule | What the gate found | Known |", "| --- | --- | --- | --- |"]
        out += [f"| {n} | {v['rule']} | {_cell(v['message'])} | {yn(v['known'])} |" for n, v in rows]
    return "\n".join(out) + "\n"


def promotion_md(reg, policy):
    q = reg["summary"]["qualify_for_live"]
    out = ["# Promotion conditions", "",
           "What an agent has to show to move up. Each condition is read from evidence the agent committed. A missing file counts as not met.", "",
           "| Status | What it takes |", "| --- | --- |"]
    out += [f"| {t} | {RULES[t]} |" for t in TIERS]
    lim = policy["promotion"]
    out += ["", f"The quality signal in the last tier uses the policy limits: at most {int(lim['max_edit_or_reject_share'] * 100)}% edited or rejected, over at least {lim['min_decisions_for_quality_signal']} decisions by people.", "",
            "## Result", "",
            f"{q} of {len(reg['agents'])} agents qualify for live-with-approval. "
            + ("No live run is recorded for any agent, so none can." if not any(a["live"]["recorded"] for a in reg["agents"]) else ""), "",
            "| Agent | Declared status | Earned on the evidence | Declared ahead of evidence | First condition not met |", "| --- | --- | --- | --- | --- |"]
    ahead = []
    for a in reg["agents"]:
        first = next((f"{c['id']}: {c['text']}" for c in a["promotion"]["conditions"] if not c["met"]), "none")
        is_ahead = rank(a["promotion"]["declared"]) > rank(a["promotion"]["earned"])
        if is_ahead:
            ahead.append(a["name"])
        out.append(f"| {a['name']} | {a['promotion']['declared']} | {a['promotion']['earned']} | {yn(is_ahead)} | {_cell(first)} |")
    out += ["", "Earned means every condition of that status and of every lower status is met. Declared ahead of evidence means the manifest claims a higher status than the conditions support today. "
            "The gate fails the status rules in `policy.yaml` for a missing scorecard, missing adversarial cases, no decisions and no live run. A person deciding proposals is read from the logs, and here those are simulated reviewers, so the assisted condition shows that the approval queue is wired and used, not that real people used it.", "",
            f"Declared ahead of evidence: {', '.join(ahead) if ahead else 'none'}.", ""]
    for a in reg["agents"]:
        out += [f"## {a['name']}", "", "| Id | Status it counts toward | Condition | Met | Evidence |", "| --- | --- | --- | --- | --- |"]
        out += [f"| {c['id']} | {c['tier']} | {c['text']} | {yn(c['met'])} | {_cell(c['evidence'])} |" for c in a["promotion"]["conditions"]]
        out.append("")
    return "\n".join(out)


def permissions_md(reg):
    out = ["# Permissions matrix", "",
           "Agents against the systems their tools touch, from each manifest. The system of a tool comes from keywords in its declared target, listed in `policy.yaml`. "
           "In brackets is the approval type of each write: `required` means a person approves it, `auto-logged` means it is applied and written to the audit log.", "",
           "| Agent | " + " | ".join(reg["systems"]) + " |", "| --- | " + " | ".join("---" for _ in reg["systems"]) + " |"]
    for r in reg["permissions"]:
        out.append(f"| {r['agent']} | " + " | ".join(r["cells"][s] for s in reg["systems"]) + " |")
    out += ["", "## Every tool", "", "| Agent | Tool | Kind | Approval | System | Declared target |", "| --- | --- | --- | --- | --- | --- |"]
    for a in reg["agents"]:
        for r in a["reads"]:
            out.append(f"| {a['name']} | {r['tool']} | read | none | {r['system']} | {_cell(r['target'])} |")
        for w in a["writes"]:
            out.append(f"| {a['name']} | {w['tool']} | write | {w['approval']} | {w['system']} | {_cell(w['target'])} |")
    return "\n".join(out) + "\n"


def run_stats_md(reg):
    out = ["# Run statistics", "",
           "Counted from the audit logs and approval queue files each agent committed from its last run. Demo logs in an agent folder are included. "
           "Every decision in these logs was made by a simulated reviewer that follows scripted inputs, not by a person, so the figures below describe how the rules baseline and the scripts behave. They are not a measure of real quality. "
           "With real reviewers, the share of decided proposals that were edited or rejected is the cheapest quality signal there is, and the same page would show it. "
           "It is computed only from decisions recorded as made by a reviewer. Writes applied without a reviewer are shown separately.", "",
           "| Agent | Proposed | Approved | Edited | Rejected | Expired | Applied without a person | Executed | Edited or rejected | Model step failures sent to a person | Model calls against budget |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    tot = {k: 0 for k in ("proposed", "approved", "edited", "rejected", "expired", "auto_applied", "executed")}
    for a in reg["agents"]:
        s = a["stats"]
        for k in tot:
            tot[k] += s[k]
        calls = "not recorded" if s["model_calls"] is None else f"{s['model_calls']} of {s['call_budget']}" if s["call_budget"] else str(s["model_calls"])
        out.append(f"| {a['name']} | {s['proposed']} | {s['approved']} | {s['edited']} | {s['rejected']} | {s['expired']} | {s['auto_applied']} | {s['executed']} | "
                   f"{pct(s['edited_or_rejected_share'])} | {s['model_failures_routed_to_person']} | {calls} |")
    decided = tot["approved"] + tot["edited"] + tot["rejected"]
    share = pct((tot["edited"] + tot["rejected"]) / decided) if decided else "n/a"
    out += [f"| All agents | {tot['proposed']} | {tot['approved']} | {tot['edited']} | {tot['rejected']} | {tot['expired']} | {tot['auto_applied']} | {tot['executed']} | "
            f"{share} ({tot['edited'] + tot['rejected']} of {decided}) | | |", "",
            "Notes:", "",
            "- Approved counts decisions by a person without an edit. Edited counts approvals with a change. Auto-approved proposals are in the applied column, not in approved.",
            "- Applied without a person counts auto-approved proposals and writes logged as automatic CRM writes.",
            "- The committed runs use the rules baseline, which never fails a model step, so a zero in the failures column is expected. The control that routes a failed step to a person is tested in the shared library.",
            "- A blank share means no decision by a person is in the logs. Model calls come from the run summary each agent wrote, where there is one.", ""]
    srcs = [f"- {a['name']}: {a['stats']['model_calls_source']}" for a in reg["agents"] if a["stats"]["model_calls_source"]]
    return "\n".join(out + ["Sources of the call counts:", ""] + srcs) + "\n"
