"""Which step changes the plan least: the signal-driven follow-up or the reporting-line inference?

Runs the pipeline three times without writing files: in full, without inference, without signals.
"""
from .agent import run_pipeline


def _entry(result):
    out = {}
    for t in result["touches"]:
        if t["kind"] == "entry" and t["status"] == "planned":
            out.setdefault(t["account_id"], []).append((int(t["seq"]), t["contact_id"]))
    return {k: sorted(v) for k, v in out.items()}


def _signal_touches(result):
    return sorted((t["account_id"], t["contact_id"], t["signal_id"]) for t in result["touches"] if t["kind"] == "signal" and t["status"] == "planned")


def _step1_drafts(result):
    return {t["account_id"]: t["draft"] for t in result["touches"] if t["kind"] == "entry" and t["seq"] == 1}


def cut_analysis(build, full, truth, client=None, root=None):
    from .validate import validate
    no_inf = run_pipeline(build, client=client, root=root, demo=False, use_inference=False, write=False)
    no_sig = run_pipeline(build, client=client, root=root, demo=False, use_signals=False, write=False)
    n = len(full["coverage"])
    fe, ie, se = _entry(full), _entry(no_inf), _entry(no_sig)
    plan_changed_by_inference = sum(1 for a in fe if fe[a] != ie.get(a))
    step1_changed_by_inference = sum(1 for a in fe if [x for x in fe[a] if x[0] == 1] != [x for x in ie.get(a, []) if x[0] == 1])
    plan_changed_by_signals = sum(1 for a in fe if fe[a] != se.get(a))
    sig_full, _sig_none = _signal_touches(full), _signal_touches(no_sig)
    draft_f, draft_s = _step1_drafts(full), _step1_drafts(no_sig)
    drafts_changed_by_signals = sum(1 for a in draft_f if draft_f[a] != draft_s.get(a))
    touches_full = sum(1 for t in full["touches"] if t["status"] == "planned")
    touches_sig = sum(1 for t in no_sig["touches"] if t["status"] == "planned")
    v_full, v_inf = validate(full, truth), validate(no_inf, truth)
    gate_full, gate_inf = v_full["assistant_gate"], v_inf["assistant_gate"]
    inf_touches = sum(1 for a in fe for i, x in enumerate(fe[a]) if i >= len(ie.get(a, [])) or ie[a][i] != x)
    sig_touches_changed = len(sig_full) + drafts_changed_by_signals
    least = "signal follow-up" if (plan_changed_by_signals, sig_touches_changed) < (plan_changed_by_inference, inf_touches) else "reporting-line inference"
    return {"accounts": n,
            "inference": {"plans_changed": plan_changed_by_inference, "touches_changed": inf_touches, "step1_changed": step1_changed_by_inference, "share_plans_changed": round(plan_changed_by_inference / n, 4),
                          "assistant_gates_with": gate_full["n"], "assistant_gates_without": gate_inf["n"],
                          "step1_right_role_with": v_full["plan_vs_truth"]["step1"]["accuracy"], "step1_right_role_without": v_inf["plan_vs_truth"]["step1"]["accuracy"],
                          "step1_largest_team_with": v_full["plan_vs_truth"]["step1_largest_true_team"]["accuracy"], "step1_largest_team_without": v_inf["plan_vs_truth"]["step1_largest_true_team"]["accuracy"],
                          "step1_largest_team_accounts": v_full["plan_vs_truth"]["step1_largest_true_team"]["accounts_with_two_or_more_owners"],
                          "step3_right_role_with": v_full["plan_vs_truth"]["step3"]["accuracy"], "step3_right_role_without": v_inf["plan_vs_truth"]["step3"]["accuracy"]},
            "signals": {"plans_changed": plan_changed_by_signals, "touches_changed": sig_touches_changed, "signal_touches": len(sig_full), "step1_drafts_changed": drafts_changed_by_signals,
                        "touches_with": touches_full, "touches_without": touches_sig, "share_touches_added": round((touches_full - touches_sig) / touches_full, 4) if touches_full else 0.0,
                        "share_step1_drafts_changed": round(drafts_changed_by_signals / n, 4)},
            "least_change": least}
