"""Markdown for the early warning check. Takes the counts that validate.py produced."""
from .render import pct, table


def early_warning_md(cfg, ctx, r):
    ec = cfg["early_warning"]
    L = ["# Early warning check", ""]
    L.append(f"The early warning flags a customer whose lateness is rising: at least {ec['min_invoices']} settled invoices, a slope of at least {ec['min_slope_days']} days per invoice and a latest lateness of at least {ec['min_latest_lateness']} days. "
             f"A second flag fires when an open invoice is already {ec['breach_margin_days']} days later than the worst of the customer's last {ec['breach_lookback']}. Flags are checked every Monday of the window. "
             "The answer key (the planted payer behaviour) and the churn data are used here only to score the flags. The pipeline never reads them. The data is synthetic.")
    L.append("")
    L.append("| Measure | Count |")
    L.append("|---|---:|")
    rows = [
        ("Customers flagged at some point", r["flagged"]),
        ("Planted deteriorating payers", r["deteriorating"]),
        ("Planted deteriorating payers flagged", r["deteriorating_flagged"]),
        ("Customers that churned or downgraded", r["events"]),
        (f"Of those, with at least {ec['min_invoices']} invoices (enough history to see a trend)", r["events_with_history"]),
        ("Churned or downgraded customers flagged at any time", r["events_flagged"]),
        (f"Flagged at least {ec['lead_days_min']} days before the churn or downgrade date", r["events_flagged_early"]),
        ("Flagged only on or after the churn or downgrade date", r["events_flagged_after"]),
        ("False alarms (flagged, not planted deteriorating, no churn or downgrade)", r["false_alarms"]),
    ]
    for a, b in rows:
        L.append(f"| {a} | {b} |")
    L.append("")
    L.append("## Reading it")
    L.append("")
    L.append(f"- Planted deteriorating payers: {r['deteriorating_flagged']} of {r['deteriorating']} flagged." +
             (f" Missed: {', '.join(f'{c} ({n} invoices)' for c, n in r['det_missed_invoices'].items())}." if r["det_missed"] else ""))
    L.append(f"- Of the {r['events']} customers that churned or downgraded, {r['events_flagged_early']} were flagged at least {ec['lead_days_min']} days ahead. "
             f"{r['events'] - r['events_with_history']} of the {r['events']} had too few invoices for a trend to exist, so no lateness rule could flag them.")
    L.append(f"- Flags that came before a churn or downgrade: {r['events_flagged_early']} of {r['flagged']} flagged customers. False alarms: {r['false_alarms']} of {r['flagged']}.")
    if r["false_alarm_profiles"]:
        L.append("- False alarms by planted behaviour: " + ", ".join(f"{k} {v}" for k, v in r["false_alarm_profiles"].items()) + ".")
    L.append(f"- Steady late payers flagged: {r['steady_late_flagged']} of {r['chronic']} chronic late payers. A rule that flags a steady late payer is wrong, because their lateness is not rising.")
    g = cfg["generator"]
    L.append(f"- Late payment warns of some churn and misses the rest. The generator plants deterioration with {round(g['deteriorating_if_declining'] * 100)}% probability for customers who churn, downgrade or show late invoices in their health data and {round(g['deteriorating_otherwise'] * 100)}% for the rest, so this check is partly circular. It shows the rule can find planted deterioration, not how often real churners pay later first.")
    L.append("")
    return "\n".join(L)
