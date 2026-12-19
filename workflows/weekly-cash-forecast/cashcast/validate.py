"""Checks the early warning against the answer key and the shared churn data. The only reader of answer/."""
from collections import Counter

from .util import ROOT, parse_date, read_csv


def load_truth(answer_dir, cfg):
    prof = {r["customer_id"]: r for r in read_csv(answer_dir / "payer_profiles.csv")}
    cust = {r["customer_id"]: r for r in read_csv(ROOT / cfg["data_dir"] / "customers.csv")}
    return prof, cust


def evaluate(flag_rows, answer_dir, cfg):
    """flag_rows: {customer_id: {"first": date, ...}}. Returns the counts used in EARLY_WARNING.md."""
    prof, cust = load_truth(answer_dir, cfg)
    lead = cfg["early_warning"]["lead_days_min"]
    det = sorted(c for c, p in prof.items() if p["profile"] == "deteriorating")
    event = {c: parse_date(r["churn_or_downgrade_date"]) for c, r in cust.items() if r["status"] in ("churned", "downgraded") and r["churn_or_downgrade_date"]}
    out = {"deteriorating": len(det), "deteriorating_flagged": sum(c in flag_rows for c in det)}
    det_event = [c for c in det if c in event]
    out["det_with_event"] = len(det_event)
    out["det_with_event_flagged_early"] = sum(c in flag_rows and (event[c] - flag_rows[c]["first"]).days >= lead for c in det_event)
    out["events"] = len(event)
    ev_flag = [c for c in event if c in flag_rows]
    out["events_flagged"] = len(ev_flag)
    out["events_flagged_early"] = sum((event[c] - flag_rows[c]["first"]).days >= lead for c in ev_flag)
    out["events_flagged_after"] = sum(flag_rows[c]["first"] >= event[c] for c in ev_flag)
    out["events_with_history"] = sum(int(prof[c]["invoices"]) >= cfg["early_warning"]["min_invoices"] for c in event)
    out["events_with_history_flagged_early"] = sum(c in flag_rows and (event[c] - flag_rows[c]["first"]).days >= lead
                                                   for c in event if int(prof[c]["invoices"]) >= cfg["early_warning"]["min_invoices"])
    flagged = sorted(flag_rows)
    out["flagged"] = len(flagged)
    false_alarm = [c for c in flagged if prof[c]["profile"] != "deteriorating" and c not in event]
    out["false_alarms"] = len(false_alarm)
    out["false_alarm_profiles"] = dict(sorted(Counter(prof[c]["profile"] + (", partial payer" if prof[c]["partial_payer"] == "true" else "") for c in false_alarm).items()))
    out["flagged_deteriorating"] = sum(prof[c]["profile"] == "deteriorating" for c in flagged)
    out["flagged_event_not_det"] = sum(prof[c]["profile"] != "deteriorating" and c in event for c in flagged)
    out["steady_late_flagged"] = sum(prof[c]["profile"] == "chronic" for c in flagged)
    out["chronic"] = sum(p["profile"] == "chronic" for p in prof.values())
    out["det_missed"] = [c for c in det if c not in flag_rows]
    out["det_missed_invoices"] = {c: int(prof[c]["invoices"]) for c in out["det_missed"]}
    return out
