"""Build the inputs the shared data does not have, and the answer key that says what was planted.

The pipeline never reads the answer key. Only validation does."""
import csv
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .common import add_months, month_of, parse_date, read_csv, write_csv
from .crediting import DEAL_FIELDS

REP_FIELDS = ["rep_id", "name", "role", "manager_id", "start_date", "segments_covered", "annual_quota_eur"]
HIST_FIELDS = ["deal_id", "change_seq", "from_stage", "to_stage", "changed_at", "amount_eur"]
CHANGE_FIELDS = ["change_id", "recorded_date", "deal_id", "change_type", "new_value", "note"]
DISPUTE_FIELDS = ["dispute_id", "filed_date", "rep_id", "line_id", "deal_id", "reason", "resolved_date", "approver_role", "decision",
                  "adjustment_eur", "resolution_note"]
APPROVAL_FIELDS = ["deal_id", "approved_date", "approver_role"]


def _deal(did, account, owner, close, amount, source="inbound", sdr="", term="12", terms="30", created=None, outcome="won", seats="40"):
    row = {k: "" for k in DEAL_FIELDS}
    row.update({"deal_id": did, "account_id": account, "owner_ae_id": owner, "segment_id": "RET_MM", "source": source,
                "sourced_by_sdr_id": sdr, "cohort": "in_window", "created_date": created or close, "amount_eur": amount, "seats": seats,
                "tier": "Business", "current_stage": "Closed Won", "forecast_category": "Closed", "close_date": close,
                "close_date_type": "actual", "outcome": outcome, "contract_term_months": term, "payment_terms_days": terms, "discount_pct": "10"})
    return row


def _tok(rows, prefix):
    return [r for r in rows if r["deal_id"].startswith(prefix)]


