"""The entry plan (first three contacts, with reasons) and the signal-driven touches with their rate limits."""
from datetime import timedelta

from .mapping import subtree_size
from .taxonomy import SENIORITY_RANK

EXEC_ROLES = ("budget_owner", "executive_sponsor", "technical_evaluator")
ROLE_PHRASE = {"problem_owner": "Owns the scheduling problem day to day", "budget_owner": "Holds the budget",
               "executive_sponsor": "Executive sponsor", "technical_evaluator": "Will review it technically", "user": "Uses the schedule every day",
               "procurement_legal": "Runs the supplier and contract review"}


def _rank(amap, cid):
    return SENIORITY_RANK.get(amap["nodes"][cid]["cls"]["seniority"], 0)


def _pick(amap, role, used, given_only=False):
    pool = [c for c, p in sorted(amap["nodes"].items()) if p["cls"]["role"] == role and c not in used]
    if not pool:
        return None, 0
    if role in ("problem_owner", "user"):
        key = lambda c: (-subtree_size(amap, c, given_only), -_rank(amap, c), c)       # noqa: E731
    else:
        key = lambda c: (-_rank(amap, c), c)                                           # noqa: E731
    return sorted(pool, key=key)[0], len(pool)


def _route(amap, target):
    """The contact to write to for a target. An executive with an assistant is reached through the assistant."""
    if _rank(amap, target) >= SENIORITY_RANK["vp"]:
        ass = amap["assistants"].get(target, [])
        if ass:
            e = amap["parent"][ass[0]]
            return ass[0], e["kind"] == "inferred"
    return target, False


def _title(amap, cid):
    return amap["nodes"][cid]["title"].strip() or "no title"


def entry_plan(account, amap, cfg, use_inference=True):
    """Returns (steps, skipped). A step is a dict that touch_plan.csv is built from."""
    pl = cfg["entry_plan"]
    order = pl["enterprise"] if account["segment_id"] in pl["enterprise_segments"] else pl["default"]
    offsets = cfg["rules"]["step_offsets_days"]
    from .common import as_of
    start = as_of(cfg)
    used, steps, skipped = set(), [], []
    for pos, role in enumerate(order):
        chosen, n, via = None, 0, role
        for r in [role] + pl["fallback"].get(role, []):
            chosen, n = _pick(amap, r, used)
            if chosen:
                via = r
                break
        if not chosen:
            skipped.append({"role": role, "reason": f"no {role.replace('_', ' ')} found in the directory"})
            continue
        used.add(chosen)
        contact, via_assistant_inferred = _route(amap, chosen)
        via_assistant = contact != chosen
        depends = via_assistant_inferred
        if n > 1 and via in ("problem_owner", "user"):
            alt, _ = _pick(amap, via, used - {chosen}, given_only=True)
            depends = depends or alt != chosen
        why = f"{ROLE_PHRASE.get(via, via)} ({_title(amap, chosen)})."
        if via != role:
            why = f"No {role.replace('_', ' ')} found, so {via.replace('_', ' ')} stands in. " + why
        if pos == 0:
            why += " Starts here to learn how rosters are built today."
            if n > 1 and via == "problem_owner":
                why += f" Chosen from {n} owners as the one with the most people beneath in the map."
        elif len(steps) == 1:
            why += " Brought in second with what step 1 learned."
        else:
            why += " Brought in third, once the problem is on the table."
        if via_assistant:
            why += f" Reached through their assistant ({_title(amap, contact)})" + (", a link inferred from the title." if via_assistant_inferred else ".")
        if depends:
            why += " This step depends on an inferred line."
        steps.append({"seq": len(steps) + 1, "contact_id": contact, "target_contact_id": chosen, "target_role": via, "via_assistant": via_assistant,
                      "planned_date": (start + timedelta(days=offsets[min(pos, len(offsets) - 1)])).isoformat(), "reason": why,
                      "depends_on_inferred_line": depends, "kind": "entry", "signal_id": ""})
    return steps, skipped


def signal_touches(account, amap, steps, signals, cfg):
    """Turn the signals of one account into touches or held entries. Newest first, so the freshest signal gets the touch.

    Returns (touches, outcomes). `outcomes` has one row per signal: planned, merged_into_entry_step_1, held or no_contact.
    """
    from .common import as_of
    rules, today = cfg["rules"], as_of(cfg)
    rl = rules["rate_limit"]
    touches, outcomes = [], []
    counts = {}
    for s in steps:
        counts[s["contact_id"]] = counts.get(s["contact_id"], 0) + 1
    accepted_dates = []
    for sig in sorted(signals, key=lambda s: (s["date"], s["signal_id"]), reverse=True):
        sid = sig["signal_id"]
        if any(abs((sig["date"] - d).days) < rl["per_account_days"] for d in accepted_dates):
            outcomes.append({"signal_id": sid, "status": "held", "reason": f"another signal touch for this account is planned within {rl['per_account_days']} days"})
            continue
        target, role, choice_uses_inferred = None, None, False
        for r in cfg["signal_targets"][sig["signal_type"]]:
            if r == "signal_contact":
                c = (sig.get("contact_id") or "").strip()
                if c in amap["nodes"] and amap["nodes"][c]["cls"]["role"] not in ("not_relevant", "unclear", "executive_assistant"):
                    target, role = c, amap["nodes"][c]["cls"]["role"]
                    break
                continue
            target, n_pool = _pick(amap, r, set())
            if target:
                role = r
                if n_pool > 1 and r in ("problem_owner", "user"):
                    alt, _ = _pick(amap, r, set(), given_only=True)
                    choice_uses_inferred = alt != target
                break
        if not target:
            outcomes.append({"signal_id": sid, "status": "no_contact", "reason": "no suitable contact in the map"})
            continue
        contact, inferred_route = _route(amap, target)
        first = steps[0] if steps else None
        if first and first["target_contact_id"] == target and first["signal_id"]:
            outcomes.append({"signal_id": sid, "status": "held", "reason": "step 1 to the same contact already carries a newer signal"})
            continue
        if first and first["target_contact_id"] == target:
            first["signal_id"] = sid
            first["reason"] += f" Signal on {sig['date'].isoformat()}: {sig['signal_type'].replace('_', ' ')}."
            outcomes.append({"signal_id": sid, "status": "merged_into_entry_step_1", "reason": "the signal goes to the same contact as step 1"})
            accepted_dates.append(sig["date"])
            continue
        if counts.get(contact, 0) >= rl["per_contact_max"]:
            outcomes.append({"signal_id": sid, "status": "held", "reason": f"contact already has {rl['per_contact_max']} touches in {rl['per_contact_days']} days"})
            continue
        counts[contact] = counts.get(contact, 0) + 1
        accepted_dates.append(sig["date"])
        why = (f"Signal on {sig['date'].isoformat()}: {sig['signal_type'].replace('_', ' ')}. Goes to {role.replace('_', ' ')} ({_title(amap, target)}).")
        if contact != target:
            why += " Reached through their assistant."
        if inferred_route or choice_uses_inferred:
            why += " This step depends on an inferred line."
        touches.append({"seq": 0, "contact_id": contact, "target_contact_id": target, "target_role": role, "via_assistant": contact != target,
                        "planned_date": today.isoformat(), "reason": why, "depends_on_inferred_line": inferred_route or choice_uses_inferred, "kind": "signal", "signal_id": sid})
        outcomes.append({"signal_id": sid, "status": "planned", "reason": ""})
    return touches, outcomes
