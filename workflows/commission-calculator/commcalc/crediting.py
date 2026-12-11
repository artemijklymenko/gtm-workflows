"""Crediting: turn raw rows into clean deals, reps and credit facts. Bad rows are quarantined with a reason."""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation

from .common import add_months, dec, month_of, parse_date

DEAL_FIELDS = ["deal_id", "account_id", "owner_ae_id", "segment_id", "source", "sourced_by_sdr_id", "cohort", "created_date",
               "amount_eur", "seats", "tier", "current_stage", "forecast_category", "close_date", "close_date_type", "outcome",
               "loss_reason", "contract_term_months", "payment_terms_days", "discount_pct"]


@dataclass(frozen=True)
class Rep:
    rep_id: str
    name: str
    role: str
    manager_id: str
    start_date: object
    quota: object  # Decimal or None


@dataclass(frozen=True)
class Deal:
    deal_id: str
    account_id: str
    owner_id: str
    source: str
    sdr_id: str          # a valid SDR id, or "" when none applies
    close_date: date
    amount: Decimal
    term: int
    terms_days: int
    plan: dict           # the plan version in force on close_date
    pre_window: bool
    ae_held: str         # reason when the AE side cannot be paid, else ""

    @property
    def is_expansion(self):
        return self.source == "expansion"


def exc(kind, severity, source, key, reason):
    return {"kind": kind, "severity": severity, "source": source, "key": key, "reason": reason}


def load_reps(rows, extra_rows, exceptions):
    reps = {}
    for label, group in (("reps.csv", rows), ("extra_reps.csv", extra_rows or [])):
        for r in group:
            rid = (r.get("rep_id") or "").strip()
            if not rid:
                exceptions.append(exc("rep", "quarantine", label, "", "rep_id is blank"))
                continue
            if rid in reps:
                exceptions.append(exc("rep", "quarantine", label, rid, "duplicate rep_id, the first row is kept"))
                continue
            try:
                start = parse_date(r["start_date"]) if (r.get("start_date") or "").strip() else None
            except ValueError:
                start = None
            quota = None
            q = (r.get("annual_quota_eur") or "").strip()
            if q:
                try:
                    qd = dec(q)
                    quota = qd if qd > 0 else None
                except InvalidOperation:
                    quota = None
            reps[rid] = Rep(rid, r.get("name", ""), (r.get("role") or "").strip(), (r.get("manager_id") or "").strip(), start, quota)
    return reps


def _same(a, b):
    return all((a.get(k) or "").strip() == (b.get(k) or "").strip() for k in DEAL_FIELDS)


def clean_deals(rows, plan, reps, cfg, exceptions, amendments_same_month=None):
    """Return the clean won deals. rows is a list of (source_label, row)."""
    amendments_same_month = amendments_same_month or {}
    first_attain = cfg["first_attainment_month"]
    by_id = {}
    for label, r in rows:
        did = (r.get("deal_id") or "").strip()
        if not did:
            exceptions.append(exc("deal", "quarantine", label, "", "deal_id is blank"))
            continue
        by_id.setdefault(did, []).append((label, r))
    deals = []
    for did in sorted(by_id):
        group = by_id[did]
        unique = [group[0]]
        for g in group[1:]:
            if not any(_same(g[1], u[1]) for u in unique):
                unique.append(g)
        if len(unique) > 1:
            exceptions.append(exc("deal", "quarantine", ",".join(sorted({u[0] for u in unique})), did,
                                  f"conflicting duplicate: {len(unique)} different rows share this deal_id, none is paid"))
            continue
        if len(group) > 1:
            exceptions.append(exc("deal", "warning", group[0][0], did, f"exact duplicate row ({len(group)} copies), counted once"))
        label, r = unique[0]
        d = _clean_one(label, r, plan, reps, cfg, exceptions, amendments_same_month.get(did, []), first_attain)
        if d:
            deals.append(d)
    return deals