def generate(cfg, inputs_dir, answer_dir):
    rng = random.Random(cfg["seed"])
    data = cfg["_root"] / cfg["data_dir"]
    deals = read_csv(data / "deals.csv")
    reps = {r["rep_id"]: r for r in read_csv(data / "reps.csv")}
    customers = read_csv(data / "customers.csv")
    churned_accounts = {c["account_id"] for c in customers if c["status"] in ("churned", "downgraded")}
    customer_accounts = {c["account_id"] for c in customers}
    free_accounts = sorted(a["account_id"] for a in read_csv(data / "accounts.csv") if a["account_id"] not in customer_accounts)
    acct = iter(free_accounts)

    # extra reps: a new hire and an AE without a quota. Names are a first name and an initial.
    extra_reps = [
        {"rep_id": "R91", "name": "Mats K.", "role": "Account Executive", "manager_id": "R03", "start_date": "2026-07-06",
         "segments_covered": "RET_MM;HC_MM", "annual_quota_eur": "300000"},
        {"rep_id": "R92", "name": "Ines T.", "role": "Account Executive", "manager_id": "R02", "start_date": "2026-02-02",
         "segments_covered": "FS_SMB", "annual_quota_eur": ""},
    ]
    won = sorted((d for d in deals if d["outcome"] == "won" and d["close_date"] >= "2025-12-01"), key=lambda d: d["deal_id"])
    extra = []
    answer = []

    def add(row, case, expected):
        extra.append(row)
        answer.append({"case": case, "key": row["deal_id"], "planted": case, "expected": expected})

    add(_deal("X0001", next(acct), "R05", "2026-03-31", "60000"), "last day of quarter", "credited in 2026-03 and quarter 2026Q1")
    add(_deal("X0002", next(acct), "R05", "2026-04-01", "45000"), "first day of next quarter", "credited in 2026-04, attainment restarts in 2026Q2")
    add(_deal("X0003", next(acct), "R04", "2026-05-12", "0"), "zero amount", "quarantined: amount is zero")
    add(_deal("X0004", next(acct), "R06", "2026-05-14", ""), "blank amount", "quarantined: amount is blank")
    add(_deal("X0005", next(acct), "", "2026-05-20", "30000"), "no owner", "quarantined: deal has no owner")
    add(_deal("X0006", next(acct), "R08", "2026-05-22", "28000", source="outbound_sdr", sdr=""), "SDR deal with blank SDR id",
        "AE credited 100 percent, warning, no SDR line")
    add(_deal("X0007", next(acct), "R92", "2026-04-15", "35000"), "AE with no quota", "AE-side lines held, manager line paid")
    add(_deal("X0008", next(acct), "R11", "2026-06-30", "40000", created="2026-06-01"), "closed the day before the plan change", "plan v1")
    add(_deal("X0009", next(acct), "R11", "2026-07-01", "40000", created="2026-06-10"), "created before and closed on the plan change date", "plan v2")
    add(_deal("X0010", next(acct), "R91", "2026-07-20", "12000", seats="20"), "new hire deal before the first full month", "credited, July is not a ramp month")
    add(_deal("X0011", next(acct), "R91", "2026-08-18", "52000", seats="60"), "new hire deal above the cut quota", "tiers on a two-month quarterly quota")
    add(_deal("X0012", next(acct), "R91", "2026-10-27", "18000", source="expansion", seats="25"), "new hire expansion deal", "flat expansion rate")
    add(_deal("X0013", next(acct), "R08", "2026-08-05", "22000", source="outbound_sdr", sdr="R05", seats="30"),
        "sourced_by_sdr_id is an AE, not an SDR", "AE credited 100 percent, warning, no SDR line")
    add(_deal("X0015", next(acct), "R06", "2026-09-10", "15000"), "conflicting duplicate (row one)", "both rows quarantined")
    extra.append(_deal("X0015", extra[-1]["account_id"], "R06", "2026-09-10", "16500"))
    answer.append({"case": "conflicting duplicate", "key": "X0015", "planted": "conflicting duplicate (row two)", "expected": "both rows quarantined"})
    add(_deal("X0016", next(acct), "R10", "2026-02-12", "12k"), "amount is not a number", "quarantined: amount is not a number")
    add(_deal("X0017", next(acct), "R10", "2026-02-30", "20000"), "close date is not a real date", "quarantined: close date is not a valid date")
    add(_deal("X0022", next(acct), "R91", "2026-06-15", "25000"), "closed before the owner started", "quarantined: closed before the owner started")
    add(_deal("X0023", next(acct), "R04", "2026-12-15", "25000"), "closed after the as-of date", "quarantined: close date after as-of")
    add(_deal("X0024", next(acct), "R04", "2026-09-22", "26000", source="outbound_sdr", sdr="R13", seats="35"), "valid SDR deal with a Qualified date",
        "AE 85 percent, SDR 15 percent, Qualified payment")
    add(_deal("X0025", next(acct), "R06", "2026-09-29", "9000", term="1"), "month-to-month deal", "counts at 50 percent")
    # an exact duplicate of a real deal: counted once
    dup = dict(won[len(won) // 2])
    extra.append(dup)
    answer.append({"case": "exact duplicate", "key": dup["deal_id"], "planted": "exact duplicate of a real deal row", "expected": "counted once, warning"})

    hist = []

    def qual(did, when, seq=2, frm="Discovery"):
        hist.append({"deal_id": did, "change_seq": seq, "from_stage": frm, "to_stage": "Qualified", "changed_at": when + "T10:00:00", "amount_eur": ""})

    qual("X0006", "2026-04-20")
    qual("X0013", "2026-06-20")
    qual("X0024", "2026-08-10")
    qual("X0024", "2026-08-10", seq=3)       # duplicated history row: one payment

    # three changes after close, chosen from the data
    def pick(month, pred):
        c = [d for d in won if d["close_date"].startswith(month) and pred(d)]
        return rng.choice(c)

    plain = lambda d: d["account_id"] not in churned_accounts and d["contract_term_months"] == "12" and d["source"] != "expansion"
    c1 = pick("2026-02", lambda d: plain(d) and 15000 <= float(d["amount_eur"]) <= 90000)
    c2 = pick("2026-04", lambda d: plain(d) and 15000 <= float(d["amount_eur"]) <= 120000 and d["owner_ae_id"] in ("R04", "R05", "R06", "R07"))
    c3 = pick("2026-03", lambda d: plain(d) and 10000 <= float(d["amount_eur"]) <= 120000 and d["deal_id"] not in (c1["deal_id"], c2["deal_id"]))
    new_amount = str((Decimal(c1["amount_eur"]) * Decimal("0.88")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    other = [r for r in ("R08", "R09", "R10", "R11") if r != c2["owner_ae_id"]]
    changes = [
        {"change_id": "C01", "recorded_date": "2026-05-12", "deal_id": c1["deal_id"], "change_type": "amount_corrected", "new_value": new_amount,
         "note": "Order form signed at a lower amount than the CRM held"},
        {"change_id": "C02", "recorded_date": "2026-08-10", "deal_id": c2["deal_id"], "change_type": "reassigned", "new_value": other[0],
         "note": "Account moved to another territory after the sale"},
        {"change_id": "C03", "recorded_date": "2026-09-03", "deal_id": c3["deal_id"], "change_type": "churned",
         "new_value": str(add_months(parse_date(c3["close_date"]), 5)), "note": "Customer gave notice late, churn date confirmed by the CSM"},
        {"change_id": "C04", "recorded_date": "2026-09-15", "deal_id": "D99999", "change_type": "amount_corrected", "new_value": "1000",
         "note": "Refers to a deal that does not exist"},
    ]
    answer += [
        {"case": "post-close change", "key": "C01", "planted": f"amount corrected on {c1['deal_id']}", "expected": "adjustment lines in 2026-05 referencing the original lines"},
        {"case": "post-close change", "key": "C02", "planted": f"{c2['deal_id']} re-assigned to {other[0]}", "expected": "reversal for the old owner, new credit for the new owner in 2026-08"},
        {"case": "post-close change", "key": "C03", "planted": f"churn on {c3['deal_id']}'s account found late", "expected": "clawback lines in 2026-09"},
        {"case": "post-close change", "key": "C04", "planted": "change on an unknown deal", "expected": "quarantined: deal does not exist"},
    ]

    # large-deal approvals: all but the latest deals, plus one by a role that cannot approve
    big = [d for d in won if Decimal(d["amount_eur"]) >= 250000]
    approvals = []
    for d in big:
        cd = parse_date(d["close_date"])
        if d["close_date"] >= "2026-11-01":
            continue
        approvals.append({"deal_id": d["deal_id"], "approved_date": str(cd.fromordinal(cd.toordinal() + rng.randint(5, 14))),
                          "approver_role": "VP Sales" if rng.random() < 0.5 else "Head of Finance"})
    late = [d for d in big if d["close_date"] >= "2026-11-01"]
    if late:
        approvals.append({"deal_id": late[0]["deal_id"], "approved_date": "2026-11-20", "approver_role": "Sales Manager"})
    answer.append({"case": "large deal", "key": ",".join(d["deal_id"] for d in late), "planted": "deals of 250,000 or more with no valid approval",
                   "expected": "lines flagged for review, held in the accrual"})

    # disputes
    disputes = _disputes(won, reps, rng, c1, c2, c3)
    for d in disputes["rows"]:
        answer.append({"case": "dispute", "key": d["dispute_id"], "planted": d["reason"], "expected": disputes["expected"][d["dispute_id"]]})

    inputs_dir = Path(inputs_dir)
    write_csv(inputs_dir / "extra_reps.csv", REP_FIELDS, extra_reps)
    write_csv(inputs_dir / "extra_deals.csv", DEAL_FIELDS, extra)
    write_csv(inputs_dir / "extra_stage_history.csv", HIST_FIELDS, hist)
    write_csv(inputs_dir / "post_close_changes.csv", CHANGE_FIELDS, changes)
    write_csv(inputs_dir / "disputes.csv", DISPUTE_FIELDS, disputes["rows"])
    write_csv(inputs_dir / "large_deal_approvals.csv", APPROVAL_FIELDS, approvals)
    write_csv(Path(answer_dir) / "planted.csv", ["case", "key", "planted", "expected"], answer)


def _line_month(won, did):
    return next(d["close_date"][:7] for d in won if d["deal_id"] == did)


def _disputes(won, reps, rng, c1, c2, c3):
    managers = {r["rep_id"]: r["manager_id"] for r in reps.values()}
    exclude = {c1["deal_id"], c2["deal_id"], c3["deal_id"]}
    # 1. SDR disputes the size of its credit share on a deal in the first half
    sdr_deals = [d for d in won if d["source"] == "outbound_sdr" and d["sourced_by_sdr_id"] and "2026-01" <= d["close_date"][:7] <= "2026-04"
                 and d["contract_term_months"] == "12" and d["deal_id"] not in exclude]
    d1 = rng.choice(sdr_deals)
    line1 = f"{d1['close_date'][:7]}-{d1['sourced_by_sdr_id']}-{d1['deal_id']}-SDR"
    half = (Decimal(d1["amount_eur"]) * Decimal("0.15") * Decimal("0.06") / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # 2. a manager disputes a team line and is rejected
    team = [d for d in won if d["close_date"][:7] == "2026-02" and managers.get(d["owner_ae_id"]) == "R03" and d["deal_id"] not in exclude]
    d2 = rng.choice(team)
    line2 = f"2026-02-R03-{d2['deal_id']}-MGR"
    # 4. an AE disputes a multi-year bonus
    multi = [d for d in won if d["contract_term_months"] == "24" and "2026-01" <= d["close_date"][:7] <= "2026-06" and d["source"] != "outbound_sdr"
             and d["deal_id"] not in exclude]
    d4 = rng.choice(multi)
    line4 = f"{d4['close_date'][:7]}-{d4['owner_ae_id']}-{d4['deal_id']}-BON"
    extra_year = (Decimal(d4["amount_eur"]) * Decimal("0.015")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def after(d, days):
        x = parse_date(d)
        return str(x.fromordinal(x.toordinal() + days))

    rows = [
        {"dispute_id": "DSP-01", "filed_date": after(d1["close_date"], 40), "rep_id": d1["sourced_by_sdr_id"], "line_id": line1, "deal_id": d1["deal_id"],
         "reason": "SDR ran discovery and the first two meetings, asks for a credit share of 22.5 percent instead of 15", "resolved_date": after(d1["close_date"], 55),
         "approver_role": "VP Sales", "decision": "partially_upheld", "adjustment_eur": str(half),
         "resolution_note": "Half of the extra share granted, one off, the plan share stays 15 percent"},
        {"dispute_id": "DSP-02", "filed_date": "2026-03-10", "rep_id": "R03", "line_id": line2, "deal_id": d2["deal_id"],
         "reason": "Manager asks for a higher team rate on this deal", "resolved_date": "2026-03-17",
         "approver_role": "Head of Finance", "decision": "rejected", "adjustment_eur": "",
         "resolution_note": "The plan pays 1 percent of credit on every team deal, no exception for this deal"},
        {"dispute_id": "DSP-03", "filed_date": "2026-09-02", "rep_id": "R14", "line_id": "", "deal_id": "X0013",
         "reason": "SDR sourced this deal but the CRM names an AE as the SDR, so no SDR line was paid", "resolved_date": "2026-09-09",
         "approver_role": "Head of Finance", "decision": "upheld", "adjustment_eur": "348.00",
         "resolution_note": "Confirmed in the stage notes. Qualified payment of 150.00 plus 6 percent of 3,300.00 credit share (198.00)"},
        {"dispute_id": "DSP-04", "filed_date": after(d4["close_date"], 20), "rep_id": d4["owner_ae_id"], "line_id": line4, "deal_id": d4["deal_id"],
         "reason": "Order form says 36 months, CRM says 24, so the bonus covers one extra year instead of two", "resolved_date": after(d4["close_date"], 31),
         "approver_role": "Head of Finance", "decision": "upheld", "adjustment_eur": str(extra_year),
         "resolution_note": "Order form checked, one more extra year at 1.5 percent of the AE credit"},
        {"dispute_id": "DSP-05", "filed_date": "2026-06-01", "rep_id": "R06", "line_id": "", "deal_id": "D00057",
         "reason": "Asks for a bonus on a deal that is not theirs", "resolved_date": "2026-06-08",
         "approver_role": "Sales Manager", "decision": "upheld", "adjustment_eur": "500.00",
         "resolution_note": "Resolved by a manager, who is not an approver"},
        {"dispute_id": "DSP-06", "filed_date": "2026-07-01", "rep_id": "R07", "line_id": "2026-03-R07-D99999-T2", "deal_id": "",
         "reason": "Cites a line that does not exist", "resolved_date": "2026-07-09",
         "approver_role": "Head of Finance", "decision": "upheld", "adjustment_eur": "120.00",
         "resolution_note": "Line id not found"},
    ]
    expected = {"DSP-01": "applied: one dispute line referencing the SDR line", "DSP-02": "rejected: no line", "DSP-03": "applied: one dispute line for deal X0013",
                "DSP-04": "applied: one dispute line referencing the bonus line", "DSP-05": "invalid: resolved by a role that is not an approver",
                "DSP-06": "invalid: line does not exist"}
    return {"rows": rows, "expected": expected}
