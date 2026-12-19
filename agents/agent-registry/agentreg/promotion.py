"""Promotion conditions: what an agent must show to move from shadow to assisted to live-with-approval, from evidence."""
from agentreg.gate import human_decisions, live_meets_bar
from agentreg.stats import agent_stats

TIERS = ("shadow", "assisted", "live-with-approval")

RULES = {
    "shadow": "Declared in a valid manifest, clean against the policy gate, with a baseline scorecard recorded. The outputs are logged and shown to nobody.",
    "assisted": "Everything for shadow, plus audit logs that verify, a run in which people decided proposals, and adversarial cases in the eval set. A person approves every output.",
    "live-with-approval": "Everything for assisted, plus a recorded live scorecard that meets the declared bar, is at least as good as the baseline overall, and a share of edited or rejected proposals under the policy limit over enough decisions.",
}


def _tag_names(sc):
    if not sc:
        return set()
    names = {c["name"].split(":", 1)[1] for c in sc.get("checks") or [] if str(c.get("name", "")).startswith("tag:")}
    return names | set((sc.get("by_tag") or {}).keys())


def conditions(ev, violations, policy):
    """A list of dicts: tier, id, text, met, evidence. `violations` are this agent's violations, known or not."""
    base = ev["scorecard"]["baseline"]
    logs = ev["audit_logs"]
    live_sc = ev["live"]["scorecard"]
    decisions = human_decisions(ev, policy)
    stats = agent_stats(ev)
    lim = policy["promotion"]
    share = stats["edited_or_rejected_share"]
    adversarial = sorted(t for t in _tag_names(base) if "adversarial" in t or "injection" in t)
    c = []

    def add(tier, cid, text, met, evidence):
        c.append({"tier": tier, "id": cid, "text": text, "met": bool(met), "evidence": evidence})

    add("shadow", "S1", "Manifest valid and no policy violation", not violations and not ev["problems"],
        f"{len(violations)} violation(s)" if violations else "none")
    add("shadow", "S2", "Baseline scorecard recorded", base is not None, ev["scorecard"]["source"] or "no scorecard found")
    bad_logs = [x["path"] for x in logs if not x["ok"]]
    add("assisted", "A1", "Audit logs recorded and verified", bool(logs) and not bad_logs,
        f"{len(logs)} log(s), all verify" if logs and not bad_logs else (f"broken: {', '.join(bad_logs)}" if bad_logs else "no audit log committed"))
    add("assisted", "A2", "A person decided at least one proposal in the run", decisions > 0, f"{decisions} decision(s) in the logs")
    add("assisted", "A3", "Adversarial cases are in the eval set", bool(adversarial), ", ".join(adversarial) if adversarial else "no adversarial tag in the scorecard")
    add("live-with-approval", "L1", "A live scorecard is recorded", live_sc is not None,
        "live/results/scorecard.json found" if live_sc else "no live run recorded")
    add("live-with-approval", "L2", "The live scorecard meets the declared bar", live_meets_bar(ev),
        f"live verdict {live_sc.get('verdict')}" if live_sc else "no live scorecard")
    better = bool(live_sc and base and (live_sc.get("pass_rate") or 0) >= (base.get("pass_rate") or 0))
    add("live-with-approval", "L3", "The live model is at least as good as the baseline overall", better,
        f"live {live_sc.get('pass_rate')} against baseline {base.get('pass_rate')}" if live_sc and base else "needs both scorecards")
    enough = stats["decisions_by_people"] >= lim["min_decisions_for_quality_signal"]
    ok_share = enough and share is not None and share <= lim["max_edit_or_reject_share"]
    add("live-with-approval", "L4", f"At most {int(lim['max_edit_or_reject_share'] * 100)}% of proposals edited or rejected over at least {lim['min_decisions_for_quality_signal']} decisions", ok_share,
        f"{stats['decisions_by_people']} decisions, {int(round((share or 0) * 100))}% edited or rejected" if share is not None else "no decisions recorded")
    return c


def earned_status(conds):
    """The highest tier whose conditions, and those of every lower tier, are all met. 'none' when shadow is not met."""
    earned = "none"
    for tier in TIERS:
        if all(x["met"] for x in conds if x["tier"] == tier):
            earned = tier
        else:
            break
    return earned


def rank(status):
    return TIERS.index(status) if status in TIERS else -1
