"""Collections worklist: who to chase, in what order, and who should do it."""
from collections import defaultdict

from .ledger import ZERO

HEADER = ["rank", "customer_id", "customer", "csm_id", "suggested_owner", "overdue_eur", "oldest_days_past_due", "typical_lateness_days",
          "days_later_than_pattern", "disputed", "usage_share", "health_days_late", "priority_score", "reason"]


def build(snapshot, history, world, cfg, cut):
    wc = cfg["worklist"]
    per = defaultdict(list)
    for s in snapshot.values():
        past = (cut - s.invoice.due_date).days
        if s.balance > 0 and past > wc["min_days_past_due"]:
            per[s.invoice.customer_id].append((s, past))
    rows = []
    for cid, items in per.items():
        amount = sum((s.balance for s, _ in items), ZERO)
        oldest = max(p for _, p in items)
        typ, basis = history.typical(cid)
        excess = oldest - typ
        disputed = [s for s, _ in items if s.disputed]
        churned = world.churned_known(cid, cut)
        if not (excess > wc["excess_over_pattern_days"] or oldest > wc["always_days_past_due"] or disputed or churned):
            continue
        health = world.latest_health(cid, cut)
        usage = world.usage_share(health)
        hlate = world.days_late_90(health)
        declining = (usage is not None and usage < wc["cs_usage_below"]) or (hlate is not None and hlate >= wc["cs_late_days"])
        if disputed:
            owner = "csm"
            reason = f"Invoice {disputed[0].invoice.invoice_id} disputed. {oldest} days past due."
        elif churned:
            owner = "finance"
            reason = f"Customer has churned and the invoice is unpaid. {oldest} days past due."
        elif excess > wc["excess_over_pattern_days"] and declining:
            owner = "csm"
            reason = f"{oldest} days past due against a usual {typ:.0f} days late, and health is declining."
        elif excess > wc["excess_over_pattern_days"]:
            owner = "finance"
            reason = f"{oldest} days past due against a usual {typ:.0f} days late."
        else:
            owner = "finance"
            reason = f"{oldest} days past due, in line with a usual {typ:.0f} days late."
        if basis != "customer" and not (disputed or churned):
            reason += " Usual lateness is the segment figure: little history."
        score = float(amount) * (1 + max(0.0, excess) / 30.0)
        rows.append({"customer_id": cid, "customer": world.name(cid), "csm_id": world.customers[cid]["csm_id"], "suggested_owner": owner,
                     "overdue_eur": amount, "oldest_days_past_due": oldest, "typical_lateness_days": round(typ, 1),
                     "days_later_than_pattern": round(excess, 1), "disputed": "true" if disputed else "false",
                     "usage_share": "" if usage is None else round(usage, 2), "health_days_late": "" if hlate is None else hlate,
                     "priority_score": round(score, 2), "reason": reason})
    rows.sort(key=lambda r: (-r["priority_score"], r["customer_id"]))
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows
