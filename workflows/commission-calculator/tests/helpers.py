"""Small hand-built worlds for rule tests. No files are read except plan.yaml and config.yaml."""
from datetime import date
from decimal import Decimal

from commcalc.common import BUILD, load_config
from commcalc.crediting import DEAL_FIELDS, Rep, clean_deals, load_reps
from commcalc.engine import Ctx, Ledger, compute_month
from commcalc.plan import load_plan

REPS = [
    {"rep_id": "R02", "name": "Mgr Two", "role": "Sales Manager", "manager_id": "R01", "start_date": "2022-01-03", "annual_quota_eur": ""},
    {"rep_id": "R03", "name": "Mgr Three", "role": "Sales Manager", "manager_id": "R01", "start_date": "2022-01-03", "annual_quota_eur": ""},
    {"rep_id": "R04", "name": "Ae Four", "role": "Account Executive", "manager_id": "R02", "start_date": "2024-01-01", "annual_quota_eur": "400000"},
    {"rep_id": "R05", "name": "Ae Five", "role": "Account Executive", "manager_id": "R03", "start_date": "2024-01-01", "annual_quota_eur": "800000"},
    {"rep_id": "R06", "name": "Ae Six", "role": "Account Executive", "manager_id": "R02", "start_date": "2024-01-01", "annual_quota_eur": ""},
    {"rep_id": "R12", "name": "Sdr Twelve", "role": "SDR", "manager_id": "R01", "start_date": "2024-01-01", "annual_quota_eur": ""},
    {"rep_id": "R13", "name": "Sdr Thirteen", "role": "SDR", "manager_id": "R01", "start_date": "2024-01-01", "annual_quota_eur": ""},
]


def deal(did, close, amount, owner="R04", source="inbound", sdr="", term="12", terms="30", account=None, outcome="won"):
    row = {k: "" for k in DEAL_FIELDS}
    row.update({"deal_id": did, "account_id": account or "A" + did[-4:], "owner_ae_id": owner, "source": source, "sourced_by_sdr_id": sdr,
                "close_date": close, "amount_eur": str(amount), "outcome": outcome, "contract_term_months": term, "payment_terms_days": terms,
                "created_date": close})
    return row


def world(deals, reps=None, qualified=(), churn=(), changes=(), disputes=(), approvals=None, cfg_over=None, open_month="2026-11"):
    cfg = load_config()
    cfg["open_month"] = open_month
    if cfg_over:
        cfg.update(cfg_over)
    plan = load_plan(BUILD)
    exceptions = []
    rep_map = load_reps(reps or REPS, [], exceptions)
    rows = [("deals.csv", r) for r in deals]
    clean = clean_deals(rows, plan, rep_map, cfg, exceptions)
    ctx = Ctx(cfg, plan, rep_map, clean, list(qualified), list(churn), list(changes), list(disputes), approvals or {},
              {r["deal_id"] for r in deals})
    ctx.exceptions = exceptions
    return ctx


def run(ctx, upto="2026-11"):
    """Run month by month with no locking. Returns all lines."""
    from commcalc.common import months_between
    ledger, state = Ledger(), {}
    for m in months_between(ctx.cfg["first_attainment_month"], upto):
        lines, state = compute_month(ctx, m, state, ledger)
        ledger.add(lines)
    return ledger


def amounts(ledger, **match):
    out = []
    for ln in ledger.lines:
        if all(ln[k] == v for k, v in match.items()):
            out.append((ln["line_id"], Decimal(ln["amount_eur"])))
    return out


def total(ledger, **match):
    return sum((a for _, a in amounts(ledger, **match)), Decimal(0))
