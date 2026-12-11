"""Generates the invoice and payment ledger and the answer key. The only module besides validate.py that touches answer/."""
import random
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from .contracts import FREQ_MONTHS, Contract, periods
from .util import ROOT, cents, parse_date, read_csv, write_csv

CONTRACT_HEADER = ["customer_id", "account_id", "segment_id", "csm_id", "start_date", "term_months", "billing_frequency",
                   "payment_terms_days", "annual_amount_eur", "frequency_source"]
INVOICE_HEADER = ["invoice_id", "customer_id", "period_start", "kind", "issue_date", "due_date", "amount_eur"]
PAYMENT_HEADER = ["payment_id", "invoice_id", "payment_date", "amount_eur"]


def _rng(seed, *parts):
    return random.Random("-".join([str(seed)] + [str(p) for p in parts]))


def _wchoice(rng, weights):
    names = sorted(weights)
    x = rng.random() * sum(weights[n] for n in names)
    for n in names:
        x -= weights[n]
        if x <= 0:
            return n
    return names[-1]


def build_contracts(cfg):
    """One contract row per customer. Billing frequency comes from the accepted or latest quote lines when a quote exists."""
    d = ROOT / cfg["data_dir"]
    customers = read_csv(d / "customers.csv")
    deals = {x["deal_id"]: x for x in read_csv(d / "deals.csv")}
    quotes = defaultdict(list)
    for q in read_csv(d / "quotes.csv"):
        quotes[q["deal_id"]].append(q)
    lines = defaultdict(list)
    for ln in read_csv(d / "quote_line_items.csv"):
        lines[ln["quote_id"]].append(ln)
    rows = []
    for c in customers:
        deal = deals.get(c["first_won_deal_id"], {})
        terms = int(deal.get("payment_terms_days") or 30)
        term = int(c["contract_term_months"])
        freq, source = None, "assumed"
        qs = sorted(quotes.get(c["first_won_deal_id"], []), key=lambda q: (q["status"] != "accepted", q["quote_id"]))
        if qs:
            tally = defaultdict(Decimal)
            for ln in lines[qs[0]["quote_id"]]:
                if ln["kind"] == "recurring" and ln["billing_frequency"] in ("annually", "quarterly", "monthly"):
                    tally[ln["billing_frequency"]] += Decimal(ln["line_value_eur"])
            if tally:
                freq = sorted(tally, key=lambda k: (-tally[k], k))[0]
                source = "quote"
        if term == 1:
            freq, source = "monthly", "month-to-month term"
        if freq is None:
            freq = _wchoice(_rng(cfg["seed"], "freq", c["customer_id"]), cfg["generator"]["billing_mix"])
        rows.append([c["customer_id"], c["account_id"], c["segment_id"], c["csm_id"], c["contract_start_date"], term, freq,
                     terms, cents(c["arr_booked_eur"]), source])
    return rows


def contract_from_row(r):
    return Contract(r["customer_id"], r["account_id"], r["segment_id"], r["csm_id"], parse_date(r["start_date"]),
                    int(r["term_months"]), r["billing_frequency"], int(r["payment_terms_days"]), cents(r["annual_amount_eur"]))


def _declining(cfg, health, status):
    if status in ("churned", "downgraded"):
        return True
    rows = sorted(health, key=lambda h: h["month"])[-4:]
    if not rows:
        return False
    avg = sum(float(h["invoice_days_late_90d"] or 0) for h in rows) / len(rows)
    return avg >= cfg["generator"]["declining_late_days"]