def _clean_one(label, r, plan, reps, cfg, exceptions, same_month_changes, first_attain):
    did = r["deal_id"].strip()
    if (r.get("outcome") or "").strip() != "won":
        return None

    def bad(reason):
        exceptions.append(exc("deal", "quarantine", label, did, reason))
        return None

    cd = (r.get("close_date") or "").strip()
    if not cd:
        return bad("close date is blank")
    try:
        close = parse_date(cd)
    except ValueError:
        return bad(f"close date is not a valid date ({cd})")
    if month_of(close) < first_attain:
        return None
    if close > cfg["as_of"]:
        return bad(f"close date {close} is after the as-of date {cfg['as_of']}")
    amount_text = (r.get("amount_eur") or "").strip()
    owner = (r.get("owner_ae_id") or "").strip()
    for ch in same_month_changes:
        if ch["change_type"] == "amount_corrected":
            amount_text = ch["new_value"].strip()
        elif ch["change_type"] == "reassigned":
            owner = ch["new_value"].strip()
    if not amount_text:
        return bad("amount is blank")
    try:
        amount = dec(amount_text)
    except InvalidOperation:
        return bad(f"amount is not a number ({amount_text})")
    if not amount.is_finite():
        return bad(f"amount is not a number ({amount_text})")
    if amount == 0:
        return bad("amount is zero")
    if amount < 0:
        return bad("amount is negative")
    if not owner:
        return bad("deal has no owner")
    rep = reps.get(owner)
    if rep is None:
        return bad(f"owner {owner} is not a known rep")
    if rep.role != "Account Executive":
        return bad(f"owner {owner} is a {rep.role}, not an Account Executive")
    if rep.start_date and close < rep.start_date:
        return bad(f"closed {close} before the owner {owner} started on {rep.start_date}")
    term_text = (r.get("contract_term_months") or "").strip()
    try:
        term = int(term_text)
        if term < 1:
            raise ValueError
    except ValueError:
        return bad("contract term is missing or invalid")
    version = plan.at(close)
    if version is None:
        return bad(f"no plan version in force on {close}")
    try:
        terms_days = int((r.get("payment_terms_days") or "").strip())
        if terms_days < 0:
            raise ValueError
    except ValueError:
        terms_days = cfg["default_payment_terms_days"]
        exceptions.append(exc("deal", "warning", label, did, f"payment terms missing or invalid, {terms_days} days assumed"))
    source = (r.get("source") or "").strip()
    pre = close < cfg["window_start"]
    sdr = ""
    if source == "outbound_sdr":
        sid = (r.get("sourced_by_sdr_id") or "").strip()
        if not sid:
            if not pre:
                exceptions.append(exc("deal", "warning", label, did, "SDR-sourced deal with no SDR id: AE credited 100 percent, no SDR line"))
        elif sid not in reps or reps[sid].role != "SDR":
            if not pre:
                exceptions.append(exc("deal", "warning", label, did, f"sourced_by_sdr_id {sid} is not an SDR: AE credited 100 percent, no SDR line"))
        else:
            sdr = sid
    held = ""
    if rep.quota is None:
        held = f"AE {owner} has no quota: AE-side lines held"
        if not pre:
            exceptions.append(exc("deal", "quarantine", label, did, held + " (manager and SDR lines are still paid)"))
    return Deal(did, (r.get("account_id") or "").strip(), owner, source, sdr, close, amount, term, terms_days, version, pre, held)


def quota_for(rep, quarter, plan):
    """Quarterly quota for an AE, or None when there is none. Cut to the full months in role in the start quarter."""
    if rep.quota is None:
        return None
    qn = int(quarter[5])
    q = rep.quota * plan.quarter_weights[qn - 1]
    if rep.start_date:
        first_full = rep.start_date if rep.start_date.day == 1 else add_months(rep.start_date.replace(day=1), 1)
        ff = month_of(first_full)
        from .common import quarter_months, quarter_of
        if quarter_of(rep.start_date) == quarter:
            months = [m for m in quarter_months(quarter) if m >= ff]
            q = q * Decimal(len(months)) / Decimal(3)
        elif quarter < quarter_of(rep.start_date):
            return None
    return q if q > 0 else None