def generate(cfg, inputs_dir, answer_dir):
    g = cfg["generator"]
    seed = cfg["seed"]
    as_of = cfg["as_of"]
    d = ROOT / cfg["data_dir"]
    customers = {c["customer_id"]: c for c in read_csv(d / "customers.csv")}
    health = defaultdict(list)
    for h in read_csv(d / "customer_health_inputs_monthly.csv"):
        health[h["customer_id"]].append(h)
    contract_rows = build_contracts(cfg)
    contracts = [contract_from_row(dict(zip(["customer_id", "account_id", "segment_id", "csm_id", "start_date", "term_months",
                                             "billing_frequency", "payment_terms_days", "annual_amount_eur"], r))) for r in contract_rows]
    invoices, payments, disputes, writeoffs, profiles, disputed_ans = [], [], [], [], [], []
    plan = []
    for c in contracts:
        cu = customers[c.customer_id]
        status = cu["status"]
        end = parse_date(cu["churn_or_downgrade_date"]) if status == "churned" else None
        dg = parse_date(cu["churn_or_downgrade_date"]) if status == "downgraded" else None
        ps = periods(c, as_of, end_date=end, downgrade_date=dg, downgraded_annual=cents(cu["arr_current_eur"]) if dg else None)
        plan.append((c, cu, status, end, ps))
    n_inv = 0
    pay_rows = []
    for c, cu, status, end, ps in plan:
        rng = _rng(seed, "payer", c.customer_id)
        declining = _declining(cfg, health[c.customer_id], status)
        n = len(ps)
        p_det = g["deteriorating_if_declining"] if declining else g["deteriorating_otherwise"]
        if n >= g["deteriorating_min_invoices"] and rng.random() < p_det:
            profile = "deteriorating"
        else:
            profile = _wchoice(rng, g["profile_mix"])
        if profile == "early":
            mean, sd, slope = rng.uniform(-9, -2), 2.0, 0.0
        elif profile == "typical":
            mean, sd, slope = rng.uniform(1, 9), rng.uniform(2, 4), 0.0
        elif profile == "chronic":
            mean, sd, slope = rng.uniform(20, 40), 5.0, 0.0
        else:
            mean, sd, slope = rng.uniform(0, 6), 2.5, rng.uniform(2, 5)
        partial = rng.random() < g["partial_share"]
        profiles.append([c.customer_id, profile, f"{mean:.2f}", f"{sd:.2f}", f"{slope:.2f}", str(partial).lower(), str(declining).lower(), status, n])
        for i, p in enumerate(ps):
            n_inv += 1
            inv_id = None
            last = i == n - 1
            final_unpaid = status == "churned" and last
            lateness = mean + slope * i + sd * rng.gauss(0, 1)
            lateness = int(round(max(-12.0, min(lateness, 90.0))))
            disputed = (not final_unpaid) and rng.random() < g["dispute_rate"]
            opened = None
            if disputed:
                lateness = rng.randint(60, 120)
                opened = p.due_date + timedelta(days=rng.randint(3, 15))
            pay_date = max(p.due_date + timedelta(days=lateness), p.issue_date + timedelta(days=2))
            plan_pay = []
            if not final_unpaid:
                if partial and not disputed:
                    first = cents(p.amount * Decimal(str(round(rng.uniform(0.5, 0.7), 2))))
                    plan_pay = [(pay_date, first), (pay_date + timedelta(days=rng.randint(15, 35)), p.amount - first)]
                else:
                    plan_pay = [(pay_date, p.amount)]
            wo = None
            if final_unpaid:
                wo = p.due_date + timedelta(days=g["write_off_after_days"])
            invoices.append([p, c.customer_id, opened, wo, plan_pay, disputed, final_unpaid, lateness])
    invoices.sort(key=lambda x: (x[0].issue_date, x[1], x[0].period_start))
    inv_rows, dis_rows, wo_rows = [], [], []
    for idx, (p, cid, opened, wo, plan_pay, disputed, final_unpaid, lateness) in enumerate(invoices, start=1):
        inv_id = f"INV-{idx:05d}"
        inv_rows.append([inv_id, cid, p.period_start.isoformat(), p.kind, p.issue_date.isoformat(), p.due_date.isoformat(), p.amount])
        if opened is not None and opened < as_of:
            dis_rows.append([inv_id, opened.isoformat()])
        if disputed:
            disputed_ans.append([inv_id, cid, opened.isoformat(), lateness])
        if wo is not None and wo < as_of:
            wo_rows.append([inv_id, wo.isoformat(), p.amount])
        for pd, amt in plan_pay:
            if pd < as_of:
                pay_rows.append([inv_id, pd.isoformat(), amt])
    pay_rows.sort(key=lambda r: (r[1], r[0]))
    pay_out = [[f"PAY-{i:05d}"] + r for i, r in enumerate(pay_rows, start=1)]
    write_csv(inputs_dir / "contracts.csv", CONTRACT_HEADER, contract_rows)
    write_csv(inputs_dir / "invoices.csv", INVOICE_HEADER, inv_rows)
    write_csv(inputs_dir / "payments.csv", PAYMENT_HEADER, pay_out)
    write_csv(inputs_dir / "disputes.csv", ["invoice_id", "opened_date"], dis_rows)
    write_csv(inputs_dir / "write_offs.csv", ["invoice_id", "write_off_date", "amount_eur"], wo_rows)
    write_csv(answer_dir / "payer_profiles.csv", ["customer_id", "profile", "mean_lateness_days", "sd_days", "slope_days_per_invoice",
                                                  "partial_payer", "declining_health", "status", "invoices"], profiles)
    write_csv(answer_dir / "disputed_invoices.csv", ["invoice_id", "customer_id", "dispute_opened", "planned_lateness_days"], disputed_ans)
    return {"invoices": len(inv_rows), "payments": len(pay_out), "disputes": len(dis_rows), "write_offs": len(wo_rows)}
